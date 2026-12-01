"""A tile with `schedule`: its window switches the automation and shows the week of the schedule helper, whose hours
an administrator changes there."""

from __future__ import annotations

import os

from .test_page import mount
from .test_panels import add_entity, room_with
from .test_shortcuts import SHEET, mount_admin

AUTOMATION = "automation.crew"
SCHEDULE = "schedule.crew"
WEEKDAY = [{"from": "07:00:00", "to": "18:00:00"}]
CREW = {
    "id": "crew",
    "name": "Ekipa",
    "icon": "mdi:account-hard-hat",
    "monday": WEEKDAY,
    "tuesday": WEEKDAY,
    "wednesday": WEEKDAY,
    "thursday": WEEKDAY,
    "friday": WEEKDAY,
    "saturday": [{"from": "08:00:00", "to": "16:00:00"}],
    "sunday": [],
}
TILE = {"entity": AUTOMATION, "name": "Ekipa", "tap_toggle": True, "calm": True, "schedule": SCHEDULE}
PANEL = f"{SHEET} home-dashboard-schedule"


def open_crew(page, admin: bool = True, schedule_state: str = "on") -> None:
    add_entity(page, AUTOMATION, "on", {"friendly_name": "Ekipa", "last_triggered": None})
    add_entity(
        page, SCHEDULE, schedule_state, {"friendly_name": "Ekipa", "next_event": "2026-12-01T18:00:00+01:00"}
    )
    page.evaluate(
        "(crew) => { window.schedules = { crew }; window.scheduleFails = null; window.scheduleCalls = []; }",
        CREW,
    )
    mount_admin(page, room_with(TILE), admin=admin)
    page.locator(f"home-dashboard-page [data-entity='{AUTOMATION}'] .text").click()
    page.wait_for_selector(f"{SHEET} section.panel")


def hours(page, day: str) -> str:
    return page.locator(f"{PANEL} [data-schedule-day='{day}'] [data-schedule-hours]").inner_text().strip()


def ws(page, kind: str) -> list:
    return [m for m in page.evaluate("window.scheduleCalls ?? []") if m["type"] == kind]


def test_a_tap_opens_the_window_instead_of_switching(phone):
    open_crew(phone)
    assert phone.locator(f"{SHEET} [data-big-switch]").count() == 1
    assert not [c for c in phone.evaluate("window.hass.calls") if c["type"] == "service"]
    # The switch in the window still switches the automation.
    phone.locator(f"{SHEET} [data-switch-toggle]").click()
    call = [c for c in phone.evaluate("window.hass.calls") if c["type"] == "service"][-1]
    assert (call["domain"], call["service"], call["data"]) == (
        "homeassistant",
        "toggle",
        {"entity_id": AUTOMATION},
    )


def test_the_window_shows_the_week_and_whether_it_is_on_now(phone):
    open_crew(phone)
    phone.wait_for_selector(f"{PANEL} [data-schedule-day]")
    assert phone.locator(f"{PANEL} [data-schedule-day]").count() == 7
    assert hours(phone, "monday") == "07:00–18:00"
    assert hours(phone, "saturday") == "08:00–16:00"
    assert hours(phone, "sunday") == "bez godzin"
    assert "Teraz włączony według harmonogramu" in phone.locator(f"{PANEL} [data-schedule-now]").inner_text()
    assert phone.locator(f"{PANEL} .day.today").count() == 1


def test_an_administrator_changes_the_hours_of_a_day(phone):
    open_crew(phone)
    phone.locator(f"{PANEL} [data-schedule-day='monday'] .row").click()
    phone.locator(f"{PANEL} [data-schedule-to]").fill("19:30")
    phone.locator(f"{PANEL} [data-schedule-to]").dispatch_event("change")
    phone.locator(f"{PANEL} [data-schedule-save]").click()
    phone.wait_for_selector(f"{PANEL} [data-schedule-editor]", state="detached")
    (update,) = ws(phone, "schedule/update")
    assert update["schedule_id"] == "crew" and update["name"] == "Ekipa"
    assert update["icon"] == "mdi:account-hard-hat"
    assert update["monday"] == [{"from": "07:00:00", "to": "19:30:00"}]
    # Every other day goes with it unchanged, else Home Assistant would empty it.
    for day in ("tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"):
        assert update[day] == CREW[day]
    assert hours(phone, "monday") == "07:00–19:30"


def test_hours_are_added_removed_and_midnight_ends_the_day(phone):
    open_crew(phone)
    phone.locator(f"{PANEL} [data-schedule-day='sunday'] .row").click()
    assert "cały dzień wolny" in phone.locator(f"{PANEL} [data-schedule-editor]").inner_text()
    phone.locator(f"{PANEL} [data-schedule-add]").click()
    phone.locator(f"{PANEL} [data-schedule-from]").fill("20:00")
    phone.locator(f"{PANEL} [data-schedule-from]").dispatch_event("change")
    phone.locator(f"{PANEL} [data-schedule-to]").fill("00:00")
    phone.locator(f"{PANEL} [data-schedule-to]").dispatch_event("change")
    phone.locator(f"{PANEL} [data-schedule-save]").click()
    phone.wait_for_selector(f"{PANEL} [data-schedule-editor]", state="detached")
    assert ws(phone, "schedule/update")[-1]["sunday"] == [{"from": "20:00:00", "to": "24:00:00"}]
    assert hours(phone, "sunday") == "20:00–24:00"
    # Saturday off: no hours at all.
    phone.locator(f"{PANEL} [data-schedule-day='saturday'] .row").click()
    phone.locator(f"{PANEL} [data-schedule-remove]").click()
    phone.locator(f"{PANEL} [data-schedule-save]").click()
    phone.wait_for_selector(f"{PANEL} [data-schedule-editor]", state="detached")
    assert ws(phone, "schedule/update")[-1]["saturday"] == []


def test_wrong_hours_are_not_sent(phone):
    open_crew(phone)
    phone.locator(f"{PANEL} [data-schedule-day='monday'] .row").click()
    phone.locator(f"{PANEL} [data-schedule-to]").fill("06:00")
    phone.locator(f"{PANEL} [data-schedule-to]").dispatch_event("change")
    phone.locator(f"{PANEL} [data-schedule-save]").click()
    assert phone.locator(f"{PANEL} [data-schedule-error]").inner_text() == "Koniec musi być po początku."
    phone.locator(f"{PANEL} [data-schedule-to]").fill("18:00")
    phone.locator(f"{PANEL} [data-schedule-to]").dispatch_event("change")
    phone.locator(f"{PANEL} [data-schedule-add]").click()
    phone.locator(f"{PANEL} [data-schedule-from]").nth(1).fill("17:00")
    phone.locator(f"{PANEL} [data-schedule-from]").nth(1).dispatch_event("change")
    phone.locator(f"{PANEL} [data-schedule-save]").click()
    assert phone.locator(f"{PANEL} [data-schedule-error]").inner_text() == "Godziny nachodzą na siebie."
    assert ws(phone, "schedule/update") == []
    # Cancel leaves the day as it was.
    phone.locator(f"{PANEL} [data-schedule-cancel]").click()
    assert hours(phone, "monday") == "07:00–18:00"


def test_a_refusal_of_home_assistant_is_shown(phone):
    open_crew(phone)
    phone.evaluate("window.scheduleFails = 'Unauthorized'")
    phone.locator(f"{PANEL} [data-schedule-day='friday'] .row").click()
    phone.locator(f"{PANEL} [data-schedule-save]").click()
    assert phone.locator(f"{PANEL} [data-schedule-error]").inner_text() == "Nie zapisano: Unauthorized"
    assert phone.locator(f"{PANEL} [data-schedule-editor]").count() == 1


def test_others_see_only_whether_it_is_on_now(phone):
    open_crew(phone, admin=False, schedule_state="off")
    phone.wait_for_selector(f"{PANEL} [data-schedule-now]")
    assert "Teraz poza harmonogramem, start" in phone.locator(f"{PANEL} [data-schedule-now]").inner_text()
    assert phone.locator(f"{PANEL} [data-schedule-day]").count() == 0
    assert ws(phone, "schedule/list") == [] and ws(phone, "schedule/update") == []


def test_without_a_schedule_the_tile_still_switches_at_a_tap(phone):
    add_entity(phone, AUTOMATION, "on", {"friendly_name": "Ekipa"})
    mount(phone, room_with({**TILE, "schedule": None}))
    phone.locator(f"home-dashboard-page [data-entity='{AUTOMATION}'] .text").click()
    phone.wait_for_function("window.hass.calls.some((c) => c.type === 'service' && c.service === 'toggle')")
    assert phone.locator(f"{SHEET} section.panel").count() == 0


def test_the_hours_check(phone):
    problems = phone.evaluate(
        """async () => {
            const m = await import("/custom_components/home_dashboard/www/app/schedule.js");
            return [
                m.rangesProblem([{ from: "07:00", to: "18:00" }]),
                m.rangesProblem([{ from: "18:00", to: "07:00" }]),
                m.rangesProblem([{ from: "07:00", to: "12:00" }, { from: "11:00", to: "13:00" }]),
                m.rangesProblem([{ from: "12:00", to: "13:00" }, { from: "07:00", to: "12:00" }]),
                m.rangesProblem([{ from: "22:00", to: "00:00" }]),
                m.rangesProblem([{ from: "", to: "10:00" }]),
            ];
        }"""
    )
    assert problems == [
        None,
        "schedule_end_before_start",
        "schedule_overlap",
        None,
        None,
        "schedule_bad_time",
    ]


def test_on_a_tablet_the_week_fits_under_the_switch(tablet):
    open_crew(tablet)
    tablet.locator(f"{PANEL} [data-schedule-day='monday'] .row").click()
    editor = tablet.locator(f"{PANEL} [data-schedule-editor]").bounding_box()
    sheet = tablet.locator(f"{SHEET} section.panel").bounding_box()
    assert editor["x"] >= sheet["x"] and editor["x"] + editor["width"] <= sheet["x"] + sheet["width"]
    if os.environ.get("SCHEDULE_SHOTS"):
        tablet.screenshot(path=f"{os.environ['SCHEDULE_SHOTS']}/schedule.png", full_page=True)
