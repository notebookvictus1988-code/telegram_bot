const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
if (tg) {
  tg.ready();
  tg.expand();
}

const params = new URLSearchParams(window.location.search);
const appId = params.get("app_id");
const pdfUrl = params.get("pdf_url");
const pdfHash = params.get("pdf_hash");

const metaInfo = document.getElementById("metaInfo");
const pdfFrame = document.getElementById("pdfFrame");
const pdfWarning = document.getElementById("pdfWarning");
const canvas = document.getElementById("signatureCanvas");
const ctx = canvas.getContext("2d", { willReadFrequently: true });
const clearBtn = document.getElementById("clearBtn");
const submitBtn = document.getElementById("submitBtn");
const errorBox = document.getElementById("errorBox");

let isDrawing = false;
let strokeCount = 0;

function showError(message) {
  errorBox.textContent = message;
  errorBox.classList.remove("hidden");
}

function hideError() {
  errorBox.textContent = "";
  errorBox.classList.add("hidden");
}

function initViewer() {
  if (!appId) {
    metaInfo.textContent = "Ariza ID ko‘rsatilmagan";
    showError("Noto‘g‘ri havola: app_id topilmadi.");
    return;
  }

  metaInfo.textContent = `Ariza #${appId}`;

  if (pdfUrl) {
    pdfFrame.src = pdfUrl;
  } else {
    pdfFrame.classList.add("hidden");
    pdfWarning.classList.remove("hidden");
  }
}

function setupCanvas() {
  const ratio = Math.max(window.devicePixelRatio || 1, 1);
  const width = canvas.clientWidth || 300;
  const height = canvas.clientHeight || 170;

  canvas.width = Math.floor(width * ratio);
  canvas.height = Math.floor(height * ratio);

  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.lineWidth = 2.6;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.strokeStyle = "#0f172a";

  strokeCount = 0;
  submitBtn.disabled = true;
}

function getPointerPos(event) {
  const rect = canvas.getBoundingClientRect();
  const point = event.touches && event.touches.length > 0 ? event.touches[0] : event;
  return {
    x: point.clientX - rect.left,
    y: point.clientY - rect.top,
  };
}

function hasDrawnPixels() {
  const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
  // Проверяем наличие непрозрачных пикселей (альфа-канал > 20)
  for (let i = 3; i < pixels.length; i += 4) {
    if (pixels[i] > 20) {
      return true;
    }
  }
  return false;
}

function updateSubmitState() {
  const valid = strokeCount > 0 && hasDrawnPixels();
  submitBtn.disabled = !valid;
}

function handleStart(event) {
  if (event.cancelable) {
    event.preventDefault();
  }
  hideError();
  isDrawing = true;
  const pos = getPointerPos(event);
  ctx.beginPath();
  ctx.moveTo(pos.x, pos.y);
}

function handleMove(event) {
  if (!isDrawing) return;
  if (event.cancelable) {
    event.preventDefault();
  }
  const pos = getPointerPos(event);
  ctx.lineTo(pos.x, pos.y);
  ctx.stroke();
  strokeCount += 1;
  updateSubmitState();
}

function handleEnd() {
  if (!isDrawing) return;
  isDrawing = false;
  ctx.closePath();
  updateSubmitState();
}

clearBtn.addEventListener("click", () => {
  hideError();
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  strokeCount = 0;
  submitBtn.disabled = true;
});

submitBtn.addEventListener("click", async () => {
  hideError();

  if (!appId) {
    showError("Ariza ID topilmadi.");
    return;
  }

  if (strokeCount === 0 || !hasDrawnPixels()) {
    submitBtn.disabled = true;
    showError("Iltimos, avval imzo chizing.");
    return;
  }

  const initData = tg ? tg.initData : "";
  if (!initData) {
    showError("Telegram sessiya ma’lumotlari (initData) topilmadi.");
    return;
  }

  submitBtn.disabled = true;
  const originalText = submitBtn.textContent;
  submitBtn.textContent = "Yuborilmoqda...";

  try {
    const signatureBase64 = canvas.toDataURL("image/png");
    const response = await fetch(`/api/applications/${encodeURIComponent(appId)}/sign/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        init_data: initData,
        pdf_hash: pdfHash || "",
        signature_image: signatureBase64,
      }),
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.ok) {
      showError(data.error || "Imzolashda xatolik yuz berdi.");
      submitBtn.textContent = originalText;
      updateSubmitState();
      return;
    }

    if (tg && typeof tg.showAlert === "function") {
      tg.showAlert("Ariza muvaffaqiyatli imzolandi!", () => {
        tg.close();
      });
    } else {
      alert("Ariza muvaffaqiyatli imzolandi!");
    }
  } catch (err) {
    showError("Server bilan bog‘lanib bo‘lmadi. Qayta urinib ko‘ring.");
    submitBtn.textContent = originalText;
    updateSubmitState();
  }
});

canvas.addEventListener("touchstart", handleStart, { passive: false });
canvas.addEventListener("touchmove", handleMove, { passive: false });
canvas.addEventListener("touchend", handleEnd);
canvas.addEventListener("touchcancel", handleEnd);

canvas.addEventListener("mousedown", handleStart);
window.addEventListener("mousemove", handleMove);
window.addEventListener("mouseup", handleEnd);

window.addEventListener("resize", () => {
  setupCanvas();
});

initViewer();
setupCanvas();