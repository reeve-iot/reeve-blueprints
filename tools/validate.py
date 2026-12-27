#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys

from capability_kinds import (ALWAYS_REPORTED, BOOLEAN, ENUM_TOKENS, IMPLIED_BY_FILTER, KEY_TERMS, NUMBER,
                              PROPERTY_ARGUMENTS, STRING)

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "reeve-blueprints.json"
MAX_BYTES = 2 * 1024 * 1024
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SELECTOR_TYPES = {"device", "capability", "room", "number", "time_range", "boolean"}
WORKFLOW_INPUT_BLOCK = "WorkflowInput"
PROPERTY_BLOCKS = ("SetProperty", "GetProperty", "WaitForProperty", "AdjustProperty")
ADJUST_PROPERTY_PORTS = ("Target", "Delta", "Minimum", "Maximum", "InitialValue")
ADJUST_HUE_PORTS = ("Light", "Delta", "Saturation")
BLOCKS_SINCE = {"AdjustProperty": (1, 8, 0), "AdjustHue": (1, 8, 0)}
TRIGGER_FIELDS_SINCE = {"steps": (1, 8, 0)}
SUB_CANVASES = {"IfElse": {"Then", "Else"}, "ForLoop": {"Body"}, "WhileLoop": {"Body"}}
AUTHORED_BLOCKS = (WORKFLOW_INPUT_BLOCK, "WorkflowOutput", "Expression", "JsonToText", "WaitForDuration",
                   "SendNotification", "SendCameraNotification", "AdjustHue") + PROPERTY_BLOCKS + tuple(SUB_CANVASES)
FIRST_VERSION_WITH_DEFAULTS = (1, 0, 1)
RUN_MODES = ("Single", "Restart", "Queued", "Parallel")


def fail(msg: str) -> None:
    print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


def validate_inputs(bp_id: str, content: dict) -> None:
    seen: set[str] = set()
    devices: set[str] = set()
    for i in content.get("inputs", []) or []:
        name = i.get("name", "")
        if not NAME_RE.match(name or ""):
            fail(f"{bp_id}: input name '{name}' is invalid")
        if not (i.get("label") or "").strip():
            fail(f"{bp_id}: input '{name}' has no label")
        if name in seen:
            fail(f"{bp_id}: duplicate input name '{name}'")
        seen.add(name)
        if "visibleIf" in i:
            fail(f"{bp_id}: input '{name}' uses reserved 'visibleIf'")
        sel = i.get("selector")
        if not isinstance(sel, dict) or sel.get("type") not in SELECTOR_TYPES:
            fail(f"{bp_id}: input '{name}' has an unknown selector type")
        if sel.get("type") == "capability" and sel.get("deviceInputName") not in devices:
            fail(f"{bp_id}: capability input '{name}' must name an earlier 'device' input in deviceInputName, "
                 f"not {sel.get('deviceInputName')!r}")
        if sel.get("type") == "device":
            devices.add(name)
            cap = sel.get("capability")
            if cap is not None and (not isinstance(cap, str) or "." not in cap):
                fail(f"{bp_id}: input '{name}' device selector.capability '{cap}' must be a dotted canonical "
                     f"key such as light.isOn")
        if sel.get("type") == "number":
            validate_number_range(bp_id, name, sel)
        if "default" in i:
            validate_default(bp_id, name, i["default"], sel)


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_number_range(bp_id: str, name: str, sel: dict) -> None:
    low, high = sel.get("min"), sel.get("max")
    if not is_number(low) or not is_number(high) or low >= high:
        fail(f"{bp_id}: number input '{name}' needs a min below its max")


def validate_default(bp_id: str, name: str, default: object, sel: dict) -> None:
    kind = sel["type"]
    if kind == "number":
        step = sel.get("step")
        fits = is_number(default) and sel["min"] <= default <= sel["max"]
        if fits and step:
            steps = (default - sel["min"]) / step
            fits = abs(steps - round(steps)) < 1e-9
    elif kind == "boolean":
        fits = isinstance(default, bool)
    elif kind == "time_range":
        fits = (isinstance(default, dict) and set(default) == {"start", "end"}
                and all(isinstance(t, str) and TIME_RE.match(t) for t in default.values())
                and default["start"] <= default["end"])
    else:
        fail(f"{bp_id}: input '{name}' sets a default, but a '{kind}' input names something only the home has")
    if not fits:
        fail(f"{bp_id}: input '{name}' default {default!r} does not fit its '{kind}' selector")


TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
EMBEDDED_PLACEHOLDER_RE = re.compile(r"\{\{input\.([A-Za-z_][A-Za-z0-9_]*)\}\}")
PREVIOUS_RE = re.compile(r"\$\{previous\.([^.}]*)\.")
READABLE_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PLACEHOLDER_RE = re.compile(r"^\{\{input\.([A-Za-z_][A-Za-z0-9_]*)\}\}$")


def validate_graph_shape(bp_id: str, graph: dict) -> None:
    nodes = graph.get("nodes") or []
    if not nodes:
        fail(f"{bp_id}: the workflow graph has no nodes")

    ids = [n.get("id") for n in nodes]
    edges = graph.get("edges") or []

    in_degree = {i: 0 for i in ids}
    adjacency: dict = {i: [] for i in ids}
    for e in edges:
        src, dst = e.get("sourceNodeId"), e.get("targetNodeId")
        if src in adjacency and dst in in_degree:
            in_degree[dst] += 1
            adjacency[src].append(dst)

    starts = [n.get("id") for n in nodes if n.get("blockTypeId") == WORKFLOW_INPUT_BLOCK]
    if not starts:
        fail(f"{bp_id}: workflow has no '{WORKFLOW_INPUT_BLOCK}' start node")
    if len(starts) > 1:
        fail(f"{bp_id}: workflow has {len(starts)} '{WORKFLOW_INPUT_BLOCK}' nodes; exactly one is allowed")

    start = starts[0]
    if in_degree[start] != 0:
        fail(f"{bp_id}: the '{WORKFLOW_INPUT_BLOCK}' node must be the single start point and cannot have "
             f"incoming connections")

    extra_roots = [i for i in ids if i != start and in_degree[i] == 0]
    if extra_roots:
        fail(f"{bp_id}: workflow must have a single start point; these nodes have no incoming "
             f"connection: {', '.join(map(str, extra_roots))}")

    reachable = {start}
    queue = [start]
    while queue:
        for nxt in adjacency[queue.pop()]:
            if nxt not in reachable:
                reachable.add(nxt)
                queue.append(nxt)

    unreachable = [i for i in ids if i not in reachable]
    if unreachable:
        fail(f"{bp_id}: these nodes are unreachable from the start node: {', '.join(map(str, unreachable))}")


CHANNEL_MEMBER_RE = re.compile(r"\.channels\[")
CHANNELS_CAPABILITY_RE = re.compile(r"^[A-Za-z]+\.channels$")


def lone_input(value: object) -> str | None:
    match = PLACEHOLDER_RE.match(value) if isinstance(value, str) else None
    return match.group(1) if match else None


def incoming_mappings(node_id: str, edges: list) -> dict:
    mappings = {}
    for e in edges:
        if e.get("targetNodeId") == node_id:
            mappings.update(e["mappings"])
    return mappings


def validate_adjust_ports(bp_id: str, node: dict, mappings: dict, ports: tuple, inputs: list) -> None:
    by_name = {i.get("name"): i for i in inputs}
    block, node_id = node["blockTypeId"], node["id"]
    if node.get("configuration") or node.get("typeArguments"):
        fail(f"{bp_id}: {block} node '{node_id}' takes its values from edge mappings and binds no type argument")
    unknown = sorted(set(mappings) - set(ports))
    if unknown:
        fail(f"{bp_id}: {block} node '{node_id}' has no input {', '.join(unknown)}")
    if "Delta" not in mappings:
        fail(f"{bp_id}: {block} node '{node_id}' needs a Delta mapping")
    for port, mapping in mappings.items():
        if port in ("Target", "Light"):
            continue
        value = mapping.get("literalValue")
        input_type = (by_name.get(lone_input(value)) or {}).get("selector", {}).get("type")
        if mapping.get("type") != "literal" or not (is_number(value) or is_expression(value) or input_type == "number"):
            fail(f"{bp_id}: {block} node '{node_id}' {port} must be a literal number, an expression or a 'number' input")


def validate_hue_node(bp_id: str, node: dict, edges: list, inputs: list) -> None:
    mappings = incoming_mappings(node["id"], edges)
    validate_adjust_ports(bp_id, node, mappings, ADJUST_HUE_PORTS, inputs)
    light = mappings.get("Light") or {}
    by_name = {i.get("name"): i for i in inputs}
    selector = (by_name.get(lone_input(light.get("literalValue"))) or {}).get("selector") or {}
    if light.get("type") != "literal" or selector.get("type") != "device" or selector.get("deviceType") != "Light":
        fail(f"{bp_id}: AdjustHue node '{node['id']}' Light must be one '{{{{input.x}}}}' placeholder of a 'device' "
             f"input with deviceType Light")


def validate_property_node(bp_id: str, node: dict, edges: list, inputs: list) -> None:
    node_id = node.get("id", "<?>")
    mappings = incoming_mappings(node_id, edges)
    if node["blockTypeId"] == "AdjustProperty":
        validate_adjust_ports(bp_id, node, mappings, ADJUST_PROPERTY_PORTS, inputs)
        term = NUMBER
    else:
        term = (node.get("typeArguments") or {}).get("T")
    if term not in PROPERTY_ARGUMENTS:
        fail(f"{bp_id}: {node['blockTypeId']} node '{node_id}' must bind typeArguments.T to one of "
             f"{', '.join(PROPERTY_ARGUMENTS)}, not {term!r}")

    target = (mappings.get("Target") or {})
    literal = target.get("literalValue")
    if target.get("type") != "literal" or not isinstance(literal, dict) or set(literal) != {"deviceId", "key"}:
        fail(f"{bp_id}: {node['blockTypeId']} node '{node_id}' needs a literal Target mapping "
             f"with exactly deviceId and key")

    by_name = {i.get("name"): i for i in inputs}
    device_ref = lone_input(literal["deviceId"])
    if device_ref is None or (by_name.get(device_ref) or {}).get("selector", {}).get("type") != "device":
        fail(f"{bp_id}: node '{node_id}' Target.deviceId must be one '{{{{input.x}}}}' placeholder of a 'device' input")

    device_capability = by_name[device_ref]["selector"].get("capability")
    key = literal["key"]
    key_ref = lone_input(key)
    if key_ref is not None:
        selector = (by_name.get(key_ref) or {}).get("selector") or {}
        if selector.get("type") != "capability":
            fail(f"{bp_id}: node '{node_id}' Target.key references '{{{{input.{key_ref}}}}}', which is not a "
                 f"'capability' selector input")
        if selector.get("deviceInputName") != device_ref:
            fail(f"{bp_id}: node '{node_id}' Target.key is picked on device input '{selector.get('deviceInputName')}' "
                 f"but Target.deviceId is '{device_ref}'")
        if term not in (BOOLEAN, NUMBER):
            fail(f"{bp_id}: node '{node_id}' takes its key from a capability input, so typeArguments.T must be "
                 f"{BOOLEAN} or {NUMBER}, not {term}")
        if device_capability is not None and not (term == BOOLEAN and CHANNELS_CAPABILITY_RE.match(device_capability)):
            fail(f"{bp_id}: node '{node_id}' takes its key from a capability input, so device input '{device_ref}' "
                 f"must filter on no capability, or on '<root>.channels' for a gang, not {device_capability!r}")
    elif CHANNEL_MEMBER_RE.search(key):
        fail(f"{bp_id}: node '{node_id}' Target.key '{key}' hardcodes a channel index; the gang base is not stable "
             f"across integrations, so take it as a 'capability' input and reference it as '{{{{input.<name>}}}}'")
    elif key not in KEY_TERMS:
        fail(f"{bp_id}: node '{node_id}' Target.key '{key}' is not a catalogue key listed in tools/capability_kinds.py "
             f"(add it there with the type the key holds in Reeve)")
    elif KEY_TERMS[key] != term:
        fail(f"{bp_id}: node '{node_id}' Target.key '{key}' holds {KEY_TERMS[key]}, but typeArguments.T is {term}")
    elif device_capability != key and key not in IMPLIED_BY_FILTER.get(device_capability, ()) and key not in ALWAYS_REPORTED.get(by_name[device_ref]["selector"].get("deviceType"), ()):
        fail(f"{bp_id}: node '{node_id}' Target.key '{key}' differs from device input '{device_ref}' capability "
             f"filter {device_capability!r}; the picker would offer devices that lack the key")

    if node.get("blockTypeId") == "SetProperty":
        value = mappings.get("Value") or {}
        if value.get("type") != "literal":
            fail(f"{bp_id}: SetProperty node '{node_id}' needs a literal Value mapping")
        v = value.get("literalValue")
        value_input = lone_input(v)
        if is_expression(v):
            return
        if value_input is not None:
            expected = {BOOLEAN: "boolean", NUMBER: "number"}.get(term)
            selector_type = (by_name.get(value_input) or {}).get("selector", {}).get("type")
            if expected is None or selector_type != expected:
                fail(f"{bp_id}: SetProperty node '{node_id}' Value '{{{{input.{value_input}}}}}' is a "
                     f"'{selector_type}' input, which does not give a {term} literal")
        elif term == BOOLEAN and not isinstance(v, bool):
            fail(f"{bp_id}: SetProperty node '{node_id}' Value {v!r} must be a JSON boolean for T={term}")
        elif term == NUMBER and (isinstance(v, bool) or not isinstance(v, (int, float))):
            fail(f"{bp_id}: SetProperty node '{node_id}' Value {v!r} must be a JSON number for T={term}")
        elif term == STRING and v in ENUM_TOKENS.get(key, ()):
            return
        elif term not in (BOOLEAN, NUMBER):
            fail(f"{bp_id}: SetProperty node '{node_id}' has the Value {v!r}, which is not a token of '{key}' listed in "
                 f"tools/capability_kinds.py")


def is_expression(value: object) -> bool:
    return isinstance(value, str) and value.startswith("expr:")


def strings_in(value: object):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings_in(item)


def validate_placeholders(bp_id: str, graph: dict, inputs: list) -> None:
    kinds = {i["name"]: i["selector"]["type"] for i in inputs}
    used: set[str] = set()
    for text in strings_in(graph):
        names = EMBEDDED_PLACEHOLDER_RE.findall(text)
        if text.count("{{") != len(names):
            fail(f"{bp_id}: {text!r} holds a malformed placeholder; write {{{{input.<name>}}}}")
        used.update(names)
        for name in names:
            if name not in kinds:
                fail(f"{bp_id}: placeholder '{{{{input.{name}}}}}' names no input")
            if lone_input(text) is None and kinds[name] not in ("number", "boolean", "capability"):
                fail(f"{bp_id}: {text!r} embeds the '{kinds[name]}' input '{name}' in a longer text; only number, boolean "
                     f"and capability inputs read as plain text")
    unused = [name for name in kinds if name not in used]
    if unused:
        fail(f"{bp_id}: input(s) {', '.join(unused)} are never used in the workflow")


def validate_wait(bp_id: str, node: dict) -> None:
    field = "DurationMs" if node["blockTypeId"] == "WaitForDuration" else "TimeoutSeconds"
    bound = (node.get("configuration") or {}).get(field)
    if not isinstance(bound, str) or not EMBEDDED_PLACEHOLDER_RE.search(bound):
        fail(f"{bp_id}: {node['blockTypeId']} node '{node['id']}' must take {field} from an input")


def validate_output_node(bp_id: str, node: dict, edges: list) -> None:
    mappings = [m for e in edges if e.get("targetNodeId") == node["id"] for m in e["mappings"].values()]
    if node.get("configuration") or not mappings or any(m.get("type") != "direct" for m in mappings):
        fail(f"{bp_id}: WorkflowOutput node '{node['id']}' must take its values from the outputs of other nodes; Reeve "
             f"ignores its configuration and does not evaluate an expression in its mappings")


def validate_canvas(bp_id: str, canvas: dict, inputs: list) -> None:
    validate_graph_shape(bp_id, canvas)
    edges = canvas.get("edges") or []
    for edge in edges:
        if not isinstance(edge.get("mappings"), dict):
            fail(f"{bp_id}: edge '{edge.get('id')}' mappings must be an object keyed by input port")
    ids = {n.get("id") for n in canvas["nodes"]}
    for n in canvas["nodes"]:
        block, node_id = n.get("blockTypeId"), n.get("id")
        if block not in AUTHORED_BLOCKS:
            fail(f"{bp_id}: node '{node_id}' uses the block {block!r}; this repository authors "
                 f"only {', '.join(AUTHORED_BLOCKS)}")
        for text in strings_in([n.get("configuration"), [e["mappings"] for e in edges if e.get("targetNodeId") == node_id]]):
            for source in PREVIOUS_RE.findall(text):
                if source not in ids or not READABLE_ID_RE.match(source):
                    fail(f"{bp_id}: node '{node_id}' reads ${{previous.{source}}}, which is not a node of the same canvas "
                         f"with an id of letters, digits and underscores")
        if block == "WorkflowOutput":
            validate_output_node(bp_id, n, edges)
        if block in PROPERTY_BLOCKS:
            validate_property_node(bp_id, n, edges, inputs)
        if block == "AdjustHue":
            validate_hue_node(bp_id, n, edges, inputs)
        if "errorPolicy" in n and (block != "AdjustHue" or n["errorPolicy"] != {"policy": "Skip"}):
            fail(f"{bp_id}: node '{node_id}' sets an errorPolicy; only AdjustHue may, as Skip, for a light without colour")
        if block in ("WaitForDuration", "WaitForProperty"):
            validate_wait(bp_id, n)
        sub_canvases = n.get("subCanvases") or {}
        if set(sub_canvases) != SUB_CANVASES.get(block, set()):
            fail(f"{bp_id}: node '{node_id}' ({block}) holds the sub-canvases {sorted(sub_canvases)}, "
                 f"not {sorted(SUB_CANVASES.get(block, set()))}")
        for sub_canvas in sub_canvases.values():
            validate_canvas(bp_id, sub_canvas, inputs)


def nodes_in(canvas: dict):
    for n in canvas["nodes"]:
        yield n
        for sub_canvas in (n.get("subCanvases") or {}).values():
            yield from nodes_in(sub_canvas)


def validate_platform(bp_id: str, entry: dict, content: dict, graph: dict) -> None:
    declared = entry.get("minPlatformVersion")
    if not isinstance(declared, str) or not re.match(r"^\d+\.\d+\.\d+$", declared):
        fail(f"{bp_id}: minPlatformVersion {declared!r} must be a version such as 1.0.1")
    version = tuple(int(part) for part in declared.split("."))
    if version < FIRST_VERSION_WITH_DEFAULTS and any("default" in i for i in content.get("inputs") or []):
        fail(f"{bp_id}: an input sets a default, which Reeve fills in from 1.0.1 on, but minPlatformVersion is {declared}")
    needed = {f"the block {n['blockTypeId']}": BLOCKS_SINCE[n["blockTypeId"]]
              for n in nodes_in(graph) if n.get("blockTypeId") in BLOCKS_SINCE}
    needed.update({f"the trigger field {field}": since for field, since in TRIGGER_FIELDS_SINCE.items()
                   if any(f"${{trigger.{field}}}" in text for text in strings_in(graph))})
    for what, since in needed.items():
        if version < since:
            fail(f"{bp_id}: uses {what}, which needs minPlatformVersion {'.'.join(map(str, since))}, not {declared}")


def validate_description(bp_id: str, content: dict) -> None:
    if not re.search(r"\bTriggers?: \S", content.get("description") or ""):
        fail(f"{bp_id}: the description must name the trigger to pair the blueprint with, as 'Trigger: ...'")


def validate_run_mode(bp_id: str, content: dict) -> None:
    if content.get("mode", "Single") not in RUN_MODES:
        fail(f"{bp_id}: mode {content['mode']!r} must be one of {', '.join(RUN_MODES)}")


def main() -> None:
    if not MANIFEST_PATH.exists():
        fail("reeve-blueprints.json missing")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("schemaVersion") != 1:
        fail("schemaVersion must be 1")
    entries = manifest.get("blueprints")
    if not isinstance(entries, list) or not entries:
        fail("blueprints array is required and must be non-empty")

    ids = [e.get("id") for e in entries]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        fail(f"duplicate blueprint id(s) {', '.join(map(str, duplicates))}; the host refuses the whole manifest")

    listed = {e.get("file") for e in entries}
    unlisted = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "blueprints").glob("*.json")
                      if p.relative_to(ROOT).as_posix() not in listed)
    if unlisted:
        fail(f"{', '.join(unlisted)} not listed in reeve-blueprints.json; delete the file or add the blueprint")

    for e in entries:
        bp_id = e.get("id", "<?>")
        for field in ("id", "name", "version", "file", "checksum"):
            if not isinstance(e.get(field), str) or not e[field].strip():
                fail(f"{bp_id}: manifest entry needs a non-blank '{field}'")
        path = ROOT / e["file"]
        if not path.exists():
            fail(f"{bp_id}: file {e['file']} not found")
        data = path.read_bytes()
        if len(data) > MAX_BYTES:
            fail(f"{bp_id}: content exceeds 2 MiB")
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        if digest != e["checksum"]:
            fail(f"{bp_id}: checksum mismatch (manifest {e['checksum']} vs file {digest})")
        content = json.loads(data.decode("utf-8"))
        for field in ("id", "version"):
            if content.get(field) != e[field]:
                fail(f"{bp_id}: file {e['file']} has {field} {content.get(field)!r}, the manifest {e[field]!r}")
        defn = content.get("definitionJson")
        if not isinstance(defn, str):
            fail(f"{bp_id}: definitionJson must be a string holding the workflow graph")
        graph = json.loads(defn)
        inputs = content.get("inputs", []) or []
        validate_inputs(bp_id, content)
        validate_canvas(bp_id, graph, inputs)
        validate_placeholders(bp_id, graph, inputs)
        validate_platform(bp_id, e, content, graph)
        validate_description(bp_id, content)
        validate_run_mode(bp_id, content)

    print(f"OK: {len(entries)} blueprint(s) validated")


if __name__ == "__main__":
    main()
