"""HTML parsers for Acqualife RO-Check ESP webserver pages."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from bs4 import BeautifulSoup

from .const import (
    ACTIVE_MACHINE_STATES,
    DEFAULT_FLOW_RATE_LPH,
    FLOW_RATE_OPTIONS,
    SETTINGS_ALL_FIELDS,
    SETTINGS_CHECKBOX_FIELDS,
    SETTINGS_SELECT_FIELDS,
    SETTINGS_TEXT_FIELDS,
)

# Regex patterns resilient to malformed ESP HTML and irregular spacing
_RE_BR = re.compile(r"</?br\s*/?>", re.IGNORECASE)
_RE_SERIAL = re.compile(r"Seriale\s*:\s*([^\s<]+)", re.IGNORECASE)
_RE_MODEL = re.compile(r"Modello\s*:\s*([^<\r\n*]+)", re.IGNORECASE)
_RE_CAPACITY = re.compile(r"Capacit[aà]\s*:?\s*(\d+)\s*/\s*(\d+)", re.IGNORECASE)
_RE_DAYS = re.compile(r"Giorni\s*:?\s*(\d+)\s*/\s*(\d+)", re.IGNORECASE)
_RE_TDS = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(ppm|[uµ]S/cm)", re.IGNORECASE
)
_RE_CPU_TIME = re.compile(
    r"TEMPO\s+CPU\s*:\s*(Y\s*:\s*(\d+)\s*M\s*:\s*(\d+)\s*D\s*:\s*(\d+)\s*H\s*:\s*(\d+))",
    re.IGNORECASE,
)
_RE_MOTOR_HOURS = re.compile(
    r"TEMPO\s+MOTORE\s*:\s*H\s*:\s*(\d+)", re.IGNORECASE
)
_RE_MOTOR_STARTS_OVER_2S = re.compile(
    r"PARTENZE\s+MOTORE\s*\+2s\s*:\s*(\d+)", re.IGNORECASE
)
_RE_MOTOR_STARTS_UNDER_2S = re.compile(
    r"PARTENZE\s+MOTORE\s*-2s\s*:\s*(\d+)", re.IGNORECASE
)
_RE_FLOODS = re.compile(r"ALLAGAMENTI\s*:\s*(\d+)", re.IGNORECASE)
_RE_QUALITY_ALARMS = re.compile(
    r"ALLARMI\s+QUALIT[AÀ]\s*:\s*(\d+)", re.IGNORECASE
)
_RE_ALARMS_15M = re.compile(r"ALLARMI\s+15m\s*:\s*(\d+)", re.IGNORECASE)
_RE_INLET_PRESSURE_ALARMS = re.compile(
    r"ALLARMI\s+PRESS\s+INGRESSO\s*:\s*(\d+)", re.IGNORECASE
)
_RE_FILTER_RESETS = re.compile(
    r"NUM\s+RESET\s+FILTRO\s*:\s*(\d+)", re.IGNORECASE
)
_RE_REBOOTS = re.compile(r"RIAV+II\s*:\s*(\d+)", re.IGNORECASE)
_RE_WIFI = re.compile(
    r"SSID\s*:\s*(.*?)\s+Qual\s*:\s*(\d+)\s*/\s*(\d+)", re.IGNORECASE
)
_RE_NET = re.compile(r"(?:^|\n)\s*NET\s+([^\r\n]+)", re.IGNORECASE)
_RE_SW_VERSION = re.compile(
    r"(ESP\s+[^\r\n<]+)", re.IGNORECASE
)


@dataclass(slots=True)
class HomeData:
    """Parsed data from the `/` (Home) page."""

    serial: str | None = None
    model: str | None = None
    sw_version: str | None = None
    machine_state: str | None = None
    water_quality: int | float | None = None
    water_quality_unit: str = "ppm"
    tds_calibration: int | None = None
    filter_capacity: int | None = None
    filter_capacity_max: int | None = None
    filter_days: int | None = None
    filter_days_max: int | None = None
    cpu_time_raw: str | None = None
    cpu_years: int | None = None
    cpu_months: int | None = None
    cpu_days: int | None = None
    cpu_hours: int | None = None
    cpu_total_hours: int | None = None
    motor_hours: int | None = None
    motor_starts_over_2s: int | None = None
    motor_starts_under_2s: int | None = None
    flood_count: int | None = None
    quality_alarms_count: int | None = None
    alarms_15m_count: int | None = None
    inlet_pressure_alarms_count: int | None = None
    filter_resets_count: int | None = None
    reboots_count: int | None = None
    wifi_ssid: str | None = None
    wifi_quality: int | None = None
    wifi_quality_max: int | None = None
    network_status: str | None = None

    @property
    def filter_capacity_pct(self) -> int | float | None:
        """Return remaining filter capacity as a percentage."""
        if self.filter_capacity is None:
            return None
        if not self.filter_capacity_max or self.filter_capacity_max == 100:
            return self.filter_capacity
        return round((self.filter_capacity / self.filter_capacity_max) * 100, 1)


@dataclass(slots=True)
class SettingsResult:
    """Parsed result from the `/settings` page."""

    unlocked: bool
    settings: dict[str, Any] | None = None


@dataclass(slots=True)
class AcqualifeData:
    """Aggregated state polled by the coordinator."""

    home: HomeData
    alarms: list[str] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)
    settings_unlocked: bool = False
    settings: dict[str, Any] | None = None

    @property
    def flood_alarm_active(self) -> bool:
        """Return True if a flood alarm is present in /alarms."""
        return any("allagamento" in alarm.lower() for alarm in self.alarms)


def _normalize_html_breaks(html: str) -> str:
    """Normalize malformed `</br>` tags into `<br/>` before BeautifulSoup parsing."""
    return _RE_BR.sub("<br/>", html)


def _extract_h2_text_lines(html: str) -> list[str]:
    """Extract non-empty lines from the first `<h2>` element."""
    normalized = _normalize_html_breaks(html)
    soup = BeautifulSoup(normalized, "html.parser")
    h2 = soup.find("h2")
    if h2 is None:
        return []
    for br in h2.find_all("br"):
        br.replace_with("\n")
    raw_text = h2.get_text()
    lines: list[str] = []
    for line in raw_text.replace("\r", "\n").split("\n"):
        cleaned = line.strip()
        if cleaned:
            lines.append(cleaned)
    return lines


def _extract_int(pattern: re.Pattern[str], text: str) -> int | None:
    """Extract an integer capture group from text."""
    match = pattern.search(text)
    if match:
        return int(match.group(1))
    return None


def _normalize_tds_unit(unit: str) -> str:
    """Normalize TDS unit string to 'ppm' or 'uS/cm'."""
    lowered = unit.strip().lower()
    if lowered == "ppm":
        return "ppm"
    return "uS/cm"


def parse_home(html: str) -> HomeData:
    """Parse the `/` (Home) HTML page into a HomeData object."""
    normalized = _normalize_html_breaks(html)
    soup = BeautifulSoup(normalized, "html.parser")

    # Replace <br> tags with newlines so line-based regexes work reliably
    for br in soup.find_all("br"):
        br.replace_with("\n")

    h2 = soup.find("h2")
    text = h2.get_text("\n") if h2 is not None else soup.get_text("\n")
    text = text.replace("\r", "\n")

    data = HomeData()

    # Serial & Model
    if m := _RE_SERIAL.search(text):
        data.serial = m.group(1).strip()
    if m := _RE_MODEL.search(text):
        data.model = m.group(1).strip().rstrip("*").strip()

    # Filter capacity & days
    if m := _RE_CAPACITY.search(text):
        data.filter_capacity = int(m.group(1))
        data.filter_capacity_max = int(m.group(2))
    if m := _RE_DAYS.search(text):
        data.filter_days = int(m.group(1))
        data.filter_days_max = int(m.group(2))

    # Machine state from <font> tag
    for font_tag in soup.find_all("font"):
        font_text = font_tag.get_text(strip=True)
        if font_text:
            data.machine_state = font_text
            break

    # Water quality / TDS from table cells (fallback to full text)
    tds_match = None
    for td in soup.find_all("td"):
        td_text = td.get_text(" ", strip=True)
        if m := _RE_TDS.search(td_text):
            tds_match = m
            break
    if tds_match is None:
        tds_match = _RE_TDS.search(text)
    if tds_match is not None:
        raw_val = tds_match.group(1).replace(",", ".")
        float_val = float(raw_val)
        data.water_quality = int(float_val) if float_val.is_integer() else float_val
        data.water_quality_unit = _normalize_tds_unit(tds_match.group(2))

    # TARAQS slider value
    taraqs_input = soup.find("input", attrs={"name": "TARAQS"})
    if taraqs_input is not None and taraqs_input.get("value") is not None:
        try:
            data.tds_calibration = int(str(taraqs_input["value"]).strip())
        except ValueError:
            data.tds_calibration = None

    # CPU time
    if m := _RE_CPU_TIME.search(text):
        years = int(m.group(2))
        months = int(m.group(3))
        days = int(m.group(4))
        hours = int(m.group(5))
        data.cpu_time_raw = m.group(1).strip()
        data.cpu_years = years
        data.cpu_months = months
        data.cpu_days = days
        data.cpu_hours = hours
        data.cpu_total_hours = (
            years * 365 * 24 + months * 30 * 24 + days * 24 + hours
        )

    # Counters & stats
    data.motor_hours = _extract_int(_RE_MOTOR_HOURS, text)
    data.motor_starts_over_2s = _extract_int(_RE_MOTOR_STARTS_OVER_2S, text)
    data.motor_starts_under_2s = _extract_int(_RE_MOTOR_STARTS_UNDER_2S, text)
    data.flood_count = _extract_int(_RE_FLOODS, text)
    data.quality_alarms_count = _extract_int(_RE_QUALITY_ALARMS, text)
    data.alarms_15m_count = _extract_int(_RE_ALARMS_15M, text)
    data.inlet_pressure_alarms_count = _extract_int(
        _RE_INLET_PRESSURE_ALARMS, text
    )
    data.filter_resets_count = _extract_int(_RE_FILTER_RESETS, text)
    data.reboots_count = _extract_int(_RE_REBOOTS, text)

    # WiFi SSID & Quality
    if m := _RE_WIFI.search(text):
        data.wifi_ssid = m.group(1).strip()
        data.wifi_quality = int(m.group(2))
        data.wifi_quality_max = int(m.group(3))

    # Network status
    if m := _RE_NET.search(text):
        data.network_status = m.group(1).strip()

    # Firmware / SW version
    if m := _RE_SW_VERSION.search(text):
        data.sw_version = m.group(1).strip()

    return data


def parse_alarms(html: str) -> list[str]:
    """Parse the `/alarms` HTML page into a list of alarm strings."""
    return _extract_h2_text_lines(html)


def parse_logs(html: str) -> list[str]:
    """Parse the `/logs` HTML page into a list of log entries."""
    return _extract_h2_text_lines(html)


def parse_settings(html: str) -> SettingsResult:
    """Parse the `/settings` HTML page.

    Detects passively whether the settings page is unlocked or behind the
    login screen (presence of hidden input `name="salva"` and absence of
    login field `name="PASSNOWEBIN"`).
    """
    normalized = _normalize_html_breaks(html)
    soup = BeautifulSoup(normalized, "html.parser")

    salva_input = soup.find("input", attrs={"name": "salva"})
    password_input = soup.find("input", attrs={"name": "PASSNOWEBIN"})

    if salva_input is None or password_input is not None:
        return SettingsResult(unlocked=False, settings=None)

    settings: dict[str, Any] = {}

    # Checkboxes: presence of `checked` attribute means True
    for name in SETTINGS_CHECKBOX_FIELDS:
        inp = soup.find("input", attrs={"name": name})
        if inp is not None:
            settings[name] = inp.has_attr("checked")
        else:
            settings[name] = False

    # Select fields: ESP puts the active value as the first <option>
    # (or uses the `selected` attribute if present)
    for name in SETTINGS_SELECT_FIELDS:
        sel = soup.find("select", attrs={"name": name})
        if sel is None:
            continue
        selected_opt = sel.find("option", selected=True)
        if selected_opt is None:
            selected_opt = sel.find("option")
        if selected_opt is not None and selected_opt.get("value") is not None:
            settings[name] = str(selected_opt["value"]).strip()

    # Text / numeric fields
    for name in SETTINGS_TEXT_FIELDS:
        inp = soup.find("input", attrs={"name": name})
        if inp is not None and inp.get("value") is not None:
            raw = str(inp["value"]).strip()
            try:
                settings[name] = int(raw)
            except ValueError:
                settings[name] = raw

    return SettingsResult(unlocked=True, settings=settings)


def build_settings_query_params(
    current_settings: dict[str, Any],
    field_name: str,
    value: Any,
) -> dict[str, str]:
    """Build GET query parameters for saving `/settings`.

    Copies all current settings, updates only `field_name`, omits unchecked
    checkboxes, encodes checked checkboxes as `"1"`, and appends `salva=salva`.
    """
    if field_name not in SETTINGS_ALL_FIELDS:
        raise ValueError(f"Unsupported settings field: {field_name}")

    updated = dict(current_settings)
    if field_name in SETTINGS_CHECKBOX_FIELDS:
        updated[field_name] = bool(value)
    elif field_name in SETTINGS_TEXT_FIELDS:
        updated[field_name] = int(value)
    else:
        updated[field_name] = str(value)

    params: dict[str, str] = {}
    for key in SETTINGS_ALL_FIELDS:
        if key not in updated or updated[key] is None:
            continue
        if key in SETTINGS_CHECKBOX_FIELDS:
            if bool(updated[key]):
                params[key] = "1"
            # False checkboxes must be omitted from the query string
        else:
            params[key] = str(updated[key])

    params["salva"] = "salva"
    return params


_RE_MODEL_FLOW_RATE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:L/H)?\s*$", re.IGNORECASE)


def is_machine_active(state: str | None) -> bool:
    """Return True if the machine state indicates active dispensing."""
    if not state:
        return False
    return state.strip().lower() in ACTIVE_MACHINE_STATES


def resolve_flow_rate_lph(data: AcqualifeData) -> float:
    """Determine nominal flow rate in L/h from `/settings` (`FR`) or model name."""
    if data.settings and "FR" in data.settings:
        code = str(data.settings["FR"]).strip()
        if code in FLOW_RATE_OPTIONS:
            return FLOW_RATE_OPTIONS[code]
    if data.home.model:
        match = _RE_MODEL_FLOW_RATE.search(data.home.model.strip())
        if match:
            try:
                value = float(match.group(1))
                if value > 0:
                    return value
            except ValueError:
                pass
    return DEFAULT_FLOW_RATE_LPH


def calculate_dispensed_liters(elapsed_seconds: float, flow_rate_lph: float) -> float:
    """Calculate liters dispensed over `elapsed_seconds` at `flow_rate_lph`."""
    if elapsed_seconds <= 0 or flow_rate_lph <= 0:
        return 0.0
    return (elapsed_seconds / 3600.0) * flow_rate_lph


def count_flood_alarms_in_history(alarms: list[str]) -> int:
    """Count occurrences of flood alarm entries in the `/alarms` history list."""
    return sum(1 for alarm in alarms if "allagamento" in alarm.lower())


def is_machine_state_flood_alarm(state: str | None) -> bool:
    """Return True if the live machine state explicitly reports a flood alarm."""
    if not state:
        return False
    lowered = state.strip().lower()
    return "allag" in lowered


def evaluate_flood_alarm_active(
    data: AcqualifeData,
    acknowledged_at: str | None,
    acknowledged_flood_count: int | None,
    acknowledged_history_count: int | None,
) -> bool:
    """Determine whether the flood alarm binary sensor should be ON.

    `/alarms` on the Acqualife ESP is a historical list with no clear button.
    Once the user acknowledges the current alarm snapshot, the sensor clears
    to OFF and stays OFF until a new flood event is detected:
      1. The live machine state explicitly reports flooding (`allag`), OR
      2. The `ALLAGAMENTI` counter on `/` increases above the acknowledged value, OR
      3. A new `allagamento` line appears in `/alarms` beyond the acknowledged count.
    """
    if is_machine_state_flood_alarm(data.home.machine_state):
        return True

    history_count = count_flood_alarms_in_history(data.alarms)
    current_count = data.home.flood_count

    if acknowledged_at is None:
        return history_count > 0

    if (
        acknowledged_flood_count is not None
        and current_count is not None
        and current_count > acknowledged_flood_count
    ):
        return True

    if (
        acknowledged_history_count is not None
        and history_count > acknowledged_history_count
    ):
        return True

    return False
