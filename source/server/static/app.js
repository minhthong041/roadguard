const TYPE = { pothole: "Ổ gà", speed_bump: "Gờ giảm tốc", bad_road: "Đường xấu" };
const LETTER = { pothole: "O", speed_bump: "G", bad_road: "X" };
const STATUS = { pending: "Chờ thêm xe", suspect: "Nghi ngờ, chờ thêm xe", confirmed: "Đã xác nhận",
  rejected: "Báo nhầm", fixed: "Đã sửa", expired: "Hết hiệu lực" };
const VEHICLE = { motorbike: "Xe máy", car: "Ô tô" };
const SHAPE = { motorbike: "M14 2l9 23-9-6-9 6z", car: "M14 1l8 8v17H6V9z" };
const AI = { waiting: "Đang chờ AI", pothole: "Có ổ gà", clear: "Không thấy ổ gà", error: "Không có kết quả AI" };
const $ = (id) => document.getElementById(id);
const percent = (x) => Math.round(x * 100) + "%";

// Tạo phần tử bằng textContent: mã xe đến từ MQTT nên không được chèn dạng HTML
function el(tag, props = {}, ...children) {
  const n = Object.assign(document.createElement(tag), props);
  n.append(...children.filter((c) => c != null));
  return n;
}
async function api(path, options) {
  const r = await fetch(path, options);
  if (!r.ok) throw new Error(`Máy chủ trả lỗi ${r.status}`);
  return r.json();
}

const map = L.map("map").setView([10.8471, 106.7865], 16);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19, attribution: "© OpenStreetMap contributors",
}).addTo(map);

let hazards = [], cars = new Map(), chosen = null, fitted = false;
const pins = new Map(), carPins = new Map();

function drawHazards() {
  const seen = new Set();
  for (const h of hazards) {
    seen.add(h.id);
    const icon = L.divIcon({ className: "", iconSize: [30, 30],
      html: `<div class="pin ${h.status} ${h.id === chosen ? "chosen" : ""}">${LETTER[h.type]}</div>` });
    const label = `${TYPE[h.type]}, ${STATUS[h.status].toLowerCase()}, ${percent(h.confidence)}`;
    let m = pins.get(h.id);
    if (!m) {
      m = L.marker([h.lat, h.lon], { icon, alt: label }).addTo(map).bindTooltip("").on("click", () => choose(h.id));
      pins.set(h.id, m);
    }
    m.setLatLng([h.lat, h.lon]).setIcon(icon).setTooltipContent(label);
  }
  for (const [id, m] of pins) if (!seen.has(id)) { m.remove(); pins.delete(id); }
  $("hazards").replaceChildren(...(hazards.length ? hazards.slice(0, 50).map((h) => el("li", {},
    el("button", { className: "plain", onclick: () => choose(h.id) },
      el("div", { className: "row" }, el("b", { textContent: TYPE[h.type] }), el("span", { textContent: percent(h.confidence) })),
      el("small", { textContent: `${STATUS[h.status]}, ${h.device_count} xe báo` })))) :
    [el("li", { className: "soft", textContent: "Chưa có điểm nào. Điểm sẽ hiện khi có xe báo." })]));
  $("s-hazards").textContent = hazards.length;
}

function drawCar(c) {
  if (c.lat == null) return;
  const colour = c.online ? "#1F6F8B" : "#7A868C";
  const icon = L.divIcon({ className: "car", iconSize: [28, 28],
    html: `<svg width="28" height="28" viewBox="0 0 28 28" style="transform:rotate(${Number(c.heading_deg) || 0}deg)">
      <path d="${SHAPE[c.vehicle_type] || SHAPE.motorbike}" fill="${colour}" stroke="#fff" stroke-width="2"/></svg>` });
  let m = carPins.get(c.device_id);
  if (!m) {
    m = L.marker([c.lat, c.lon], { icon, alt: "Xe", zIndexOffset: 500 }).addTo(map);
    const name = el("span", { textContent: c.device_id });
    m.bindTooltip(name, { permanent: cars.size <= 8, direction: "right", offset: [12, 0] });
    carPins.set(c.device_id, m);
  }
  m.setLatLng([c.lat, c.lon]).setIcon(icon);
}

function drawCarList() {
  const all = [...cars.values()].sort((a, b) => b.online - a.online || a.device_id.localeCompare(b.device_id));
  const online = all.filter((c) => c.online).length;
  $("s-online").textContent = online;
  const rows = all.slice(0, 12).map((c) => el("li", { className: "row" }, el("b", { textContent: c.device_id }),
    el("span", { textContent: `${VEHICLE[c.vehicle_type] || "Xe"}, ${c.online ? `${Math.round(c.speed_kmh || 0)} km/h` : "offline"}` })));
  if (all.length > 12) rows.push(el("li", { className: "soft", textContent: `và ${all.length - 12} xe khác` }));
  $("cars").replaceChildren(...(rows.length ? rows : [el("li", { className: "soft", textContent: "Chưa có xe nào kết nối." })]));
}

async function choose(id) {
  chosen = id;
  drawHazards();
  await showDetail(true);
}

async function showDetail(move) {
  const box = $("detail");
  box.hidden = chosen == null;
  $("overview").hidden = chosen != null;
  if (chosen == null) return;
  const id = chosen;
  let h;
  try { h = await api(`/api/hazards/${id}`); } catch { if (id === chosen) back(); return; }
  if (id !== chosen) return;
  if (move) map.panTo([h.lat, h.lon]);
  const message = el("p", { className: "error" });
  const act = (status, text, cls = "") => el("button", { textContent: text, className: cls, onclick: async () => {
    try {
      await api(`/api/hazards/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status }) });
      if (status === "confirmed") { await refresh(); showDetail(); } else back();
    } catch (e) { message.textContent = `Chưa lưu được. ${e.message}.`; }
  } });
  box.replaceChildren(...[
    el("button", { textContent: "Quay lại danh sách", onclick: back }),
    el("h2", { textContent: TYPE[h.type] }),
    el("p", { textContent: STATUS[h.status] + (h.reviewed ? " (quản trị viên duyệt)" : "") }),
    el("p", { className: "score", textContent: percent(h.confidence) }),
    el("p", { className: "soft", textContent: `Độ tin cậy, từ ${h.report_count} báo cáo của ${h.device_count} xe` }),
    h.pass_count ? el("p", { className: "soft", textContent: `${h.pass_count} lượt xe đi qua mà không báo lại` }) : null,
    el("div", { className: "actions" }, h.status === "confirmed" && h.reviewed ? null : act("confirmed", "Xác nhận", "main"),
      act("rejected", "Báo nhầm"), act("fixed", "Đã sửa")),
    message,
    el("h2", { textContent: "Ảnh trước va chạm" }),
    h.images.length ? el("div", { className: "shots" }, ...h.images.map((i) => el("figure", {},
      el("img", { src: `/api/images/${i.id}`, alt: `Ảnh do ${i.device_id} gửi` }),
      el("figcaption", { className: "soft", textContent: `${i.device_id}: ${AI[i.ai_result]}` + (i.ai_confidence != null ? `, ${percent(i.ai_confidence)}` : "") }))))
      : el("p", { className: "soft", textContent: "Không có ảnh, chỉ có dữ liệu rung." }),
    el("h2", { textContent: "Báo cáo" }),
    el("ul", { className: "list" }, ...h.events.map((e) => el("li", {},
      el("div", { className: "row" }, el("b", { textContent: e.device_id }), el("span", { textContent: `Rung ${percent(e.confidence)}` })),
      el("small", { textContent: `${VEHICLE[e.vehicle_type]}, ${new Date(e.impact_time).toLocaleString("vi-VN")}` }))))].filter(Boolean));
}
function back() { chosen = null; showDetail(); drawHazards(); }

function addAlert(a) {
  const list = $("alerts");
  list.querySelector(".soft")?.remove();
  list.prepend(el("li", {}, el("div", { className: "row" }, el("b", { textContent: a.device_id }),
    el("small", { textContent: new Date().toLocaleTimeString("vi-VN") })), a.message));
  while (list.children.length > 8) list.lastChild.remove();
}

async function refresh() {
  const [hz, dv, st] = await Promise.all([api("/api/hazards"), api("/api/devices"), api("/api/stats")]);
  hazards = hz;
  cars = new Map(dv.map((d) => [d.device_id, d]));
  for (const [id, m] of carPins) if (!cars.has(id)) { m.remove(); carPins.delete(id); }
  drawHazards(); dv.forEach(drawCar); drawCarList();
  $("s-events").textContent = st.events_24h;
  $("s-alerts").textContent = st.alerts_24h;
  $("s-ms").textContent = st.alert_ms == null ? "–" : `${st.alert_ms.toFixed(1).replace(".", ",")} ms`;
  $("s-ai").textContent = { fake: "AI ảnh: kết quả giả lập", none: "AI ảnh: đang tắt", roboflow: "AI ảnh: Roboflow" }[st.ai_mode];
  const points = [...hz, ...dv.filter((d) => d.lat != null)].map((p) => [p.lat, p.lon]);
  if (!fitted && points.length) { map.fitBounds(points, { padding: [60, 60], maxZoom: 17 }); fitted = true; }
  return st;
}

let pending = null;
function soon() {   // gộp nhiều thay đổi liên tiếp thành một lần tải
  pending ??= setTimeout(async () => {
    pending = null;
    try { await refresh(); if (chosen != null) await showDetail(); } catch { /* lần tải định kỳ sẽ thử lại */ }
  }, 300);
}
function say(text, bad) { $("link").textContent = text; $("link").className = bad ? "bad" : ""; }

let open = false;
function connect() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/live`);
  ws.onopen = () => { open = true; soon(); check(); };
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.kind === "position") {
      const c = { ...cars.get(m.device_id), ...m, online: true };
      cars.set(m.device_id, c); drawCar(c); drawCarList();
    } else {
      if (m.kind === "alert") addAlert(m);
      soon();
    }
  };
  ws.onclose = () => { open = false; say("Mất kết nối máy chủ, đang thử lại", true); setTimeout(connect, 2000); };
}
async function check() {
  try {
    const st = await refresh();
    if (open) say(st.mqtt ? "Đang nhận dữ liệu" : "Máy chủ mất kết nối MQTT", !st.mqtt);
  } catch { say("Không tải được dữ liệu", true); }
}
$("alerts").append(el("li", { className: "soft", textContent: "Chưa có cảnh báo từ lúc mở trang." }));
connect();
setInterval(check, 5000);
