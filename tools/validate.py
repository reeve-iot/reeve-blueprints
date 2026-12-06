#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys

from capability_kinds import BOOLEAN, KEY_TERMS, NUMBER, PROPERTY_ARGUMENTS

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "reeve-blueprints.json"
MAX_BYTES = 2 * 1024 * 1024
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SELECTOR_TYPES = {"device", "capability", "room", "number", "time_range", "boolean"}
WORKFLOW_INPUT_BLOCK = "WorkflowInput"
PROPERTY_BLOCKS = ("SetProperty", "GetProperty", "WaitForProperty")
AUTHORED_BLOCKS = (WORKFLOW_INPUT_BLOCK,) + PROPERTY_BLOCKS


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
        if "default" in i:
            fail(f"{bp_id}: input '{name}' sets a default, which the Reeve 1.0.0 marketplace install dialog does not submit")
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


def validate_property_node(bp_id: str, node: dict, edges: list, inputs: list) -> None:
    node_id = node.get("id", "<?>")
    term = (node.get("typeArguments") or {}).get("T")
    if term not in PROPERTY_ARGUMENTS:
        fail(f"{bp_id}: {node['blockTypeId']} node '{node_id}' must bind typeArguments.T to one of "
             f"{', '.join(PROPERTY_ARGUMENTS)}, not {term!r}")

    into = [e for e in edges if e.get("targetNodeId") == node_id]
    mappings = {}
    for e in into:
        m = e.get("mappings")
        if not isinstance(m, dict):
            fail(f"{bp_id}: edge '{e.get('id')}' mappings must be an object keyed by input port")
        mappings.update(m)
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
        if term != BOOLEAN:
            fail(f"{bp_id}: node '{node_id}' takes its key from a capability input, which offers on/off keys; "
                 f"their T is {BOOLEAN}, not {term}")
        if not isinstance(device_capability, str) or not CHANNELS_CAPABILITY_RE.match(device_capability):
            fail(f"{bp_id}: node '{node_id}' takes its key from a gang input, so device input '{device_ref}' must filter "
                 f"on '<root>.channels', not {device_capability!r}")
    elif CHANNEL_MEMBER_RE.search(key):
        fail(f"{bp_id}: node '{node_id}' Target.key '{key}' hardcodes a channel index; the gang base is not stable "
             f"across integrations, so take it as a 'capability' input and reference it as '{{{{input.<name>}}}}'")
    elif key not in KEY_TERMS:
        fail(f"{bp_id}: node '{node_id}' Target.key '{key}' is not a catalogue key listed in tools/capability_kinds.py "
             f"(add it there with the type the key holds in Reeve)")
    elif KEY_TERMS[key] != term:
        fail(f"{bp_id}: node '{node_id}' Target.key '{key}' holds {KEY_TERMS[key]}, but typeArguments.T is {term}")
    elif device_capability != key:
        fail(f"{bp_id}: node '{node_id}' Target.key '{key}' differs from device input '{device_ref}' capability "
             f"filter {device_capability!r}; the picker would offer devices that lack the key")

    if node.get("blockTypeId") == "SetProperty":
        value = mappings.get("Value") or {}
        if value.get("type") != "literal":
            fail(f"{bp_id}: SetProperty node '{node_id}' needs a literal Value mapping")
        v = value.get("literalValue")
        value_input = lone_input(v)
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
        elif term not in (BOOLEAN, NUMBER):
            fail(f"{bp_id}: SetProperty node '{node_id}' has a literal Value for T={term}, which this repository does not author")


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
        validate_graph_shape(bp_id, graph)
        for edge in graph.get("edges") or []:
            if not isinstance(edge.get("mappings"), dict):
                fail(f"{bp_id}: edge '{edge.get('id')}' mappings must be an object keyed by input port")
        for n in graph.get("nodes", []):
            if n.get("blockTypeId") not in AUTHORED_BLOCKS:
                fail(f"{bp_id}: node '{n.get('id')}' uses the block {n.get('blockTypeId')!r}; this repository authors "
                     f"only {', '.join(AUTHORED_BLOCKS)}")
            if n.get("blockTypeId") in PROPERTY_BLOCKS:
                validate_property_node(bp_id, n, graph.get("edges") or [], inputs)

    print(f"OK: {len(entries)} blueprint(s) validated")


if __name__ == "__main__":
    main()
