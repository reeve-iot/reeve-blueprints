#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib

from capability_kinds import BOOLEAN, NUMBER

ROOT = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINTS_DIR = ROOT / "blueprints"
MANIFEST_PATH = ROOT / "reeve-blueprints.json"
EXPORTED_AT = "2026-06-01T00:00:00+00:00"
AUTHOR = "Reeve"
MIN_PLATFORM = "1.0.0"

START_NODE_ID = "start"


def node(node_id: str, block_type_id: str, configuration: dict, x: int = 400, y: int = 160,
         type_arguments: dict | None = None) -> dict:
    n = {
        "id": node_id,
        "blockTypeId": block_type_id,
        "position": {"x": x, "y": y},
        "configuration": configuration,
    }
    if type_arguments is not None:
        n["typeArguments"] = type_arguments
    return n


def set_property(node_id: str, term: str, device_input: str, key: str, value) -> tuple[dict, dict]:
    mappings = {
        "Target": {"type": "literal", "literalValue": {"deviceId": "{{input." + device_input + "}}", "key": key}},
        "Value": {"type": "literal", "literalValue": value},
    }
    return node(node_id, "SetProperty", {}, type_arguments={"T": term}), mappings


def graph(*steps: tuple[dict, dict]) -> str:
    all_nodes = [node(START_NODE_ID, "WorkflowInput", {}, x=160, y=160)] + [n for n, _ in steps]
    edges = [
        {
            "id": f"{START_NODE_ID}->{n['id']}",
            "sourceNodeId": START_NODE_ID,
            "targetNodeId": n["id"],
            "mappings": mappings,
        }
        for n, mappings in steps
    ]
    return json.dumps({"nodes": all_nodes, "edges": edges}, separators=(",", ":"))


def device(capability: str | None = None, device_type: str | None = None) -> dict:
    sel: dict = {"type": "device"}
    if capability:
        sel["capability"] = capability
    if device_type:
        sel["deviceType"] = device_type
    return sel


def capability(device_input_name: str) -> dict:
    return {"type": "capability", "deviceInputName": device_input_name}


def number(minimum=None, maximum=None, step=None, unit=None) -> dict:
    sel: dict = {"type": "number"}
    if minimum is not None:
        sel["min"] = minimum
    if maximum is not None:
        sel["max"] = maximum
    if step is not None:
        sel["step"] = step
    if unit is not None:
        sel["unit"] = unit
    return sel


def inp(name, label, selector, *, description=None) -> dict:
    d: dict = {"name": name, "label": label, "required": True, "selector": selector}
    if description is not None:
        d["description"] = description
    return d


BLUEPRINTS = [
    {
        "id": "close-cover",
        "name": "Close a cover",
        "version": "1.0.0",
        "description": "Close a cover or blind. Pair it with a sunset trigger to close covers at dusk.",
        "tags": ["covers"],
        "inputs": [inp("cover", "Cover", device(capability="cover.position", device_type="Cover"),
                       description="The cover or blind to close.")],
        "definition": graph(set_property("close-cover", NUMBER, "cover", "cover.position", 0)),
    },
    {
        "id": "turn-light-on",
        "name": "Turn a light on",
        "version": "1.0.0",
        "description": "Turn a light on. Pair it with a motion trigger for a night light.",
        "tags": ["lighting"],
        "inputs": [inp("light", "Light", device(capability="light.isOn", device_type="Light"),
                       description="The light to switch on.")],
        "definition": graph(set_property("light-on", BOOLEAN, "light", "light.isOn", True)),
    },
    {
        "id": "set-light-brightness",
        "name": "Set light brightness",
        "version": "1.0.0",
        "description": "Set a light to a chosen brightness percentage.",
        "tags": ["lighting"],
        "inputs": [
            inp("light", "Light", device(capability="light.brightness", device_type="Light"),
                description="The dimmable light to adjust."),
            inp("brightness", "Brightness (%)", number(0, 100, 1),
                description="Target brightness from 0 to 100."),
        ],
        "definition": graph(set_property("set-brightness", NUMBER, "light", "light.brightness", "{{input.brightness}}")),
    },
    {
        "id": "set-switch-power",
        "name": "Set switch power",
        "version": "1.0.0",
        "description": "Switch a wall switch gang on or off.",
        "tags": ["general"],
        "inputs": [
            inp("device", "Switch", device(capability="switch.channels", device_type="Switch"),
                description="The switch to control."),
            inp("channel", "Gang", capability("device"),
                description="Which gang of the switch to drive."),
            inp("on", "Power on", {"type": "boolean"},
                description="On (true) or off (false)."),
        ],
        "definition": graph(set_property("set-power", BOOLEAN, "device", "{{input.channel}}", "{{input.on}}")),
    },
    {
        "id": "set-outlet-power",
        "name": "Set outlet power",
        "version": "1.0.0",
        "description": "Switch an outlet or smart plug socket on or off.",
        "tags": ["general"],
        "inputs": [
            inp("device", "Outlet", device(capability="outlet.channels", device_type="Outlet"),
                description="The outlet or smart plug to control."),
            inp("channel", "Socket", capability("device"),
                description="Which socket of the outlet to drive."),
            inp("on", "Power on", {"type": "boolean"},
                description="On (true) or off (false)."),
        ],
        "definition": graph(set_property("set-power", BOOLEAN, "device", "{{input.channel}}", "{{input.on}}")),
    },
    {
        "id": "set-fan-power",
        "name": "Set fan power",
        "version": "1.0.0",
        "description": "Switch a fan on or off.",
        "tags": ["general"],
        "inputs": [
            inp("device", "Fan", device(capability="fan.isOn", device_type="Fan"),
                description="The fan to control."),
            inp("on", "Power on", {"type": "boolean"},
                description="On (true) or off (false)."),
        ],
        "definition": graph(set_property("set-power", BOOLEAN, "device", "fan.isOn", "{{input.on}}")),
    },
    {
        "id": "set-thermostat-temperature",
        "name": "Set thermostat temperature",
        "version": "1.0.0",
        "description": "Set a thermostat to a target temperature.",
        "tags": ["climate"],
        "inputs": [
            inp("thermostat", "Thermostat", device(capability="climate.targetTemperature", device_type="Climate"),
                description="The thermostat to control."),
            inp("target", "Target temperature", number(5, 30, 0.5, "°C"),
                description="Target temperature in degrees Celsius."),
        ],
        "definition": graph(set_property("set-temp", NUMBER, "thermostat", "climate.targetTemperature", "{{input.target}}")),
    },
]


def content_for(bp: dict) -> str:
    obj = {
        "id": bp["id"],
        "schemaVersion": "1.0",
        "exportedAtUtc": EXPORTED_AT,
        "name": bp["name"],
        "version": bp["version"],
        "description": bp["description"],
        "tags": bp["tags"],
        "author": AUTHOR,
        "definitionJson": bp["definition"],
        "inputParametersJson": None,
        "outputParametersJson": None,
        "inputs": bp["inputs"],
    }
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def sha256(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> None:
    BLUEPRINTS_DIR.mkdir(exist_ok=True)
    entries = []
    for bp in BLUEPRINTS:
        rel = f"blueprints/{bp['id']}.json"
        text = content_for(bp)
        (ROOT / rel).write_text(text, encoding="utf-8")
        entries.append({
            "id": bp["id"],
            "name": bp["name"],
            "version": bp["version"],
            "file": rel,
            "checksum": sha256(text),
            "tags": bp["tags"],
            "minPlatformVersion": MIN_PLATFORM,
            "author": AUTHOR,
            "description": bp["description"],
        })

    manifest = {"schemaVersion": 1, "blueprints": entries}
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Generated {len(entries)} blueprint(s) + {MANIFEST_PATH.name}")


if __name__ == "__main__":
    main()
