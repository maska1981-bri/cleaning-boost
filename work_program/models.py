from django.db import models

from cleanings.models import Cleaning
from employees.models import Employee


class WorkProgram(models.Model):
    date = models.DateField(
        unique=True,
        verbose_name="Data programma",
    )

    general_notes = models.TextField(
        blank=True,
        verbose_name="Note generali",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date"]
        verbose_name = "Programma lavori"
        verbose_name_plural = "Programmi lavori"

    def __str__(self):
        return f"Programma lavori - {self.date}"


class WorkProgramEntry(models.Model):
    program = models.ForeignKey(
        WorkProgram,
        on_delete=models.CASCADE,
        related_name="entries",
    )

    cleaning = models.ForeignKey(
        Cleaning,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="work_program_entries",
    )

    employees = models.ManyToManyField(
        Employee,
        blank=True,
        related_name="work_program_entries",
    )

    people_count = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Numero ospiti",
    )

    double_beds = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Letti matrimoniali",
    )

    single_beds = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Letti singoli",
    )

    notes = models.TextField(
        blank=True,
        verbose_name="Note pulizia",
    )

    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        verbose_name = "Pulizia nel programma"
        verbose_name_plural = "Pulizie nel programma"

    def __str__(self):
        return f"{self.program.date} - Pulizia {self.cleaning_id}"
