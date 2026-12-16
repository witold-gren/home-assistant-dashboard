// A calendar over the list of recordings: one day or a span of days, so a day is found without scrolling to it. The
// days with something to show stand out; nothing changes in the list until "Show".

import { LitElement, css, html, nothing } from "../vendor/lit-all.min.js";
import { translate } from "./i18n.js";
import { dateOf, localDay, shiftDay, weekOf } from "./recordings.js";
import { tokens } from "./styles.js";

/** The weeks (Monday first) a month is drawn with; `month` is any day of it. */
export function monthWeeks(month) {
  const first = `${month.slice(0, 8)}01`;
  const weeks = [];
  for (let monday = weekOf(first)[0]; monday < first || monday.slice(0, 7) === first.slice(0, 7); monday = shiftDay(monday, 7)) {
    weeks.push(weekOf(monday));
  }
  return weeks;
}

export function shiftMonth(month, by) {
  const date = dateOf(`${month.slice(0, 8)}01`);
  date.setMonth(date.getMonth() + by);
  return localDay(date);
}

export const inRange = (day, range) => !range || (range.from <= day && day <= range.to);

/** "15 Dec", "12 – 15 Dec": a chosen day or span in the language of the user, with the year when it is not this one. */
export function rangeLabel(language, { from, to }, now = new Date()) {
  const year = [from, to].some((day) => Number(day.slice(0, 4)) !== now.getFullYear());
  const format = new Intl.DateTimeFormat(language, { day: "numeric", month: "short", ...(year ? { year: "numeric" } : {}) });
  return from === to ? format.format(dateOf(from)) : format.formatRange(dateOf(from), dateOf(to));
}

export class HomeDashboardDayRange extends LitElement {
  static properties = {
    hass: { attribute: false },
    // The days with recordings or pictures, and what is chosen now ({ from, to } or null).
    days: { attribute: false },
    range: { attribute: false },
    _draft: { state: true },
    _month: { state: true },
  };

  willUpdate() {
    if (this._month) return;
    this._draft = this.range ?? null;
    this._month = this.range?.to ?? [...(this.days ?? [])].sort().at(-1) ?? localDay(new Date());
  }

  _t(key, values) {
    return translate(this.hass.language, key, values);
  }

  // The first tap is one day, the second makes a span of it, the third begins again.
  _pick(day) {
    const { from, to } = this._started ? this._draft : {};
    if (from && from === to && day !== from) {
      this._draft = day < from ? { from: day, to: from } : { from, to: day };
      this._started = false;
      return;
    }
    this._draft = { from: day, to: day };
    this._started = true;
  }

  _last(days, until = localDay(new Date())) {
    this._draft = { from: shiftDay(until, 1 - days), to: until };
    this._started = false;
    this._month = until;
  }

  _send(range) {
    this.dispatchEvent(new CustomEvent("day-range", { detail: { range } }));
  }

  render() {
    if (!this.hass) return nothing;
    const { language } = this.hass;
    const has = new Set(this.days ?? []);
    const today = localDay(new Date());
    const oldest = [...has].sort()[0] ?? today;
    const month = this._month.slice(0, 7);
    const draft = this._draft;
    const found = draft ? [...has].filter((day) => inRange(day, draft)).length : 0;
    const quick = [
      ["today", 1, today],
      ["yesterday", 1, shiftDay(today, -1)],
      ["week", 7, today],
      ["month", 30, today],
    ];
    return html`
      <div class="quick">
        ${quick.map(
          ([key, days, until]) => html`<button data-range-quick=${key} @click=${() => this._last(days, until)}>${this._t(`range_${key}`)}</button>`,
        )}
      </div>
      <div class="head">
        <button aria-label=${this._t("range_month_earlier")} data-range-month="-1" ?disabled=${month <= oldest.slice(0, 7)}
          @click=${() => (this._month = shiftMonth(this._month, -1))}>
          <ha-icon icon="mdi:chevron-left"></ha-icon>
        </button>
        <strong data-range-title>${new Intl.DateTimeFormat(language, { month: "long", year: "numeric" }).format(dateOf(this._month))}</strong>
        <button aria-label=${this._t("range_month_later")} data-range-month="1" ?disabled=${month >= today.slice(0, 7)}
          @click=${() => (this._month = shiftMonth(this._month, 1))}>
          <ha-icon icon="mdi:chevron-right"></ha-icon>
        </button>
      </div>
      <div class="grid">
        ${weekOf(today).map((day) => html`<small>${new Intl.DateTimeFormat(language, { weekday: "short" }).format(dateOf(day))}</small>`)}
        ${monthWeeks(this._month)
          .flat()
          .map((day) => {
            if (day.slice(0, 7) !== month) return html`<span></span>`;
            const inside = Boolean(draft) && inRange(day, draft);
            const edge = inside && (day === draft.from || day === draft.to);
            return html`<button
              class="day ${has.has(day) ? "has" : ""} ${inside ? "inside" : ""} ${edge ? "edge" : ""} ${day === draft?.from ? "first" : ""} ${day === draft?.to ? "last" : ""}"
              aria-pressed=${inside ? "true" : "false"}
              aria-label=${new Intl.DateTimeFormat(language, { day: "numeric", month: "long" }).format(dateOf(day))}
              data-range-day=${day}
              ?disabled=${day > today}
              @click=${() => this._pick(day)}
            >
              <span>${Number(day.slice(8))}</span>
            </button>`;
          })}
      </div>
      <p data-range-hint>
        ${!draft ? this._t("range_hint") : `${rangeLabel(language, draft)} · ${this._t("range_found", { count: found })}`}
      </p>
      <div class="actions">
        <button data-range-all @click=${() => this._send(null)}>${this._t("range_all")}</button>
        <button class="go" data-range-show ?disabled=${!found} @click=${() => this._send(draft)}>${this._t("range_show")}</button>
      </div>
    `;
  }

  static styles = [
    tokens,
    css`
      :host {
        display: block;
        color: #ffffff;
      }
      button {
        all: unset;
        box-sizing: border-box;
        text-align: center;
        cursor: pointer;
      }
      button[disabled] {
        opacity: 0.35;
        cursor: default;
      }
      button:focus-visible {
        outline: 2px solid #ffffff;
        outline-offset: 1px;
      }
      .quick {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 6px;
      }
      .quick button {
        padding: 8px 2px;
        border-radius: 12px;
        font-size: 13px;
        white-space: nowrap;
        background: rgba(255, 255, 255, 0.14);
      }
      .head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin: 10px 0 4px;
      }
      .head strong {
        font-size: 16px;
        font-weight: 600;
      }
      .head strong::first-letter {
        text-transform: uppercase;
      }
      .head button {
        display: grid;
        place-items: center;
        width: 44px;
        height: 44px;
        --mdc-icon-size: 26px;
      }
      .grid {
        display: grid;
        grid-template-columns: repeat(7, 1fr);
        row-gap: 2px;
        text-align: center;
      }
      .grid small {
        padding-bottom: 4px;
        font-size: 12px;
        color: rgba(255, 255, 255, 0.55);
      }
      .day {
        display: grid;
        place-items: center;
        height: 40px;
        font-size: 16px;
        color: rgba(255, 255, 255, 0.4);
        font-variant-numeric: tabular-nums;
      }
      .day.has {
        font-weight: 600;
        color: #ffffff;
      }
      .day span {
        position: relative;
        display: grid;
        place-items: center;
        width: 38px;
        height: 38px;
        border-radius: 50%;
      }
      /* A dot under a day with something to show: not by the colour of the number alone. */
      .day.has span::after {
        content: "";
        position: absolute;
        bottom: 4px;
        width: 4px;
        height: 4px;
        border-radius: 50%;
        background: currentColor;
      }
      .day.inside {
        background: rgba(255, 159, 10, 0.25);
      }
      .day.first {
        border-radius: 20px 0 0 20px;
      }
      .day.last {
        border-radius: 0 20px 20px 0;
      }
      .day.first.last {
        background: none;
      }
      .day.edge span {
        color: #17181a;
        background: #ff9f0a;
      }
      p {
        min-height: 20px;
        margin: 8px 0 12px;
        font-size: 14px;
        line-height: 20px;
        color: rgba(255, 255, 255, 0.75);
      }
      .actions {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 10px;
      }
      .actions button {
        padding: 12px;
        border-radius: 14px;
        font-weight: 600;
        background: rgba(255, 255, 255, 0.14);
      }
      .actions .go {
        background: #2b6cb0;
      }
    `,
  ];
}

// Defined here and not in main.js: after an update the cache of Home Assistant can give the new list of recordings with
// the main.js of before, which would not know this element and leave the window empty.
const TAG = "home-dashboard-day-range";
if (!window.customElements.get(TAG)) window.customElements.define(TAG, HomeDashboardDayRange);
