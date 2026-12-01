"""Daily copies of what each person arranged for themselves, kept for 14 days and restored from the editor.

A person's own layout (My layout: order and hidden rooms, cameras, chips and scenes, favourites, backgrounds,
look) lives in Home Assistant's user data under the key ``home_dashboard``. One tap on "back to the shared
layout" empties it, and nothing else keeps it. Every day at 03:15, and once after a start when the day has no
copy yet, the integration copies it for every person into ``.storage/home_dashboard.backups``; days older than
14 are dropped.

The editor (administrators only) lists the copies and restores one: the person's data is set through Home
Assistant's own user store, so the running server and every open dashboard of that person (subscribed to it)
take it at once, without a restart. What the person had just before is kept, so a restore can be undone.

Shared settings are not copied here: the editor's History keeps their published versions.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import timedelta
import logging
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.components.frontend.storage import async_user_store
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

PREFS_KEY = DOMAIN
STORAGE_KEY = f"{DOMAIN}.backups"
STORAGE_VERSION = 1
KEEP_DAYS = 14
DAILY_AT = (3, 15)
# After a start the user stores are read once Home Assistant has settled.
START_DELAY = 120
DATA_BACKUPS = f"{DOMAIN}_backups"
UNDO = "undo"


class PrefsBackups:
    """The copies of the people's own layouts, by day."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.days: dict[str, dict[str, Any]] = {}
        # What a person had just before the last restore of their layout, by user id.
        self.undo: dict[str, dict[str, Any]] = {}
        self._unsubs: list = []

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.days = data.get("days", {})
        self.undo = data.get(UNDO, {})

    async def _async_save(self) -> None:
        await self._store.async_save({"days": self.days, UNDO: self.undo})

    async def _people(self) -> list:
        """People who sign in: not Home Assistant's own users, not switched off."""
        users = await self.hass.auth.async_get_users()
        return [user for user in users if not user.system_generated and user.is_active]

    async def async_current(self, user_id: str) -> Any:
        store = await async_user_store(self.hass, user_id)
        return deepcopy(store.data.get(PREFS_KEY))

    async def async_take(self) -> str:
        """Copies everybody's layout for today (replacing today's) and drops copies older than 14 days."""
        now = dt_util.now()
        day = now.date().isoformat()
        users: dict[str, Any] = {}
        for user in await self._people():
            value = await self.async_current(user.id)
            if value:
                users[user.id] = {"name": user.name, "value": value}
        self.days[day] = {"taken": now.isoformat(), "users": users}
        oldest = (now.date() - timedelta(days=KEEP_DAYS - 1)).isoformat()
        self.days = {key: entry for key, entry in self.days.items() if key >= oldest}
        await self._async_save()
        _LOGGER.debug("Layouts of %s people copied for %s", len(users), day)
        return day

    async def async_restore(self, day: str, user_id: str) -> None:
        """Gives the person their layout of that day (or back what they had before the last restore)."""
        if day == UNDO:
            entry = self.undo.get(user_id)
            if entry is None:
                raise KeyError(user_id)
            value = entry["value"]
            self.undo.pop(user_id)
        else:
            value = self.days[day]["users"][user_id]["value"]
            user = await self.hass.auth.async_get_user(user_id)
            self.undo[user_id] = {
                "name": user.name if user else user_id,
                "taken": dt_util.now().isoformat(),
                "from_day": day,
                "value": await self.async_current(user_id),
            }
        store = await async_user_store(self.hass, user_id)
        await store.async_set_item(PREFS_KEY, deepcopy(value))
        await self._async_save()
        _LOGGER.info("Layout of %s restored from %s", user_id, day)

    @callback
    def async_start(self) -> None:
        """Every day at 03:15, and once soon after a start when today has no copy yet."""

        async def _daily(_now=None) -> None:
            await self.async_take()

        async def _after_start(_now=None) -> None:
            if dt_util.now().date().isoformat() not in self.days:
                await self.async_take()

        hour, minute = DAILY_AT
        self._unsubs.append(async_track_time_change(self.hass, _daily, hour=hour, minute=minute, second=0))
        self._unsubs.append(async_call_later(self.hass, START_DELAY, _after_start))

    @callback
    def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()


def summary(value: Any) -> dict[str, int]:
    """What a layout holds: each of its parts and how many things it lists (an object counts as one)."""
    if not isinstance(value, dict):
        return {}
    return {
        key: len(part) if isinstance(part, (list, dict)) else 1
        for key, part in value.items()
        if part not in (None, [], {})
    }


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/backups/list"})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """The copies, newest first: each person, what their layout holds, whether it is as it is now."""
    backups: PrefsBackups = hass.data[DATA_BACKUPS]
    current: dict[str, Any] = {}

    async def now_of(user_id: str) -> Any:
        if user_id not in current:
            current[user_id] = await backups.async_current(user_id)
        return current[user_id]

    days = []
    for day in sorted(backups.days, reverse=True):
        entry = backups.days[day]
        people = []
        for user_id, saved in sorted(entry["users"].items(), key=lambda item: item[1]["name"].lower()):
            people.append(
                {
                    "user_id": user_id,
                    "name": saved["name"],
                    "summary": summary(saved["value"]),
                    "same": saved["value"] == await now_of(user_id),
                }
            )
        days.append({"day": day, "taken": entry["taken"], "users": people})
    undo = [
        {
            "user_id": user_id,
            "name": entry["name"],
            "taken": entry["taken"],
            "from_day": entry["from_day"],
            "summary": summary(entry["value"]),
        }
        for user_id, entry in backups.undo.items()
    ]
    connection.send_result(
        msg["id"],
        {
            "days": days,
            "undo": undo,
            "keep_days": KEEP_DAYS,
            "daily_at": f"{DAILY_AT[0]:02d}:{DAILY_AT[1]:02d}",
        },
    )


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/backups/take"})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_take(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """A copy now, in place of today's."""
    day = await hass.data[DATA_BACKUPS].async_take()
    connection.send_result(msg["id"], {"day": day})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/backups/get",
        vol.Required("day"): str,
        vol.Required("user_id"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_get(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """One person's layout of one day, to look at before restoring it."""
    backups: PrefsBackups = hass.data[DATA_BACKUPS]
    try:
        if msg["day"] == UNDO:
            value = backups.undo[msg["user_id"]]["value"]
        else:
            value = backups.days[msg["day"]]["users"][msg["user_id"]]["value"]
    except KeyError:
        connection.send_error(msg["id"], "not_found", "No such copy")
        return
    connection.send_result(msg["id"], {"value": value})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/backups/restore",
        vol.Required("day"): str,
        vol.Required("user_id"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_restore(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Gives a person their layout of a day; `day: undo` gives back what they had before the last restore."""
    try:
        await hass.data[DATA_BACKUPS].async_restore(msg["day"], msg["user_id"])
    except KeyError:
        connection.send_error(msg["id"], "not_found", "No such copy")
        return
    connection.send_result(msg["id"], {"restored": True})


async def async_setup_backups(hass: HomeAssistant) -> None:
    """Loads the copies, starts the daily copy and registers the editor's commands (once)."""
    if DATA_BACKUPS not in hass.data:
        for command in (websocket_list, websocket_take, websocket_get, websocket_restore):
            websocket_api.async_register_command(hass, command)
    else:
        hass.data[DATA_BACKUPS].async_stop()
    backups = PrefsBackups(hass)
    await backups.async_load()
    backups.async_start()
    hass.data[DATA_BACKUPS] = backups


async def async_unload_backups(hass: HomeAssistant) -> None:
    backups: PrefsBackups | None = hass.data.get(DATA_BACKUPS)
    if backups:
        backups.async_stop()
