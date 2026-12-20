import os
import uuid

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models


DOCUMENT_EXTENSIONS = (
    "pdf", "jpg", "jpeg", "png", "gif", "webp", "bmp", "tif", "tiff",
    "zip", "txt", "csv", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
    "rtf", "odt", "ods", "odp", "json", "xml",
)


def universal_document_upload_to(instance, filename):
    extension = os.path.splitext(filename)[1].lower()
    society_part = f"society-{instance.society_id}" if instance.society_id else "personal"
    return f"documents/{society_part}/{uuid.uuid4().hex}{extension}"


class UniversalDocument(models.Model):
    """A society-scoped upload that can be attached to any model record."""

    society = models.ForeignKey(
        "housing.Society", on_delete=models.CASCADE, null=True, blank=True,
        related_name="universal_documents",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="uploaded_documents",
    )
    document_name = models.CharField(max_length=255)
    content_type = models.ForeignKey(ContentType, on_delete=models.PROTECT)
    object_id = models.CharField(max_length=64)
    content_object = GenericForeignKey("content_type", "object_id")
    file = models.FileField(
        upload_to=universal_document_upload_to,
        validators=[FileExtensionValidator(allowed_extensions=DOCUMENT_EXTENSIONS)],
    )
    original_filename = models.CharField(max_length=255)
    content_mime_type = models.CharField(max_length=150, blank=True)
    file_size = models.PositiveBigIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-uploaded_at", "-id")
        indexes = [models.Index(fields=("society", "content_type", "object_id"))]

    def clean(self):
        super().clean()
        target = self.content_object
        if target is None:
            return
        target_society_id = getattr(target, "society_id", None)
        if target_society_id is None and target._meta.label_lower == "housing.society":
            target_society_id = target.pk
        if self.society_id and target_society_id and self.society_id != target_society_id:
            raise ValidationError({"society": "Document and linked record must belong to the same society."})

    def save(self, *args, **kwargs):
        if self.file and not self.file_size:
            self.file_size = self.file.size
        if self.file and not self.original_filename:
            self.original_filename = os.path.basename(self.file.name)
        if self.file and not self.content_mime_type:
            self.content_mime_type = getattr(self.file, "content_type", "") or ""
        super().save(*args, **kwargs)

    def __str__(self):
        return self.document_name
