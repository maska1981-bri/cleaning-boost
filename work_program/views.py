from datetime import date, timedelta
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render, redirect, get_object_or_404
from django.db import transaction

from bookings.models import Booking
from cleanings.models import Cleaning
from employees.models import Employee

from .models import WorkProgram, WorkProgramEntry
from io import BytesIO

from django.http import HttpResponse

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
)


def staff_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not (request.user.is_staff or request.user.is_superuser):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return _wrapped


@staff_required
def work_program_list(request):
    programs = WorkProgram.objects.all()

    return render(
        request,
        "work_program/program_list.html",
        {
            "programs": programs,
            "tomorrow": date.today() + timedelta(days=1),
        },
    )


@staff_required
@transaction.atomic
def generate_work_program(request):
    if request.method != "POST":
        return redirect("work_program_list")

    date_string = request.POST.get("date")

    try:
        selected_date = date.fromisoformat(date_string)
    except (ValueError, TypeError):
        return redirect("work_program_list")

    program, created = WorkProgram.objects.get_or_create(date=selected_date)

    # Se il programma esiste già, conserviamo le modifiche manuali.
    if not created:
        return redirect("work_program_detail", program_id=program.id)

    cleanings = (
        Cleaning.objects.filter(date=selected_date)
        .select_related("apartment")
        .prefetch_related("employees")
        .order_by("apartment__name", "id")
    )

    for position, cleaning in enumerate(cleanings):
        # Cerchiamo la prima prenotazione successiva alla pulizia.
        next_booking = (
            Booking.objects.filter(
                apartment=cleaning.apartment,
                check_in__gte=cleaning.date,
            )
            .order_by("check_in", "id")
            .first()
        )

        entry = WorkProgramEntry.objects.create(
            program=program,
            cleaning=cleaning,
            people_count=(next_booking.people_count if next_booking else None),
            double_beds=(next_booking.double_beds if next_booking else None),
            single_beds=(next_booking.single_beds if next_booking else None),
            position=position,
        )

        entry.employees.set(cleaning.employees.all())

    return redirect("work_program_detail", program_id=program.id)


@staff_required
def work_program_detail(request, program_id):
    program = get_object_or_404(WorkProgram, id=program_id)

    entries = (
        program.entries.select_related(
            "cleaning",
            "cleaning__apartment",
        )
        .prefetch_related("employees")
        .order_by("position", "id")
    )

    employees = Employee.objects.filter(is_active=True).order_by("name")

    if request.method == "POST":
        with transaction.atomic():
            program.general_notes = request.POST.get("general_notes", "")
            program.save()

            for entry in entries:
                entry.notes = request.POST.get(
                    f"notes_{entry.id}",
                    "",
                )

                for field in (
                    "people_count",
                    "double_beds",
                    "single_beds",
                ):
                    value = request.POST.get(f"{field}_{entry.id}", "")

                    try:
                        value = int(value) if value != "" else None
                    except (TypeError, ValueError):
                        value = None

                    if value is not None:
                        value = max(0, value)

                    setattr(entry, field, value)

                entry.save()

                # Salva l'ordine numerico dell'appartamento
                position_value = request.POST.get(f"position_{entry.id}", "")

                try:
                    position_value = int(position_value)

                    if position_value >= 1:
                        entry.position = position_value - 1
                        entry.save(update_fields=["position"])

                except (TypeError, ValueError):
                    pass

                employee_ids = request.POST.getlist(f"employees_{entry.id}")

                entry.employees.set(employees.filter(id__in=employee_ids))

        return redirect("work_program_detail", program_id=program.id)

    return render(
        request,
        "work_program/program_detail.html",
        {
            "program": program,
            "entries": entries,
            "employees": employees,
        },
    )


@staff_required
@transaction.atomic
def update_booking_data(request, program_id):
    if request.method != "POST":
        return redirect("work_program_detail", program_id=program_id)

    program = get_object_or_404(WorkProgram, id=program_id)

    # 1. Recupera tutte le pulizie presenti nel calendario.
    cleanings = (
        Cleaning.objects.filter(date=program.date)
        .select_related("apartment")
        .prefetch_related("employees")
        .order_by("apartment__name", "id")
    )

    existing_cleaning_ids = set(
        program.entries.exclude(cleaning__isnull=True).values_list(
            "cleaning_id", flat=True
        )
    )

    next_position = (
        program.entries.order_by("-position").values_list("position", flat=True).first()
    )

    next_position = (next_position + 1) if next_position is not None else 0

    # 2. Aggiunge soltanto le pulizie mancanti.
    for cleaning in cleanings:
        if cleaning.id in existing_cleaning_ids:
            continue

        entry = WorkProgramEntry.objects.create(
            program=program,
            cleaning=cleaning,
            position=next_position,
        )

        entry.employees.set(cleaning.employees.all())

        existing_cleaning_ids.add(cleaning.id)
        next_position += 1

    # 3. Aggiorna ospiti e letti di tutte le pulizie.
    entries = program.entries.select_related(
        "cleaning",
        "cleaning__apartment",
    )

    for entry in entries:
        if not entry.cleaning:
            continue

        cleaning = entry.cleaning

        next_booking = (
            Booking.objects.filter(
                apartment=cleaning.apartment,
                check_in__gte=cleaning.date,
            )
            .order_by("check_in", "id")
            .first()
        )

        if next_booking:
            entry.people_count = next_booking.people_count
            entry.double_beds = next_booking.double_beds
            entry.single_beds = next_booking.single_beds

            entry.save(
                update_fields=[
                    "people_count",
                    "double_beds",
                    "single_beds",
                ]
            )

    return redirect("work_program_detail", program_id=program.id)

    return redirect("work_program_detail", program_id=program.id)


from xml.sax.saxutils import escape


@staff_required
def download_work_program_pdf(request, program_id):
    program = get_object_or_404(WorkProgram, id=program_id)

    entries = (
        program.entries.select_related("cleaning", "cleaning__apartment")
        .prefetch_related("employees")
        .order_by("position", "id")
    )

    buffer = BytesIO()

    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="programma_lavori_{program.date:%Y-%m-%d}.pdf"'
    )

    # Margini ridotti per utilizzare meglio il foglio A4
    doc = SimpleDocTemplate(
        buffer,
        pagesize=(21 * cm, 29.7 * cm),
        rightMargin=1.1 * cm,
        leftMargin=1.1 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CompactProgramTitle",
        parent=styles["Heading1"],
        fontSize=14,
        leading=17,
        textColor=colors.HexColor("#183153"),
        alignment=TA_CENTER,
        spaceAfter=3,
    )

    date_style = ParagraphStyle(
        "CompactProgramDate",
        parent=styles["Normal"],
        fontSize=10,
        leading=13,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#555555"),
        spaceAfter=9,
    )

    apartment_style = ParagraphStyle(
        "CompactApartmentTitle",
        parent=styles["Heading2"],
        fontSize=14,
        leading=17,
        textColor=colors.HexColor("#183153"),
        spaceBefore=0,
        spaceAfter=3,
    )

    body_style = ParagraphStyle(
        "CompactProgramBody",
        parent=styles["BodyText"],
        fontSize=9,
        leading=12,
        spaceAfter=2,
    )

    notes_style = ParagraphStyle(
        "CompactProgramNotes",
        parent=body_style,
        fontSize=8.5,
        leading=11,
    )

    story = []

    # Intestazione
    story.append(
        Paragraph(
            "<b>CLEANING BOOST</b>",
            title_style,
        )
    )

    story.append(
        Paragraph(
            f"PROGRAMMA LAVORI - {program.date:%d/%m/%Y}",
            date_style,
        )
    )

    if not entries.exists():
        story.append(
            Paragraph(
                "Nessuna pulizia prevista per questa giornata.",
                body_style,
            )
        )

    for entry in entries:

        apartment_name = (
            entry.cleaning.apartment.name
            if entry.cleaning
            else "Pulizia non più disponibile"
        )

        people = str(entry.people_count) if entry.people_count is not None else "-"

        double_beds = str(entry.double_beds) if entry.double_beds is not None else "-"

        single_beds = str(entry.single_beds) if entry.single_beds is not None else "-"

        # Titolo appartamento
        apartment_title = Paragraph(
            f"<b>{entry.position + 1}) {escape(apartment_name.upper())}</b>",
            apartment_style,
        )

        # Dipendenti con colore personale
        employee_badges = []

        for employee in entry.employees.all():

            employee_color = employee.color or "#3498db"

            # Verifica che il colore sia un codice esadecimale valido
            if (
                len(employee_color) != 7
                or not employee_color.startswith("#")
                or any(
                    char not in "0123456789abcdefABCDEF" for char in employee_color[1:]
                )
            ):
                employee_color = "#3498db"

            employee_badges.append(
                '<font backColor="{color}" color="#FFFFFF">'
                "&nbsp;<b>{name}</b>&nbsp;"
                "</font>".format(
                    color=employee_color,
                    name=escape(employee.name),
                )
            )

        if employee_badges:
            employees_text = " &nbsp; ".join(employee_badges)
        else:
            employees_text = "Nessun dipendente assegnato"

        employees_paragraph = Paragraph(
            f"<b>Dipendenti:</b> {employees_text}",
            body_style,
        )

        # Ospiti e letti sulla stessa riga
        booking_paragraph = Paragraph(
            f"<b>Ospiti:</b> {people}"
            f" &nbsp;&nbsp; | &nbsp;&nbsp; "
            f"<b>Matrimoniali:</b> {double_beds}"
            f" &nbsp;&nbsp; | &nbsp;&nbsp; "
            f"<b>Singoli:</b> {single_beds}",
            body_style,
        )

        # Mantiene insieme titolo e dati principali
        story.append(
            KeepTogether(
                [
                    apartment_title,
                    employees_paragraph,
                    booking_paragraph,
                ]
            )
        )

        # Note operative dell'immobile
        if entry.cleaning and entry.cleaning.apartment.operational_notes:

            operational_notes = entry.cleaning.apartment.operational_notes

            story.append(
                Paragraph(
                    "<b>Note operative:</b> "
                    + escape(operational_notes).replace("\n", "<br/>"),
                    notes_style,
                )
            )

        # Note specifiche della pulizia
        if entry.notes:

            story.append(
                Paragraph(
                    "<b>Note pulizia:</b> "
                    + escape(entry.notes).replace("\n", "<br/>"),
                    notes_style,
                )
            )

        # Separatore sottile tra appartamenti
        separator = Table(
            [[""]],
            colWidths=[18.8 * cm],
            rowHeights=[0.12 * cm],
        )

        separator.setStyle(
            TableStyle(
                [
                    (
                        "LINEBELOW",
                        (0, 0),
                        (-1, -1),
                        0.4,
                        colors.HexColor("#D8E0E8"),
                    ),
                ]
            )
        )

        story.append(separator)
        story.append(Spacer(1, 0.12 * cm))

    # Note generali della giornata
    if program.general_notes:

        story.append(Spacer(1, 0.15 * cm))

        story.append(
            Paragraph(
                "<b>NOTE GENERALI DELLA GIORNATA</b>",
                apartment_style,
            )
        )

        story.append(
            Paragraph(
                escape(program.general_notes).replace("\n", "<br/>"),
                notes_style,
            )
        )

    doc.build(story)

    response.write(buffer.getvalue())
    buffer.close()

    return response
