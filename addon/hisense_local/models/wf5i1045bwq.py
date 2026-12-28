"""WF5I1045BWQ controls and observed status layout."""

from .common import DELAYS, SPINS, TEMPERATURES, ModelConfig

PROGRAMS = {  # Selected_program_ID, the 18 positions of the dial
    9: "Eco 40-60",
    7: "Cotton",
    8: "Synthetics",
    42: "Auto",
    57: "Full load",
    52: "Power 30'",
    11: "Quick 15'",
    4: "Refresh",
    16: "Baby care",
    15: "Allergy care",
    56: "Pet hair",
    44: "Bedding",
    19: "Duvet",
    10: "Wool",
    18: "Sportswear",
    20: "Rinse + spin",
    6: "Drum clean",
    14: "Spin only",
}

SELECTS = {  # property -> (entity key, value names)
    "Selected_program_ID": ("program", PROGRAMS),
    "temperature": ("temperature", TEMPERATURES),
    "Spin_speed_rpm": ("spin", SPINS),
    "DelayStartTime": ("delay", DELAYS),
}

PROFILE = {
    "Selected_program_ID": {"at": 18, "map": {"26": 42, "27": 44, "33": 52, "37": 56, "38": 57}},
    "temperature": 19,
    "Spin_speed_rpm": 20,
    "Child_lock": [22, 8, 8],
    "Prewash": [22, 16, 16],
    "AntiCrease": [22, 64, 64],
    "DownLight": [69, 8, 8],
    "minutes_left": 29,
    # byte 64 starts again at 0 after 0.99 kWh; the whole kWh are in byte 63 on the WD3S8043BB3 (#1)
    "cycle_energy": {"sum": [[63, 1], [64, 0.01]], "needs": 64},
    "cycle_water": {"sum": [[65, 1], [66, 0.01]]},
    # the ready value depends on the program selected. All 18 programs selected in turn on 09/12/2026:
    # 71 Refresh, 111 Rinse + spin, 119 Baby care, 127 the other 15. Calibration only selects a few.
    "machine_status": {"at": 92, "map": {"127": "ready", "71": "ready", "111": "ready", "119": "ready", "64": "running", "74": "stopped"}},
}

CONFIG = ModelConfig(name="WF5I1045BWQ", selects=SELECTS, profile=PROFILE)
