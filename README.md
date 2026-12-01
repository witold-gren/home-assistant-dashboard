# Home Dashboard

[Polski](README.pl.md) · [Documentation site](https://witold-gren.github.io/home-assistant-dashboard/)

A touch-first dashboard strategy for Home Assistant: one dashboard for a phone and a wall tablet,
with pastel tiles, summary chips, bottom navigation on phones and a side rail on tablets. The whole
dashboard is generated from your rooms, so there are no cards to write by hand. The look is set in the dashboard
itself and kept as a theme you can share; two come with it: **Home Dashboard** and **Apple Home**.

Version 1.0: the dashboard and its editor on a computer.

<p align="center">
  <img src="docs/screenshots/en/home.png" alt="Home on an iPhone" height="380">
  <img src="docs/screenshots/en/tablet-status.png" alt="Home on an iPad with the status bar" height="380">
</p>
<p align="center">
  <img src="docs/screenshots/en/apple-tablet-status.png" alt="The Apple Home theme on an iPad with the status bar" height="380">
  <img src="docs/screenshots/en/apple-home.png" alt="The Apple Home theme on an iPhone" height="380">
</p>

<p align="center">
  <a href="docs/gallery.md"><img src="https://img.shields.io/badge/Gallery-all_screenshots-2c6fb7?style=for-the-badge" alt="Gallery"></a>
</p>

**[Open the gallery](docs/gallery.md)** for every screen: cameras, energy with the phases of the meter, the intercom,
the Apple Home theme, the editors and the look. **[Read the guide](docs/guide.md)** for a step-by-step setup: rooms, Home, cameras, blocks and people.
**[The configuration reference](docs/configuration.md)** lists every YAML key with its default and every editing
window with the keys it writes.

The screenshots show a made-up home from `dev/demo.js`, and the camera pictures are free CC0 photos of
other homes ([credits](dev/demo-pictures/CREDITS.md)). The backgrounds in the Apple Home pictures were made by the
author of the dashboard. Music and Map use stand-ins for your music app and the map, and Energy made-up statistics. Run `make screenshots` to make them again.

The dashboard speaks the language of the Home Assistant user. English and Polish are included; a new
language is one more block in `www/app/i18n.js`, and a test checks that it has every text.

## Try it on a Mac

- **Needs:** only [Docker Desktop](https://www.docker.com/products/docker-desktop/), running. No Python, no Home
  Assistant of your own, no GPU.
- **Run:** `make demo` (the first build of the image takes a few minutes, then seconds).
- **Open:** <http://127.0.0.1:8124/home-dashboard/home>, user `dev`, password `dev`; the editor is in the sidebar.
- **Made up:** a test Home Assistant with demo devices in a container; nothing reaches your real Home Assistant.
  Ctrl+C stops and removes the container, `make demo-clean` removes the image.
- **Docs and developers:** `make docs` builds this documentation in Docker and opens it. `make test` and
  `make test-browser` need `make setup` (uv, which fetches Python 3.14 itself; Chrome for the browser tests);
  `make demo-local` runs the same demo without Docker.

## Installation

1. In HACS (Marketplace from Home Assistant 2026.11) open the three dots → **Custom repositories**, add
   `https://github.com/witold-gren/home-assistant-dashboard` as an **Integration**, download
   **Home Dashboard** and restart Home Assistant. Without HACS, copy `custom_components/home_dashboard`.
2. Settings → Devices & services → Add integration → **Home Dashboard**.
3. Settings → Dashboards → Add dashboard → **New dashboard from scratch**.
4. Open it, choose **Edit** → **Raw configuration editor**, and paste:

```yaml
strategy:
  type: custom:home-dashboard
```

The strategy needs no entry in `lovelace: resources`, and it works with `resource_mode: yaml`.

## What is shown

By default: lights, climate, covers and locks that have a room, without hidden, configuration and
diagnostic entities. Entities without a room stay out until you assign one. Switches, sensors and
scenes are added only by hand.

- A light group replaces its member lights. Set `lights.prefer_groups: false` to show every lamp.
- Media players that are the same speaker are merged with `media.group_patterns`.
- `media.sections` puts the media page in your own groups of tiles, which also join the Media filter on Home.
- Tapping the round icon toggles a light; tapping the tile opens its controls.
- Summary chips filter the page: climate, lights, security, media.
- The menu reaches every page and, for admins, the dashboard settings. A room opens on its own page,
  with its devices grouped by kind and its cameras.

## Configuration

Everything is optional:

```yaml
strategy:
  type: custom:home-dashboard
  favorites: [climate.living_room, lock.front_door]
  rooms:
    order: [living_room, kitchen]
    hidden: [garage]
  cameras:
    hero: image.front_door_last_screen
    tiles: [image.garden_last_screen]
    live: {image.front_door_last_screen: camera.front_door}
    controls: {camera.hall_frigate: camera.hall}   # the same camera in another integration: turns and talks (e.g. Frigate picture)
    talk: camera                       # talk through the camera's speaker instead of the intercom (default intercom)
    quick: {camera.garden: {siren: switch.garden_alarm, light: light.garden_floodlight}}   # siren/light/night vision buttons
    battery_platforms: [my_platform]   # only cameras that do not report a battery
    snapshot_platforms: [frigate]
  entities:
    include:
      kitchen: [switch.dishwasher]
    exclude: [light.tablet_screen]
    overrides:
      cover.window_3: {area: bedroom, name: Blind, icon: mdi:blinds}
  media:
    group_patterns: ["^(.+)_homepod(_[a-z]+)?$"]
  lights:
    prefer_groups: true
  security:
    unlock_on_tablet: false
```

### Editing on the device

Menu → settings → **Edit configuration** opens the whole configuration as YAML, for administrators.
Saving checks the syntax and the shape of rooms and tiles, and a mistake stays in the editor with the
line it is on. The version before the last save can be loaded back on the same device. Comments are
not kept, because Home Assistant stores the dashboard as JSON.

### Editing by touch

A room page has **Edit this screen** under the three dots for administrators. Use it to add, rename and remove tiles, drag them by the
handle, also between sections, and manage sections. The Home page tab edits the tiles shown for this
room on Home. Nothing reaches the server before **Save**; closing the editor drops the changes. Blocks
can be moved and removed here, and added in the YAML editor.

### Shortcuts

Administrators add and edit them in a form: three dots on Home → **Summary badges**. The options are also described below and in the guide.

`shortcuts` adds buttons after the chips on Home and to the menu. Each is a block (`kind: panel`) or the
school screen (`kind: school`), a home overview (`kind: overview`, see the guide), news (`kind: news`) or departures (`kind: departures` with `entities` that keep a `list` attribute). A block can open fully with `fullscreen: true`, show its card at once
with `auto_card: true`, keep the card for administrators with `admin_card: true` (`frame` is shown to
the others), and name the card's button with `card_label` and `card_icon`. `tone` picks the icon colour (green, purple,
teal, pink); without it the colours follow the order. An action can call a service
of its entity: `{name: Start, entity: vacuum.robot, service: vacuum.start}`.

The school screen shows the important events of today and tomorrow at the top, for all children together (`important`
in the events of `sensor.rodzinnik_librus`), the lesson plan shows all the events of a day, and the calendar of a child adds them to the entries of the school.

### Weather

The first chip on Home shows the temperature and opens a screen with the current readings and the hourly
and daily forecast. It appears by itself when Home Assistant has a `weather` entity. The chip uses the first
one, and the forecast comes from the first one that has it, so a home station can work with a weather service:

```yaml
strategy:
  type: custom:home-dashboard
  weather:
    entity: weather.home_station
    forecast: weather.forecast_home
```

`weather: false` removes the chip.

### Scenes

`scenes` lists tiles under the cameras on Home. The heading opens their own page, where **Edit this screen** edits them
by touch and offers only scenes and scripts. A tile can have `name` and `icon`.

### Music page and machines

`music` adds a page in place of Media on the navigation, and Media can then be a shortcut:
`{kind: page, name: Media, icon: mdi:play-box-multiple-outline, page: media}`. Such a shortcut opens the
page in a sheet that can be pulled down. `music` takes `card`, `frame`
and `admin_card`, like a block. A shortcut with `kind: host` shows machines from `columns`, each with
`title`, `icon`, `subtitle`, `status`, `bars`, `info`, `machines` and a `graph` card. A column's `power`
shows its smart plug: `entity` (W), `voltage`, `current`, `energy` (kWh, also counted since midnight) and
`switch` (its state only: the plug of a server is never switched from here), with a chart of the power.
A room tile `{shortcut: Host, column: Proxmox, entity: sensor.nuc_power, name: Intel NUC}` shows the
power and opens that one machine. A block with `card_open: true` shows its card without a button.

### A device's own card

`entities.overrides` takes `card`. The tile of that entity then opens the given card instead of the
dashboard's sheet, on every page and in filters, and the tile's icon opens it too instead of toggling:
`light.lamp: {card: {type: custom:skylight-lamp-card, entity: light.lamp, title: false}}`.

### A card at the end of a panel

`card_last: true` together with `card_open: true` shows the card of a block below all its groups, such as
a map.

### Layout of panel groups

A group of a `panel` block can have a `layout`. `controls` turns rows into big buttons, choices, a slider
and small cards. `summary` shows the group as one line that opens on a tap, and by itself when a door,
a window or a problem sensor reports on.

### My layout and user access

Three dots → **My layout**: everyone orders and hides cameras and areas for themselves. The layout is
kept with their Home Assistant account, so it is the same on all their devices, and it needs no
administrator. The list of cameras applies to Home, rooms and the security filter. On the Areas and Favorites tabs an
administrator ticks **For everyone** to set the shared order of areas, which are hidden, and the shared favorites.

Three dots on Home → **My layout** (everyone): the order of cameras, areas and the chips of Home, and what to hide.

Three dots → **User access** (administrators): choose a person or **Everyone but me** and hide areas, cameras, scenes, scripts,
lights, media, security and other entities from them. The Other tab also has blocks and shortcuts, such as
Frigate. It is saved in `access` as `{<user id>: {rooms: [...], hide: [...]}}`. Hiding an area hides its
cameras too. That person cannot bring these items back.

In the editor of a room or the scenes, tap a tile and set **Who sees this**: Everyone, Only chosen or All except.
It is saved in `visibility` as `{<entity>: {only: [...], except: [...]}}` and applies to the entity everywhere in the
dashboard, your own account included. In the editor an administrator always sees everything: a green tile is
seen only by chosen people, and a red one is hidden from someone, also through User access.

This hides things in the dashboard and is not a permission. Home Assistant has no permissions for single
entities, so the same person can still reach them in another dashboard or in the app.

### A camera switched off for privacy

`cameras.private` takes a camera off every page while the given switch is on:
`[{entity: switch.bedroom_privacy, hide: [camera.bedroom]}]`. Without it a camera with no power would show
as unavailable. A tile with `tap_toggle: true` toggles its entity with one tap.

### A row that scrolls sideways

The arrows button in a section's header in the room editor puts its tiles in one row that scrolls sideways
(`layout: row`). The same button in the scenes editor sets `scenes_layout: row` for Scenes on Home.

### Calm tiles

A tile with `calm: true` does not shine when on: it keeps a plain colour and fades when off. This look is for
settings that are nearly always on, such as automations.

### Group in the security filter

`security.group` shows chosen tiles together at the top of the security filter, whatever their rooms:
`{name: Guest, entities: [input_boolean.guest, input_boolean.guest_cabin]}`. The entities must be tiles
in `layout`. `security.groups` is a list of more such groups, shown under it.

### Backgrounds

Three dots → **Background of this screen** sets the background of Home or a room: a gradient, a colour or an
uploaded picture, separately for the light and the dark look and for upright (phone) and wide (tablet on its side, laptop) screens, with the part of the picture that stays when it is cropped. An administrator ticks **For everyone** next to
either, which saves it in `backgrounds`. Without it the background stays with that account and beats the shared one. The page
keeps a layer of the theme colour over it, so headings stay readable in light and dark mode; **Look → Background**
sets how strong it is. The background stays put while the page scrolls and bounces at its ends. The Scenes page, the
Map and Energy have a background of their own too.

### Look and themes

Menu → **Look** sets the look of the whole dashboard: background strength, bounce, buttons (opacity, corners,
colour on the whole button or the icon only, a colour for each kind), the colours of writing, of the blocks at the top
and of badges, the bar at the bottom (entries, docked or floating, glass), the small player, windows (see-through and
blurred), the map and own icons of devices. An administrator sets the look for everyone, and each person may adjust
it for themselves. The **Themes** tab keeps a library of looks: **Home Dashboard** and **Apple Home** come with it,
your own look is kept as a theme, and any theme exports to a file with the pictures of its backgrounds and imports into
another home. Details are in the [guide](docs/guide.md#look), and the whole Apple Home look from scratch, with making the
backgrounds, in the [Apple Home guide](docs/apple-home.md). How to build a window for a device the dashboard does not know is in the
[guide to your own devices](docs/own-devices.md).

### Opening at start on one device

Home Assistant's default dashboard belongs to the account or the whole system. The switch in this
dashboard's settings is stored on the device: at app start, from a default page, it opens this
dashboard. Links to other pages keep working.

## Dashboard editor

**Dashboard editor** in the sidebar (administrators) builds and edits the dashboard on a computer: the tree of rooms,
sections, tiles and blocks with a form for every key, a live preview of an iPhone and an iPad (with the zoom of the
app) that marks in red what you edit, a picker of entities, undo and redo, and a draft that changes nothing until it is
published, first for one person to check, then for everyone, with a history to go back to.

<p align="center">
  <img src="docs/screenshots/en/editor-home.png" alt="The dashboard editor: a tile of the Home page chosen in the tree, marked in the preview of an iPhone and an iPad" width="900">
</p>

**[The editor, from zero to a finished dashboard](docs/editor.md)** goes step by step through everything: the first
rooms from areas, tiles, the Home page, blocks, the look and backgrounds, the status bar of a tablet, the menu, who sees
what, and publishing.

## Room layout

With no configuration, rooms are built from the areas. You can also describe them in `layout`: the
order of rooms, merged areas, tiles on Home and sections on the room page. Areas outside `layout` are
added at the end.

```yaml
layout:
  - id: kitchen
    name: Kitchen and dining
    areas: [kitchen, dining_room]
    home:
      - {entity: light.kitchen, name: Main}
    sections:
      - title: Lights
        tiles:
          - {entity: light.kitchen, name: Main}
```

A tile can have `action` (a script instead of a toggle), `active_only` (only while the device plays)
or `turn_on_only` (can only be turned on and opens no details dialog; meant for a guest mode that
needs a PIN to leave).

### Blocks

A block shows several entities in one wide tile and opens a screen with the details. It is plain data
in `layout`, so a new one needs no code:

```yaml
- kind: panel
  name: Coffee machine
  icon: mdi:coffee-maker-outline
  entity: sensor.coffee_status
  labels: {ready: Ready}
  active: binary_sensor.coffee_brewing
  stats:
    - {name: Today, entity: sensor.coffee_today, digits: 0}
    - {name: Water, entity: sensor.coffee_water, digits: 1, unit: l}
  actions:
    - {name: Rinse, entity: button.coffee_rinse, confirm: Start rinsing?}
  groups:
    - title: Settings
      rows:
        - {entity: select.coffee_profile, name: Profile}
        - {entity: switch.coffee_light}
```

Rows follow the entity: a list for `select`, a switch for `switch`, a slider for `number`, a button
for `button` and `script`. Anything else, a lock too, is read-only and opens the details dialog. `order` on a row
sets the order of its list (`[400 Rpm, 800 Rpm, 1400 Rpm]`), for a device that sends it in no useful order. On a
tablet a block of two or more groups without a card opens wider, with its groups in columns, so it fits without
scrolling.
`card` adds a control card that starts only on a button, and `frame` opens a web page on the whole
screen. `hidden_when` hides the block while that entity is on, `compact` keeps it a regular tile. A tile
`{shortcut: <name>}` in a room shows a block of `shortcuts` there without a second copy. `kind: scale` is a bathroom
scale with each person's body from BodyMiScale ([guide](docs/guide.md#the-scale)).

An Apple TV as `kind: tv` gets its remote by itself (arrows, OK, back, home, main menu, play and skipping, through the
remote entity of its device), what plays now with its picture, and wakes and sleeps without `on` and `off`.
A remote has `kind: tv` with `entity`, `on` and `off` (`{service, target}`), `shortcuts`
(`{name, icon}`, matched to the TV's source list), `source_script` (`{service, field}`, for a TV that
is off) and `sound_mode: true`.

## Room status row

Under the room name there is one row of icons that scrolls sideways: temperature, humidity, air
quality, brightness, climate, lights and switches that are on, open blinds, windows and doors,
motion, presence and alarms. Tapping an icon lists the devices in that group. The scenes and scripts of a room stand in their own **Scenes** row under the cameras, laid out like the scenes on Home.

## Intercom

```yaml
intercom:
  script: script.announce
  areas_field: areas
  text_field: text
  file_field: file
  played_field: played
  media_folder: media-source://media_source/media/messages
  areas: [living_room, bedroom]
  upload: /api/intercom/message   # optional: an endpoint that takes the recording and plays it itself
```

Without `script` the buttons stay hidden. Without `areas` the list of rooms comes from Assist
satellites and players matching `media.group_patterns`. Home has a button for the whole house, a room
page has one in its header that speaks only in that room, and the camera screen has one for that
camera's room. Recording needs HTTPS and an administrator account; otherwise a text field opens, where
keyboard dictation works. With `upload` (e.g. the Intercom integration's `/api/intercom/message`) the WAV goes there
with the areas in the address, and anyone signed in may record. Details are in the [guide](docs/guide.md#11-intercom).

## Dark mode

Settings → Devices & services → Home Dashboard → **Configure** offers Automatic, Light and Dark. The
choice applies to every device at once, without a reload. Automatic follows the system, so an iPad set
to Automatic turns dark at dusk. The map picks its colours when it opens. Each person can choose differently for themselves in **Background of this screen** (System, Light, Dark), and that choice stays with their account.

## Return to Home on a tablet

A tablet left alone closes what is open and goes back to Home after 3 minutes. Change it in the
settings or with `idle: {return_after: 300}` in seconds; `0` turns it off. Phones stay where they are.
A message being written, the settings, a web page and a robot's control card are never closed.

## Status bar on a tablet

A tablet on its side can show a 320 px column instead of the narrow bar: the time and date, the weather with the next
rain, what is on and open at home, the warnings, what runs now (a washer, a vacuum), the departures and the power of
chosen devices. A part with nothing to say is left out, and a tap on a part opens its window. Turn it on in menu →
**Look** → **Bar** → **Status bar**, which also chooses its parts, their order and colours (`appearance.status`).
Its facts come from `status_panel`:

```yaml
status_panel:
  doors: [binary_sensor.front_door, binary_sensor.balcony_door]
  now:
    - {entity: sensor.washer_phase, detail: sensor.washer_program, remaining: sensor.washer_left}
    - vacuum.robot
  power: [sensor.heat_pump_power, sensor.computer_power]
  departures: [sensor.tram_4]          # without it: the first departures block
```

Its button folds it back to the narrow bar on that tablet, and holding the button opens the menu. Details are in the
[guide](docs/guide.md#the-status-bar-of-a-tablet).

## Energy

The Energy page builds itself from Home Assistant's energy settings: Now, Used against the period before, Cost and the
share measured by devices, a chart with the period before behind it, and the devices. A grid meter with phases (e.g.
ZAMEL MEW-01) adds a card per phase with its power, current, power factor and voltage on the 207–253 V range; the
phases are found on the meter's device, or listed by hand:

```yaml
energy:
  phases:
    - {power: sensor.meter_l1_power, voltage: sensor.meter_l1_voltage, current: sensor.meter_l1_current, factor: sensor.meter_l1_power_factor}
  voltage_range: [207, 253]
```

A tap on a phase, a device or a tile opens a chart of the dashboard's own, with ranges and the lowest, average and
highest value. Details are in the [guide](docs/guide.md#8-music-energy-and-map).

An energy store on a battery (a power station such as an EcoFlow) gets a card on the page: its charge as a bar, what
it does (charging, discharging), the power in and out and how long it lasts. A tap opens the window of its block,
named by `block`:

```yaml
energy:
  storage:
    - block: EcoFlow                     # a block of a room or a shortcut, opened on a tap
      name: EcoFlow Delta 2
      battery: sensor.ecoflow_battery_level
      state: sensor.ecoflow_battery_charging_state
      labels: {charging: Charging, discharging: Discharging}
      input: sensor.ecoflow_total_in_power
      output: sensor.ecoflow_total_out_power
      remaining: sensor.ecoflow_remaining_time   # minutes
```

## Cameras

Cameras sit at the top of the page in a strip that scrolls sideways, with every camera that has an
area. Each thumbnail shows the age of its picture. The strip uses two kinds of source:

- **Stored pictures** (`image.*` entities ending in `_last_screen` or `_last_snapshot`).
- **Cameras from the platforms in `cameras.snapshot_platforms`**, `frigate` by default. Their picture
  comes from a server that already has the frame, so the camera is not woken. It refreshes every
  30 seconds while the page is visible.

Other `camera.*` entities are rejected on purpose: their thumbnail is fetched from the device itself,
which drains battery cameras. A camera on a battery (its device has a `device_class: battery` sensor, or
its platform is in `cameras.battery_platforms`) never reaches the strip, even when its platform is also
added to `snapshot_platforms`.

The **Security** filter hides the strip and shows every camera one under another. On the camera screen
a row of thumbnails switches between cameras, and switching stops the stream of the previous one.

`cameras.guest` hides the listed cameras while guest mode is on. Without `users` it holds for every account.
With `users` it holds only for those accounts, given by name or id, such as the one on a wall tablet:

```yaml
cameras:
  guest:
    entity: input_boolean.guest
    hide: [camera.living_room, camera.bedroom]
    users: [Tablet]
```

Tapping a picture opens the camera's window, still without a stream. The days of the week are at the top, and the
line of time with the recordings at the bottom: from Frigate, or the recorded live views of eufy battery cameras (the
media folder). **▶** plays a recording and never wakes the camera. **LIVE** starts a stream, found on the same device or
set in `cameras.live`. While the camera wakes the window shows its last picture with a loading ring, and the pill is
grey. Once the video moves the button turns into **DISCONNECT**, which ends the live view without closing the window;
moving the line of time disconnects too. The live view stops after two minutes or when the window closes.

`cameras.controls` names the camera whose device has the buttons for turning and the speaker, when the picture comes
from another system (e.g. Frigate, while turning and talking come from eufy). It is also set in **Dashboard settings →
The same camera in another integration**. How each camera turns (eufy, ONVIF, chosen by hand) and talks (the camera's
speaker, go2rtc, the intercom) is chosen in **Dashboard settings → Turning and talking of each camera**. Talking
through a camera works only once the live view moves. A camera unavailable in Home Assistant stays in its window with
its last picture dimmed, saying "The camera is unavailable". On a phone on its side, a tablet on its side and a wide window of a computer the picture fills the screen, and
buttons bring out the days and the line of time. Details are in the [guide](docs/guide.md#5-cameras).

On a tablet all cameras fill the screen, 2 to 5 in a row (`cameras.columns`), or one big camera live with the rest
small (`cameras.layout: featured`). A camera on a battery shows a red, blinking dot while a stream of it is open, and
its settings have a **Connections** tab: how many times and how long it was awake in the last 24 hours or 7 days.
The film button lists the recordings on the disk by day with a picture of each, and a camera that offers recordings
on its own card (`sd_recordings`, e.g. Neolink) gets a card button that brings them down.

## Locks on a wall tablet

On a tablet-sized screen a lock can only be locked, because anyone at the wall can reach it. Set
`security.unlock_on_tablet: true` to allow unlocking. On a phone the thumb must reach the far end of
the track, so a stray swipe does nothing. A lock that needs a code uses the regular dialog on a
phone and cannot be opened from a tablet.

## Development

`make help` lists the steps. `make demo` starts a throwaway Home Assistant with the real frontend and
demo entities at <http://127.0.0.1:8124/home-dashboard/home> (user `dev`, password `dev`). `make test-all`
runs everything. Add `?dashboard_debug=1` to the address to see the screen measurements.

The frontend has no build step: plain ES modules, with Lit in `www/vendor`.

`tests/fixtures/registry_snapshot.json` is an anonymised snapshot of a real installation, made with
`scripts/make_fixture.py`.

## FAQ

**STOP of a robot does nothing, the log says `extra keys not allowed @ data['entity_id']`** (a `quick` or an action
with `service: vector.stop`) — `vector.stop` takes the robot's `device_id`, not an entity, and before 1.6.3 the button
sent the block's entity too. Put `data: {device_id: <the robot's device id>}` in the `quick` (from 1.6.3 a `data` with
its own `device_id` goes alone) and `active: binary_sensor.<robot>_program` to show it only while a child's program
runs.

**The rows under a robot's card are gone** (a block with `card` and `groups`, 1.6.1) — they moved behind the gear in
the header next to the robot's name: it opens them as tabs, like a device's settings, and the arrow goes back to the
card. Blocks without a card keep their rows in the window.

**A notification shows `###` and a lone `!here`, without the QR code** (e.g. HomeKit Pairing) — the message is
Markdown, and the window of notifications knew only bold text and links. From this version it reads headings, pictures
(from Home Assistant itself or https only, the QR code on a white card), lists, italic and code; a message still cannot
bring its own HTML.

**Safari: "This webpage was reloaded because it was using significant memory"** (on a dashboard open for hours) — the
camera tiles of Home take a new picture every 30 s, and a camera of Home Assistant gave it in its own size: a picture
of Frigate's 1920 x 1080 holds about 8 MB in the browser, and Safari frees replaced pictures slowly. From this version
a tile asks for its picture in its own size (1280 x 720 for the big camera, 640 x 360 for the small ones, 320 x 180 in
the strip of a camera window), about 4 to 25 times less memory each. The code of the dashboard itself keeps the same
memory for hours (measured: 8 MB after 1200 changes of states and 30 windows). The window of a camera still shows
its full picture.

**"Docker is not running - start Docker Desktop and try again"** (or "Docker not found") after `make demo`,
`make docs` or `make docs-serve` — these commands run in Docker only. Install Docker Desktop, start it and wait
until it says it is running, then run the command again. `make doctor` shows what is missing.

**"uv not found - install it: …"** after `make setup`, `make test` or `make lint` — the developer's environment is
made by uv, which fetches the right Python itself. Install uv with the command in the message
(`curl -LsSf https://astral.sh/uv/install.sh | sh`) and open a new terminal. Trying the dashboard needs no uv.

**"make: *** No rule to make target 'ui'"** — `make ui` was the old name of the demo and is gone (one name for one
thing). Use `make demo`.

**In the editor the window of a block stays over the preview after choosing another room** — the window closed
by a step back in the history of the frame, which undid the frame's move to the other room. From this version the
preview closes it at once.

**A room's "On Home" in the editor says "This part has no form yet"** — it is a list of tiles. From this version its
Properties tab lists them: a click opens a tile in its form, the arrows move it, the bin removes it; the field above
adds one, "Choose from the list" several.

**The window of a camera on a battery shows no battery on an iPad or a phone on its side** — on a side the picture
fills the screen and the header lies over it; the battery stayed in the very corner of the screen, under the settings
button (and the status bar of iPadOS). From this version it stands in the top right corner of the picture, under the
header. Nothing to change in the settings.

**"null is not an object (evaluating 'window.matchMedia(TABLET_MEDIA_QUERY).matches')"** — Safari, iPhone and iPad
give no answer to a media query in a page whose frame is already gone (a preview frame of the editor just replaced,
a view of the app being closed) while its last drawing still runs. Nothing broke, but the message showed. From this
version such a page reads every query as not matching and the message is gone.

**A published menu entry does not show** — the entry had the field **Block** (`shortcut`) filled with a name of its
own, e.g. `shortcut: HD Editor`. That field is not a short name: it opens the block of that name, and an entry naming a
block that is not there was left out. From this version such an entry shows as its own link (`path`, `addon` or
`action`), and in the editor the field is a choice of the blocks there are. To fix an older entry: Menu → the entry →
empty **Block** → Publish.

**The end of a recorded intercom message is cut off** — the browser holds the last moment of the voice in its audio
buffers, and stopping at once on Done lost it. From this version the recording goes on for 0.7 s after Done (the
window says it is sending meanwhile), so the last words reach the speakers.

**The button for talking through the camera does nothing, or is crossed out** — talking needs the microphone, and a
browser gives it only over HTTPS. Over plain `http://` (e.g. `http://homeassistant.local:8123`) the button shows a
crossed-out microphone and a tap says so: "Talking through the camera needs an HTTPS connection". Open Home Assistant
over `https://`; in the Companion app set it in Settings → Companion app → Servers → internal URL. Before the live view
moves, a tap says "Talking through the camera works once the live view is on". The intercom works without HTTPS: it
opens a field for typing.

**The camera's volume slider changed nothing on iPhone, and the sound went only at the far end** — iPhone and iPad let
only their buttons change the volume of a video. From this version the sound goes through Web Audio and the slider
works smoothly. The one exception: a live view played as HLS on iPhone can only be muted and unmuted.

**The camera window went black when the camera disconnected** — from this version the last picture stays, dimmed,
saying "The camera is unavailable", and LIVE is off until the camera is back.

**On its side the live view sat to the left with a black band on the right** — fixed: the live view and the picture
standing in for it are centred.

**The button for talking through the camera is grey** — talking through a camera works only once the live view moves,
so you see whom you talk to. Tap LIVE and wait for the picture to move.

**The LIVE view has no sound although the speaker is on (recordings have it)** — the camera card of Home Assistant
starts its player muted, and a muted WebRTC player drops the stream's audio track for good. So there was sound only
when HLS won. From this version the player always takes the sound, which is heard only after a tap on the speaker.
If there is still none, load the app afresh (below).

**After LIVE the window was black before the camera connected** — the player of Home Assistant is black until its
first frame, and a camera on a battery takes a few seconds to wake. From this version the window shows the camera's
last picture until the video moves. If you still see black, load the app afresh (below).

**A Frigate camera shows the intercom instead of the camera's speaker** — its picture comes from Frigate, which has no
speaker. Link it to the same camera from eufy in **Dashboard settings → The same camera in another integration** and
set **Talking in a camera window → The camera's speaker**.

**After leaving the dashboard (for Settings, say) the menu of Home Assistant is hidden** — up to 1.0.2 the dashboard
hid the menu of Home Assistant by changing its setting, and Home Assistant saved it at every load (when the preferences
of the theme arrive) as your own choice, always hidden. From 1.0.3 the dashboard hides the menu by the kiosk
mode of Home Assistant, which Home Assistant never saves, and the menu comes back on any other page. If the menu was
already saved hidden, turn off once in your profile (your name at the bottom of the menu) *Always hide the sidebar*.

**The lines of power in the status bar vanish now and then** — up to 1.0.2 a failed read of the history (a tablet
waking up, the connection to Home Assistant coming back) emptied the lines drawn until the next read, 5 minutes on.
From 1.0.3 the lines stay and the read is tried again after 30 seconds; back on the page the history is
read anew.

**The browser warns that the tab with the dashboard or the editor uses a lot of energy or memory** (Safari: *This
webpage is using significant energy* / *significant memory*) — up to 1.0.3 the page worked itself out again on every
change of a state in Home Assistant, which on a home with power meters is many times a second, and the editor redrew
itself as often; a frame of the editor's preview loaded again (colour, person, phone or tablet) also stayed in memory.
From 1.0.4 the page takes a new state at most twice a second (a hidden tab every 10 seconds), the editor redraws for
states at most every 5 seconds, and the old frames are let go. Load the tab again once after updating.

**A flag's badge (e.g. "Mail") does not show** — the helper of `status_panel.flags` does not exist in Home Assistant,
or it is off. A helper added in YAML exists only after a reload (Developer tools → YAML → **Input booleans**), and its
automation after a reload of **Automations**. What happened before the reload does not turn it on by itself.

**The console is off, yet the tile says "On" with a "Turn off" button** — a cloud state (an Xbox, say) can stay "on"
after the console went off. Give the block `status`, `labels` and `active` with a sensor that checks the console on the
network (e.g. a template: the cloud "on" and a ping "on"); the tile's button then follows `active`.

**Away from home the app shows an old version of the dashboard** — the Home Assistant app comes back from the
background with old code in memory, or keeps a copy of a file. Menu → **Dashboard settings** → at the top **Load the app
afresh** (administrators): it empties the caches, fetches fresh files of the dashboard and opens the page again. It works over any
network the app reaches Home Assistant through. If even that does not help: app settings → Companion App →
Debugging → Reset frontend cache.

**After turning the phone the bottom bar is narrow and stuck to the right edge** — the bar keeps clear of the
sidebar of Home Assistant, which shows on a wider phone on its side (over 870 px). When the phone was turned while
the app was away, the bar kept the place of the page from the side view. Since this version it measures again on
every turn and when the app comes back. On an older version a tap on the page or a reload helps.

**The small player keeps showing a speaker that plays nothing** — some speakers, such as a HomePod after an AirPlay
stream ended, keep reporting `playing` without a title. Since this version such a speaker is not shown. Something
paused goes away after **Look → Bar → Paused stays** (10 minutes by default), and the × button closes the player until
something plays.

**The dashboard shows "Timeout waiting for strategy element"** — the integration is not set up, or
Home Assistant was not restarted after copying it.

**A light is missing** — it is probably a member of a light group, which replaces it, or it has no
room.

**A room in the menu scrolls the page instead of opening** — the device still runs an older version.
Reload the page; in the Companion app use Settings → Companion App → Debugging → Reset frontend cache.

**The area name on Home does nothing, or a room has only lights** — the page is an older version or
there is no `layout` block. Reload the page and describe the rooms in `layout`.

**The dashboard stays light at night** — check the colour mode in the integration options, the system setting, and in the Companion app its own
theme setting (App Configuration → Theme). A new look may need the frontend cache reset.

**The dashboard file** — it is a storage dashboard: `.storage/lovelace.home_dashboard`. Home Assistant
keeps it in memory, so a hand edit is lost unless it is stopped first. Use the editors in the dashboard.

**The Intercom button is missing** — the `intercom` block has no `script`. In a room it also needs a
speaker in that room.

**A web page block says it cannot open over HTTPS** — a browser refuses an `http://` page inside an
`https://` dashboard. Open the dashboard on the home network.

**A browser on a large screen goes back to Home by itself** — anything at least 900 px wide counts as a
tablet. Set `idle: {return_after: 0}`.

**Camera: "The picture was not taken" (the camera button turns red)** — Home Assistant did not keep the picture.
Most often a camera on a battery did not wake within 45 seconds (a poor signal, a flat battery, a power-saving
mode); try again, or start the live view and take the picture of it. Other causes: the camera is unavailable in
Home Assistant, or there is no media folder (`homeassistant: media_dirs`). The log of Home Assistant says more in a
line "Picture of camera.… not kept". After updating the integration to the version with pictures, Home Assistant
needs one restart.

**Intercom: "Not sent: no speaker is available in that room"** — the script found no speaker in that
room that worked at the time. With the Intercom integration the first working speaker of the room's list plays
(Settings → Devices & services → Intercom → Configure); an unavailable one is skipped, and a HomePod that is off or
unplugged will not play. Most often a voice satellite (e.g. Home Assistant Voice) lost its connection to Home
Assistant for a while: in Developer tools its `assist_satellite` entity is `unavailable`. Once it is `idle` again,
send the message once more. So that a room is never left without a voice, add a second speaker to its list as a
spare.

**A camera is missing from the strip** — it needs an area and must be available. A camera without a
stored picture must come from a platform in `cameras.snapshot_platforms`.

**I want to hide the bedroom cameras on the tablet** — list the cameras in `cameras.hero` and
`cameras.tiles`. The page then shows only those.

**A blind does not react to the button, or its percentage drifts** — most blinds report their position
only when they stop, so the sheet shows progress estimated from a 35 s full run. The real position
replaces the estimate when the blind stops.

**The Stop button of a blind is greyed out** — this blind does not support stopping in Home Assistant.

**A sheet cannot be pulled down with a finger** — pull it by the handle or the header. A slider, the
thermostat dial, cards and scrolled content keep the finger for themselves.

**The background ends under the status bar and a black strip appears under the navigation** — the page
is an older version. Close and reopen the app to refresh it.

**Pulling the page down does not refresh it in the app** — the page scrolls in the dashboard's view, not
in the app's window. Close and reopen the app.

**After choosing a filter there is empty space at the end of the page** — the page is an older version.
Close and reopen the app to refresh it.

**There is no pencil for editing** — editing is in the menu under the three dots, below the list of
areas, for administrators.

**An alarm opens the Home Assistant dialog instead of the dashboard's sheet** — this alarm needs a code,
and the dashboard's sheet has no keypad.

**The security filter has an unavailable "Security mode" tile** — this is the alarm of a device the
integration no longer has. The dashboard leaves such entities out, and the device can be removed in
Home Assistant.

**An alarm is greyed out** — the entity is unavailable because the camera does not answer. Check the
camera in the Eufy app, not the dashboard settings.

**A tile has no icon** — the entity uses an icon from a set Home Assistant does not have. The dashboard
then shows the default icon, and the `icon` field of the tile sets your own.

**The sheet of a light has no device options, such as a schedule** — such a device has a card of its own.
Set it with `card` in `entities.overrides`.

**The bottom bar covers the Music Assistant player** — the bar goes away only when the page can look into
the frame, which means administrators with the add-on card. A plain frame at `:8095` is out of its reach.
On a tablet the bar is at the side and stays.

**I have two cameras of the same place** — one is usually a stored picture from another integration. Hide
it with the `cameras.hide` list, such as `hide: [image.garage_last_screen]`.

**A camera is blurred with "Camera unavailable"** — the entity is unavailable, for example Frigate gets no
picture from it. Check the camera; the picture comes back by itself.

**I cannot switch off a guest mode** — a tile with `turn_on_only` goes off only through the PIN keypad, which
needs `off_pin: {service: script.guest_unlock, field: pin}`. The server checks the PIN.

**The page still zooms with fingers** — close and reopen the app. Also check the pinch to zoom setting in
the Companion app and turn it off.

**A camera in a room is blurred with "Guest mode"** — guest mode is on. On the room's page the camera stays blurred
and cannot be opened, and it is gone from Home and the security filter.

**The keys of the remote are greyed out** — the TV is off. Start it with the power button.

**Home Assistant dialogs are dark on a light dashboard** — the page is an older version. The dashboard
switches the Home Assistant theme to light only while it is open, without saving, so your theme comes
back when you leave.

## Origin

This dashboard began as a concept for Home Assistant in the Figma project
[Future concept](https://www.figma.com/proto/ZPRTON7huEj9kyXzPNxNgK/Future-concept?node-id=263-7391&comments-enabled=1&starting-point-node-id=263%3A7391).

## License

MIT. Lit is included under the BSD-3-Clause license.
