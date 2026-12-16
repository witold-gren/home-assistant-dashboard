// All cameras, and the recordings on a camera's own card and on the disk of Home Assistant. A part of the sheet (sheet.js), as a mixin of its methods.

import { html, nothing } from "../vendor/lit-all.min.js";
import { clipThumbnail, serverThumbnail } from "./clip-thumbs.js";
import { batteryBadge, streamDot } from "./connections.js";
import { ASK_OVER, DayDownload } from "./day-download.js";
import { inRange, rangeLabel } from "./day-range.js";
import { translate } from "./i18n.js";
import { readStored, writeStored } from "./stored.js";
import { clipPicker,
  buildCameras,
  CAMERA_COLUMNS,
  CAMERA_LAYOUTS,
  cameraMoves,
  cameraQuickControls,
  cameraSettingsPanel,
  cameraStreaming,
  cameraStreamSensors,
  domainOf,
  isBatteryCamera,
  liveCameraFor,
  pictureAge,
  presetCalls,
  scaledPicture,
  TILE_PICTURE,
} from "./model.js";
import { clipFileName, diskSource, fetchClip, localDay, photoSource, recordingSource, saveClip } from "./recordings.js";
import {
  CAMERA_CARDS_REFRESH_MS,
  CAMERA_COLUMNS_KEY,
  CAMERA_LAYOUT_KEY,
  DISK_DAYS_AT_ONCE,
  DISK_MIN_CLIPS,
  LANDSCAPE_PHONE,
  liveLimitMs,
  LIVE_WATCH_MS,
  onOff,
  SD_GIVE_UP_MS,
  SD_POLL_MS,
  SD_THUMBNAILS_AT_ONCE,
  TABLET,
} from "./sheet-shared.js";
import { talkMode } from "./talk.js";
import { mediaQuery } from "./media.js";

export const RecordingSheets = (Base) =>
  class extends Base {
    // All cameras of the page one under another, big, as the heading Cameras opens them. A tap opens the camera, whose
    // window goes back here.
    // Recordings on the camera's own card ------------------------------------------------------------------------
    // A camera that keeps recordings on its card says how to reach them (`sd_recordings`: its list and its download
    // commands). The window lists them by day; one on the disk of Home Assistant shows on the line of time, the rest
    // can be brought down. A camera whose card can lose a recording names that command too (`delete`): the bin then asks
    // where from, the disk of Home Assistant, the card or both.

    _sdSource(cameraId) {
      const source = cameraId && this.hass.states[cameraId]?.attributes?.sd_recordings;
      return source?.list && source?.download ? source : null;
    }

    _renderSdButton(shown, cameraId) {
      if (!this._sdSource(cameraId)) return nothing;
      return html`<button
        aria-label=${this._t("sd_open")}
        data-sd-open
        @click=${() => this._change({ kind: "sd", entityId: cameraId, name: shown.name, back: { ...this.sheet, at: undefined } })}
      >
        <ha-icon icon="mdi:sd"></ha-icon>
      </button>`;
    }

    _startSd() {
      this._sd = null;
      this._sdError = null;
      this._sdTurnedDown = false;
      this._sdQueued = new Set();
      this._sdWanted = new Set();
      this._sdSynced = false;
      this._sdSyncing = false;
      const source = this._sdSource(this.sheet.entityId);
      if (!source) return;
      const sheet = this.sheet;
      // What was remembered comes at once; the card itself is asked once in the background. A camera on a battery
      // (`wakes_camera`) would be woken for it, so its card is read only on Sync.
      this._sdLoad(source, false);
      if (!source.wakes_camera) this._sdLoad(source, true);
      this._sdTimer = setInterval(() => this.sheet === sheet && this._sdLoad(source, false), SD_POLL_MS);
    }

    _stopSd() {
      clearInterval(this._sdTimer);
      this._sdTimer = undefined;
      this._sdObserver?.disconnect();
      this._sdObserver = undefined;
    }

    async _sdLoad(source, refresh) {
      const sheet = this.sheet;
      const message = { type: source.list, entity_id: sheet.entityId, refresh };
      // Missing pictures wake the camera too: on a battery they wait for Sync, kept wanted till then.
      if (!refresh && this._sdWanted?.size && (!source.wakes_camera || this._sdSynced)) {
        message.thumbnails = [...this._sdWanted].slice(0, SD_THUMBNAILS_AT_ONCE);
        for (const file of message.thumbnails) this._sdWanted.delete(file);
      }
      try {
        const answer = await this.hass.callWS(message);
        if (this.sheet !== sheet) return;
        this._sd = answer;
        this._sdError = answer.error ?? null;
        const shown = new Set((answer.recordings ?? []).filter((clip) => clip.downloading || clip.local).map((clip) => clip.file));
        for (const file of this._sdQueued) if (shown.has(file)) this._sdQueued.delete(file);
        // A copy the camera turned down never shows as coming: once it has had its time it is given up, and said so,
        // so the button does not turn for ever.
        const now = Date.now();
        // Only while nothing is coming: one waiting behind a long copy is not given up.
        const idle = !(answer.recordings ?? []).some((clip) => clip.downloading);
        const failed = idle
          ? [...this._sdQueued].filter((file) => !shown.has(file) && now - (this._sdAskedAt?.get(file) ?? now) > SD_GIVE_UP_MS)
          : [];
        if (failed.length) {
          for (const file of failed) {
            this._sdQueued.delete(file);
            this._sdAskedAt.delete(file);
          }
          this._sdTurnedDown = true;
        }
      } catch (error) {
        if (this.sheet === sheet) this._sdError = error?.message ?? String(error);
      }
    }

    // A recording removed from the camera's card (an administrator's, asked first). The copy on the disk stays; the
    // tile goes when the card no longer has it.
    async _sdDeleteFromCard(clip) {
      const source = this._sdSource(this.sheet.entityId);
      if (!source?.delete) return;
      const answer = await this.hass.callWS({ type: source.delete, entity_id: this.sheet.entityId, files: [clip.file] });
      if (!(answer?.deleted ?? []).includes(clip.file)) throw new Error(this._t("remove_card_failed"));
      if (this._sd?.recordings) this._sd = { ...this._sd, recordings: this._sd.recordings.filter((one) => one.file !== clip.file) };
      if (this._sdView === clip.file) this._sdView = null;
      this.requestUpdate();
    }

    // Sync: the card of a camera on a battery read once, on a tap, with the pictures of the recordings in sight.
    async _sdSync() {
      const source = this._sdSource(this.sheet.entityId);
      if (!source || this._sdSyncing) return;
      this._sdSynced = true;
      this._sdSyncing = true;
      this.requestUpdate();
      try {
        await this._sdLoad(source, true);
      } finally {
        this._sdSyncing = false;
        this.requestUpdate();
      }
    }

    _renderSdSync() {
      if (!this._sdSource(this.sheet.entityId)?.wakes_camera) return nothing;
      const busy = this._sdSyncing || Boolean(this._sd?.refreshing);
      return html`<button class="sd-sync" data-sd-sync ?disabled=${busy} aria-label=${this._t("sd_sync_hint")} title=${this._t("sd_sync_hint")}
        @click=${() => this._sdSync()}>
        ${busy ? html`<i class="spinner"></i>` : html`<ha-icon icon="mdi:sync"></ha-icon>`}<span>${this._t("sd_sync")}</span>
      </button>`;
    }

    // One recording, or every one of a day not yet on the disk, oldest first: the integration queues them.
    async _sdDownload(files) {
      const source = this._sdSource(this.sheet.entityId);
      if (!source || !files.length) return;
      this._sdQueued = new Set([...this._sdQueued, ...files]);
      this._sdAskedAt ??= new Map();
      this._sdTurnedDown = false;
      for (const file of files) this._sdAskedAt.set(file, Date.now());
      try {
        await this.hass.callWS({ type: source.download, entity_id: this.sheet.entityId, files });
      } catch (error) {
        this._sdError = error?.message ?? String(error);
        for (const file of files) this._sdQueued.delete(file);
        this.requestUpdate();
      }
    }

    // Pictures are asked for only for the recordings in sight: each one wakes the camera.
    _watchSdThumbnails() {
      this._sdObserver ??= new IntersectionObserver((entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          this._sdWanted.add(entry.target.dataset.sdClip);
          this._sdObserver.unobserve(entry.target);
        }
      });
      for (const clip of this.renderRoot.querySelectorAll(".sd-clip.waiting:not([data-watched])")) {
        clip.dataset.watched = "";
        this._sdObserver.observe(clip);
      }
    }

    // Opened at a moment (a recording from the card now on the disk): the day of it, then the recording itself once
    // the line of time has found that day's recordings.
    _seekWhenLoaded(at) {
      const sheet = this.sheet;
      this._recordingDay = localDay(new Date(at * 1000));
      // A recording picked in the list plays with its line of time shown: where it is and what plays, at once.
      this._lineOpen = true;
      this._camerasOpen = false;
      this._bare = false;
      const started = Date.now();
      clearInterval(this._seekTimer);
      this._seekTimer = setInterval(() => {
        const timeline = this.renderRoot.querySelector("home-dashboard-timeline");
        const clip = timeline?._ranges?.length ? timeline.clipFrom(at) : null;
        if (clip) {
          timeline._moveTo(at);
          this._playClip(clip);
        }
        if (clip || this.sheet !== sheet || Date.now() - started > 15000) clearInterval(this._seekTimer);
      }, 250);
    }

    // The whole day at once: what is not on the disk yet and not coming, oldest first; a mark once all of it is.
    // While it comes down the day says how many are left; `tracked`: the card names the one copied now (`active`).
    _renderSdDayDownload(list, tracked) {
      const missing = list
        .filter((clip) => !clip.local && !clip.downloading && !this._sdQueued?.has(clip.file))
        .map((clip) => clip.file)
        .reverse();
      const left = list.filter((clip) => !clip.local && (clip.downloading || this._sdQueued?.has(clip.file))).length;
      if (!missing.length) {
        if (!left) return html`<span class="sd-day-action done" data-sd-day-done><ha-icon icon="mdi:check-all"></ha-icon></span>`;
        const now = list.some((clip) => clip.active && !clip.local);
        return html`<span class="sd-day-action busy ${tracked ? "tracked" : ""}" data-sd-day-busy data-sd-day-left=${left}>
          ${!tracked
            ? html`<ha-icon icon="mdi:progress-download"></ha-icon>`
            : now
              ? html`<i class="spinner"></i>`
              : html`<ha-icon icon="mdi:clock-outline"></ha-icon>`}<span>${this._t("sd_left", { count: left })}</span>
        </span>`;
      }
      return html`<button
        class="sd-day-action"
        aria-label=${this._t("sd_download_day", { count: missing.length })}
        data-sd-day-download
        @click=${() => this._sdDownload(missing)}
      >
        <ha-icon icon="mdi:download-multiple"></ha-icon><span>${missing.length}</span>
      </button>`;
    }

    // A recording of the card at a big size -------------------------------------------------------------------
    // A tap on a tile opens its picture over the window (640 x 360, as the card gives it), with the recordings
    // before and after it one arrow, key or swipe away, and what can be done with it: bring it down, see it
    // coming, or play the copy on the disk right there.

    /** The recordings of the card as the list shows them: the newest first. */
    _sdClips() {
      return [...(this._sd?.recordings ?? [])].reverse();
    }

    _openSdView(file) {
      this._sdViewPlay = null;
      this._sdView = file;
      // A picture not there yet is asked for, with the next ones, which the arrows are likely to show.
      const clips = this._sdClips();
      const at = clips.findIndex((clip) => clip.file === file);
      for (const clip of clips.slice(Math.max(0, at - 1), at + 3)) if (!clip.thumbnail) this._sdWanted?.add(clip.file);
    }

    _stepSdView(step) {
      const clips = this._sdClips();
      const at = clips.findIndex((clip) => clip.file === this._sdView);
      const next = clips[at + step];
      if (next) this._openSdView(next.file);
    }

    async _playSdView(clip) {
      const sheet = this.sheet;
      const source = recordingSource(this.hass, sheet.back?.entityId, sheet.entityId, this.config);
      this._sdViewPlay = { file: clip.file, url: null };
      try {
        const id = await source?.fileId?.(clip.file);
        if (!id) throw new Error(this._t("remove_missing"));
        const url = await source.url({ id });
        if (this.sheet === sheet && this._sdView === clip.file) this._sdViewPlay = { file: clip.file, url };
      } catch (error) {
        if (this.sheet === sheet) {
          this._sdViewPlay = null;
          this._sdError = error?.message ?? String(error);
        }
      }
    }

    _sdViewKey = (event) => {
      if (!this._sdView) return;
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        this._stepSdView(event.key === "ArrowLeft" ? -1 : 1);
      }
    };

    _renderSdView() {
      const file = this._sdView;
      if (this.sheet?.kind !== "sd" || !file) {
        if (this._sdViewKeys) {
          window.removeEventListener("keydown", this._sdViewKey);
          this._sdViewKeys = false;
        }
        return nothing;
      }
      if (!this._sdViewKeys) {
        window.addEventListener("keydown", this._sdViewKey);
        this._sdViewKeys = true;
      }
      const clips = this._sdClips();
      const at = clips.findIndex((clip) => clip.file === file);
      const clip = clips[at];
      if (!clip) return nothing;
      const { language } = this.hass;
      const start = new Date(clip.start);
      const seconds = Math.max(0, Math.round((new Date(clip.end) - start) / 1000));
      const length = seconds >= 60 ? `${Math.floor(seconds / 60)} min ${seconds % 60} s` : `${seconds} s`;
      const coming = !clip.local && (clip.downloading || this._sdQueued?.has(clip.file));
      const tracked = clips.some((other) => other.active);
      const playing = this._sdViewPlay?.file === file ? this._sdViewPlay : null;
      const close = () => {
        this._sdView = null;
        this._sdViewPlay = null;
      };
      let swipeFrom = null;
      return html`<div
        class="sd-view"
        data-sd-view=${file}
        role="dialog"
        aria-label=${start.toLocaleString(language)}
        @click=${(event) => event.target === event.currentTarget && close()}
        @pointerdown=${(event) => (swipeFrom = event.pointerType === "mouse" ? null : event.clientX)}
        @pointerup=${(event) => {
          if (swipeFrom === null) return;
          const moved = event.clientX - swipeFrom;
          swipeFrom = null;
          if (Math.abs(moved) > 50 && !playing) this._stepSdView(moved < 0 ? 1 : -1);
        }}
      >
        <div class="sd-view-card">
          <header>
            <span>
              <strong>${start.toLocaleTimeString(language)}</strong>
              <small>
                ${start.toLocaleDateString(language, { weekday: "long", day: "numeric", month: "long" })} ·
                ${[length, clip.kinds].filter(Boolean).join(" · ")} · ${at + 1} / ${clips.length}
              </small>
            </span>
            <button class="sd-view-close" aria-label=${this._t("close")} data-sd-view-close @click=${close}>
              <ha-icon icon="mdi:close"></ha-icon>
            </button>
          </header>
          <div class="sd-view-stage">
            ${playing?.url
              ? html`<video src=${playing.url} controls autoplay playsinline data-sd-view-video></video>`
              : clip.thumbnail
                ? html`<img src=${clip.thumbnail} alt="" data-sd-view-picture />`
                : html`<span class="sd-view-none"><ha-icon icon="mdi:filmstrip"></ha-icon></span>`}
            ${playing && !playing.url ? html`<i class="spinner" data-sd-view-loading></i>` : nothing}
            <button
              class="sd-view-step prev"
              aria-label=${this._t("sd_view_newer")}
              data-sd-view-prev
              ?disabled=${at <= 0}
              @click=${() => this._stepSdView(-1)}
            >
              <ha-icon icon="mdi:chevron-left"></ha-icon>
            </button>
            <button
              class="sd-view-step next"
              aria-label=${this._t("sd_view_older")}
              data-sd-view-next
              ?disabled=${at >= clips.length - 1}
              @click=${() => this._stepSdView(1)}
            >
              <ha-icon icon="mdi:chevron-right"></ha-icon>
            </button>
          </div>
          <div class="sd-view-actions">
            ${clip.local
              ? html`<button class="play" data-sd-view-play ?disabled=${Boolean(playing)} @click=${() => this._playSdView(clip)}>
                  <ha-icon icon="mdi:play"></ha-icon>${this._t("sd_view_play")}
                </button>`
              : coming
                ? tracked && clip.active
                  ? html`<span class="state active" data-sd-view-active><i class="spinner"></i>${this._t("sd_downloading")}</span>`
                  : html`<span class="state" data-sd-view-queued><ha-icon icon="mdi:clock-outline"></ha-icon>${this._t(tracked ? "sd_queued" : "sd_downloading")}</span>`
                : html`<button class="download" data-sd-view-download @click=${() => this._sdDownload([clip.file])}>
                    <ha-icon icon="mdi:download"></ha-icon>${this._t("sd_download")}
                  </button>`}
          </div>
        </div>
      </div>`;
    }

    _renderSd() {
      const answer = this._sd;
      const clips = [...(answer?.recordings ?? [])].reverse();
      const days = new Map();
      for (const clip of clips) {
        const day = clip.start.slice(0, 10);
        days.set(day, [...(days.get(day) ?? []), clip]);
      }
      const { language } = this.hass;
      const clock = (value) => new Date(value).toLocaleTimeString(language, { hour: "2-digit", minute: "2-digit" });
      const seconds = (clip) => Math.max(0, Math.round((new Date(clip.end) - new Date(clip.start)) / 1000));
      // A card that names the recording copied now (`active`) lets the others show as waiting; an older bridge or
      // add-on does not, and then every recording coming down keeps the one pulsing mark.
      const tracked = clips.some((clip) => clip.active);
      const status = this._sdError
        ? this._t("sd_error", { error: this._sdError })
        : answer?.refreshing
          ? this._t("sd_refreshing")
          : answer?.updated
            ? this._t("sd_updated", {
                time: new Date(answer.updated).toLocaleString(language, { dateStyle: "medium", timeStyle: "short" }),
              })
            : answer
              ? this._t("sd_never")
              : this._t("sd_loading");
      requestAnimationFrame(() => this.sheet?.kind === "sd" && this._watchSdThumbnails());
      return html`
        ${this._renderHeader(`${this._t("sd_title")} · ${this.sheet.name ?? ""}`, true, false, this._details, this._renderSdSync())}
        <p class="sd-status ${this._sdError ? "error" : ""}" data-sd-status>${status}</p>
        ${this._sdTurnedDown ? html`<p class="sd-status error" data-sd-turned-down>${this._t("sd_copy_failed")}</p>` : nothing}
        ${answer && !clips.length ? html`<p class="hint">${this._t("sd_empty")}</p>` : nothing}
        <div class="sd-days">
          ${[...days].map(
            ([day, list]) => html`
              <section class="sd-day" data-sd-day=${day}>
                <h3>
                  ${new Date(`${day}T12:00:00`).toLocaleDateString(language, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
                  <small>${list.length}</small>
                  ${this._renderSdDayDownload(list, tracked)}
                </h3>
                <div class="sd-grid">
                  ${list.map((clip) => {
                    const coming = clip.downloading || this._sdQueued?.has(clip.file);
                    const now = tracked && coming && clip.active;
                    const queued = tracked && coming && !clip.active;
                    const at = Math.floor(new Date(clip.start).getTime() / 1000);
                    return html`
                      <div
                        class="sd-clip ${clip.thumbnail ? "" : "waiting"} ${now ? "active" : ""}"
                        data-sd-clip=${clip.file}
                        @click=${() => this._openSdView(clip.file)}
                      >
                        ${clip.thumbnail
                          ? html`<img src=${clip.thumbnail} alt="" loading="lazy" />`
                          : html`<ha-icon class="sd-placeholder" icon="mdi:filmstrip"></ha-icon>`}
                        <span class="sd-text">
                          <strong>${clock(clip.start)}</strong>
                          <small>${[`${seconds(clip)} s`, clip.kinds].filter(Boolean).join(" · ")}</small>
                        </span>
                        ${this._renderSdRemove(clip)}
                        ${clip.local
                          ? html`<button
                              class="sd-mark local"
                              aria-label=${this._t("sd_local")}
                              data-sd-local=${clip.file}
                              @click=${(event) => {
                                event.stopPropagation();
                                this._change({ ...this.sheet.back, at });
                              }}
                            >
                              <ha-icon icon="mdi:play"></ha-icon>
                            </button>`
                          : coming
                            ? now
                              ? html`<span class="sd-mark busy active" aria-label=${this._t("sd_downloading")} data-sd-busy=${clip.file} data-sd-active>
                                  <i class="spinner"></i>
                                </span>`
                              : queued
                                ? html`<span class="sd-mark busy queued" aria-label=${this._t("sd_queued")} data-sd-busy=${clip.file} data-sd-queued>
                                    <ha-icon icon="mdi:clock-outline"></ha-icon>
                                  </span>`
                                : html`<span class="sd-mark busy" aria-label=${this._t("sd_downloading")} data-sd-busy=${clip.file}>
                                    <ha-icon icon="mdi:progress-download"></ha-icon>
                                  </span>`
                            : html`<button
                                class="sd-mark"
                                aria-label=${this._t("sd_download")}
                                data-sd-download=${clip.file}
                                @click=${(event) => {
                                  event.stopPropagation();
                                  this._sdDownload([clip.file]);
                                }}
                              >
                                <ha-icon icon="mdi:download"></ha-icon>
                              </button>`}
                      </div>
                    `;
                  })}
                </div>
              </section>
            `,
          )}
        </div>
      `;
    }

    // Recordings on the disk ---------------------------------------------------------------------------------------
    // The recordings of the line of time as a list by day, newest first, read a few days at a time as it is scrolled:
    // a camera that records two or three times a week has its recordings found without searching along the line. A
    // tap goes back to the camera at that recording, its day chosen and the line moved to it.

    _renderDiskButton(shown, cameraId, recordings, where) {
      // A camera that records nothing still has the pictures taken of it.
      if (!recordings && !cameraId) return nothing;
      return html`<button
        class="disk-button ${where} ${where === "side" ? "landscape-only" : "quick-button"}"
        aria-label=${this._t("disk_open")}
        data-disk-open=${where}
        @click=${() =>
          this._change({ kind: "disk", entityId: this.sheet.entityId, cameraId, name: shown.name, back: { ...this.sheet, at: undefined } })}
      >
        <ha-icon icon="mdi:movie-search-outline"></ha-icon>
      </button>`;
    }

    async _startDisk() {
      const sheet = this.sheet;
      const clips = recordingSource(this.hass, sheet.entityId, sheet.cameraId, this.config);
      const source = diskSource(clips, sheet.cameraId ? photoSource(this.hass, sheet.cameraId) : null);
      // The days chosen stay while a recording of them is looked at; another camera starts with all of its own.
      if (this._diskRange?.camera !== sheet.entityId) this._diskRange = null;
      this._disk = { source, all: null, days: null, next: 0, days_loaded: [], loading: true, error: null };
      try {
        const days = [...((await source?.days()) ?? [])].sort().reverse();
        if (this.sheet !== sheet) return;
        this._disk = { ...this._disk, all: days };
        await this._readDisk();
      } catch (error) {
        if (this.sheet === sheet) this._disk = { ...this._disk, loading: false, error: error?.message ?? String(error) };
      }
    }

    // The list from its start: of all the days, or of the chosen ones.
    _readDisk() {
      const days = this._disk.all.filter((day) => inRange(day, this._diskRange));
      this._disk = { ...this._disk, days, next: 0, days_loaded: [], loading: false };
      return this._loadDisk();
    }

    _chooseDays(range) {
      this._rangeOpen = false;
      this._diskRange = range ? { ...range, camera: this.sheet.entityId } : null;
      this._stopDay();
      if (this._disk?.all) this._readDisk();
    }

    // The next days, until a screen's worth of recordings or the days run out.
    async _loadDisk() {
      const disk = this._disk;
      if (!disk?.days || disk.loading || disk.next >= disk.days.length) return;
      const sheet = this.sheet;
      this._disk = { ...disk, loading: true };
      const loaded = [];
      let next = disk.next;
      let clips = 0;
      while (next < disk.days.length && (clips < DISK_MIN_CLIPS || loaded.length === 0) && loaded.length < DISK_DAYS_AT_ONCE) {
        const day = disk.days[next++];
        try {
          const { ranges, events, photos } = await disk.source.day(day);
          // Frigate keeps one span a day of continuous recording: its detections are what is looked for.
          const items = (events?.length ? events : ranges).map((item) => ({
            start: item.start_time ?? item.start,
            end: item.end_time ?? item.end,
            label: item.sub_label ?? item.label ?? "",
            thumbnail: item.thumbnail ? `data:image/jpeg;base64,${item.thumbnail}` : null,
            // A file of the folder of recordings can be removed; a Frigate detection cannot.
            id: events?.length ? null : item.id,
          }));
          // The pictures taken that day, among the clips by their time.
          for (const photo of photos ?? []) items.push({ ...photo, label: "", thumbnail: null });
          items.sort((a, b) => b.start - a.start);
          if (items.length) loaded.push({ day, items });
          clips += items.length;
        } catch {
          // A day that does not open is left out.
        }
      }
      // Other days were chosen meanwhile: these belong to a list no longer shown.
      if (this.sheet !== sheet || this._disk.days !== disk.days) return;
      this._disk = { ...this._disk, next, loading: false, days_loaded: [...this._disk.days_loaded, ...loaded] };
      requestAnimationFrame(() => this._watchDiskEnd());
      this._takeDiskThumbnails(loaded, disk.source, sheet);
    }

    // A recorded file has no picture of its own: one is taken from its start, in the order they show.
    _takeDiskThumbnails(days, source, sheet) {
      this._diskThumbs ??= new Map();
      for (const { items } of days) {
        for (const item of items) {
          if (item.thumbnail || !item.id || this._diskThumbs.has(item.id)) continue;
          // Home Assistant's small picture first (made once for every device); else a picture is its own thumbnail and
          // a recording gets a frame taken here.
          const server = () => serverThumbnail(this.hass, item.id);
          const picture = item.photo
            ? clipThumbnail(item.id, null, null, { server }).then((small) => small ?? source.url(item))
            : clipThumbnail(item.id, () => source.url({ id: item.id }), undefined, { server });
          picture.then((picture) => {
            if (!picture || this.sheet !== sheet) return;
            this._diskThumbs.set(item.id, picture);
            this.requestUpdate();
          });
        }
      }
    }

    _watchDiskEnd() {
      const end = this.renderRoot.querySelector("[data-disk-more]");
      if (!end) return;
      this._diskObserver ??= new IntersectionObserver((entries) => {
        if (entries.some((entry) => entry.isIntersecting)) this._loadDisk();
      });
      this._diskObserver.disconnect();
      this._diskObserver.observe(end);
    }

    // Removing a recording from the disk of Home Assistant, asked first; an administrator's, as Home Assistant demands.
    _canRemove() {
      return Boolean(this.hass.user?.is_admin);
    }

    _renderRemove(key, label, remove, { ask, choices } = {}) {
      if (!this._canRemove()) return nothing;
      return html`<button
        class="remove-button"
        aria-label=${this._t("remove")}
        data-remove=${key}
        @click=${(event) => {
          event.stopPropagation();
          this._deleting = { key, label, remove, ask, choices };
        }}
      >
        <ha-icon icon="mdi:trash-can-outline"></ha-icon>
      </button>`;
    }

    // The bin of a recording of the card: its copy on the disk of Home Assistant, the recording on the card, or both.
    // Without the card's `delete` only the copy on the disk can go, as before.
    _renderSdRemove(clip) {
      const source = this._sdSource(this.sheet.entityId);
      const onCard = Boolean(source?.delete);
      if (!clip.local && !onCard) return nothing;
      const fromDisk = async () => {
        const back = this.sheet.back;
        const disk = recordingSource(this.hass, back?.entityId, this.sheet.entityId, this.config);
        const id = await disk?.fileId?.(clip.file);
        if (!id) throw new Error(this._t("remove_missing"));
        await this._removeFile(id);
        clip.local = false;
        this.requestUpdate();
      };
      const fromCard = () => this._sdDeleteFromCard(clip);
      const label = new Date(clip.start).toLocaleTimeString(this.hass.language);
      if (!onCard) return this._renderRemove(`sd:${clip.file}`, label, fromDisk);
      if (!clip.local)
        return this._renderRemove(`sd:${clip.file}`, label, fromCard, {
          ask: "remove_card_ask",
          choices: [{ key: "card", text: "remove_from_card", remove: fromCard }],
        });
      return this._renderRemove(`sd:${clip.file}`, label, fromDisk, {
        ask: "remove_where_ask",
        choices: [
          { key: "disk", text: "remove_from_disk", remove: fromDisk },
          { key: "card", text: "remove_from_card", remove: fromCard },
          // The card first: a recording the card would not let go keeps its copy on the disk.
          { key: "both", text: "remove_from_both", remove: async () => (await fromCard(), await fromDisk()) },
        ],
      });
    }

    // Asked the way the siren asks: a card over the window, cancel or delete. With choices (where from), one button
    // each, under one another.
    _renderRemoveAsk() {
      const asking = this._deleting;
      if (!asking) return nothing;
      const close = () => (this._deleting = null);
      const run = (remove) => async () => {
        close();
        try {
          await remove();
        } catch (error) {
          this._sdError = error?.message ?? String(error);
          this.requestUpdate();
        }
      };
      const choices = asking.choices ?? [{ key: null, text: "remove", remove: asking.remove }];
      const many = choices.length > 1;
      return html`
        <div class="siren-ask" data-remove-ask role="alertdialog" aria-label=${this._t("remove_title")}>
          <div class="siren-card">
            <ha-icon icon="mdi:trash-can-outline"></ha-icon>
            <strong>${this._t("remove_title")}</strong>
            <p>${this._t(asking.ask ?? "remove_ask", { time: asking.label })}</p>
            <div class="siren-actions ${many ? "many" : ""}">
              ${many ? nothing : html`<button data-remove-no @click=${close}>${this._t("cancel")}</button>`}
              ${choices.map(
                (choice) => html`<button
                  class="danger"
                  ?data-remove-yes=${!many}
                  data-remove-choice=${choice.key ?? "disk"}
                  @click=${run(choice.remove)}
                >
                  ${this._t(choice.text)}
                </button>`,
              )}
              ${many ? html`<button data-remove-no @click=${close}>${this._t("cancel")}</button>` : nothing}
            </div>
          </div>
        </div>
      `;
    }

    // A recording brought down to this device. A phone may not let the share sheet open after the wait for the file:
    // the button then says the file is ready, and the next tap saves it.
    _renderDownload(key, item, how = {}) {
      const state = this._downloads?.get(key);
      const icon = { loading: null, ready: "mdi:content-save-outline", done: "mdi:check", failed: "mdi:alert-circle-outline" }[state?.step] ?? "mdi:download";
      const label = state?.step === "ready" ? this._t("download_ready") : state?.step === "failed" ? this._t("download_failed") : this._t(how.label ?? "download");
      return html`<button
        class="download-button ${state?.step ?? ""}"
        aria-label=${label}
        title=${label}
        data-download=${key}
        data-download-step=${state?.step ?? "idle"}
        ?disabled=${state?.step === "loading"}
        @click=${(event) => {
          event.stopPropagation();
          this._download(key, item, how);
        }}
      >
        ${icon ? html`<ha-icon .icon=${icon}></ha-icon>` : html`<i class="spinner" data-download-spinner></i>`}
      </button>`;
    }

    // `how`: where it comes from (`source`, else the list of the disk) and the camera's name for the file (`name`).
    async _download(key, item, { source = null, name: camera = null } = {}) {
      this._downloads ??= new Map();
      const sheet = this.sheet;
      const set = (state) => {
        this._downloads.set(key, state);
        this.requestUpdate();
      };
      const name = clipFileName(camera ?? this.sheet.name, item.start, item.photo ? "jpg" : "mp4");
      const save = async (blob) => {
        try {
          const how = await saveClip(blob, name);
          set({ step: how === "cancelled" ? "ready" : "done", blob });
          if (how !== "cancelled") setTimeout(() => this._downloads?.get(key)?.step === "done" && set({ step: "idle" }), 2500);
        } catch (error) {
          set(error?.name === "NotAllowedError" ? { step: "ready", blob } : { step: "failed" });
        }
      };
      const known = this._downloads.get(key);
      if (known?.blob) {
        await save(known.blob);
        return;
      }
      set({ step: "loading" });
      try {
        const url = await (source ?? this._disk.source).download({ id: item.id, start: item.start, end: item.end, photo: item.photo });
        const blob = await fetchClip(url);
        if (this.sheet !== sheet) return;
        await save(blob);
      } catch {
        if (this.sheet === sheet) set({ step: "failed" });
      }
    }

    // A whole day brought down at once, what the list shows of it (all, only videos or only pictures). One day at a
    // time: another one, or another choice of the list, ends it.
    _renderDayDownload(day, filter, items) {
      if (!this._disk?.source?.download || items.length < 2) return nothing;
      const key = `${day}|${filter}`;
      const state = this._day?.key === key ? this._day.state : null;
      const step = state?.step ?? "idle";
      const [icon, text, label] = {
        idle: ["mdi:download-multiple", this._t("day_download"), this._t("day_download_label", { count: items.length })],
        loading: [null, `${state?.got}/${state?.total}`, this._t("day_download_stop", { got: state?.got, total: state?.total })],
        ready: ["mdi:content-save-outline", this._t("day_download_save", { count: state?.waiting }), this._t("download_ready")],
        done: ["mdi:check", this._t("day_download_done"), this._t("day_download_done")],
        failed: ["mdi:alert-circle-outline", this._t("day_download_missing", { count: state?.missing }), this._t("download_failed")],
      }[step];
      return html`<button
        class="sd-day-action day-download ${step}"
        aria-label=${label}
        title=${label}
        data-day-download=${day}
        data-day-download-step=${step}
        ?disabled=${step === "done"}
        @click=${() => {
          if (step === "loading") this._stopDay();
          else if (state) this._day.job.tap();
          else if (items.length > ASK_OVER) this._dayAsk = { key, items };
          else this._downloadDay(key, items);
        }}
      >
        ${icon ? html`<ha-icon .icon=${icon}></ha-icon>` : html`<i class="spinner"></i>`}<span>${text}</span>${step === "loading"
          ? html`<ha-icon icon="mdi:close"></ha-icon>`
          : nothing}
      </button>`;
    }

    _downloadDay(key, items) {
      this._stopDay();
      const { source } = this._disk;
      const camera = this.sheet.name;
      const mine = { key, state: null };
      mine.job = new DayDownload({
        items,
        url: (item) => source.download({ id: item.id, start: item.start, end: item.end, photo: item.photo }),
        name: (item) => clipFileName(camera, item.start, item.photo ? "jpg" : "mp4"),
        changed: (state) => {
          if (this._day !== mine) return;
          mine.state = state;
          this.requestUpdate();
          if (state.step === "done") setTimeout(() => this._day === mine && this._stopDay(), 2500);
        },
      });
      this._day = mine;
      mine.job.start();
    }

    _stopDay() {
      this._day?.job.stop();
      this._day = null;
      this._dayAsk = null;
    }

    _renderDayAsk() {
      const asking = this._dayAsk;
      if (!asking) return nothing;
      const close = () => (this._dayAsk = null);
      const photos = asking.items.filter((item) => item.photo).length;
      return html`
        <div class="siren-ask" data-day-ask role="alertdialog" aria-label=${this._t("day_ask_title")}>
          <div class="siren-card day-ask">
            <ha-icon icon="mdi:download-multiple"></ha-icon>
            <strong>${this._t("day_ask_title")}</strong>
            <p>${this._t("day_ask", { count: asking.items.length, photos, videos: asking.items.length - photos })}</p>
            <div class="siren-actions">
              <button data-day-ask-no @click=${close}>${this._t("cancel")}</button>
              <button class="go" data-day-ask-yes @click=${() => this._downloadDay(asking.key, asking.items)}>${this._t("day_download")}</button>
            </div>
          </div>
        </div>
      `;
    }

    async _removeFile(id) {
      await this.hass.callWS({ type: "media_source/local_source/remove", media_content_id: id });
    }

    _renderDisk() {
      const disk = this._disk;
      const { language } = this.hass;
      const clock = (seconds) => new Date(seconds * 1000).toLocaleTimeString(language, { hour: "2-digit", minute: "2-digit" });
      const seconds = (at) => new Date(at * 1000).toLocaleTimeString(language);
      const length = (item) => {
        const seconds = Math.max(0, Math.round((item.end ?? item.start) - item.start));
        return seconds >= 60 ? `${Math.floor(seconds / 60)} min ${seconds % 60} s` : `${seconds} s`;
      };
      const more = disk?.days && disk.next < disk.days.length;
      // Only videos, only pictures, or all: a list of a camera that has both.
      const filter = this._diskFilter ?? "all";
      const both = Boolean(disk?.source?.clips && this.sheet.cameraId);
      const kept = (item) => !both || filter === "all" || (filter === "photos") === Boolean(item.photo);
      const days = (disk?.days_loaded ?? [])
        .map(({ day, items }) => ({ day, items: items.filter(kept) }))
        .filter(({ items }) => items.length);
      return html`
        ${this._renderHeader(`${this._t("disk_title")} · ${this.sheet.name ?? ""}`, true, false)}
        <div class="disk-tools">
          ${both ? this._renderDiskFilter(filter) : nothing} ${disk?.all?.length ? this._renderDiskDays() : nothing}
        </div>
        ${disk?.error ? html`<p class="sd-status error">${this._t("sd_error", { error: disk.error })}</p>` : nothing}
        ${disk?.days && !disk.days_loaded.length && !more && !disk.loading
          ? html`<p class="hint" data-disk-empty>${this._t("disk_empty")}</p>`
          : disk?.days_loaded?.length && !days.length && !more && !disk.loading
            ? html`<p class="hint" data-disk-none>${this._t(`disk_none_${filter}`)}</p>`
            : nothing}
        <div class="sd-days">
          ${days.map(
            ({ day, items }) => html`
              <section class="sd-day" data-disk-day=${day}>
                <h3>
                  ${new Date(`${day}T12:00:00`).toLocaleDateString(language, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
                  <small>${items.length}</small>${this._renderDayDownload(day, filter, items)}
                </h3>
                <div class="sd-grid">
                  ${items.map(
                    (item) => html`
                      <div
                        class="sd-clip ${item.photo ? "sd-photo" : ""}"
                        data-disk-clip=${item.start}
                        data-disk-photo=${item.photo ? "" : nothing}
                        @click=${() => (item.photo ? this._showPhoto(item, seconds(item.start)) : this._change({ ...this.sheet.back, at: item.start }))}
                      >
                        ${item.thumbnail || this._diskThumbs?.get(item.id)
                          ? html`<img src=${item.thumbnail || this._diskThumbs.get(item.id)} alt="" data-disk-thumb />`
                          : html`<ha-icon class="sd-placeholder" icon="mdi:play-circle-outline"></ha-icon>`}
                        <span class="sd-text">
                          <strong>${clock(item.start)}</strong>
                          ${item.photo
                            ? html`<small class="photo-mark"><ha-icon icon="mdi:camera-outline"></ha-icon></small>`
                            : html`<small>${[length(item), item.label].filter(Boolean).join(" · ")}</small>`}
                        </span>
                        ${disk.source?.download ? this._renderDownload(`disk:${item.id ?? item.start}`, item) : nothing}
                        ${item.id
                          ? this._renderRemove(`disk:${item.id}`, seconds(item.start), async () => {
                              await this._removeFile(item.id);
                              this._disk = {
                                ...this._disk,
                                days_loaded: this._disk.days_loaded
                                  .map((entry) => ({ ...entry, items: entry.items.filter((other) => other.id !== item.id) }))
                                  .filter((entry) => entry.items.length),
                              };
                            })
                          : nothing}
                      </div>
                    `,
                  )}
                </div>
              </section>
            `,
          )}
        </div>
        ${more || disk?.loading || !disk
          ? html`<p class="sd-status disk-more" data-disk-more>${this._t("sd_loading")}</p>`
          : nothing}
        ${this._renderDayAsk()} ${this._renderDayRange()}
      `;
    }

    // The days shown: all, or the chosen ones with a cross to see all again.
    _renderDiskDays() {
      const range = this._diskRange;
      return html`<div class="disk-days ${range ? "on" : ""}">
        <button data-disk-days aria-haspopup="dialog" @click=${() => (this._rangeOpen = true)}>
          <ha-icon icon="mdi:calendar-range"></ha-icon>${range ? rangeLabel(this.hass.language, range) : this._t("range_all")}
        </button>
        ${range
          ? html`<button class="clear" aria-label=${this._t("range_all")} data-disk-days-clear @click=${() => this._chooseDays(null)}>
              <ha-icon icon="mdi:close"></ha-icon>
            </button>`
          : nothing}
      </div>`;
    }

    _renderDayRange() {
      if (!this._rangeOpen || !this._disk?.all) return nothing;
      const close = () => (this._rangeOpen = false);
      return html`
        <div
          class="siren-ask"
          data-day-range
          role="dialog"
          aria-label=${this._t("range_title")}
          @click=${(event) => event.target === event.currentTarget && close()}
        >
          <div class="siren-card day-range">
            <header>
              <strong>${this._t("range_title")}</strong>
              <button aria-label=${this._t("close")} data-day-range-close @click=${close}><ha-icon icon="mdi:close"></ha-icon></button>
            </header>
            <home-dashboard-day-range
              .hass=${this.hass}
              .days=${this._disk.all}
              .range=${this._diskRange}
              @day-range=${(event) => this._chooseDays(event.detail.range)}
            ></home-dashboard-day-range>
          </div>
        </div>
      `;
    }

    _renderDiskFilter(filter) {
      return html`<div class="disk-filter" role="group" aria-label=${this._t("disk_filter")} data-disk-filter>
        ${["all", "videos", "photos"].map(
          (kind) => html`<button
            class=${kind === filter ? "on" : ""}
            aria-pressed=${kind === filter ? "true" : "false"}
            data-disk-filter-kind=${kind}
            @click=${() => {
              if (kind !== filter) this._stopDay();
              this._diskFilter = kind;
              // Fewer shown, the end of the list may be in sight: the next days are read.
              requestAnimationFrame(() => this._watchDiskEnd());
            }}
          >
            ${this._t(`disk_filter_${kind}`)}
          </button>`,
        )}
      </div>`;
    }

    // A picture of the list, over the window at its whole size; a tap anywhere closes it.
    async _showPhoto(item, label) {
      const sheet = this.sheet;
      this._photoShown = { label, url: this._diskThumbs?.get(item.id) ?? null };
      this.requestUpdate();
      if (!this._photoShown.url) {
        try {
          const url = await this._disk.source.url(item);
          if (this.sheet === sheet && this._photoShown) this._photoShown = { label, url };
        } catch {
          this._photoShown = null;
        }
        this.requestUpdate();
      }
    }

    _renderPhoto() {
      const shown = this._photoShown;
      if (!shown) return nothing;
      const close = () => {
        this._photoShown = null;
        this.requestUpdate();
      };
      return html`<div class="photo-view" data-photo-view role="dialog" aria-label=${shown.label} @click=${close}>
        ${shown.url ? html`<img src=${shown.url} alt=${shown.label} />` : html`<i class="spinner"></i>`}
        <span>${shown.label}</span>
      </div>`;
    }

    // The columns of the window of all cameras: this device's own choice, else the settings'.
    _cameraColumns() {
      const own = Number(readStored(CAMERA_COLUMNS_KEY));
      return CAMERA_COLUMNS.includes(own) ? own : this.config.cameras.columns;
    }

    _setCameraColumns(columns) {
      writeStored(CAMERA_COLUMNS_KEY, String(columns));
      this.requestUpdate();
    }

    // The layout of the window of all cameras: this device's own choice, else the settings'.
    _cameraLayout() {
      const own = readStored(CAMERA_LAYOUT_KEY);
      return CAMERA_LAYOUTS.includes(own) ? own : this.config.cameras.layout;
    }

    _setCameraLayout(layout) {
      writeStored(CAMERA_LAYOUT_KEY, layout);
      this.requestUpdate();
    }

    // The big camera of the window of all cameras plays live by itself, and only it: another one taking its place lets
    // it go. A camera on a battery stops after the same time as in its window, and a tap starts it again. A hidden tab
    // plays none (sheet.js _onTabShown).
    _syncWallLive() {
      const want = this.sheet?.kind === "cameras" && !this._wallPaused && !document.hidden ? this._wallWanted : null;
      if (want === (this._wallLive?.entityId ?? null)) return;
      this._stopWallLive();
      if (want) this._startWallLive(want);
    }

    async _startWallLive(entityId) {
      const cameraId = liveCameraFor(this.hass, entityId, this.config);
      if (!cameraId) return;
      const live = { entityId };
      this._wallLive = live;
      const helpers = await window.loadCardHelpers?.();
      const card = helpers?.createCardElement({
        type: "picture-entity",
        entity: cameraId,
        camera_view: "live",
        show_name: false,
        show_state: false,
        tap_action: { action: "none" },
      });
      const box = this.renderRoot.querySelector("[data-wall-live]");
      if (!card || !box || this._wallLive !== live) return;
      card.hass = this.hass;
      live.card = card;
      box.replaceChildren(card);
      // Its last picture stays until the video moves, so a waking camera never shows a black box.
      live.watch = setInterval(() => {
        const videos = this._deepFind(box, "video");
        if (videos.some((video) => video.readyState >= 2 && video.videoWidth > 0 && !video.paused)) {
          box.classList.add("shown");
          clearInterval(live.watch);
        }
      }, LIVE_WATCH_MS);
      if (isBatteryCamera(this.hass, cameraId, this.config)) {
        live.timer = setTimeout(() => {
          this._wallPaused = true;
          this._stopWallLive();
        }, liveLimitMs(this.config));
      }
    }

    _stopWallLive() {
      const live = this._wallLive;
      if (!live) return;
      clearInterval(live.watch);
      clearTimeout(live.timer);
      live.card?.remove();
      this.renderRoot.querySelector("[data-wall-live]")?.classList.remove("shown");
      this._wallLive = undefined;
    }

    _deepFind(root, name) {
      return [...root.querySelectorAll("*")].flatMap((element) => [
        ...(element.localName === name ? [element] : []),
        ...(element.shadowRoot ? this._deepFind(element.shadowRoot, name) : []),
      ]);
    }

    _openCameraWindow(entityId) {
      this._change({ kind: "camera", entityId, back: this.sheet });
    }

    _renderCameraCards() {
      const all = buildCameras(this.hass, this.config);
      const cameras = (this.sheet.cameras ?? all.map((camera) => camera.entityId))
        .map((id) => all.find((camera) => camera.entityId === id))
        .filter(Boolean);
      // The pictures are asked for again every half minute while the list is open, as on the page.
      const tick = Math.floor(Date.now() / CAMERA_CARDS_REFRESH_MS);
      clearTimeout(this._cardsTimer);
      this._cardsTimer = setTimeout(() => this.sheet?.kind === "cameras" && this.requestUpdate(), CAMERA_CARDS_REFRESH_MS);
      const url = (camera) => {
        // A tile of the list in its size (the big one plays live); see TILE_PICTURE.
        const full = scaledPicture(this.hass.hassUrl(camera.picture), TILE_PICTURE.list);
        return camera.updatedAt ? full : `${full}${full.includes("?") ? "&" : "?"}tick=${tick}`;
      };
      const columns = this._cameraColumns();
      const next = CAMERA_COLUMNS[(CAMERA_COLUMNS.indexOf(columns) + 1) % CAMERA_COLUMNS.length];
      const wall = mediaQuery(TABLET).matches;
      const layout = wall ? this._cameraLayout() : "grid";
      // One big camera, live, the first working one until another is tapped; the rest small after it.
      const working = (camera) => !camera.unavailable && !camera.guest;
      const big =
        layout === "featured"
          ? (cameras.find((camera) => camera.entityId === this._wallBig && working(camera)) ?? cameras.find(working))
          : undefined;
      this._wallWanted = big?.entityId ?? null;
      const rest = big ? cameras.filter((camera) => camera !== big) : cameras;
      const otherLayout = layout === "featured" ? "grid" : "featured";
      const card = (camera, isBig = false) => {
        const off = camera.unavailable || camera.guest;
        // In the layout with one big camera a tap puts a camera in its place; the corner button opens its window.
        const tap = () =>
          layout === "featured" && !off
            ? isBig
              ? this._wallPaused && (this._wallPaused = false)
              : ((this._wallBig = camera.entityId), (this._wallPaused = false))
            : this._openCameraWindow(camera.entityId);
        return html`
          <div class="camera-cell ${isBig ? "big" : ""}">
            <button
              class="camera-card ${off ? "off" : ""}"
              data-camera-card=${camera.entityId}
              aria-label=${camera.name}
              ?disabled=${camera.guest}
              @click=${tap}
            >
              ${camera.picture ? html`<img src=${url(camera)} alt="" loading="lazy" />` : nothing}
              ${streamDot(camera.streaming, this._t("stream_open"))}
              ${isBig ? html`<div class="wall-live" data-wall-live></div>` : nothing}
              ${isBig && this._wallPaused
                ? html`<span class="wall-resume" data-wall-resume><ha-icon icon="mdi:play"></ha-icon></span>`
                : nothing}
              <span class="camera-card-text">
                <strong>${camera.name}</strong>
                <small>
                  ${off
                    ? this._t(camera.guest ? "camera_guest" : "camera_unavailable")
                    : isBig && !this._wallPaused
                      ? this._t("live")
                      : pictureAge(this.hass.language, camera.updatedAt, Date.now())}
                </small>
              </span>
            </button>
            ${layout === "featured" && !camera.guest
              ? html`<button
                  class="camera-expand"
                  aria-label=${this._t("camera_expand")}
                  data-camera-expand=${camera.entityId}
                  @click=${() => this._openCameraWindow(camera.entityId)}
                >
                  <ha-icon icon="mdi:arrow-expand"></ha-icon>
                </button>`
              : nothing}
          </div>
        `;
      };
      return html`
        ${this._renderHeader(
          this._t("section_cameras"),
          true,
          false,
          undefined,
          wall
            ? html`<button
                  class="columns"
                  aria-label=${this._t(`camera_layout_${otherLayout}`)}
                  data-camera-layout=${layout}
                  @click=${() => this._setCameraLayout(otherLayout)}
                >
                  <ha-icon icon=${layout === "featured" ? "mdi:view-dashboard-outline" : "mdi:view-grid-outline"}></ha-icon>
                </button>
                <button
                  class="columns"
                  aria-label=${this._t("camera_columns", { columns: next })}
                  data-camera-columns=${columns}
                  @click=${() => this._setCameraColumns(next)}
                >
                  <ha-icon icon="mdi:view-column-outline"></ha-icon><span>${columns}</span>
                </button>`
            : nothing,
        )}
        <div class="camera-cards ${layout}" data-camera-cards style="--camera-columns: ${columns}">
          ${big ? card(big, true) : nothing} ${rest.map((camera) => card(camera))}
        </div>
      `;
    }

    _renderCamera() {
      const all = buildCameras(this.hass, this.config);
      const cameras = all.filter((camera) => !camera.unavailable);
      // The window stays on a camera that went away, with its last picture, until it comes back.
      const found = all.find((camera) => camera.entityId === this.sheet.entityId);
      if (!found) return this._renderHeader("", true, false);
      // Opened by an automation: the picture of the event (until the live view starts) and its own title.
      const eventPicture = this.sheet.picture ? this.hass.states[this.sheet.picture]?.attributes?.entity_picture : null;
      const shown = {
        ...found,
        name: this.sheet.title ?? found.name,
        picture: eventPicture ?? found.picture,
      };
      const cameraId = liveCameraFor(this.hass, this.sheet.entityId, this.config);
      // Gone from Home Assistant: no live view to start. A picture that does not load only says so over itself.
      const gone = this._cameraGone(shown, cameraId);
      const down = gone || (this._pictureFailed === shown.entityId && !this._live && !this._clip);
      const picture = this._cameraPicture(shown);
      const battery = cameraId && isBatteryCamera(this.hass, cameraId, this.config);
      // An open stream of this camera: its dot, inside the battery in the corner when there is one. The battery shows
      // in this window only; on the pages and among all cameras so many badges would crowd the pictures.
      const streamingNow = cameraStreaming(this.hass, cameraStreamSensors(this.hass, this.sheet.entityId, this.config));
      const room = this._cameraRoom();
      // One button to talk: through the room's intercom, or, when chosen in the settings, the camera's own speaker.
      const talk = talkMode(this.hass, this.sheet.entityId, this.config, { room });
      const recordings = recordingSource(this.hass, this.sheet.entityId, cameraId, this.config);
      // Live views of this camera are recorded (the bridge's switch is on): the pill on the live view says REC.
      const recording = this.hass.states[recordings?.toggle]?.state === "on";
      // A Frigate camera opens at its newest day with recordings, once it is known; any other camera at today.
      const day = this._recordingDay ?? (recordings ? null : localDay(new Date()));
      // Turning is hidden behind a button, so a camera that turns has the same window as one that does not.
      const controls = cameraMoves(this.hass, this.sheet.entityId, this.config);
      const quick = cameraQuickControls(this.hass, this.sheet.entityId, this.config);
      // The positions belong to turning: they show while the camera is turned live.
      const positions = controls.presets && this._ptzOpen && this._live ? controls.presets : null;
      const turns = Boolean(Object.keys(controls.moves).length || controls.presets);
      // The gear opens what the camera reports and what can be set on it, not the window of Home Assistant.
      const settings = () =>
        this._change({
          kind: "panel",
          entityId: cameraId ?? this.sheet.entityId,
          item: cameraSettingsPanel(this.hass, this.sheet.entityId, this.config, this._t("camera_settings", { name: shown.name })),
        });
      return html`
        ${this._renderHeader(
          shown.name,
          true,
          true,
          settings,
          html`${cameras.length > 1
              ? html`<button
                  class="landscape-only ${this._camerasOpen ? "on" : ""}"
                  aria-label=${this._t("cameras_other")}
                  aria-expanded=${this._camerasOpen ? "true" : "false"}
                  data-open-cameras
                  @click=${() => {
                    this._camerasOpen = !this._camerasOpen;
                    if (this._camerasOpen) this._lineOpen = false;
                  }}
                >
                  <ha-icon icon="mdi:cctv"></ha-icon>
                </button>`
              : nothing}
            <button
              class="landscape-only ${this._daysOpen ? "on" : ""}"
              aria-label=${this._t("recordings_days")}
              aria-expanded=${this._daysOpen ? "true" : "false"}
              data-open-days
              @click=${() => (this._daysOpen = !this._daysOpen)}
            >
              <ha-icon icon="mdi:calendar-month-outline"></ha-icon>
            </button>
            <button
              class="corner-live ${this._live ? "on" : ""}"
              data-corner-live
              ?disabled=${(!cameraId || gone) && !this._live}
              @click=${() => this._timelineLive(cameraId)}
            >
              ${this._live && this._liveShown ? this._t("live_disconnect") : this._t("live")}
            </button>
            ${this._renderSdButton(shown, cameraId)}${turns ? this._renderPtzToggle() : nothing}${this._renderSound()}`,
        )}
        <div
          class="body camera-body ${this._daysOpen ? "days-open" : ""} ${this._lineOpen ? "line-open" : ""} ${this
            ._camerasOpen
            ? "cameras-open"
            : ""}"
        >
          ${this._volumeOpen
            ? html`<label class="sound-level" data-sound-level>
                <ha-icon icon="mdi:volume-low"></ha-icon>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  aria-label=${this._t("sound_level")}
                  .value=${String((this._muted ?? true) ? 0 : (this._volume ?? 1))}
                  @input=${(event) => this._setVolume(Number(event.target.value))}
                />
                <ha-icon icon="mdi:volume-high"></ha-icon>
              </label>`
            : nothing}
          <home-dashboard-recording-days
                @pointerdown=${(event) => this._daysOpen && this._swipeAway(event, () => (this._daysOpen = false), -1)}
                .hass=${this.hass}
                .source=${recordings}
                .day=${day}
                @recording-days=${(event) => {
                  this._recordingDay ??= event.detail.newest ?? localDay(new Date());
                }}
                @recording-day=${(event) => {
                  this._recordingDay = event.detail.day;
                  if (mediaQuery(LANDSCAPE_PHONE).matches) this._daysOpen = false;
                  this._clip = null;
                  this._playhead = null;
                }}
              ></home-dashboard-recording-days>
          <div
            class="stage ${this._zoomScale > 1 ? "zoomed" : ""}"
            @pointerdown=${this._zoomDown}
            @pointermove=${(event) => event.pointerType !== "touch" && this._pictureZoom.move(event)}
            @pointerup=${(event) => event.pointerType !== "touch" && this._pictureZoom.up(event)}
            @pointercancel=${(event) => event.pointerType !== "touch" && this._pictureZoom.cancel(event)}
            @lostpointercapture=${(event) => event.pointerType !== "touch" && this._pictureZoom.cancel(event)}
            @touchstart=${this._zoomTouch}
            @touchmove=${this._zoomTouch}
            @touchend=${this._zoomTouch}
            @touchcancel=${this._zoomTouch}
            @gesturestart=${(event) => event.preventDefault()}
            @wheel=${this._zoomWheel}
          >
            ${this._zoomScale > 1
              ? html`<button class="zoom-badge" aria-label=${this._t("zoom_reset")} data-zoom-reset @click=${() => this._pictureZoom.reset()}>
                  ${new Intl.NumberFormat(this.hass.language, { maximumFractionDigits: 1 }).format(this._zoomScale)}×
                </button>`
              : nothing}
            ${batteryBadge(shown.battery, streamingNow, this.hass.language)}
            ${this._live
              ? html`<span class="live-pill ${recording ? "recording" : ""} ${this._liveShown ? "" : "waiting"}" data-live-pill>
                  ${recording ? html`<i class="rec" data-rec></i>REC · ` : nothing}${this._t("live")}
                </span>`
              : nothing}
            ${this._live
              ? html`<div class="live-wrap ${this._liveShown ? "shown" : ""}">
                  ${this._liveShown
                    ? nothing
                    : html`<img class="poster" data-live-poster src=${this.hass.hassUrl(shown.picture)} alt="" />
                        <span class="waking" data-live-waking role="progressbar" aria-label=${this._t("live_waking")}></span>`}
                  <div class="live" data-live></div>
                </div>`
              : this._clip
                ? html`<video
                    class="clip"
                    data-clip
                    src=${this._clip.url}
                    playsinline
                    .muted=${this._muted ?? true}
                    @loadedmetadata=${() => this._measureMedia()}
                    @resize=${() => this._measureMedia()}
                    @timeupdate=${this._clipTime}
                    @ended=${this._clipEnded}
                    @play=${() => (this._clipPaused = false)}
                    @pause=${() => (this._clipPaused = true)}
                  ></video>`
                : html`<div class="picture">
                    ${picture
                      ? html`<img
                          src=${picture}
                          alt=""
                          @load=${() => {
                            this._pictureLoaded(shown.entityId);
                            this._measureMedia();
                          }}
                          @error=${() => this._pictureBroke(shown.entityId)}
                        />`
                      : html`<div class="no-picture"></div>`}
                    ${down ? nothing : html`<span class="age">${pictureAge(this.hass.language, shown.updatedAt, Date.now())}</span>`}
                  </div>`}
            ${down
              ? html`<div class="camera-down" data-camera-down><span>${this._t("camera_is_unavailable")}</span></div>`
              : nothing}
            ${shown.battery ? nothing : streamDot(streamingNow, this._t("stream_open"))}
            ${!this._live && !this._clip && !down && cameraId
              ? html`<button
                  class="play-live ${this._zoomScale > 1 ? "hidden" : ""}"
                  data-play-live
                  aria-label=${this._t("live")}
                  @click=${(event) => {
                    // The picture under it zooms on a tap: this tap is for the live view only.
                    event.stopPropagation();
                    this._timelineLive(cameraId);
                  }}
                >
                  <ha-icon icon="mdi:play"></ha-icon>
                </button>`
              : nothing}
            ${turns && this._ptzOpen && this._live ? this._renderCameraMoves(controls) : nothing}
            ${this._renderTalk(talk)}
          </div>
          ${this._voice
            ? html`<home-dashboard-intercom
                .hass=${this.hass}
                .config=${this.config}
                .areas=${[this._voice.room.id]}
                .label=${this._voice.room.name}
                .recorder=${this._voice.recorder}
                @intercom-close=${() => {
                  this._voice = null;
                }}
              ></home-dashboard-intercom>`
            : nothing}
          ${this._talkProblem
            ? html`<p class="hint talk-problem" role="status" data-talk-problem>${this._t(`talk_${this._talkProblem}`)}</p>`
            : nothing}
          ${battery
            ? html`<p class="hint battery-hint ${this._clip ? "faint" : ""}" data-battery-hint>${this._t("battery_hint")}</p>`
            : nothing}
          ${!this._live && !cameraId ? html`<p class="hint">${this._t("no_live")}</p>` : nothing}
          ${this._renderCameraThumbs(cameras)}
          ${this._renderQuick(
            quick,
            positions,
            cameraId || recordings
              ? html`${this._renderSnap(cameraId, "upright")}${this._renderDiskButton(shown, cameraId, recordings, "upright")}`
              : nothing,
          )}
          ${this._renderSirenAsk(quick, shown.name)}
          <home-dashboard-timeline
                @pointerdown=${(event) => this._lineOpen && this._swipeAway(event, () => (this._lineOpen = false), 1)}
                .hass=${this.hass}
                .source=${recordings}
                .day=${day}
                .time=${this._clip ? this._playhead : null}
                .clip=${this._clip}
                .clipMode=${clipPicker(this.config, this.sheet.entityId, cameraId)}
                .playing=${Boolean(this._clip && !this._clipPaused)}
                .live=${this._live}
                .canLive=${Boolean(cameraId) && !gone}
                .connected=${this._live && this._liveShown}
                @timeline-scrub=${() => {
                  this._clipVideo()?.pause();
                  // Looking back in time lets the camera go at once.
                  if (this._live) this._stopLive();
                }}
                @timeline-seek=${(event) => this._playClip(event.detail.clip)}
                @timeline-clip-scrub=${(event) => this._clipScrub(event.detail.time)}
                @timeline-clip-seek=${(event) => this._clipSeek(event.detail)}
                @timeline-play=${(event) => this._timelinePlay(event)}
                @timeline-live=${() => this._timelineLive(cameraId)}
              >${this._renderClipActions(recordings, cameraId, shown.name)}</home-dashboard-timeline>
          <button
            class="landscape-only line-button ${this._lineOpen ? "on" : ""}"
            aria-label=${this._t("recordings_line")}
            aria-expanded=${this._lineOpen ? "true" : "false"}
            data-open-line
            @click=${() => {
              this._lineOpen = !this._lineOpen;
              if (this._lineOpen) this._camerasOpen = false;
            }}
          >
            <ha-icon icon="mdi:timeline-clock-outline"></ha-icon>
          </button>
          ${this._renderDiskButton(shown, cameraId, recordings, "side")}
          <span class="landscape-only snap-side ${talk ? "over-talk" : ""}">${this._renderSnap(cameraId, "side")}</span>
        </div>
      `;
    }

    // Over the line while a recording plays: download it (to send it to the family) and keep the frame shown as a
    // picture. In the line's own corner, apart from the buttons of the camera itself.
    _renderClipActions(recordings, cameraId, name) {
      const clip = this._clip;
      if (!clip || !recordings) return nothing;
      const source = { download: (item) => (recordings.download ? recordings.download(item) : recordings.url(item)) };
      return html`<span slot="clip-actions" class="clip-actions" data-clip-actions>
        ${this._renderDownload(`clip:${clip.id ?? clip.start}`, { id: clip.id, start: clip.start, end: clip.end }, { source, name, label: "clip_download" })}
        ${this._renderFrameSnap(cameraId)}
      </span>`;
    }

    // A camera that can turn: a ring of arrows over the picture, and its saved positions in a list under it.
    _renderCameraMoves({ moves }) {
      const run = (call) => this.hass.callService(call.domain, call.service, call.data);
      const arrow = (direction, icon) => html`
        <button
          class="ptz-${direction}"
          aria-label=${this._t(`ptz_${direction}`)}
          data-ptz=${direction}
          ?disabled=${!moves[direction]}
          @click=${() => run(moves[direction])}
        >
          <ha-icon icon=${icon}></ha-icon>
        </button>
      `;
      return html`
        ${Object.keys(moves).length
          ? html`<div class="ptz-overlay" data-ptz-overlay>
              <div class="ptz" data-ptz-pad>
                ${arrow("up", "mdi:menu-up")} ${arrow("right", "mdi:menu-right")} ${arrow("left", "mdi:menu-left")}
                ${arrow("down", "mdi:menu-down")}
              </div>
            </div>`
          : nothing}
      `;
    }

    // Quick buttons of a camera: siren, light, night vision and, while turning, its positions. Upright they stand in a
    // row over the line of time from the right; on a phone on its side in a column in the bottom left corner, from the
    // bottom. A list (night vision, positions) opens next to its button.
    _renderQuick(quick, presets, disk = nothing) {
      const run = (call) => this.hass.callService(call.domain, call.service, call.data);
      const state = (id) => this.hass.states[id]?.state;
      const sirenOn = quick.siren && state(quick.siren) === "on";
      const lightOn = quick.light && state(quick.light) === "on";
      const night = quick.night;
      const menu = this._quickMenu;
      const button = (key, icon, label, { on = false, alarm = false, click }) => html`
        <button
          class="quick-button ${on ? "on" : ""} ${alarm ? "alarm" : ""}"
          aria-label=${label}
          aria-pressed=${on || alarm ? "true" : "false"}
          data-quick=${key}
          @click=${click}
        >
          <ha-icon .icon=${icon}></ha-icon>
        </button>
      `;
      const list = (key, options, current, label, pick) =>
        menu === key
          ? html`<div class="quick-menu" data-quick-menu=${key} role="listbox" aria-label=${label}>
              ${options.map(
                (option) => html`<button
                  class=${option === current ? "chosen" : ""}
                  data-quick-option=${option}
                  @click=${() => {
                    this._quickMenu = null;
                    pick(option);
                  }}
                >
                  ${key === "night" ? this._nightLabel(option) : option}
                </button>`,
              )}
            </div>`
          : nothing;
      const toggleMenu = (key) => () => (this._quickMenu = menu === key ? null : key);
      if (!quick.siren && !quick.light && !night && !presets && disk === nothing) return nothing;
      return html`
        <div class="quick" data-quick-bar>
          ${quick.siren
            ? button("siren", "mdi:alarm-light-outline", this._t(sirenOn ? "quick_siren_off" : "quick_siren"), {
                alarm: sirenOn,
                click: () => (sirenOn ? run(onOff(quick.siren, false)) : (this._sirenAsk = true)),
              })
            : nothing}
          ${quick.light
            ? button("light", lightOn ? "mdi:lightbulb-on" : "mdi:lightbulb-outline", this._t("quick_light"), {
                on: lightOn,
                click: () => run(onOff(quick.light, !lightOn)),
              })
            : nothing}
          ${night
            ? html`<span class="quick-slot">
                ${button("night", this._nightIcon(night.current), this._t("quick_night"), { on: menu === "night", click: toggleMenu("night") })}
                ${list("night", night.options, night.current, this._t("quick_night"), (option) =>
                  run({ domain: domainOf(night.entity), service: "select_option", data: { entity_id: night.entity, option } }),
                )}
              </span>`
            : nothing}
          ${presets
            ? html`<span class="quick-slot">
                ${button("positions", "mdi:map-marker-radius-outline", this._t("ptz_preset"), {
                  on: menu === "positions",
                  click: toggleMenu("positions"),
                })}
                ${list("positions", presets.options, presets.current, this._t("ptz_preset"), async (option) => {
                  for (const call of presetCalls(presets, option)) await run(call);
                })}
              </span>`
            : nothing}
          ${disk}
        </div>
      `;
    }

    // Neolink's infrared offers auto / on / off: "on" is infrared, "auto" switches by the light.
    _nightLabel(option) {
      const key = { off: "night_off", auto: "night_auto", on: "night_infrared", infrared: "night_infrared", "full color": "night_colour" }[
        String(option).toLowerCase()
      ];
      return key ? this._t(key) : option;
    }

    _nightIcon(option) {
      return (
        { off: "mdi:weather-sunny", on: "mdi:weather-night", infrared: "mdi:weather-night", "full color": "mdi:lightbulb-on-outline" }[
          String(option).toLowerCase()
        ] ?? "mdi:theme-light-dark"
      );
    }

    // The siren asks first: it is loud, and a tap is easily made by mistake.
    _renderSirenAsk(quick, name) {
      if (!this._sirenAsk || !quick.siren) return nothing;
      const close = () => (this._sirenAsk = false);
      return html`
        <div class="siren-ask" data-siren-ask role="alertdialog" aria-label=${this._t("siren_ask_title")}>
          <div class="siren-card">
            <ha-icon icon="mdi:alarm-light"></ha-icon>
            <strong>${this._t("siren_ask_title")}</strong>
            <p>${translate(this.hass.language, "siren_ask_text", { name })}</p>
            <div class="siren-actions">
              <button data-siren-cancel @click=${close}>${this._t("cancel")}</button>
              <button
                class="danger"
                data-siren-confirm
                @click=${() => {
                  close();
                  const call = onOff(quick.siren, true);
                  this.hass.callService(call.domain, call.service, call.data);
                }}
              >
                ${this._t("siren_ask_confirm")}
              </button>
            </div>
          </div>
        </div>
      `;
    }
  };
