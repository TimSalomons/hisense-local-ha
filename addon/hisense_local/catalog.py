"""Shared property metadata and the registry of built-in machine configurations."""

from .models import wd3s8043bb3, wf3s8043bw3, wf5i1045bwq
from .models.common import BUTTONS, SWITCH_NAMES, ModelConfig

MODELS = {config.name: config for config in (wf5i1045bwq.CONFIG, wd3s8043bb3.CONFIG, wf3s8043bw3.CONFIG)}
# An unspecified model uses the default controls and discovers its readings through calibration.
FALLBACK = ModelConfig(name=wf5i1045bwq.CONFIG.name, selects=wf5i1045bwq.CONFIG.selects)

# Existing catalog lookups refer to the same data as the registry.
PROGRAMS = wf5i1045bwq.PROGRAMS
SELECTS = FALLBACK.selects
QUICK_PROGRAM = FALLBACK.quick_program
DEFAULT_PROGRAM = FALLBACK.default_program
PROFILES = {name: config.profile for name, config in MODELS.items()}
MODEL_SELECTS = {name: config.selects for name, config in MODELS.items() if config.selects is not SELECTS}
MODEL_BUTTONS = {name: config.buttons for name, config in MODELS.items() if config.buttons is not BUTTONS}
MODEL_SWITCHES = {name: config.switches for name, config in MODELS.items() if config.switches is not None}
PINNED = {name: config.pinned for name, config in MODELS.items() if config.pinned}


def config_for(model):
    return MODELS.get(model, FALLBACK)


def selects_for(model):
    return config_for(model).selects


def buttons_for(model):
    return config_for(model).buttons


def cycle_steps(model):
    config = config_for(model)
    return [("Selected_program_ID", config.quick_program),
            *(config.buttons[action] for action in ("start", "pause", "resume", "stop"))]


PROPERTY_ICONS = {
    "Prewash": "mdi:washing-machine",
    "Steam": "mdi:heat-wave",
    "Time_Save": "mdi:clock-fast",
    "mute": "mdi:volume-off",
    "DelayEndTime": "mdi:timer-pause-outline",
    "ExtraRinseNum": "mdi:water-plus-outline",
    "Selected_program_ID": "mdi:tune",
    "Spin_speed_rpm": "mdi:autorenew",
    "temperature": "mdi:thermometer",
    "Door_status": "mdi:lock",
}

BUTTON_ICONS = {
    "start": "mdi:play",
    "pause": "mdi:pause",
    "resume": "mdi:play-pause",
    "stop": "mdi:stop",
}

# Recorded but not exposed in v1: dose amounts, water level, soil level, spin_time.
NOT_EXPOSED = {"Dose_Detergent_amount", "Dose_Softener_amount", "WaterLevel", "Soil_Lever", "spin_time"}

ENTITY_NAMES = {
    "program": "Program",
    "temperature": "Temperature",
    "spin": "Spin",
    "delay": "Delay start",
    "delay_end": "Delay end",
    "dry": "Drying",
    "extra_rinses": "Extra rinses",
    "start": "Start",
    "pause": "Pause",
    "resume": "Resume",
    "stop": "Stop",
    "last_result": "Last command",
    "frames": "Recorded frames",
    "session": "Session",
    "mode": "Mode",
    "cycle_done": "Cycle done",
    "last_cycle": "Last cycle",
    "cycles_since_drum_clean": "Cycles since drum clean",
    "drum_clean_due": "Drum clean due",
}

# Sensors read from the status block. Offsets are filled by calibration
# (selfcheck --calibrate writes /data/status_offsets.json); none is assumed here.
SENSOR_NAMES = {  # field -> (name, unit)
    "minutes_left": ("Time left", "min"),
    "machine_status": ("State", None),
    "phase": ("Phase", None),
    "door": ("Door", None),
    "error_code": ("Error code", None),
    "cycle_energy": ("Cycle energy", "kWh"),
    "cycle_water": ("Cycle water", "L"),
    "mute": ("Mute", None),
}
BINARY_SENSORS = {
    "remote_control": {"name": "Remote control"},
    # Home Assistant's lock class reports unlocked as on.
    "Door_status": {"name": "Door lock", "dev_cla": "lock", "pl_on": "0", "pl_off": "1"},
}

SENSOR_CLASSES = {  # field -> (device class, state class); both start again at 0 with each cycle
    "cycle_energy": ("energy", "total_increasing"),
    "cycle_water": ("water", "total_increasing"),
}
STATUS_OFFSETS = {}
# Read from the profile even after a calibration, which never looks for them.
UNCALIBRATED = ("cycle_energy", "cycle_water", "phase")

# Known durations (minutes) used by calibration to find the minutes-left byte.
KNOWN_DURATIONS = {9: 239, 11: 15, 14: 12, 4: 19, 10: 55}

# Calibration steps: settings only, nothing that starts the drum.
CALIBRATION_PROPS = ["Selected_program_ID", "temperature", "Spin_speed_rpm", "DelayStartTime",
                     "Child_lock", "DownLight"] + [p for p in SWITCH_NAMES if p not in ("Child_lock", "DownLight")]
