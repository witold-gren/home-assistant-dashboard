"""Home on a phone on its side, and the menu of Home Assistant kept out of the dashboard."""

from __future__ import annotations

from .test_page import mount

FAKE_APP = """([dock, kiosk]) => {
    const app = document.createElement("home-assistant");
    // A Home Assistant with the kiosk mode has it in hass (false); an older one has no such key
    app.hass = kiosk ? { dockedSidebar: dock, kioskMode: false } : { dockedSidebar: dock };
    app.updates = [];
    app._updateHass = (change) => { app.updates.push(change); app.hass = { ...app.hass, ...change }; };
    app._applyTheme = () => {};
    document.body.appendChild(app);
}"""
HASS = "document.querySelector('home-assistant').hass"


def go(page, path: str) -> None:
    page.evaluate(
        """(path) => { history.pushState(null, '', path);
        window.dispatchEvent(new CustomEvent('location-changed', { detail: { replace: false } })); }""",
        path,
    )


def test_the_menu_of_home_assistant_hides_by_the_kiosk_mode_never_by_the_users_choice(phone):
    phone.evaluate(FAKE_APP, ["docked", True])
    mount(phone)
    assert phone.evaluate(f"{HASS}.kioskMode") is True
    phone.evaluate("document.querySelector('home-dashboard-chrome').remove()")
    assert phone.evaluate(f"{HASS}.kioskMode") is False
    # The user's own place of the menu, which Home Assistant saves, is never touched
    changes = phone.evaluate("document.querySelector('home-assistant').updates")
    assert not any("dockedSidebar" in change for change in changes)


def test_another_page_of_home_assistant_has_its_menu_back_and_the_dashboard_hides_it_again(phone):
    phone.evaluate(FAKE_APP, ["docked", True])
    mount(phone)
    home = phone.evaluate("location.pathname")
    go(phone, "/config/dashboard")
    assert phone.evaluate(f"{HASS}.kioskMode") is False
    go(phone, home)
    assert phone.evaluate(f"{HASS}.kioskMode") is True
    phone.evaluate("history.back()")
    phone.wait_for_function(f"{HASS}.kioskMode === false")


def test_the_menu_hides_again_when_home_assistant_builds_its_state_afresh(phone):
    phone.evaluate(FAKE_APP, ["docked", True])
    mount(phone)
    # After a restart Home Assistant builds its state again, with the kiosk mode off, and the panel gets the new hass
    phone.evaluate(f"""() => {{ const app = document.querySelector('home-assistant');
        app.hass = {{ ...{HASS}, kioskMode: false }};
        const chrome = document.querySelector('home-dashboard-chrome'); chrome.hass = {{ ...chrome.hass }}; }}""")
    phone.wait_for_function(f"{HASS}.kioskMode === true")
    # Leaving still gives the menu back, and the user's own place of it is never touched
    phone.evaluate("document.querySelector('home-dashboard-chrome').remove()")
    assert phone.evaluate(f"{HASS}.kioskMode") is False
    changes = phone.evaluate("document.querySelector('home-assistant').updates")
    assert not any("dockedSidebar" in change for change in changes)


def test_an_older_home_assistant_has_its_menu_hidden_again_after_a_fresh_state(phone):
    phone.evaluate(FAKE_APP, ["docked", False])
    mount(phone)
    phone.evaluate(f"""() => {{ const app = document.querySelector('home-assistant');
        app.hass = {{ ...{HASS}, dockedSidebar: 'docked' }};
        const chrome = document.querySelector('home-dashboard-chrome'); chrome.hass = {{ ...chrome.hass }}; }}""")
    phone.wait_for_function(f"{HASS}.dockedSidebar === 'always_hidden'")
    go(phone, "/config/dashboard")
    assert phone.evaluate(f"{HASS}.dockedSidebar") == "docked"


def test_a_kiosk_mode_set_by_someone_else_is_left_alone(phone):
    phone.evaluate("""() => { const app = document.createElement('home-assistant');
        app.hass = { dockedSidebar: 'docked', kioskMode: true }; app.updates = [];
        app._updateHass = (change) => { app.updates.push(change); app.hass = { ...app.hass, ...change }; };
        app._applyTheme = () => {}; document.body.appendChild(app); }""")
    mount(phone)
    phone.evaluate("document.querySelector('home-dashboard-chrome').remove()")
    assert phone.evaluate(f"{HASS}.kioskMode") is True
    changes = phone.evaluate("document.querySelector('home-assistant').updates")
    assert not any("kioskMode" in change or "dockedSidebar" in change for change in changes)


def test_an_older_home_assistant_has_its_menu_hidden_and_given_back(phone):
    phone.evaluate(FAKE_APP, ["docked", False])
    mount(phone)
    assert phone.evaluate(f"{HASS}.dockedSidebar") == "always_hidden"
    go(phone, "/config/dashboard")
    assert phone.evaluate(f"{HASS}.dockedSidebar") == "docked"


def test_a_menu_already_hidden_is_left_alone_by_an_older_home_assistant(phone):
    phone.evaluate(FAKE_APP, ["always_hidden", False])
    mount(phone)
    phone.evaluate("document.querySelector('home-dashboard-chrome').remove()")
    changes = phone.evaluate("document.querySelector('home-assistant').updates")
    assert not any("dockedSidebar" in change for change in changes)


def test_a_phone_on_its_side_stays_a_phone_with_three_tiles_in_a_row(phone):
    phone.set_viewport_size({"width": 874, "height": 402})
    mount(phone)
    assert phone.evaluate("window.matchMedia('(min-width: 900px) and (min-height: 501px)').matches") is False
    columns = phone.evaluate("""() => {
        const grid = window.card.shadowRoot.querySelector('.tiles:not(.row)');
        return getComputedStyle(grid).gridTemplateColumns.split(' ').length;
    }""")
    assert columns == 3


def test_a_wide_phone_on_its_side_is_not_a_tablet_either(phone):
    phone.set_viewport_size({"width": 956, "height": 440})
    mount(phone)
    assert (
        phone.evaluate(
            "(async () => (await import('/custom_components/home_dashboard/www/app/chrome.js')).currentLayout())()"
        )
        == "phone"
    )


# A document taller than the screen, scrolled away as iOS does when its keyboard opens over a text field.
SLIDE_DOCUMENT = """() => {
    const spacer = document.createElement("div");
    spacer.style.height = "3000px";
    document.body.appendChild(spacer);
    window.scrollTo(0, 300);
    return window.scrollY;
}"""


def test_another_page_of_home_assistant_starts_with_the_document_at_its_top(phone):
    phone.evaluate(FAKE_APP, ["docked", True])
    mount(phone)
    assert phone.evaluate(SLIDE_DOCUMENT) == 300
    go(phone, "/config/app/eufy")
    # The top bar of Settings (and its Back) is not left under the status bar of the app
    assert phone.evaluate("window.scrollY") == 0


def test_a_dashboard_taken_away_leaves_the_document_at_its_top(phone):
    mount(phone)
    assert phone.evaluate(SLIDE_DOCUMENT) == 300
    phone.evaluate("document.querySelector('home-dashboard-chrome').remove()")
    assert phone.evaluate("window.scrollY") == 0


MOUNT_IN_ROOT = """async () => {
    const root = document.createElement("hui-root");
    const shadow = root.attachShadow({ mode: "open" });
    shadow.innerHTML = '<div id="view"></div>';
    document.body.appendChild(root);
    const view = shadow.querySelector("#view");
    window.card = await window.dashboard.mount(window.dashboard.hass(), {}, "home", view);
    await window.card.updateComplete;
    const input = document.createElement("input");
    document.body.prepend(input);
    window.field = input;
}"""


def test_the_document_slid_by_the_keyboard_goes_back_once_the_field_is_let_go(phone):
    phone.evaluate(MOUNT_IN_ROOT)
    # On the dashboard of Home Assistant the bar lives in its hui-root
    phone.wait_for_function(
        "document.querySelector('hui-root').shadowRoot.querySelector('home-dashboard-chrome') !== null"
    )
    phone.evaluate("window.field.focus()")
    assert phone.evaluate(SLIDE_DOCUMENT) == 300
    phone.evaluate("window.field.blur()")
    phone.wait_for_function("window.scrollY === 0", timeout=2000)


def test_without_the_view_of_home_assistant_the_document_keeps_its_place(phone):
    # The preview of the editor has no hui-root: there the document is what scrolls
    mount(phone)
    phone.evaluate(
        "() => { const input = document.createElement('input'); document.body.prepend(input); input.focus(); window.field = input; }"
    )
    assert phone.evaluate(SLIDE_DOCUMENT) == 300
    phone.evaluate("window.field.blur()")
    phone.wait_for_timeout(700)
    assert phone.evaluate("window.scrollY") == 300
