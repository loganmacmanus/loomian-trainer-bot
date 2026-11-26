// Loomian Trainer Bot window. Talks to Python only through pywebview.api.* (loomian_bot/api.py).
"use strict";

const $ = (id) => document.getElementById(id);
const POLL_MS = 500;
let lastLog = "";
let status = "stopped";
let overlay = null;   // {mode: "point"|"box", name, w, h}

// --- calling Python -----------------------------------------------------------------

function api() {
  if (!window.pywebview || !window.pywebview.api) {
    return Promise.reject(new Error("The app's Python side isn't ready yet."));
  }
  return window.pywebview.api;
}

function toast(msg, ms) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.add("hidden"), ms || 4000);
}

async function call(fn) {
  try {
    return await fn(await api());
  } catch (e) {
    toast(String((e && e.message) || e));
    return null;
  }
}

// --- navigation ---------------------------------------------------------------------

function showPage(name) {
  document.querySelectorAll(".nav").forEach((b) => b.classList.toggle("active", b.dataset.page === name));
  document.querySelectorAll(".page").forEach((p) => p.classList.toggle("active", p.id === "page-" + name));
  if (name === "stats") loadHistory();
  if (name === "settings") loadSettings();
  if (name === "setup") loadSetup();
}

// --- run page -----------------------------------------------------------------------

function fmtTime(s) {
  s = Math.floor(s || 0);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}` : `${m}:${String(sec).padStart(2, "0")}`;
}

function fmtNum(n) {
  return Number(n || 0).toLocaleString("en-US");
}

const STATUS_TEXT = { running: "Running", paused: "Paused", stopped: "Stopped" };
const MAIN_LABEL = { running: "Pause", paused: "Resume", stopped: "Start" };

function renderLevels(levels, target, party) {
  const ol = $("levels");
  if (!levels || !levels.length) {
    ol.innerHTML = '<li class="muted">Levels appear after the first fight.</li>';
    return;
  }
  ol.innerHTML = "";
  levels.forEach((lv, i) => {
    const li = document.createElement("li");
    const pct = Math.max(2, Math.min(100, (lv / target) * 100));
    if (lv >= target) li.className = "done";
    li.innerHTML = `<span class="muted">#${i + 1}</span><div class="bar"><div class="fill" style="width:${pct}%"></div></div><span class="lv">Lv ${lv}</span>`;
    ol.appendChild(li);
  });
  if (party && levels.length < party) {
    const li = document.createElement("li");
    li.innerHTML = `<span></span><span class="muted small">${party - levels.length} not read</span><span></span>`;
    ol.appendChild(li);
  }
}

function render(st) {
  status = st.status;
  document.body.className = status;
  for (const el of [$("status"), $("side-status")]) {
    el.className = "badge " + status;
    el.textContent = STATUS_TEXT[status] || status;
  }
  $("btn-main-label").textContent = MAIN_LABEL[status] || "Start";
  $("btn-stop").disabled = status === "stopped";
  $("stop-reason").textContent = st.stop_reason ? "Last stop: " + st.stop_reason : "";
  $("ocr-warn").classList.toggle("hidden", !!st.ocr_ok);
  $("v-fights").textContent = fmtNum(st.fights);
  $("v-runtime").textContent = fmtTime(st.runtime_s);
  $("v-fph").textContent = st.fights_per_hour || 0;
  $("v-xph").textContent = fmtNum(st.xp_per_hour);
  $("v-state").textContent = st.state ? st.state.replace(/_/g, " ") : "–";
  $("v-move").textContent = st.move_name || "";
  $("target-label").textContent = "target " + st.target;
  renderLevels(st.levels, st.target, st.party_size);
  const img = $("thumb");
  if (st.thumb) {
    if (img.src !== st.thumb) img.src = st.thumb;
    img.classList.add("on");
    $("thumb-empty").classList.add("hidden");
  }
  const text = (st.log || []).join("\n");
  if (text !== lastLog) {
    const box = $("log");
    const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 30;
    box.textContent = text;
    if (atBottom) box.scrollTop = box.scrollHeight;
    lastLog = text;
  }
  if (st.spot) $("spot-text").textContent = `Saved at ${(st.spot[0] * 100).toFixed(1)}% across, ${(st.spot[1] * 100).toFixed(1)}% down.`;
}

async function poll() {
  try {
    const st = await (await api()).get_state();
    if (st) render(st);
  } catch (e) {
    /* not ready yet, or busy: try again next tick */
  }
  setTimeout(poll, POLL_MS);
}

async function mainButton() {
  if (status === "stopped") {
    let r = await call((a) => a.start(false));
    if (r && r.confirm) {
      if (!window.confirm(r.confirm)) return;
      r = await call((a) => a.start(true));
    }
    if (r && !r.ok && r.error) toast(r.error, 6000);
  } else {
    await call((a) => a.pause_toggle());
  }
}

// --- screenshot overlay (trainer spot / template capture) -----------------------------

function countdown() {
  const box = $("countdown");
  let n = 3;
  $("count-n").textContent = n;
  box.classList.remove("hidden");
  const timer = setInterval(() => {
    n -= 1;
    if (n <= 0) clearInterval(timer);
    $("count-n").textContent = Math.max(n, 0);
  }, 1000);
  return () => { clearInterval(timer); box.classList.add("hidden"); };
}

async function takeShot(mode, name, hint) {
  const done = countdown();
  const r = await call((a) => a.screenshot_for_setup());
  done();
  if (!r) return;
  if (!r.ok) { toast(r.error, 6000); return; }
  overlay = { mode, name, w: r.w, h: r.h };
  $("shot-img").src = r.img;
  $("shot-hint").textContent = hint;
  $("shot-box").classList.add("hidden");
  $("shot").classList.remove("hidden");
}

function closeShot() {
  overlay = null;
  $("shot").classList.add("hidden");
  $("shot-img").removeAttribute("src");
}

function fraction(ev) {
  const r = $("shot-img").getBoundingClientRect();
  return {
    fx: Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width)),
    fy: Math.max(0, Math.min(1, (ev.clientY - r.top) / r.height)),
  };
}

function setupOverlay() {
  const img = $("shot-img");
  const box = $("shot-box");
  let start = null;
  img.addEventListener("mousedown", (ev) => {
    if (!overlay) return;
    ev.preventDefault();
    if (overlay.mode === "point") {
      const { fx, fy } = fraction(ev);
      call((a) => a.set_trainer_spot(fx, fy)).then((r) => {
        if (r && r.ok) { toast("Trainer spot saved. Keep the camera where it is."); closeShot(); }
        else if (r) toast(r.error);
      });
      return;
    }
    start = { ev, f: fraction(ev) };
  });
  window.addEventListener("mousemove", (ev) => {
    if (!start) return;
    const stage = $("shot").querySelector(".shot-stage").getBoundingClientRect();
    const x0 = Math.min(start.ev.clientX, ev.clientX), y0 = Math.min(start.ev.clientY, ev.clientY);
    box.style.left = x0 - stage.left + "px";
    box.style.top = y0 - stage.top + "px";
    box.style.width = Math.abs(ev.clientX - start.ev.clientX) + "px";
    box.style.height = Math.abs(ev.clientY - start.ev.clientY) + "px";
    box.classList.remove("hidden");
  });
  window.addEventListener("mouseup", (ev) => {
    if (!start || !overlay) return;
    const a0 = start.f, a1 = fraction(ev);
    start = null;
    const name = overlay.name;
    call((a) => a.save_template(name, [a0.fx, a0.fy, a1.fx, a1.fy])).then((r) => {
      if (r && r.ok) { toast(`Saved the picture for ${name}.`); closeShot(); loadSetup(); }
      else if (r) { toast(r.error + " - drag again.", 5000); box.classList.add("hidden"); }
    });
  });
  $("shot-cancel").addEventListener("click", closeShot);
  window.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && overlay) closeShot(); });
}

// --- setup page ---------------------------------------------------------------------

async function loadSetup() {
  const s = await call((a) => a.get_settings());
  if (s) {
    $("move-name").value = s.move_name;
    $("spot-text").textContent = s.trainer_spot
      ? `Saved at ${(s.trainer_spot[0] * 100).toFixed(1)}% across, ${(s.trainer_spot[1] * 100).toFixed(1)}% down.`
      : "Not set yet.";
  }
  const list = await call((a) => a.templates());
  if (!list) return;
  const box = $("templates");
  box.innerHTML = "";
  for (const t of list) {
    const row = document.createElement("div");
    row.className = "tpl";
    const info = document.createElement("div");
    const b = document.createElement("b");
    b.textContent = t.name.replace(/_/g, " ");
    const span = document.createElement("span");
    span.textContent = t.hint;
    info.append(b, span);
    const btn = document.createElement("button");
    btn.className = "btn";
    btn.textContent = "Capture";
    btn.addEventListener("click", () => takeShot("box", t.name, `Drag a box around ${t.hint}. Esc cancels.`));
    row.append(info, btn);
    box.appendChild(row);
  }
}

async function saveMove() {
  const r = await call((a) => a.save_settings({ move_name: $("move-name").value }));
  if (r) toast(r.ok ? `Move set to ${r.settings.move_name}.` : r.error);
  if (r && r.ok) loadSetup();
}

async function testDetection() {
  $("detect-out").textContent = "Switch to Roblox: screenshot in 3 seconds...";
  const done = countdown();
  const lines = await call((a) => a.test_detection());
  done();
  $("detect-out").textContent = (lines || []).join("\n");
}

async function resetTemplates() {
  if (!window.confirm("Replace every captured picture with the original shipped pictures?")) return;
  const r = await call((a) => a.reset_templates());
  if (r) toast(r.ok ? "Pictures reset." : r.error);
}

// --- stats page ---------------------------------------------------------------------

function barChart(el, values, labels, color, unit) {
  if (!values.length) { el.innerHTML = '<div class="empty">No sessions yet.</div>'; return; }
  const W = 600, H = 150, pad = 22, n = values.length;
  const max = Math.max(...values, 1);
  const bw = (W - pad * 2) / n;
  let bars = "";
  values.forEach((v, i) => {
    const h = ((H - pad * 2) * v) / max;
    const x = pad + i * bw + bw * 0.15, y = H - pad - h;
    bars += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${(bw * 0.7).toFixed(1)}" height="${Math.max(h, 1).toFixed(1)}" rx="4" fill="${color}"><title>${labels[i]}: ${fmtNum(v)} ${unit}</title></rect>`;
    if (n <= 16) bars += `<text x="${(x + bw * 0.35).toFixed(1)}" y="${(y - 4).toFixed(1)}" text-anchor="middle" font-size="10" fill="#cfe9e4">${fmtNum(v)}</text>`;
  });
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img"><line x1="${pad}" y1="${H - pad}" x2="${W - pad}" y2="${H - pad}" stroke="rgba(140,220,210,.3)"/>${bars}</svg>`;
}

function when(ts) {
  const d = new Date(ts * 1000);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" }) + " " +
    d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
}

async function loadHistory() {
  const h = await call((a) => a.history());
  if (!h) return;
  $("hist-off").classList.toggle("hidden", h.available);
  const t = h.totals;
  $("t-sessions").textContent = fmtNum(t.sessions);
  $("t-hours").textContent = t.hours;
  $("t-fights").textContent = fmtNum(t.fights);
  $("t-levels").textContent = fmtNum(t.levels_gained);
  $("t-xp").textContent = fmtNum(t.xp_gained);
  const recent = h.recent.slice(0, 20).reverse();
  const labels = recent.map((r) => when(r.started_at));
  barChart($("chart-fph"), recent.map((r) => r.fights_per_hour), labels, "#3fd1c0", "fights/h");
  barChart($("chart-xph"), recent.map((r) => r.xp_per_hour), labels, "#b06cff", "XP/h");
  const body = $("hist-rows");
  body.innerHTML = "";
  for (const r of h.recent) {
    const tr = document.createElement("tr");
    const cells = [when(r.started_at), fmtTime(r.hours * 3600), r.fights, r.fights_per_hour,
      r.levels_gained, fmtNum(r.xp_per_hour), r.stop_reason || (r.ended_at ? "" : "running")];
    for (const c of cells) {
      const td = document.createElement("td");
      td.textContent = c;
      tr.appendChild(td);
    }
    body.appendChild(tr);
  }
  if (!h.recent.length) body.innerHTML = '<tr><td colspan="7" class="muted">No sessions yet.</td></tr>';
}

// --- settings page ------------------------------------------------------------------

async function loadSettings() {
  const s = await call((a) => a.get_settings());
  if (!s) return;
  const f = $("settings").elements;
  for (const k of ["party_size", "target_level", "move_name", "monitor", "session_minutes",
    "break_every_min", "unknown_timeout_s", "webhook_url"]) f[k].value = s[k];
  f.break_lo.value = s.break_len_min[0];
  f.break_hi.value = s.break_len_min[1];
  f.human.checked = s.human;
  f.alert_screenshot.checked = s.alert_screenshot;
  $("data-dir").textContent = s.data_dir;
}

function readSettings() {
  const f = $("settings").elements;
  const d = {};
  for (const k of ["party_size", "target_level", "move_name", "monitor", "session_minutes",
    "break_every_min", "unknown_timeout_s", "webhook_url"]) d[k] = f[k].value;
  d.break_len_min = [f.break_lo.value, f.break_hi.value];
  d.human = f.human.checked;
  d.alert_screenshot = f.alert_screenshot.checked;
  return d;
}

async function saveSettings(ev) {
  if (ev) ev.preventDefault();
  const r = await call((a) => a.save_settings(readSettings()));
  const out = $("settings-out");
  if (!r) return null;
  out.className = "small " + (r.ok ? "ok" : "err");
  out.textContent = r.ok ? "Saved." : r.error;
  return r;
}

async function testDiscord() {
  const saved = await saveSettings();
  if (!saved || !saved.ok) return;
  $("discord-out").textContent = "Sending...";
  const r = await call((a) => a.test_discord());
  $("discord-out").textContent = r ? r.message : "";
}

// --- start --------------------------------------------------------------------------

function fireflies() {
  const box = document.querySelector(".fireflies");
  for (let i = 0; i < 22; i++) {
    const f = document.createElement("i");
    f.style.left = Math.random() * 100 + "%";
    f.style.top = 20 + Math.random() * 80 + "%";
    f.style.animationDelay = `${-Math.random() * 14}s, ${-Math.random() * 3.2}s`;
    f.style.animationDuration = `${10 + Math.random() * 10}s, ${2.5 + Math.random() * 2.5}s`;
    box.appendChild(f);
  }
}

function wire() {
  document.querySelectorAll(".nav").forEach((b) => b.addEventListener("click", () => showPage(b.dataset.page)));
  $("btn-main").addEventListener("click", mainButton);
  $("btn-stop").addEventListener("click", () => call((a) => a.stop("Stop button pressed")));
  $("btn-spot").addEventListener("click", () => takeShot("point", null, "Click the trainer. Esc cancels."));
  $("btn-move").addEventListener("click", saveMove);
  $("btn-detect").addEventListener("click", testDetection);
  $("btn-reset").addEventListener("click", resetTemplates);
  $("settings").addEventListener("submit", saveSettings);
  $("btn-discord").addEventListener("click", testDiscord);
  $("btn-folder").addEventListener("click", () => call((a) => a.open_data_folder()));
  document.querySelectorAll("a.ext").forEach((a) =>
    a.addEventListener("click", () => call((p) => p.open_link(a.dataset.href))));
  setupOverlay();
  fireflies();
}

let started = false;
function boot() {
  if (started) return;
  started = true;
  poll();
}

wire();
window.addEventListener("pywebviewready", boot);
if (window.pywebview && window.pywebview.api) boot();
