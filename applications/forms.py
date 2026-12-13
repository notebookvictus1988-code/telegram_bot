from django import forms
from .models import Application


class UnsignedPdfUploadForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ["unsigned_pdf"]

    def clean_unsigned_pdf(self):
        pdf_file = self.cleaned_data.get("unsigned_pdf")
        if not pdf_file:
            raise forms.ValidationError("PDF faylni tanlang.")

        filename = (pdf_file.name or "").lower()
        content_type = getattr(pdf_file, "content_type", "")

        if not filename.endswith(".pdf") and content_type != "application/pdf":
            raise forms.ValidationError("Faqat .pdf formatidagi fayl yuklash mumkin.")

        # PDF header (%PDF-) tekshiruvi
        pdf_file.seek(0)
        header = pdf_file.read(5)
        pdf_file.seek(0)
        if header != b"%PDF-":
            raise forms.ValidationError("Fayl yaroqli PDF hujjat emas.")

        return pdf_file