"""Small pictures of recordings and of pictures in the media folder, made once by Home Assistant.

`GET /api/home_dashboard/clip_thumbnail?id=<media-source id>` answers a JPEG 320 px wide: a frame one second
into a recording (its first frame when it is shorter), or a picture made smaller. It is made with ffmpeg the
first time it is asked for and kept under ``.cache/home_dashboard/clip_thumbs`` of the configuration folder,
so every phone, tablet and computer gets it at once afterwards; before, every device took its own frame in the
browser, which read the start of each recording over the network, two at a time.

The kept picture is named after the file's path, size and time of change: a file written again gets a new one.
Only files inside a media folder of Home Assistant are read. Anyone signed in may ask, as anyone may watch.
"""

from __future__ import annotations

import asyncio
from hashlib import sha256
from http import HTTPStatus
import logging
from pathlib import Path

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.http import KEY_HASS

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

URL = f"/api/{DOMAIN}/clip_thumbnail"
DATA_VIEW = f"{DOMAIN}_clip_thumbs_view"
DATA_STATE = f"{DOMAIN}_clip_thumbs"
MEDIA_PREFIX = "media-source://media_source/"
VIDEOS = {".mp4", ".mov", ".mkv", ".m4v"}
PICTURES = {".jpg", ".jpeg", ".png"}
WIDTH = 320
QUALITY = 5  # ffmpeg's -q:v for JPEG: 2 best, 31 worst
FRAME_AT_S = 1
FFMPEG_TIMEOUT = 20
# Pictures made at the same time: a list of a few hundred recordings must not take every core.
AT_ONCE = 2
# Kept for a year in the browser too: a changed file has a new name of its picture anyway.
CACHE_CONTROL = "private, max-age=31536000, immutable"


class ThumbnailError(Exception):
    """A picture that could not be made; `status` is the HTTP answer."""

    def __init__(self, message: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST) -> None:
        super().__init__(message)
        self.status = status


def media_file(media_dirs: dict[str, str], media_id: str) -> Path:
    """The file of a media-source id of the media folder, only when it lies inside that folder."""
    if not media_id.startswith(MEDIA_PREFIX):
        raise ThumbnailError("Not a file of the media folder", HTTPStatus.NOT_FOUND)
    key, _, relative = media_id[len(MEDIA_PREFIX) :].partition("/")
    if key not in media_dirs or not relative:
        raise ThumbnailError("Not a file of the media folder", HTTPStatus.NOT_FOUND)
    root = Path(media_dirs[key]).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ThumbnailError("Not a file of the media folder", HTTPStatus.NOT_FOUND)
    if path.suffix.lower() not in VIDEOS | PICTURES:
        raise ThumbnailError("Neither a recording nor a picture")
    return path


def kept_name(path: Path) -> str | None:
    """The name of the kept picture of `path`: its path, size and time of change; None when it is gone."""
    try:
        stat = path.stat()
    except OSError:
        return None
    if not path.is_file():
        return None
    return sha256(f"{path}|{stat.st_size}|{stat.st_mtime_ns}".encode()).hexdigest() + ".jpg"


def read_kept(folder: Path, name: str) -> bytes | None:
    """A picture made before, or None. Runs in the executor."""
    try:
        return (folder / name).read_bytes() or None
    except OSError:
        return None


def keep(folder: Path, name: str, picture: bytes) -> None:
    """Keeps a picture, written whole before it takes its name. Runs in the executor."""
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / f"{name}.part"
    part.write_bytes(picture)
    part.replace(folder / name)


def ffmpeg_args(binary: str, path: Path, at: float | None) -> list[str]:
    """ffmpeg reading one frame of `path` (at `at` seconds of a recording) as a JPEG to its output."""
    seek = ["-ss", str(at)] if at else []
    return [
        binary,
        "-hide_banner",
        "-loglevel",
        "error",
        *seek,
        "-i",
        str(path),
        "-frames:v",
        "1",
        "-vf",
        f"scale={WIDTH}:-2",
        "-q:v",
        str(QUALITY),
        "-f",
        "image2",
        "-c:v",
        "mjpeg",
        "pipe:1",
    ]


async def run_ffmpeg(args: list[str]) -> bytes:
    """The JPEG ffmpeg writes, or b"" when it gives none in time."""
    process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        async with asyncio.timeout(FFMPEG_TIMEOUT):
            out, err = await process.communicate()
    except TimeoutError:
        process.kill()
        await process.wait()
        return b""
    if process.returncode != 0 and err:
        _LOGGER.debug("ffmpeg: %s", err.decode(errors="replace").strip())
    return out if out.startswith(b"\xff\xd8") else b""


def ffmpeg_binary(hass: HomeAssistant) -> str:
    """Home Assistant's own ffmpeg when its integration is set up, else the one on the path."""
    try:
        from homeassistant.components.ffmpeg import get_ffmpeg_manager

        return get_ffmpeg_manager(hass).binary
    except Exception:
        return "ffmpeg"


async def make_picture(binary: str, path: Path, run=run_ffmpeg) -> bytes:
    """A small picture of a recording (a second in, else its first frame) or of a picture."""
    if path.suffix.lower() in PICTURES:
        return await run(ffmpeg_args(binary, path, None))
    # A recording shorter than a second has nothing a second in.
    return await run(ffmpeg_args(binary, path, FRAME_AT_S)) or await run(ffmpeg_args(binary, path, None))


class Thumbnails:
    """Made pictures: one ffmpeg per file at a time, a few at once, each kept on the disk."""

    def __init__(self, hass: HomeAssistant, folder: Path, run=run_ffmpeg) -> None:
        self.hass = hass
        self.folder = folder
        self._run = run
        self._limit = asyncio.Semaphore(AT_ONCE)
        self._making: dict[str, asyncio.Future[bytes]] = {}

    async def picture(self, media_id: str) -> bytes:
        """The picture of `media_id`: kept before, else made now (once even when asked twice meanwhile)."""
        path = media_file(self.hass.config.media_dirs or {}, media_id)
        name = await self.hass.async_add_executor_job(kept_name, path)
        if name is None:
            raise ThumbnailError("No such file", HTTPStatus.NOT_FOUND)
        kept = await self.hass.async_add_executor_job(read_kept, self.folder, name)
        if kept:
            return kept
        if name in self._making:
            return await asyncio.shield(self._making[name])
        future: asyncio.Future[bytes] = self.hass.loop.create_future()
        self._making[name] = future
        try:
            async with self._limit:
                picture = await make_picture(ffmpeg_binary(self.hass), path, self._run)
            if not picture:
                raise ThumbnailError("No picture could be made", HTTPStatus.UNPROCESSABLE_ENTITY)
            await self.hass.async_add_executor_job(keep, self.folder, name, picture)
            future.set_result(picture)
        except Exception as err:
            future.set_exception(err)
            # Nobody else may be waiting: the exception is not left unread.
            future.exception()
            raise
        finally:
            del self._making[name]
        return picture


def cache_folder(hass: HomeAssistant) -> Path:
    """`.cache/home_dashboard/clip_thumbs` of the configuration folder."""
    return Path(hass.config.path(".cache", DOMAIN, "clip_thumbs"))


class ClipThumbnailView(HomeAssistantView):
    """A small picture of a recording or of a picture of the media folder."""

    url = URL
    name = f"api:{DOMAIN}:clip_thumbnail"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        thumbnails: Thumbnails = hass.data[DATA_STATE]
        media_id = request.query.get("id", "")
        try:
            picture = await thumbnails.picture(media_id)
        except ThumbnailError as err:
            return self.json({"error": str(err)}, status_code=err.status)
        return web.Response(body=picture, content_type="image/jpeg", headers={"Cache-Control": CACHE_CONTROL})


def async_setup_clip_thumbs(hass: HomeAssistant) -> None:
    """Registers the view once; Home Assistant cannot take a view back, so a reload keeps it."""
    hass.data.setdefault(DATA_STATE, Thumbnails(hass, cache_folder(hass)))
    if hass.data.get(DATA_VIEW):
        return
    hass.http.register_view(ClipThumbnailView())
    hass.data[DATA_VIEW] = True
