from django.urls import path

from . import views

urlpatterns = [
    path(
        "",
        views.work_program_list,
        name="work_program_list",
    ),
    path(
        "genera/",
        views.generate_work_program,
        name="generate_work_program",
    ),
    path(
        "<int:program_id>/",
        views.work_program_detail,
        name="work_program_detail",
    ),
    path(
        "<int:program_id>/aggiorna-prenotazioni/",
        views.update_booking_data,
        name="update_booking_data",
    ),
    path(
        "<int:program_id>/pdf/",
        views.download_work_program_pdf,
        name="download_work_program_pdf",
    ),
]
