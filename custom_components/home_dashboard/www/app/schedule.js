// The week of a schedule helper (`schedule.*`) in the window of a tile with `schedule:` — e.g. an automation that
// works by its hours. Each day shows its hours; an administrator taps a day to change them (Home Assistant keeps
// a schedule in its storage and lets only administrators change it: `schedule/list`, `schedule/update`). Anybody
// else sees whether it is on now and when it changes next.

import { LitElement, css, html, nothing } from "../vendor/lit-all.min.js";
import { translate } from "./i18n.js";
import { tokens } from "./styles.js";

export const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

/** "07:00:00" → "07:00"; the end of a day stays "24:00". */
export const shortTime = (time) => String(time ?? "").slice(0, 5);

/** "07:00" → "07:00:00"; an end at "00:00" is midnight at the end of the day, "24:00:00". */
export function fullTime(value, end = false) {
  const time = String(value ?? "").slice(0, 5);
  if (end && (time === "00:00" || time === "24:00")) return "24:00:00";
  return `${time}:00`;
}

/** What is wrong with the hours of a day, as a key of the texts; null when nothing. */
export function rangesProblem(ranges) {
  const sorted = ranges
    .map((range) => ({ from: fullTime(range.from), to: fullTime(range.to, true) }))
    .sort((a, b) => a.from.localeCompare(b.from));
  let before = null;
  for (const range of sorted) {
    if (!/^\d\d:\d\d:00$/.test(range.from) || !/^\d\d:\d\d:00$/.test(range.to)) return "schedule_bad_time";
    if (range.from >= range.to) return "schedule_end_before_start";
    if (before && before > range.from) return "schedule_overlap";
    before = range.to;
  }
  return null;
}

/** Monday is 0, as the days of a schedule. */
const todayIndex = (now = new Date()) => (now.getDay() + 6) % 7;

export class HomeDashboardSchedule extends LitElement {
  static properties = {
    hass: { attribute: false },
    entity: { type: String },
    _item: { state: true },
    _failed: { state: true },
    _day: { state: true },
    _draft: { state: true },
    _error: { state: true },
    _saving: { state: true },
  };

  connectedCallback() {
    super.connectedCallback();
    this._load();
  }

  _t(key, values) {
    return translate(this.hass.language, key, values);
  }

  get _admin() {
    return Boolean(this.hass.user?.is_admin);
  }

  async _load() {
    if (!this._admin) return;
    try {
      const entry = await this.hass.callWS({ type: "config/entity_registry/get", entity_id: this.entity });
      const items = await this.hass.callWS({ type: "schedule/list" });
      this._item = items.find((item) => item.id === entry?.unique_id) ?? null;
      this._failed = !this._item;
    } catch {
      this._failed = true;
    }
  }

  _dayName(index, style = "long") {
    // 1 January 2024 was a Monday.
    return new Intl.DateTimeFormat(this.hass.language, { weekday: style }).format(new Date(2024, 0, 1 + index));
  }

  _edit(index) {
    if (!this._item || this._saving) return;
    this._error = null;
    if (this._day === index) {
      this._day = null;
      return;
    }
    this._day = index;
    this._draft = (this._item[DAYS[index]] ?? []).map((range) => ({ ...range, from: shortTime(range.from), to: shortTime(range.to) === "24:00" ? "00:00" : shortTime(range.to) }));
  }

  _change(position, key, value) {
    this._draft = this._draft.map((range, index) => (index === position ? { ...range, [key]: value } : range));
    this._error = null;
  }

  _add() {
    const last = this._draft.at(-1);
    const from = last && last.to !== "00:00" ? last.to : "08:00";
    const hour = Math.min(23, Number(from.slice(0, 2)) + 1);
    this._draft = [...this._draft, { from, to: `${String(hour).padStart(2, "0")}:${from.slice(3, 5)}` }];
    this._error = null;
  }

  _remove(position) {
    this._draft = this._draft.filter((_, index) => index !== position);
    this._error = null;
  }

  async _save() {
    const problem = rangesProblem(this._draft);
    if (problem) {
      this._error = this._t(problem);
      return;
    }
    const day = DAYS[this._day];
    const edited = this._draft
      .map((range) => ({ ...range, from: fullTime(range.from), to: fullTime(range.to, true) }))
      .sort((a, b) => a.from.localeCompare(b.from));
    // Every day goes with it: a day left out would be emptied.
    const days = Object.fromEntries(DAYS.map((name) => [name, name === day ? edited : this._item[name] ?? []]));
    const { id, name, icon } = this._item;
    this._saving = true;
    try {
      const saved = await this.hass.callWS({ type: "schedule/update", schedule_id: id, name, ...(icon ? { icon } : {}), ...days });
      this._item = saved ?? { ...this._item, ...days };
      this._day = null;
    } catch (error) {
      this._error = this._t("schedule_failed", { reason: error?.message ?? error });
    } finally {
      this._saving = false;
    }
  }

  // Whether it is on now, and when that changes: the state and `next_event` of the helper.
  _renderNow() {
    const state = this.hass.states[this.entity];
    if (!state) return nothing;
    const next = state.attributes?.next_event ? new Date(state.attributes.next_event) : null;
    const when = next
      ? new Intl.DateTimeFormat(this.hass.language, {
          weekday: todayIndex(next) === todayIndex() && next - Date.now() < 86_400_000 ? undefined : "long",
          hour: "2-digit",
          minute: "2-digit",
        }).format(next)
      : null;
    const key = state.state === "on" ? (when ? "schedule_on_until" : "schedule_on") : when ? "schedule_off_until" : "schedule_off";
    return html`<p class="now ${state.state === "on" ? "on" : ""}" data-schedule-now>
      <ha-icon icon=${state.state === "on" ? "mdi:calendar-check" : "mdi:calendar-clock"}></ha-icon>${this._t(key, { when })}
    </p>`;
  }

  _renderDay(index) {
    const ranges = this._item[DAYS[index]] ?? [];
    const open = this._day === index;
    const today = index === todayIndex();
    return html`<div class="day ${open ? "open" : ""} ${today ? "today" : ""}" data-schedule-day=${DAYS[index]}>
      <button class="row" aria-expanded=${open} @click=${() => this._edit(index)}>
        <span class="name">${this._dayName(index)}${today ? html`<small>${this._t("schedule_today")}</small>` : nothing}</span>
        <span class="hours" data-schedule-hours>
          ${ranges.length
            ? ranges.map((range) => html`<span class="range">${shortTime(range.from)}–${shortTime(range.to)}</span>`)
            : html`<span class="none">${this._t("schedule_none")}</span>`}
        </span>
        <ha-icon class="chevron" icon=${open ? "mdi:chevron-up" : "mdi:pencil-outline"}></ha-icon>
      </button>
      ${open ? this._renderEditor() : nothing}
    </div>`;
  }

  _renderEditor() {
    return html`<div class="editor" data-schedule-editor>
      ${this._draft.map(
        (range, position) => html`<div class="edit-range" data-schedule-range=${position}>
          <label><span>${this._t("schedule_from")}</span>
            <input type="time" step="300" data-schedule-from .value=${range.from}
              @change=${(event) => this._change(position, "from", event.target.value)} /></label>
          <label><span>${this._t("schedule_to")}</span>
            <input type="time" step="300" data-schedule-to .value=${range.to}
              @change=${(event) => this._change(position, "to", event.target.value)} /></label>
          <button class="remove" aria-label=${this._t("schedule_remove")} data-schedule-remove @click=${() => this._remove(position)}>
            <ha-icon icon="mdi:close"></ha-icon>
          </button>
        </div>`,
      )}
      ${this._draft.length ? nothing : html`<p class="empty">${this._t("schedule_day_off")}</p>`}
      <button class="add" data-schedule-add @click=${this._add}><ha-icon icon="mdi:plus"></ha-icon>${this._t("schedule_add")}</button>
      ${this._error ? html`<p class="error" data-schedule-error>${this._error}</p>` : nothing}
      <div class="buttons">
        <button data-schedule-cancel ?disabled=${this._saving} @click=${() => this._edit(this._day)}>${this._t("schedule_cancel")}</button>
        <button class="save" data-schedule-save ?disabled=${this._saving} @click=${this._save}>
          ${this._saving ? this._t("schedule_saving") : this._t("schedule_save")}
        </button>
      </div>
    </div>`;
  }

  render() {
    if (!this.hass || !this.entity) return nothing;
    return html`<section class="schedule" data-schedule>
      <h3>${this._t("schedule_title")}</h3>
      ${this._renderNow()}
      ${this._item
        ? html`<div class="week">${DAYS.map((_, index) => this._renderDay(index))}</div>
            <p class="note">${this._t("schedule_every_week")}</p>`
        : this._admin && this._failed
          ? html`<p class="note" data-schedule-missing>${this._t("schedule_missing")}</p>`
          : nothing}
    </section>`;
  }

  static styles = [
    tokens,
    css`
      :host {
        display: block;
      }
      .schedule {
        display: flex;
        flex-direction: column;
        gap: 10px;
      }
      h3 {
        margin: 0;
        font-size: 13px;
        font-weight: 600;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: var(--hd-text-muted);
      }
      .now {
        display: flex;
        gap: 8px;
        align-items: center;
        margin: 0;
        --mdc-icon-size: 20px;
      }
      .now.on ha-icon {
        color: var(--hd-accent, #2b6cb0);
      }
      .week {
        display: flex;
        flex-direction: column;
        gap: 6px;
      }
      .day {
        border-radius: 16px;
        background: var(--hd-off);
      }
      .day.today {
        box-shadow: inset 0 0 0 2px var(--hd-accent, #2b6cb0);
      }
      button {
        font: inherit;
        color: inherit;
        border: 0;
        cursor: pointer;
      }
      .row {
        display: flex;
        gap: 10px;
        align-items: center;
        width: 100%;
        min-height: 48px;
        padding: 8px 14px;
        text-align: left;
        background: none;
        --mdc-icon-size: 18px;
      }
      .name {
        display: flex;
        flex-direction: column;
        min-width: 110px;
        font-weight: 500;
        text-transform: capitalize;
      }
      .name small {
        font-weight: 400;
        text-transform: none;
        color: var(--hd-text-muted);
      }
      .hours {
        display: flex;
        flex: 1;
        flex-wrap: wrap;
        gap: 6px;
      }
      .range {
        padding: 3px 10px;
        border-radius: 10px;
        background: var(--hd-surface, rgba(255, 255, 255, 0.12));
        font-variant-numeric: tabular-nums;
      }
      .none,
      .note,
      .empty {
        color: var(--hd-text-muted);
      }
      .chevron {
        color: var(--hd-text-muted);
      }
      .editor {
        display: flex;
        flex-direction: column;
        gap: 10px;
        padding: 4px 14px 14px;
      }
      .edit-range {
        display: flex;
        gap: 10px;
        align-items: end;
      }
      .edit-range label {
        display: flex;
        flex: 1;
        flex-direction: column;
        gap: 4px;
        font-size: 13px;
        color: var(--hd-text-muted);
      }
      input {
        box-sizing: border-box;
        height: 44px;
        padding: 0 10px;
        font: inherit;
        font-size: 17px;
        color: var(--hd-text);
        border: 1px solid var(--hd-outline);
        border-radius: 12px;
        background: var(--hd-surface);
      }
      .remove {
        display: grid;
        place-items: center;
        width: 44px;
        height: 44px;
        border-radius: 12px;
        background: var(--hd-surface, rgba(255, 255, 255, 0.12));
      }
      .add {
        display: flex;
        gap: 6px;
        align-items: center;
        align-self: flex-start;
        padding: 10px 14px;
        border-radius: 12px;
        background: var(--hd-surface, rgba(255, 255, 255, 0.12));
        --mdc-icon-size: 18px;
      }
      .buttons {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 10px;
      }
      .buttons button {
        min-height: 44px;
        border-radius: 12px;
        background: var(--hd-surface, rgba(255, 255, 255, 0.12));
      }
      .buttons .save {
        color: #ffffff;
        background: #2b6cb0;
      }
      .error {
        margin: 0;
        color: var(--hd-alert, #e5383b);
      }
      .note,
      .empty {
        margin: 0;
        font-size: 13px;
      }
    `,
  ];
}
