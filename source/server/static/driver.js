"use strict";
// Điện thoại đóng vai một xe: gửi vị trí mỗi giây, máy chủ trả về cảnh báo đang hiệu lực.

function distanceM(a, b) {
  const east = (b.lon - a.lon) * 111320 * Math.cos(a.lat * Math.PI / 180);
  return Math.hypot(east, (b.lat - a.lat) * 111320);
}

function bearingDeg(a, b) {
  const east = (b.lon - a.lon) * Math.cos(a.lat * Math.PI / 180);
  return (Math.atan2(east, b.lat - a.lat) * 180 / Math.PI + 360) % 360;
}

// Nhiều trình duyệt trả speed/heading = null: tính từ vị trí cách đó ít nhất 8 m hoặc 3 giây.
function motion(state, fix) {
  let { ref, speed_kmh, heading_deg } = state || { ref: fix, speed_kmh: 0, heading_deg: 0 };
  const moved = distanceM(ref, fix), seconds = (fix.t - ref.t) / 1000;
  if (seconds > 0 && (moved >= 8 || seconds >= 3)) {
    speed_kmh = moved >= 5 ? moved / seconds * 3.6 : 0;
    if (moved >= 5) heading_deg = bearingDeg(ref, fix);
    ref = fix;
  }
  if (Number.isFinite(fix.speed)) speed_kmh = fix.speed * 3.6;
  if (Number.isFinite(fix.heading)) heading_deg = fix.heading;
  return { ref, speed_kmh: Math.min(speed_kmh, 300), heading_deg };
}

// Vị trí cũ hơn mức này coi như mất GPS: gửi lại nó sẽ báo "đường ổn" cho chỗ đã đi qua
const GPS_MAX_AGE_MS = 5000;

if (typeof module !== "undefined") module.exports = { motion };

if (typeof document !== "undefined") {
  const $ = (id) => document.getElementById(id);
  let id = localStorage.getItem("roadguard-phone");
  if (!id) {
    id = "DT-" + Math.random().toString(36).slice(2, 8);
    localStorage.setItem("roadguard-phone", id);
  }
  $("device").textContent = "Mã điện thoại: " + id;

  let watch = null, timer = null, state = null, latest = null, fixAt = 0, busy = false, shown = null, audio = null;

  function show(message, status, warning) {
    $("message").textContent = message;
    $("status").textContent = status;
    document.body.className = warning ? (warning.confirmed ? "warn confirmed" : "warn") : "";
  }

  function beep() {
    if (navigator.vibrate) navigator.vibrate([400, 150, 400]);
    if (!audio) return;
    for (const at of [0, 0.3]) {
      const tone = audio.createOscillator();
      tone.frequency.value = 880;
      tone.connect(audio.destination);
      tone.start(audio.currentTime + at);
      tone.stop(audio.currentTime + at + 0.2);
    }
  }

  function onPosition(p) {
    const c = p.coords;
    const fix = { lat: c.latitude, lon: c.longitude, speed: c.speed, heading: c.heading, t: p.timestamp };
    state = motion(state, fix);
    fixAt = Date.now();
    latest = { lat: fix.lat, lon: fix.lon, speed_kmh: state.speed_kmh, heading_deg: state.heading_deg };
  }

  function gpsLost() {
    if (Date.now() - fixAt <= GPS_MAX_AGE_MS) return false;
    shown = null;      // có GPS lại mà vẫn còn điểm nguy hiểm thì kêu lại
    show("Mất GPS", "Không có vị trí mới, cảnh báo đang tạm ngừng.");
    return true;
  }

  async function send() {
    if (!latest || gpsLost() || busy) return;
    busy = true;
    try {
      const r = await fetch(`/api/drive/${id}/heartbeat`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...latest, sent_at: Date.now() }), signal: AbortSignal.timeout(5000)
      });
      if (!r.ok) throw new Error(r.status);
      const { warning } = await r.json();
      if (watch === null || gpsLost()) return;
      const speed = `Tốc độ ${Math.round(latest.speed_kmh)} km/h`;
      show(warning ? "⚠ " + warning.message : "Đường phía trước ổn", speed, warning);
      if (warning && warning.hazard_id !== shown) beep();
      shown = warning ? warning.hazard_id : null;
    } catch {
      if (watch !== null) show("Mất kết nối", "Không gửi được vị trí tới máy chủ, đang thử lại.");
    } finally {
      busy = false;
    }
  }

  // Giữ màn hình sáng; trình duyệt tự nhả khi chuyển ứng dụng nên phải xin lại
  async function keepAwake() {
    try { await navigator.wakeLock.request("screen"); } catch { /* máy không hỗ trợ */ }
  }
  document.addEventListener("visibilitychange", () => {
    if (watch !== null && document.visibilityState === "visible") keepAwake();
  });

  function stop(message, status) {
    navigator.geolocation.clearWatch(watch);
    clearInterval(timer);
    watch = latest = state = shown = null;
    $("start").textContent = "Bắt đầu";
    show(message, status);
  }

  $("start").onclick = () => {
    if (watch !== null) return stop("Đã dừng", "Bấm Bắt đầu để nhận cảnh báo.");
    if (!window.isSecureContext || !navigator.geolocation) {
      return show("Không lấy được vị trí", "Trình duyệt chỉ cho định vị khi mở bằng HTTPS hoặc localhost.");
    }
    const Audio = window.AudioContext || window.webkitAudioContext;
    audio = audio || (Audio && new Audio());    // tạo trong lúc bấm nút thì trình duyệt mới cho phát
    keepAwake();
    show("Đang tìm vị trí…", "Ra chỗ thoáng để GPS bắt nhanh hơn.");
    $("start").textContent = "Dừng";
    watch = navigator.geolocation.watchPosition(onPosition, (e) => {
      if (e.code === e.PERMISSION_DENIED) stop("Bị từ chối vị trí", "Cho phép truy cập vị trí rồi bấm lại.");
    }, { enableHighAccuracy: true, maximumAge: 1000 });
    timer = setInterval(send, 1000);
  };
}
