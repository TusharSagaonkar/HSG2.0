from django.db import transaction
from societies.models import SocietyDocumentType, UniversalDocument


def save_uploaded_documents(form, target, uploaded_by, society=None):
    """Save files from the reusable document upload form to a model record."""
    target_society = society or getattr(target, "society", None)
    if target_society is None and target._meta.label_lower == "housing.society":
        target_society = target

    new_name = form.cleaned_data.get("new_document_type", "").strip()
    resolved_name = form.cleaned_data.get("resolved_document_name", "")
    if new_name and target_society:
        existing_type = SocietyDocumentType.objects.filter(
            society=target_society,
            form_key=form.form_key,
            name__iexact=new_name,
        ).first()
        if existing_type is None:
            SocietyDocumentType.objects.create(
                society=target_society,
                form_key=form.form_key,
                name=new_name,
                created_by=uploaded_by,
            )
    if not form.cleaned_data.get("files"):
        return []

    documents = []
    with transaction.atomic():
        for uploaded_file in form.cleaned_data["files"]:
            document = UniversalDocument(
                society=target_society,
                uploaded_by=uploaded_by,
                document_name=resolved_name,
                content_object=target,
                file=uploaded_file,
                original_filename=uploaded_file.name[:255],
                content_mime_type=getattr(uploaded_file, "content_type", "") or "",
                file_size=uploaded_file.size,
            )
            document.full_clean()
            document.save()
            documents.append(document)
    return documents
