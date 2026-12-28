"""WD3S8043BB3 controls and observed status layout."""

from .common import DELAY_ENDS, EXTRA_RINSES, PHASES, SERIES_3_SPINS, TEMPERATURES, ModelConfig

# Program names from the WD3S9043BB3 mapping. Every ID was accepted on this model.
PROGRAMS = {
    9: "Eco 40-60",
    7: "Cotton",
    8: "Synthetics",
    42: "Auto",
    41: "Power 49'",
    11: "Quick 15'",
    4: "Refresh",
    5: "Allergy care",
    16: "Baby care",
    10: "Wool",
    20: "Rinse + spin",
    14: "Spin only",
    6: "Drum clean",
    1: "Cotton dry",
    2: "Synthetics dry",
    22: "Wash & dry 60'",
}

DRY_TIMES = {  # 1 to 3 are dryness levels, larger values are minutes
    1: "Iron dry",
    2: "Cupboard dry",
    3: "Extra dry",
    30: "30 min",
    60: "60 min",
    90: "90 min",
    120: "120 min",
    180: "180 min",
    240: "240 min",
    0: "Off",
}

SELECTS = {
    "Selected_program_ID": ("program", PROGRAMS),
    "temperature": ("temperature", TEMPERATURES),
    "Spin_speed_rpm": ("spin", SERIES_3_SPINS),
    "DelayEndTime": ("delay_end", DELAY_ENDS),  # a delayed end instead of a delayed start
    "dry_time": ("dry", DRY_TIMES),
    "ExtraRinseNum": ("extra_rinses", EXTRA_RINSES),  # not extra_rinse: the Extra_Rinse switch has that key
}

# Calibrated on 19/12/2026, firmware S1882.6.03.11.SE.
PROFILE = {
    "Selected_program_ID": {"at": 18, "map": {"25": 41, "26": 42}},
    "temperature": 19,
    "Spin_speed_rpm": 20,
    "DelayEndTime": 23,
    # byte 25 is the mode (0 off, 1 to 3 the levels, 4 timed), byte 24 the planned minutes / 5. With a
    # level the machine corrects byte 24 while it dries (36 to 30 seen), so only the mode counts there.
    # 408 (40 min) is the preset of Refresh and Wash & dry 60'; no recorded value sets it.
    "dry_time": {"sum": [[24, 1], [25, 100]],
                 "map": {"0": 0, **{str(100 * level + i): level for level in (1, 2, 3) for i in range(100)},
                         "406": 30, "408": 40, "412": 60, "418": 90, "424": 120, "436": 180, "448": 240}},
    "ExtraRinseNum": 68,
    "Extra_Rinse": 68,
    "Steam": [22, 128, 128],
    "Prewash": [22, 16, 16],
    "Time_Save": [22, 2, 2],
    "minutes_left": {"word": 28},  # wash and dry runs past 255 minutes
    "cycle_energy": {"sum": [[63, 1], [64, 0.01]]},  # 63 went 0 to 1 as 64 wrapped from 99, in two cycles
    "cycle_water": {"sum": [[65, 1], [66, 0.01]]},
    # 0x20 is idle with a program set, 0x40 running. The low nibble is the program step (PHASES); at
    # rest it holds the step the program will begin with.
    "machine_status": {"at": 16, "map": {**{str(0x20 | i): "ready" for i in range(16)},
                                         **{str(0x40 | i): "running" for i in range(16)},
                                         "3": "stopped"}},
    "phase": {"at": 16, "map": {**{str(i): "idle" for i in range(0x40)},
                                **{str(0x40 | step): name for step, name in PHASES.items()}}},
}

CONFIG = ModelConfig(
    name="WD3S8043BB3", selects=SELECTS, profile=PROFILE,
    pinned=("dry_time", "Time_Save", "minutes_left", "machine_status"),
    drying_setup_program=7,  # Cotton can wash and then dry.
)
