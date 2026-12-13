import base64
import binascii
from datetime import datetime
from pathlib import Path
import fitz  # PyMuPDF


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