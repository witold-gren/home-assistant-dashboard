// Pictures of recorded files, which come without one. Home Assistant makes them (clip_thumbs.py: a frame a second
// in, made once and kept for every device); where it cannot, a frame from the start of the file is taken in the
// browser, a video asking only for the parts it needs. Two are made at a time; a picture once had is kept on this
// device (in the cache of the browser where it has one, else until the page reloads), so the next look is at once,
// and a kept one never waits behind those being made.

const CACHE = "home-dashboard-clip-thumbs";
const CACHE_PREFIX = "/home-dashboard-clip-thumbs/";
const AT_SECONDS = 1;
const WIDTH = 320;
const QUALITY = 0.7;
const TIMEOUT_MS = 20_000;
const AT_ONCE = 2;
/** Home Assistant's small picture of a recording or a picture of the media folder (clip_thumbs.py). */
export const SERVER_THUMBNAIL_URL = "/api/home_dashboard/clip_thumbnail";

const known = new Map();
const waiting = [];
let running = 0;

const cacheKey = (id) => `${CACHE_PREFIX}${encodeURIComponent(id)}`;
const cacheOpen = () => (globalThis.caches ? caches.open(CACHE).catch(() => null) : Promise.resolve(null));

async function fromCache(id) {
  const cache = await cacheOpen();
  const hit = await cache?.match(cacheKey(id)).catch(() => null);
  return hit ? hit.text() : null;
}

async function toCache(id, picture) {
  const cache = await cacheOpen();
  await cache?.put(cacheKey(id), new Response(picture, { headers: { "content-type": "text/plain" } })).catch(() => {});
}

/** A frame of a video at `url`, as a JPEG data URL, or null when it does not load in time. */
export function frameOf(url, { at = AT_SECONDS, width = WIDTH, timeout = TIMEOUT_MS } = {}) {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    let done = false;
    const finish = (picture) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      video.removeAttribute("src");
      video.load();
      resolve(picture);
    };
    const timer = setTimeout(() => finish(null), timeout);
    video.muted = true;
    video.playsInline = true;
    video.preload = "metadata";
    video.addEventListener("loadedmetadata", () => {
      // A file of a second or less: its middle.
      video.currentTime = Math.min(at, (video.duration || 0) / 2);
    });
    video.addEventListener("seeked", () => {
      try {
        const height = Math.round((width * video.videoHeight) / (video.videoWidth || width)) || Math.round(width * 0.5625);
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        canvas.getContext("2d").drawImage(video, 0, 0, width, height);
        finish(canvas.toDataURL("image/jpeg", QUALITY));
      } catch {
        finish(null);
      }
    });
    video.addEventListener("error", () => finish(null));
    video.src = url;
  });
}

function dataUrl(blob, view = globalThis) {
  return new Promise((resolve) => {
    const reader = new view.FileReader();
    reader.onload = () => resolve(typeof reader.result === "string" ? reader.result : null);
    reader.onerror = () => resolve(null);
    reader.readAsDataURL(blob);
  });
}

/** The picture Home Assistant makes of a media file `id`, as a data URL, or null when it makes none. */
export async function serverThumbnail(hass, id) {
  try {
    const response = await hass.fetchWithAuth(`${SERVER_THUMBNAIL_URL}?id=${encodeURIComponent(id)}`);
    if (!response?.ok || typeof response.blob !== "function") return null;
    const blob = await response.blob();
    if (!blob?.type?.startsWith("image/")) return null;
    return await dataUrl(blob);
  } catch {
    return null;
  }
}

function next() {
  while (running < AT_ONCE && waiting.length) {
    const job = waiting.shift();
    running += 1;
    job()
      .catch(() => null)
      .finally(() => {
        running -= 1;
        next();
      });
  }
}

/**
 * The picture of a recorded file `id`: a promise of a data URL, or null. Kept on this device it comes at once;
 * else `server` (Home Assistant's picture) is asked first, then `take` makes one from the address `url` gives,
 * asked only then. Without `url` only Home Assistant's picture is tried.
 */
export function clipThumbnail(id, url, take = frameOf, { server = null } = {}) {
  if (known.has(id)) return known.get(id);
  const made = () =>
    new Promise((resolve) => {
      waiting.push(async () => {
        let picture = null;
        try {
          picture = server ? await server().catch(() => null) : null;
          if (!picture && url && take) picture = await take(await url());
          if (picture) await toCache(id, picture);
        } finally {
          // A failed try still answers: the list waits for no picture forever.
          resolve(picture);
        }
      });
      next();
    });
  const promise = fromCache(id).then((kept) => kept ?? made());
  known.set(id, promise);
  // A picture that did not come may come another time.
  promise.then((picture) => picture || known.delete(id));
  return promise;
}
