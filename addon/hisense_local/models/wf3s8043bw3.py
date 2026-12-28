"""WF3S8043BW3 controls and observed status layout."""

from .common import DELAY_ENDS, EXTRA_RINSES, PHASES, SERIES_3_SPINS, SWITCH_NAMES, TEMPERATURES, ModelConfig

# Program names keyed by command ID.
PROGRAMS = {
    5: "Allergy care",
    6: "Drum clean",
    7: "Cotton",
    8: "Synthetics",
    9: "Eco 40-60",
    10: "Wool",
    11: "Quick 15'",
    14: "Spin only",
    16: "Baby care",
    18: "Sportswear",
    19: "Duvet",
    20: "Rinse + spin",
    24: "Shirts",
    41: "Power 49'",
    42: "Auto",
}

SELECTS = {
    "Selected_program_ID": ("program", PROGRAMS),
    "temperature": ("temperature", TEMPERATURES),
    "Spin_speed_rpm": ("spin", SERIES_3_SPINS),
    "DelayEndTime": ("delay_end", DELAY_ENDS),
    "ExtraRinseNum": ("extra_rinses", EXTRA_RINSES),
}

BUTTONS = {
    "start": ("Actions", 2),
    "pause": ("Actions", 3),
    "resume": ("Actions", 2),
    "stop": ("Actions", 1),  # Power Off cancels the cycle on the tested washer.
}

SWITCHES = {
    "Prewash": SWITCH_NAMES["Prewash"],
    "Steam": SWITCH_NAMES["Steam"],
    "Time_Save": SWITCH_NAMES["Time_Save"],
    "mute": "Mute",
}

PROFILE = {
    "Selected_program_ID": {"at": 18, "map": {"25": 41, "26": 42}},
    "temperature": 19,
    "Spin_speed_rpm": 20,
    "DelayEndTime": 23,
    "ExtraRinseNum": 68,
    # Observed decoded byte 14 change from 1 to 3 when the dial moved to Remote.
    "remote_control": {"at": 14, "map": {str(v): "ON" if v & 0x02 else "OFF" for v in range(255)}},
    # These option bits refer to the decoded status byte.
    "Steam": {"at": 22, "map": {str(v): int(bool(v & 0x80)) for v in range(255)}},
    "Prewash": {"at": 22, "map": {str(v): int(bool(v & 0x10)) for v in range(255)}},
    "Time_Save": {"at": 22, "map": {str(v): int(bool(v & 0x01)) for v in range(255)}},
    "mute": {"at": 22, "map": {str(v): int(bool(v & 0x04)) for v in range(255)}},
    "Door_status": {"at": 26, "map": {str(v): int(bool(v & 0x20)) for v in range(255)}},
    "minutes_left": {"word": 28},
    "cycle_energy": {"sum": [[63, 1], [64, 0.01]]},  # scale still needs verification on the WF3S
    "cycle_water": {"sum": [[65, 1], [66, 0.01]]},
    "machine_status": {"at": 16, "map": {"3": "stopped", "34": "ready", "35": "ready",
                                         "36": "ready", "39": "ready", "43": "ready",
                                         "67": "running", "68": "running", "71": "running",
                                         "74": "done", "99": "paused"}},
    "phase": {"at": 16, "map": {**{str(v): "idle" for v in (3, 34, 35, 36, 39, 43)},
                                "67": PHASES[3], "68": PHASES[4], "71": PHASES[7], "74": PHASES[10]}},
}

CONFIG = ModelConfig(
    name="WF3S8043BW3", selects=SELECTS, profile=PROFILE,
    pinned=("Time_Save", "mute", "minutes_left", "machine_status", "remote_control", "Door_status"),
    buttons=BUTTONS,
    switches=SWITCHES,
    requires_remote=True,
    verify_capture_cycle=True,
    # Capture both mute transitions from either starting state and finish with sound enabled.
    capture_switch_values={"mute": (0, 1, 0)},
    # Older calibration files stored the same bit with the opposite polarity.
    retired_status_fields=("sound_enabled", "Sound_setting"),
)
