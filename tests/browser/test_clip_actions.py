"""The recordings window shows all, only videos or only pictures; a recording picked in it plays with the line of
time open; over the line, in its right corner, the recording downloads and the frame shown is kept as a picture
dated with the time of that frame. Small pictures come from Home Assistant first."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .test_camera_snapshot import PHOTOS, answer
from .test_disk_recordings import SHEET, open_camera
from .test_recorded_live import YESTERDAY

CLIP = Path(__file__).parent.parent / "fixtures" / "clip.mp4"
THUMBS = "/custom_components/home_dashboard/www/app/clip-thumbs.js"


def serve_clip(page) -> None:
    page.route("**/media/*.mp4*", lambda route: route.fulfill(path=str(CLIP), content_type="video/mp4"))


def open_disk_with_photos(page) -> None:
    open_camera(page)
    page.evaluate(PHOTOS, {"day": YESTERDAY})
    open_camera(page)
    page.locator(f"{SHEET} [data-disk-open='upright']").click()
    page.wait_for_selector(f"{SHEET} [data-disk-photo]")


def kinds(page) -> list[str]:
    return page.locator(f"{SHEET} [data-disk-day] [data-disk-clip]").evaluate_all(
        "(items) => items.map((item) => item.hasAttribute('data-disk-photo') ? 'photo' : 'video')"
    )


# Only videos or only pictures -------------------------------------------------------------------------
def test_the_filter_shows_all_then_only_videos_then_only_pictures(phone):
    open_disk_with_photos(phone)
    assert kinds(phone) == ["video", "photo", "video"]
    assert phone.locator(f"{SHEET} [data-disk-filter-kind='all']").get_attribute("aria-pressed") == "true"
    phone.locator(f"{SHEET} [data-disk-filter-kind='videos']").click()
    assert kinds(phone) == ["video", "video"]
    phone.locator(f"{SHEET} [data-disk-filter-kind='photos']").click()
    assert kinds(phone) == ["photo"]
    assert phone.locator(f"{SHEET} [data-disk-filter-kind='photos']").get_attribute("aria-pressed") == "true"
    phone.locator(f"{SHEET} [data-disk-filter-kind='all']").click()
    assert kinds(phone) == ["video", "photo", "video"]


def test_a_filter_with_nothing_to_show_says_so(phone):
    open_camera(phone)
    phone.locator(f"{SHEET} [data-disk-open='upright']").click()
    phone.wait_for_selector(f"{SHEET} [data-disk-clip]")
    phone.locator(f"{SHEET} [data-disk-filter-kind='photos']").click()
    assert phone.locator(f"{SHEET} [data-disk-clip]").count() == 0
    assert phone.locator(f"{SHEET} [data-disk-none]").text_content().strip()


# A recording picked in the list ---------------------------------------------------------------------------
def play_from_list(page, viewport=None) -> None:
    serve_clip(page)
    open_camera(page, viewport)
    page.locator(f"{SHEET} [data-disk-open='{'side' if viewport else 'upright'}']").click()
    page.wait_for_selector(f"{SHEET} [data-disk-clip]")
    page.locator(f"{SHEET} [data-disk-clip]").last.click()
    page.wait_for_selector(f"{SHEET} .panel[data-kind='camera']")
    page.wait_for_selector(f"{SHEET} [data-clip-actions]", timeout=10000)


def test_on_its_side_a_recording_from_the_list_opens_with_the_line_of_time(phone):
    play_from_list(phone, {"width": 874, "height": 402})
    phone.wait_for_function(
        f"""() => document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('{SHEET}')._lineOpen === true"""
    )
    assert phone.locator(f"{SHEET} home-dashboard-timeline").is_visible()


def test_the_buttons_of_the_recording_stand_in_the_right_corner_of_the_line(phone):
    play_from_list(phone)
    line = phone.locator(f"{SHEET} home-dashboard-timeline").bounding_box()
    download = phone.locator(f"{SHEET} [data-clip-actions] [data-download]").bounding_box()
    frame = phone.locator(f"{SHEET} [data-frame-snap]").bounding_box()
    assert download["x"] + download["width"] <= frame["x"]
    assert frame["x"] + frame["width"] <= line["x"] + line["width"] + 1
    assert line["x"] + line["width"] - (frame["x"] + frame["width"]) < 40
    assert abs(download["y"] - frame["y"]) < 1
    # Big enough for a finger, apart from each other, in the middle of the time and the button under it.
    assert frame["width"] >= 44 and download["width"] >= 44
    assert frame["x"] - (download["x"] + download["width"]) >= 16
    time = phone.locator(f"{SHEET} home-dashboard-timeline .time").bounding_box()
    middle = frame["y"] + frame["height"] / 2
    assert abs(middle - (time["y"] + time["height"] / 2)) < 2
    assert (
        phone.locator(f"{SHEET} [data-clip-actions] [data-download]").get_attribute("aria-label")
        == "Pobierz ten film"
    )


def test_the_recording_shown_downloads_named_after_the_camera_and_its_time(phone):
    play_from_list(phone)
    with phone.expect_download() as download:
        phone.locator(f"{SHEET} [data-clip-actions] [data-download]").click()
    assert download.value.suggested_filename.endswith(f"-{YESTERDAY}-080000.mp4")


def test_the_frame_shown_is_kept_with_the_time_of_the_frame(phone):
    play_from_list(phone)
    answer(phone, delay=200)
    phone.wait_for_function(
        f"""() => {{ const video = document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('{SHEET}')
            .shadowRoot.querySelector('video'); return video && video.readyState >= 2 && video.videoWidth > 0; }}""",
        timeout=10000,
    )
    phone.locator(f"{SHEET} [data-frame-snap]").click()
    phone.wait_for_selector(f"{SHEET} [data-frame-snap-step='loading']")
    phone.wait_for_selector(f"{SHEET} [data-frame-snap-step='done']", timeout=5000)
    (sent,) = phone.evaluate("window.snaps")
    assert sent["method"] == "POST"
    assert sent["body"]["type"] == "image/jpeg"
    assert sent["url"].startswith("/api/home_dashboard/snapshot?entity_id=")
    at = float(sent["url"].split("&at=")[1])
    start = datetime.fromisoformat(f"{YESTERDAY}T08:00:00").timestamp()
    assert start <= at <= start + 90


def test_a_frame_not_kept_turns_the_button_red(phone):
    play_from_list(phone)
    answer(phone, fail=True, delay=50)
    phone.wait_for_function(
        f"""() => {{ const video = document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('{SHEET}')
            .shadowRoot.querySelector('video'); return video && video.videoWidth > 0; }}""",
        timeout=10000,
    )
    phone.locator(f"{SHEET} [data-frame-snap]").click()
    phone.wait_for_selector(f"{SHEET} [data-frame-snap-step='failed']", timeout=5000)


def test_a_snapshot_with_a_time_sends_it_and_without_a_frame_does_not(phone):
    urls = phone.evaluate(
        """async () => {
            const m = await import("/custom_components/home_dashboard/www/app/recordings.js");
            const sent = [];
            const hass = { fetchWithAuth: async (url) => (sent.push(url), { ok: true, json: async () => ({ name: "x.jpg" }) }) };
            await m.takeSnapshot(hass, "camera.slup", new Blob(["x"], { type: "image/jpeg" }), 1764924000.5);
            await m.takeSnapshot(hass, "camera.slup", null, 1764924000.5);
            await m.takeSnapshot(hass, "camera.slup", new Blob(["x"], { type: "image/jpeg" }), NaN);
            return sent;
        }"""
    )
    assert urls == [
        "/api/home_dashboard/snapshot?entity_id=camera.slup&at=1764924000.500",
        "/api/home_dashboard/snapshot?entity_id=camera.slup",
        "/api/home_dashboard/snapshot?entity_id=camera.slup",
    ]


# Small pictures made by Home Assistant ----------------------------------------------------------------------
def test_the_picture_of_home_assistant_comes_first_and_the_browser_only_without_it(phone):
    result = phone.evaluate(f"""async () => {{
        const t = await import('{THUMBS}');
        await caches.delete('home-dashboard-clip-thumbs');
        const taken = [];
        const take = async (url) => (taken.push(url), 'data:image/jpeg;base64,browser');
        const server = async () => 'data:image/jpeg;base64,server';
        const none = async () => null;
        const broken = async () => {{ throw new Error('down'); }};
        return {{
            served: await t.clipThumbnail('s1', async () => 'u1', take, {{ server }}),
            fallback: await t.clipThumbnail('s2', async () => 'u2', take, {{ server: none }}),
            broken: await t.clipThumbnail('s3', async () => 'u3', take, {{ server: broken }}),
            photo: await t.clipThumbnail('s4', null, null, {{ server: none }}),
            taken,
        }}; }}""")
    assert result["served"] == "data:image/jpeg;base64,server"
    assert result["fallback"] == "data:image/jpeg;base64,browser"
    assert result["broken"] == "data:image/jpeg;base64,browser"
    assert result["photo"] is None
    assert result["taken"] == ["u2", "u3"]


def test_the_server_picture_is_asked_with_the_id_and_must_be_a_picture(phone):
    result = phone.evaluate(f"""async () => {{
        const t = await import('{THUMBS}');
        const asked = [];
        const hass = (type, ok = true) => ({{ fetchWithAuth: async (url) => (asked.push(url),
            {{ ok, blob: async () => new Blob(['x'], {{ type }}) }}) }});
        return {{
            good: (await t.serverThumbnail(hass('image/jpeg'), 'media-source://media_source/media/a b.mp4'))?.slice(0, 15),
            json: await t.serverThumbnail(hass('application/json'), 'x'),
            refused: await t.serverThumbnail(hass('image/jpeg', false), 'x'),
            asked,
        }}; }}""")
    assert result["good"].startswith("data:image/jpeg")
    assert result["json"] is None
    assert result["refused"] is None
    assert result["asked"][0] == (
        "/api/home_dashboard/clip_thumbnail?id=media-source%3A%2F%2Fmedia_source%2Fmedia%2Fa%20b.mp4"
    )


def test_the_list_asks_home_assistant_for_its_pictures(phone):
    phone.evaluate("caches.delete('home-dashboard-clip-thumbs')")
    open_camera(phone)
    phone.evaluate("""() => {
        window.thumbsAsked = [];
        const sheet = document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('home-dashboard-sheet');
        sheet.hass.fetchWithAuth = async (url) => {
            window.thumbsAsked.push(url);
            const canvas = new OffscreenCanvas(8, 8);
            canvas.getContext('2d').fillRect(0, 0, 8, 8);
            return { ok: true, blob: async () => canvas.convertToBlob({ type: 'image/jpeg' }) };
        };
    }""")
    phone.locator(f"{SHEET} [data-disk-open='upright']").click()
    phone.wait_for_function(
        f"""() => document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('{SHEET}')
        .shadowRoot.querySelectorAll('[data-disk-thumb]').length === 2""",
        timeout=10000,
    )
    asked = phone.evaluate("window.thumbsAsked.filter((url) => url.includes('clip_thumbnail'))")
    assert len(asked) == 2
    assert all("080000-080130.mp4" in url or "093000" in url for url in asked)
