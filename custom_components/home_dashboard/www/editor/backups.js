// The daily copies of what each person arranged for themselves (backups.py): every day at 03:15 the integration
// keeps each person's own layout (My layout: backgrounds, order and hidden rooms, cameras, chips and scenes,
// favourites, look) for 14 days. Here an administrator sees them by day and gives one back: it reaches that person's
// open dashboards at once. What the person had just before is kept, so a restore can be undone. Shared settings
// have their own History (published versions) and are not here.

import { LitElement, css, html, nothing } from "../vendor/lit-all.min.js";
import { translate } from "../app/i18n.js";
import { askInEditor } from "./ask-dialog.js";
import { callWS } from "./ws.js";

const TAG = "home-dashboard-editor-backups";
const DOMAIN = "home_dashboard";

// The parts of a layout with a name of their own; any other part shows its key.
const PARTS = [
  "backgrounds",
  "appearance",
  "rooms",
  "hidden_rooms",
  "favorites",
  "scenes",
  "hidden_scenes",
  "cameras",
  "hidden_cameras",
  "chips",
  "hidden_chips",
  "hidden_menu",
  "hidden_tiles",
  "hidden_sections",
  "calendars",
  "start",
  "color_mode",
  "energy_sources",
  "device_consumption",
  "history",
  "alerts_muted_until",
];

export class HomeDashboardEditorBackups extends LitElement {
  static properties = {
    hass: { attribute: false },
    _list: { state: true },
    _error: { state: true },
    _busy: { state: true },
    _note: { state: true },
    _open: { state: true },
  };

  connectedCallback() {
    super.connectedCallback();
    this._load();
  }

  _t(key, values) {
    return translate(this.hass?.language, key, values);
  }

  async _load() {
    try {
      this._list = await callWS(this.hass, { type: `${DOMAIN}/backups/list` });
      this._error = null;
    } catch (error) {
      this._error = error?.message ?? String(error);
    }
  }

  _day(day) {
    return new Date(`${day}T12:00:00`).toLocaleDateString(this.hass.language, { weekday: "long", day: "numeric", month: "long" });
  }

  _time(iso) {
    const at = new Date(iso);
    return Number.isNaN(at.getTime()) ? "" : at.toLocaleString(this.hass.language, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  }

  _parts(summary) {
    const entries = Object.entries(summary ?? {});
    if (!entries.length) return this._t("backups_empty_layout");
    const rank = (key) => (PARTS.includes(key) ? PARTS.indexOf(key) : PARTS.length);
    return entries
      .sort(([a], [b]) => rank(a) - rank(b))
      .map(([key, count]) => {
        const name = PARTS.includes(key) ? this._t(`backups_part_${key}`) : key;
        return count > 1 ? `${name} ${count}` : name;
      })
      .join(" · ");
  }

  async _take() {
    this._busy = "take";
    try {
      await callWS(this.hass, { type: `${DOMAIN}/backups/take` });
      this._note = this._t("backups_taken");
      await this._load();
    } catch (error) {
      this._error = error?.message ?? String(error);
    } finally {
      this._busy = null;
    }
  }

  async _restore(day, person) {
    const undo = day === "undo";
    const ok = await askInEditor(this, {
      title: this._t(undo ? "backups_undo_title" : "backups_restore_title", { name: person.name }),
      text: undo
        ? this._t("backups_undo_text", { name: person.name, day: this._day(person.from_day) })
        : this._t("backups_restore_text", { name: person.name, day: this._day(day) }),
      confirm: this._t(undo ? "backups_undo" : "backups_restore"),
      danger: true,
    });
    if (!ok) return;
    this._busy = `${day}:${person.user_id}`;
    try {
      await callWS(this.hass, { type: `${DOMAIN}/backups/restore`, day, user_id: person.user_id });
      this._note = this._t(undo ? "backups_undone" : "backups_restored", { name: person.name });
      await this._load();
    } catch (error) {
      this._error = error?.message ?? String(error);
    } finally {
      this._busy = null;
    }
  }

  async _show(day, person) {
    const key = `${day}:${person.user_id}`;
    if (this._open?.key === key) {
      this._open = null;
      return;
    }
    try {
      const { value } = await callWS(this.hass, { type: `${DOMAIN}/backups/get`, day, user_id: person.user_id });
      this._open = { key, text: JSON.stringify(value, null, 2) };
    } catch (error) {
      this._error = error?.message ?? String(error);
    }
  }

  _renderPerson(day, person) {
    const key = `${day}:${person.user_id}`;
    const undo = day === "undo";
    return html`<li data-backup-person=${person.user_id} data-backup-day=${day}>
      <div class="row">
        <span class="who">
          <strong>${person.name}</strong>
          <small>${undo ? this._t("backups_undo_from", { day: this._day(person.from_day), time: this._time(person.taken) }) : this._parts(person.summary)}</small>
        </span>
        ${person.same ? html`<span class="same" data-backup-same>${this._t("backups_same")}</span>` : nothing}
        <button class="plain" data-backup-show @click=${() => this._show(day, person)}>${this._t(this._open?.key === key ? "backups_hide" : "backups_show")}</button>
        <button
          class=${undo ? "undo" : "restore"}
          data-backup-restore
          ?disabled=${Boolean(this._busy) || person.same}
          @click=${() => this._restore(day, person)}
        >
          ${this._busy === key ? this._t("backups_restoring") : this._t(undo ? "backups_undo" : "backups_restore")}
        </button>
      </div>
      ${this._open?.key === key ? html`<pre data-backup-json>${this._open.text}</pre>` : nothing}
    </li>`;
  }

  render() {
    if (!this.hass) return nothing;
    const list = this._list;
    return html`
      <p class="hint">${this._t("backups_hint", { days: list?.keep_days ?? 14, time: list?.daily_at ?? "03:15" })}</p>
      <div class="bar">
        <button data-backup-take ?disabled=${Boolean(this._busy)} @click=${this._take}>
          <ha-icon icon="mdi:content-save-plus-outline"></ha-icon>${this._busy === "take" ? this._t("backups_taking") : this._t("backups_take")}
        </button>
      </div>
      ${this._note ? html`<p class="note" role="status" data-backup-note>${this._note}</p>` : nothing}
      ${this._error ? html`<p class="error" role="alert" data-backup-error>${this._error}</p>` : nothing}
      ${list?.undo?.length
        ? html`<section data-backup-undo>
            <h4>${this._t("backups_undo_heading")}</h4>
            <ul>${list.undo.map((person) => this._renderPerson("undo", person))}</ul>
          </section>`
        : nothing}
      ${list && !list.days.length ? html`<p class="hint" data-backup-none>${this._t("backups_none")}</p>` : nothing}
      ${(list?.days ?? []).map(
        (entry) => html`<section data-backup-day-list=${entry.day}>
          <h4>${this._day(entry.day)} <small>${this._time(entry.taken)}</small></h4>
          ${entry.users.length
            ? html`<ul>${entry.users.map((person) => this._renderPerson(entry.day, person))}</ul>`
            : html`<p class="hint">${this._t("backups_nobody")}</p>`}
        </section>`,
      )}
    `;
  }

  static styles = css`
    :host {
      display: flex;
      flex-direction: column;
      gap: 10px;
      --mdc-icon-size: 18px;
    }
    .hint,
    small {
      color: var(--muted, #9aa0a6);
    }
    .hint {
      margin: 0;
      font-size: 13px;
    }
    h4 {
      margin: 6px 0;
      font-size: 13px;
      font-weight: 600;
    }
    h4::first-letter {
      text-transform: uppercase;
    }
    h4 small {
      font-weight: 400;
    }
    ul {
      display: flex;
      flex-direction: column;
      gap: 6px;
      margin: 0;
      padding: 0;
      list-style: none;
    }
    li {
      padding: 8px 10px;
      border: 1px solid var(--line, #2f343c);
      border-radius: 10px;
    }
    .row {
      display: flex;
      gap: 8px;
      align-items: center;
    }
    .who {
      display: flex;
      flex: 1;
      flex-direction: column;
      min-width: 0;
    }
    .who small {
      overflow: hidden;
      font-size: 12px;
      text-overflow: ellipsis;
    }
    .same {
      padding: 2px 8px;
      border-radius: 8px;
      font-size: 11px;
      color: var(--muted, #9aa0a6);
      background: var(--chip, rgba(255, 255, 255, 0.06));
    }
    button {
      display: inline-flex;
      gap: 6px;
      align-items: center;
      padding: 6px 10px;
      border: 1px solid var(--line, #2f343c);
      border-radius: 9px;
      font: inherit;
      font-size: 13px;
      color: var(--text, #e8eaed);
      background: transparent;
      cursor: pointer;
    }
    button:disabled {
      opacity: 0.45;
      cursor: default;
    }
    button.restore {
      border-color: transparent;
      color: #ffffff;
      background: var(--accent, #2b6cb0);
    }
    button.undo {
      border-color: transparent;
      color: #ffffff;
      background: #b7791f;
    }
    button.plain {
      border-color: transparent;
      color: var(--muted, #9aa0a6);
    }
    pre {
      max-height: 260px;
      margin: 8px 0 0;
      padding: 8px;
      overflow: auto;
      border-radius: 8px;
      font-size: 11px;
      background: var(--chip, rgba(255, 255, 255, 0.06));
    }
    .note {
      margin: 0;
      color: #38a169;
    }
    .error {
      margin: 0;
      color: #e5383b;
    }
  `;
}

if (!customElements.get(TAG)) customElements.define(TAG, HomeDashboardEditorBackups);
