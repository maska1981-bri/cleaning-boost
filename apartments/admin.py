from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import Apartment, ApartmentPhoto, ApartmentLink


class ApartmentPhotoInline(admin.TabularInline):
    model = ApartmentPhoto
    extra = 1
    fields = ("image", "caption", "created_at")
    readonly_fields = ("created_at",)


class ApartmentLinkInline(admin.TabularInline):
    model = ApartmentLink
    extra = 1
    fields = (
        "title",
        "link_type",
        "url",
        "description",
        "position",
    )


@admin.register(Apartment)
class ApartmentAdmin(admin.ModelAdmin):
    inlines = [ApartmentPhotoInline, ApartmentLinkInline]

    readonly_fields = ("pdf_button",)

    list_display = (
        "code",
        "name",
        "pdf_button",
        "customer",
        "property_type",
        "is_active",
        "default_cleaning_cost",
        "default_fixed_kit_cost",
        "default_per_person_kit_cost",
        "default_double_bed_cost",
        "default_single_bed_cost",
        "default_mat_cost",
        "default_extra_cost",
    )

    list_filter = (
        "property_type",
        "is_active",
        "customer",
    )

    search_fields = (
        "code",
        "name",
        "address",
        "customer__name",
        "customer__company_name",
    )

    fields = (
        "pdf_button",
        "customer",
        ("code", "name"),
        ("property_type", "is_active"),
        "address",
        ("max_guests", "double_beds", "single_beds"),
        "google_maps_url",
        "operational_notes",
        ("default_cleaning_cost", "default_fixed_kit_cost"),
        ("default_per_person_kit_cost", "default_double_bed_cost"),
        ("default_single_bed_cost", "default_mat_cost"),
        "default_extra_cost",
    )

    @admin.display(description="Scheda immobile")
    def pdf_button(self, obj):

        if not obj or not obj.pk:
            return "Salva prima l'immobile."

        url = reverse("apartments:apartment_pdf", args=[obj.pk])

        return format_html(
            '<a href="{}" style="'
            "display:inline-block;"
            "background:#198754;"
            "color:#ffffff;"
            "padding:10px 16px;"
            "border-radius:6px;"
            "text-decoration:none;"
            "font-weight:bold;"
            "white-space:nowrap;"
            '">📄 Crea scheda immobile PDF</a>',
            url,
        )


@admin.register(ApartmentPhoto)
class ApartmentPhotoAdmin(admin.ModelAdmin):
    list_display = ("apartment", "caption", "created_at")
    list_filter = ("apartment",)
    search_fields = ("apartment__name", "apartment__code", "caption")


@admin.register(ApartmentLink)
class ApartmentLinkAdmin(admin.ModelAdmin):
    list_display = (
        "apartment",
        "title",
        "link_type",
        "position",
    )

    list_filter = (
        "link_type",
        "apartment",
    )

    search_fields = (
        "apartment__name",
        "apartment__code",
        "title",
        "description",
    )
