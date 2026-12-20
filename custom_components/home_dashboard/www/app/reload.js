// Load the app afresh. The Home Assistant app can wake from the background with yesterday's code still in memory,
// or keep a copy of a file away from home, where nothing asks for it again. This throws away what the app keeps,
// fetches every file of the dashboard past any cache, and opens the page again.

// Every module of the app, the loader and the bundled libraries. A test keeps this list equal to the folder.
export const APP_FILES = [
  "alerts.js",
  "accent.js",
  "activity.js",
  "app-frame.js",
  "appearance.js",
  "background-field.js",
  "background-maker.js",
  "calendar.js",
  "camera-window.js",
  "background-motifs.js",
  "block-editor.js",
  "builtin-themes.js",
  "chrome.js",
  "clip-thumbs.js",
  "connections.js",
  "controls.js",
  "day-download.js",
  "day-range.js",
  "departures.js",
  "energy.js",
  "escape.js",
  "ha-menu.js",
  "history-chart.js",
  "host.js",
  "i18n.js",
  "icon-picker.js",
  "live-health.js",
  "media.js",
  "message.js",
  "intercom.js",
  "main.js",
  "model.js",
  "news.js",
  "notification-window.js",
  "notifications.js",
  "overview.js",
  "page.js",
  "panel.js",
  "prefs.js",
  "press.js",
  "preview.js",
  "preview-highlight.js",
  "range.js",
  "recordings.js",
  "reload.js",
  "room-editor.js",
  "scale.js",
  "school.js",
  "settings.js",
  "sheet.js",
  "sheet-blocks.js",
  "sheet-calendar.js",
  "sheet-camera.js",
  "sheet-entities.js",
  "sheet-look.js",
  "sheet-media.js",
  "sheet-recordings.js",
  "sheet-settings.js",
  "sheet-shared.js",
  "sheet-status.js",
  "sheet-styles-base.js",
  "sheet-styles-camera.js",
  "sheet-styles-controls.js",
  "sheet-styles-look.js",
  "schedule.js",
  "sound.js",
  "state-history.js",
  "status-panel.js",
  "status.js",
  "text-block.js",
  "stored.js",
  "styles.js",
  "talk.js",
  "theme.js",
  "usage.js",
  "variants.js",
  "weather-days.js",
  "weather-history.js",
  "weather.js",
  "zoom.js",
];
const OTHER_FILES = ["../loader.js", "../vendor/lit-all.min.js", "../vendor/js-yaml.js"];

export function appFileUrls(base = import.meta.url) {
  return [...APP_FILES, ...OTHER_FILES].map((file) => new URL(file, base).href);
}

export async function reloadApp({ fetcher = fetch, cacheStorage = globalThis.caches, reload = () => location.reload() } = {}) {
  try {
    for (const key of (await cacheStorage?.keys()) ?? []) await cacheStorage.delete(key);
  } catch {
    // A browser without Cache Storage (or one that refuses it) has nothing kept there.
  }
  // Away from home a file may not come; the page is opened again anyway and takes what it can.
  await Promise.allSettled(appFileUrls().map((url) => fetcher(url, { cache: "reload" })));
  reload();
}
