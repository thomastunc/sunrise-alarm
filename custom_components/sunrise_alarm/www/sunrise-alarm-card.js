/**
 * Sunrise Alarm frontend: a tile for the dashboard and a dialog with everything else.
 *
 * Served and loaded by the integration itself, no dashboard resource needed.
 * Plain web components, no build step. All data comes from the attributes of
 * the alarm's switch; all changes go through the sunrise_alarm actions.
 *
 *   type: custom:sunrise-alarm-card
 *   entity: switch.bedroom
 */
(() => {
  if (window.__sunriseAlarmLoaded) return;
  window.__sunriseAlarmLoaded = true;

  const DOMAIN = "sunrise_alarm";
  const CARD = "sunrise-alarm-card";
  const DIALOG = "sunrise-alarm-dialog";
  const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
  const PROFILES = ["philips", "gentle", "daylight"];
  const CHANGED = "sunrise-alarm-changed";

  // ------------------------------------------------------------------ i18n
  const STRINGS = {
    en: {
      today: "Today", tomorrow: "Tomorrow", off: "Off", no_alarm: "No alarm",
      paused_until: "Paused until {date}", ready_at: "Ready at {time}",
      snoozed_until: "Snoozed until {time}", finished: "Sunrise complete", lights_off_at: "Lights off at {time}",
      snooze: "Snooze", stop: "Stop", lights_off: "Lights off", min: "min", left: "to go",
      unreachable: "Cannot reach {lights}. Is the power on?",
      conditions: "Skipped today at {time}: the conditions were not met.",
      only_day: "This day only", schedule_says: "Schedule: {time}", reset: "Reset", skipped: "Skipped",
      no_schedule: "No schedule for this day", paused_day: "Schedules are paused", all_off: "Schedules are off",
      schedules: "Schedules", add: "Add schedule", new_name: "Alarm", name: "Name", time: "Time", days: "Days",
      remove: "Delete", remove_sure: "Tap again to delete", no_days: "No days yet", every_day: "Every day",
      weekdays: "Weekdays", weekend: "Weekend", overlap: "{days}: the earliest alarm counts.",
      mode: "All schedules", mode_on: "On", mode_pause: "Pause", mode_off: "Off", until: "Up to and including",
      light: "Light and snooze", duration: "Sunrise duration", max_brightness: "Maximum brightness",
      profile: "Light profile", hold_minutes: "Lights off after", stay_on: "Stay on", snooze_minutes: "Snooze time",
      philips: "Philips-like", gentle: "Gentle", daylight: "Daylight", test: "Test (1 min)", run: "Start now",
      settings: "Settings", history: "History", next: "Next: {time}", close: "Close", unavailable: "Unavailable", not_found: "Entity not found: {entity}",
      toggle_on: "Turn on the alarm for {day}", toggle_off: "Turn off the alarm for {day}", stop_now: "Stop the alarm",
      card: "Compact tile for your wake-up light: tap the icon for tomorrow, tap the rest for everything else.",
    },
    nl: {
      today: "Vandaag", tomorrow: "Morgen", off: "Uit", no_alarm: "Geen wekker",
      paused_until: "Pauze t/m {date}", ready_at: "Klaar om {time}",
      snoozed_until: "Snooze tot {time}", finished: "Zonsopkomst klaar", lights_off_at: "Licht uit om {time}",
      snooze: "Snooze", stop: "Stop", lights_off: "Licht uit", min: "min", left: "te gaan",
      unreachable: "{lights} is niet bereikbaar. Staat de stroom erop?",
      conditions: "Vandaag om {time} overgeslagen: er werd niet aan de voorwaarden voldaan.",
      only_day: "Alleen deze dag", schedule_says: "Schema: {time}", reset: "Herstel", skipped: "Overgeslagen",
      no_schedule: "Geen schema voor deze dag", paused_day: "Schema's staan op pauze", all_off: "Schema's staan uit",
      schedules: "Schema's", add: "Schema toevoegen", new_name: "Wekker", name: "Naam", time: "Tijd", days: "Dagen",
      remove: "Verwijderen", remove_sure: "Tik nogmaals om te verwijderen", no_days: "Nog geen dagen", every_day: "Elke dag",
      weekdays: "Werkdagen", weekend: "Weekend", overlap: "{days}: de vroegste wekker geldt.",
      mode: "Alle schema's", mode_on: "Aan", mode_pause: "Pauze", mode_off: "Uit", until: "Tot en met",
      light: "Licht en snooze", duration: "Duur zonsopkomst", max_brightness: "Maximale helderheid",
      profile: "Lichtprofiel", hold_minutes: "Licht uit na", stay_on: "Blijft aan", snooze_minutes: "Snoozetijd",
      philips: "Philips-achtig", gentle: "Zacht", daylight: "Daglicht", test: "Test (1 min)", run: "Nu starten",
      settings: "Instellingen", history: "Geschiedenis", next: "Volgende: {time}", close: "Sluiten", unavailable: "Niet beschikbaar", not_found: "Entiteit niet gevonden: {entity}",
      toggle_on: "Wekker aanzetten voor {day}", toggle_off: "Wekker uitzetten voor {day}", stop_now: "Wekker stoppen",
      card: "Compacte tegel voor je wake-up light: tik op het icoon voor morgen, op de rest voor alle opties.",
    },
  };
  const language = (hass) => hass?.locale?.language || hass?.language || "en";
  const t = (hass, key, vars = {}) => {
    const strings = STRINGS[language(hass).split("-")[0]] || STRINGS.en;
    return (strings[key] ?? key).replace(/\{(\w+)\}/g, (_, name) => vars[name] ?? "");
  };

  // --------------------------------------------------------------- helpers
  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const root = () => document.querySelector("home-assistant");
  const getHass = () => root()?.hass;
  const lower = (text) => text.charAt(0).toLowerCase() + text.slice(1);

  const areaName = (hass, id) => {
    const entity = hass.entities?.[id];
    return hass.areas?.[entity?.area_id || hass.devices?.[entity?.device_id]?.area_id]?.name || "";
  };

  // The alarm's own switch, as opposed to the other switches on its device.
  const isAlarm = (state) => Array.isArray(state?.attributes?.schedules) && "phase" in state.attributes;
  const alarms = (hass) => Object.keys(hass.states).filter((id) => id.startsWith("switch.") && isAlarm(hass.states[id]));
  const resolve = (hass, id) => {
    if (isAlarm(hass.states[id])) return id;
    const device = hass.entities?.[id]?.device_id;
    return (device && alarms(hass).find((other) => hass.entities?.[other]?.device_id === device)) || id;
  };

  const NAMED = ["primary", "accent", "red", "pink", "purple", "deep-purple", "indigo", "blue", "light-blue", "cyan", "teal",
    "green", "light-green", "lime", "yellow", "amber", "orange", "deep-orange", "brown", "light-grey", "grey", "dark-grey",
    "blue-grey", "black", "white", "disabled"];
  const cssColor = (color) =>
    !color ? "var(--sunrise-alarm-color, var(--orange-color, #ff9800))" : NAMED.includes(color) ? `var(--${color}-color)` : color;

  /** Whether Home Assistant is set to a 12-hour clock. */
  const hour12 = (hass) => {
    const { time_format: format } = hass.locale || {};
    if (format === "12") return true;
    if (format === "24") return false;
    const locale = format === "system" ? undefined : language(hass);
    return new Intl.DateTimeFormat(locale, { hour: "numeric" }).resolvedOptions().hour12 === true;
  };
  /** "06:30" or an ISO timestamp, both in the time zone of Home Assistant. */
  const fmtTime = (hass, value) => {
    const [h, m] = (value.length > 8 ? value.slice(11, 16) : value.slice(0, 5)).split(":");
    if (!hour12(hass)) return `${h}:${m}`;
    return `${h % 12 || 12}:${m} ${h < 12 ? "AM" : "PM"}`;
  };
  const midnight = (iso) => new Date(`${iso.slice(0, 10)}T00:00:00`);
  const isoDate = (date) =>
    `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  const inDays = (days) => {
    const date = new Date();
    date.setDate(date.getDate() + days);
    return isoDate(date);
  };
  const fmtDate = (hass, iso, options) => midnight(iso).toLocaleDateString(language(hass), options);
  const dayName = (hass, iso, short = false) => {
    if (iso.slice(0, 10) === inDays(0)) return t(hass, "today");
    if (iso.slice(0, 10) === inDays(1)) return t(hass, "tomorrow");
    return fmtDate(hass, iso, { weekday: short ? "short" : "long" });
  };
  const weekdayName = (hass, day, width) => // 2024-01-01 was a Monday
    fmtDate(hass, `2024-01-0${DAYS.indexOf(day) + 1}`, { weekday: width });
  /** The days, starting on the first day of the week of the user. */
  const week = (hass) => {
    const first = DAYS.findIndex((day) => (hass.locale?.first_weekday || "").startsWith(day));
    return first <= 0 ? DAYS : [...DAYS.slice(first), ...DAYS.slice(0, first)];
  };
  const daysText = (hass, { days, name }) => {
    const key = DAYS.filter((day) => days.includes(day)).join();
    if (!key) return t(hass, "no_days");
    const known = { [DAYS.join()]: "every_day", "mon,tue,wed,thu,fri": "weekdays", "sat,sun": "weekend" }[key];
    if (known && t(hass, known) !== name) return t(hass, known); // the name says it already
    return week(hass).filter((day) => days.includes(day)).map((day) => weekdayName(hass, day, "short")).join(", ");
  };

  // ----------------------------------------------------------- state and actions
  // What was just tapped shows at once: a patch over the attributes, until the
  // action is done and the real state has arrived.
  const patches = new Map();
  const changed = () => window.dispatchEvent(new Event(CHANGED));
  const read = (hass, entityId) => {
    const state = hass.states[entityId];
    if (!state) return null;
    const patch = (patches.get(entityId) || []).reduce((all, { values }) => ({ ...all, ...values }), {});
    return { ...state.attributes, ...patch };
  };
  const act = async (entityId, action, data = {}, values = {}) => {
    const entry = { values };
    patches.set(entityId, [...(patches.get(entityId) || []), entry]);
    changed();
    const [domain, service] = action.includes(".") ? action.split(".") : [DOMAIN, action];
    try {
      await getHass().callService(domain, service, { entity_id: entityId, ...data });
      await new Promise((done) => setTimeout(done, 250));
      return true;
    } catch (_) {
      return false; // Home Assistant shows the message itself
    } finally {
      patches.set(entityId, (patches.get(entityId) || []).filter((other) => other !== entry));
      changed();
    }
  };

  const running = (a) => a.phase === "sunrise" || a.phase === "snoozed";

  /** Turn the alarm of the coming morning on or off; stops one that is going off. */
  const toggleTomorrow = (entityId, a) => {
    if (running(a)) return act(entityId, "stop", {}, { phase: "armed" });
    const { tomorrow } = a;
    const on = !tomorrow.time;
    const time = on ? tomorrow.schedule_time || tomorrow.default_time : null;
    const bySchedule = tomorrow.schedule_time && a.phase !== "paused" && a.phase !== "off";
    const source = on ? (bySchedule ? "schedule" : "one_off") : bySchedule ? "skipped" : "none";
    return act(entityId, "set_tomorrow", { enabled: on }, { tomorrow: { ...tomorrow, time, source } });
  };

  const look = (a) => {
    if (a.phase === "sunrise") return { icon: "mdi:weather-sunset-up", on: true };
    if (a.phase === "snoozed") return { icon: "mdi:alarm-snooze", on: true };
    return a.tomorrow.time ? { icon: "mdi:alarm", on: true } : { icon: "mdi:alarm-off", on: false };
  };

  /** What the alarm is going to do: the essence, and an extra for when there is room. */
  const summary = (hass, a) => {
    if (a.phase === "sunrise" && a.sunrise_end) return [t(hass, "ready_at", { time: fmtTime(hass, a.sunrise_end) })];
    if (a.phase === "snoozed" && a.snoozed_until) return [t(hass, "snoozed_until", { time: fmtTime(hass, a.snoozed_until) })];
    const { date, time, source } = a.tomorrow;
    const day = dayName(hass, date);
    if (time) return [`${day} ${fmtTime(hass, time)}`, source === "one_off" ? "1×" : ""];
    if (a.phase === "off") return [t(hass, "off")];
    if (a.phase === "paused" && a.paused_until) {
      return [t(hass, "paused_until", { date: fmtDate(hass, a.paused_until, { day: "numeric", month: "short" }) })];
    }
    const next = a.next_wake && a.next_wake.slice(0, 10) !== date ? `${dayName(hass, a.next_wake, true)} ${fmtTime(hass, a.next_wake)}` : "";
    return [source === "skipped" ? `${day} ${lower(t(hass, "off"))}` : t(hass, "no_alarm"), next];
  };
  const oneLine = (parts) => parts.filter(Boolean).join(" · ");

  // ================================================================== tile
  // Measured after Home Assistant's own tile card, so the two line up.
  const TILE_CSS = `
    :host { display: block; height: 100%; -webkit-tap-highlight-color: transparent; }
    ha-card { height: 100%; display: flex; flex-direction: column; justify-content: center; position: relative; overflow: hidden;
      cursor: pointer; transition: box-shadow 180ms ease-in-out, border-color 180ms ease-in-out; }
    ha-card.lit { --icon-color: var(--sa-color); }
    ha-card:not(.lit) { --icon-color: var(--state-inactive-color, var(--state-icon-color, #7b7b7b)); }
    ha-card:has(.info:focus-visible) { border-color: var(--sa-color); box-shadow: 0 0 0 1px var(--sa-color); }
    .row { display: flex; align-items: center; gap: 10px; padding: 0 10px; min-width: 0;
      margin: 0 calc(-1 * var(--ha-card-border-width, 1px)); }
    button { font: inherit; color: inherit; background: none; border: none; padding: 0; margin: 0; text-align: start; cursor: pointer; outline: none; }
    .icon { position: relative; flex: none; width: 36px; height: 36px; border-radius: var(--ha-tile-icon-border-radius, 50%);
      display: flex; align-items: center; justify-content: center; color: var(--icon-color); overflow: hidden;
      transition: transform 180ms ease-in-out, color 180ms ease-in-out; }
    .icon::before { content: ""; position: absolute; inset: 0; background: var(--icon-color); opacity: .2; transition: opacity 180ms, background-color 180ms; }
    .icon:hover::before { opacity: .3; }
    .icon:active { transform: scale(1.2); }
    .icon:focus-visible { box-shadow: 0 0 0 2px var(--icon-color); }
    .icon ha-icon { --mdc-icon-size: 24px; display: flex; position: relative; }
    .icon.live::before { animation: glow 2.4s ease-in-out infinite; }
    @keyframes glow { 50% { opacity: .45; } }
    @media (prefers-reduced-motion: reduce) { .icon.live::before { animation: none; } }
    .info { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: flex-start; }
    .info::after { content: ""; position: absolute; inset: 0; } /* everything but the icon opens the dialog */
    .icon { z-index: 1; }
    .info > span { width: 100%; }
    .info span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--primary-text-color); }
    .name { font-size: var(--ha-font-size-m, 14px); font-weight: var(--ha-font-weight-medium, 500); line-height: var(--ha-line-height-normal, 1.6); letter-spacing: .1px; }
    .state { font-size: var(--ha-font-size-s, 12px); font-weight: var(--ha-font-weight-normal, 400); line-height: var(--ha-line-height-condensed, 1.2); letter-spacing: .4px; }
    /* The extra wraps to a second line, out of sight, when it does not fit. */
    .state { display: flex; flex-wrap: wrap; column-gap: .35em; height: calc(1em * var(--ha-line-height-condensed, 1.2)); }
    .state > span { max-width: 100%; }
    .bar { position: absolute; left: 0; bottom: 0; height: 3px; background: var(--sa-color); transition: width 1s linear; }
    .error { padding: 16px; color: var(--error-color); }
  `;

  class SunriseAlarmCard extends HTMLElement {
    static getStubConfig(hass) {
      return { entity: alarms(hass)[0] || "" };
    }
    static getConfigForm() {
      return {
        schema: [
          { name: "entity", required: true, selector: { entity: { filter: { integration: DOMAIN, domain: "switch", supported_features: [1] } } } },
          { type: "grid", name: "", schema: [
            { name: "name", selector: { text: {} } },
            { name: "icon", selector: { icon: {} } },
            { name: "color", selector: { ui_color: {} } },
          ] },
        ],
      };
    }

    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._onChanged = () => this._render();
    }
    connectedCallback() {
      window.addEventListener(CHANGED, this._onChanged);
      this._timer = setInterval(this._onChanged, 30000); // "tomorrow" becomes "today"
      this._render();
    }
    disconnectedCallback() {
      window.removeEventListener(CHANGED, this._onChanged);
      clearInterval(this._timer);
    }
    setConfig(config) {
      if (!config?.entity) throw new Error(`${CARD}: set \`entity\` to the switch of the alarm`);
      this._config = config;
      this._drawn = null;
      this._render();
    }
    getCardSize() { return 1; }
    getGridOptions() { return { columns: 6, rows: 1, min_columns: 6, min_rows: 1 }; }
    set hass(hass) {
      this._hass = hass;
      this._render();
    }

    _render() {
      const hass = this._hass;
      if (!hass || !this._config) return;
      const id = (this._id = resolve(hass, this._config.entity));
      const state = hass.states[id];
      const a = read(hass, id);
      const available = a && state.state !== "unavailable" && isAlarm(state);
      const missing = !state;
      const { icon, on } = available ? look(a) : { icon: "mdi:alarm", on: false };
      const view = {
        missing, available, on,
        icon: this._config.icon || icon,
        name: this._config.name || state?.attributes.friendly_name || id,
        text: missing ? t(hass, "not_found", { entity: this._config.entity }) : available ? summary(hass, a) : [t(hass, "unavailable")],
        live: !!available && a.phase === "sunrise",
        progress: available && a.phase === "sunrise" ? Math.round((a.progress || 0) * 100) : null,
        label: !available ? "" : running(a) ? t(hass, "stop_now")
          : t(hass, a.tomorrow.time ? "toggle_off" : "toggle_on", { day: lower(dayName(hass, a.tomorrow.date)) }),
      };
      const drawn = JSON.stringify(view);
      if (drawn === this._drawn) return;
      this._drawn = drawn;
      if (view.missing) {
        this.shadowRoot.innerHTML = `<style>${TILE_CSS}</style><ha-card><div class="error">${esc(view.text)}</div></ha-card>`;
        this._built = false;
        return;
      }
      if (!this._built) this._build();
      const $ = (selector) => this.shadowRoot.querySelector(selector);
      const card = $("ha-card");
      card.style.setProperty("--sa-color", cssColor(this._config.color));
      card.classList.toggle("lit", view.on);
      const button = $(".icon");
      button.disabled = !available;
      button.classList.toggle("live", view.live);
      button.setAttribute("aria-label", view.label);
      button.title = view.label;
      $("ha-icon").setAttribute("icon", view.icon);
      $(".name").textContent = view.name;
      const [text, extra] = view.text;
      $(".state").innerHTML = `<span>${esc(text)}</span>${extra ? `<span class="extra">· ${esc(extra)}</span>` : ""}`;
      $(".bar").style.width = `${view.progress ?? 0}%`;
    }

    _build() {
      this._built = true;
      this.shadowRoot.innerHTML = `<style>${TILE_CSS}</style>
        <ha-card><div class="row">
          <button class="icon"><ha-icon></ha-icon></button>
          <button class="info"><span class="name"></span><span class="state"></span></button>
        </div><div class="bar"></div></ha-card>`;
      this.shadowRoot.querySelector(".icon").addEventListener("click", (event) => {
        event.stopPropagation();
        this.dispatchEvent(new CustomEvent("haptic", { bubbles: true, composed: true, detail: "light" }));
        toggleTomorrow(this._id, read(this._hass, this._id));
      });
      this.shadowRoot.querySelector(".info").addEventListener("click", () => {
        if (isAlarm(this._hass.states[this._id])) openDialog(this._id, this._config);
      });
    }
  }

  // ================================================================ dialog
  const PHONE = "(max-width: 600px), (max-height: 500px)";
  const tint = (percent, color = "--sa-color") => `color-mix(in srgb, var(${color}) ${percent}%, transparent)`;
  const DIALOG_CSS = `
    :host { position: fixed; inset: 0; z-index: 200; display: flex; align-items: center; justify-content: center;
      font-family: var(--ha-font-family-body, Roboto, sans-serif); -webkit-tap-highlight-color: transparent; }
    * { box-sizing: border-box; }
    button, input, select { font: inherit; color: inherit; border: none; margin: 0; }
    button { cursor: pointer; background: none; padding: 0; }
    button:disabled { opacity: .4; cursor: default; }
    :focus-visible { outline: 2px solid var(--sa-color); outline-offset: 2px; }
    .scrim { position: absolute; inset: 0; background: var(--mdc-dialog-scrim-color, rgba(0,0,0,.32)); animation: fade .2s ease-out; transition: opacity .2s; }
    .dlg { position: relative; display: flex; flex-direction: column; width: min(460px, calc(100vw - 32px)); max-height: calc(100vh - 48px); overflow: hidden; outline: none;
      background: var(--ha-dialog-surface-background, var(--card-background-color, #fff)); color: var(--primary-text-color);
      border-radius: var(--ha-dialog-border-radius, 28px); box-shadow: 0 8px 32px rgba(0,0,0,.28); animation: pop .2s ease-out; transition: transform .2s, opacity .2s; }
    .handle { display: none; position: absolute; inset: 0 0 auto; height: 16px; justify-content: center; align-items: center; touch-action: none; }
    .handle span { width: 40px; height: 4px; border-radius: 2px; background: var(--divider-color, rgba(128,128,128,.4)); }
    :host(.closing) .scrim { opacity: 0; }
    :host(.closing) .dlg { opacity: 0; transform: scale(.97); }
    @media ${PHONE} {
      :host { align-items: flex-end; }
      .dlg { width: 100%; max-height: calc(100% - 48px - env(safe-area-inset-top, 0px)); border-radius: 28px 28px 0 0;
        padding-bottom: env(safe-area-inset-bottom, 0px); animation: up .28s cubic-bezier(.2,.8,.2,1); }
      .handle { display: flex; }
      header { padding: 0 4px !important; touch-action: none; }
      :host(.closing) .dlg { opacity: 1; transform: translateY(100%); transition: transform .22s ease-in; }
    }
    @keyframes fade { from { opacity: 0 } }
    @keyframes pop { from { opacity: 0; transform: scale(.96) } }
    @keyframes up { from { transform: translateY(100%) } }
    @media (prefers-reduced-motion: reduce) { .scrim, .dlg { animation: none; transition: none; } }

    /* The same bar as Home Assistant's own more-info: close, area and name, actions. */
    header { display: flex; align-items: center; min-height: 68px; padding: 0 8px; flex: none; }
    header div { flex: 1; min-width: 0; min-height: 48px; padding: 10px 4px; display: flex; flex-direction: column; justify-content: center; }
    h2, header p { margin: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    h2 { font-size: 20px; font-weight: 500; line-height: 24px; }
    header p { font-size: 14px; line-height: 20px; color: var(--secondary-text-color); }
    .round { flex: none; width: 48px; height: 48px; border-radius: 50%; display: flex; align-items: center; justify-content: center; }
    .round ha-icon { --mdc-icon-size: 24px; display: flex; }
    .round:hover { background: ${tint(8, "--primary-text-color")}; }

    .content { overflow-y: auto; overscroll-behavior: contain; padding: 24px; display: flex; flex-direction: column; gap: 24px; }
    h3 { margin: 0 0 8px; font-size: 14px; font-weight: 500; color: var(--secondary-text-color); }
    .box { border-radius: 16px; background: ${tint(5, "--primary-text-color")}; }
    .note { font-size: 13px; color: var(--secondary-text-color); margin: 8px 0 0; }
    .btn { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 48px; padding: 0 16px; border-radius: 14px;
      font-size: 15px; font-weight: 500; background: ${tint(16)}; }
    .btn:not(:disabled):hover { background: ${tint(26)}; }
    .btn ha-icon { --mdc-icon-size: 20px; display: flex; }
    .btn.solid { background: var(--sa-color); color: #fff; }
    .btn.plain { background: ${tint(6, "--primary-text-color")}; }
    .btn.danger { background: ${tint(14, "--error-color")}; color: var(--error-color); }
    .buttons { display: flex; gap: 8px; }
    .buttons .btn { flex: 1; }
    .link { color: var(--primary-color); font-size: 14px; font-weight: 500; padding: 4px 0; }
    .switch { flex: none; position: relative; width: 48px; height: 28px; border-radius: 14px; background: ${tint(28, "--primary-text-color")}; transition: background .15s; }
    .switch::after { content: ""; position: absolute; top: 4px; left: 4px; width: 20px; height: 20px; border-radius: 50%; background: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.3); transition: left .15s; }
    .switch::before { content: ""; position: absolute; inset: -10px; }
    .switch[aria-checked=true] { background: var(--sa-color); }
    .switch[aria-checked=true]::after { left: 24px; }

    .alert { display: flex; align-items: center; gap: 12px; margin: 0; padding: 12px 16px; border-radius: 16px; font-size: 14px; background: ${tint(16)}; }
    .alert ha-icon { flex: none; display: flex; color: var(--sa-color); }
    .now { display: flex; flex-direction: column; align-items: center; gap: 16px; }
    .ring { position: relative; width: 168px; height: 168px; display: flex; flex-direction: column; align-items: center; justify-content: center; }
    .ring svg { position: absolute; inset: 0; transform: rotate(-90deg); }
    .ring b { font-size: 34px; font-weight: 400; line-height: 1.2; }
    .ring span, .now p { font-size: 14px; color: var(--secondary-text-color); margin: 0; }
    .now .buttons { width: 100%; }
    .now .btn { min-height: 60px; font-size: 17px; }

    .morning { display: flex; align-items: center; gap: 16px; padding: 14px 16px; }
    .morning > div { flex: 1; min-width: 0; }
    .morning p { margin: 0; font-size: 14px; color: var(--secondary-text-color); }
    .extra { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
    input[type=time] { background: none; padding: 0; border-radius: 8px; font-variant-numeric: tabular-nums; cursor: pointer; -webkit-appearance: none; appearance: none; text-align: start; }
    input[type=time]::-webkit-calendar-picker-indicator { display: none; }
    input[type=time]::-webkit-date-and-time-value { text-align: start; }
    .big { display: block; font-size: 44px; font-weight: 300; line-height: 1.2; letter-spacing: -.01em; }
    .big.off { color: var(--disabled-text-color, #9e9e9e); }

    .schedule { padding: 0 16px; }
    .schedule + .schedule { border-top: 1px solid var(--divider-color); }
    .line { display: flex; align-items: center; gap: 12px; min-height: 64px; }
    .open { flex: 1; min-width: 0; display: flex; align-items: center; gap: 16px; min-height: 64px; text-align: start; }
    .open time { font-size: 22px; font-variant-numeric: tabular-nums; min-width: 62px; white-space: nowrap; }
    .open span { min-width: 0; font-size: 15px; }
    .open span, .open small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .open small { font-size: 13px; color: var(--secondary-text-color); }
    .open.off { color: var(--disabled-text-color, #9e9e9e); }
    .edit { display: flex; flex-direction: column; gap: 14px; padding: 4px 0 16px; }
    .field { display: flex; align-items: center; justify-content: space-between; gap: 12px; font-size: 15px; min-height: 44px; }
    .input { height: 44px; padding: 0 12px !important; border-radius: 12px !important; background: ${tint(7, "--primary-text-color")} !important; font-size: 16px; min-width: 0; }
    input.input { width: 190px; }
    select.input { max-width: 190px; padding-inline-end: 0 !important; border-inline-end: 10px solid transparent; }
    select.input option { color: initial; }
    .week { display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px; }
    .week button { height: 44px; border-radius: 22px; font-size: 14px; font-weight: 500; background: ${tint(7, "--primary-text-color")}; color: var(--secondary-text-color); }
    .week button[aria-pressed=true] { background: var(--sa-color); color: #fff; }
    .add { width: 100%; margin-top: 8px; }

    .segments { display: flex; padding: 4px; gap: 4px; }
    .segments button { flex: 1; height: 44px; border-radius: 12px; font-size: 15px; font-weight: 500; color: var(--secondary-text-color); }
    .segments button[aria-checked=true] { background: var(--sa-color); color: #fff; }
    .segments + .field { margin-top: 8px; }

    summary { display: flex; align-items: center; justify-content: space-between; min-height: 48px; cursor: pointer; font-size: 14px; font-weight: 500; color: var(--secondary-text-color); list-style: none; }
    summary::-webkit-details-marker { display: none; }
    summary ha-icon { transition: transform .15s; display: flex; }
    details[open] summary ha-icon { transform: rotate(180deg); }
    details .field { min-height: 56px; border-bottom: 1px solid var(--divider-color); }
    details .buttons { margin-top: 16px; }
    .stepper { display: flex; align-items: center; gap: 4px; }
    .stepper span { min-width: 78px; text-align: center; font-variant-numeric: tabular-nums; }
    .stepper button { width: 40px; height: 40px; border-radius: 12px; background: ${tint(16)}; display: flex; align-items: center; justify-content: center; }
    .stepper ha-icon { --mdc-icon-size: 20px; display: flex; }
  `;

  // Settings with a stepper: smallest value, largest value, step.
  const STEPPERS = {
    duration: [5, 180, 5], max_brightness: [5, 100, 5], hold_minutes: [0, 180, 5], snooze_minutes: [1, 60, 1],
  };

  const button = (action, label, icon, cls = "") =>
    `<button class="btn ${cls}" data-do="${action}">${icon ? `<ha-icon icon="${icon}"></ha-icon>` : ""}${esc(label)}</button>`;
  const toggle = (action, on, label) =>
    `<button class="switch" role="switch" aria-checked="${!!on}" aria-label="${esc(label)}" data-do="${action}"></button>`;

  class SunriseAlarmDialog extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._refresh = () => this._render();
      this._onKey = (event) => event.key === "Escape" && this.close();
      this._onPop = () => this.close({ history: false });
      this._waiting = new Map(); // edits that are not sent yet: field → { timer, send }
    }

    open(entityId, config = {}) {
      this._id = entityId;
      this._config = config;
      this._focus = document.activeElement;
      document.body.appendChild(this);
      this.shadowRoot.innerHTML = `<style>${DIALOG_CSS}</style><div class="scrim"></div>
        <div class="dlg" role="dialog" aria-modal="true" tabindex="-1" style="--sa-color:${esc(cssColor(config.color))}">
          <div class="handle"><span></span></div><header></header><div class="content"></div></div>`;
      const $ = (selector) => this.shadowRoot.querySelector(selector);
      this._dlg = $(".dlg");
      this._header = $("header");
      this._content = $(".content");
      $(".scrim").addEventListener("click", () => this.close());
      this._dlg.addEventListener("click", (event) => {
        const target = event.target.closest("[data-do]");
        if (target && !target.disabled) this._do(target.dataset.do, target.dataset);
      });
      this._content.addEventListener("change", (event) => this._edited(event.target));
      this._content.addEventListener("focusout", () => {
        this._send();
        setTimeout(this._refresh); // what was held back while typing
      });
      this._swipeToClose($(".handle"), this._header);
      window.addEventListener(CHANGED, this._refresh);
      document.addEventListener("keydown", this._onKey);
      this._timer = setInterval(this._refresh, 1000);
      // The back button or gesture closes the dialog, like Home Assistant's own.
      history.pushState({ sunriseAlarmDialog: true }, "");
      window.addEventListener("popstate", this._onPop);
      this._render();
      this._dlg.focus();
    }

    /** `history`: "back" undoes our history entry, "replace" leaves it for the next dialog. */
    close({ history: how = "back" } = {}) {
      if (this._closing) return;
      this._send();
      this._closing = true;
      clearInterval(this._timer);
      window.removeEventListener(CHANGED, this._refresh);
      document.removeEventListener("keydown", this._onKey);
      window.removeEventListener("popstate", this._onPop);
      if (how && history.state?.sunriseAlarmDialog) {
        if (how === "back") history.back();
        else history.replaceState(null, "");
      }
      this.classList.add("closing");
      this._focus?.focus?.();
      setTimeout(() => this.remove(), 220);
    }

    _swipeToClose(...zones) {
      let start = null;
      let last = { y: 0, at: 0, speed: 0 };
      const end = (event) => {
        if (start === null) return;
        const distance = Math.max(0, event.clientY - start);
        start = null;
        this._dlg.style.transition = this._dlg.style.transform = "";
        if (distance > 120 || (distance > 30 && last.speed > 0.6)) this.close();
      };
      for (const zone of zones) {
        zone.addEventListener("pointerdown", (event) => {
          if (event.target.closest("button") || !matchMedia(PHONE).matches) return;
          start = event.clientY;
          last = { y: start, at: event.timeStamp, speed: 0 };
          this._dlg.style.transition = "none";
          zone.setPointerCapture(event.pointerId);
        });
        zone.addEventListener("pointermove", (event) => {
          if (start === null) return;
          last = { y: event.clientY, at: event.timeStamp, speed: (event.clientY - last.y) / Math.max(1, event.timeStamp - last.at) };
          this._dlg.style.transform = `translateY(${Math.max(0, event.clientY - start)}px)`;
        });
        zone.addEventListener("pointerup", end);
        zone.addEventListener("pointercancel", end);
      }
    }

    // ---------------------------------------------------------------- actions
    get _a() { return read(getHass(), this._id); }

    _do(action, data) {
      const hass = getHass();
      const a = this._a;
      const id = this._id;
      const schedule = a.schedules.find((s) => s.id === data.id);
      if (action !== "delete") this._deleting = null;
      switch (action) {
        case "close": return this.close();
        case "history":
        case "settings":
          this.close({ history: "replace" });
          return root().dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: id, view: action } }));
        case "stop": return act(id, "stop", {}, { phase: "armed", lights_off_at: null });
        case "snooze": return act(id, "snooze");
        case "run": return act(id, "start");
        case "test": return act(id, "start", { duration: 1 });
        case "tomorrow": return toggleTomorrow(id, { ...a, phase: running(a) ? "armed" : a.phase });
        case "reset": return act(id, "reset_tomorrow");
        case "expand":
          this._open = this._open === data.id ? null : data.id;
          return this._render();
        case "enable": return this._saveSchedule(schedule, { enabled: !schedule.enabled });
        case "day": {
          const days = schedule.days.includes(data.day) ? schedule.days.filter((d) => d !== data.day) : [...schedule.days, data.day];
          return this._saveSchedule(schedule, { days });
        }
        case "delete":
          if (this._deleting !== data.id) {
            this._deleting = data.id;
            return this._render();
          }
          return act(id, "delete_schedule", { schedule_id: data.id }, { schedules: a.schedules.filter((s) => s.id !== data.id) });
        case "add": return this._add(hass, a);
        case "mode": return this._setMode(a, data.mode);
        case "step": {
          const [min, max, step] = STEPPERS[data.key];
          const next = data.dir > 0 ? Math.floor(a[data.key] / step + 1) * step : Math.ceil(a[data.key] / step - 1) * step;
          return this._later(data.key, { [data.key]: Math.min(max, Math.max(min, next)) }, 600);
        }
      }
    }

    _saveSchedule(schedule, changes) {
      const schedules = this._a.schedules.map((s) => (s.id === schedule.id ? { ...s, ...changes } : s));
      return act(this._id, "save_schedule", { schedule_id: schedule.id, ...changes }, { schedules });
    }
    async _add(hass, a) {
      const names = a.schedules.map((s) => s.name);
      let number = a.schedules.length + 1;
      while (names.includes(`${t(hass, "new_name")} ${number}`)) number += 1;
      const known = a.schedules.map((s) => s.id);
      await act(this._id, "save_schedule", { name: `${t(hass, "new_name")} ${number}`, time: "07:30:00", days: [] });
      this._open = this._a.schedules.find((s) => !known.includes(s.id))?.id;
      this._render();
      this.shadowRoot.querySelector(".edit")?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
    _setMode(a, mode) {
      if (mode === "on") return act(this._id, "resume", {}, { phase: running(a) ? a.phase : "armed", paused_until: null });
      if (mode === "off") return act(this._id, "switch.turn_off", {}, { phase: "off", paused_until: null });
      const until = a.paused_until || inDays(7);
      return act(this._id, "pause", { until }, { phase: running(a) ? a.phase : "paused", paused_until: until });
    }

    /** Typed or picked values are sent after a pause, as pickers report every turn of the wheel. */
    _later(field, settings, delay) {
      clearTimeout(this._waiting.get(field)?.timer);
      const entry = { values: settings };
      this._drop(field);
      patches.set(this._id, [...(patches.get(this._id) || []), entry]);
      const send = () => {
        this._drop(field);
        act(this._id, "configure", settings, settings);
      };
      this._waiting.set(field, { timer: setTimeout(send, delay), send, entry });
      changed();
    }
    _drop(field) {
      const waiting = this._waiting.get(field);
      if (!waiting) return;
      clearTimeout(waiting.timer);
      this._waiting.delete(field);
      if (waiting.entry) patches.set(this._id, (patches.get(this._id) || []).filter((other) => other !== waiting.entry));
    }
    _send() {
      for (const { timer, send } of [...this._waiting.values()]) {
        clearTimeout(timer);
        send();
      }
    }

    _edited(input) {
      const { field, id } = input.dataset;
      const value = input.value.trim();
      if (!field) return;
      if (!value) return this._render(true);
      const schedule = this._a.schedules.find((s) => s.id === id);
      const save = {
        tomorrow: () => act(this._id, "set_tomorrow", { time: `${value}:00` },
          { tomorrow: { ...this._a.tomorrow, time: value, source: value === this._a.tomorrow.schedule_time && this._a.phase === "armed" ? "schedule" : "one_off" } }),
        time: () => this._saveSchedule(schedule, { time: `${value}:00` }),
        name: () => this._saveSchedule(schedule, { name: value }),
        until: () => act(this._id, "pause", { until: value }, { paused_until: value }),
        profile: () => act(this._id, "configure", { profile: value }, { profile: value }),
      }[field];
      const key = `${field}-${id || ""}`;
      this._drop(key);
      const send = () => {
        this._drop(key);
        save();
      };
      if (input.type !== "time" && input.type !== "date") return send();
      this._waiting.set(key, { timer: setTimeout(send, 1000), send });
    }

    // ----------------------------------------------------------------- render
    _render(force = false) {
      if (this._closing) return;
      const hass = getHass();
      if (!isAlarm(hass?.states[this._id])) return this.close();
      const a = this._a;
      // Never pull a field away from under the user's fingers.
      if (force !== true && this.shadowRoot.activeElement?.matches("input, select")) return;
      const left = a.phase === "sunrise" && a.sunrise_end ? Math.max(0, Math.ceil((new Date(a.sunrise_end) - Date.now()) / 60000)) : null;
      const lost = a.lights.filter((id) => (hass.states[id]?.state ?? "unavailable") === "unavailable")
        .map((id) => hass.states[id]?.attributes.friendly_name || id);
      const drawn = JSON.stringify([a, lost, left, this._open, this._deleting, inDays(0), hass.locale]);
      if (force !== true && drawn === this._drawn) return;
      this._drawn = drawn;

      const area = areaName(hass, this._id);
      const round = (action, icon) =>
        `<button class="round" data-do="${action}" aria-label="${esc(t(hass, action))}"><ha-icon icon="${icon}"></ha-icon></button>`;
      this._header.innerHTML = `${round("close", "mdi:close")}
        <div>${area ? `<p>${esc(area)}</p>` : ""}<h2>${esc(this._config.name || a.friendly_name)}</h2></div>
        ${hass.config.components.includes("history") ? round("history", "mdi:chart-box-outline") : ""}
        ${hass.user?.is_admin === false ? "" : round("settings", "mdi:cog-outline")}`;
      this._dlg.setAttribute("aria-label", this._config.name || a.friendly_name);

      const focused = this.shadowRoot.activeElement?.dataset;
      const scroll = this._content.scrollTop;
      const details = this._content.querySelector("details")?.open;
      this._content.innerHTML = [
        lost.length ? `<p class="alert"><ha-icon icon="mdi:lightbulb-alert-outline"></ha-icon>${esc(t(hass, "unreachable", { lights: lost.join(", ") }))}</p>` : "",
        a.skipped ? `<p class="alert"><ha-icon icon="mdi:alarm-off"></ha-icon>${esc(t(hass, "conditions", { time: fmtTime(hass, a.skipped) }))}</p>` : "",
        this._now(hass, a, left), this._tomorrow(hass, a), this._schedules(hass, a), this._mode(hass, a), this._settings(hass, a, details),
      ].join("");
      this._content.scrollTop = scroll;
      if (focused?.do) { // keep the keyboard where it was
        const same = Object.entries(focused).map(([key, value]) => `[data-${key}="${CSS.escape(value)}"]`).join("");
        this._dlg.querySelector(same)?.focus({ preventScroll: true });
      }
    }

    _now(hass, a, left) {
      const snooze = button("snooze", `${t(hass, "snooze")} ${a.snooze_minutes} ${t(hass, "min")}`, "mdi:alarm-snooze", "solid");
      if (a.phase === "sunrise" && a.sunrise_end) {
        const r = 76;
        const length = 2 * Math.PI * r;
        const span = new Date(a.sunrise_end) - new Date(a.sunrise_start);
        const progress = Math.min(1, Math.max(0, (Date.now() - new Date(a.sunrise_start)) / span));
        const circle = (stroke, rest = "") => `<circle cx="84" cy="84" r="${r}" fill="none" stroke="${stroke}" stroke-width="10" ${rest}/>`;
        return `<section class="now"><div class="ring">
          <svg viewBox="0 0 168 168" aria-hidden="true">${circle(tint(18))}${circle("var(--sa-color)", `stroke-linecap="round" stroke-dasharray="${length}" stroke-dashoffset="${length * (1 - progress)}"`)}</svg>
          <b>${left} ${esc(t(hass, "min"))}</b><span>${esc(t(hass, "left"))}</span></div>
          <div class="buttons">${snooze}${button("stop", t(hass, "stop"), "mdi:stop")}</div></section>`;
      }
      if (a.phase === "snoozed" && a.snoozed_until) {
        return `<section class="now"><p>${esc(t(hass, "snoozed_until", { time: fmtTime(hass, a.snoozed_until) }))}</p>
          <div class="buttons">${button("stop", t(hass, "stop"), "mdi:stop")}</div></section>`;
      }
      if (a.phase === "finished") {
        const off = a.lights_off_at ? ` · ${lower(t(hass, "lights_off_at", { time: fmtTime(hass, a.lights_off_at) }))}` : "";
        return `<section class="now"><p>${esc(t(hass, "finished") + off)}</p>
          <div class="buttons">${snooze}${button("stop", t(hass, "lights_off"), "mdi:lightbulb-off-outline")}</div></section>`;
      }
      return "";
    }

    _tomorrow(hass, a) {
      const { date, time, source, schedule, schedule_time: scheduled, default_time: fallback } = a.tomorrow;
      const reason = {
        schedule, one_off: t(hass, "only_day"), skipped: t(hass, "skipped"),
        paused: t(hass, a.phase === "off" ? "all_off" : "paused_day"), none: t(hass, "no_schedule"),
      }[source];
      const paused = a.phase === "paused" || a.phase === "off";
      const later = !time && a.next_wake && a.next_wake.slice(0, 10) !== date
        ? ` · ${lower(t(hass, "next", { time: `${dayName(hass, a.next_wake, true)} ${fmtTime(hass, a.next_wake)}` }))}` : "";
      const back = source === "one_off" && scheduled && !paused
        ? `<p>${esc(t(hass, "schedule_says", { time: fmtTime(hass, scheduled) }))}</p><button class="link" data-do="reset">${esc(t(hass, "reset"))}</button>` : "";
      const day = dayName(hass, date);
      return `<section><h3>${esc(day)}, ${esc(fmtDate(hass, date, { weekday: "long", day: "numeric", month: "long" }))}</h3>
        <div class="box morning"><div>
          ${this._timeInput(hass, "tomorrow", "", time || scheduled || fallback, `big ${time ? "" : "off"}`, day)}
          <p>${esc(reason + later)}</p>${back ? `<div class="extra">${back}</div>` : ""}</div>
          ${toggle("tomorrow", time, day)}</div></section>`;
    }

    _timeInput(hass, field, id, value, cls, label) {
      // The browser formats the field by its language, so pick one with the right clock.
      return `<input type="time" required class="${cls}" lang="${hour12(hass) ? "en-US" : "en-GB"}" data-field="${field}" data-id="${esc(id)}"
        value="${esc(value.slice(0, 5))}" aria-label="${esc(label)}">`;
    }

    _schedules(hass, a) {
      const byTime = [...a.schedules].sort((x, y) => x.time.localeCompare(y.time));
      const double = week(hass).filter((day) => a.schedules.filter((s) => s.enabled && s.days.includes(day)).length > 1);
      const row = (s) => {
        const open = this._open === s.id;
        return `<div class="schedule"><div class="line">
          <button class="open ${s.enabled ? "" : "off"}" data-do="expand" data-id="${esc(s.id)}" aria-expanded="${open}">
            <time>${esc(fmtTime(hass, s.time))}</time><span>${esc(s.name)}<small>${esc(daysText(hass, s))}</small></span></button>
          <button class="switch" role="switch" aria-checked="${s.enabled}" aria-label="${esc(s.name)}" data-do="enable" data-id="${esc(s.id)}"></button>
        </div>${open ? this._editor(hass, s) : ""}</div>`;
      };
      return `<section><h3>${esc(t(hass, "schedules"))}</h3>
        ${byTime.length ? `<div class="box">${byTime.map(row).join("")}</div>` : ""}
        ${double.length ? `<p class="note">${esc(t(hass, "overlap", { days: double.map((day) => weekdayName(hass, day, "short")).join(", ") }))}</p>` : ""}
        ${button("add", t(hass, "add"), "mdi:plus", "plain add")}</section>`;
    }

    _editor(hass, s) {
      const sure = this._deleting === s.id;
      return `<div class="edit">
        <label class="field">${esc(t(hass, "time"))}${this._timeInput(hass, "time", s.id, s.time, "input", t(hass, "time"))}</label>
        <div class="week" role="group" aria-label="${esc(t(hass, "days"))}">${week(hass).map((day) =>
          `<button data-do="day" data-id="${esc(s.id)}" data-day="${day}" aria-pressed="${s.days.includes(day)}" aria-label="${esc(weekdayName(hass, day, "long"))}">${esc(weekdayName(hass, day, "short").slice(0, 2))}</button>`).join("")}</div>
        <label class="field">${esc(t(hass, "name"))}<input class="input" type="text" maxlength="40" data-field="name" data-id="${esc(s.id)}" value="${esc(s.name)}"></label>
        <button class="btn ${sure ? "danger" : "plain"}" data-do="delete" data-id="${esc(s.id)}"><ha-icon icon="mdi:delete-outline"></ha-icon>${esc(t(hass, sure ? "remove_sure" : "remove"))}</button>
      </div>`;
    }

    _mode(hass, a) {
      const mode = a.paused_until ? "pause" : a.phase === "off" ? "off" : "on";
      const option = (key) => `<button role="radio" aria-checked="${mode === key}" data-do="mode" data-mode="${key}">${esc(t(hass, `mode_${key}`))}</button>`;
      return `<section><h3>${esc(t(hass, "mode"))}</h3>
        <div class="box segments" role="radiogroup" aria-label="${esc(t(hass, "mode"))}">${["on", "pause", "off"].map(option).join("")}</div>
        ${a.paused_until ? `<label class="field">${esc(t(hass, "until"))}
          <input class="input" type="date" required data-field="until" min="${inDays(0)}" value="${esc(a.paused_until)}"></label>` : ""}</section>`;
    }

    _settings(hass, a, open) {
      const value = (key) =>
        key === "max_brightness" ? `${Math.round(a[key])}%`
          : key === "hold_minutes" && !a[key] ? t(hass, "stay_on") : `${Number(a[key])} ${t(hass, "min")}`;
      const stepper = (key) => {
        const [min, max] = STEPPERS[key];
        const label = t(hass, key);
        const step = (dir, icon, end) =>
          `<button data-do="step" data-key="${key}" data-dir="${dir}" aria-label="${esc(label)} ${dir > 0 ? "+" : "−"}" ${end ? "disabled" : ""}><ha-icon icon="${icon}"></ha-icon></button>`;
        return `<div class="field">${esc(label)}<div class="stepper">${step(-1, "mdi:minus", a[key] <= min)}
          <span>${esc(value(key))}</span>${step(1, "mdi:plus", a[key] >= max)}</div></div>`;
      };
      return `<details ${open ? "open" : ""}><summary>${esc(t(hass, "light"))}<ha-icon icon="mdi:chevron-down"></ha-icon></summary>
        ${stepper("duration")}${stepper("max_brightness")}
        <label class="field">${esc(t(hass, "profile"))}<select class="input" data-field="profile">${PROFILES.map((key) =>
          `<option value="${key}" ${key === a.profile ? "selected" : ""}>${esc(t(hass, key))}</option>`).join("")}</select></label>
        ${stepper("hold_minutes")}${stepper("snooze_minutes")}
        <div class="buttons">${button("test", t(hass, "test"), "mdi:test-tube", "plain")}${button("run", t(hass, "run"), "mdi:weather-sunset-up", "plain")}</div></details>`;
    }
  }

  const openDialog = (entityId, config) => {
    document.querySelector(DIALOG)?.close({ history: "replace" });
    document.createElement(DIALOG).open(entityId, config);
  };

  // Tapping the alarm anywhere else in Home Assistant opens the same dialog.
  // Its settings and other views (`detail.view`) still go to the original.
  window.addEventListener("hass-more-info", (event) => {
    const { entityId, view } = event.detail || {};
    const hass = getHass();
    if (!entityId || view || !hass || !isAlarm(hass.states[entityId])) return;
    if (hass.entities?.[entityId] && hass.entities[entityId].platform !== DOMAIN) return;
    event.stopImmediatePropagation();
    openDialog(entityId);
  }, true);

  // Home Assistant boots a scoped custom element registry that replaces
  // window.customElements. This small module can win the race against the app,
  // and would then define its elements in the registry nobody looks at. Wait
  // for Home Assistant's own element, which exists once its registry does.
  (function register() {
    if (!customElements.get("home-assistant")) {
      setTimeout(register, 50);
      return;
    }
    customElements.define(CARD, SunriseAlarmCard);
    customElements.define(DIALOG, SunriseAlarmDialog);
  })();

  window.customCards = window.customCards || [];
  window.customCards.push({
    type: CARD,
    name: "Sunrise Alarm",
    description: t({ language: navigator.language }, "card"),
    documentationURL: "https://github.com/thomastunc/sunrise-alarm",
    preview: true,
  });
})();
