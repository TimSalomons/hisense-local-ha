"""Value tables and configuration fields shared by the built-in models."""

from dataclasses import dataclass, field

# temperature=1 is accepted by the washer but changes nothing.
TEMPERATURES = {
    0: "Cold",
    2: "20 °C",
    3: "30 °C",
    4: "40 °C",
    6: "60 °C",
    9: "90 °C",
}

SPINS = {v: f"{v * 100} rpm" for v in range(4, 15, 2)}
SPINS[0] = "No spin"
SERIES_3_SPINS = {v: SPINS[v] for v in (6, 8, 10, 12, 14, 0)}

DELAYS = {h: f"{h} h" for h in range(1, 25)}
DELAYS[0] = "None"
# Home Assistant reads a select option called None as no value.
DELAY_ENDS = {**DELAYS, 0: "Off"}
EXTRA_RINSES = {1: "+1", 2: "+2", 3: "+3", 0: "Off"}

BUTTONS = {  # entity key -> (property, value)
    "start": ("Actions", 2),
    "pause": ("Remote_hold", 1),
    "resume": ("Remote_hold", 0),
    "stop": ("Actions", 1),
}

SWITCH_NAMES = {  # any other property recorded with both 0 and 1 becomes a switch
    "ColdWash": "Cold wash",
    "Extra_Rinse": "Extra rinse",
    "EcoMode": "Eco mode",
    "Steam": "Steam",
    "Prewash": "Prewash",
    "IntensiveWash": "Intensive wash",
    "AntiCrease": "Anti-crease",
    "Gentle_Dry": "Gentle dry",
    "QuickerMode": "Quicker",
    "Quiet_model": "Quiet",
    "Half_Load": "Half load",
    "Stain_removal": "Stain removal",
    "Time_Save": "Time save",
    "DoseAid": "Dose aid",
    "UV_Light": "UV light",
    "Child_lock": "Child lock",
    "DownLight": "Drum light",
}

PHASES = {
    1: "weighing",
    2: "prewash",
    3: "washing",
    4: "rinsing",
    5: "softening",
    6: "anti-crease",
    7: "spinning",
    8: "drying",
    9: "ventilating",
    10: "finished",
    11: "waiting",  # a delayed end is set and the program has not begun
}


@dataclass(frozen=True)
class ModelConfig:
    name: str
    selects: dict[str, tuple[str, dict[int, str]]]
    profile: dict = field(default_factory=dict)
    pinned: tuple[str, ...] = ()
    buttons: dict[str, tuple[str, int]] = field(default_factory=lambda: BUTTONS)
    switches: dict[str, str] | None = None  # None lets recorded binary options be discovered.
    quick_program: int = 11
    default_program: int = 9
    settings_program: int | None = 8  # Widest temperature and spin range on the tested models.
    options_program: int | None = 42
    drying_setup_program: int | None = None
    requires_remote: bool = False
    verify_capture_cycle: bool = False
    capture_switch_values: dict[str, tuple[int, ...]] = field(default_factory=dict)
    retired_status_fields: tuple[str, ...] = ()
