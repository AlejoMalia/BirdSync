# BirdSync

<p align="center"><img src="docs/images/banner-v2.jpg" alt="BirdSync — Intelligent Nest Monitoring" width="100%"></p>

<p align="left">🇪🇸 <a href="README.es.md">Spanish version · Versión en español</a></p>

**A solar-powered smart nest box for small birds: two cameras, sensors, a weighing nest, Wi-Fi and Bluetooth — and it saves energy by default.**

[360°](#360-view) · [Features](#features) · [Smart behaviour](#smart-behaviour) · [Assembly plan](#assembly-plan-a3) · [Voltage](#voltage-during-camera-sessions) · [Architecture](#architecture) · [Energy](#energy) · [Panel](#web-panel) · [Build it](#build-it) · [Try it](#try-it-without-hardware) · [Status](#project-status)

> **Design version 0.1.** The model, drawings, control logic and web panel are checked on a computer and the ESP32 firmware compiles. Nothing has been printed, wired or tested outdoors.

## 360 view

<p align="center"><img src="docs/images/turntable.gif" alt="Assembled, all the way round" width="520"><br><sub>Assembled, all the way round</sub></p>

<p align="center"><img src="docs/images/explode_360.gif" alt="Every piece leaves at the same time, spread around the centre, and comes back" width="720"><br><sub>Every piece leaves at the same time, spread around the centre, and comes back</sub></p>

<details open>
<summary><b>Eight fixed angles</b></summary>
<p align="center"><img src="docs/images/angles.jpg" alt="Eight fixed angles" width="100%"></p>
</details>

<table>
<tr>
<td align="center" width="33%"><img src="docs/images/exploded.jpg" alt="360 view" width="100%"></td>
<td align="center" width="33%"><img src="output/renders/section.png" alt="Cut-away" width="100%"><br><sub>Cut-away</sub></td>
<td align="center" width="33%"><img src="output/renders/door_open.png" alt="Door open for cleaning" width="100%"><br><sub>Door open for cleaning</sub></td>
</tr>
</table>

## Features

<table>
<tr>
<td width="33%" valign="top"><b>🔋 Saving by default</b><br>Out of the box only the sensors run, every 10 minutes. Cameras, infrared, sound and counter start off.</td>
<td width="33%" valign="top"><b>📷 Two cameras</b><br>Night-capable wide camera looking down on the nest, plus a small camera watching the entrance.</td>
<td width="33%" valign="top"><b>⚖️ Bird activity detection</b><br>The nest tray rests on a load cell: arrivals, time at home and visitor weight.</td>
</tr>
<tr>
<td width="33%" valign="top"><b>🌡️ Sensors</b><br>Nest and outdoor temperature and humidity, pressure, light, optional in/out counter.</td>
<td width="33%" valign="top"><b>☀️ Solar roof</b><br>6 W panel; the head turns in 90° steps so the panel faces south whatever way the entrance looks.</td>
<td width="33%" valign="top"><b>🪫 Two battery banks</b><br>One works, one rests and is charged first. They are never connected to each other.</td>
</tr>
<tr>
<td width="33%" valign="top"><b>📶 Bluetooth + Wi-Fi</b><br>Wake the camera from your phone over Bluetooth; watch it in a web panel over Wi-Fi.</td>
<td width="33%" valign="top"><b>🛠️ Printable or wooden</b><br>24 STL parts for a 220 × 220 × 250 mm printer, or 1:1 plans in 15 mm pine.</td>
<td width="33%" valign="top"><b>🌍 English and Spanish</b><br>Guide, plans, panel and Bluetooth page.</td>
</tr>
<tr>
<td width="33%" valign="top"><b>🚨 Environmental intelligence</b><br>Heat, cold, damp, falling pressure, unusual readings, failed sensors and intruders raise alerts.</td>
<td width="33%" valign="top"><b>🐦 Knows its resident</b><br>Estimates the species from weight and, with an optional model, from pictures.</td>
<td width="33%" valign="top"><b>📅 Follows the season</b><br>Sensor rhythm and alerts change with the species and the breeding phase.</td>
</tr>
</table>

## Smart behaviour

All of it runs on the low-power ESP32, with the Raspberry Pi off (except picture guesses).

```mermaid
flowchart LR
    SCALE["Nest scale, every 30 s"] --> ACT["Visits · weight · time at home"]
    ACT --> SP["Species estimate"]
    PIC["Pictures (optional model)"] --> SP
    ACT --> PH["Breeding phase"]
    CAL["Calendar"] --> PH
    SP --> REG["Self-regulation: sensor rhythm, heat limit"]
    PH --> REG
    ENV["Temperature · humidity · pressure"] --> AL["Alerts"]
    ACT --> AL
    REG --> AL
```

**Bird activity.** A weight step of 5 g or more over the empty nest is a bird. The empty-nest weight follows slowly as material and chicks add up. Visits shorter than 30 s can be missed; the optional beam counter catches every passage.

| Phase | Recognised by | What the house does |
|---|---|---|
| Still observing | first day | your settings |
| Empty | days without visits | sensors every 30 min or more |
| Night shelter | sleeps there, away by day | sensors every 20 min or more |
| Visits and nest building | visits in season | your settings |
| Incubating | two days and nights mostly sitting | sensors every 5 min, species heat limit |
| Chicks in the nest | two days of many short visits | same, plus cold-nest alert |
| Chicks have left | two days without visits | your settings, then empty |

**Alerts:** nest too hot · cold nest with chicks · temperature rising fast · damp nest · pressure falling fast · frost · heat wave · unusual for this hour (learned) · sensor failure · no parent for hours · heavy visitor. Shown in the web panel and over Bluetooth; there are no push notifications.

**Species:** blue, coal, crested and great tit, pied flycatcher, tree and house sparrow, nuthatch ([values and sources](hardware/species.md)). It decides from 8 visits and only with 70 % confidence; small tits weigh too much alike to be told apart by weight, so pick the species in the panel or add pictures.

**Pictures (optional):** `bash software/install.sh --with-bird-model` downloads Google's iNaturalist bird classifier (it does not know the crested tit). It learnt from daylight photographs, so expect poor results at night. Identification photos start at 0 a day.

## Architecture

Two controllers share the work: a low-power one that never stops watching, and a powerful one that sleeps until it is needed.

```mermaid
flowchart LR
    SUN["6 W solar panel"] --> BAT["Two LiFePO4 banks"]
    SENS["Sensors · scale · clock"] --> ESP["ESP32 — always on watch"]
    ESP -- "routes solar and load" --> BAT
    PHONE["Phone"] <-- "Bluetooth" --> ESP
    ESP -- "power on demand" --> PI["Raspberry Pi Zero 2 W — off by default"]
    ESP <-- "serial data" --> PI
    PI --> CAM["Cameras · microphone · IR light"]
    PI -- "Wi-Fi" --> WEB["Web panel"]
```

### From the ground up

| Layer | What is inside |
|---|---|
| Solar roof and head | 6 W panel, rotatable attic |
| Camera ceiling | Wide NoIR camera, 940 nm LEDs, microphone |
| Nest chamber | Plywood liner, hinged door, 28/32/35 mm rings |
| Scale | Removable tray on a load cell |
| Thermal gap | Air space with summer/winter shutters |
| Electronics bay | Removable sled: Pi, ESP32, batteries, chargers |

## Energy

| Level | Charge | What happens |
|---|---|---|
| Full | above 70 % | Everything you set up |
| Normal | 40–70 % | Camera on demand; fixed mode limited to 4 h a day |
| Saving | 20–40 % | Manual camera only, 3 minutes; sensors every 15 min or more |
| Survival | below 20 % | Sensors every 30 min; the reserve is untouchable |

**Camera modes:** on demand (default) · scheduled · fixed.

### Estimated autonomy

Planning figures, not measurements: 38.4 Wh of battery, about 11.7 Wh of winter harvest a day.

| Use | Wh/day | Days with no sun | Sustained by winter sun |
|---|---:|---:|:--:|
| Sensors only | 0.65 | 47 | ✅ |
| **Default** (+10 min of camera) | **1.09** | **28** | ✅ |
| Breeding: 5 min sensors + 2 identification photos | 1.31 | 24 | ✅ |
| Camera 1 h a day | 3.11 | 10 | ✅ |
| Camera fixed 4 h | 10.13 | 3 | ⚠️ barely |
| Camera fixed 24 h | 57.41 | 0.5 | ❌ |

Details: [hardware/energy.md](hardware/energy.md)

## Voltage during camera sessions

A Wi-Fi burst or the boot of the Pi can reset the house even when the battery looks fine at rest, so daily averages are not enough.

- The ESP32 reads the battery for one second **just before** powering the Pi, then samples about every 4 ms until the Pi is off.
- Each dip is tagged with what the Pi was doing: booting, idle, live view, recording or sound.
- The panel shows the curve, the lowest voltage by activity, the trend across sessions and the pause since the previous one, which helps tune how long and how often to use the camera. CSV download included.
- It flags readings under the warning level (2900 mV, adjustable) and restarts in the middle of a session.

It is on by default because it only runs while the Pi is already powered; turn it off in the settings. It measures the **battery side only**: check the Pi's 5 V line with an oscilloscope on the first prototype. The screen below comes from the simulator, so its numbers are invented.

<p align="center"><img src="docs/images/power_en.jpg" alt="Battery voltage before and during a camera session" width="70%"></p>

## Web panel

Live view, history charts, gallery, batteries and an autonomy preview before you change a setting. Screens from the simulator.

<table>
<tr>
<td valign="top" width="50%"><img src="docs/images/panel_en.jpg" alt="Web panel" width="100%"></td>
<td valign="top" width="50%"><img src="docs/images/panel_es.jpg" alt="Web panel" width="100%"></td>
</tr>
</table>

## Build it

| You want | Go to |
|---|---|
| 🧩 Picture plan on 3 A3 sheets (EN/ES) | [BirdSync_assembly_plan_A3_en_es.pdf](docs/BirdSync_assembly_plan_A3_en_es.pdf) |
| 📘 Assembly guide, 26 pages | [English PDF](docs/en/BirdSync_assembly_guide.pdf) · [PDF en español](docs/es/BirdSync_guia_de_montaje.pdf) |
| 🧊 Blender scene | [birdsync.blend](output/blend/birdsync.blend) |
| 🖨️ Parts to print | [output/stl/](output/stl) |
| 🪵 Wooden version and plywood liner | [plans/output/](plans/output): SVG 1:1, DXF, cut list |
| 🛒 Shopping list | [hardware/bom.csv](hardware/bom.csv) |
| 🔌 Pinout and wiring | [pinout](hardware/pinout.md) · [power circuit](hardware/power_circuit.md) |
| 📡 Bluetooth control page | [control.html](software/ble/control.html) |

| Specification | Value |
|---|---|
| Body | 150 × 150 mm, about 43 cm tall with roof |
| Inside the nest | 135.6 × 135.6 mm with liner |
| Entrance | 28, 32 or 35 mm, centre 128 mm above the nest floor |
| Print material | ASA or PETG, about 1.7 kg if solid |

Recommended: 0.4 mm nozzle, 0.2 mm layers, 4 walls, 20–30 % gyroid. Not PLA.

### Assembly plan (A3)

Toy-manual style, English and Spanish on the same sheets: numbered pieces, where each one goes, how the modules stack and the parts list. Print at A3, landscape.

<p align="center"><a href="docs/BirdSync_assembly_plan_A3_en_es.pdf"><img src="docs/images/assembly_plan.jpg" alt="First sheet of the A3 assembly plan" width="100%"></a></p>

### Assembly at a glance

<table>
<tr>
<td align="center" width="25%"><img src="output/renders/step_01_sled.png" alt="Electronics sled" width="100%"><br><sub><b>1.</b> Electronics sled</sub></td>
<td align="center" width="25%"><img src="output/renders/step_02_deck.png" alt="Upper deck" width="100%"><br><sub><b>2.</b> Upper deck</sub></td>
<td align="center" width="25%"><img src="output/renders/step_03_bay.png" alt="Electronics bay" width="100%"><br><sub><b>3.</b> Electronics bay</sub></td>
<td align="center" width="25%"><img src="output/renders/step_04_thermal.png" alt="Thermal module" width="100%"><br><sub><b>4.</b> Thermal module</sub></td>
</tr>
<tr>
<td align="center" width="25%"><img src="output/renders/step_05_scale.png" alt="Scale and tray" width="100%"><br><sub><b>5.</b> Scale and tray</sub></td>
<td align="center" width="25%"><img src="output/renders/step_06_nest.png" alt="Nest chamber" width="100%"><br><sub><b>6.</b> Nest chamber</sub></td>
<td align="center" width="25%"><img src="output/renders/step_07_door.png" alt="Door and entrance" width="100%"><br><sub><b>7.</b> Door and entrance</sub></td>
<td align="center" width="25%"><img src="output/renders/step_08_outdoor_camera.png" alt="Outdoor camera" width="100%"><br><sub><b>8.</b> Outdoor camera</sub></td>
</tr>
<tr>
<td align="center" width="25%"><img src="output/renders/step_09_ceiling.png" alt="Camera ceiling" width="100%"><br><sub><b>9.</b> Camera ceiling</sub></td>
<td align="center" width="25%"><img src="output/renders/step_10_roof.png" alt="Head and solar roof" width="100%"><br><sub><b>10.</b> Head and solar roof</sub></td>
<td align="center" width="25%"><img src="output/renders/step_11_mounting.png" alt="Back channel and brackets" width="100%"><br><sub><b>11.</b> Back channel and brackets</sub></td>
<td></td>
</tr>
</table>

## Try it without hardware

Needs [uv](https://docs.astral.sh/uv/) and a C++ compiler. The simulator runs the **same control logic** as the ESP32.

```bash
make demo
```

Open <http://127.0.0.1:8080>. The password is written to `software/data/first-password.txt`.

### Firmware

Needs [PlatformIO](https://platformio.org/). Compiled size: 70.8 % of flash, 10.0 % of RAM.

```bash
make firmware
```

### Rebuild everything

Needs Blender 5.2, `uv` and a C++ compiler. Every dimension lives in [design/params.py](design/params.py) and every text in [i18n/](i18n).

```bash
make all
```

Only the A3 plan:

```bash
make poster
```

The pictures and animations of this page:

```bash
make media
```

```text
design/      dimensions (single source)
blender/     parametric model, checks, animations
output/      .blend, STL, renders
plans/       wooden version and liner
hardware/    parts, pins, wiring, energy
firmware/    ESP32 (control logic testable on a computer)
software/    Raspberry Pi service, web panel, Bluetooth page
docs/        PDF guides (en, es)
i18n/        English and Spanish texts
```

## Project status

| Area | State |
|---|---|
| 3D model: watertight, fits the bed, checked pairs and door swing free of collisions | ✅ checked in software |
| Control, smart and voltage logic (1336 checks on invented data) and Pi software (16 tests) | ✅ passing |
| Web panel in simulation | ✅ tried in a browser |
| ESP32 firmware | ✅ compiles · ⬜ untested on the board |
| Activity, species, phases and alerts with real birds | ⬜ tuned on invented data only |
| Picture model | ⬜ never run with the real model |
| Voltage capture on real hardware, 5 V line | ⬜ needs a prototype and an oscilloscope |
| Real component sizes | ⬜ several unverified |
| Battery switching circuit | ⬜ design only — bench test first |
| Printing, sealing, heat, Bluetooth, cameras, power draw | ⬜ needs a prototype |

## Birds and safety

- Install or modify the box only outside the breeding season, and never open an occupied nest.
- Untreated wood inside, no fumes, no perch under the entrance; keep it out of afternoon sun.
- LiFePO4 cells with protection and fuses; never charge below 0 °C.
- Point the outdoor camera only at your own property. Keep the web panel on your home network.
