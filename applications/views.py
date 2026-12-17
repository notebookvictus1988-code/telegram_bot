import hashlib
import hmac
import json
import time
from pathlib import Path
from urllib.parse import parse_qsl

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .forms import UnsignedPdfUploadForm
from .models import Application
from .pdf_signer import SignatureError, attach_signature_to_pdf, generate_unsigned_pdf

from django.core.files import File


MAX_INIT_DATA_AGE_SECONDS = 86400  # 24 часа


class OperatorLoginView(LoginView):
    template_name = "applications/login.html"


class OperatorLogoutView(LogoutView):
    pass


def _is_operator(user) -> bool:
    return bool(user and user.is_authenticated and (user.is_staff or user.is_superuser))


def _user_can_access_application(user, application: Application) -> bool:
    if not user or not user.is_authenticated:
        return False
    if _is_operator(user):
        return True

    if getattr(application, "user_id", None) is not None and application.user_id == user.id:
        return True

    user_tg_id = getattr(user, "telegram_user_id", None) or getattr(user, "telegram_id", None)
    app_tg_id = getattr(application, "telegram_user_id", None)
    if user_tg_id is not None and app_tg_id is not None and str(user_tg_id) == str(app_tg_id):
        return True

    user_phone = getattr(user, "phone", None) or getattr(user, "phone_number", None)
    app_phone = getattr(application, "phone", None) or getattr(application, "phone_number", None)
    if user_phone and app_phone and str(user_phone).strip() == str(app_phone).strip():
        return True

    return False


@login_required
def application_list_view(request):
    status_filter = request.GET.get("status", "").strip()

    if _is_operator(request.user):
        qs = Application.objects.order_by("-created_at")
    else:
        # Oddiy foydalanuvchi faqat o'z arizalarini ko'radi
        if getattr(Application, "user", None) is not None:
            qs = Application.objects.filter(user=request.user).order_by("-created_at")
        elif getattr(request.user, "telegram_user_id", None) is not None:
            qs = Application.objects.filter(
                telegram_user_id=request.user.telegram_user_id
            ).order_by("-created_at")
        else:
            qs = Application.objects.none()

    if status_filter in dict(Application.Status.choices):
        qs = qs.filter(status=status_filter)

    return render(
        request,
        "applications/application_list.html",
        {
            "applications": qs,
            "current_status": status_filter,
            "statuses": Application.Status.choices,
            "is_operator": _is_operator(request.user),
        },
    )


@login_required
def application_detail_view(request, app_id: int):
    application = get_object_or_404(Application, id=app_id)
    if not _user_can_access_application(request.user, application):
        raise PermissionDenied("Sizda ushbu arizani ko‘rish huquqi yo‘q.")

    _ensure_unsigned_pdf(application)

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
            "is_operator": _is_operator(request.user),
        },
    )

def _ensure_unsigned_pdf(application: Application) -> None:
    if application.unsigned_pdf and getattr(application, "pdf_hash", None):
        return

    pdf_path, pdf_hash = generate_unsigned_pdf(application)

    field = application._meta.get_field("unsigned_pdf")
    if field.get_internal_type() == "FileField":
        with open(pdf_path, "rb") as f:
            application.unsigned_pdf.save(Path(pdf_path).name, File(f), save=False)
    else:
        application.unsigned_pdf = pdf_path

    if hasattr(application, "pdf_hash"):
        application.pdf_hash = pdf_hash

    application.save()
    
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
        _ensure_unsigned_pdf(application)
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