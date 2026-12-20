"""Recordings on a camera's own card (`sd_recordings`): listed by day in their own window, brought down to the disk on
a tap, and one already on the disk shown on the line of time."""

from __future__ import annotations

from .test_recorded_live import SETUP, YESTERDAY
from .test_shortcuts import mount_admin

SHEET = "home-dashboard-sheet"
OLDER = "2026-05-02"

CARD = """(arg) => {
    const snapshot = window.dashboard.snapshot;
    snapshot.states["camera.slup"].attributes.sd_recordings = { list: "neolink/sd_recordings", download: "neolink/sd_download" };
    const clip = (day, from, to, extra = {}) => ({ file: `${day}/${from.replaceAll(":", "")}-${to.replaceAll(":", "")}.mp4`,
        start: `${day}T${from}`, end: `${day}T${to}`, kinds: "pir, people", size: 1000, local: false, downloading: false,
        thumbnail: null, ...extra });
    window.cardClips = [
        clip(arg.older, "10:00:00", "10:00:30", { thumbnail: "/api/neolink/sd_thumbnail/a?authSig=x" }),
        clip(arg.yesterday, "08:00:00", "08:01:30", { local: true, thumbnail: "/api/neolink/sd_thumbnail/b?authSig=x" }),
        clip(arg.yesterday, "12:25:59", "12:26:09"),
    ];
    const asked = window.asked;
    const hass = window.dashboard.hass;
    window.dashboard.hass = (overrides) => {
        const base = hass(overrides);
        const callWS = base.callWS;
        return { ...base, callWS: async (message) => {
            if (message.type === "neolink/sd_recordings") {
                asked.push(message);
                if (message.refresh && window.holdRefresh) return new Promise(() => {});
                return { updated: "2026-11-11T10:00:00", refreshing: Boolean(window.cardRefreshing), error: null, recordings: window.cardClips };
            }
            if (message.type === "neolink/sd_download") {
                asked.push(message);
                return { started: true };
            }
            if (message.type === "neolink/sd_delete") {
                asked.push(message);
                if (window.cardRefuses) return { deleted: [], failed: message.files };
                window.cardClips = window.cardClips.filter((clip) => !message.files.includes(clip.file));
                return { deleted: message.files, failed: [] };
            }
            return callWS(message);
        } };
    };
}"""


def open_card(page, with_card: bool = True) -> None:
    page.evaluate(
        SETUP,
        {
            "recording": True,
            "folder": "media-source://media_source/media/eufy/T86P2ABC",
            "path": None,
            "yesterday": YESTERDAY,
            "longAgo": OLDER,
        },
    )
    if with_card:
        page.evaluate(CARD, {"yesterday": YESTERDAY, "older": OLDER})
    mount_admin(page, {"cameras": {"tiles": ["image.slup_last_screen"]}})
    page.evaluate("""() => document.querySelector('home-dashboard-chrome')
        .open({ type: 'sheet', sheet: { kind: 'camera', entityId: 'image.slup_last_screen' } })""")
    page.wait_for_selector(f"{SHEET} home-dashboard-timeline", state="attached")


def asked(page, kind: str) -> list:
    return page.evaluate(f"window.asked.filter((m) => m.type === '{kind}')")


def open_sd(page) -> None:
    open_card(page)
    page.locator(f"{SHEET} [data-sd-open]").click()
    page.wait_for_selector(f"{SHEET} [data-sd-clip]")


def test_only_a_camera_that_keeps_recordings_on_its_card_has_the_button(phone):
    open_card(phone, with_card=False)
    assert phone.locator(f"{SHEET} [data-sd-open]").count() == 0


def test_the_recordings_stand_by_day_newest_first_and_the_card_is_asked_once(phone):
    open_sd(phone)
    days = phone.locator(f"{SHEET} [data-sd-day]").evaluate_all(
        "(days) => days.map((day) => day.dataset.sdDay)"
    )
    assert days == [YESTERDAY, OLDER]
    clips = phone.locator(f"{SHEET} [data-sd-day='{YESTERDAY}'] [data-sd-clip]").evaluate_all(
        "(clips) => clips.map((clip) => clip.dataset.sdClip)"
    )
    assert clips == [f"{YESTERDAY}/122559-122609.mp4", f"{YESTERDAY}/080000-080130.mp4"]
    lists = asked(phone, "neolink/sd_recordings")
    assert [message["refresh"] for message in lists[:2]] == [False, True]
    assert all(message["entity_id"] == "camera.slup" for message in lists)
    assert "Lista z" in phone.locator(f"{SHEET} [data-sd-status]").inner_text()


def test_while_the_camera_is_asked_the_list_says_it_loads(phone):
    open_card(phone)
    phone.evaluate("() => { window.cardRefreshing = true; }")
    open_sd(phone)
    assert phone.locator(f"{SHEET} [data-sd-status]").inner_text().strip() == "Wczytuję dane z karty…"


def test_a_tap_brings_a_recording_down_and_it_shows_as_coming(phone):
    open_sd(phone)
    file = f"{YESTERDAY}/122559-122609.mp4"
    phone.locator(f"{SHEET} [data-sd-download='{file}']").click()
    phone.wait_for_selector(f"{SHEET} [data-sd-busy='{file}']")
    assert asked(phone, "neolink/sd_download") == [
        {"type": "neolink/sd_download", "entity_id": "camera.slup", "files": [file]}
    ]
    # The list says what happened next: on the disk, with the green mark.
    phone.evaluate(f"window.cardClips.find((clip) => clip.file === '{file}').local = true")
    phone.wait_for_selector(f"{SHEET} [data-sd-local='{file}']", timeout=8000)


def test_a_recording_on_the_disk_opens_the_line_of_time_at_it(phone):
    open_sd(phone)
    phone.locator(f"{SHEET} [data-sd-local='{YESTERDAY}/080000-080130.mp4']").click()
    phone.wait_for_selector(f"{SHEET} .panel[data-kind='camera']")
    phone.wait_for_function(
        "window.asked.some((m) => m.type === 'media_source/resolve_media')", timeout=10000
    )
    resolved = phone.evaluate(
        "window.asked.filter((m) => m.type === 'media_source/resolve_media').map((m) => m.media_content_id.split('/').pop())"
    )
    assert resolved[-1] == "080000-080130.mp4"


def test_pictures_are_asked_for_the_recordings_in_sight(phone):
    open_sd(phone)
    phone.wait_for_function(
        "window.asked.some((m) => m.type === 'neolink/sd_recordings' && (m.thumbnails ?? []).length)",
        timeout=8000,
    )
    wanted = [
        message.get("thumbnails")
        for message in asked(phone, "neolink/sd_recordings")
        if message.get("thumbnails")
    ]
    assert wanted[0] == [f"{YESTERDAY}/122559-122609.mp4"]


def test_the_window_goes_back_to_the_camera(phone):
    open_sd(phone)
    phone.locator(f"{SHEET} [data-back]").click()
    phone.wait_for_selector(f"{SHEET} .panel[data-kind='camera']")


def test_a_day_comes_down_whole_with_one_tap_oldest_first(phone):
    open_sd(phone)
    day = f"{SHEET} [data-sd-day='{YESTERDAY}']"
    # One of the two is on the disk already: only the other is asked for.
    assert phone.locator(f"{day} [data-sd-day-download]").text_content().strip() == "1"
    phone.locator(f"{day} [data-sd-day-download]").click()
    assert asked(phone, "neolink/sd_download")[-1]["files"] == [f"{YESTERDAY}/122559-122609.mp4"]
    phone.wait_for_selector(f"{day} [data-sd-day-busy]")
    # Once all of it is on the disk, the day says so.
    phone.evaluate(
        f"window.cardClips.find((clip) => clip.file === '{YESTERDAY}/122559-122609.mp4').local = true"
    )
    phone.wait_for_selector(f"{day} [data-sd-day-done]", timeout=8000)


def test_the_copy_on_the_disk_is_deleted_and_the_card_kept(phone):
    open_sd(phone)
    local = f"{SHEET} [data-sd-clip='{YESTERDAY}/080000-080130.mp4']"
    phone.locator(f"{local} [data-remove]").click()
    # The bin asks, and does not play the recording its tile would.
    assert phone.locator(f"{SHEET} .panel[data-kind='camera']").count() == 0
    phone.locator(f"{SHEET} [data-remove-yes]").click()
    phone.wait_for_function("window.asked.some((m) => m.type === 'media_source/local_source/remove')")
    removed = [
        m["media_content_id"]
        for m in phone.evaluate("window.asked")
        if m.get("type") == "media_source/local_source/remove"
    ]
    assert removed == [f"media-source://media_source/media/eufy/T86P2ABC/{YESTERDAY}/080000-080130.mp4"]
    # Nothing asked of the card itself.
    assert asked(phone, "neolink/sd_download") == []


def test_a_copy_the_camera_turned_down_stops_turning_and_says_why(phone):
    # The camera refuses (busy with a live view): the recording never shows as coming, nor on the disk.
    phone.clock.install()
    open_sd(phone)
    file = f"{YESTERDAY}/122559-122609.mp4"
    phone.locator(f"{SHEET} [data-sd-download='{file}']").click()
    phone.wait_for_selector(f"{SHEET} [data-sd-busy='{file}']")
    phone.clock.run_for(25_000)
    phone.wait_for_selector(f"{SHEET} [data-sd-download='{file}']")
    assert "zajęta podglądem" in phone.locator(f"{SHEET} .panel").inner_text()


def test_a_copy_waiting_behind_another_one_is_not_given_up(phone):
    phone.clock.install()
    open_sd(phone)
    file = f"{YESTERDAY}/122559-122609.mp4"
    phone.locator(f"{SHEET} [data-sd-download='{file}']").click()
    phone.evaluate(f"window.cardClips.find((clip) => clip.file.startsWith('{OLDER}')).downloading = true")
    phone.clock.run_for(25_000)
    assert phone.locator(f"{SHEET} [data-sd-busy='{file}']").count() == 1


def a_day_coming_down(page, active: bool | None) -> str:
    """Three recordings of yesterday coming down, the middle one copied now (`active`); None: an older bridge."""
    day = YESTERDAY
    page.evaluate(
        """([day, active]) => {
            const clip = (from, to, extra) => ({ file: `${day}/${from.replaceAll(":", "")}-${to.replaceAll(":", "")}.mp4`,
                start: `${day}T${from}`, end: `${day}T${to}`, kinds: "pir", size: 1000, local: false,
                downloading: true, thumbnail: null, ...extra });
            const mark = (value) => (active === null ? {} : { active: value });
            window.cardClips = [clip("14:00:00", "14:00:20", mark(false)), clip("15:00:00", "15:00:20", mark(active)),
                clip("16:00:00", "16:00:20", mark(false))];
        }""",
        [day, active],
    )
    return f"{day}/150000-150020.mp4"


def test_the_recording_copied_now_turns_and_the_others_wait_still(phone):
    open_card(phone)
    now = a_day_coming_down(phone, True)
    phone.locator(f"{SHEET} [data-sd-open]").click()
    phone.wait_for_selector(f"{SHEET} [data-sd-active]")
    assert phone.locator(f"{SHEET} [data-sd-active]").get_attribute("data-sd-busy") == now
    assert phone.locator(f"{SHEET} [data-sd-clip='{now}']").evaluate(
        "(el) => el.classList.contains('active')"
    )
    assert phone.locator(f"{SHEET} [data-sd-queued]").count() == 2
    assert phone.locator(f"{SHEET} [data-sd-queued]").first.get_attribute("aria-label") == "Czeka w kolejce"
    # Orange for the one coming down now, grey for the waiting ones (green once on the disk).
    colour = "(el) => getComputedStyle(el).backgroundColor"
    assert phone.locator(f"{SHEET} [data-sd-active]").evaluate(colour) == "rgb(255, 159, 10)"
    assert phone.locator(f"{SHEET} [data-sd-queued]").first.evaluate(colour) == "rgba(0, 0, 0, 0.4)"
    # Nothing pulses: the waiting ones stand still, the day says how many are left.
    pulsing = phone.locator(f"{SHEET} .sd-mark ha-icon, {SHEET} .sd-day-action ha-icon").evaluate_all(
        "(icons) => icons.filter((icon) => getComputedStyle(icon).animationName === 'sd-pulse').length"
    )
    assert pulsing == 0
    day = phone.locator(f"{SHEET} [data-sd-day='{YESTERDAY}'] [data-sd-day-busy]")
    assert day.get_attribute("data-sd-day-left") == "3"
    assert "zostało 3" in day.inner_text()


def test_an_older_bridge_without_the_active_one_keeps_one_mark_for_all(phone):
    open_card(phone)
    a_day_coming_down(phone, None)
    phone.locator(f"{SHEET} [data-sd-open]").click()
    phone.wait_for_selector(f"{SHEET} [data-sd-busy]")
    assert phone.locator(f"{SHEET} [data-sd-busy]").count() == 3
    assert phone.locator(f"{SHEET} [data-sd-queued]").count() == 0
    assert phone.locator(f"{SHEET} [data-sd-active]").count() == 0


VIEW = f"{SHEET} [data-sd-view]"


def open_view(page, file: str) -> None:
    page.locator(f"{SHEET} [data-sd-clip='{file}'] .sd-text").click()
    page.wait_for_selector(f"{SHEET} [data-sd-view='{file}']")


def test_a_tile_shows_the_recording_big_and_one_on_the_disk_plays_there(phone):
    open_sd(phone)
    file = f"{YESTERDAY}/080000-080130.mp4"
    mark = phone.locator(f"{SHEET} [data-sd-local='{file}']")
    assert mark.locator("ha-icon").get_attribute("icon") == "mdi:play"
    assert mark.get_attribute("aria-label") == "Na dysku: odtwórz w widoku kamery"
    open_view(phone, file)
    picture = phone.locator(f"{VIEW} [data-sd-view-picture]")
    assert picture.get_attribute("src") == "/api/neolink/sd_thumbnail/b?authSig=x"
    # Big: most of the width of the phone, not a tile.
    assert picture.bounding_box()["width"] > 300
    assert "2 / 3" in phone.locator(VIEW).inner_text()
    phone.locator(f"{VIEW} [data-sd-view-play]").click()
    phone.wait_for_selector(f"{VIEW} [data-sd-view-video]")
    resolved = phone.evaluate(
        "window.asked.filter((m) => m.type === 'media_source/resolve_media').map((m) => m.media_content_id.split('/').pop())"
    )
    assert resolved[-1] == "080000-080130.mp4"
    # Played there, not in the camera view.
    assert phone.locator(f"{SHEET} .panel[data-kind='sd']").count() == 1


def test_the_arrows_keys_and_a_swipe_go_through_the_recordings(phone):
    open_sd(phone)
    newest, local, oldest = (
        f"{YESTERDAY}/122559-122609.mp4",
        f"{YESTERDAY}/080000-080130.mp4",
        f"{OLDER}/100000-100030.mp4",
    )
    open_view(phone, newest)
    # The newest has no picture yet: none is shown and it is asked for, with the next ones.
    assert phone.locator(f"{VIEW} [data-sd-view-picture]").count() == 0
    wanted = phone.evaluate(
        "[...document.querySelector('home-dashboard-chrome').shadowRoot.querySelector('home-dashboard-sheet')._sdWanted]"
    )
    assert newest in wanted
    assert phone.locator(f"{VIEW} [data-sd-view-prev]").is_disabled()
    phone.locator(f"{VIEW} [data-sd-view-next]").click()
    phone.wait_for_selector(f"{SHEET} [data-sd-view='{local}']")
    phone.keyboard.press("ArrowRight")
    phone.wait_for_selector(f"{SHEET} [data-sd-view='{oldest}']")
    assert phone.locator(f"{VIEW} [data-sd-view-next]").is_disabled()
    phone.keyboard.press("ArrowLeft")
    phone.wait_for_selector(f"{SHEET} [data-sd-view='{local}']")


def test_a_recording_is_brought_down_from_the_big_view(phone):
    open_sd(phone)
    file = f"{YESTERDAY}/122559-122609.mp4"
    open_view(phone, file)
    phone.locator(f"{VIEW} [data-sd-view-download]").click()
    phone.wait_for_selector(f"{VIEW} [data-sd-view-queued]")
    assert asked(phone, "neolink/sd_download") == [
        {"type": "neolink/sd_download", "entity_id": "camera.slup", "files": [file]}
    ]
    # Coming down now (the card names it): orange.
    phone.evaluate(
        f"Object.assign(window.cardClips.find((clip) => clip.file === '{file}'), {{ downloading: true, active: true }})"
    )
    phone.wait_for_selector(f"{VIEW} [data-sd-view-active]", timeout=8000)
    colour = phone.locator(f"{VIEW} [data-sd-view-active]").evaluate(
        "(el) => getComputedStyle(el).backgroundColor"
    )
    assert colour == "rgb(255, 159, 10)"
    # On the disk: it can be played.
    phone.evaluate(
        f"Object.assign(window.cardClips.find((clip) => clip.file === '{file}'), {{ downloading: false, active: false, local: true }})"
    )
    phone.wait_for_selector(f"{VIEW} [data-sd-view-play]", timeout=8000)


def test_esc_and_a_tap_beside_close_the_big_view_not_the_window(phone):
    open_sd(phone)
    file = f"{OLDER}/100000-100030.mp4"
    open_view(phone, file)
    phone.keyboard.press("Escape")
    phone.wait_for_selector(VIEW, state="detached")
    assert phone.locator(f"{SHEET} .panel[data-kind='sd']").count() == 1
    open_view(phone, file)
    phone.mouse.click(5, 5)
    phone.wait_for_selector(VIEW, state="detached")
    assert phone.locator(f"{SHEET} .panel[data-kind='sd']").count() == 1


def test_the_marks_of_a_tile_keep_their_own_taps(phone):
    open_sd(phone)
    file = f"{YESTERDAY}/122559-122609.mp4"
    phone.locator(f"{SHEET} [data-sd-download='{file}']").click()
    phone.wait_for_selector(f"{SHEET} [data-sd-busy='{file}']")
    assert phone.locator(VIEW).count() == 0


def open_battery_sd(page) -> None:
    """A camera on a battery: its card would wake it (`wakes_camera`)."""
    open_card(page)
    page.evaluate(
        """() => { window.dashboard.snapshot.states["camera.slup"].attributes.sd_recordings.wakes_camera = true; }"""
    )
    page.locator(f"{SHEET} [data-sd-open]").click()
    page.wait_for_selector(f"{SHEET} [data-sd-clip]")


def test_a_camera_on_a_battery_is_not_woken_until_sync(phone):
    phone.clock.install()
    open_battery_sd(phone)
    phone.clock.run_for(10_000)
    lists = asked(phone, "neolink/sd_recordings")
    # Only what the bridge remembers, asked again every few seconds; no card read, no pictures (they wake it too).
    assert len(lists) > 1
    assert not any(message["refresh"] for message in lists)
    assert not any(message.get("thumbnails") for message in lists)
    sync = phone.locator(f"{SHEET} header [data-sd-sync]")
    assert sync.inner_text().strip() == "Synchronizuj"
    sync.click()
    phone.wait_for_function("window.asked.some((m) => m.type === 'neolink/sd_recordings' && m.refresh)")
    phone.clock.run_for(4_000)
    phone.wait_for_function(
        "window.asked.some((m) => m.type === 'neolink/sd_recordings' && (m.thumbnails ?? []).length)"
    )
    assert len([m for m in asked(phone, "neolink/sd_recordings") if m["refresh"]]) == 1


def test_sync_waits_while_the_card_is_read(phone):
    open_battery_sd(phone)
    phone.evaluate("() => { window.holdRefresh = true; }")
    sync = phone.locator(f"{SHEET} header [data-sd-sync]")
    sync.click()
    phone.wait_for_selector(f"{SHEET} header [data-sd-sync][disabled] .spinner")


def test_a_camera_on_power_is_read_at_once_and_has_no_sync(phone):
    open_sd(phone)
    phone.wait_for_function("window.asked.some((m) => m.type === 'neolink/sd_recordings' && m.refresh)")
    assert phone.locator(f"{SHEET} [data-sd-sync]").count() == 0


def test_sync_ends_where_the_list_of_days_does(phone):
    open_battery_sd(phone)
    sync = phone.locator(f"{SHEET} header [data-sd-sync]").bounding_box()
    day = phone.locator(f"{SHEET} .sd-day-action").first.bounding_box()
    assert abs((sync["x"] + sync["width"]) - (day["x"] + day["width"])) <= 1


def open_deleting_sd(page) -> None:
    """A camera whose card can lose a recording (`delete`)."""
    open_card(page)
    page.evaluate(
        """() => { window.dashboard.snapshot.states["camera.slup"].attributes.sd_recordings.delete = "neolink/sd_delete"; }"""
    )
    page.locator(f"{SHEET} [data-sd-open]").click()
    page.wait_for_selector(f"{SHEET} [data-sd-clip]")


LOCAL = f"{YESTERDAY}/080000-080130.mp4"
ON_CARD = f"{YESTERDAY}/122559-122609.mp4"


def test_without_delete_a_recording_only_on_the_card_has_no_bin(phone):
    open_sd(phone)
    assert phone.locator(f"{SHEET} [data-sd-clip='{ON_CARD}'] [data-remove]").count() == 0


def test_a_copied_recording_asks_where_from(phone):
    open_deleting_sd(phone)
    phone.locator(f"{SHEET} [data-sd-clip='{LOCAL}'] [data-remove]").click()
    choices = phone.locator(f"{SHEET} [data-remove-choice]")
    assert [choices.nth(i).get_attribute("data-remove-choice") for i in range(choices.count())] == [
        "disk",
        "card",
        "both",
    ]
    # Cancel asks nothing of anybody.
    phone.locator(f"{SHEET} [data-remove-no]").click()
    assert phone.locator(f"{SHEET} [data-remove-ask]").count() == 0
    assert asked(phone, "neolink/sd_delete") == []


def test_from_the_camera_keeps_the_copy_in_home_assistant(phone):
    open_deleting_sd(phone)
    phone.locator(f"{SHEET} [data-sd-clip='{LOCAL}'] [data-remove]").click()
    phone.locator(f"{SHEET} [data-remove-choice='card']").click()
    phone.wait_for_selector(f"{SHEET} [data-sd-clip='{LOCAL}']", state="detached")
    assert [m["files"] for m in asked(phone, "neolink/sd_delete")] == [[LOCAL]]
    assert asked(phone, "media_source/local_source/remove") == []


def test_from_both_removes_the_card_and_the_copy(phone):
    open_deleting_sd(phone)
    phone.locator(f"{SHEET} [data-sd-clip='{LOCAL}'] [data-remove]").click()
    phone.locator(f"{SHEET} [data-remove-choice='both']").click()
    phone.wait_for_function("window.asked.some((m) => m.type === 'media_source/local_source/remove')")
    assert [m["files"] for m in asked(phone, "neolink/sd_delete")] == [[LOCAL]]
    assert [m["media_content_id"] for m in asked(phone, "media_source/local_source/remove")] == [
        f"media-source://media_source/media/eufy/T86P2ABC/{LOCAL}"
    ]


def test_a_recording_only_on_the_card_is_deleted_from_the_camera(phone):
    open_deleting_sd(phone)
    phone.locator(f"{SHEET} [data-sd-clip='{ON_CARD}'] [data-remove]").click()
    assert phone.locator(f"{SHEET} [data-remove-choice]").count() == 1
    assert "karty kamery" in phone.locator(f"{SHEET} [data-remove-ask] p").inner_text() or "card" in (
        phone.locator(f"{SHEET} [data-remove-ask] p").inner_text()
    )
    phone.locator(f"{SHEET} [data-remove-yes]").click()
    phone.wait_for_selector(f"{SHEET} [data-sd-clip='{ON_CARD}']", state="detached")
    assert [m["files"] for m in asked(phone, "neolink/sd_delete")] == [[ON_CARD]]


def test_a_card_that_refuses_keeps_the_recording_and_says_so(phone):
    open_deleting_sd(phone)
    phone.evaluate("() => { window.cardRefuses = true; }")
    phone.locator(f"{SHEET} [data-sd-clip='{LOCAL}'] [data-remove]").click()
    phone.locator(f"{SHEET} [data-remove-choice='both']").click()
    phone.wait_for_selector(f"{SHEET} [data-sd-status].error")
    assert phone.locator(f"{SHEET} [data-sd-clip='{LOCAL}']").count() == 1
    # The card kept it, so its copy in Home Assistant stays too.
    assert asked(phone, "media_source/local_source/remove") == []
