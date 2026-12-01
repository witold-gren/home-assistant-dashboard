"""A room only in the menu, for chosen people (`visibility` of `room:<id>`), and a switch turned on with a code and
off with a plain tap (`on_pin` with `tap_off`), as a page of cameras taken in for service."""

from __future__ import annotations

import pytest

from .test_entity_sheets import last_call, type_pin
from .test_page import mount
from .test_panels import add_entity, room_with
from .test_sheets import service_calls
from .test_shortcuts import SHEET

SERVICE = "input_boolean.service_shed"
ON_PIN = {"service": "script.service_with_pin", "field": "pin", "data": {"entity_id": SERVICE}}
TILE = {"entity": SERVICE, "name": "Serwis Szopa", "turn_on_only": True, "on_pin": ON_PIN, "tap_off": True}
LAYOUT = [
    {"id": "r", "name": "Pokój", "areas": [], "home": [{"entity": "switch.desk"}], "sections": []},
    {"id": "service", "name": "Serwis", "areas": [], "sections": [{"tiles": [TILE]}]},
]
RULE = {"room:service": {"only": ["mum", "dad"]}}


def rooms(page, user: str, visibility: dict | None = None) -> dict:
    add_entity(page, SERVICE, "off", {"friendly_name": "Serwis Szopa"})
    add_entity(page, "switch.desk", "on", {"friendly_name": "Biurko"})
    return page.evaluate(
        """({ layout, visibility, user }) => {
            const { model, hass } = window.dashboard;
            const instance = hass();
            const config = model.personalize(model.normalizeConfig({ layout, visibility }), user);
            const selection = model.selectEntities(instance, config);
            const home = model.buildHomeModel(instance, config, selection);
            return {
                menu: model.buildRoomList(instance, config, selection).map((room) => room.id),
                home: home.rooms.map((room) => room.id),
            };
        }""",
        {"layout": LAYOUT, "visibility": visibility if visibility is not None else RULE, "user": user},
    )


@pytest.mark.parametrize(("user", "seen"), [("mum", True), ("dad", True), ("kid", False)])
def test_the_room_is_in_the_menu_only_for_its_people(phone, user, seen):
    shown = rooms(phone, user)
    assert ("service" in shown["menu"]) is seen
    # Never on Home: it has no tiles there, so it is a page of the menu only.
    assert "service" not in shown["home"]
    assert "r" in shown["menu"] and "r" in shown["home"]


def test_without_a_rule_everyone_has_it_in_the_menu_after_the_rooms_before_it(phone):
    shown = rooms(phone, "kid", {})
    # After the rooms laid out before it (areas left out of the layout follow them all).
    assert [room for room in shown["menu"] if room in ("r", "service")] == ["r", "service"]


def open_service(page, state: str) -> None:
    add_entity(page, SERVICE, state, {"friendly_name": "Serwis Szopa"})
    mount(page, room_with(TILE))
    page.locator(f"home-dashboard-page [data-entity='{SERVICE}'] .text").click()


def test_switching_on_asks_for_the_code_and_sends_the_entity(phone):
    open_service(phone, "off")
    phone.wait_for_selector(f"{SHEET} section.panel[data-kind='pin']")
    assert service_calls(phone) == []
    type_pin(phone, "1234")
    phone.locator(f"{SHEET} [data-pin-ok]").click()
    call = last_call(phone)
    assert (call["domain"], call["service"], call["data"]) == (
        "script",
        "service_with_pin",
        {"entity_id": SERVICE, "pin": "1234"},
    )


def test_switching_off_is_a_plain_tap(phone):
    open_service(phone, "on")
    phone.wait_for_function("window.hass.calls.some((call) => call.type === 'service')")
    call = last_call(phone)
    assert (call["domain"], call["service"], call["data"]) == (
        "homeassistant",
        "turn_off",
        {"entity_id": SERVICE},
    )
    assert phone.locator(f"{SHEET} section.panel").count() == 0


def test_without_tap_off_a_switch_on_stays_on(phone):
    add_entity(phone, SERVICE, "on", {"friendly_name": "Serwis Szopa"})
    mount(phone, room_with({**TILE, "tap_off": False}))
    phone.locator(f"home-dashboard-page [data-entity='{SERVICE}'] .text").click()
    phone.wait_for_timeout(200)
    assert service_calls(phone) == []


def test_the_editor_offers_tap_off_only_with_turn_on_only(phone):
    keys = phone.evaluate(
        """async () => {
            const m = await import("/custom_components/home_dashboard/www/editor/props.js");
            const keys = (tile) => m.tileFields(tile, {}).map((field) => field.key);
            return [keys({ entity: "input_boolean.a", turn_on_only: true }), keys({ entity: "input_boolean.a" }),
                keys({ entity: "input_boolean.a", turn_on_only: true, off_pin: { service: "script.x" } })];
        }"""
    )
    assert "tap_off" in keys[0]
    assert "tap_off" not in keys[1]
    # A code for switching off wins: a free tap would leave it useless.
    assert "tap_off" not in keys[2]
