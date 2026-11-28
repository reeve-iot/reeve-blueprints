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
inputs stay typed.

## Rules

### Inputs

Each input has a unique name that matches `^[A-Za-z_][A-Za-z0-9_]*$`, a non-empty label and a selector of type
`device`, `capability`, `room`, `number`, `time_range` or `boolean`. Inputs do not use `visibleIf` or
`default`: the Reeve 1.0.0 marketplace install dialog does not submit a default. A `capability` input comes
after the `device` input it names in `deviceInputName`.

A `device` selector that filters on a capability names a canonical key such as `light.isOn` or
`cover.position`. A bare token such as `state` matches no device.

### The graph

The graph has exactly one `WorkflowInput` node. It is the start point: it has no incoming edge, and every other
node has an incoming edge and is reachable from it. Edge mappings are objects keyed by the input port name.

The only blocks used are `WorkflowInput`, `SetProperty`, `GetProperty` and `WaitForProperty`. There are no
`CSharpScript` nodes, so installing a blueprint never needs a scripting permission.

### Setting a device property

A blueprint controls a device with a `SetProperty` node:

- `typeArguments.T` is the type the property holds. `tools/capability_kinds.py` lists each capability key the
  blueprints use and its type. Reeve knows `Boolean`, `Number`, `String` and `Collection<String>`; the
  validator accepts a `Value` only for `Boolean` and `Number`.
- The edge into the node maps `Target` to a literal object with exactly two members. `deviceId` is a lone
  `{{input.<name>}}` placeholder of a `device` input. `key` is the capability key.
- `Value` is a literal of type `T`, or a lone placeholder of an input whose selector gives that type (`boolean`
  for `Boolean`, `number` for `Number`).
- The `device` input filters on the same key, so the picker offers only devices that have it.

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

The graph uses a block outside the list above. Express the blueprint with `SetProperty`, or extend the
validator together with the generator.

### A blueprint installs, but its workflow fails when it runs

Usually the `Target.key` names a channel the chosen device does not have. At install time Reeve checks that
the key is a catalogue key of type `T` and that the device has the capability its `device` input filters on.
It cannot check that a channel index exists on the device, which is why gangs are always picked at install
time.
