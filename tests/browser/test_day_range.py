"""The days at the top of the list of recordings: a calendar picks one or a span, and only those are read and shown."""

from __future__ import annotations

from .conftest import ROOT
from .test_day_download import fill_day
from .test_disk_recordings import SHEET, open_camera
from .test_recorded_live import FOLDER, LONG_AGO, TODAY, YESTERDAY
from .test_shortcuts import mount_admin

MODULE = "/custom_components/home_dashboard/www/app/day-range.js"
CHIP = f"{SHEET} [data-disk-days]"
CARD = f"{SHEET} [data-day-range]"
RANGE = f"{CARD} home-dashboard-day-range"

# The folder of the day long ago holds a recording too.
OLD_DAY = """({ folder, day }) => { const original = window.dashboard.hass;
    window.dashboard.hass = (overrides) => { const hass = original(overrides); const { callWS } = hass;
        hass.callWS = async (message) => {
            if (message.type !== "media_source/browse_media" || message.media_content_id !== `${folder}/${day}`) return callWS(message);
            window.asked.push(message);
            if (window.holdOld) await new Promise((resolve) => (window.releaseOld = resolve));
            return { children: [{ title: "100000-100030.mp4", media_content_id: `${folder}/${day}/100000-100030.mp4` }] }; };
        return hass; }; }"""


def open_list(page, hold: bool = False) -> None:
    open_camera(page)
    page.evaluate(OLD_DAY, {"folder": FOLDER, "day": LONG_AGO})
    page.evaluate("(hold) => { window.holdOld = hold; }", hold)
    mount_admin(page, {"cameras": {"tiles": ["image.slup_last_screen"]}})
    show_list(page)


def show_list(page) -> None:
    page.evaluate("""() => document.querySelector('home-dashboard-chrome')
        .open({ type: 'sheet', sheet: { kind: 'camera', entityId: 'image.slup_last_screen' } })""")
    page.locator(f"{SHEET} [data-disk-open]:visible").first.click()
    page.wait_for_selector(CHIP)


def shown(page) -> list[str]:
    return page.locator(f"{SHEET} [data-disk-day]").evaluate_all(
        "(days) => days.map((day) => day.dataset.diskDay)"
    )


def wait_shown(page, days: list[str]) -> None:
    page.wait_for_function(
        f"""(days) => JSON.stringify([...document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('{SHEET}')
            .shadowRoot.querySelectorAll('[data-disk-day]')].map((day) => day.dataset.diskDay)) === JSON.stringify(days)""",
        arg=days,
    )


def pick(page, day: str) -> None:
    """Tap a day, going to its month first."""
    button = page.locator(f"{RANGE} [data-range-day='{day}']")
    for _ in range(3):
        if button.count():
            break
        shown_day = page.locator(f"{RANGE} [data-range-day]").first.get_attribute("data-range-day")
        page.locator(f"{RANGE} [data-range-month='{'-1' if day < shown_day else '1'}']").click()
    button.click()


def test_one_day_is_chosen_and_the_cross_shows_all_again(phone):
    open_list(phone)
    wait_shown(phone, [YESTERDAY, LONG_AGO])
    assert phone.locator(CHIP).inner_text().strip() == "Wszystkie dni"
    phone.locator(CHIP).click()
    pick(phone, LONG_AGO)
    assert "dni z nagraniami: 1" in phone.locator(f"{RANGE} [data-range-hint]").inner_text()
    # Nothing changes before "Show"
    assert shown(phone) == [YESTERDAY, LONG_AGO]
    phone.locator(f"{RANGE} [data-range-show]").click()
    phone.wait_for_selector(CARD, state="detached")
    wait_shown(phone, [LONG_AGO])
    assert str(int(LONG_AGO[8:])) in phone.locator(CHIP).inner_text()
    phone.locator(f"{SHEET} [data-disk-days-clear]").click()
    wait_shown(phone, [YESTERDAY, LONG_AGO])


def test_two_taps_make_a_span_in_either_order(phone):
    open_list(phone)
    phone.locator(CHIP).click()
    pick(phone, YESTERDAY)
    pick(phone, LONG_AGO)
    assert "dni z nagraniami: 2" in phone.locator(f"{RANGE} [data-range-hint]").inner_text()
    # A third tap begins again
    pick(phone, YESTERDAY)
    assert "dni z nagraniami: 1" in phone.locator(f"{RANGE} [data-range-hint]").inner_text()
    phone.locator(f"{RANGE} [data-range-show]").click()
    wait_shown(phone, [YESTERDAY])


def test_the_shortcuts_and_a_span_with_nothing_in_it(phone):
    open_list(phone)
    phone.locator(CHIP).click()
    phone.locator(f"{RANGE} [data-range-quick='today']").click()
    assert phone.locator(f"{RANGE} [data-range-show]").is_disabled()
    phone.locator(f"{RANGE} [data-range-quick='month']").click()
    assert "dni z nagraniami: 2" in phone.locator(f"{RANGE} [data-range-hint]").inner_text()
    phone.locator(f"{RANGE} [data-range-quick='week']").click()
    phone.locator(f"{RANGE} [data-range-show]").click()
    wait_shown(phone, [YESTERDAY])


def test_days_to_come_cannot_be_chosen_and_those_with_recordings_stand_out(phone):
    open_list(phone)
    phone.locator(CHIP).click()
    later = phone.locator(f"{RANGE} [data-range-day]").evaluate_all(
        "(days, today) => days.filter((day) => day.dataset.rangeDay > today).every((day) => day.disabled)",
        TODAY.isoformat(),
    )
    assert later
    marked = phone.locator(f"{RANGE} .day.has").evaluate_all(
        "(days) => days.map((day) => day.dataset.rangeDay)"
    )
    assert YESTERDAY in marked
    assert set(marked) <= {YESTERDAY, LONG_AGO}


def test_a_tap_outside_and_escape_close_the_calendar_only(phone):
    open_list(phone)
    phone.locator(CHIP).click()
    phone.locator(CARD).click(position={"x": 5, "y": 5})
    phone.wait_for_selector(CARD, state="detached")
    phone.locator(CHIP).click()
    phone.wait_for_selector(RANGE)
    phone.keyboard.press("Escape")
    phone.wait_for_selector(CARD, state="detached")
    assert phone.locator(CHIP).is_visible()


def test_days_read_for_the_list_before_do_not_come_into_the_new_one(phone):
    open_list(phone, hold=True)
    phone.wait_for_function("Boolean(window.releaseOld)")
    phone.locator(CHIP).click()
    pick(phone, YESTERDAY)
    phone.locator(f"{RANGE} [data-range-show]").click()
    wait_shown(phone, [YESTERDAY])
    phone.evaluate("window.releaseOld()")
    phone.wait_for_timeout(200)
    assert shown(phone) == [YESTERDAY]


def test_the_days_stay_while_a_recording_is_looked_at_and_go_with_the_window(phone):
    open_list(phone)
    phone.locator(CHIP).click()
    pick(phone, LONG_AGO)
    phone.locator(f"{RANGE} [data-range-show]").click()
    wait_shown(phone, [LONG_AGO])
    phone.locator(f"{SHEET} [data-disk-clip]").first.click()
    phone.wait_for_selector(CHIP, state="detached")
    phone.locator(f"{SHEET} [data-disk-open]:visible").first.click()
    wait_shown(phone, [LONG_AGO])
    phone.evaluate(
        "() => document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('home-dashboard-sheet').close?.()"
    )
    phone.evaluate(
        "() => document.querySelector('home-dashboard-chrome').open({ type: 'sheet', sheet: null })"
    )
    phone.wait_for_timeout(500)
    show_list(phone)
    wait_shown(phone, [YESTERDAY, LONG_AGO])


def test_the_calendar_fits_a_tablet_lying_down(tablet):
    open_list(tablet)
    tablet.locator(CHIP).click()
    tablet.wait_for_selector(RANGE)
    card = tablet.locator(f"{CARD} .day-range").bounding_box()
    size = tablet.viewport_size
    assert card["y"] >= 0
    # The calendar takes the whole width of the card
    assert abs(tablet.locator(RANGE).bounding_box()["width"] - (card["width"] - 32)) < 1
    assert card["y"] + card["height"] <= size["height"]


def test_weeks_months_and_labels(phone):
    result = phone.evaluate(f"""async () => {{ const m = await import("{MODULE}"); const now = new Date(2026, 11, 16);
        const weeks = m.monthWeeks("2026-11-20");
        return {{ weeks: weeks.length, first: weeks[0][0], last: weeks.at(-1)[6], feb: m.monthWeeks("2027-02-10").length,
            back: m.shiftMonth("2026-01-31", -1), on: m.shiftMonth("2026-12-31", 1),
            one: m.rangeLabel("pl", {{ from: "2026-12-15", to: "2026-12-15" }}, now),
            span: m.rangeLabel("pl", {{ from: "2026-12-12", to: "2026-12-15" }}, now),
            year: m.rangeLabel("pl", {{ from: "2025-12-12", to: "2025-12-12" }}, now),
            all: m.inRange("2026-12-01", null), out: m.inRange("2026-12-01", {{ from: "2026-12-02", to: "2026-12-03" }}) }}; }}""")
    assert (result["weeks"], result["first"], result["last"]) == (6, "2026-10-26", "2026-12-06")
    assert result["feb"] == 4
    assert (result["back"], result["on"]) == ("2025-12-01", "2027-01-01")
    assert result["one"] == "15 gru"
    assert result["span"].replace(" ", "").replace(" ", "").replace("–", "-") == "12-15gru"
    assert "2025" in result["year"]
    assert (result["all"], result["out"]) == (True, False)


def test_the_calendar_comes_with_the_main_file_of_a_version_before(browser, base_url):
    """The cache of Home Assistant can give an old main.js with the new list: the window was empty then."""
    page = browser.new_page(viewport={"width": 1180, "height": 820})
    main = (ROOT / "custom_components/home_dashboard/www/app/main.js").read_text("utf-8")
    old = "\n".join(line for line in main.splitlines() if "DayRange" not in line)
    page.route("**/app/main.js*", lambda route: route.fulfill(body=old, content_type="text/javascript"))
    page.goto(f"{base_url}/tests/js/harness.html")
    page.wait_for_function("window.dashboardReady === true")
    open_list(page)
    page.locator(CHIP).click()
    page.wait_for_selector(f"{RANGE} [data-range-day='{TODAY.isoformat()}']")
    page.close()


# The middle of the card and the dimmed part, against the screen.
OVER = """(name) => { const sheet = document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('home-dashboard-sheet').shadowRoot;
    const dim = sheet.querySelector(`[data-${name}]`); const card = dim.querySelector('.siren-card').getBoundingClientRect();
    const all = dim.getBoundingClientRect(); const panel = sheet.querySelector('.panel');
    return { scrolled: panel.scrollTop, off: Math.abs(card.top + card.height / 2 - innerHeight / 2), dim: [all.top, all.height, innerHeight] }; }"""


def test_the_calendar_and_the_question_stay_in_the_middle_of_a_list_scrolled_down(moving_phone):
    open_list(moving_phone)
    wait_shown(moving_phone, [YESTERDAY, LONG_AGO])
    fill_day(moving_phone, 60)
    down = """(top) => { document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('home-dashboard-sheet')
        .shadowRoot.querySelector('.panel').scrollTop = top; }"""
    for name, button in (
        ("day-ask", f"{SHEET} [data-day-download='{YESTERDAY}']"),
        ("day-range", CHIP),
    ):
        moving_phone.evaluate(down, 0)
        moving_phone.locator(button).evaluate("(element) => element.click()")
        moving_phone.wait_for_selector(f"{SHEET} [data-{name}]")
        moving_phone.evaluate(down, 600)
        moving_phone.wait_for_timeout(400)
        seen = moving_phone.evaluate(OVER, name)
        assert seen["scrolled"] > 300
        assert seen["off"] < 2, (name, seen)
        assert seen["dim"][0] == 0
        assert seen["dim"][1] == seen["dim"][2]
        moving_phone.keyboard.press("Escape")
        moving_phone.wait_for_selector(f"{SHEET} [data-{name}]", state="detached")
