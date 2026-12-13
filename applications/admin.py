from django.contrib import admin
from .models import Application, ApplicationFile


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "application_number",
        "tax_id",
        "phone",
        "connection_type",
        "status",
        "created_at",
    )
    list_filter = ("status", "connection_type", "doc_type")
    search_fields = ("application_number", "tax_id", "phone", "telegram_username")


@admin.register(ApplicationFile)
class ApplicationFileAdmin(admin.ModelAdmin):
    list_display = ("application", "kind", "uploaded_at")
    list_filter = ("kind",)