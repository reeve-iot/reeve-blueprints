#!/usr/bin/env python3
from __future__ import annotations

import dataclasses
import hashlib
import json
import pathlib
from collections.abc import Callable

from capability_kinds import BOOLEAN, NUMBER, STRING, TEXT_MAP

ROOT = pathlib.Path(__file__).resolve().parent.parent
BLUEPRINTS_DIR = ROOT / "blueprints"
MANIFEST_PATH = ROOT / "reeve-blueprints.json"
EXPORTED_AT = "2026-06-01T00:00:00+00:00"
AUTHOR = "Reeve"
MIN_PLATFORM = "1.0.0"
MIN_PLATFORM_WITH_DEFAULTS = "1.0.1"
MIN_PLATFORM_WITH_ADJUST_BLOCKS = "1.8.0"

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


def literal(value) -> dict:
    return {"type": "literal", "literalValue": value}


def value_of(input_name: str) -> str:
    return "{{input." + input_name + "}}"


def expr(text: str) -> str:
    return "expr:" + text


def previous(node_id: str, port: str = "Value") -> str:
    return "${previous." + node_id + "." + port + "}"


def parameter(name: str) -> str:
    return "${parameter." + name + "}"


def minutes_as_ms(input_name: str) -> str:
    return expr(f"round({value_of(input_name)} * 60000)")


def minutes_as_seconds(input_name: str) -> str:
    return expr(f"round({value_of(input_name)} * 60)")


def hours_as_seconds(input_name: str) -> str:
    return expr(f"round({value_of(input_name)} * 3600)")


@dataclasses.dataclass
class Step:
    node: dict
    mappings: dict = dataclasses.field(default_factory=dict)
    carried: dict = dataclasses.field(default_factory=dict)


def target(device_input: str, key: str) -> dict:
    return literal({"deviceId": value_of(device_input), "key": key})


def set_property(node_id: str, term: str, device_input: str, key: str, value) -> Step:
    return Step(node(node_id, "SetProperty", {}, type_arguments={"T": term}),
                {"Target": target(device_input, key), "Value": literal(value)})


def adjust_property(node_id: str, device_input: str, key: str, delta: str, **bounds: str) -> Step:
    mappings = {"Target": target(device_input, key), "Delta": literal(delta)}
    mappings.update({name: literal(value) for name, value in bounds.items()})
    return Step(node(node_id, "AdjustProperty", {}), mappings)


def adjust_hue(node_id: str, device_input: str, delta: str) -> Step:
    n = node(node_id, "AdjustHue", {})
    n["errorPolicy"] = {"policy": "Skip"}
    return Step(n, {"Light": literal(value_of(device_input)), "Delta": literal(delta)})


def get_property(node_id: str, term: str, device_input: str, key: str) -> Step:
    return Step(node(node_id, "GetProperty", {}, type_arguments={"T": term}),
                {"Target": target(device_input, key)})


def wait_for_property(node_id: str, term: str, device_input: str, key: str, predicate: str, timeout: str) -> Step:
    configuration = {"Predicate": expr(predicate), "TimeoutSeconds": timeout}
    return Step(node(node_id, "WaitForProperty", configuration, type_arguments={"T": term}),
                {"Target": target(device_input, key)})


def wait_for_duration(node_id: str, duration: str) -> Step:
    return Step(node(node_id, "WaitForDuration", {"DurationMs": duration}))


def expression(node_id: str, term: str, text: str) -> Step:
    return Step(node(node_id, "Expression", {"Expression": text}, type_arguments={"T": term}))


def send_notification(node_id: str, title: str, message: str, level: str) -> Step:
    return Step(node(node_id, "SendNotification", {"Title": title, "Message": message, "Level": level}))


def container(node_id: str, block_type_id: str, configuration: dict, sub_canvases: dict, carried: dict | None) -> Step:
    carried = carried or {}
    n = node(node_id, block_type_id, configuration)
    n["subCanvases"] = sub_canvases
    if carried:
        n["passthrough"] = list(carried)
    return Step(n, carried=carried)


def if_else(node_id: str, condition: str, then: dict, otherwise: dict | None = None,
            carried: dict | None = None) -> Step:
    return container(node_id, "IfElse", {"Condition": expr(condition)},
                     {"Then": then, "Else": otherwise or canvas()}, carried)


def for_loop(node_id: str, count: str, body: dict) -> Step:
    return container(node_id, "ForLoop", {"From": 0, "To": count, "Step": 1}, {"Body": body}, None)


def while_loop(node_id: str, body: dict) -> Step:
    return container(node_id, "WhileLoop", {}, {"Body": body}, None)


def output(node_id: str, port: str, source: tuple[str, str]) -> Step:
    return Step(node(node_id, "WorkflowOutput", {}), carried={port: source})


def edge(source: str, target_id: str, mappings: dict) -> dict:
    return {"id": f"{source}->{target_id}", "sourceNodeId": source, "targetNodeId": target_id, "mappings": mappings}


def canvas(*steps: Step) -> dict:
    nodes = [node(START_NODE_ID, "WorkflowInput", {}, x=160, y=160)]
    edges = []
    for index, step in enumerate(steps):
        before = nodes[-1]["id"]
        step_id = step.node["id"]
        incoming = {before: dict(step.mappings)}
        for name, (source, port) in step.carried.items():
            incoming.setdefault(source, {})[name] = {"type": "direct", "sourceOutputName": port}
        edges += [edge(source, step_id, mappings) for source, mappings in incoming.items()]
        nodes.append({**step.node, "position": {"x": 400 + 240 * index, "y": 160}})
    return {"nodes": nodes, "edges": edges}


def graph(*steps: Step) -> str:
    return json.dumps(canvas(*steps), separators=(",", ":"), ensure_ascii=False)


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


def inp(name, label, selector, *, description=None, default=None) -> dict:
    d: dict = {"name": name, "label": label, "required": True, "selector": selector}
    if default is not None:
        d["default"] = default
    if description is not None:
        d["description"] = description
    return d


RESTART = {"mode": "Restart"}
QUEUED = {"mode": "Queued", "maxConcurrentRuns": 1, "maxQueuedRuns": 20}


def on_off_target(device_input: str, label: str, description: str) -> list[dict]:
    return [
        inp(device_input, label, device(), description=description),
        inp(f"{device_input}Power", f"{label}: on/off control", capability(device_input),
            description="The property that switches it on and off. On a switch or outlet, pick the gang or socket."),
    ]


def switch(node_id: str, device_input: str, on: bool) -> Step:
    return set_property(node_id, BOOLEAN, device_input, value_of(f"{device_input}Power"), on)


def minutes(minimum, maximum) -> dict:
    return number(minimum, maximum, 0.5, "min")


IMPORTANT_INPUT = inp("important", "Send as a warning", {"type": "boolean"}, default=False,
                      description="On sends the notification with the level warning, off with the level info.")
IMPORTANT_LEVEL = expr(f'{value_of("important")} ? "warning" : "info"')

MOTION_INPUTS = [
    inp("motion", "Motion sensor", device(capability="sensor.motionDetected", device_type="Sensor"),
        description="The sensor that sees the motion. Bind the trigger to the same sensor."),
    *on_off_target("light", "Light", "The lamp to switch, or the wall switch or outlet that powers it."),
    inp("offDelay", "Keep on after the last motion", minutes(0.5, 240), default=2,
        description="How long the light stays on after the sensor stops seeing motion."),
    inp("maxOn", "Longest wait for the motion to stop", number(0.5, 24, 0.5, "h"), default=4,
        description="After this time and the delay the light goes off even if the sensor never reports that the "
                    "motion stopped."),
]


def light_until_motion_stops() -> list[Step]:
    return [
        switch("light_on", "light", True),
        wait_for_property("motion_stopped", BOOLEAN, "motion", "sensor.motionDetected", "!${value}",
                          hours_as_seconds("maxOn")),
        wait_for_duration("off_delay", minutes_as_ms("offDelay")),
        switch("light_off", "light", False),
    ]


BUTTON = previous("button", "Result")


def comfort_time(member: str) -> str:
    return f'jsonPath(parseJson({previous("comfort_time", "Text")}), "$.{member}", "String")'


def pressed(button_input: str) -> str:
    return f"{BUTTON} == {value_of(button_input)}"


def remote_dimmer(suffix: str, brightness: Callable[[str], str]) -> dict:
    return canvas(
        get_property(f"level_{suffix}", NUMBER, "light", "light.brightness"),
        set_property(f"set_{suffix}", NUMBER, "light", "light.brightness",
                     expr(brightness(previous(f"level_{suffix}")))),
    )


EVENT = 'jsonPath(${trigger.eventType}, "$", "String?")'


def event_is(event_type: str) -> str:
    return f'({EVENT} ?? "") == "{event_type}"'


def turn(node_id: str, dial_input: str, step_input: str, adjust: Callable[[str], Step]) -> Step:
    condition = (f'{event_is("dial.rotated")} && {previous("light_now")} && '
                 f'{previous("channel", "Result")} == {value_of(dial_input)}')
    delta = expr(f'({parameter("Steps")} ?? 0) * {value_of(step_input)}')
    return if_else(node_id, condition, canvas(adjust(delta)), carried={"Steps": ("steps", "Result")})


def wheel_position(name: str, label: str, default: int) -> dict:
    return inp(name, label, number(1, 100, 1), default=default,
               description="The number Reeve shows when the wheel is turned in this position; the first is 1.")


CLIMATE_OFF = '"system_off"'

BLUEPRINTS = [
    {
        "id": "close-cover",
        "name": "Set cover position",
        "version": "1.1.0",
        "description": "Move a cover or blind to a position; without a change it closes. Trigger: Sun (sunset to "
                       "close, sunrise to open) or Cron. Install it twice to open and close.",
        "tags": ["covers"],
        "inputs": [
            inp("cover", "Cover", device(capability="cover.position", device_type="Cover"),
                description="The cover or blind to move."),
            inp("position", "Position", number(0, 100, 1, "%"), default=0,
                description="0 is closed, 100 is fully open."),
        ],
        "definition": graph(set_property("set_position", NUMBER, "cover", "cover.position", value_of("position"))),
    },
    {
        "id": "turn-light-on",
        "name": "Turn a light on",
        "version": "1.1.0",
        "description": "Turn a light on and, if you want, off again after a set time. Trigger: any, for example "
                       "StateChange of sensor.contactOpen to true on a door sensor, or Sun at sunset. For motion, "
                       "use the blueprint Motion light.",
        "tags": ["lighting"],
        "run_policy": RESTART,
        "inputs": [
            inp("light", "Light", device(capability="light.isOn", device_type="Light"),
                description="The light to switch on."),
            inp("minutes", "Turn off again after", minutes(0, 1440), default=0,
                description="0 leaves the light on."),
        ],
        "definition": graph(
            set_property("light_on", BOOLEAN, "light", "light.isOn", True),
            if_else("is_timed", f'{value_of("minutes")} > 0', canvas(
                wait_for_duration("on_time", minutes_as_ms("minutes")),
                set_property("light_off", BOOLEAN, "light", "light.isOn", False),
            )),
        ),
    },
    {
        "id": "motion-light",
        "name": "Motion light",
        "version": "1.0.0",
        "description": "Turn a light on when motion is detected and off once there has been no motion for a while. "
                       "Trigger: StateChange of sensor.motionDetected to true on the motion sensor.",
        "tags": ["lighting"],
        "run_policy": RESTART,
        "inputs": MOTION_INPUTS,
        "definition": graph(*light_until_motion_stops()),
    },
    {
        "id": "motion-light-when-dark",
        "name": "Motion light when it is dark",
        "version": "1.0.0",
        "description": "Turn a light on when motion is detected and it is dark, and off once there has been no motion "
                       "for a while. A light that is already on is kept on and then turned off as well. Trigger: "
                       "StateChange of sensor.motionDetected to true on the motion sensor.",
        "tags": ["lighting"],
        "run_policy": RESTART,
        "inputs": [
            *MOTION_INPUTS,
            inp("lightLevel", "Light level sensor", device(capability="sensor.illuminance", device_type="Sensor"),
                description="Often the motion sensor itself."),
            inp("darkBelow", "Dark below", number(0, 10000, 1, "lx"), default=50,
                description="The light turns on only while the light level is below this value."),
        ],
        "definition": graph(
            get_property("light_now", BOOLEAN, "light", value_of("lightPower")),
            get_property("level_now", NUMBER, "lightLevel", "sensor.illuminance"),
            if_else("is_needed", f'{previous("light_now")} || {previous("level_now")} < {value_of("darkBelow")}',
                    canvas(*light_until_motion_stops())),
        ),
    },
    {
        "id": "turn-off-after",
        "name": "Turn off after a time",
        "version": "1.0.0",
        "description": "Turn a light, fan, switch or outlet off a set time after it was turned on. Trigger: "
                       "StateChange of the same on/off property to true on the same device, for example light.isOn.",
        "tags": ["general", "lighting"],
        "run_policy": RESTART,
        "inputs": [
            *on_off_target("device", "Device", "The device to turn off."),
            inp("minutes", "Turn off after", minutes(0.5, 1440), default=30,
                description="Counted from the moment the device was turned on. Turning it on again starts the time "
                            "anew."),
        ],
        "definition": graph(
            wait_for_duration("on_time", minutes_as_ms("minutes")),
            switch("device_off", "device", False),
        ),
    },
    {
        "id": "wake-up-light",
        "name": "Wake-up light",
        "version": "1.0.0",
        "description": "Brighten a light step by step, like a sunrise. Turning the light off stops the brightening. "
                       "Trigger: Cron at the time the light should start, for example 30 6 * * 1-5.",
        "tags": ["lighting"],
        "inputs": [
            inp("light", "Light", device(capability="light.brightness", device_type="Light"),
                description="The dimmable light to brighten."),
            inp("startBrightness", "Brightness at the start", number(1, 100, 1, "%"), default=1),
            inp("endBrightness", "Brightness at the end", number(1, 100, 1, "%"), default=80),
            inp("minutes", "Duration", minutes(0.5, 120), default=20,
                description="The time from the first to the last brightness."),
            inp("steps", "Steps", number(1, 100, 1), default=20,
                description="How many times the brightness changes. More steps look smoother and send more commands."),
        ],
        "definition": graph(
            set_property("start_level", NUMBER, "light", "light.brightness", value_of("startBrightness")),
            set_property("light_on", BOOLEAN, "light", "light.isOn", True),
            for_loop("ramp", value_of("steps"), canvas(
                expression("next_level", NUMBER, expr(
                    f'round({value_of("startBrightness")} + '
                    f'({value_of("endBrightness")} - {value_of("startBrightness")}) * '
                    f'(({parameter("Index")} ?? 0) + 1) / {value_of("steps")})')),
                wait_for_duration("pause", expr(f'round({value_of("minutes")} * 60000 / {value_of("steps")})')),
                get_property("still_on", BOOLEAN, "light", "light.isOn"),
                if_else("keep_going", previous("still_on"), canvas(
                    set_property("set_level", NUMBER, "light", "light.brightness",
                                 expr(f'{parameter("Level")} ?? {value_of("endBrightness")}')),
                ), carried={"Level": ("next_level", "Result")}),
            )),
        ),
    },
    {
        "id": "remote-light-control",
        "name": "Remote light control",
        "version": "1.0.0",
        "description": "Use three buttons of a remote to toggle, brighten and dim a light. Brighter and dimmer do "
                       "nothing while the light is off. Trigger: DeviceEvent of the remote with the event type "
                       "button.singleClick, for any button.",
        "tags": ["lighting"],
        "run_policy": QUEUED,
        "inputs": [
            inp("light", "Light", device(capability="light.brightness", device_type="Light"),
                description="The dimmable light to control."),
            inp("toggleButton", "Button for on and off", number(1, 100, 1), default=1,
                description="The number Reeve shows when the button is pressed; the first is 1."),
            inp("brighterButton", "Button for brighter", number(1, 100, 1), default=2,
                description="The number Reeve shows when the button is pressed; the first is 1."),
            inp("dimmerButton", "Button for dimmer", number(1, 100, 1), default=3,
                description="The number Reeve shows when the button is pressed; the first is 1."),
            inp("step", "Brightness step", number(1, 100, 1, "%"), default=20,
                description="How much one press changes the brightness."),
            inp("minBrightness", "Lowest brightness", number(1, 100, 1, "%"), default=5,
                description="The dimmer button never goes below this value."),
        ],
        "definition": graph(
            expression("button", NUMBER, expr('(jsonPath(${trigger.buttonIndex}, "$", "Number?") ?? -1) + 1')),
            get_property("light_now", BOOLEAN, "light", "light.isOn"),
            if_else("is_toggle", pressed("toggleButton"), canvas(
                set_property("toggle", BOOLEAN, "light", "light.isOn", expr(f'!({parameter("IsOn")} ?? false)')),
            ), carried={"IsOn": ("light_now", "Value")}),
            if_else("is_brighter", f'{pressed("brighterButton")} && {previous("light_now")}',
                    remote_dimmer("up", lambda level: f'min(100, {level} + {value_of("step")})')),
            if_else("is_dimmer", f'{pressed("dimmerButton")} && {previous("light_now")}',
                    remote_dimmer("down", lambda level: f'max({value_of("minBrightness")}, {level} - {value_of("step")})')),
        ),
    },
    {
        "id": "dial-light-control",
        "name": "Dial light control",
        "version": "1.0.0",
        "description": "Control a light with a remote that has a wheel with three positions. Turning changes the "
                       "brightness, the white temperature or the colour, by position, and does nothing while the light "
                       "is off. Two clicks in any position switch the light on or off, three clicks set it to the "
                       "default white and brightness. The light needs a white temperature; on a light without colour "
                       "the colour position does nothing. Needs Reeve 1.8.0. Trigger: DeviceEvent of the remote, with "
                       "no event type and no button.",
        "tags": ["lighting"],
        "run_policy": QUEUED,
        "min_platform": MIN_PLATFORM_WITH_ADJUST_BLOCKS,
        "inputs": [
            inp("light", "Light", device(capability="light.colorTemperature", device_type="Light"),
                description="The light to control. It needs a white temperature."),
            wheel_position("brightnessDial", "Wheel position for brightness", 2),
            wheel_position("temperatureDial", "Wheel position for white temperature", 5),
            wheel_position("colourDial", "Wheel position for colour", 8),
            inp("brightnessStep", "Brightness per step", number(1, 25, 1, "%"), default=5,
                description="Turning clockwise makes the light brighter."),
            inp("temperatureStep", "White temperature per step", number(10, 1000, 10, "K"), default=100,
                description="Turning clockwise makes the white colder."),
            inp("hueStep", "Colour per step", number(1, 90, 1, "°"), default=10,
                description="Degrees around the colour wheel."),
            inp("minBrightness", "Lowest brightness", number(1, 100, 1, "%"), default=5,
                description="Turning down never goes below this value."),
            inp("defaultBrightness", "Default brightness", number(1, 100, 1, "%"), default=50,
                description="Set by three clicks."),
            inp("defaultWhite", "Default white temperature", number(1500, 10000, 100, "K"), default=2700,
                description="Set by three clicks, and where turning the white temperature starts while the light "
                            "shows a colour. Choose a value the light supports."),
        ],
        "definition": graph(
            expression("channel", NUMBER, expr('(jsonPath(${trigger.buttonIndex}, "$", "Number?") ?? -1) + 1')),
            expression("steps", NUMBER, expr('jsonPath(${trigger.steps}, "$", "Number?") ?? 0')),
            get_property("light_now", BOOLEAN, "light", "light.isOn"),
            turn("is_brightness", "brightnessDial", "brightnessStep", lambda delta: adjust_property(
                "brightness", "light", "light.brightness", delta, Minimum=value_of("minBrightness"))),
            turn("is_temperature", "temperatureDial", "temperatureStep", lambda delta: adjust_property(
                "temperature", "light", "light.colorTemperature", delta, InitialValue=value_of("defaultWhite"))),
            turn("is_colour", "colourDial", "hueStep", lambda delta: adjust_hue("hue", "light", delta)),
            if_else("is_toggle", event_is("button.doubleClick"), canvas(
                set_property("toggle", BOOLEAN, "light", "light.isOn", expr(f'!({parameter("IsOn")} ?? false)')),
            ), carried={"IsOn": ("light_now", "Value")}),
            if_else("is_default", event_is("button.tripleClick"), canvas(
                set_property("default_on", BOOLEAN, "light", "light.isOn", True),
                set_property("default_white", NUMBER, "light", "light.colorTemperature", value_of("defaultWhite")),
                set_property("default_level", NUMBER, "light", "light.brightness", value_of("defaultBrightness")),
            )),
        ),
    },
    {
        "id": "humidity-fan",
        "name": "Fan by humidity",
        "version": "1.0.0",
        "description": "Turn a fan on when the air gets humid and off once it is dry again. Trigger: StateChange of "
                       "sensor.humidity on the humidity sensor, operator gt, with the same value as Humid above.",
        "tags": ["climate"],
        "inputs": [
            inp("humidity", "Humidity sensor", device(capability="sensor.humidity", device_type="Sensor"),
                description="Bind the trigger to the same sensor."),
            *on_off_target("fan", "Fan", "The fan, or the switch or outlet that powers it."),
            inp("humidAbove", "Humid above", number(1, 100, 1, "%"), default=65,
                description="Use the same value in the trigger."),
            inp("margin", "Margin", number(0, 50, 1, "%"), default=5,
                description="The fan turns off when the humidity falls this far below the value above."),
            inp("maxRun", "Longest run", number(0.5, 24, 0.5, "h"), default=2,
                description="The fan turns off after this time even if the air is still humid."),
        ],
        "definition": graph(
            switch("fan_on", "fan", True),
            wait_for_property("is_dry", NUMBER, "humidity", "sensor.humidity",
                              f'${{value}} <= {value_of("humidAbove")} - {value_of("margin")}',
                              hours_as_seconds("maxRun")),
            switch("fan_off", "fan", False),
        ),
    },
    {
        "id": "climate-off-while-open",
        "name": "Climate off while a window is open",
        "version": "1.0.0",
        "description": "Switch a thermostat or air conditioner off when a window stays open and restore its mode after "
                       "the window has been closed for a while. Trigger: StateChange of sensor.contactOpen to true on "
                       "the window sensor.",
        "tags": ["climate"],
        "inputs": [
            inp("window", "Window or door sensor", device(capability="sensor.contactOpen", device_type="Sensor"),
                description="Bind the trigger to the same sensor."),
            inp("climate", "Thermostat or air conditioner", device(capability="climate.mode", device_type="Climate"),
                description="The device to switch off."),
            inp("openDelay", "Open for", minutes(0.5, 60), default=1,
                description="A window that is closed again within this time changes nothing."),
            inp("closeDelay", "Closed for", minutes(0.5, 60), default=1,
                description="How long the window has to stay closed before the previous mode returns."),
            inp("maxOpen", "Longest wait for the window", number(1, 168, 1, "h"), default=24,
                description="If the window stays open longer than this, the device stays off."),
        ],
        "definition": graph(
            wait_for_property("closed_early", BOOLEAN, "window", "sensor.contactOpen", "!${value}",
                              minutes_as_seconds("openDelay")),
            if_else("stayed_open", f'{previous("closed_early", "Outcome")} == "timed_out"', canvas(
                get_property("mode_before", STRING, "climate", "climate.mode"),
                if_else("was_running", f'{previous("mode_before")} != {CLIMATE_OFF}', canvas(
                    set_property("climate_off", STRING, "climate", "climate.mode", "system_off"),
                    while_loop("until_closed", canvas(
                        wait_for_property("closed", BOOLEAN, "window", "sensor.contactOpen", "!${value}",
                                          hours_as_seconds("maxOpen")),
                        wait_for_property("reopened", BOOLEAN, "window", "sensor.contactOpen", "${value}",
                                          minutes_as_seconds("closeDelay")),
                        expression("is_reopened", BOOLEAN, expr(
                            f'{previous("closed", "Outcome")} == "satisfied" && '
                            f'{previous("reopened", "Outcome")} == "satisfied"')),
                        output("again", "Continue", ("is_reopened", "Result")),
                    )),
                    get_property("window_now", BOOLEAN, "window", "sensor.contactOpen"),
                    get_property("mode_now", STRING, "climate", "climate.mode"),
                    if_else("restore", f'!{previous("window_now")} && {previous("mode_now")} == {CLIMATE_OFF}', canvas(
                        set_property("mode_back", STRING, "climate", "climate.mode",
                                     expr(f'{parameter("Mode")} ?? {CLIMATE_OFF}')),
                    ), carried={"Mode": (START_NODE_ID, "Mode")}),
                ), carried={"Mode": ("mode_before", "Value")}),
            )),
        ),
    },
    {
        "id": "heating-schedule",
        "name": "Heating: comfort and eco",
        "version": "1.0.0",
        "description": "Set a thermostat to the comfort temperature during a part of the day and to the eco "
                       "temperature otherwise or while a window is open. Triggers: Cron at the start and at the end of "
                       "the comfort time, and StateChange of sensor.contactOpen to true and to false on the window "
                       "sensor.",
        "tags": ["climate"],
        "run_policy": QUEUED,
        "inputs": [
            inp("thermostat", "Thermostat", device(capability="climate.targetTemperature", device_type="Climate"),
                description="The thermostat to control."),
            inp("window", "Window sensor", device(capability="sensor.contactOpen", device_type="Sensor"),
                description="Bind the two state triggers to the same sensor."),
            inp("comfortTime", "Comfort time", {"type": "time_range"}, default={"start": "06:00", "end": "22:00"},
                description="In the time zone of the home, within one day. Use the same times in the Cron triggers."),
            inp("comfort", "Comfort temperature", number(5, 30, 0.5, "°C"), default=21),
            inp("eco", "Eco temperature", number(5, 30, 0.5, "°C"), default=17),
        ],
        "definition": graph(
            Step(node("comfort_time", "JsonToText", {}, type_arguments={"T": TEXT_MAP}),
                 {"Value": literal(value_of("comfortTime"))}),
            expression("time_now", STRING, expr(
                '(${now.localhour} < 10 ? "0" : "") + ${now.localhour} + ":" + '
                '(${now.localminute} < 10 ? "0" : "") + ${now.localminute}')),
            get_property("window_open", BOOLEAN, "window", "sensor.contactOpen"),
            expression("is_comfort", BOOLEAN, expr(
                f'!{previous("window_open")} && '
                f'{previous("time_now", "Result")} >= {comfort_time("start")} && '
                f'{previous("time_now", "Result")} < {comfort_time("end")}')),
            set_property("set_temperature", NUMBER, "thermostat", "climate.targetTemperature", expr(
                f'{previous("is_comfort", "Result")} ? {value_of("comfort")} : {value_of("eco")}')),
        ),
    },
    {
        "id": "appliance-finished",
        "name": "Appliance finished",
        "version": "1.0.0",
        "description": "Send a notification when a washing machine, dryer or dishwasher has finished, judged by its "
                       "power. Trigger: StateChange of the same power reading, operator lt, with the same value as "
                       "Idle below.",
        "tags": ["notifications", "energy"],
        "inputs": [
            inp("meter", "Meter", device(), description="The outlet or meter that measures the appliance."),
            inp("power", "Meter: power reading", capability("meter"),
                description="The property that holds the power in watts. Bind the trigger to the same property."),
            inp("idleBelow", "Idle below", number(0.5, 5000, 0.5, "W"), default=5,
                description="Use the same value in the trigger."),
            inp("minutes", "Idle for", minutes(0.5, 120), default=3,
                description="Longer than the longest pause in a programme."),
            IMPORTANT_INPUT,
        ],
        "definition": graph(
            wait_for_property("runs_again", NUMBER, "meter", value_of("power"),
                              f'${{value}} >= {value_of("idleBelow")}', minutes_as_seconds("minutes")),
            if_else("stayed_idle", f'{previous("runs_again", "Outcome")} == "timed_out"', canvas(
                send_notification("notify", "Appliance finished",
                                  f'The power has been below {value_of("idleBelow")} W for {value_of("minutes")} min.',
                                  IMPORTANT_LEVEL),
            )),
        ),
    },
    {
        "id": "left-open-alert",
        "name": "Door or window left open",
        "version": "1.0.0",
        "description": "Send a notification when a door or window stays open too long. Trigger: StateChange of "
                       "sensor.contactOpen to true on the sensor.",
        "tags": ["notifications", "security"],
        "inputs": [
            inp("contact", "Door or window sensor", device(capability="sensor.contactOpen", device_type="Sensor"),
                description="Bind the trigger to the same sensor."),
            inp("minutes", "Open for", minutes(0.5, 1440), default=10,
                description="Closing the door or window within this time sends nothing."),
            IMPORTANT_INPUT,
        ],
        "definition": graph(
            wait_for_property("closed", BOOLEAN, "contact", "sensor.contactOpen", "!${value}",
                              minutes_as_seconds("minutes")),
            if_else("stayed_open", f'{previous("closed", "Outcome")} == "timed_out"', canvas(
                send_notification("notify", "Left open",
                                  f'A door or window has been open for {value_of("minutes")} min.', IMPORTANT_LEVEL),
            )),
        ),
    },
    {
        "id": "notify-state",
        "name": "Notify about a state",
        "version": "1.0.0",
        "description": "Send a notification that says whether a property of a device is on or off, for example a leak, "
                       "a lock's low battery or a light. Trigger: StateChange of the same property on the same device, "
                       "to true, to false, or one trigger for each.",
        "tags": ["notifications"],
        "run_policy": QUEUED,
        "inputs": [
            inp("device", "Device", device(), description="Bind the trigger to the same device."),
            inp("property", "On/off property", capability("device"),
                description="Bind the trigger to the same property."),
            IMPORTANT_INPUT,
        ],
        "definition": graph(
            get_property("state", BOOLEAN, "device", value_of("property")),
            send_notification("notify", "Device state",
                              expr(f'"{value_of("property")} is now " + ({previous("state")} ? "on" : "off")'),
                              IMPORTANT_LEVEL),
        ),
    },
    {
        "id": "notify-reading",
        "name": "Notify about a reading",
        "version": "1.0.0",
        "description": "Send a notification with the current value of a reading, for example a low battery, a high CO2 "
                       "level or frost. Trigger: StateChange of the same reading on the same device with a limit, for "
                       "example sensor.batteryLevel, operator lt, value 20.",
        "tags": ["notifications"],
        "run_policy": QUEUED,
        "inputs": [
            inp("device", "Device", device(), description="Bind the trigger to the same device."),
            inp("reading", "Reading", capability("device"), description="Bind the trigger to the same reading."),
            IMPORTANT_INPUT,
        ],
        "definition": graph(
            get_property("reading", NUMBER, "device", value_of("reading")),
            send_notification("notify", "Device reading",
                              expr(f'"{value_of("reading")} is now " + round({previous("reading")} * 10) / 10'),
                              IMPORTANT_LEVEL),
        ),
    },
    {
        "id": "camera-detection-photo",
        "name": "Photo of a camera detection",
        "version": "1.0.0",
        "description": "Send a notification with the photo or clip of what a camera detected. Trigger: "
                       "CameraObjectDetected on the camera, with its minimum interval set. The trigger CameraMotion "
                       "carries no photo.",
        "tags": ["notifications", "security"],
        "run_policy": QUEUED,
        "inputs": [
            inp("camera", "Camera", device(device_type="Camera"), description="Bind the trigger to the same camera."),
            inp("clip", "Send a clip", {"type": "boolean"}, default=False,
                description="On sends the clip of the detection, off the photo."),
            IMPORTANT_INPUT,
        ],
        "definition": graph(
            Step(node("notify", "SendCameraNotification", {
                "Title": "Camera detection",
                "Message": expr('"Detected: " + (jsonPath(${trigger.objectClass}, "$", "String?") ?? "unknown")'),
                "Level": IMPORTANT_LEVEL,
                "EventId": expr('jsonPath(${trigger.eventId}, "$", "String")'),
                "Media": expr(f'{value_of("clip")} ? "clip" : "snapshot"'),
            }), {"Device": literal(value_of("camera"))}),
        ),
    },
    {
        "id": "set-light-brightness",
        "name": "Set light brightness",
        "version": "1.0.1",
        "description": "Set a light to a chosen brightness percentage. Trigger: any, for example Cron or Sun.",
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
        "version": "1.0.1",
        "description": "Switch a wall switch gang on or off. Trigger: any, for example Cron or Sun.",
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
        "version": "1.0.1",
        "description": "Switch an outlet or smart plug socket on or off. Trigger: any, for example Cron or Sun.",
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
        "version": "1.0.1",
        "description": "Switch a fan on or off. Trigger: any, for example Cron or StateChange of a sensor.",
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
        "version": "1.0.1",
        "description": "Set a thermostat to a target temperature. Trigger: any, for example Cron.",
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
        **bp.get("run_policy", {}),
        "inputs": bp["inputs"],
    }
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def min_platform(bp: dict) -> str:
    if "min_platform" in bp:
        return bp["min_platform"]
    return MIN_PLATFORM_WITH_DEFAULTS if any("default" in i for i in bp["inputs"]) else MIN_PLATFORM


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
            "minPlatformVersion": min_platform(bp),
            "author": AUTHOR,
            "description": bp["description"],
        })

    manifest = {"schemaVersion": 1, "blueprints": entries}
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Generated {len(entries)} blueprint(s) + {MANIFEST_PATH.name}")


if __name__ == "__main__":
    main()
