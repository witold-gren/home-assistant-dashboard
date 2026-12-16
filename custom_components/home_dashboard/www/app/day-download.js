// A whole day of recordings and pictures brought down to this device. On a phone or a tablet all the files go to one
// share sheet ("Save 15 images" puts them in Photos); on a computer the browser saves them one after another.

import { downloadBlob, fetchClip } from "./recordings.js";

/** More than this is asked about first. */
export const ASK_OVER = 10;
// What one share sheet gets: the files wait in the memory of the device, and a day of videos would fill a tablet's.
export const PART_BYTES = 200 * 1024 * 1024;
export const PART_FILES = 50;
// Chrome on Android lets no more than ten files into a share sheet.
export const PART_FILES_ANDROID = 10;
const AT_ONCE = 4;
// A browser drops downloads started in the same moment.
const BETWEEN_DOWNLOADS_MS = 300;

/** Names made different where two files would have the same one (two pictures of one second). */
export function distinctNames(names) {
  const seen = new Set();
  return names.map((name) => {
    const dot = name.lastIndexOf(".");
    let distinct = name;
    for (let copy = 2; seen.has(distinct); copy += 1) distinct = `${name.slice(0, dot)}-${copy}${name.slice(dot)}`;
    seen.add(distinct);
    return distinct;
  });
}

/** Whether files are kept here through the share sheet, not as downloads. */
export function sharesFiles(view = globalThis) {
  const probe = new File(["x"], "probe.jpg", { type: "image/jpeg" });
  return Boolean(view.matchMedia?.("(pointer: coarse)").matches && view.navigator?.canShare?.({ files: [probe] }));
}

export class DayDownload {
  /**
   * `items` are brought down the oldest first, so they stand in Photos in their order; `url(item)` gives the address of
   * one, `name(item)` its file name, and `changed(state)` is told how it goes: `{ step, got, total, waiting, missing }`
   * with the step "loading", "ready" (the share sheet waits for a tap), "done" or "failed" (some did not come).
   */
  constructor({ items, url, name, changed, view = globalThis }) {
    const ordered = [...items].sort((a, b) => a.start - b.start);
    const names = distinctNames(ordered.map(name));
    this._files = ordered.map((item, index) => ({ item, name: names[index] }));
    this._url = url;
    this._changed = changed;
    this._view = view;
    this._shares = sharesFiles(view);
    this._limit = /Android/i.test(view.navigator?.userAgent ?? "") ? PART_FILES_ANDROID : PART_FILES;
    this._stopped = false;
  }

  start() {
    return this._begin(this._files);
  }

  /** A tap on the button: opens the share sheet, tries again what did not come, or stops. */
  tap() {
    if (this.step === "ready") return this._share();
    if (this.step === "failed") return this._begin(this._missing);
    this.stop();
    return undefined;
  }

  stop() {
    this._stopped = true;
    this._part = [];
    this._queue = [];
  }

  _begin(files) {
    this._queue = [...files];
    this._total = files.length;
    this._got = 0;
    this._part = [];
    this._missing = [];
    return this._fill();
  }

  _tell(step) {
    if (this._stopped) return;
    this.step = step;
    this._changed({ step, got: this._got, total: this._total, waiting: this._part.length, missing: this._missing.length });
  }

  async _fetch(file) {
    try {
      const blob = await fetchClip(await this._url(file.item), this._view);
      const type = blob.type || (file.item.photo ? "image/jpeg" : "video/mp4");
      this._got += 1;
      this._tell("loading");
      return { ...file, blob, type };
    } catch {
      this._missing.push(file);
      return null;
    }
  }

  async _fill() {
    this._tell("loading");
    let bytes = 0;
    while (this._queue.length && this._part.length < this._limit && bytes < PART_BYTES) {
      const next = this._queue.splice(0, Math.min(AT_ONCE, this._limit - this._part.length));
      const came = (await Promise.all(next.map((file) => this._fetch(file)))).filter(Boolean);
      if (this._stopped) return;
      if (this._shares) {
        this._part.push(...came);
        bytes += came.reduce((sum, { blob }) => sum + blob.size, 0);
        continue;
      }
      for (const { blob, name, type } of came) {
        downloadBlob(new File([blob], name, { type }), name, this._view);
        await new Promise((resolve) => setTimeout(resolve, BETWEEN_DOWNLOADS_MS));
        if (this._stopped) return;
      }
    }
    if (this._part.length) await this._share();
    else this._tell(this._missing.length ? "failed" : "done");
  }

  // The share sheet opens by itself when the tap was not long ago; else, and when it was closed, it waits for a tap.
  async _share() {
    const part = this._part;
    try {
      await this._view.navigator.share({ files: part.map(({ blob, name, type }) => new File([blob], name, { type })) });
    } catch (error) {
      if (["AbortError", "NotAllowedError", "InvalidStateError"].includes(error?.name)) {
        this._tell("ready");
        return;
      }
      this._missing.push(...part);
    }
    if (this._stopped) return;
    this._part = [];
    await this._fill();
  }
}
