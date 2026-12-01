// What each person arranges for themselves. It lives in the user's data on the server, so it follows
// them to every device, and needs no administrator: children can arrange their own page too.

const KEY = "home_dashboard";
export const PREFS_EVENT = "home-dashboard-prefs";

let prefs = {};
let loaded = false;

export const personalPrefs = () => prefs;

function publish(value) {
  prefs = value ?? {};
  window.dispatchEvent(new CustomEvent(PREFS_EVENT));
}

export async function loadPrefs(hass) {
  if (loaded) return;
  loaded = true;
  try {
    const answer = await hass.callWS({ type: "frontend/get_user_data", key: KEY });
    if (answer?.value) publish(answer.value);
  } catch {
    // An older server simply keeps the shared order.
  }
  follow(hass);
}

// A change made elsewhere comes in at once: another device of the same person, or a layout an administrator
// restored from a daily copy (the editor). Without it this page would keep the old layout and save it back over
// the restored one at its next change.
function follow(hass) {
  try {
    hass.connection
      ?.subscribeMessage?.(
        (event) => {
          if (event && typeof event === "object" && "value" in event) publish(event.value);
        },
        { type: "frontend/subscribe_user_data", key: KEY },
      )
      ?.catch?.(() => {});
  } catch {
    // A server without it: the layout is read once, as before.
  }
}

export function savePrefs(hass, value) {
  publish(value);
  return hass.callWS({ type: "frontend/set_user_data", key: KEY, value });
}
