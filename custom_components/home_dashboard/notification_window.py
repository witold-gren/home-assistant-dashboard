"""A tap on a notification of the Companion app opens its text in the dashboard.

A plain notification (a title and a message, nothing to tap to) only opens the app, and its text
cannot be read again. Every notification sent through the mobile_app integration
(`notify.mobile_app_*`, `notify.notify`) goes through one service object; its `async_send_message`
is wrapped on that object, not on its class. A notification without an address and without buttons
of its own gets one, `/<dashboard>/home?notification=<key>`, and its text is kept for `KEEP` under
that key, for the dashboard to show. Nothing else of it changes. Without the object (another version
of Home Assistant) a warning is written once and the notifications go out as they are.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from datetime import datetime, timedelta
import logging
import secrets
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, EVENT_SERVICE_REGISTERED
from homeassistant.core import CoreState, Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

DATA_NOTIFICATIONS = f"{DOMAIN}_notifications"
STORAGE_KEY = f"{DOMAIN}.notifications"
STORAGE_VERSION = 1
KEEP = timedelta(days=7)
LIMIT = 500
SAVE_DELAY = 10
DEFAULT_DASHBOARD = "home-dashboard"
ADDRESS_KEY = "notification"
# Where the mobile_app integration keeps its notify service.
MOBILE_APP = "mobile_app"
MOBILE_APP_NOTIFY = "notify"
# The method of before, kept on the wrapped object.
ORIGINAL = "_home_dashboard_send_message"
# A tap that already does something: an address of its own or buttons.
OWN_TAP = ("url", "clickAction", "actions")
# Messages the app takes as a command, not as something to read.
APP_COMMANDS = {
    "request_location_update",
    "clear_notification",
    "remove_channel",
    "clear_badge",
    "update_complications",
    "update_widgets",
    "TTS",
}


class NotificationTexts:
    """The texts of the notifications sent lately, by the id in their address, and the dashboard they open."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.items: dict[str, dict[str, Any]] = {}
        self.dashboard = DEFAULT_DASHBOARD

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.items = data.get("items", {})
        self.dashboard = data.get("dashboard") or DEFAULT_DASHBOARD
        self.prune()

    def _data(self) -> dict[str, Any]:
        return {"items": self.items, "dashboard": self.dashboard}

    def _save(self) -> None:
        self._store.async_delay_save(self._data, SAVE_DELAY)

    def prune(self, now: datetime | None = None) -> bool:
        """Drop what is older than KEEP, and the oldest above LIMIT; whether anything went."""
        oldest = ((now or dt_util.utcnow()) - KEEP).isoformat()
        kept = {key: item for key, item in self.items.items() if item.get("time", "") >= oldest}
        if len(kept) > LIMIT:
            newest = sorted(kept.items(), key=lambda pair: pair[1]["time"])[-LIMIT:]
            kept = dict(newest)
        changed = len(kept) != len(self.items)
        self.items = kept
        return changed

    def add(self, title: str | None, message: str, image: str | None) -> str:
        key = secrets.token_urlsafe(12)
        self.items[key] = {
            "title": title or "",
            "message": message,
            "image": image,
            "time": dt_util.utcnow().isoformat(),
        }
        self.prune()
        self._save()
        return key

    def get(self, key: str) -> dict[str, Any] | None:
        item = self.items.get(key)
        if item and item["time"] < (dt_util.utcnow() - KEEP).isoformat():
            return None
        return item

    def remember_dashboard(self, url_path: str) -> None:
        """The dashboard a notification opens: the one opened last, kept over a restart."""
        if url_path and url_path != self.dashboard:
            self.dashboard = url_path
            self._save()

    def address(self, key: str) -> str:
        return f"/{self.dashboard}/home?{ADDRESS_KEY}={key}"


def readable(message: Any, data: Any) -> bool:
    """Whether a notification is one to read that has no tap of its own."""
    if not isinstance(message, str) or not message.strip() or message.strip() in APP_COMMANDS:
        return False
    if message.startswith("command_"):
        return False
    if data is None:
        return True
    return isinstance(data, dict) and not any(data.get(key) for key in OWN_TAP)


def with_address(texts: NotificationTexts, message: Any, kwargs: dict[str, Any]) -> dict[str, Any]:
    """The arguments of a notification, with the address of its text when it is one to read."""
    data = kwargs.get("data")
    if not readable(message, data):
        return kwargs
    data = dict(data or {})
    image = data.get("image")
    key = texts.add(kwargs.get("title"), message, image if isinstance(image, str) else None)
    address = texts.address(key)
    # iOS opens `url`, Android `clickAction`.
    data["url"] = address
    data["clickAction"] = address
    return {**kwargs, "data": data}


def _notify_service(hass: HomeAssistant) -> Any | None:
    service = (
        (hass.data.get(MOBILE_APP) or {}).get(MOBILE_APP_NOTIFY)
        if isinstance(hass.data.get(MOBILE_APP), dict)
        else None
    )
    return service if callable(getattr(service, "async_send_message", None)) else None


def wrap(hass: HomeAssistant, texts: NotificationTexts) -> bool:
    """Wrap the notify service of mobile_app once; whether it is wrapped now."""
    service = _notify_service(hass)
    if service is None:
        return False
    if getattr(service, ORIGINAL, None) is not None:
        return True
    original = service.async_send_message

    async def send_message(message: str = "", **kwargs: Any) -> None:
        try:
            kwargs = with_address(texts, message, kwargs)
        except Exception:
            _LOGGER.exception("A notification could not be given the address of its text")
        await original(message, **kwargs)

    setattr(service, ORIGINAL, original)
    service.async_send_message = send_message
    return True


def unwrap(hass: HomeAssistant) -> None:
    service = _notify_service(hass)
    if service is not None and getattr(service, ORIGINAL, None) is not None:
        del service.async_send_message
        delattr(service, ORIGINAL)


async def async_setup_notification_texts(hass: HomeAssistant) -> NotificationTexts:
    """Load the texts and register the command reading them, once for every setup of the entry."""
    texts = hass.data.get(DATA_NOTIFICATIONS)
    if texts is None:
        texts = NotificationTexts(hass)
        await texts.async_load()
        hass.data[DATA_NOTIFICATIONS] = texts
        websocket_api.async_register_command(hass, websocket_get_notification)
    return texts


@callback
def async_setup_notification_window(hass: HomeAssistant, texts: NotificationTexts) -> Callable[[], None]:
    """Wrap the notify service now and whenever it is made again; returns what undoes it."""

    @callback
    def service_registered(event: Event) -> None:
        if event.data.get("domain") == "notify":
            wrap(hass, texts)

    @callback
    def started(_event: Event | None = None) -> None:
        if not wrap(hass, texts) and any(
            name.startswith("mobile_app") for name in hass.services.async_services_for_domain("notify")
        ):
            _LOGGER.warning(
                "The notify service of mobile_app was not found: "
                "a tap on a notification will not open its text"
            )

    async def nightly(_now: datetime) -> None:
        if texts.prune():
            texts._save()

    removers = [
        hass.bus.async_listen(EVENT_SERVICE_REGISTERED, service_registered),
        async_track_time_change(hass, nightly, hour=3, minute=23, second=0),
    ]
    if hass.state is CoreState.running:
        started()
    else:
        removers.append(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, started))

    @callback
    def undo() -> None:
        for remove in removers:
            # The listener once has gone by itself already when Home Assistant started.
            with suppress(ValueError):
                remove()
        unwrap(hass)

    return undo


def remember_dashboard(hass: HomeAssistant, url_path: str) -> None:
    """Called by every dashboard that opens (the variants of its device)."""
    texts = hass.data.get(DATA_NOTIFICATIONS)
    if texts is not None:
        texts.remember_dashboard(url_path)


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/notification/get", vol.Required("key"): str}
)
@callback
def websocket_get_notification(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The text of a notification tapped, or `expired` when it is not kept (any more)."""
    item = hass.data[DATA_NOTIFICATIONS].get(msg["key"])
    connection.send_result(msg["id"], dict(item) if item else {"expired": True})
