from io import BytesIO
from urllib.request import urlopen
from xml.sax.saxutils import escape, quoteattr

from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.text import slugify

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    KeepTogether,
)

from .models import Apartment


@staff_member_required
def apartment_pdf(request, apartment_id):

    apartment = get_object_or_404(Apartment, id=apartment_id)

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.2 * cm,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ApartmentTitle",
        parent=styles["Heading1"],
        fontSize=22,
        leading=26,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#183153"),
        spaceAfter=8,
    )

    subtitle_style = ParagraphStyle(
        "ApartmentSubtitle",
        parent=styles["Normal"],
        fontSize=12,
        leading=16,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#666666"),
        spaceAfter=12,
    )

    section_style = ParagraphStyle(
        "ApartmentSection",
        parent=styles["Heading2"],
        fontSize=15,
        leading=19,
        textColor=colors.HexColor("#183153"),
        spaceBefore=12,
        spaceAfter=7,
    )

    body_style = ParagraphStyle(
        "ApartmentBody",
        parent=styles["Normal"],
        fontSize=12,
        leading=17,
        spaceAfter=5,
    )

    button_style = ParagraphStyle(
        "ApartmentButton",
        parent=body_style,
        alignment=TA_CENTER,
        textColor=colors.white,
        fontSize=13,
        leading=18,
    )

    caption_style = ParagraphStyle(
        "ApartmentCaption",
        parent=body_style,
        alignment=TA_CENTER,
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#555555"),
    )

    story = []

    def safe_text(value):
        return escape(str(value or "")).replace("\n", "<br/>")

    def add_button(title, url, background):

        if not url:
            return

        if not url.lower().startswith(("https://", "http://")):
            return

        paragraph = Paragraph(
            f'<link href={quoteattr(url)} color="#FFFFFF">'
            f"<b>{safe_text(title)}</b></link>",
            button_style,
        )

        button = Table(
            [[paragraph]],
            colWidths=[17.4 * cm],
        )

        button.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(background)),
                    ("TOPPADDING", (0, 0), (-1, -1), 12),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )

        story.append(button)
        story.append(Spacer(1, 0.2 * cm))

    # INTESTAZIONE

    story.append(Paragraph("CLEANING BOOST", title_style))

    story.append(Paragraph("SCHEDA OPERATIVA IMMOBILE", subtitle_style))

    story.append(Paragraph(safe_text(apartment.name.upper()), title_style))

    story.append(Paragraph(f"<b>Codice:</b> {safe_text(apartment.code)}", body_style))

    story.append(
        Paragraph(
            f"<b>Tipologia:</b> " f"{safe_text(apartment.get_property_type_display())}",
            body_style,
        )
    )

    story.append(
        Paragraph(f"<b>Indirizzo:</b> {safe_text(apartment.address)}", body_style)
    )

    # GOOGLE MAPS

    if apartment.google_maps_url:

        add_button(
            "APRI POSIZIONE SU GOOGLE MAPS", apartment.google_maps_url, "#198754"
        )

    # CONFIGURAZIONE LETTI

    story.append(Paragraph("CAPIENZA E CONFIGURAZIONE LETTI", section_style))

    data = [
        ["Persone", "Matrimoniali", "Singoli"],
        [
            str(apartment.max_guests),
            str(apartment.double_beds),
            str(apartment.single_beds),
        ],
    ]

    beds_table = Table(
        data,
        colWidths=[5.8 * cm] * 3,
    )

    beds_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#183153")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#EDF3F8")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 11),
                ("FONTSIZE", (0, 1), (-1, 1), 20),
                ("TOPPADDING", (0, 0), (-1, -1), 12),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D5DFE8")),
            ]
        )
    )

    story.append(beds_table)

    # NOTE OPERATIVE

    if apartment.operational_notes:

        story.append(Paragraph("ISTRUZIONI E NOTE OPERATIVE", section_style))

        story.append(Paragraph(safe_text(apartment.operational_notes), body_style))

    # VIDEO E LINK

    links = apartment.links.all()

    if links.exists():

        story.append(Paragraph("VIDEO E COLLEGAMENTI UTILI", section_style))

        for item in links:

            if item.link_type == "video":
                title = f"GUARDA VIDEO - {item.title}"
                background = "#C0392B"
            else:
                title = item.title
                background = "#2471A3"

            add_button(title, item.url, background)

            if item.description:

                story.append(Paragraph(safe_text(item.description), body_style))

    # FOTOGRAFIE

    photos = apartment.photos.all()

    if photos.exists():

        story.append(Paragraph("DOCUMENTAZIONE FOTOGRAFICA", section_style))

        for photo in photos:

            try:

                photo_url = photo.image.build_url(
                    secure=True,
                    width=1200,
                    crop="limit",
                    quality="auto",
                    format="jpg",
                )

                with urlopen(photo_url, timeout=10) as response:
                    image_data = BytesIO(response.read(10 * 1024 * 1024))

                reader = ImageReader(image_data)
                width, height = reader.getSize()

                max_width = 17.4 * cm
                max_height = 12 * cm

                scale = min(max_width / width, max_height / height, 1)

                image_data.seek(0)

                image = Image(
                    image_data,
                    width=width * scale,
                    height=height * scale,
                )

                image.hAlign = "CENTER"

                photo_elements = [image]

                if photo.caption:

                    photo_elements.append(
                        Paragraph(safe_text(photo.caption), caption_style)
                    )

                photo_elements.append(Spacer(1, 0.4 * cm))

                story.append(KeepTogether(photo_elements))

            except Exception:

                story.append(
                    Paragraph(
                        "Fotografia temporaneamente non disponibile.", caption_style
                    )
                )

    # GENERAZIONE PDF

    doc.build(story)

    buffer.seek(0)

    filename = f"scheda_immobile_" f"{slugify(apartment.name) or apartment.id}.pdf"

    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")

    response["Content-Disposition"] = f'attachment; filename="{filename}"'

    buffer.close()

    return response
