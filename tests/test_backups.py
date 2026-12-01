"""Daily copies of each person's own layout, kept 14 days, listed and restored by an administrator."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.frontend.storage import async_user_store
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockUser, async_fire_time_changed

from custom_components.home_dashboard import backups
from custom_components.home_dashboard.const import DOMAIN

KID_LAYOUT = {"backgrounds": {"home": {"light": "/local/a.jpg"}}, "hidden_rooms": ["garage", "attic"]}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom_components in tests."""


@pytest.fixture
async def setup(hass: HomeAssistant) -> backups.PrefsBackups:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "frontend", {})
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return hass.data[backups.DATA_BACKUPS]


async def person(hass: HomeAssistant, name: str, layout: dict | None) -> MockUser:
    user = MockUser(name=name).add_to_hass(hass)
    if layout is not None:
        store = await async_user_store(hass, user.id)
        await store.async_set_item(DOMAIN, layout)
    return user


async def layout_of(hass: HomeAssistant, user: MockUser):
    return (await async_user_store(hass, user.id)).data.get(DOMAIN)


async def test_a_copy_keeps_every_layout_that_is_set(hass: HomeAssistant, setup) -> None:
    kid = await person(hass, "Ola", KID_LAYOUT)
    empty = await person(hass, "Guest", None)
    day = await setup.async_take()
    saved = setup.days[day]["users"]
    assert saved[kid.id] == {"name": "Ola", "value": KID_LAYOUT}
    assert empty.id not in saved
    # Kept on the disk, for after a restart.
    again = backups.PrefsBackups(hass)
    await again.async_load()
    assert again.days[day]["users"][kid.id]["value"] == KID_LAYOUT


async def test_copies_older_than_14_days_go(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    await person(hass, "Ola", KID_LAYOUT)
    freezer.move_to("2026-11-01 12:00:00+01:00")
    for _ in range(20):
        await setup.async_take()
        freezer.tick(timedelta(days=1))
    days = sorted(setup.days)
    assert len(days) == 14
    assert days[0] == "2026-11-07" and days[-1] == "2026-11-20"


async def test_a_restore_gives_the_layout_back_and_can_be_undone(hass: HomeAssistant, setup) -> None:
    kid = await person(hass, "Ola", KID_LAYOUT)
    day = await setup.async_take()
    # One tap on "back to the shared layout".
    store = await async_user_store(hass, kid.id)
    await store.async_set_item(DOMAIN, {})
    await setup.async_restore(day, kid.id)
    assert await layout_of(hass, kid) == KID_LAYOUT
    assert setup.undo[kid.id]["value"] == {} and setup.undo[kid.id]["from_day"] == day
    await setup.async_restore(backups.UNDO, kid.id)
    assert await layout_of(hass, kid) == {}
    assert kid.id not in setup.undo


async def test_an_open_dashboard_hears_the_restore(hass: HomeAssistant, setup) -> None:
    kid = await person(hass, "Ola", KID_LAYOUT)
    day = await setup.async_take()
    store = await async_user_store(hass, kid.id)
    heard = []
    store.async_subscribe(DOMAIN, lambda: heard.append(store.data.get(DOMAIN)))
    await store.async_set_item(DOMAIN, {})
    await setup.async_restore(day, kid.id)
    assert heard[-1] == KID_LAYOUT


async def test_every_day_at_a_quarter_past_three(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    await person(hass, "Ola", KID_LAYOUT)
    # The time of the home, not the test's default (Pacific).
    await hass.config.async_set_time_zone("Europe/Warsaw")
    freezer.move_to("2026-12-01 20:00:00+01:00")
    setup.async_stop()
    setup.async_start()
    # The day already has a copy (so the one after a start stays away); at 03:15 a new one takes its place.
    setup.days["2026-12-02"] = {"taken": "before", "users": {}}
    freezer.move_to("2026-12-02 03:14:50+01:00")
    async_fire_time_changed(hass, dt_util.now())
    await hass.async_block_till_done()
    assert setup.days["2026-12-02"]["taken"] == "before"
    freezer.move_to("2026-12-02 03:15:00+01:00")
    async_fire_time_changed(hass, dt_util.now())
    await hass.async_block_till_done()
    assert setup.days["2026-12-02"]["taken"].startswith("2026-12-02T03:15")
    assert setup.days["2026-12-02"]["users"]


async def test_after_a_start_a_day_without_a_copy_gets_one(hass: HomeAssistant, setup, freezer) -> None:
    await person(hass, "Ola", KID_LAYOUT)
    assert setup.days == {}
    freezer.tick(timedelta(seconds=backups.START_DELAY + 1))
    async_fire_time_changed(hass, dt_util.now())
    await hass.async_block_till_done()
    assert dt_util.now().date().isoformat() in setup.days


async def test_the_editor_lists_gets_and_restores(hass: HomeAssistant, setup, hass_ws_client) -> None:
    kid = await person(hass, "Ola", KID_LAYOUT)
    day = await setup.async_take()
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/backups/list"})
    answer = (await client.receive_json())["result"]
    assert answer["keep_days"] == 14 and answer["daily_at"] == "03:15"
    (entry,) = answer["days"]
    (ola,) = [item for item in entry["users"] if item["user_id"] == kid.id]
    assert ola["summary"] == {"backgrounds": 1, "hidden_rooms": 2}
    assert ola["same"] is True
    await (await async_user_store(hass, kid.id)).async_set_item(DOMAIN, {})
    await client.send_json({"id": 2, "type": f"{DOMAIN}/backups/list"})
    assert (await client.receive_json())["result"]["days"][0]["users"][0]["same"] is False
    await client.send_json({"id": 3, "type": f"{DOMAIN}/backups/get", "day": day, "user_id": kid.id})
    assert (await client.receive_json())["result"]["value"] == KID_LAYOUT
    await client.send_json({"id": 4, "type": f"{DOMAIN}/backups/restore", "day": day, "user_id": kid.id})
    assert (await client.receive_json())["result"] == {"restored": True}
    assert await layout_of(hass, kid) == KID_LAYOUT
    await client.send_json({"id": 5, "type": f"{DOMAIN}/backups/list"})
    (undo,) = (await client.receive_json())["result"]["undo"]
    assert undo["user_id"] == kid.id and undo["from_day"] == day
    await client.send_json(
        {"id": 6, "type": f"{DOMAIN}/backups/restore", "day": "2020-01-01", "user_id": kid.id}
    )
    assert (await client.receive_json())["error"]["code"] == "not_found"
    await client.send_json({"id": 7, "type": f"{DOMAIN}/backups/take"})
    assert (await client.receive_json())["result"]["day"] == day


async def test_only_an_administrator(
    hass: HomeAssistant, setup, hass_ws_client, hass_read_only_access_token
) -> None:
    client = await hass_ws_client(hass, hass_read_only_access_token)
    for number, kind in enumerate(("list", "take"), start=1):
        await client.send_json({"id": number, "type": f"{DOMAIN}/backups/{kind}"})
        assert (await client.receive_json())["error"]["code"] == "unauthorized"
