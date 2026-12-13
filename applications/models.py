import hashlib
from django.db import models


class Application(models.Model):
    class ConnectionType(models.TextChoices):
        NEW_BRANCH = "new_branch", "Yangi savdo shoxobchasi"
        EXTRA_CASH = "extra_cash", "Mavjud shoxobchaga qo‘shimcha virtual kassa"

    class DocType(models.TextChoices):
        CADASTRE = "cadastre", "Kadastr"
        LEASE = "lease", "Ijara shartnomasi"

    class Status(models.TextChoices):
        NEW = "new", "Yangi"
        PENDING_SIGN = "pending_sign", "Imzo kutilmoqda"
        SIGNED = "signed", "Imzolangan"

    application_number = models.CharField(max_length=32, unique=True)
    telegram_user_id = models.BigIntegerField(db_index=True)
    telegram_username = models.CharField(max_length=128, blank=True, null=True)

    tax_id = models.CharField(max_length=14)
    phone = models.CharField(max_length=32)
    connection_type = models.CharField(max_length=20, choices=ConnectionType.choices)
    doc_type = models.CharField(max_length=20, choices=DocType.choices, blank=True, null=True)

    latitude = models.FloatField(blank=True, null=True)
    longitude = models.FloatField(blank=True, null=True)

    unsigned_pdf = models.FileField(upload_to="unsigned_pdfs/", blank=True, null=True)
    pdf_hash = models.CharField(max_length=64, blank=True, null=True)
    signed_pdf = models.FileField(upload_to="signed_pdfs/", blank=True, null=True)
    signed_at = models.DateTimeField(blank=True, null=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)

    @staticmethod
    def compute_file_hash(file_field) -> str | None:
        if not file_field:
            return None
        file_field.seek(0)
        hasher = hashlib.sha256()
        for chunk in file_field.chunks():
            hasher.update(chunk)
        file_field.seek(0)
        return hasher.hexdigest()

    def save(self, *args, **kwargs):
        new_hash = self.compute_file_hash(self.unsigned_pdf)
        if new_hash and new_hash != self.pdf_hash:
            self.pdf_hash = new_hash
            # Agar PDF matni o'zgartirilib qayta yuklansa, eski imzo bekor qilinadi
            if self.pk and self.status == self.Status.SIGNED:
                self.signed_pdf = None
                self.signed_at = None
                self.status = self.Status.PENDING_SIGN
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.application_number} ({self.tax_id})"


class ApplicationFile(models.Model):
    class FileKind(models.TextChoices):
        CADASTRE_1 = "cadastre_1", "Kadastr - 1-bet"
        CADASTRE_2 = "cadastre_2", "Kadastr - 2-bet"
        LEASE_DOC = "lease_doc", "Ijara shartnomasi"

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="files")
    kind = models.CharField(max_length=20, choices=FileKind.choices)
    file = models.FileField(upload_to="docs/")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.application.application_number} — {self.get_kind_display()}"