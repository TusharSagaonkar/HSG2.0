from django.db import models


class SocietyRegistrationDetails(models.Model):
    society = models.ForeignKey(
        "housing.Society", on_delete=models.CASCADE,
        related_name="registration_details",
    )
    member = models.ForeignKey(
        "housing.Member", on_delete=models.CASCADE, null=True, blank=True,
        related_name="registration_details",
    )
    registered_name = models.CharField(max_length=200, blank=True)
    registration_number = models.CharField(max_length=100, blank=True)
    registration_type = models.CharField(max_length=100, blank=True)
    registration_authority = models.CharField(max_length=200, blank=True)
    registrar_office = models.CharField(max_length=200, blank=True)
    registration_date = models.DateField(null=True, blank=True)
    certificate_number = models.CharField(max_length=100, blank=True)
    registered_state = models.CharField(max_length=150, blank=True)
    pan = models.CharField(max_length=20, blank=True)
    tan = models.CharField(max_length=20, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("society__name",)
        constraints = [
            models.UniqueConstraint(
                fields=("society",), condition=models.Q(member__isnull=True),
                name="unique_society_registration_details",
            ),
            models.UniqueConstraint(
                fields=("member",), condition=models.Q(member__isnull=False),
                name="unique_member_registration_details",
            ),
        ]

    def clean(self):
        super().clean()
        if self.member_id and self.member.society_id != self.society_id:
            from django.core.exceptions import ValidationError
            raise ValidationError({"member": "Member must belong to the selected society."})

    def __str__(self):
        return self.registration_number or f"Registration details — {self.society.name}"
