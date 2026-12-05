"""A picture of a camera from its window: a frame of the live view while it plays, else one the camera takes; the
button greys with a turning circle, then turns green or red. The pictures stand among the clips of the recordings."""

from __future__ import annotations

from .test_disk_recordings import SHEET, open_camera
from .test_recorded_live import YESTERDAY

SIDE = {"width": 874, "height": 402}
CAMERA_SHEET = """() => document.querySelector("home-dashboard-chrome").shadowRoot.querySelector("home-dashboard-sheet")"""

# Home Assistant answering the integration's endpoint: after `delay` ms, kept or refused.
FETCH = """({ fail, delay }) => {
    window.snaps = [];
    const sheet = document.querySelector("home-dashboard-chrome").shadowRoot.querySelector("home-dashboard-sheet");
    sheet.hass.fetchWithAuth = async (url, init) => {
        window.snaps.push({ url, method: init?.method, body: init?.body ? { size: init.body.size, type: init.body.type } : null });
        await new Promise((resolve) => setTimeout(resolve, delay));
        return fail
            ? { ok: false, status: 504, json: async () => ({ error: "The camera did not send a picture in time" }) }
            : { ok: true, status: 200, json: async () => ({ name: "084500.jpg" }) };
    };
}"""

# A video that plays: a canvas drawn into a stream, as a live view would be.
LIVE_VIDEO = """async () => {
    const canvas = document.createElement("canvas");
    canvas.width = 640; canvas.height = 360;
    const context = canvas.getContext("2d");
    let hue = 0;
    setInterval(() => { context.fillStyle = `hsl(${(hue += 20) % 360} 70% 50%)`; context.fillRect(0, 0, 640, 360); }, 30);
    const video = document.createElement("video");
    video.muted = true; video.playsInline = true;
    video.srcObject = canvas.captureStream(30);
    document.body.append(video);
    await video.play();
    while (!video.videoWidth) await new Promise((resolve) => setTimeout(resolve, 20));
    window.liveVideo = video;
}"""


def answer(page, fail: bool = False, delay: int = 300) -> None:
    page.evaluate(FETCH, {"fail": fail, "delay": delay})


def step(page, where: str) -> str:
    return page.locator(f"{SHEET} [data-snap='{where}']").get_attribute("data-snap-step")


def test_upright_the_button_stands_right_of_the_recordings_button(phone):
    open_camera(phone)
    snap = phone.locator(f"{SHEET} [data-snap='upright']").bounding_box()
    disk = phone.locator(f"{SHEET} [data-disk-open='upright']").bounding_box()
    assert abs(snap["y"] - disk["y"]) < 1
    assert disk["x"] + disk["width"] < snap["x"] < disk["x"] + disk["width"] + 20
    assert not phone.locator(f"{SHEET} [data-snap='side']").is_visible()


def test_without_the_live_view_the_camera_takes_the_picture(phone):
    open_camera(phone)
    answer(phone)
    phone.locator(f"{SHEET} [data-snap='upright']").click()
    assert step(phone, "upright") == "loading"
    assert phone.locator(f"{SHEET} [data-snap='upright'] [data-snap-spinner]").is_visible()
    assert phone.locator(f"{SHEET} [data-snap='upright']").is_disabled()
    phone.wait_for_selector(f"{SHEET} [data-snap='upright'][data-snap-step='done']")
    (sent,) = phone.evaluate("window.snaps")
    assert sent["url"] == "/api/home_dashboard/snapshot?entity_id=camera.slup"
    assert sent["method"] == "POST" and sent["body"] is None
    # Green for a moment, then as it was.
    phone.wait_for_selector(f"{SHEET} [data-snap='upright'][data-snap-step='idle']", timeout=4000)


def test_a_picture_not_taken_turns_the_button_red_for_a_moment(phone):
    open_camera(phone)
    answer(phone, fail=True, delay=50)
    phone.locator(f"{SHEET} [data-snap='upright']").click()
    phone.wait_for_selector(f"{SHEET} [data-snap='upright'][data-snap-step='failed']")
    assert "Nie udało się" in phone.locator(f"{SHEET} [data-snap='upright']").get_attribute("aria-label")
    phone.wait_for_selector(f"{SHEET} [data-snap='upright'][data-snap-step='idle']", timeout=4000)


def test_on_its_side_the_button_stands_over_the_talk_button(phone):
    open_camera(phone, SIDE)
    snap = phone.locator(f"{SHEET} [data-snap='side']")
    assert snap.is_visible()
    assert not phone.locator(f"{SHEET} [data-snap='upright']").is_visible()
    box = snap.bounding_box()
    line = phone.locator(f"{SHEET} [data-open-line]").bounding_box()
    # In the right column, over the button of the line of time (and the talk button when there is one).
    assert abs((box["x"] + box["width"]) - (line["x"] + line["width"])) < 2
    talk = phone.locator(f"{SHEET} .stage .voice")
    if talk.count():
        assert box["y"] + box["height"] <= talk.bounding_box()["y"]
    else:
        # No talk button: it takes its place, 12 px over the button of the line of time.
        assert abs(line["y"] - (box["y"] + box["height"]) - 12) <= 1
    answer(phone, delay=50)
    snap.click()
    phone.wait_for_selector(f"{SHEET} [data-snap='side'][data-snap-step='done']")


def test_the_picture_alone_hides_the_button_too(phone):
    open_camera(phone, SIDE)
    phone.locator(f"{SHEET} .stage").click(position={"x": 200, "y": 250})
    phone.wait_for_timeout(450)
    assert not phone.locator(f"{SHEET} [data-snap='side']").is_visible()


def test_while_the_live_view_plays_its_frame_is_kept(phone):
    open_camera(phone)
    phone.evaluate(LIVE_VIDEO)
    answer(phone, delay=50)
    phone.evaluate(
        f"""() => {{ const sheet = ({CAMERA_SHEET})();
            sheet._live = true; sheet._liveShown = true; sheet._videos = () => [window.liveVideo]; }}"""
    )
    phone.locator(f"{SHEET} [data-snap='upright']").click()
    phone.wait_for_selector(f"{SHEET} [data-snap='upright'][data-snap-step='done']")
    (sent,) = phone.evaluate("window.snaps")
    assert sent["body"]["type"] == "image/jpeg" and sent["body"]["size"] > 1000


def test_a_frame_is_taken_at_the_size_of_the_video(phone):
    phone.evaluate(LIVE_VIDEO)
    frame = phone.evaluate(
        """async () => {
            const m = await import("/custom_components/home_dashboard/www/app/recordings.js");
            const blob = await m.grabFrame(window.liveVideo);
            const bitmap = await createImageBitmap(blob);
            return { type: blob.type, width: bitmap.width, height: bitmap.height };
        }"""
    )
    assert frame == {"type": "image/jpeg", "width": 640, "height": 360}


def test_a_video_without_a_picture_yet_gives_no_frame(phone):
    error = phone.evaluate(
        """async () => {
            const m = await import("/custom_components/home_dashboard/www/app/recordings.js");
            try { await m.grabFrame(document.createElement("video")); return null; } catch (e) { return e.message; }
        }"""
    )
    assert error == "No picture in the video yet"


# The pictures among the recordings ----------------------------------------------------------------------------
PHOTOS = """({ day }) => {
    const original = window.dashboard.hass;
    window.dashboard.hass = (overrides) => {
        const instance = original(overrides);
        const ask = instance.callWS;
        instance.callWS = async (message) => {
            const id = message.media_content_id ?? "";
            if (message.type === "media_source/browse_media" && id.includes("/snapshots/")) {
                if (id.includes("/local/")) throw { code: "browse_media_failed" };
                if (id.endsWith("/snapshots/slup")) return { children: [{ title: day }] };
                if (id.endsWith(`/snapshots/slup/${day}`))
                    return { children: [{ title: "084500.jpg", media_content_id: `${id}/084500.jpg` }, { title: "notes.txt" }] };
                return { children: [] };
            }
            return ask(message);
        };
        return instance;
    };
}"""


def open_disk_with_photos(page) -> None:
    open_camera(page)
    page.evaluate(PHOTOS, {"day": YESTERDAY})
    # Mounted again with the pictures in the media folder.
    open_camera(page)
    page.locator(f"{SHEET} [data-disk-open='upright']").click()
    page.wait_for_selector(f"{SHEET} [data-disk-photo]")


def test_a_picture_stands_among_the_clips_with_its_time_only(phone):
    open_disk_with_photos(phone)
    times = phone.locator(f"{SHEET} [data-disk-day='{YESTERDAY}'] strong").all_text_contents()
    assert times == ["09:30", "08:45", "08:00"]
    photo = phone.locator(f"{SHEET} [data-disk-photo]")
    assert " s" not in photo.locator("small").text_content()
    assert photo.locator("[data-download]").count() == 1
    assert photo.locator("[data-remove]").count() == 1


def test_a_tap_shows_the_picture_and_another_closes_it(phone):
    open_disk_with_photos(phone)
    phone.locator(f"{SHEET} [data-disk-photo]").click()
    phone.wait_for_selector(f"{SHEET} [data-photo-view] img")
    assert "084500.jpg" in phone.locator(f"{SHEET} [data-photo-view] img").get_attribute("src")
    phone.locator(f"{SHEET} [data-photo-view]").click()
    phone.wait_for_selector(f"{SHEET} [data-photo-view]", state="detached")
    # The window of recordings is still there: a picture does not go back to the camera.
    assert phone.locator(f"{SHEET} [data-disk-clip]").count() == 3


def test_a_picture_downloads_as_a_jpeg(phone):
    open_disk_with_photos(phone)
    phone.route(
        "**/media/084500.jpg*",
        lambda route: route.fulfill(status=200, body=b"\xff\xd8\xff\xe0", content_type="image/jpeg"),
    )
    with phone.expect_download() as download:
        phone.locator(f"{SHEET} [data-disk-photo] [data-download]").click()
    assert download.value.suggested_filename.endswith(f"-{YESTERDAY}-084500.jpg")


def test_the_pictures_and_the_clips_make_one_list(phone):
    result = phone.evaluate(
        """async () => {
            const m = await import("/custom_components/home_dashboard/www/app/recordings.js");
            const clips = { days: async () => ["2026-11-30", "2026-11-29"], day: async () => ({ ranges: [{ start: 1 }], events: [] }),
                url: async () => "clip",
                // A method of the source, as the files have it: it needs its source as `this`.
                async download(item) { return `${await this.url(item)}.mp4`; } };
            const photos = { days: async () => ["2026-11-30", "2026-12-01"], day: async () => [{ start: 2, photo: true }],
                url: async () => "photo.jpg" };
            const both = m.diskSource(clips, photos);
            const broken = m.diskSource(clips, { days: async () => { throw new Error("x"); }, day: async () => { throw new Error("x"); } });
            const alone = m.diskSource(null, photos);
            return {
                days: (await both.days()).sort(),
                day: await both.day("2026-11-30"),
                urls: [await both.download({ photo: true }), await both.download({})],
                broken: [await broken.days(), (await broken.day("2026-11-30")).photos],
                alone: [await alone.days(), (await alone.day("2026-12-01")).ranges],
                folder: m.snapshotFolder("camera.garden_back"),
            };
        }"""
    )
    assert result["days"] == ["2026-11-29", "2026-11-30", "2026-12-01"]
    assert result["day"] == {"ranges": [{"start": 1}], "events": [], "photos": [{"start": 2, "photo": True}]}
    assert result["urls"] == ["photo.jpg", "clip.mp4"]
    assert result["broken"] == [["2026-11-30", "2026-11-29"], []]
    assert result["alone"] == [["2026-11-30", "2026-12-01"], []]
    assert result["folder"] == "snapshots/garden_back"


def test_another_window_starts_with_the_button_ready(phone):
    open_camera(phone)
    answer(phone, delay=3000)
    phone.locator(f"{SHEET} [data-snap='upright']").click()
    assert step(phone, "upright") == "loading"
    open_camera(phone)
    assert step(phone, "upright") == "idle"


def test_how_long_a_live_view_plays(phone):
    limits = phone.evaluate(
        """async () => {
            const m = await import("/custom_components/home_dashboard/www/app/sheet-shared.js");
            const of = (live_limit) => m.liveLimitMs({ cameras: { live_limit } });
            return [m.liveLimitMs({}), of(300), of(5), of(99999), of("abc"), of(0)];
        }"""
    )
    assert limits == [120000, 300000, 30000, 1800000, 120000, 120000]


def test_a_live_view_stops_after_the_time_set(phone):
    phone.clock.install()
    open_camera(phone)
    phone.evaluate(
        f"""() => {{ const sheet = ({CAMERA_SHEET})();
            sheet.config = {{ ...sheet.config, cameras: {{ ...sheet.config.cameras, live_limit: 300 }} }};
            sheet._mountLive = async () => {{ sheet._live = {{}}; }};
            sheet._stopLive = () => {{ window.stoppedAt = Date.now(); sheet._live = null; }};
            window.startedAt = Date.now(); sheet._startLive("camera.slup"); }}"""
    )
    phone.clock.run_for(200_000)
    assert phone.evaluate("window.stoppedAt ?? null") is None
    phone.clock.run_for(101_000)
    assert phone.evaluate("window.stoppedAt - window.startedAt") >= 300_000


def test_a_picture_opened_in_a_list_scrolled_down_fills_the_screen(phone):
    from .test_disk_recordings import _on_screen, _scroll_disk_to_end

    open_disk_with_photos(phone)
    _scroll_disk_to_end(phone)
    phone.locator(f"{SHEET} [data-disk-photo]").dispatch_event("click")
    phone.wait_for_selector(f"{SHEET} [data-photo-view] img")
    _on_screen(phone, f"{SHEET} [data-photo-view]")
    assert phone.locator(f"{SHEET} [data-photo-view]").bounding_box()["y"] == 0
