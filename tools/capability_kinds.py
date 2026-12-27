BOOLEAN = "Boolean"
NUMBER = "Number"
STRING = "String"
TOKEN_SET = "Collection<String>"
TEXT_MAP = "Map<String,String>"

PROPERTY_ARGUMENTS = (BOOLEAN, NUMBER, STRING, TOKEN_SET)

KEY_TERMS = {
    "light.isOn": BOOLEAN,
    "light.brightness": NUMBER,
    "light.colorTemperature": NUMBER,
    "cover.position": NUMBER,
    "climate.mode": STRING,
    "climate.targetTemperature": NUMBER,
    "fan.isOn": BOOLEAN,
    "sensor.contactOpen": BOOLEAN,
    "sensor.humidity": NUMBER,
    "sensor.illuminance": NUMBER,
    "sensor.motionDetected": BOOLEAN,
}

ENUM_TOKENS = {
    "climate.mode": ("system_off", "heat", "cool", "auto", "dry", "fan_only"),
}

IMPLIED_BY_FILTER = {
    "light.colorTemperature": ("light.brightness",),
}

ALWAYS_REPORTED = {
    "Light": ("light.isOn",),
}
