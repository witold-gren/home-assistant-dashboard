// The health of a live view: what it leaves behind, whether its picture moves, and a way out when it does not.
//
// An iPhone or an iPad has few video decoders, and a video taken off the page keeps its own until the browser gets
// round to cleaning up. After a few recordings and live views nothing was left for the next one, and only closing the
// app helped. So a video that goes away is let go at once; when a picture stands still all the same, the page can be
// opened afresh at the same camera, and the log of Home Assistant says what the player saw.

/** A live view without a new picture for this long stands still: longer than a battery camera needs to wake. */
export const LIVE_STALL_MS = 20_000;
/** How often the picture of a live view is looked at. */
export const LIVE_STALL_TICK_MS = 1000;
// The report must not hold up the way out.
const REPORT_WAIT_MS = 800;

// What this page has played since it was opened, for the report.
const played = { live: 0, clips: 0 };
export const countPlayed = (kind) => (played[kind] += 1);

/** Let go of a video that left the page: its decoder, its connection and its stream. */
export function releaseVideo(video) {
  try {
    video.pause();
    video.srcObject = null;
    video.removeAttribute("src");
    video.load();
  } catch {
    // A video the browser has already taken down.
  }
}

/** A number that grows while any of the videos gets new pictures. */
export function pictureCount(videos) {
  return videos.reduce((most, video) => {
    const frames = video.getVideoPlaybackQuality?.().totalVideoFrames;
    return Math.max(most, frames || video.currentTime || 0);
  }, 0);
}

/** Tells from the pictures counted so far whether they stand still: `stall(count, now)` is true after `limit` ms. */
export function createStall(limit = LIVE_STALL_MS, start = Date.now()) {
  let last = 0;
  let since = start;
  return (count, now = Date.now()) => {
    if (count !== last) {
      last = count;
      since = now;
    }
    return now - since >= limit;
  };
}

/** The address of this page that opens `entityId` with its live view (camera-window.js reads it once). */
export function liveAddress(entityId, href = globalThis.location.href) {
  const url = new URL(href);
  url.searchParams.set("camera", entityId);
  url.searchParams.set("live", "1");
  return `${url.pathname}${url.search}${url.hash}`;
}

// Whether the stream reaches this device and whether its pictures are decoded, from the player's own connection.
async function connectionOf(player) {
  const peer = player?._peerConnection;
  if (!peer) return player ? "none" : undefined;
  const found = { ice: peer.iceConnectionState, state: peer.connectionState };
  const stats = await peer.getStats?.();
  stats?.forEach((one) => {
    if (one.type !== "inbound-rtp" || one.kind !== "video") return;
    Object.assign(found, { bytes: one.bytesReceived, received: one.framesReceived, decoded: one.framesDecoded, lost: one.packetsLost });
  });
  return found;
}

/** What a live view saw, for the log: `reason` is "stalled" or "reset". */
export async function liveReport({ reason, entityId, videos, player, error, shown, seconds }) {
  const waited = new Promise((resolve) => setTimeout(() => resolve("timeout"), REPORT_WAIT_MS));
  const rtc = await Promise.race([connectionOf(player).catch(() => "failed"), waited]);
  return {
    live_view: reason,
    camera: entityId,
    seconds,
    shown,
    rtc,
    error,
    videos: videos.map((video) => ({
      ready: video.readyState,
      size: `${video.videoWidth}x${video.videoHeight}`,
      frames: pictureCount([video]),
      paused: video.paused,
    })),
    played: { ...played },
    since_load_s: Math.round(performance.now() / 1000),
    agent: navigator.userAgent,
  };
}

export function sendReport(hass, report) {
  console.warn("Home Dashboard: live view", report);
  return Promise.resolve(
    hass?.connection?.sendMessagePromise?.({ type: "home_dashboard/layout/report", report: JSON.stringify(report).slice(0, 2000) }),
  ).catch(() => {});
}
