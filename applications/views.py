import hashlib
import hmac
import json
import time
from pathlib import Path
from urllib.parse import parse_qsl

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .forms import UnsignedPdfUploadForm
from .models import Application
from .pdf_signer import SignatureError, attach_signature_to_pdf

MAX_INIT_DATA_AGE_SECONDS = 86400  # 24 часа


class OperatorLoginView(LoginView):
    template_name = "applications/login.html"


class OperatorLogoutView(LogoutView):
    pass


@login_required
def application_list_view(request):
    status_filter = request.GET.get("status", "").strip()
    qs = Application.objects.order_by("-created_at")
    if status_filter in dict(Application.Status.choices):
        qs = qs.filter(status=status_filter)

    return render(
        request,
        "applications/application_list.html",
        {
            "applications": qs,
            "current_status": status_filter,
            "statuses": Application.Status.choices,
        },
    )


@login_required
def application_detail_view(request, app_id: int):
    application = get_object_or_404(Application, id=app_id)
    if request.method == "POST":
        form = UnsignedPdfUploadForm(request.POST, request.FILES, instance=application)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.status = Application.Status.PENDING_SIGN
            obj.save()
            return redirect("application_detail", app_id=application.id)
    else:
        form = UnsignedPdfUploadForm(instance=application)

    return render(
        request,
        "applications/application_detail.html",
        {
            "application": application,
            "form": form,
        },
    )


def mini_app_view(request):
    app_number = (request.GET.get("app_number") or "").strip()
    raw_app_id = (request.GET.get("app_id") or "").strip()

    application = None
    if app_number:
        application = Application.objects.filter(application_number=app_number).first()
    elif raw_app_id.isdigit():
        application = Application.objects.filter(id=int(raw_app_id)).first()

    pdf_url = ""
    pdf_hash = ""
    resolved_app_id = raw_app_id
    resolved_app_number = app_number

    if application:
        resolved_app_id = str(application.id)
        resolved_app_number = getattr(application, "application_number", "") or app_number
        pdf_hash = getattr(application, "pdf_hash", "") or ""
        if application.unsigned_pdf:
            pdf_url = application.unsigned_pdf.url

    return render(
        request,
        "index.html",
        {
            "application": application,
            "app_id": resolved_app_id,
            "app_number": resolved_app_number,
            "pdf_url": pdf_url,
            "pdf_hash": pdf_hash,
        },
    )

def _find_static_asset(filename: str) -> Path:
    base_dir = Path(settings.BASE_DIR)
    candidates = [
        base_dir / "applications" / filename,
        base_dir / "applications" / "static" / "applications" / filename,
        base_dir / "applications" / "static" / filename,
        base_dir / "static" / filename,
        base_dir / filename,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise Http404(f"Файл {filename} не найден")


def mini_app_js(request):
    file_path = _find_static_asset("app.js")
    return FileResponse(open(file_path, "rb"), content_type="application/javascript; charset=utf-8")


def mini_app_css(request):
    try:
        file_path = _find_static_asset("styles.css")
    except Http404:
        file_path = _find_static_asset("styless.css")
    return FileResponse(open(file_path, "rb"), content_type="text/css; charset=utf-8")


def verify_telegram_init_data(init_data: str, bot_token: str) -> dict | None:
    if not init_data or not bot_token:
        return None

    try:
        parsed = dict(parse_qsl(init_data, strict_parsing=True))
    except ValueError:
        return None

    received_hash = parsed.pop("hash", None)
    if not received_hash:
        return None

    auth_date_raw = parsed.get("auth_date")
    if auth_date_raw:
        try:
            auth_ts = int(auth_date_raw)
            if int(time.time()) - auth_ts > MAX_INIT_DATA_AGE_SECONDS:
                return None
        except ValueError:
            return None

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    calculated_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        return None

    raw_user = parsed.get("user")
    if not raw_user:
        return None

    try:
        user_obj = json.loads(raw_user)
    except json.JSONDecodeError:
        return None

    return user_obj if isinstance(user_obj, dict) else None


@csrf_exempt
def sign_application_api(request, app_id: int):
    if request.method != "POST":
        return JsonResponse({"error": "Разрешён только POST-запрос"}, status=405)

    try:
        body = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Некорректный JSON-формат"}, status=400)

    init_data = body.get("init_data", "")
    client_pdf_hash = body.get("pdf_hash", "")
    signature_image = body.get("signature_image", "")

    tg_user = verify_telegram_init_data(init_data, settings.BOT_TOKEN)
    if not tg_user or "id" not in tg_user:
        return JsonResponse({"error": "Данные Telegram не прошли проверку"}, status=403)

    application = get_object_or_404(Application, id=app_id)

    if application.telegram_user_id != tg_user["id"]:
        return JsonResponse({"error": "Подписать эту заявку может только её владелец"}, status=403)

    if not signature_image or not isinstance(signature_image, str):
        return JsonResponse({"error": "Подпись не нарисована"}, status=400)

    if not application.unsigned_pdf or not application.pdf_hash:
        return JsonResponse({"error": "К заявке не прикреплён PDF-документ для подписи"}, status=400)

    if application.pdf_hash != client_pdf_hash:
        return JsonResponse(
            {"error": "Текст документа обновлён. Откройте свежую копию PDF и подпишите заново."},
            status=409,
        )

    signed_rel_path = f"signed_pdfs/app_{application.id}_signed.pdf"
    sig_rel_path = f"signatures/app_{application.id}_sig.png"

    try:
        attach_signature_to_pdf(
            unsigned_pdf_path=application.unsigned_pdf.path,
            signature_base64=signature_image,
            output_pdf_path=f"{settings.MEDIA_ROOT}/{signed_rel_path}",
            signature_png_path=f"{settings.MEDIA_ROOT}/{sig_rel_path}",
        )
    except SignatureError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    application.signed_pdf.name = signed_rel_path
    application.signed_at = timezone.now()
    application.status = Application.Status.SIGNED
    application.save(update_fields=["signed_pdf", "signed_at", "status"])

    return JsonResponse({"ok": True, "message": "Заявка успешно подписана"})