from django.conf import settings
from django.db import models


class SocietyDocumentType(models.Model):
    """A document label added to one society's choices for a specific form."""

    class FormKey(models.TextChoices):
        MEMBER = "MEMBER", "Member form"
        SOCIETY = "SOCIETY", "Society form"

    society = models.ForeignKey(
        "housing.Society", on_delete=models.CASCADE,
        related_name="document_types",
    )
    form_key = models.CharField(max_length=20, choices=FormKey.choices)
    name = models.CharField(max_length=100)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="created_document_types",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("society", "form_key", "name"),
                name="unique_society_document_type_per_form",
            )
        ]

    def __str__(self):
        return self.name
