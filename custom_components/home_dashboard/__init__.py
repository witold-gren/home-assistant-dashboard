"""Home Dashboard: a touch-first dashboard strategy for phones and wall tablets."""

from __future__ import annotations

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .activity import async_setup_activity, async_unload_activity
from .backups import async_setup_backups, async_unload_backups
from .camera_window import async_setup_camera_window, async_unload_camera_window
from .clip_thumbs import async_setup_clip_thumbs
from .const import (
    CONF_EDITOR_IN_SIDEBAR,
    CONF_NOTIFICATION_WINDOW,
    DEFAULT_EDITOR_IN_SIDEBAR,
    DEFAULT_NOTIFICATION_WINDOW,
    DOMAIN,
    SIGNAL_SETTINGS_UPDATED,
)
from .editor import async_setup_editor, async_unload_editor
from .frontend import async_register_frontend, async_unregister_frontend
from .notification_window import async_setup_notification_texts, async_setup_notification_window
from .snapshot import async_setup_snapshot
from .websocket import websocket_layout_report, websocket_subscribe_settings


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Serve the dashboard strategy to every Home Assistant page."""
    await async_register_frontend(hass)
    websocket_api.async_register_command(hass, websocket_subscribe_settings)
    websocket_api.async_register_command(hass, websocket_layout_report)
    async_setup_camera_window(hass)
    async_setup_snapshot(hass)
    async_setup_clip_thumbs(hass)
    await async_setup_activity(hass)
    await async_setup_backups(hass)
    await async_setup_editor(hass, _in_sidebar(entry))
    await _async_setup_notifications(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Stop adding the strategy to Home Assistant pages."""
    async_unregister_frontend(hass)
    async_unload_editor(hass)
    async_unload_camera_window(hass)
    async_unload_activity(hass)
    await async_unload_backups(hass)
    _unload_notifications(hass)
    return True


DATA_NOTIFICATION_UNDO = f"{DOMAIN}_notification_undo"


async def _async_setup_notifications(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """A tap on a notification opens its text, unless turned off in the options."""
    texts = await async_setup_notification_texts(hass)
    if entry.options.get(CONF_NOTIFICATION_WINDOW, DEFAULT_NOTIFICATION_WINDOW):
        hass.data[DATA_NOTIFICATION_UNDO] = async_setup_notification_window(hass, texts)


def _unload_notifications(hass: HomeAssistant) -> None:
    if undo := hass.data.pop(DATA_NOTIFICATION_UNDO, None):
        undo()


def _in_sidebar(entry: ConfigEntry) -> bool:
    return entry.options.get(CONF_EDITOR_IN_SIDEBAR, DEFAULT_EDITOR_IN_SIDEBAR)


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Tell the open pages about the new options; the editor's panel goes in or out of the sidebar."""
    async_dispatcher_send(hass, SIGNAL_SETTINGS_UPDATED)
    async_unload_editor(hass)
    await async_setup_editor(hass, _in_sidebar(entry))
    # The activity panel goes in or out of the sidebar too.
    async_unload_activity(hass)
    await async_setup_activity(hass)
    _unload_notifications(hass)
    await _async_setup_notifications(hass, entry)
