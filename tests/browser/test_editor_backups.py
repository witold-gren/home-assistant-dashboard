"""The daily copies of the people's own layouts in the editor: listed by day, shown, restored after a question and
undone; a copy now; a Home Assistant not restarted yet says so."""

from __future__ import annotations

import pytest

from .test_editor_app import APP, ASK, desktop, open_editor, select  # noqa: F401

VIEW = f"{APP} home-dashboard-editor-backups"
OLA = {"backgrounds": {"home": {}, "bedroom": {}}, "hidden_rooms": ["garage"], "start": "music"}
TABLET = {"backgrounds": {f"room_{n}": {} for n in range(17)}}
BACKUPS = {
    "today": "2026-12-01",
    "names": {"ola": "Ola", "tablet": "Tablet"},
    "current": {"ola": OLA, "tablet": {}},
    "days": {
        "2026-11-30": {
            "taken": "2026-11-30T03:15:00+01:00",
            "users": {
                "ola": {"name": "Ola", "value": OLA},
                "tablet": {"name": "Tablet", "value": TABLET},
            },
        },
        "2026-11-29": {"taken": "2026-11-29T03:15:00+01:00", "users": {}},
    },
}


@pytest.fixture
def editor(desktop):  # noqa: F811
    open_editor(desktop)
    desktop.evaluate(
        "(backups) => { window.editor.server.state.backups = structuredClone(backups); }", BACKUPS
    )
    select(desktop, "backups")
    desktop.wait_for_selector(f"{VIEW} [data-backup-day-list]")
    return desktop


def person(page, day: str, user: str):
    return page.locator(f"{VIEW} [data-backup-day='{day}'][data-backup-person='{user}']")


def sent(page, kind: str) -> list:
    return page.evaluate(
        f"window.editor.server.state.sent.filter((m) => m.type === 'home_dashboard/backups/{kind}')"
    )


def test_the_copies_stand_by_day_newest_first_with_what_each_layout_holds(editor) -> None:
    days = editor.locator(f"{VIEW} [data-backup-day-list]").evaluate_all(
        "(all) => all.map((d) => d.dataset.backupDayList)"
    )
    assert days == ["2026-11-30", "2026-11-29"]
    assert "Tła 2 · Ukryte pokoje · Strona startowa" in person(editor, "2026-11-30", "ola").inner_text()
    assert "Tła 17" in person(editor, "2026-11-30", "tablet").inner_text()
    assert (
        "nikt nie miał własnego układu"
        in editor.locator(f"{VIEW} [data-backup-day-list='2026-11-29']").inner_text()
    )
    # Ola's layout is as it was: nothing to restore.
    assert person(editor, "2026-11-30", "ola").locator("[data-backup-same]").count() == 1
    assert person(editor, "2026-11-30", "ola").locator("[data-backup-restore]").is_disabled()
    assert "14 dni" in editor.locator(f"{VIEW} .hint").first.inner_text()


def test_a_layout_is_shown_before_it_is_restored(editor) -> None:
    person(editor, "2026-11-30", "tablet").locator("[data-backup-show]").click()
    text = person(editor, "2026-11-30", "tablet").locator("[data-backup-json]").inner_text()
    assert '"room_16"' in text
    person(editor, "2026-11-30", "tablet").locator("[data-backup-show]").click()
    assert person(editor, "2026-11-30", "tablet").locator("[data-backup-json]").count() == 0


def test_a_restore_asks_first_and_can_be_undone(editor) -> None:
    tablet = person(editor, "2026-11-30", "tablet")
    tablet.locator("[data-backup-restore]").click()
    assert "Tablet" in editor.locator(f"{ASK} [data-ask-title]").inner_text()
    editor.locator(f"{ASK} [data-ask-cancel]").click()
    assert sent(editor, "restore") == []
    tablet.locator("[data-backup-restore]").click()
    editor.locator(f"{ASK} [data-ask-ok]").click()
    editor.wait_for_selector(f"{VIEW} [data-backup-note]")
    assert (
        sent(editor, "restore")[0]["day"] == "2026-11-30"
        and sent(editor, "restore")[0]["user_id"] == "tablet"
    )
    assert "Przywrócono: Tablet" in editor.locator(f"{VIEW} [data-backup-note]").inner_text()
    # Now as it was that day, and what it had just before can be given back.
    editor.wait_for_selector(f"{VIEW} [data-backup-undo]")
    assert tablet.locator("[data-backup-same]").count() == 1
    undo = person(editor, "undo", "tablet")
    assert "przed przywróceniem kopii" in undo.inner_text()
    undo.locator("[data-backup-restore]").click()
    editor.locator(f"{ASK} [data-ask-ok]").click()
    editor.wait_for_selector(f"{VIEW} [data-backup-undo]", state="detached")
    assert sent(editor, "restore")[-1]["day"] == "undo"
    assert editor.evaluate("window.editor.server.state.backups.current.tablet") == {}


def test_a_copy_now_adds_today(editor) -> None:
    editor.locator(f"{VIEW} [data-backup-take]").click()
    editor.wait_for_selector(f"{VIEW} [data-backup-day-list='2026-12-01']")
    assert person(editor, "2026-12-01", "ola").count() == 1
    # The tablet has nothing of its own today: it is not copied.
    assert person(editor, "2026-12-01", "tablet").count() == 0


def test_a_home_assistant_not_restarted_says_so(desktop) -> None:  # noqa: F811
    open_editor(desktop)
    select(desktop, "backups")
    desktop.wait_for_selector(f"{VIEW} [data-backup-error]")
    assert "Unknown command" in desktop.locator(f"{VIEW} [data-backup-error]").inner_text()


def test_the_node_stands_under_the_access_of_people(editor) -> None:
    nodes = editor.locator(f"{APP} [data-node]").evaluate_all("(all) => all.map((n) => n.dataset.node)")
    assert nodes.index("backups") == nodes.index("access") + 1


def test_a_page_hears_a_layout_restored_elsewhere(desktop) -> None:  # noqa: F811
    prefs = desktop.evaluate(
        """async () => {
            const m = await import("/custom_components/home_dashboard/www/app/prefs.js");
            let send;
            const hass = {
                callWS: async () => ({ value: { start: "home" } }),
                connection: { subscribeMessage: async (callback) => { send = callback; return () => {}; } },
            };
            await m.loadPrefs(hass);
            const before = m.personalPrefs().start;
            send({ value: { start: "music", backgrounds: { home: {} } } });
            const after = m.personalPrefs();
            send({ color_mode: "dark" });   // not the user data: left alone
            return [before, after.start, Object.keys(after.backgrounds), m.personalPrefs().start];
        }"""
    )
    assert prefs == ["home", "music", ["home"], "music"]
