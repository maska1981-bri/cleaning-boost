from django.urls import path
from . import views

app_name = "apartments"

urlpatterns = [
    path(
        "<int:apartment_id>/pdf/",
        views.apartment_pdf,
        name="apartment_pdf",
    ),
]
