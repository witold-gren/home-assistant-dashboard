// The text of a notification of the Companion app, opened by a tap on it: Home Assistant gave the notification the
// address ?notification=<key> (notification_window.py), and the dashboard reads the text kept under that key. A card
// in the middle of the screen with one button; Esc and a tap beside it close it too. Nothing is listed or kept here.

import { LitElement, css, html, nothing } from "../vendor/lit-all.min.js";
import { translate } from "./i18n.js";
import { messageBlocks } from "./notifications.js";

const TAG = "home-dashboard-notification-window";
export const ADDRESS_KEY = "notification";

/** The key of a notification asked for by the address of the page, or null. */
export function notificationFromAddress(search = window.location.search) {
  return new URLSearchParams(search).get(ADDRESS_KEY) || null;
}

/** The address without the notification, so a reload or the back button does not open it again. */
export function addressWithoutNotification(href = window.location.href) {
  const url = new URL(href);
  url.searchParams.delete(ADDRESS_KEY);
  return `${url.pathname}${url.search}${url.hash}`;
}

/** "today, 14:32", "yesterday, 08:10", then the date with the time. */
export function sentWhen(language, iso, now = new Date()) {
  const sent = new Date(iso);
  if (Number.isNaN(sent.getTime())) return "";
  const time = sent.toLocaleTimeString(language, { hour: "2-digit", minute: "2-digit" });
  const day = (date) => new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
  const days = Math.round((day(now) - day(sent)) / 86_400_000);
  if (days === 0) return translate(language, "notification_today", { time });
  if (days === 1) return translate(language, "notification_yesterday", { time });
  const date = sent.toLocaleDateString(language, { weekday: "long", day: "numeric", month: "long" });
  return `${date}, ${time}`;
}

/** Shows the notification under `key` inside `root` and resolves when it is closed. */
export function showNotification(root, hass, key, { navigate } = {}) {
  const box = document.createElement(TAG);
  Object.assign(box, { hass, key, navigate });
  return new Promise((resolve) => {
    box.addEventListener(
      "notification-close",
      () => {
        box.remove();
        resolve();
      },
      { once: true },
    );
    root.appendChild(box);
  });
}

export class HomeDashboardNotificationWindow extends LitElement {
  static properties = {
    hass: { attribute: false },
    key: {},
    navigate: { attribute: false },
    _item: { state: true },
    _picture: { state: true },
  };

  connectedCallback() {
    super.connectedCallback();
    let active = document.activeElement;
    while (active?.shadowRoot?.activeElement) active = active.shadowRoot.activeElement;
    this._before = active;
    this._keys = (event) => {
      if (event.key !== "Escape") return;
      // Captured first, so the windows of the dashboard underneath do not close too.
      event.preventDefault();
      event.stopPropagation();
      this._close();
    };
    window.addEventListener("keydown", this._keys, true);
    this._load();
  }

  disconnectedCallback() {
    window.removeEventListener("keydown", this._keys, true);
    this._before?.focus?.();
    super.disconnectedCallback();
  }

  async _load() {
    try {
      this._item = await this.hass.callWS({ type: "home_dashboard/notification/get", key: this.key });
    } catch {
      // An integration without this command, or no connection: as if it had gone.
      this._item = { expired: true };
    }
    const image = this._item?.image;
    if (image) this._picture = await this._pictureUrl(image);
  }

  // A picture of Home Assistant itself (a camera's) needs a signed address; one from elsewhere stays as it is.
  async _pictureUrl(image) {
    if (!image.startsWith("/")) return /^https:\/\//.test(image) ? image : null;
    try {
      const { path } = await this.hass.callWS({ type: "auth/sign_path", path: image, expires: 300 });
      return this.hass.hassUrl?.(path) ?? path;
    } catch {
      return null;
    }
  }

  updated(changed) {
    if (changed.has("_item") && this._item) this.renderRoot.querySelector("[data-notification-close]")?.focus();
  }

  _close() {
    this.dispatchEvent(new CustomEvent("notification-close"));
  }

  _t(key, values) {
    return translate(this.hass.language, key, values);
  }

  // A link inside Home Assistant opens there, after the window closes; another one in a new tab.
  _openLink(event, link) {
    if (!link.startsWith("/")) return;
    event.preventDefault();
    this._close();
    this.navigate?.(link);
  }

  _renderPart({ text, bold, link, italic, code, picture }) {
    if (picture) return html`<img class="inline" src=${this.hass.hassUrl?.(picture) ?? picture} alt=${text ?? ""} />`;
    if (bold) return html`<b>${text}</b>`;
    if (italic) return html`<i>${text}</i>`;
    if (code) return html`<code>${text}</code>`;
    if (link) return html`<a href=${link} target="_blank" rel="noreferrer" @click=${(event) => this._openLink(event, link)}>${text}</a>`;
    return text;
  }

  _renderBlock(block) {
    const parts = (block.parts ?? []).map((part) => this._renderPart(part));
    if (block.kind === "heading") return html`<p class="heading">${parts}</p>`;
    if (block.kind === "picture") return html`<img class="picture" src=${this.hass.hassUrl?.(block.src) ?? block.src} alt=${block.text ?? ""} />`;
    if (block.kind === "item") return html`<p class="item"><span class="mark">${block.ordered ? block.mark : "•"}</span><span>${parts}</span></p>`;
    return html`<p>${parts}</p>`;
  }

  render() {
    if (!this.hass) return nothing;
    const item = this._item;
    const gone = item?.expired;
    return html`<div class="scrim" @click=${(event) => event.target === event.currentTarget && this._close()}>
      <div
        class="card"
        role="dialog"
        aria-modal="true"
        aria-label=${item?.title || this._t("notification_window_title")}
        data-notification-window=${!item ? "loading" : gone ? "expired" : "shown"}
      >
        <header>
          <ha-icon icon=${gone ? "mdi:bell-off-outline" : "mdi:bell-outline"}></ha-icon>
          <span>
            <strong data-notification-title>${gone ? this._t("notification_expired_title") : item?.title || this._t("notification_window_title")}</strong>
            ${item && !gone ? html`<small data-notification-time>${sentWhen(this.hass.language, item.time)}</small>` : nothing}
          </span>
        </header>
        <div class="body">
          ${!item
            ? html`<i class="spinner" data-notification-loading></i>`
            : gone
              ? html`<p data-notification-expired>${this._t("notification_expired")}</p>`
              : html`
                  ${this._picture ? html`<img
                        class="photo"
                        src=${this._picture}
                        alt=""
                        data-notification-picture
                        @error=${(event) => (event.target.hidden = true)}
                      />` : nothing}
                  <div data-notification-text>${messageBlocks(item.message).map((block) => this._renderBlock(block))}</div>
                `}
        </div>
        <button type="button" data-notification-close @click=${() => this._close()}>${this._t("close")}</button>
      </div>
    </div>`;
  }

  static styles = css`
    :host {
      position: fixed;
      inset: 0;
      z-index: 20;
      font: 14px/1.4 -apple-system, "SF Pro Text", Roboto, system-ui, sans-serif;
    }
    .scrim {
      position: absolute;
      inset: 0;
      display: grid;
      place-items: center;
      padding: max(24px, env(safe-area-inset-top)) 16px max(24px, env(safe-area-inset-bottom));
      background: rgba(0, 0, 0, 0.45);
    }
    .card {
      display: flex;
      flex-direction: column;
      gap: 14px;
      box-sizing: border-box;
      width: min(100%, 480px);
      /* The screen less the room around the card: a long text scrolls inside it. */
      max-height: calc(100dvh - max(24px, env(safe-area-inset-top)) - max(24px, env(safe-area-inset-bottom)));
      padding: 20px;
      border-radius: 24px;
      color: #ffffff;
      background: #2c2c2e;
    }
    header {
      display: flex;
      gap: 12px;
      align-items: center;
      --mdc-icon-size: 28px;
    }
    header ha-icon {
      flex: none;
      color: #ff9f0a;
    }
    header span {
      display: flex;
      flex-direction: column;
      min-width: 0;
    }
    strong {
      font-size: 18px;
      line-height: 24px;
      overflow-wrap: anywhere;
    }
    small {
      font-size: 13px;
      color: rgba(255, 255, 255, 0.6);
    }
    /* A long text scrolls inside the card; the button stays in sight. */
    .body {
      display: flex;
      flex-direction: column;
      gap: 10px;
      min-height: 0;
      overflow-y: auto;
      overscroll-behavior: contain;
    }
    p {
      margin: 0 0 6px;
      font-size: 16px;
      line-height: 23px;
      overflow-wrap: anywhere;
      white-space: pre-line;
      color: rgba(255, 255, 255, 0.88);
    }
    p.heading {
      font-size: 17px;
      font-weight: 600;
      color: #ffffff;
    }
    p.item {
      display: flex;
      gap: 8px;
    }
    p.item .mark {
      flex: none;
      color: rgba(255, 255, 255, 0.55);
    }
    b {
      font-weight: 600;
      color: #ffffff;
    }
    code {
      padding: 1px 5px;
      border-radius: 5px;
      font-size: 14px;
      background: rgba(255, 255, 255, 0.12);
    }
    a {
      color: #64d2ff;
    }
    img.photo {
      width: 100%;
      max-height: 40vh;
      object-fit: contain;
      border-radius: 14px;
      background: #000000;
    }
    img.picture {
      align-self: flex-start;
      max-width: min(100%, 220px);
      padding: 10px;
      border-radius: 12px;
      background: #ffffff;
    }
    img.inline {
      max-height: 1.4em;
      vertical-align: middle;
    }
    .spinner {
      align-self: center;
      width: 28px;
      height: 28px;
      margin: 12px;
      border: 3px solid rgba(255, 255, 255, 0.25);
      border-top-color: #ffffff;
      border-radius: 50%;
      animation: turn 900ms linear infinite;
    }
    @keyframes turn {
      to {
        transform: rotate(360deg);
      }
    }
    button {
      flex: none;
      padding: 13px;
      border: 0;
      border-radius: 14px;
      font: inherit;
      font-size: 16px;
      font-weight: 600;
      color: #ffffff;
      background: rgba(255, 255, 255, 0.14);
      cursor: pointer;
    }
    button:focus-visible {
      outline: 2px solid #ffffff;
      outline-offset: 2px;
    }
  `;
}

// Defined here, not in main.js: an old main.js from the cache of Home Assistant must not leave the window empty.
if (!window.customElements.get(TAG)) window.customElements.define(TAG, HomeDashboardNotificationWindow);
