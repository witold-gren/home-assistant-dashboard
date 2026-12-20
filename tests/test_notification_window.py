"""A tap on a notification opens its text in the dashboard: the notify service of mobile_app gives a plain
notification the address of its text, which is kept 7 days, and the dashboard reads it by its key."""

from __future__ import annotations

from datetime import timedelta
import logging
from pathlib import Path
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import homeassistant
from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE, EVENT_SERVICE_REGISTERED
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_dashboard import notification_window as window
from custom_components.home_dashboard.const import CONF_NOTIFICATION_WINDOW, DOMAIN


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom_components in tests."""


class FakeNotify:
    """Stands in for MobileAppNotificationService: what it was asked to send."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def async_send_message(self, message: str = "", **kwargs: Any) -> None:
        self.sent.append({"message": message, **kwargs})


@pytest.fixture
def notify(hass: HomeAssistant) -> FakeNotify:
    service = FakeNotify()
    hass.data["mobile_app"] = {"notify": service}
    return service


async def setup(hass: HomeAssistant, **options) -> MockConfigEntry:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "frontend", {})
    entry = MockConfigEntry(domain=DOMAIN, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def send(hass: HomeAssistant, message: str = "Pralka skończyła", **kwargs) -> None:
    # As the legacy notify service calls it: everything by keyword.
    await hass.data["mobile_app"]["notify"].async_send_message(message=message, **kwargs)


def key_of(sent: dict[str, Any]) -> str:
    return sent["data"]["url"].split("notification=")[1]


async def test_a_plain_notification_gets_the_address_of_its_text(
    hass: HomeAssistant, notify: FakeNotify
) -> None:
    await setup(hass)
    await send(hass, title="Dom", data=None, target=["abc"])
    (sent,) = notify.sent
    assert sent["data"]["url"].startswith("/home-dashboard/home?notification=")
    assert sent["data"]["clickAction"] == sent["data"]["url"]
    assert sent["target"] == ["abc"]
    assert sent["message"] == "Pralka skończyła"
    assert hass.data[window.DATA_NOTIFICATIONS].get(key_of(sent))["title"] == "Dom"


async def test_its_other_options_and_picture_stay(hass: HomeAssistant, notify: FakeNotify) -> None:
    await setup(hass)
    data = {
        "group": "dom",
        "tag": "pralka",
        "push": {"sound": "default"},
        "image": "/api/camera_proxy/camera.x",
    }
    await send(hass, data=data)
    (sent,) = notify.sent
    assert {key: sent["data"][key] for key in data} == data
    assert hass.data[window.DATA_NOTIFICATIONS].get(key_of(sent))["image"] == "/api/camera_proxy/camera.x"
    # The automation's own data is not changed in place
    assert "url" not in data


@pytest.mark.parametrize(
    ("message", "data"),
    [
        ("Alarm", {"actions": [{"action": "OFF", "title": "Wyłącz"}]}),
        ("Kamera", {"url": "/home-dashboard/home?camera=camera.x"}),
        ("Kamera", {"clickAction": "/lovelace/0"}),
        ("clear_notification", {"tag": "x"}),
        ("request_location_update", None),
        ("command_dnd", {"command": "off"}),
        ("TTS", {"tts_text": "hej"}),
        ("   ", None),
        ("Lista", "not a mapping"),
    ],
)
async def test_one_with_a_tap_of_its_own_or_a_command_is_not_changed(
    hass: HomeAssistant, notify: FakeNotify, message: str, data: Any
) -> None:
    await setup(hass)
    await send(hass, message, data=data)
    assert notify.sent == [{"message": message, "data": data}]
    assert hass.data[window.DATA_NOTIFICATIONS].items == {}


async def test_a_fault_while_keeping_the_text_still_sends_it(
    hass: HomeAssistant, notify: FakeNotify, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    await setup(hass)

    def broken(*_args, **_kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(hass.data[window.DATA_NOTIFICATIONS], "add", broken)
    await send(hass, data={"group": "dom"})
    assert notify.sent == [{"message": "Pralka skończyła", "data": {"group": "dom"}}]
    assert "could not be given the address" in caplog.text


async def test_a_service_made_again_is_wrapped_again_and_only_once(
    hass: HomeAssistant, notify: FakeNotify
) -> None:
    await setup(hass)
    hass.bus.async_fire(EVENT_SERVICE_REGISTERED, {"domain": "notify", "service": "mobile_app_x"})
    await hass.async_block_till_done()
    await send(hass)
    assert len(notify.sent) == 1
    # mobile_app reloaded: a new object
    again = FakeNotify()
    hass.data["mobile_app"]["notify"] = again
    hass.bus.async_fire(EVENT_SERVICE_REGISTERED, {"domain": "notify", "service": "mobile_app_x"})
    await hass.async_block_till_done()
    await send(hass)
    assert "url" in again.sent[0]["data"]


async def test_without_mobile_app_nothing_breaks_and_it_comes_later(hass: HomeAssistant) -> None:
    await setup(hass)
    later = FakeNotify()
    hass.data["mobile_app"] = {"notify": later}
    hass.bus.async_fire(EVENT_SERVICE_REGISTERED, {"domain": "notify", "service": "mobile_app_y"})
    await hass.async_block_till_done()
    await send(hass)
    assert "url" in later.sent[0]["data"]


async def test_a_mobile_app_notify_without_the_object_is_warned_about_once(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    hass.services.async_register("notify", "mobile_app_phone", lambda call: None)
    with caplog.at_level(logging.WARNING):
        await setup(hass)
    assert caplog.text.count("notify service of mobile_app was not found") == 1


async def test_turned_off_in_the_options_it_goes_out_as_it_was(
    hass: HomeAssistant, notify: FakeNotify
) -> None:
    entry = await setup(hass)
    hass.config_entries.async_update_entry(entry, options={CONF_NOTIFICATION_WINDOW: False})
    await hass.async_block_till_done()
    await send(hass, data=None)
    assert notify.sent == [{"message": "Pralka skończyła", "data": None}]
    hass.config_entries.async_update_entry(entry, options={CONF_NOTIFICATION_WINDOW: True})
    await hass.async_block_till_done()
    await send(hass, data=None)
    assert "url" in notify.sent[1]["data"]


async def test_unloaded_the_service_is_as_before(hass: HomeAssistant, notify: FakeNotify) -> None:
    entry = await setup(hass)
    assert "async_send_message" in vars(notify)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "async_send_message" not in vars(notify)


async def test_the_dashboard_reads_the_text_and_an_old_one_is_gone(
    hass: HomeAssistant, notify: FakeNotify, hass_ws_client, freezer: FrozenDateTimeFactory
) -> None:
    await setup(hass)
    await send(hass, "**Pralka** skończyła", title="Dom")
    key = key_of(notify.sent[0])
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/notification/get", "key": key})
    answer = (await client.receive_json())["result"]
    assert (answer["title"], answer["message"], answer["image"]) == ("Dom", "**Pralka** skończyła", None)
    assert answer["time"]
    await client.send_json({"id": 2, "type": f"{DOMAIN}/notification/get", "key": "nope"})
    assert (await client.receive_json())["result"] == {"expired": True}
    freezer.tick(timedelta(days=7, minutes=1))
    await client.send_json({"id": 3, "type": f"{DOMAIN}/notification/get", "key": key})
    assert (await client.receive_json())["result"] == {"expired": True}


async def test_the_texts_last_over_a_restart_and_the_oldest_go_above_the_limit(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hass_storage: dict
) -> None:
    texts = window.NotificationTexts(hass)
    await texts.async_load()
    first = texts.add("A", "pierwsze", None)
    for index in range(window.LIMIT):
        freezer.tick(timedelta(seconds=1))
        texts.add("B", f"{index}", None)
    assert len(texts.items) == window.LIMIT
    assert texts.get(first) is None
    texts.remember_dashboard("panel-domu")
    # What waits to be written goes to the disk when Home Assistant stops.
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()
    assert len(hass_storage[window.STORAGE_KEY]["data"]["items"]) == window.LIMIT
    again = window.NotificationTexts(hass)
    await again.async_load()
    assert len(again.items) == window.LIMIT
    assert again.address("k") == "/panel-domu/home?notification=k"


async def test_the_dashboard_opened_last_is_the_one_a_tap_opens(
    hass: HomeAssistant, notify: FakeNotify, hass_ws_client
) -> None:
    await setup(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/variants/mine", "url_path": "dom"})
    assert (await client.receive_json())["success"]
    await send(hass)
    assert notify.sent[0]["data"]["url"].startswith("/dom/home?notification=")


def test_home_assistant_still_sends_through_the_method_wrapped() -> None:
    """Fails when Home Assistant changes the object this feature wraps (read, not imported: mobile_app needs
    libraries of cameras the tests do not have)."""
    components = Path(homeassistant.__file__).parent / "components"
    mobile_app = (components / "mobile_app" / "notify.py").read_text("utf-8")
    assert "hass.data[DOMAIN][DATA_NOTIFY] = MobileAppNotificationService()" in mobile_app
    assert 'async def async_send_message(self, message: str = "", **kwargs: Any)' in mobile_app
    assert 'DATA_NOTIFY = "notify"' in (components / "mobile_app" / "const.py").read_text("utf-8")
    assert "await self.async_send_message(**kwargs)" in (components / "notify" / "legacy.py").read_text(
        "utf-8"
    )
