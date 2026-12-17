"""Videos that leave the page are let go at once, and a live view that stands still has a way out."""

from __future__ import annotations

from collections.abc import Iterator
import json

from playwright.sync_api import Page
import pytest

from .conftest import OUTPUT, TABLET, open_harness
from .test_recordings import CHROME_SHEET, SHEET, open_garage, sheet

# Players whose videos count their pictures only when told to, and note when they are let go.
PLAYERS = """() => {
    window.videos = [];
    window.loadCardHelpers = async () => {
        await window.cardsHeld;
        return { createCardElement: () => {
            const card = document.createElement('div');
            const video = document.createElement('video');
            const seen = { loads: 0, frames: 0, video };
            video.load = () => { seen.loads += 1; seen.connected = video.isConnected; };
            video.getVideoPlaybackQuality = () => ({ totalVideoFrames: seen.frames });
            Object.defineProperty(video, 'readyState', { get: () => (seen.frames ? 4 : 0) });
            Object.defineProperty(video, 'videoWidth', { get: () => (seen.frames ? 1280 : 0) });
            Object.defineProperty(video, 'paused', { get: () => !seen.frames });
            window.videos.push(seen);
            card.appendChild(video);
            return card;
        } };
    };
}"""
NOTE_REPORTS = f"""() => {{
    const sheet = {CHROME_SHEET};
    window.reports = [];
    window.opened = [];
    const hass = sheet.hass;
    hass.connection = {{ ...hass.connection, sendMessagePromise: async (message) => window.reports.push(message) }};
    sheet._openAfresh = (address) => window.opened.push(address);
}}"""


@pytest.fixture
def wide(browser, base_url: str) -> Iterator[Page]:
    page = open_harness(browser, base_url, TABLET, touch=True)
    yield page
    assert page.errors == []
    page.close()


def health(page: Page, body: str):
    return page.evaluate(
        f"async () => {{ const h = await import('/custom_components/home_dashboard/www/app/live-health.js'); {body} }}"
    )


def start_live(page: Page) -> None:
    page.evaluate(PLAYERS)
    open_garage(page)
    page.evaluate(NOTE_REPORTS)
    sheet(page, "sheet._startLive('camera.garage');")
    page.wait_for_selector(f"{SHEET} .stage [data-live] video", state="attached")


def stand_still(page: Page) -> None:
    """As if the picture had not changed for longer than a camera needs to wake."""
    page.evaluate("() => { const now = Date.now; Date.now = () => now() + 25000; }")
    page.wait_for_selector(f"{SHEET} [data-live-stalled]")


def test_a_picture_stands_still_only_after_the_limit_without_a_new_one(phone):
    assert health(
        phone,
        """const stands = h.createStall(20000, 0);
        return [stands(0, 19000), stands(0, 20000), stands(5, 21000), stands(6, 40000), stands(6, 59000), stands(6, 60000)];""",
    ) == [False, True, False, False, False, True]


def test_the_address_of_a_fresh_start_opens_the_same_camera_live_and_keeps_the_rest(phone):
    address = health(
        phone,
        "return h.liveAddress('camera.garage', 'http://ha.local/home-dashboard/home?kiosk=1&camera=camera.x#a');",
    )
    assert address == "/home-dashboard/home?kiosk=1&camera=camera.garage&live=1#a"


def test_the_video_of_a_live_view_is_let_go_when_it_ends(phone):
    start_live(phone)
    assert phone.evaluate("window.videos[0].loads") == 0
    sheet(phone, "sheet._stopLive();")
    assert phone.evaluate("[window.videos.length, window.videos[0].loads, window.videos[0].connected]") == [
        1,
        1,
        False,
    ]


def test_a_live_view_stopped_and_started_at_once_leaves_one_player(phone):
    phone.evaluate(PLAYERS)
    open_garage(phone)
    phone.evaluate(NOTE_REPORTS)
    phone.evaluate("() => { window.cardsHeld = new Promise((done) => (window.letCards = done)); }")
    sheet(phone, "sheet._startLive('camera.garage'); sheet._stopLive(); sheet._startLive('camera.garage');")
    phone.evaluate("window.letCards()")
    phone.wait_for_selector(f"{SHEET} .stage [data-live] video", state="attached")
    phone.wait_for_timeout(200)
    assert phone.locator(f"{SHEET} .stage [data-live] video").count() == 1


def test_a_recording_is_let_go_when_it_leaves_the_window(phone):
    open_garage(phone)
    phone.evaluate(f"""async () => {{ const sheet = {CHROME_SHEET};
        sheet._clip = {{ start: 1000, end: 1045, url: '/media/none.mp4' }}; await sheet.updateComplete;
        window.clip = sheet.renderRoot.querySelector('[data-clip]');
        window.forgotten = [];
        sheet._soundMixer = {{ apply() {{}}, close() {{}}, forget: (video) => window.forgotten.push(video === window.clip) }};
        sheet._clip = null; await sheet.updateComplete; }}""")
    assert phone.evaluate("[window.clip.isConnected, window.clip.hasAttribute('src'), window.forgotten]") == [
        False,
        False,
        [True],
    ]


def test_closing_the_window_lets_its_recording_go(phone):
    open_garage(phone)
    phone.evaluate(f"""async () => {{ const sheet = {CHROME_SHEET};
        sheet._clip = {{ start: 1000, end: 1045, url: '/media/none.mp4' }}; await sheet.updateComplete;
        window.clip = sheet.renderRoot.querySelector('[data-clip]'); sheet.remove(); }}""")
    assert phone.evaluate("window.clip.hasAttribute('src')") is False


def test_the_sound_lets_go_of_a_video(phone):
    assert phone.evaluate("""async () => {
        const { createSoundMixer } = await import('/custom_components/home_dashboard/www/app/sound.js');
        const log = [];
        class Context {
            createGain() { return { gain: {}, connect() {} }; }
            createMediaElementSource() { return { connect: () => log.push('on'), disconnect: () => log.push('off') }; }
        }
        const mixer = createSoundMixer(Context);
        const video = document.createElement('video');
        video.src = '/media/a.mp4';
        mixer.apply([video], { muted: false, volume: 1 });
        mixer.forget(video);
        mixer.forget(video);
        return log; }""") == ["on", "off"]


def test_a_moving_picture_has_only_the_small_button(phone):
    start_live(phone)
    phone.evaluate("() => { window.moving = setInterval(() => (window.videos[0].frames += 5), 100); }")
    phone.evaluate("() => { const now = Date.now; let ahead = 0; Date.now = () => now() + (ahead += 10); }")
    phone.wait_for_timeout(2500)
    assert phone.locator(f"{SHEET} [data-live-reset]").count() == 1
    assert phone.locator(f"{SHEET} [data-live-stalled]").count() == 0
    assert phone.evaluate("window.reports.length") == 0


def test_a_picture_that_stands_still_says_so_once_in_the_log_and_offers_the_way_out(phone):
    start_live(phone)
    stand_still(phone)
    phone.wait_for_timeout(1500)
    reports = phone.evaluate("window.reports")
    assert [one["type"] for one in reports] == ["home_dashboard/layout/report"]
    report = json.loads(reports[0]["report"])
    assert report["live_view"] == "stalled"
    assert report["camera"] == "camera.garage"
    assert report["shown"] is False
    assert report["videos"][0]["ready"] == 0
    assert report["played"]["live"] == 1


def test_the_button_opens_the_page_afresh_at_the_same_camera(phone):
    start_live(phone)
    stand_still(phone)
    phone.locator(f"{SHEET} [data-live-stalled-reset]").click()
    phone.wait_for_function("window.opened.length === 1")
    assert phone.evaluate("window.opened[0]").endswith("?camera=camera.garage&live=1")
    assert phone.evaluate("window.videos[0].loads") == 1
    assert json.loads(phone.evaluate("window.reports.at(-1).report"))["live_view"] == "reset"


def test_a_home_assistant_that_does_not_answer_does_not_hold_the_button_up(phone):
    start_live(phone)
    phone.evaluate(
        f"() => {{ {CHROME_SHEET}.hass.connection.sendMessagePromise = () => new Promise(() => {{}}); }}"
    )
    phone.locator(f"{SHEET} [data-live-reset]").click()
    phone.wait_for_function("window.opened.length === 1", timeout=4000)


def test_the_button_is_there_only_while_the_live_view_is_on(phone):
    open_garage(phone)
    assert phone.locator(f"{SHEET} [data-live-reset]").count() == 0


@pytest.mark.parametrize("size", ["phone", "wide"])
def test_the_button_lies_on_the_picture_clear_of_the_others(size, request):
    page = request.getfixturevalue(size)
    start_live(page)
    stand_still(page)
    page.wait_for_timeout(500)
    OUTPUT.mkdir(exist_ok=True)
    page.screenshot(path=str(OUTPUT / f"live-reset-{size}.png"))
    covered = page.evaluate(f"""() => {{
        const root = {CHROME_SHEET}.shadowRoot;
        const box = root.querySelector('[data-live-reset]').getBoundingClientRect();
        const others = [...root.querySelectorAll('button, .live-pill, [data-camera-battery]')]
            .filter((one) => !one.hasAttribute('data-live-reset') && getComputedStyle(one).visibility !== 'hidden');
        return others.filter((one) => {{ const b = one.getBoundingClientRect();
            return b.width && b.left < box.right && b.right > box.left && b.top < box.bottom && b.bottom > box.top; }})
            .map((one) => one.className || one.outerHTML.slice(0, 80)); }}""")
    assert covered == []
    size_px = page.locator(f"{SHEET} [data-live-reset]").bounding_box()
    assert size_px["width"] >= 44 and size_px["height"] >= 44


def test_on_a_tablet_the_button_lies_on_the_picture_under_the_header(wide):
    """A real picture has bands above and below it on a tablet; the button stands on the picture, not on them."""
    wide.evaluate("""() => { window.loadCardHelpers = async () => ({ createCardElement: () => {
        const card = document.createElement('div');
        const canvas = Object.assign(document.createElement('canvas'), { width: 1280, height: 720 });
        const pen = canvas.getContext('2d');
        let at = 0;
        window.drawing = setInterval(() => { pen.fillStyle = at++ % 2 ? '#446688' : '#448866'; pen.fillRect(0, 0, 1280, 720); }, 50);
        const video = Object.assign(document.createElement('video'), { muted: true, autoplay: true, playsInline: true });
        video.style.cssText = 'display: block; width: 100%';
        video.srcObject = canvas.captureStream(20);
        card.appendChild(video);
        return card;
    } }); }""")
    open_garage(wide)
    sheet(wide, "sheet._startLive('camera.garage');")
    wide.wait_for_selector(f"{SHEET} .live-wrap.shown")
    wide.wait_for_timeout(500)
    button = wide.locator(f"{SHEET} [data-live-reset]").bounding_box()
    video = wide.locator(f"{SHEET} .stage video").bounding_box()
    header = wide.locator(f"{SHEET} header").bounding_box()
    assert button["y"] >= header["y"] + header["height"]
    assert button["y"] >= video["y"] and button["x"] >= video["x"]
    # Let go: the stream of the closed live view is off its video.
    wide.evaluate(f"() => {{ window.video = {CHROME_SHEET}.shadowRoot.querySelector('.stage video'); }}")
    sheet(wide, "sheet._stopLive();")
    assert wide.evaluate("window.video.srcObject === null") is True
