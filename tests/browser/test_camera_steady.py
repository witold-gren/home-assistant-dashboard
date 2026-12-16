"""Nothing over the picture moves while a recording loads: the line of time, the buttons, the header and the battery stay
where the last picture put them until the new one has a size of its own."""

from __future__ import annotations

from collections.abc import Iterator

from playwright.sync_api import Page
import pytest

from .conftest import TABLET, open_harness
from .test_camera_tablet import SHEET, open_camera
from .test_clip_actions import CLIP

SHEET_ELEMENT = f"document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('{SHEET}')"
WATCHED = ["header", ".line-button", "home-dashboard-timeline", ".quick", "[data-camera-battery]"]


@pytest.fixture
def touch_tablet(browser, base_url: str) -> Iterator[Page]:
    page = open_harness(browser, base_url, TABLET, touch=True)
    yield page
    assert page.errors == []
    page.close()


def places(page: Page) -> dict:
    """Where everything over the picture stands, and the edges it keeps to."""
    page.evaluate("() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")
    return page.evaluate(
        f"""(watched) => {{ const root = {SHEET_ELEMENT}.shadowRoot; const panel = root.querySelector('.panel');
        const seen = {{ edges: ['left', 'right', 'top', 'bottom'].map((side) => panel.style.getPropertyValue('--media-' + side)) }};
        for (const one of watched) {{ const box = root.querySelector(one)?.getBoundingClientRect();
            if (box) seen[one] = [box.x, box.y, box.width, box.height].map(Math.round); }}
        return seen; }}""",
        WATCHED,
    )


def show_clip(page: Page, url: str) -> None:
    page.evaluate(
        f"""async (url) => {{ const sheet = {SHEET_ELEMENT};
        sheet._clip = {{ start: 1000, end: 1045, url }}; sheet._playhead = 1000; await sheet.updateComplete; }}""",
        url,
    )


def open_line(page: Page) -> None:
    # The button over the line, not a bar of its own for the recording (which is one row more)
    page.evaluate(
        f"""async () => {{ const sheet = {SHEET_ELEMENT};
        sheet.config = {{ ...sheet.config, cameras: {{ ...sheet.config.cameras, clip_picker: 'zoom' }} }}; await sheet.updateComplete; }}"""
    )
    page.locator(f"{SHEET} [data-open-line]").click()
    page.wait_for_timeout(350)


def test_nothing_moves_while_a_recording_loads(touch_tablet):
    held = []
    touch_tablet.route("**/media/slow*.mp4", lambda route: held.append(route))
    open_camera(touch_tablet)
    open_line(touch_tablet)
    before = places(touch_tablet)
    assert before["edges"][3] != "0px"  # a band under the picture, the way on an iPad
    show_clip(touch_tablet, "/media/slow1.mp4")
    assert places(touch_tablet) == before
    # on to another recording before the first one came
    show_clip(touch_tablet, "/media/slow2.mp4")
    assert places(touch_tablet) == before


def test_a_recording_of_another_shape_is_measured_as_soon_as_it_is_known(touch_tablet):
    touch_tablet.route(
        "**/media/*.mp4", lambda route: route.fulfill(path=str(CLIP), content_type="video/mp4")
    )
    open_camera(touch_tablet)
    show_clip(touch_tablet, "/media/a.mp4")
    touch_tablet.wait_for_function(f"{SHEET_ELEMENT}.shadowRoot.querySelector('video.clip').videoWidth > 0")
    edges = places(touch_tablet)["edges"]
    expected = touch_tablet.evaluate(
        f"""() => {{ const video = {SHEET_ELEMENT}.shadowRoot.querySelector('video.clip'); const box = video.getBoundingClientRect();
        const fit = Math.min(box.width / video.videoWidth, box.height / video.videoHeight);
        return Math.round(innerHeight - box.bottom + (box.height - video.videoHeight * fit) / 2); }}"""
    )
    assert abs(int(edges[3].removesuffix("px")) - expected) <= 1


def test_a_turned_screen_does_not_keep_the_edges_of_the_old_one(touch_tablet):
    touch_tablet.route("**/media/slow*.mp4", lambda route: None)
    open_camera(touch_tablet)
    show_clip(touch_tablet, "/media/slow1.mp4")
    touch_tablet.set_viewport_size({"width": 1000, "height": 560})
    touch_tablet.wait_for_timeout(100)
    assert places(touch_tablet)["edges"] == ["0px", "0px", "0px", "0px"]


def test_the_line_is_as_high_with_the_zoom_button_as_without(touch_tablet):
    touch_tablet.route("**/media/slow*.mp4", lambda route: None)
    open_camera(touch_tablet)
    open_line(touch_tablet)
    touch_tablet.evaluate(
        f"""async () => {{ const line = {SHEET_ELEMENT}.shadowRoot.querySelector('home-dashboard-timeline');
        window.steadyLine = line; line.clipMode = 'zoom'; line.live = false; await line.updateComplete; }}"""
    )
    height = "() => { const box = window.steadyLine.shadowRoot.querySelector('.time').getBoundingClientRect(); return box.height; }"
    without = touch_tablet.evaluate(height)
    touch_tablet.evaluate(
        """async () => { window.steadyLine.clip = { start: 1000, end: 1045, url: 'x' }; await window.steadyLine.updateComplete; }"""
    )
    assert touch_tablet.evaluate(
        "() => Boolean(window.steadyLine.shadowRoot.querySelector('[data-clip-zoom]'))"
    )
    assert touch_tablet.evaluate(height) == without
