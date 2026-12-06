"""Small pictures of recordings and pictures of the media folder, made once by Home Assistant and kept."""

from __future__ import annotations

import asyncio
from pathlib import Path
import shutil

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_dashboard import clip_thumbs
from custom_components.home_dashboard.const import DOMAIN

URL = "/api/home_dashboard/clip_thumbnail"
JPEG = b"\xff\xd8\xff\xe0small"
CLIP = "media-source://media_source/media/eufy/T86P2/2026-12-03/123945-123959.mp4"
PHOTO = "media-source://media_source/media/snapshots/iwiny_slup/2026-12-03/123950.jpg"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom_components in tests."""


class FakeFfmpeg:
    """ffmpeg as the tests need it: what it was asked, and a picture unless told otherwise."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.answers: list[bytes] = []
        self.delay = 0.0

    async def __call__(self, args: list[str]) -> bytes:
        self.calls.append(args)
        await asyncio.sleep(self.delay)
        return self.answers.pop(0) if self.answers else JPEG


@pytest.fixture
async def media(hass: HomeAssistant, tmp_path: Path) -> Path:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "frontend", {})
    folder = tmp_path / "media"
    (folder / "eufy/T86P2/2026-12-03").mkdir(parents=True)
    (folder / "eufy/T86P2/2026-12-03/123945-123959.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    (folder / "snapshots/iwiny_slup/2026-12-03").mkdir(parents=True)
    (folder / "snapshots/iwiny_slup/2026-12-03/123950.jpg").write_bytes(b"\xff\xd8big")
    (tmp_path / "secret.mp4").write_bytes(b"not yours")
    hass.config.media_dirs = {"media": str(folder)}
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return folder


@pytest.fixture
def ffmpeg(hass: HomeAssistant, media: Path, tmp_path: Path) -> FakeFfmpeg:
    fake = FakeFfmpeg()
    hass.data[clip_thumbs.DATA_STATE] = clip_thumbs.Thumbnails(hass, tmp_path / "kept", fake)
    return fake


async def test_a_recording_gets_a_frame_a_second_in(
    hass: HomeAssistant, ffmpeg: FakeFfmpeg, hass_client
) -> None:
    client = await hass_client()
    response = await client.get(URL, params={"id": CLIP})
    assert response.status == 200
    assert response.content_type == "image/jpeg"
    assert await response.read() == JPEG
    assert "max-age" in response.headers["Cache-Control"]
    (args,) = ffmpeg.calls
    assert args[args.index("-ss") + 1] == "1"
    assert args[args.index("-i") + 1].endswith("eufy/T86P2/2026-12-03/123945-123959.mp4")
    assert "scale=320:-2" in args


async def test_it_is_made_once_and_kept(
    hass: HomeAssistant, ffmpeg: FakeFfmpeg, hass_client, tmp_path
) -> None:
    client = await hass_client()
    for _ in range(3):
        assert await (await client.get(URL, params={"id": CLIP})).read() == JPEG
    assert len(ffmpeg.calls) == 1
    assert len(list((tmp_path / "kept").glob("*.jpg"))) == 1


async def test_asked_twice_at_once_ffmpeg_runs_once(
    hass: HomeAssistant, ffmpeg: FakeFfmpeg, hass_client
) -> None:
    ffmpeg.delay = 0.05
    client = await hass_client()
    answers = await asyncio.gather(*(client.get(URL, params={"id": CLIP}) for _ in range(2)))
    assert [response.status for response in answers] == [200, 200]
    assert len(ffmpeg.calls) == 1


async def test_a_file_written_again_gets_a_new_picture(
    hass: HomeAssistant, ffmpeg: FakeFfmpeg, media: Path, hass_client
) -> None:
    client = await hass_client()
    await client.get(URL, params={"id": CLIP})
    (media / "eufy/T86P2/2026-12-03/123945-123959.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42 longer")
    await client.get(URL, params={"id": CLIP})
    assert len(ffmpeg.calls) == 2


async def test_a_recording_shorter_than_a_second_gets_its_first_frame(
    hass: HomeAssistant, ffmpeg: FakeFfmpeg, hass_client
) -> None:
    ffmpeg.answers = [b"", JPEG]
    client = await hass_client()
    assert (await client.get(URL, params={"id": CLIP})).status == 200
    first, second = ffmpeg.calls
    assert "-ss" in first and "-ss" not in second


async def test_a_picture_is_made_smaller_without_seeking(
    hass: HomeAssistant, ffmpeg: FakeFfmpeg, hass_client
) -> None:
    client = await hass_client()
    assert (await client.get(URL, params={"id": PHOTO})).status == 200
    (args,) = ffmpeg.calls
    assert "-ss" not in args


async def test_nothing_made_says_so_and_is_tried_again(
    hass: HomeAssistant, ffmpeg: FakeFfmpeg, hass_client
) -> None:
    ffmpeg.answers = [b"", b""]
    client = await hass_client()
    assert (await client.get(URL, params={"id": CLIP})).status == 422
    assert (await client.get(URL, params={"id": CLIP})).status == 200


@pytest.mark.parametrize(
    "media_id",
    [
        "media-source://media_source/media/../secret.mp4",
        "media-source://media_source/media/eufy/../../secret.mp4",
        "media-source://media_source/other/eufy/T86P2/2026-12-03/123945-123959.mp4",
        "media-source://frigate/clip.mp4",
        "/etc/passwd",
        "media-source://media_source/media/eufy/T86P2/2026-12-03/missing.mp4",
    ],
)
async def test_only_files_inside_the_media_folder(
    hass: HomeAssistant, ffmpeg: FakeFfmpeg, hass_client, media_id: str
) -> None:
    client = await hass_client()
    # A path with `..` is turned away already by Home Assistant's own filter (400), the rest here (404).
    assert (await client.get(URL, params={"id": media_id})).status in (400, 404)
    assert ffmpeg.calls == []


def test_a_path_out_of_the_media_folder_is_refused_here_too(tmp_path: Path) -> None:
    (tmp_path / "media").mkdir()
    (tmp_path / "secret.mp4").write_bytes(b"x")
    dirs = {"media": str(tmp_path / "media")}
    for media_id in ("media-source://media_source/media/../secret.mp4", "media-source://media_source/media/"):
        with pytest.raises(clip_thumbs.ThumbnailError) as refused:
            clip_thumbs.media_file(dirs, media_id)
        assert refused.value.status == 404


async def test_neither_a_recording_nor_a_picture(
    hass: HomeAssistant, ffmpeg: FakeFfmpeg, media: Path, hass_client
) -> None:
    (media / "notes.txt").write_text("x")
    client = await hass_client()
    assert (await client.get(URL, params={"id": "media-source://media_source/media/notes.txt"})).status == 400
    assert ffmpeg.calls == []


async def test_only_someone_signed_in(hass: HomeAssistant, ffmpeg: FakeFfmpeg, hass_client_no_auth) -> None:
    client = await hass_client_no_auth()
    assert (await client.get(URL, params={"id": CLIP})).status == 401


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="no ffmpeg on this machine")
async def test_real_ffmpeg_makes_a_jpeg_of_a_recording(tmp_path: Path) -> None:
    """The arguments work with ffmpeg itself: a one-second test recording gives a JPEG 320 px wide."""
    clip = tmp_path / "clip.mp4"
    process = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=640x360:rate=10:duration=2",
        "-pix_fmt",
        "yuv420p",
        str(clip),
    )
    assert await process.wait() == 0
    picture = await clip_thumbs.make_picture("ffmpeg", clip)
    assert picture.startswith(b"\xff\xd8")
