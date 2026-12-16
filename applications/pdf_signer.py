import base64
import binascii
from datetime import datetime
import hashlib
from pathlib import Path
import fitz  # PyMuPDF

BASE_DIR = Path(__file__).resolve().parent.parent
UNSIGNED_PDF_DIR = BASE_DIR / "unsigned_pdfs"


class SignatureError(Exception):
    """Imzo rasmi yoki PDF bilan bog'liq xatolik."""


def _decode_base64_png(signature_base64: str) -> bytes:
    if not isinstance(signature_base64, str) or not signature_base64:
        raise SignatureError("Imzo ma'lumoti bo'sh.")

    payload = signature_base64.split(",", 1)[1] if "," in signature_base64 else signature_base64
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise SignatureError("Imzo rasmi noto'g'ri formatda.") from exc

    # PNG signature bytes: \x89PNG\r\n\x1a\n
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise SignatureError("Faqat PNG formatidagi imzo qabul qilinadi.")

    return raw


def _fit_rect_keeping_aspect(target_rect: fitz.Rect, img_width: int, img_height: int) -> fitz.Rect:
    """Rasm nisbatini buzmasdan target_rect ichiga joylashtiradi."""
    if img_width <= 0 or img_height <= 0:
        return target_rect

    img_ratio = img_width / img_height
    box_ratio = target_rect.width / target_rect.height

    if img_ratio > box_ratio:
        new_w = target_rect.width
        new_h = new_w / img_ratio
        y0 = target_rect.y0 + (target_rect.height - new_h) / 2
        return fitz.Rect(target_rect.x0, y0, target_rect.x1, y0 + new_h)

    new_h = target_rect.height
    new_w = new_h * img_ratio
    x0 = target_rect.x0 + (target_rect.width - new_w) / 2
    return fitz.Rect(x0, target_rect.y0, x0 + new_w, target_rect.y1)


def generate_unsigned_pdf(application, output_dir: Path | str | None = None) -> tuple[str, str]:
    """
    Ariza bo'yicha imzolanmagan PDF yaratadi, `unsigned_pdfs` papkasiga saqlaydi
    va (fayl yo'li, SHA-256 hash) qaytaradi.
    """
    target_dir = Path(output_dir) if output_dir else UNSIGNED_PDF_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    app_number = (
        getattr(application, "number", None)
        or getattr(application, "app_number", None)
        or getattr(application, "application_number", None)
        or str(application.pk)
    )
    file_path = target_dir / f"{app_number}_unsigned.pdf"

    doc = fitz.open()
    try:
        page = doc.new_page(width=595, height=842)  # A4 o'lchami (pt)
        x = 50
        y = 70

        lines = [
            "ARIZA / HUJJAT (IMZOLANMAGAN NUSXA)",
            f"Ariza raqami: {app_number}",
            f"STIR / JSHSHIR: {getattr(application, 'inn_pinfl', '-')}",
            f"Telefon: {getattr(application, 'phone', '-')}",
            f"Ulanish turi: {getattr(application, 'connection_type', '-')}",
            f"Hujjat turi: {getattr(application, 'doc_type', '-')}",
            f"Lokatsiya: {getattr(application, 'latitude', '-')}, {getattr(application, 'longitude', '-')}",
            "",
            "Imzo:",
            "Sana:",
        ]

        for line in lines:
            if line:
                page.insert_text(fitz.Point(x, y), line, fontsize=11, color=(0, 0, 0))
            y += 26

        doc.save(str(file_path))
    finally:
        doc.close()

    pdf_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
    return str(file_path), pdf_hash


def attach_signature_to_pdf(
    unsigned_pdf_path: str,
    signature_base64: str,
    output_pdf_path: str,
    signature_png_path: str,
    page_number: int = -1,
) -> str:
    """
    Imzoni PNG ko'rinishida saqlaydi, PDF ichidagi 'Imzo' maydoniga nisbatini saqlab qo'yadi
    va 'Sana' maydoniga joriy sanani yozadi.
    """
    img_bytes = _decode_base64_png(signature_base64)

    sig_path = Path(signature_png_path)
    out_path = Path(output_pdf_path)
    sig_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # PyMuPDF orqali rasm o'lchamini tekshirish
    sig_pix = fitz.Pixmap(img_bytes)
    if sig_pix.width < 20 or sig_pix.height < 10:
        raise SignatureError("Imzo juda kichik yoki bo'sh.")

    sig_path.write_bytes(img_bytes)

    doc = fitz.open(unsigned_pdf_path)
    try:
        if len(doc) == 0:
            raise SignatureError("PDF hujjat bo'sh.")

        page = doc[page_number]

        imzo_rects = page.search_for("Imzo:")
        sana_rects = page.search_for("Sana:")

        if imzo_rects:
            r = imzo_rects[0]
            box = fitz.Rect(r.x1 + 10, r.y0 - 16, r.x1 + 145, r.y1 + 18)
        else:
            box = fitz.Rect(350, 680, 490, 725)

        fitted_rect = _fit_rect_keeping_aspect(box, sig_pix.width, sig_pix.height)
        page.insert_image(fitted_rect, filename=str(sig_path))

        today_str = datetime.now().strftime("%d.%m.%Y")
        if sana_rects:
            sr = sana_rects[0]
            date_point = fitz.Point(sr.x1 + 10, sr.y1 - 2)
        else:
            date_point = fitz.Point(120, 710)

        page.insert_text(date_point, today_str, fontsize=11, color=(0, 0, 0))
        doc.save(str(out_path))
    finally:
        doc.close()

    return str(out_path)