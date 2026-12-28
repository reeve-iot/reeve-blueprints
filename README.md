# Reeve blueprints

The official blueprint catalogue for [Reeve](https://github.com/reeve-iot/reeve). A blueprint is a workflow
template with typed inputs. A user picks the devices and values at install time, and Reeve turns the template
into a regular workflow. Users install them from the blueprint marketplace in the Reeve web app.

Documentation and the product overview: [reeve-iot.dev](https://reeve-iot.dev).

## Blueprints

A blueprint holds what should happen, not when: Reeve's blueprint format carries no trigger. After the install, create
an automation on the new workflow with the trigger from the last column.

### Lighting

| Id | What it does | Inputs | Trigger |
|---|---|---|---|
| `motion-light` | Turns a light on with motion and off after a time without motion | Motion sensor, Light, Light on/off control, Keep on after the last motion, Longest wait for the motion to stop | `StateChange`: `sensor.motionDetected` becomes `true` |
| `motion-light-when-dark` | The same, only while it is dark | As above, Light level sensor, Dark below | `StateChange`: `sensor.motionDetected` becomes `true` |
| `turn-light-on` | Turns a light on and, if wanted, off again after a time | Light, Turn off again after | Any, for example `StateChange`: `sensor.contactOpen` becomes `true` |
| `turn-off-after` | Turns a light, fan, switch or outlet off a time after it was turned on | Device, On/off control, Turn off after | `StateChange`: the same on/off property becomes `true` |
| `wake-up-light` | Brightens a light step by step | Light, Brightness at the start, Brightness at the end, Duration, Steps | `Cron`: when the light should start |
| `remote-light-control` | Toggles, brightens and dims a light with three buttons | Light, Button for on and off, Button for brighter, Button for dimmer, Brightness step, Lowest brightness | `DeviceEvent`: the remote, `button.singleClick`, any button |
| `dial-light-control` | Changes brightness, white temperature and colour with a three-position wheel; two clicks switch, three set the default | Light, Wheel positions for brightness, white temperature and colour, Brightness, white temperature and colour per step, Lowest brightness, Default brightness, Default white temperature | `DeviceEvent`: the remote, no event type, no button |
| `set-light-brightness` | Sets a light to a brightness percentage | Light, Brightness | Any |

### Climate and covers

| Id | What it does | Inputs | Trigger |
|---|---|---|---|
| `humidity-fan` | Runs a fan while the air is humid | Humidity sensor, Fan, Fan on/off control, Humid above, Margin, Longest run | `StateChange`: `sensor.humidity`, operator `gt`, the value of Humid above |
| `climate-off-while-open` | Switches a climate device off while a window is open and restores its mode afterwards | Window sensor, Climate device, Open for, Closed for, Longest wait for the window | `StateChange`: `sensor.contactOpen` becomes `true` |
| `heating-schedule` | Comfort temperature during a part of the day, eco otherwise and while a window is open | Thermostat, Window sensor, Comfort time, Comfort temperature, Eco temperature | `Cron` at the start and at the end of the comfort time, and `StateChange`: `sensor.contactOpen` becomes `true` and `false` |
| `set-thermostat-temperature` | Sets a thermostat's target temperature | Thermostat, Target temperature | Any |
| `close-cover` | Moves a cover to a position; closes it unless you change the position | Cover, Position | `Sun` or `Cron` |

### Notifications

| Id | What it does | Inputs | Trigger |
|---|---|---|---|
| `appliance-finished` | Reports that an appliance has been idle for a time, judged by its power | Meter, Power reading, Idle below, Idle for, Send as a warning | `StateChange`: the same power reading, operator `lt`, the value of Idle below |
| `left-open-alert` | Reports a door or window that stays open | Sensor, Open for, Send as a warning | `StateChange`: `sensor.contactOpen` becomes `true` |
| `notify-state` | Reports whether an on/off property is on or off | Device, On/off property, Send as a warning | `StateChange`: the same property becomes `true`, `false` or one trigger for each |
| `notify-reading` | Reports the value of a reading, such as a low battery | Device, Reading, Send as a warning | `StateChange`: the same reading with a limit, for example `sensor.batteryLevel`, operator `lt`, `20` |
| `camera-detection-photo` | Sends the photo or clip of a camera detection | Camera, Send a clip, Send as a warning | `CameraObjectDetected` with a minimum interval |

### Switching

| Id | What it does | Inputs | Trigger |
|---|---|---|---|
| `set-switch-power` | Switches one gang of a wall switch on or off | Switch, Gang, Power on | Any |
| `set-outlet-power` | Switches one socket of an outlet or smart plug on or off | Outlet, Socket, Power on | Any |
| `set-fan-power` | Switches a fan on or off | Fan, Power on | Any |

### Good to know

- A blueprint cannot read the settings of its trigger. Where an input and a trigger hold the same value, such as a
  threshold or a time, enter it in both, and change it in both.
- Reeve has no text input, so the notification texts are fixed and in English, and they name the property but not the
  device. Install the blueprint once per device; to change the text, edit the workflow. An update of the blueprint
  replaces the edited workflow.
- Notifications go to the user who installed the blueprint.
- No blueprint contains a script, so none needs a scripting permission. All of them use Reeve's canonical device types
  and capability keys and work with devices of every integration.
- `dial-light-control` needs Reeve 1.7.3 or later, and its install fails on older versions. The other blueprints whose
  inputs have default values need Reeve 1.0.1 or later, the rest 1.0.0. Reeve shows the version in the blueprint's
  details and does not enforce it. Reeve 1.0.0 does not fill in the defaults, and the workflow then does not compile.

## How Reeve uses this repository

Reeve adds this repository as its official, verified blueprint repository and reads it from the `main` branch
as raw files, so a change merged to `main` is what installations get. Tags and GitHub Releases mark versions
of the catalogue as a whole; the [changelog](CHANGELOG.md) lists them.

On each sync, Reeve compares the latest commit on `main` with the one it saw before. When it changed, Reeve
downloads `reeve-blueprints.json` and every file it lists, and checks each file's sha256 against the manifest.
A blueprint whose checksum does not match cannot be installed. If any file fails to download or any entry is
invalid, Reeve keeps the catalogue from the previous sync. Syncs run every 6 hours by default and whenever an
administrator starts one.

The [Reeve resource index](https://github.com/reeve-iot/reeve-index) also lists every blueprint here, built
from the same manifest.

| Path | Holds |
|---|---|
| `reeve-blueprints.json` | The manifest: one entry per blueprint with its version, file and checksum |
| `blueprints/<id>.json` | One blueprint per file: a workflow export plus its typed `inputs` |
| `tools/generate.py` | The catalogue as Python data. Writes the blueprint files and the manifest |
| `tools/validate.py` | Checks the manifest, the checksums, the inputs and the workflow graphs |
| `tools/capability_kinds.py` | The capability keys the blueprints use, the type each one holds and the enum tokens |

The file formats are described in Reeve's
[blueprint reference](https://github.com/reeve-iot/reeve/blob/main/docs/reference/blueprints.md) and the
[blueprint schema](https://github.com/reeve-iot/reeve/blob/main/schemas/blueprints.schema.json). The same
reference explains how to add a blueprint repository of your own to Reeve.

## Contributing

The blueprint files and the manifest are generated, so a change starts in `tools/generate.py`. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the workflow and [docs/authoring.md](docs/authoring.md) for the rules
every blueprint follows.

## Licence

MIT, see [LICENSE](LICENSE).
