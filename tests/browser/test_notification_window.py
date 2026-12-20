"""A tap on a notification of the Companion app opens the dashboard at ?notification=<key>: a window with its text."""

from __future__ import annotations

import datetime

from .test_shortcuts import mount_admin

WINDOW = "home-dashboard-notification-window"
MODULE = "/custom_components/home_dashboard/www/app/notification-window.js"
NOW = datetime.datetime.now(datetime.UTC)
TEXTS = {
    "abc": {
        "title": "Pralka",
        "message": "**Pranie** gotowe.\n\n- wyjmij je\n- [zobacz pralkę](/home-dashboard/room?room=lazienka)",
        "image": None,
        "time": NOW.isoformat(),
    },
    "pic": {
        "title": "",
        "message": "Ruch przy bramie",
        "image": "/api/camera_proxy/camera.brama",
        "time": (NOW - datetime.timedelta(days=1)).isoformat(),
    },
    "long": {
        "title": "Raport",
        "message": "\n\n".join(f"Akapit {index} " * 12 for index in range(60)),
        "image": None,
        "time": NOW.isoformat(),
    },
}


def at(page, key: str) -> None:
    page.evaluate(
        "(key) => history.replaceState(null, '', location.pathname + '?room=x&notification=' + key)", key
    )


def mount(page) -> None:
    page.evaluate("(texts) => { window.notificationTexts = texts; }", TEXTS)
    mount_admin(page, {})


def text(page) -> str:
    return page.locator(f"{WINDOW} [data-notification-text]").inner_text()


def test_the_address_of_a_tap_opens_the_text_and_is_forgotten(phone):
    at(phone, "abc")
    mount(phone)
    phone.wait_for_selector(f"{WINDOW} [data-notification-window='shown']")
    assert phone.locator(f"{WINDOW} [data-notification-title]").inner_text() == "Pralka"
    assert phone.locator(f"{WINDOW} [data-notification-time]").inner_text().startswith("dziś, ")
    assert "Pranie gotowe." in text(phone)
    assert phone.locator(f"{WINDOW} [data-notification-text] b").inner_text() == "Pranie"
    assert phone.locator(f"{WINDOW} .item").count() == 2
    # The rest of the address stays
    assert "notification=" not in phone.url
    assert "room=x" in phone.url
    assert phone.evaluate("window.asked") == ["abc"]


def test_the_button_escape_and_a_tap_beside_close_it(phone):
    at(phone, "abc")
    mount(phone)
    phone.locator(f"{WINDOW} [data-notification-close]").click()
    phone.wait_for_selector(WINDOW, state="detached")
    for close in ("escape", "beside"):
        at(phone, "abc")
        phone.evaluate("() => window.dispatchEvent(new CustomEvent('location-changed'))")
        phone.wait_for_selector(f"{WINDOW} [data-notification-window='shown']")
        if close == "escape":
            phone.keyboard.press("Escape")
        else:
            phone.locator(f"{WINDOW} .scrim").click(position={"x": 5, "y": 5})
        phone.wait_for_selector(WINDOW, state="detached")


def test_a_tap_while_the_app_is_open_opens_it_too(phone):
    mount(phone)
    phone.wait_for_timeout(300)
    assert phone.locator(WINDOW).count() == 0
    at(phone, "pic")
    phone.evaluate("() => window.dispatchEvent(new CustomEvent('location-changed'))")
    phone.wait_for_selector(f"{WINDOW} [data-notification-picture]", state="attached")
    assert (
        phone.locator(f"{WINDOW} [data-notification-picture]").get_attribute("src")
        == "/api/camera_proxy/camera.brama?authSig=x"
    )
    # No title: the word for a notification
    assert phone.locator(f"{WINDOW} [data-notification-title]").inner_text() == "Powiadomienie"
    assert phone.locator(f"{WINDOW} [data-notification-time]").inner_text().startswith("wczoraj, ")


def test_one_no_longer_kept_says_so(phone):
    at(phone, "gone")
    mount(phone)
    phone.wait_for_selector(f"{WINDOW} [data-notification-window='expired']")
    assert phone.locator(f"{WINDOW} [data-notification-title]").inner_text() == "Powiadomienie wygasło"
    assert "7 dni" in phone.locator(f"{WINDOW} [data-notification-expired]").inner_text()


def test_it_waits_with_a_spinner_while_the_text_comes(phone):
    phone.evaluate(
        "() => { window.notificationHeld = new Promise((resolve) => (window.letText = resolve)); }"
    )
    at(phone, "abc")
    mount(phone)
    phone.wait_for_selector(f"{WINDOW} [data-notification-loading]")
    phone.evaluate("window.letText()")
    phone.wait_for_selector(f"{WINDOW} [data-notification-window='shown']")


def test_a_link_inside_home_assistant_closes_the_window_and_goes_there(phone):
    at(phone, "abc")
    mount(phone)
    phone.locator(f"{WINDOW} [data-notification-text] a").click()
    phone.wait_for_selector(WINDOW, state="detached")
    assert phone.url.endswith("/home-dashboard/room?room=lazienka")


def test_a_long_text_scrolls_in_the_card_with_the_button_in_sight(tablet):
    at(tablet, "long")
    mount(tablet)
    tablet.wait_for_selector(f"{WINDOW} [data-notification-window='shown']")
    card = tablet.locator(f"{WINDOW} .card").bounding_box()
    button = tablet.locator(f"{WINDOW} [data-notification-close]").bounding_box()
    height = tablet.viewport_size["height"]
    assert card["y"] >= 0
    assert button["y"] + button["height"] <= height
    assert tablet.locator(f"{WINDOW} .body").evaluate("(body) => body.scrollHeight > body.clientHeight")


def test_it_stands_over_an_open_window_in_the_middle_of_the_screen(phone):
    mount(phone)
    phone.evaluate("""() => document.querySelector('home-dashboard-chrome')
        .open({ type: 'sheet', sheet: { kind: 'notifications' } })""")
    at(phone, "abc")
    phone.evaluate("() => window.dispatchEvent(new CustomEvent('location-changed'))")
    phone.wait_for_selector(f"{WINDOW} [data-notification-window='shown']")
    card = phone.locator(f"{WINDOW} .card").bounding_box()
    middle = card["y"] + card["height"] / 2
    assert abs(middle - phone.viewport_size["height"] / 2) < 2
    top = phone.evaluate(
        f"""() => {{ const card = document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('{WINDOW}')
            .shadowRoot.querySelector('.card').getBoundingClientRect();
            const hit = document.elementFromPoint(card.left + card.width / 2, card.top + 10);
            return hit?.tagName.toLowerCase(); }}"""
    )
    assert top == "home-dashboard-chrome"


def test_when_it_was_sent(phone):
    seen = phone.evaluate(f"""async () => {{ const m = await import("{MODULE}"); const now = new Date(2026, 11, 20, 18, 0);
        return [m.sentWhen("pl", new Date(2026, 11, 20, 9, 5).toISOString(), now),
                m.sentWhen("pl", new Date(2026, 11, 19, 23, 50).toISOString(), now),
                m.sentWhen("pl", new Date(2026, 11, 15, 7, 0).toISOString(), now),
                m.sentWhen("en", new Date(2026, 11, 20, 9, 5).toISOString(), now),
                m.sentWhen("pl", "nope", now),
                m.notificationFromAddress("?a=1&notification=k1"), m.notificationFromAddress("?a=1"),
                m.addressWithoutNotification("http://x/home-dashboard/home?notification=k&room=a#top")]; }}""")
    assert seen[0] == "dziś, 09:05"
    assert seen[1] == "wczoraj, 23:50"
    assert seen[2] == "wtorek, 15 grudnia, 07:00"
    assert seen[3].startswith("today, ")
    assert seen[4:] == ["", "k1", None, "/home-dashboard/home?room=a#top"]
