# Changelog

All notable changes to the blueprint catalogue are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Each blueprint carries its own `version` in
`reeve-blueprints.json`; a tag marks a version of the whole catalogue.

## Unreleased

Added, at version 1.0.0:

- Lighting: `dial-light-control`. It needs Reeve 1.8.0.

## 1.1.0 - 2026-12-27

Blueprints whose inputs have default values need Reeve 1.0.1 or later.

Added, each at version 1.0.0:

- Lighting: `motion-light`, `motion-light-when-dark`, `turn-off-after`, `wake-up-light` and `remote-light-control`.
- Climate: `humidity-fan`, `climate-off-while-open` and `heating-schedule`.
- Notifications: `appliance-finished`, `left-open-alert`, `notify-state`, `notify-reading` and
  `camera-detection-photo`.

Changed:

- `close-cover` 1.1.0 has the input Position and is named Set cover position. The default 0 closes the cover as before.
- `turn-light-on` 1.1.0 has the input Turn off again after. The default 0 leaves the light on as before. New
  installations use the run mode Restart, so a trigger that fires again starts the time anew. An updated installation
  keeps its run mode; set it to Restart in the workflow's settings if you use the timer.
- `set-light-brightness`, `set-switch-power`, `set-outlet-power`, `set-fan-power` and `set-thermostat-temperature`
  1.0.1 name a trigger in their description. Their workflows are unchanged.

## 1.0.0 - 2026-11-28

First release, for Reeve 1.0.0 and later. Seven blueprints, each at version 1.0.0: `close-cover`,
`turn-light-on`, `set-light-brightness`, `set-switch-power`, `set-outlet-power`, `set-fan-power` and
`set-thermostat-temperature`.
