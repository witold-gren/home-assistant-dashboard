"""Pictures of a camera window kept with the recordings: a frame sent by the browser, or one the
camera takes now (a sleeping eufy camera through its screenshot button and its last screen)."""

from __future__ import annotations

from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_dashboard import snapshot
from custom_components.home_dashboard.const import DOMAIN

FRAME = b"\xff\xd8\xff\xe0frame"
SCREEN = b"\xff\xd8\xff\xe0screen"
URL = "/api/home_dashboard/snapshot"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom_components in tests."""


@pytest.fixture
async def media(hass: HomeAssistant, tmp_path: Path) -> Path:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "frontend", {})
    hass.config.media_dirs = {"media": str(tmp_path)}
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return tmp_path


def sleeping_camera(hass: HomeAssistant) -> None:
    """A camera on a battery: its screenshot button and its image of the last screen on one device."""
    source = MockConfigEntry(domain="eufy_sdk")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("eufy_sdk", "T1")}
    )
    registry = er.async_get(hass)
    for domain, object_id in (
        ("camera", "garden_back"),
        ("button", "garden_back_take_screenshot"),
        ("image", "garden_back_last_screen"),
    ):
        registry.async_get_or_create(
            domain,
            "eufy_sdk",
            object_id,
            suggested_object_id=object_id,
            device_id=device.id,
            config_entry=source,
        )
    hass.states.async_set("camera.garden_back", "idle")
    hass.states.async_set("image.garden_back_last_screen", "2026-12-01T09:00:00+00:00")


def kept(media: Path) -> list[str]:
    return sorted(str(path.relative_to(media)) for path in media.rglob("*.jpg"))


async def test_a_frame_of_the_live_view_is_kept_by_the_day(
    hass: HomeAssistant, media: Path, hass_client
) -> None:
    hass.states.async_set("camera.garden_pole", "streaming")
    client = await hass_client()
    response = await client.post(f"{URL}?entity_id=camera.garden_pole", data=FRAME)
    assert response.status == 200
    answer = await response.json()
    (path,) = kept(media)
    assert path.startswith("snapshots/garden_pole/") and path.endswith(".jpg")
    assert (media / path).read_bytes() == FRAME
    assert answer["media_content_id"] == f"media-source://media_source/media/{path}"
    assert answer["taken"] == "frame"


async def test_a_big_frame_sent_in_parts_is_kept_whole(hass: HomeAssistant, media: Path, hass_client) -> None:
    """A 4K frame arrives in many parts; the whole of it is kept, not only what came first."""
    hass.states.async_set("camera.garden_pole", "streaming")
    big = FRAME + bytes(range(256)) * 4000 + b"\xff\xd9"

    async def parts():
        for start in range(0, len(big), 16 * 1024):
            yield big[start : start + 16 * 1024]

    client = await hass_client()
    response = await client.post(f"{URL}?entity_id=camera.garden_pole", data=parts())
    assert response.status == 200
    (path,) = kept(media)
    assert (media / path).read_bytes() == big


async def test_two_in_one_second_keep_both(hass: HomeAssistant, media: Path, hass_client) -> None:
    hass.states.async_set("camera.a", "idle")
    client = await hass_client()
    with patch.object(
        snapshot.dt_util, "now", return_value=snapshot.dt_util.parse_datetime("2026-12-01T10:24:37+01:00")
    ):
        for _ in range(2):
            assert (await client.post(f"{URL}?entity_id=camera.a", data=FRAME)).status == 200
    assert kept(media) == ["snapshots/a/2026-12-01/102437-2.jpg", "snapshots/a/2026-12-01/102437.jpg"]


async def test_a_sleeping_camera_is_woken_through_its_screenshot_button(
    hass: HomeAssistant, media: Path, hass_client
) -> None:
    sleeping_camera(hass)
    pressed: list[str] = []

    async def press(call: ServiceCall) -> None:
        pressed.append(call.data["entity_id"])
        # Some seconds later the camera's last screen changes.
        hass.loop.call_later(
            0.05, hass.states.async_set, "image.garden_back_last_screen", "2026-12-01T09:01:00+00:00"
        )

    hass.services.async_register("button", "press", press)

    async def picture(hass_, entity_id, timeout=10):
        assert entity_id == "image.garden_back_last_screen"
        return SimpleNamespace(content=SCREEN)

    client = await hass_client()
    with patch("homeassistant.components.image.async_get_image", picture):
        response = await client.post(f"{URL}?entity_id=camera.garden_back")
    assert response.status == 200, await response.text()
    assert pressed in (["button.garden_back_take_screenshot"], [["button.garden_back_take_screenshot"]])
    (path,) = kept(media)
    assert (media / path).read_bytes() == SCREEN
    assert (await response.json())["taken"] == "camera"


async def test_a_camera_that_never_wakes_says_so(hass: HomeAssistant, media: Path, hass_client) -> None:
    sleeping_camera(hass)
    hass.services.async_register("button", "press", lambda call: None)
    client = await hass_client()
    with patch.object(snapshot, "WAKE_TIMEOUT", 0.05):
        response = await client.post(f"{URL}?entity_id=camera.garden_back")
    assert response.status == 504
    assert "in time" in (await response.json())["error"]
    assert kept(media) == []


async def test_any_other_camera_gives_its_own_picture(hass: HomeAssistant, media: Path, hass_client) -> None:
    hass.states.async_set("camera.garage", "idle")

    async def picture(hass_, entity_id, timeout=10):
        assert entity_id == "camera.garage"
        return SimpleNamespace(content=SCREEN)

    client = await hass_client()
    with patch.dict(
        sys.modules, {"homeassistant.components.camera": SimpleNamespace(async_get_image=picture)}
    ):
        response = await client.post(f"{URL}?entity_id=camera.garage")
    assert response.status == 200
    (path,) = kept(media)
    assert path.startswith("snapshots/garage/")


async def test_what_is_refused(hass: HomeAssistant, media: Path, hass_client) -> None:
    hass.states.async_set("camera.a", "idle")
    client = await hass_client()
    assert (await client.post(f"{URL}?entity_id=camera.missing", data=FRAME)).status == 404
    assert (await client.post(f"{URL}?entity_id=light.a", data=FRAME)).status == 404
    assert (await client.post(f"{URL}?entity_id=camera.a", data=b"GIF89a")).status == 400
    assert kept(media) == []


async def test_only_someone_signed_in(hass: HomeAssistant, media: Path, hass_client_no_auth) -> None:
    hass.states.async_set("camera.a", "idle")
    client = await hass_client_no_auth()
    assert (await client.post(f"{URL}?entity_id=camera.a", data=FRAME)).status == 401


# A frame of a recording -----------------------------------------------------------------------------


async def test_a_frame_of_a_recording_is_kept_at_the_time_of_that_frame(
    hass: HomeAssistant, media: Path, hass_client
) -> None:
    """Taken on Sunday from a recording of Thursday: it stands among Thursday's clips, at its second."""
    await hass.config.async_update(time_zone="Europe/Warsaw")
    hass.states.async_set("camera.iwiny_slup", "idle")
    frame_at = snapshot.dt_util.parse_datetime("2026-12-03T12:39:50.6+01:00").timestamp()
    client = await hass_client()
    with patch.object(
        snapshot.dt_util, "now", return_value=snapshot.dt_util.parse_datetime("2026-12-06T10:00:00+01:00")
    ):
        response = await client.post(f"{URL}?entity_id=camera.iwiny_slup&at={frame_at}", data=FRAME)
    assert response.status == 200, await response.text()
    assert kept(media) == ["snapshots/iwiny_slup/2026-12-03/123950.jpg"]
    answer = await response.json()
    assert answer["taken"] == "recording"
    assert answer["time"].startswith("2026-12-03T12:39:50")


@pytest.mark.parametrize("at", ["soon", "100", "9999999999"])
async def test_a_frame_time_that_is_no_moment_of_a_recording_is_refused(
    hass: HomeAssistant, media: Path, hass_client, at: str
) -> None:
    hass.states.async_set("camera.a", "idle")
    client = await hass_client()
    response = await client.post(f"{URL}?entity_id=camera.a&at={at}", data=FRAME)
    assert response.status == 400
    assert kept(media) == []


async def test_a_frame_of_a_recording_needs_the_frame(hass: HomeAssistant, media: Path, hass_client) -> None:
    """With `at` and no body the camera is not woken for a picture of now, kept as a moment of the past."""
    hass.states.async_set("camera.a", "idle")
    client = await hass_client()
    frame_at = snapshot.dt_util.now().timestamp() - 3600
    response = await client.post(f"{URL}?entity_id=camera.a&at={frame_at}")
    assert response.status == 400
    assert kept(media) == []
