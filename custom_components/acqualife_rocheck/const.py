"""Constants for the Acqualife RO-Check integration."""

from __future__ import annotations

DOMAIN = "acqualife_rocheck"
DEFAULT_NAME = "Acqualife RO-Check"
MANUFACTURER = "Acqualife"

DEFAULT_SCAN_INTERVAL = 300
MIN_SCAN_INTERVAL = 30
REQUEST_TIMEOUT = 10

# Fixed tiered polling intervals (seconds), independent from scan_interval
ALARMS_FALLBACK_INTERVAL = 900  # 15 min (also polled immediately on alarm counter change)
SETTINGS_POLL_INTERVAL = 900  # 15 min (also re-read before every write)
LOGS_POLL_INTERVAL = 3600  # 60 min

ENDPOINT_HOME = "/"
ENDPOINT_SETTINGS = "/settings"
ENDPOINT_ALARMS = "/alarms"
ENDPOINT_LOGS = "/logs"
ENDPOINT_SYNC = "/sync"

# Settings form fields in device order
SETTINGS_CHECKBOX_FIELDS: tuple[str, ...] = (
    "VpermQ",
    "BpermQ",
    "Vfcap",
    "Bf",
    "Vfdays",
    "B15",
    "Ulogo",
)

SETTINGS_SELECT_FIELDS: tuple[str, ...] = (
    "tds",
    "Fcap",
    "Fdays",
    "FR",
    "QSENSOR",
    "LINGUA",
)

SETTINGS_TEXT_FIELDS: tuple[str, ...] = ("TpermQ",)

SETTINGS_ALL_FIELDS: tuple[str, ...] = (
    "tds",
    "VpermQ",
    "BpermQ",
    "TpermQ",
    "Vfcap",
    "Bf",
    "Fcap",
    "Vfdays",
    "Fdays",
    "B15",
    "FR",
    "QSENSOR",
    "Ulogo",
    "LINGUA",
)

# Select value <-> label mappings
TDS_UNIT_OPTIONS: dict[str, str] = {
    "0": "ppm",
    "1": "uS/cm",
}
TDS_UNIT_VALUES: dict[str, str] = {v: k for k, v in TDS_UNIT_OPTIONS.items()}

FCAP_OPTIONS: dict[str, str] = {
    "0": "6200",
    "1": "21000",
    "2": "42000",
    "3": "500000",
    "4": "70000",
}
FCAP_VALUES: dict[str, str] = {v: k for k, v in FCAP_OPTIONS.items()}
FCAP_DISPLAY_ORDER: list[str] = ["6200", "21000", "42000", "70000", "500000"]

FDAYS_OPTIONS: dict[str, str] = {
    "0": "182",
    "1": "365",
}
FDAYS_VALUES: dict[str, str] = {v: k for k, v in FDAYS_OPTIONS.items()}
FDAYS_DISPLAY_ORDER: list[str] = ["182", "365"]

# Nominal flow rate (L/h) mapping from /settings `FR` select codes
FLOW_RATE_OPTIONS: dict[str, float] = {
    "0": 70.0,
    "1": 100.0,
    "2": 130.0,
    "3": 150.0,
    "4": 165.0,
    "5": 200.0,
    "6": 400.0,
    "7": 500.0,
}
DEFAULT_FLOW_RATE_LPH = 130.0
ACTIVE_MACHINE_STATES: tuple[str, ...] = ("attivo",)

SETTINGS_LOCKED_ERROR_MESSAGE = (
    "Impostazioni bloccate: sbloccare prima dal pannello web del depuratore"
)
