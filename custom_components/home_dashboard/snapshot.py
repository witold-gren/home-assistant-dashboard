"""Pictures taken in a camera window, kept with the camera's recordings.

`POST /api/home_dashboard/snapshot?entity_id=<camera>` keeps a picture in the media folder of Home
Assistant, at ``snapshots/<camera>/<YYYY-MM-DD>/<HHMMSS>.jpg``, where the window of recordings lists
it beside the clips:

- with a JPEG as the body, that picture: a frame of the live view, taken in the browser;
- with a JPEG and ``&at=<unix seconds>``, a frame of a recording: kept under the day and the time of that
  frame, so it stands among the clips beside the recording it comes from, not at the moment it was taken;
- without a body, a picture the camera takes now. A camera that sleeps on a battery (eufy) has a
  button to take a screenshot and an image of its last screen on the same device: the button is
  pressed and the next picture of that image is kept (it takes some seconds to wake). Any other
  camera gives its picture at once.

Anyone signed in may take one; the answer names the picture in the media folder.
"""

from __future__ import annotations

import asyncio
from http import HTTPStatus
import logging
from pathlib import Path

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.http import KEY_HASS
from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

URL = f"/api/{DOMAIN}/snapshot"
FOLDER = "snapshots"
JPEG_START = b"\xff\xd8"
MAX_BYTES = 15 * 1024 * 1024
# A frame of a recording is from the past: from 2000 on, and not later than a minute from now (clocks differ).
EARLIEST_FRAME = 946_684_800
FRAME_AHEAD_S = 60
# A camera on a battery wakes, connects and sends its picture: some seconds, more on a poor link.
WAKE_TIMEOUT = 45
IMAGE_TIMEOUT = 15
SCREENSHOT_BUTTON = "_take_screenshot"
LAST_SCREEN_IMAGE = "_last_screen"
DATA_VIEW = f"{DOMAIN}_snapshot_view"


class SnapshotError(HomeAssistantError):
    """A picture that could not be taken or kept; `status` is the HTTP answer."""

    def __init__(self, message: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST) -> None:
        super().__init__(message)
        self.status = status


def media_root(hass: HomeAssistant) -> tuple[str, Path]:
    """The media folder for pictures and its key in media_dirs (`media` first, else the first)."""
    dirs = hass.config.media_dirs or {}
    if not dirs:
        raise SnapshotError("Home Assistant has no media folder", HTTPStatus.INTERNAL_SERVER_ERROR)
    key = "media" if "media" in dirs else "local" if "local" in dirs else next(iter(dirs))
    return key, Path(dirs[key])


def camera_folder(entity_id: str) -> str:
    """The folder of a camera's pictures: its entity id without the domain (`camera.a` → `a`)."""
    return entity_id.split(".", 1)[1]


def keep_picture(root: Path, camera: str, data: bytes, now) -> tuple[str, str]:
    """Writes the picture; gives its path under the media folder and its file name. Runs in the executor."""
    day = now.strftime("%Y-%m-%d")
    folder = root / FOLDER / camera / day
    folder.mkdir(parents=True, exist_ok=True)
    base = now.strftime("%H%M%S")
    name = f"{base}.jpg"
    number = 2
    # Two pictures in the same second keep both.
    while (folder / name).exists():
        name = f"{base}-{number}.jpg"
        number += 1
    (folder / name).write_bytes(data)
    return f"{FOLDER}/{camera}/{day}/{name}", name


def frame_time(value: str | None, now):
    """The moment of a recording's frame (`at`, unix seconds) in the local time zone; None without one."""
    if value in (None, ""):
        return None
    try:
        seconds = float(value)
    except ValueError as err:
        raise SnapshotError("`at` is not a time") from err
    if not EARLIEST_FRAME <= seconds <= now.timestamp() + FRAME_AHEAD_S:
        raise SnapshotError("`at` is not a moment of a recording")
    return dt_util.as_local(dt_util.utc_from_timestamp(seconds))


def _device_entity(hass: HomeAssistant, entity_id: str, domain: str, ending: str) -> str | None:
    """An entity of the camera's device, of this domain, ending so (a screenshot button, a last screen)."""
    registry = er.async_get(hass)
    entry = registry.async_get(entity_id)
    if entry is None or entry.device_id is None:
        return None
    for other in er.async_entries_for_device(registry, entry.device_id):
        if other.domain == domain and other.entity_id.endswith(ending) and not other.disabled:
            return other.entity_id
    return None


async def _next_picture(hass: HomeAssistant, button: str, image_entity: str) -> bytes:
    """Presses the screenshot button and waits for the image to change, then gives its picture."""
    from homeassistant.components import image

    changed = asyncio.Event()

    @callback
    def _changed(event: Event) -> None:
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        if (
            new is not None
            and new.state not in ("unavailable", "unknown")
            and (old is None or new.state != old.state)
        ):
            changed.set()

    remove = async_track_state_change_event(hass, [image_entity], _changed)
    try:
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        async with asyncio.timeout(WAKE_TIMEOUT):
            await changed.wait()
    except TimeoutError as err:
        raise SnapshotError("The camera did not send a picture in time", HTTPStatus.GATEWAY_TIMEOUT) from err
    finally:
        remove()
    picture = await image.async_get_image(hass, image_entity, timeout=IMAGE_TIMEOUT)
    return picture.content


async def take_picture(hass: HomeAssistant, entity_id: str) -> bytes:
    """A picture the camera takes now: by its screenshot button when it sleeps, else its own."""
    button = _device_entity(hass, entity_id, "button", SCREENSHOT_BUTTON)
    image_entity = _device_entity(hass, entity_id, "image", LAST_SCREEN_IMAGE)
    if button and image_entity:
        return await _next_picture(hass, button, image_entity)
    if entity_id.startswith("image."):
        from homeassistant.components import image

        return (await image.async_get_image(hass, entity_id, timeout=IMAGE_TIMEOUT)).content
    from homeassistant.components import camera

    return (await camera.async_get_image(hass, entity_id, timeout=IMAGE_TIMEOUT)).content


async def read_body(request: web.Request) -> bytes:
    """The whole body, up to one byte past MAX_BYTES.

    `StreamReader.read(n)` hands back only what has arrived so far, so one call kept just the first part of a
    big frame (a 4K picture cut at ~80 kB, the rest of it grey).
    """
    body = bytearray()
    while len(body) <= MAX_BYTES:
        chunk = await request.content.read(MAX_BYTES + 1 - len(body))
        if not chunk:
            break
        body += chunk
    return bytes(body)


class SnapshotView(HomeAssistantView):
    """Keeps a picture of a camera with its recordings."""

    url = URL
    name = f"api:{DOMAIN}:snapshot"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        entity_id = request.query.get("entity_id", "")
        try:
            if entity_id.split(".", 1)[0] not in ("camera", "image") or hass.states.get(entity_id) is None:
                raise SnapshotError(f"Unknown camera: {entity_id}", HTTPStatus.NOT_FOUND)
            # A frame of a recording carries its own moment; checked before the body is read.
            at = frame_time(request.query.get("at"), dt_util.now())
            body = await read_body(request)
            if len(body) > MAX_BYTES:
                raise SnapshotError("The picture is too big", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            if body and not body.startswith(JPEG_START):
                raise SnapshotError("The picture is not a JPEG")
            if at is not None and not body:
                raise SnapshotError("A frame of a recording comes as a JPEG")
            try:
                data = body or await take_picture(hass, entity_id)
            except SnapshotError:
                raise
            except HomeAssistantError as err:
                raise SnapshotError(f"The camera gave no picture: {err}", HTTPStatus.BAD_GATEWAY) from err
            if not data:
                raise SnapshotError("The camera gave no picture", HTTPStatus.BAD_GATEWAY)
            key, root = media_root(hass)
            now = at or dt_util.now()
            path, name = await hass.async_add_executor_job(
                keep_picture, root, camera_folder(entity_id), data, now
            )
        except SnapshotError as err:
            _LOGGER.warning("Picture of %s not kept: %s", entity_id, err)
            return self.json({"error": str(err)}, status_code=err.status)
        return self.json(
            {
                "media_content_id": f"media-source://media_source/{key}/{path}",
                "name": name,
                "time": now.isoformat(),
                "taken": "recording" if at else "frame" if body else "camera",
            }
        )


def async_setup_snapshot(hass: HomeAssistant) -> None:
    """Registers the view once; Home Assistant cannot take a view back, so a reload keeps it."""
    if hass.data.get(DATA_VIEW):
        return
    hass.http.register_view(SnapshotView())
    hass.data[DATA_VIEW] = True
