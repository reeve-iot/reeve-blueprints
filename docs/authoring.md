# Authoring blueprints

This page describes the files in this repository and the rules `tools/validate.py` enforces. The full file
format, including every input selector, is in Reeve's
[blueprint reference](https://github.com/reeve-iot/reeve/blob/main/docs/reference/blueprints.md).

## The manifest

`reeve-blueprints.json` sits at the repository root:

```json
{
  "schemaVersion": 1,
  "blueprints": [
    {
      "id": "set-light-brightness",
      "name": "Set light brightness",
      "version": "1.0.0",
      "file": "blueprints/set-light-brightness.json",
      "checksum": "sha256:<hex of the file's bytes>",
      "tags": ["lighting"],
      "minPlatformVersion": "1.0.0",
      "author": "Reeve",
      "description": "Set a light to a chosen brightness percentage."
    }
  ]
}
```

`schemaVersion` is the number `1`. Every entry needs a non-blank `id`, `name`, `version`, `file` and `checksum`,
and ids are unique. Reeve rejects the whole manifest when one entry breaks these rules. The `file` path is
relative to the repository root. The validator also checks that each file's `id` and `version` match its
manifest entry and that every `.json` file in `blueprints/` is listed.

## A blueprint file

A blueprint file is a Reeve workflow export with the blueprint's `id`, `version`, `author`, `tags` and
`inputs` added. `definitionJson` is a string that holds the workflow graph, `{ "nodes": [...], "edges": [...] }`.
The file carries only the members the
[blueprint schema](https://github.com/reeve-iot/reeve/blob/main/schemas/blueprints.schema.json) allows, so it
has no `$schema` member. A file is at most 2 MiB.

At install time Reeve replaces every `{{input.<name>}}` placeholder in `definitionJson` with the value the user
chose. A string that is exactly one placeholder becomes the input's native JSON value, so number and boolean
inputs stay typed. A placeholder inside a longer string is replaced with the value as text, so
`expr:round({{input.minutes}} * 60000)` becomes `expr:round(2.5 * 60000)`. Reeve's blueprint reference describes only
the exact form; the embedded one is what the installer does and tests.

`mode`, `maxConcurrentRuns` and `maxQueuedRuns` set the run mode of a newly installed workflow. An update leaves the
run mode of the installed workflow alone.

## Rules

### Inputs

Each input has a unique name that matches `^[A-Za-z_][A-Za-z0-9_]*$`, a non-empty label and a selector of type
`device`, `capability`, `room`, `number`, `time_range` or `boolean`. Inputs do not use `visibleIf`. A `capability` input
comes after the `device` input it names in `deviceInputName`. Every input is used in the workflow, and a `number` input
has a `min` and a `max`.

Thresholds, times, levels and temperatures are inputs, never values in the graph. Give each one a `default` that fits
its selector where a sensible one exists. A `device` or `capability` input has no default. Reeve fills defaults in from
version 1.0.1 on, so the generator writes `minPlatformVersion` 1.0.1 for a blueprint that has one. On Reeve 1.0.0 the
placeholder stays in the workflow; use such an input in an expression or a typed value, where the workflow then does not
compile, and not only in a notification text.

The format has no input for a text, a choice, a scene, a helper or several devices, and no optional device. Write a
second blueprint instead of a device input that only some users need.

A `device` selector that filters on a capability names a canonical key such as `light.isOn` or
`cover.position`. A bare token such as `state` matches no device.

### The graph

Every canvas, the main one and each branch or loop body, has exactly one `WorkflowInput` node. It is the start point: it
has no incoming edge, and every other node has an incoming edge and is reachable from it. Edge mappings are objects keyed
by the input port name. The generator's `canvas()` chains its steps in order.

The blocks used are `WorkflowInput`, `WorkflowOutput`, `SetProperty`, `GetProperty`, `WaitForProperty`,
`WaitForDuration`, `IfElse`, `ForLoop`, `WhileLoop`, `Expression`, `JsonToText`, `SendNotification` and
`SendCameraNotification`, and from Reeve 1.7.3 `AdjustProperty` and `AdjustHue`. There are no `CSharpScript` nodes, so
installing a blueprint never needs a scripting permission.

- **Expressions.** A string that starts with `expr:` is an
  [expression](https://github.com/reeve-iot/reeve/blob/main/docs/reference/expressions.md). It reads the output of an
  earlier node of the same canvas as `${previous.<id>.Value}`, so such a node's id has only letters, digits and
  underscores. A workflow expression cannot read a device: read it with `GetProperty` first.
- **Branches and loops.** A branch sees neither the outer nodes nor the trigger. The placeholders of the inputs work
  everywhere, because they are replaced before the workflow runs. Bring any other value in with `carried=`, and read it
  as `${parameter.<Name>}`, which can be null and needs a `??`.
- **`WorkflowOutput`** takes its values from the outputs of other nodes, so compute one in an `Expression` node first.
  Reeve ignores the node's configuration and does not evaluate an expression in its mappings, and its compiler reports
  neither.
- **Waits.** `WaitForDuration` and `WaitForProperty` take their time from an input, so every wait has a limit the user
  can see. To act when a state lasts, wait for its end and test `Outcome` for `timed_out`; `left-open-alert` is the
  example.
- **Run mode.** A run that sleeps in `WaitForDuration` holds the workflow's place, and one parked in `WaitForProperty`
  does not. Use `Restart` when a new trigger should start the time anew, and `Queued` when every trigger counts.

### Newer blocks and trigger fields

A blueprint that uses a block or a trigger field that Reeve 1.0.0 does not have sets `min_platform` in its generator
entry to the version that brought it. `tools/validate.py` knows these: `AdjustProperty`, `AdjustHue` and
`${trigger.steps}` came with Reeve 1.7.3. Older installations show the blueprint, and its install fails there. Merge it
only after that release.

### The trigger

A blueprint file cannot carry a trigger, so its `description` names the one to pair it with, as `Trigger: ...`, with the
trigger type and the capability key. The validator requires it. Add the trigger to the tables in the README too. A
`StateChange` has no payload: read the device in the workflow. A `DeviceEvent` counts buttons from 0 in
`${trigger.buttonIndex}`, while Reeve shows them from 1.

### Setting a device property

A blueprint controls a device with a `SetProperty` node:

- `typeArguments.T` is the type the property holds. `tools/capability_kinds.py` lists each capability key the
  blueprints use and its type. Reeve knows `Boolean`, `Number`, `String` and `Collection<String>`.
- The edge into the node maps `Target` to a literal object with exactly two members. `deviceId` is a lone
  `{{input.<name>}}` placeholder of a `device` input. `key` is the capability key.
- `Value` is a literal of type `T`, an expression, or a lone placeholder of an input whose selector gives that type
  (`boolean` for `Boolean`, `number` for `Number`). An enum value is a token that `ENUM_TOKENS` lists, because Reeve's
  compiler does not check it.
- The `device` input filters on the same key, so the picker offers only devices that have it. `ALWAYS_REPORTED` lists
  the keys every device of a type has, which need no filter of their own.

`GetProperty` and `WaitForProperty` take the same `Target` and `T`.

A device input filters on one key. A light input that filters on `light.colorTemperature` may also set
`light.brightness`; `IMPLIED_BY_FILTER` in `tools/capability_kinds.py` lists such pairs. Reeve checks every literal
`Target` of a workflow against its device and disables an automation whose device lacks the key, also when the node
never runs, so a blueprint cannot treat such a property as optional.

### Adjusting a property

These blocks need Reeve 1.7.3 and take their values from edge mappings.

- `AdjustProperty` adds `Delta` to a number property. It has a literal `Target` as above, no `typeArguments`, and the
  optional `Minimum`, `Maximum` and `InitialValue`.
- `AdjustHue` turns a light's colour by `Delta` degrees. `Light` is a lone placeholder of a `device` input with
  `deviceType` `Light`, and `Saturation` is optional. A light without colour fails the node, so it may set
  `"errorPolicy": {"policy": "Skip"}`. No other node sets an error policy.

### Letting the user pick the property

Where devices of several types can do the job, such as a fan, or the switch or outlet that powers it, take a `device`
input without a filter and a `capability` input on it. The `Target.key` is a lone placeholder of the `capability` input,
and `T` is `Boolean` or `Number`. The install form offers only properties of that type, which Reeve reads from the first
node of the main canvas that uses the input, so use it there and not only in a branch.

### Switch and outlet gangs

A switch or outlet exposes each gang as a channel, `<root>.channels[<index>].isOn`. The index is the device's
own vendor index, and its base differs between integrations, so a blueprint never hardcodes it. Instead:

- the `device` input filters on `switch.channels` or `outlet.channels`;
- a second input with a `capability` selector names that device input in `deviceInputName`;
- the `Target.key` is a lone placeholder of the `capability` input, and `T` is `Boolean`.

The install-time picker then offers the on/off keys the chosen device reports, its gangs among them.
`set-switch-power` in `tools/generate.py` is the example.

## Troubleshooting

### `git status` shows changes after `tools/generate.py`

A blueprint file or the manifest was edited by hand, or `tools/generate.py` changed without a regeneration.
Commit the regenerated files with the generator change. CI fails on any difference.

### `checksum mismatch`

A file under `blueprints/` does not match the sha256 in the manifest. Change `tools/generate.py` instead of
the file and run the generator again.

### `Target.key '...' hardcodes a channel index`

The blueprint addresses a gang with a literal key such as `switch.channels[0].isOn`. Take the gang as a
`capability` input, as described under [Switch and outlet gangs](#switch-and-outlet-gangs).

### `device selector.capability '...' must be a dotted canonical key`

The `capability` filter of a `device` input is a bare token. Use the canonical key, for example `light.isOn`.

### `Target.key '...' is not a catalogue key listed in tools/capability_kinds.py`

The blueprint sets a key whose type the repository does not know. Add the key to `KEY_TERMS` in
`tools/capability_kinds.py` with the type it holds in Reeve.

### `uses the block '...'; this repository authors only ...`

The graph uses a block outside the list above. Express the blueprint with the listed blocks, or extend the
validator together with the generator.

### `uses ..., which needs minPlatformVersion ...`

The graph uses a block or a trigger field of a newer Reeve. Set `min_platform` in the generator entry.

### `an input sets a default, ... but minPlatformVersion is ...`

Reeve 1.0.0 does not fill in defaults. The generator sets the version, so run it again.

### `the description must name the trigger to pair the blueprint with`

Add `Trigger: ` and the trigger type with its settings to the blueprint's description.

### A blueprint installs, but its workflow fails when it runs

Usually the `Target.key` names a channel the chosen device does not have. At install time Reeve checks that
the key is a catalogue key of type `T` and that the device has the capability its `device` input filters on.
It cannot check that a channel index exists on the device, which is why gangs are always picked at install
time.
