"""On its side a tap on the picture of a camera leaves the picture alone, without a button over it; the next tap
brings them back. A double tap still zooms, and upright nothing changes."""

from __future__ import annotations

from .test_disk_recordings import SHEET, open_camera

SIDE = {"width": 874, "height": 402}
PANEL = f"{SHEET} section.panel[data-kind='camera']"


def tap_picture(page) -> None:
    # Low on the left, away from the play button in the middle and the buttons in the corners.
    page.locator(f"{SHEET} .stage").click(position={"x": 200, "y": 250})


def bare(page) -> bool:
    return "bare" in page.locator(PANEL).get_attribute("class").split()


def test_a_tap_hides_everything_over_the_picture_and_the_next_one_brings_it_back(phone):
    open_camera(phone, SIDE)
    assert phone.locator(f"{SHEET} header").is_visible()
    tap_picture(phone)
    phone.wait_for_function(
        """() => document.querySelector("home-dashboard-chrome").shadowRoot.querySelector("home-dashboard-sheet")
            .shadowRoot.querySelector("section.panel").classList.contains("bare")"""
    )
    assert not phone.locator(f"{SHEET} header").is_visible()
    assert not phone.locator(f"{SHEET} [data-open-line]").is_visible()
    assert not phone.locator(f"{SHEET} [data-disk-open='side']").is_visible()
    assert not phone.locator(f"{SHEET} [data-play-live]").is_visible()
    # The picture itself stays (this camera has none to show, so its box is checked, not its pixels).
    assert phone.locator(f"{SHEET} .stage .picture").evaluate("(e) => getComputedStyle(e).display") != "none"
    tap_picture(phone)
    phone.wait_for_timeout(450)
    assert not bare(phone)
    assert phone.locator(f"{SHEET} header").is_visible()


def test_a_double_tap_zooms_and_leaves_the_buttons(phone):
    open_camera(phone, SIDE)
    phone.locator(f"{SHEET} .stage").dblclick(position={"x": 200, "y": 250})
    phone.wait_for_timeout(450)
    assert not bare(phone)


def test_a_tap_first_closes_an_open_drawer(phone):
    open_camera(phone, SIDE)
    phone.locator(f"{SHEET} [data-open-line]").click()
    tap_picture(phone)
    phone.wait_for_timeout(450)
    assert not bare(phone)
    assert phone.locator(f"{SHEET} [data-open-line]").get_attribute("aria-expanded") == "false"


def test_upright_a_tap_hides_nothing(phone):
    open_camera(phone)
    phone.locator(f"{SHEET} .stage").click(position={"x": 60, "y": 60})
    phone.wait_for_timeout(450)
    assert not bare(phone)


def test_another_window_starts_with_its_buttons(phone):
    open_camera(phone, SIDE)
    tap_picture(phone)
    phone.wait_for_timeout(450)
    assert bare(phone)
    phone.evaluate("""() => document.querySelector('home-dashboard-chrome')
        .open({ type: 'sheet', sheet: { kind: 'camera', entityId: 'image.slup_last_screen' } })""")
    phone.wait_for_timeout(100)
    assert not bare(phone)


# The player of a live view keeps the click to itself: the tap is told by the touch, not by a click.
SWALLOWING_VIDEO = """() => {
    const sheet = document.querySelector("home-dashboard-chrome").shadowRoot.querySelector("home-dashboard-sheet");
    const picture = sheet.shadowRoot.querySelector(".stage > .picture");
    picture.style.cssText += ";position:absolute;inset:0;display:block";
    const video = document.createElement("div");
    video.dataset.fakeVideo = "";
    video.style.cssText = "position:absolute;inset:0;background:#123";
    video.addEventListener("click", (event) => event.stopPropagation());
    picture.prepend(video);
    // Low on the left of the screen, away from the buttons in its corners and the play button in its middle.
    return { x: 200, y: 260 };
}"""


def test_a_finger_on_a_live_view_that_keeps_its_clicks_still_hides_the_buttons(moving_phone):
    page = moving_phone
    open_camera(page, SIDE)
    # This phone moves: the window rises first, and a tap on the shade under it would close it.
    page.wait_for_timeout(700)
    point = page.evaluate(SWALLOWING_VIDEO)
    page.touchscreen.tap(point["x"], point["y"])
    page.wait_for_timeout(450)
    assert bare(page)
    page.touchscreen.tap(point["x"], point["y"])
    page.wait_for_timeout(450)
    assert not bare(page)


def test_a_double_tap_of_a_finger_zooms_and_hides_nothing(moving_phone):
    page = moving_phone
    open_camera(page, SIDE)
    # This phone moves: the window rises first, and a tap on the shade under it would close it.
    page.wait_for_timeout(700)
    point = page.evaluate(SWALLOWING_VIDEO)
    page.touchscreen.tap(point["x"], point["y"])
    page.wait_for_timeout(60)
    page.touchscreen.tap(point["x"], point["y"])
    page.wait_for_timeout(450)
    assert not bare(page)
