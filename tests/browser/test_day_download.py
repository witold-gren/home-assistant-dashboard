"""A whole day of the list of recordings brought down at once: the share sheet gets all the files together on a tablet
(Photos keeps them), a computer saves them one after another, and more than ten are asked about first."""

from __future__ import annotations

import pytest

from .test_camera_snapshot import open_disk_with_photos
from .test_disk_recordings import SHARE, SHEET, open_camera, open_disk
from .test_recorded_live import YESTERDAY

MODULE = "/custom_components/home_dashboard/www/app/day-download.js"
DAY = f"{SHEET} [data-day-download='{YESTERDAY}']"
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64

# The job on its own: `sizes` of the files in order, `fail` those that do not come the first time.
JOB = f"""async ({{ sizes, fail = [], touch = true, agent = "iPad", refuse = [] }}) => {{
    const m = await import("{MODULE}");
    const log = {{ shared: [], saved: [], states: [] }};
    const failing = new Set(fail);
    let calls = 0;
    const view = {{
        matchMedia: () => ({{ matches: touch }}),
        navigator: {{ userAgent: agent, canShare: () => true, share: async ({{ files }}) => {{
            calls += 1;
            if (refuse.includes(calls)) throw new DOMException("x", "NotAllowedError");
            log.shared.push(files.map((file) => file.name)); }} }},
        fetch: async (url) => {{ const index = Number(url);
            if (failing.delete(index)) return {{ ok: false, status: 500 }};
            return {{ ok: true, blob: async () => ({{ size: sizes[index], type: "image/jpeg" }}) }}; }},
        URL: {{ createObjectURL: () => "blob:x", revokeObjectURL() {{}} }},
        document: {{ createElement: () => ({{ click() {{ log.saved.push(this.download); }}, remove() {{}} }}), body: {{ append() {{}} }} }},
    }};
    const items = sizes.map((_, index) => ({{ index, start: index, photo: true }})).reverse();
    const job = new m.DayDownload({{ items, view, url: async (item) => String(item.index), name: (item) => `p${{item.index}}.jpg`,
        changed: (state) => log.states.push({{ ...state }}) }});
    await job.start();
    let taps = 0;
    while (["ready", "failed"].includes(job.step) && taps < 5) {{ taps += 1; await job.tap(); }}
    return {{ ...log, taps, step: job.step }};
}}"""


def serve(page) -> None:
    page.route("**/media/*.mp4*", lambda route: route.fulfill(status=200, body=MP4, content_type="video/mp4"))
    page.route(
        "**/media/084500.jpg*",
        lambda route: route.fulfill(status=200, body=b"\xff\xd8\xff\xe0", content_type="image/jpeg"),
    )


def test_a_tablet_gets_the_whole_day_in_one_share_sheet_the_oldest_first(phone):
    open_disk_with_photos(phone)
    serve(phone)
    phone.evaluate(SHARE, {"refuseFirst": False})
    phone.locator(DAY).click()
    phone.wait_for_function("window.shared.length === 1")
    (files,) = phone.evaluate("window.shared")
    assert [name[-10:] for name, _ in files] == ["080000.mp4", "084500.jpg", "093000.mp4"]
    assert [kind for _, kind in files] == ["video/mp4", "image/jpeg", "video/mp4"]
    phone.wait_for_selector(f"{DAY}[data-day-download-step='done']")
    phone.wait_for_selector(f"{DAY}[data-day-download-step='idle']")


def test_only_what_the_list_shows_comes_down(phone):
    open_disk_with_photos(phone)
    serve(phone)
    phone.evaluate(SHARE, {"refuseFirst": False})
    phone.locator(f"{SHEET} [data-disk-filter-kind='videos']").click()
    phone.locator(DAY).click()
    phone.wait_for_function("window.shared.length === 1")
    assert {kind for _, kind in phone.evaluate("window.shared[0]")} == {"video/mp4"}
    # One picture has a button of its own already
    phone.locator(f"{SHEET} [data-disk-filter-kind='photos']").click()
    phone.wait_for_selector(DAY, state="detached")


def test_a_share_sheet_not_let_open_waits_for_a_tap(phone):
    open_disk_with_photos(phone)
    serve(phone)
    phone.evaluate(SHARE, {"refuseFirst": True})
    phone.locator(DAY).click()
    phone.wait_for_selector(f"{DAY}[data-day-download-step='ready']")
    assert phone.locator(DAY).inner_text().strip() == "Zapisz 3"
    phone.locator(DAY).click()
    phone.wait_for_function("window.shared.length === 1")


def test_a_computer_saves_every_file(phone):
    open_disk_with_photos(phone)
    serve(phone)
    names = []
    phone.on("download", lambda download: names.append(download.suggested_filename[-10:]))
    phone.locator(DAY).click()
    phone.wait_for_selector(f"{DAY}[data-day-download-step='done']")
    phone.wait_for_timeout(300)
    assert names == ["080000.mp4", "084500.jpg", "093000.mp4"]


def fill_day(page, count: int) -> None:
    page.evaluate(
        f"""async (count) => {{ const sheet = document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('{SHEET}');
        const [first, ...rest] = sheet._disk.days_loaded; const clip = first.items.find((item) => !item.photo);
        const items = Array.from({{ length: count }}, (_, index) => ({{ ...clip, start: clip.start + index, photo: index > 0, thumbnail: 'x.jpg' }}));
        sheet._disk = {{ ...sheet._disk, days_loaded: [{{ ...first, items }}, ...rest] }}; await sheet.updateComplete; }}""",
        count,
    )


@pytest.mark.parametrize(("count", "asked"), [(10, False), (11, True)])
def test_more_than_ten_are_asked_about(phone, count: int, asked: bool):
    open_disk(phone)
    serve(phone)
    phone.evaluate(SHARE, {"refuseFirst": False})
    fill_day(phone, count)
    phone.locator(DAY).click()
    ask = phone.locator(f"{SHEET} [data-day-ask]")
    if asked:
        ask.wait_for()
        text = ask.inner_text()
        assert "11" in text and "Zdjęcia: 10, filmy: 1" in text
        phone.locator(f"{SHEET} [data-day-ask-no]").click()
        ask.wait_for(state="detached")
        assert phone.evaluate("window.shared.length") == 0
        phone.locator(DAY).click()
        phone.locator(f"{SHEET} [data-day-ask-yes]").click()
    phone.wait_for_function("window.shared.length === 1")
    assert ask.count() == 0
    assert len(phone.evaluate("window.shared[0]")) == count


def test_a_tap_stops_and_leaving_the_list_stops_too(phone):
    open_disk(phone)
    phone.route("**/media/*.mp4*", lambda route: None)
    phone.evaluate(SHARE, {"refuseFirst": False})
    phone.locator(DAY).click()
    phone.wait_for_selector(f"{DAY}[data-day-download-step='loading']")
    phone.locator(DAY).click()
    phone.wait_for_selector(f"{DAY}[data-day-download-step='idle']")
    phone.locator(DAY).click()
    phone.wait_for_selector(f"{DAY}[data-day-download-step='loading']")
    phone.locator(f"{SHEET} header button").first.click()
    phone.wait_for_selector(f"{SHEET} .panel[data-kind='camera']")
    assert phone.evaluate(
        f"document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('{SHEET}')._day === null"
    )


def test_everyone_may_bring_a_day_down(phone):
    open_camera(phone, admin=False)
    phone.locator(f"{SHEET} [data-disk-open='upright']").click()
    phone.wait_for_selector(DAY)


def test_a_day_too_big_for_the_memory_comes_in_parts(phone):
    big = 120 * 1024 * 1024
    done = phone.evaluate(JOB, {"sizes": [big] * 6, "refuse": [2]})
    # four are brought at once, over the limit already; the rest waits for its own sheet
    assert done["shared"] == [["p0.jpg", "p1.jpg", "p2.jpg", "p3.jpg"], ["p4.jpg", "p5.jpg"]]
    assert done["taps"] == 1 and done["step"] == "done"


def test_android_gets_ten_files_at_a_time(phone):
    done = phone.evaluate(JOB, {"sizes": [1] * 23, "agent": "Linux; Android 15"})
    assert [len(part) for part in done["shared"]] == [10, 10, 3]
    many = phone.evaluate(JOB, {"sizes": [1] * 23})
    assert [len(part) for part in many["shared"]] == [23]


def test_what_did_not_come_is_said_and_only_that_is_tried_again(phone):
    done = phone.evaluate(JOB, {"sizes": [1] * 5, "fail": [1, 3]})
    assert done["shared"] == [["p0.jpg", "p2.jpg", "p4.jpg"], ["p1.jpg", "p3.jpg"]]
    assert next(state for state in done["states"] if state["step"] == "failed")["missing"] == 2
    assert done["step"] == "done"


def test_two_files_of_one_second_have_names_of_their_own(phone):
    names = phone.evaluate(
        f"""async () => (await import("{MODULE}")).distinctNames(["a-100.jpg", "a-100.jpg", "a-100.jpg", "a-100.mp4"])"""
    )
    assert names == ["a-100.jpg", "a-100-2.jpg", "a-100-3.jpg", "a-100.mp4"]


def test_the_button_is_level_with_the_date_and_the_filter_is_in_line_with_the_days(phone):
    open_disk_with_photos(phone)
    middle = """(node) => { const box = node.getBoundingClientRect(); return box.top + box.height / 2; }"""
    assert (
        abs(
            phone.locator(DAY).evaluate(middle)
            - phone.locator(f"{SHEET} .sd-day h3 small").first.evaluate(middle)
        )
        < 2
    )
    assert phone.locator(f"{SHEET} [data-disk-filter]").bounding_box()["x"] == 16
