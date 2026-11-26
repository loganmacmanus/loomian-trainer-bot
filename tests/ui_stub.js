// Fake pywebview.api for previewing ui/index.html in a normal browser (no Python).
// Paste into the console of the page, or load it after app.js.
(function () {
  const levels = [55, 55, 41, 39, 41, 39, 40];
  const now = Date.now() / 1000;
  const recent = [];
  for (let i = 0; i < 9; i++) {
    recent.push({ id: i + 1, started_at: now - (9 - i) * 86400, ended_at: now - (9 - i) * 86400 + 3600 * (1 + (i % 3)),
      fights: 40 + i * 6, levels_gained: 4 + i, xp_gained: 90000 + i * 9000, stop_reason: i % 2 ? "target reached" : "Stop button pressed",
      hours: 1 + (i % 3), fights_per_hour: 38 + i * 2, xp_per_hour: 52000 + i * 3100 });
  }
  let status = "running";
  const api = {
    get_state: async () => ({ status, stop_reason: null, state: "move_list", fights: 37, levels, target: 55, party_size: 7,
      move_name: "Mega Punch", runtime_s: 3725, fights_per_hour: 35.7, xp_per_hour: 48210, xp_gained: 50000, levels_gained: 6,
      log: ["16:01:02  Started on monitor 1: move 'Mega Punch', party 7, target Lv55.", "16:01:05  state: overworld",
        "16:01:07  fight 37 started", "16:01:20  levels: 55 55 41 39 41 39 40", "16:01:21  xp: +5225"],
      thumb: null, spot: [0.58, 0.51], ocr_ok: true }),
    start: async () => ({ ok: true }), pause_toggle: async () => { status = status === "paused" ? "running" : "paused"; return { ok: true }; },
    stop: async () => { status = "stopped"; return { ok: true }; },
    get_settings: async () => ({ party_size: 7, target_level: 55, unknown_timeout_s: 25, human: true, session_minutes: 0,
      break_every_min: 0, break_len_min: [1, 3], move_name: "Mega Punch", trainer_spot: [0.58, 0.51], monitor: 1,
      webhook_url: "", alert_screenshot: false, data_dir: "C:\\Loomian Trainer Bot data", ocr_ok: true }),
    save_settings: async (d) => ({ ok: true, settings: d }),
    templates: async () => [{ name: "move_mega_punch", hint: "optional - the move button's name" },
      { name: "fight", hint: "the Fight button in the battle menu (icon + label)" },
      { name: "move_cancel", hint: "the grey Cancel button at the bottom of the move list" }],
    history: async () => ({ available: true, recent: recent.slice().reverse(), totals: { sessions: 9, fights: 600, levels_gained: 76, xp_gained: 1100000, hours: 18 } }),
    screenshot_for_setup: async () => ({ ok: false, error: "preview only" }),
    set_trainer_spot: async () => ({ ok: true }), save_template: async () => ({ ok: true }),
    test_detection: async () => ["detected state: overworld"], test_discord: async () => ({ ok: true, message: "sent" }),
    reset_templates: async () => ({ ok: true }), open_data_folder: async () => ({ ok: true }), open_link: async () => ({ ok: true }),
  };
  window.pywebview = { api };
  window.dispatchEvent(new Event("pywebviewready"));
})();
