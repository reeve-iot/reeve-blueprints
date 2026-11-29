# Reeve blueprints

The official blueprint catalogue for [Reeve](https://github.com/reeve-iot/reeve). A blueprint is a workflow
template with typed inputs. A user picks the devices and values at install time, and Reeve turns the template
into a regular workflow. Users install them from the blueprint marketplace in the Reeve web app.

Documentation and the product overview: [reeve-iot.dev](https://reeve-iot.dev).

## Blueprints

| Id | Name | What it does | Inputs |
|---|---|---|---|
| `close-cover` | Close a cover | Closes a cover. Pair it with a sunset trigger. | Cover |
| `turn-light-on` | Turn a light on | Turns a light on. Pair it with a motion trigger. | Light |
| `set-light-brightness` | Set light brightness | Sets a light to a brightness percentage | Light, Brightness (%) |
| `set-switch-power` | Set switch power | Switches one gang of a wall switch on or off | Switch, Gang, Power on |
| `set-outlet-power` | Set outlet power | Switches one socket of an outlet or smart plug on or off | Outlet, Socket, Power on |
| `set-fan-power` | Set fan power | Switches a fan on or off | Fan, Power on |
| `set-thermostat-temperature` | Set thermostat temperature | Sets a thermostat's target temperature | Thermostat, Target temperature |

Every blueprint sets one device property with the `SetProperty` block and needs no scripting permission.
All of them work with Reeve 1.0.0 and later.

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
| `tools/capability_kinds.py` | The capability keys the blueprints use and the type each one holds |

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
