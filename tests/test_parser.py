"""Tests for Acqualife RO-Check HTML parsers and HTTP API client."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
import types
from typing import Any

import pytest

# Ensure repository root is importable
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _ensure_homeassistant_stubs() -> None:
    """Provide minimal Home Assistant stubs if HA is not installed locally."""
    try:
        import homeassistant.exceptions  # noqa: F401

        return
    except ImportError:
        pass

    ha_pkg = types.ModuleType("homeassistant")
    ha_exceptions = types.ModuleType("homeassistant.exceptions")

    class HomeAssistantError(Exception):
        """Stub HomeAssistantError."""

    ha_exceptions.HomeAssistantError = HomeAssistantError  # type: ignore[attr-defined]

    ha_config_entries = types.ModuleType("homeassistant.config_entries")

    class ConfigEntry:
        """Stub ConfigEntry."""

        def __class_getitem__(cls, item: Any) -> type:
            return cls

    ha_config_entries.ConfigEntry = ConfigEntry  # type: ignore[attr-defined]

    ha_const = types.ModuleType("homeassistant.const")
    ha_const.CONF_HOST = "host"  # type: ignore[attr-defined]
    ha_const.CONF_SCAN_INTERVAL = "scan_interval"  # type: ignore[attr-defined]

    class Platform:
        SENSOR = "sensor"
        BINARY_SENSOR = "binary_sensor"
        NUMBER = "number"
        SWITCH = "switch"
        SELECT = "select"
        BUTTON = "button"

    ha_const.Platform = Platform  # type: ignore[attr-defined]

    ha_core = types.ModuleType("homeassistant.core")
    ha_core.HomeAssistant = object  # type: ignore[attr-defined]

    ha_helpers = types.ModuleType("homeassistant.helpers")
    ha_aiohttp = types.ModuleType("homeassistant.helpers.aiohttp_client")
    ha_aiohttp.async_get_clientsession = lambda hass: None  # type: ignore[attr-defined]

    ha_coord = types.ModuleType("homeassistant.helpers.update_coordinator")

    class DataUpdateCoordinator:
        def __class_getitem__(cls, item: Any) -> type:
            return cls

        def __init__(self, hass: Any, logger: Any, **kwargs: Any) -> None:
            self.hass = hass
            self.logger = logger
            self.config_entry = kwargs.get("config_entry")
            self.data: Any = None

    class UpdateFailed(Exception):
        pass

    ha_coord.DataUpdateCoordinator = DataUpdateCoordinator  # type: ignore[attr-defined]
    ha_coord.UpdateFailed = UpdateFailed  # type: ignore[attr-defined]

    ha_storage = types.ModuleType("homeassistant.helpers.storage")

    class Store:
        def __class_getitem__(cls, item: Any) -> type:
            return cls

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self._data: Any = None

        async def async_load(self) -> Any:
            return self._data

        async def async_save(self, data: Any) -> None:
            self._data = data

    ha_storage.Store = Store  # type: ignore[attr-defined]

    ha_util = types.ModuleType("homeassistant.util")
    ha_dt = types.ModuleType("homeassistant.util.dt")
    from datetime import datetime, timezone

    ha_dt.utcnow = lambda: datetime.now(timezone.utc)  # type: ignore[attr-defined]

    sys.modules["homeassistant"] = ha_pkg
    sys.modules["homeassistant.exceptions"] = ha_exceptions
    sys.modules["homeassistant.config_entries"] = ha_config_entries
    sys.modules["homeassistant.const"] = ha_const
    sys.modules["homeassistant.core"] = ha_core
    sys.modules["homeassistant.helpers"] = ha_helpers
    sys.modules["homeassistant.helpers.aiohttp_client"] = ha_aiohttp
    sys.modules["homeassistant.helpers.storage"] = ha_storage
    sys.modules["homeassistant.helpers.update_coordinator"] = ha_coord
    sys.modules["homeassistant.util"] = ha_util
    sys.modules["homeassistant.util.dt"] = ha_dt


_ensure_homeassistant_stubs()

from homeassistant.exceptions import HomeAssistantError  # noqa: E402

from custom_components.acqualife_rocheck.api import (  # noqa: E402
    AcqualifeRoCheckApiClient,
    AcqualifeSettingsLockedError,
    normalize_host,
)
from custom_components.acqualife_rocheck.const import (  # noqa: E402
    SETTINGS_LOCKED_ERROR_MESSAGE,
)
from custom_components.acqualife_rocheck.parser import (  # noqa: E402
    AcqualifeData,
    build_settings_query_params,
    calculate_dispensed_liters,
    count_flood_alarms_in_history,
    evaluate_flood_alarm_active,
    is_machine_active,
    parse_alarms,
    parse_home,
    parse_logs,
    parse_settings,
    resolve_flow_rate_lph,
)


def _resolve_fixtures_dir() -> Path:
    """Locate the real HTML fixtures in `fixtures/` or repository root."""
    candidate = REPO_ROOT / "fixtures"
    if (candidate / "RO-Check Home.html").is_file():
        return candidate
    if (REPO_ROOT / "RO-Check Home.html").is_file():
        return REPO_ROOT
    raise FileNotFoundError("Could not locate RO-Check HTML fixtures")


FIXTURES_DIR = _resolve_fixtures_dir()


def _read_fixture(filename: str) -> str:
    return (FIXTURES_DIR / filename).read_text(encoding="utf-8")


class _FakeResponse:
    """Minimal async context manager emulating an aiohttp.ClientResponse."""

    def __init__(self, text: str, status: int = 200) -> None:
        self._raw = text.encode("utf-8")
        self.status = status

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    async def read(self) -> bytes:
        return self._raw

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


class _FakeSession:
    """Fake aiohttp session recording sequential GET calls and params."""

    def __init__(self, responses: dict[str, str | list[str]]) -> None:
        self._responses = responses
        self.calls: list[tuple[str, dict[str, str] | None]] = []
        self._active_requests = 0
        self.max_concurrent_requests = 0

    def get(
        self,
        url: str,
        params: dict[str, str] | None = None,
        timeout: Any = None,
    ) -> _FakeResponse:
        self._active_requests += 1
        self.max_concurrent_requests = max(
            self.max_concurrent_requests, self._active_requests
        )
        self.calls.append((url, dict(params) if params is not None else None))

        # Match path portion after host
        path = "/" + url.split("://", 1)[1].split("/", 1)[1]
        payload = self._responses[path]
        if isinstance(payload, list):
            html = payload.pop(0)
        else:
            html = payload
        self._active_requests -= 1
        return _FakeResponse(html)


# ---------------------------------------------------------------------------
# Parser tests using real HTML fixtures
# ---------------------------------------------------------------------------


def test_parse_home_fixture() -> None:
    """Verify exact parsing of all fields from `/` (`RO-Check Home.html`)."""
    html = _read_fixture("RO-Check Home.html")
    data = parse_home(html)

    assert data.serial == "293890"
    assert data.model == "EVOLUTION 130"
    assert data.sw_version == "ESP 2.2.4 - PW 1.7 - TFT 1.13"
    assert data.machine_state == "ATTESA"

    assert data.water_quality == 0
    assert data.water_quality_unit == "ppm"
    assert data.tds_calibration == 0

    assert data.filter_capacity == 100
    assert data.filter_capacity_max == 100
    assert data.filter_capacity_pct == 100

    assert data.filter_days == 365
    assert data.filter_days_max == 365

    assert data.cpu_time_raw == "Y: 0 M: 0 D: 0 H: 4"
    assert data.cpu_years == 0
    assert data.cpu_months == 0
    assert data.cpu_days == 0
    assert data.cpu_hours == 4
    assert data.cpu_total_hours == 4

    assert data.motor_hours == 0
    assert data.motor_starts_over_2s == 23
    assert data.motor_starts_under_2s == 0

    assert data.flood_count == 1
    assert data.quality_alarms_count == 0
    assert data.alarms_15m_count == 0
    assert data.inlet_pressure_alarms_count == 0
    assert data.filter_resets_count == 0
    assert data.reboots_count == 29

    assert data.wifi_ssid == "HackMe-Home"
    assert data.wifi_quality == 25
    assert data.wifi_quality_max == 100
    assert data.network_status == "Internet OK"


def test_parse_home_us_cm_and_cpu_hours() -> None:
    """Verify dynamic uS/cm unit, non-zero TARAQS, and multi-unit CPU time."""
    html = _read_fixture("RO-Check Home.html")
    modified = (
        html.replace("0 ppm", "145 uS/cm")
        .replace("value=0", "value=-5")
        .replace("Y: 0 M: 0 D: 0 H: 4", "Y: 1 M: 2 D: 3 H: 5")
    )
    data = parse_home(modified)

    assert data.water_quality == 145
    assert data.water_quality_unit == "uS/cm"
    assert data.tds_calibration == -5
    assert data.cpu_time_raw == "Y: 1 M: 2 D: 3 H: 5"
    assert data.cpu_total_hours == (1 * 365 * 24 + 2 * 30 * 24 + 3 * 24 + 5)


def test_parse_settings_unlocked_fixture() -> None:
    """Verify exact parsing of `/settings` unlocked (`RO-Check Impostazioni Admin.html`)."""
    html = _read_fixture("RO-Check Impostazioni Admin.html")
    result = parse_settings(html)

    assert result.unlocked is True
    assert result.settings is not None
    assert result.settings == {
        "tds": "0",
        "VpermQ": True,
        "BpermQ": False,
        "TpermQ": 400,
        "Vfcap": True,
        "Bf": False,
        "Fcap": "1",
        "Vfdays": True,
        "Fdays": "1",
        "B15": True,
        "FR": "2",
        "QSENSOR": "1",
        "Ulogo": True,
        "LINGUA": "1",
    }


def test_parse_settings_locked_fixture() -> None:
    """Verify `/settings` locked returns unlocked=False and settings=None without errors."""
    html = _read_fixture("RO-Check Impostazioni login.html")
    result = parse_settings(html)

    assert result.unlocked is False
    assert result.settings is None


def test_parse_alarms_fixture() -> None:
    """Verify parsing of `/alarms` (`RO-Check Allarmi.html`) and flood detection."""
    html = _read_fixture("RO-Check Allarmi.html")
    alarms = parse_alarms(html)

    assert alarms == ["Allagamento"]

    home = parse_home(_read_fixture("RO-Check Home.html"))
    data = AcqualifeData(home=home, alarms=alarms)
    assert data.flood_alarm_active is True

    empty_data = AcqualifeData(home=home, alarms=[])
    assert empty_data.flood_alarm_active is False


def test_parse_logs_fixture() -> None:
    """Verify parsing of `/logs` (`RO-Check Registri.html`)."""
    html = _read_fixture("RO-Check Registri.html")
    logs = parse_logs(html)

    assert logs == [
        "Setting mode ON",
        "Setting mode ON",
        "INSTALLAZIONE-2026-12-18  Eseguito da :  DI+RENZO+MICHAEL+",
        "Setting mode ON",
        "Setup--2026-10-23",
        "Setup--2026-10-23",
    ]


# ---------------------------------------------------------------------------
# Query string building & API client tests
# ---------------------------------------------------------------------------


def test_build_settings_query_params_checkbox_exclusion_and_inclusion() -> None:
    """Verify checkbox inclusion/exclusion and preservation of all other fields."""
    unlocked = parse_settings(_read_fixture("RO-Check Impostazioni Admin.html"))
    assert unlocked.settings is not None

    # Disable currently-checked checkbox VpermQ -> omitted from query params
    params_off = build_settings_query_params(unlocked.settings, "VpermQ", False)
    assert "VpermQ" not in params_off
    assert "BpermQ" not in params_off
    assert "Bf" not in params_off
    assert params_off == {
        "tds": "0",
        "TpermQ": "400",
        "Vfcap": "1",
        "Fcap": "1",
        "Vfdays": "1",
        "Fdays": "1",
        "B15": "1",
        "FR": "2",
        "QSENSOR": "1",
        "Ulogo": "1",
        "LINGUA": "1",
        "salva": "salva",
    }

    # Enable currently-unchecked checkbox BpermQ -> included as "1"
    params_on = build_settings_query_params(unlocked.settings, "BpermQ", True)
    assert params_on["BpermQ"] == "1"
    assert params_on["VpermQ"] == "1"
    assert "Bf" not in params_on
    assert params_on["salva"] == "salva"

    # Update TpermQ numeric value and verify all other fields preserved
    params_tpermq = build_settings_query_params(unlocked.settings, "TpermQ", 350)
    assert params_tpermq["TpermQ"] == "350"
    assert params_tpermq["Fcap"] == "1"
    assert params_tpermq["FR"] == "2"
    assert params_tpermq["QSENSOR"] == "1"
    assert params_tpermq["LINGUA"] == "1"
    assert params_tpermq["salva"] == "salva"


def test_async_update_setting_unlocked() -> None:
    """Verify async_update_setting reads /settings first and submits updated query."""
    admin_html = _read_fixture("RO-Check Impostazioni Admin.html")
    session = _FakeSession({"/settings": [admin_html, admin_html]})
    client = AcqualifeRoCheckApiClient("192.168.1.50", session)  # type: ignore[arg-type]

    params = asyncio.run(client.async_update_setting("B15", False))

    assert len(session.calls) == 2
    # First call: GET /settings with no params
    assert session.calls[0] == ("http://192.168.1.50/settings", None)
    # Second call: GET /settings with all fields except B15 (unchecked) + salva=salva
    assert session.calls[1][0] == "http://192.168.1.50/settings"
    sent_params = session.calls[1][1]
    assert sent_params == params
    assert sent_params is not None
    assert "B15" not in sent_params
    assert "BpermQ" not in sent_params
    assert "Bf" not in sent_params
    assert sent_params["VpermQ"] == "1"
    assert sent_params["Vfcap"] == "1"
    assert sent_params["Vfdays"] == "1"
    assert sent_params["Ulogo"] == "1"
    assert sent_params["tds"] == "0"
    assert sent_params["TpermQ"] == "400"
    assert sent_params["Fcap"] == "1"
    assert sent_params["Fdays"] == "1"
    assert sent_params["FR"] == "2"
    assert sent_params["QSENSOR"] == "1"
    assert sent_params["LINGUA"] == "1"
    assert sent_params["salva"] == "salva"


def test_async_update_setting_locked_raises_without_sending() -> None:
    """Verify async_update_setting raises HomeAssistantError and sends no write when locked."""
    login_html = _read_fixture("RO-Check Impostazioni login.html")
    session = _FakeSession({"/settings": login_html})
    client = AcqualifeRoCheckApiClient("192.168.1.50", session)  # type: ignore[arg-type]

    with pytest.raises(HomeAssistantError, match=SETTINGS_LOCKED_ERROR_MESSAGE) as exc_info:
        asyncio.run(client.async_update_setting("Ulogo", False))

    assert isinstance(exc_info.value, AcqualifeSettingsLockedError)
    # Only the initial GET /settings check was performed; no write was sent
    assert len(session.calls) == 1
    assert session.calls[0] == ("http://192.168.1.50/settings", None)


def test_async_get_all_data_sequential_locked_and_unlocked() -> None:
    """Verify sequential polling and passive locked/unlocked settings handling."""
    home_html = _read_fixture("RO-Check Home.html")
    alarms_html = _read_fixture("RO-Check Allarmi.html")
    logs_html = _read_fixture("RO-Check Registri.html")
    login_html = _read_fixture("RO-Check Impostazioni login.html")
    admin_html = _read_fixture("RO-Check Impostazioni Admin.html")

    # Case 1: /settings locked
    session_locked = _FakeSession(
        {
            "/": home_html,
            "/alarms": alarms_html,
            "/logs": logs_html,
            "/settings": login_html,
        }
    )
    client_locked = AcqualifeRoCheckApiClient("http://192.168.1.50/", session_locked)  # type: ignore[arg-type]
    data_locked = asyncio.run(client_locked.async_get_all_data())

    assert [url for url, _ in session_locked.calls] == [
        "http://192.168.1.50/",
        "http://192.168.1.50/alarms",
        "http://192.168.1.50/logs",
        "http://192.168.1.50/settings",
    ]
    assert session_locked.max_concurrent_requests == 1
    assert data_locked.settings_unlocked is False
    assert data_locked.settings is None
    assert data_locked.home.serial == "293890"
    assert data_locked.flood_alarm_active is True

    # Case 2: /settings unlocked
    session_unlocked = _FakeSession(
        {
            "/": home_html,
            "/alarms": alarms_html,
            "/logs": logs_html,
            "/settings": admin_html,
        }
    )
    client_unlocked = AcqualifeRoCheckApiClient("192.168.1.50", session_unlocked)  # type: ignore[arg-type]
    data_unlocked = asyncio.run(client_unlocked.async_get_all_data())

    assert data_unlocked.settings_unlocked is True
    assert data_unlocked.settings is not None
    assert data_unlocked.settings["TpermQ"] == 400


def test_async_calibration_and_sync_endpoints() -> None:
    """Verify TARAQS calibration and SYNC endpoints."""
    session = _FakeSession({"/": "ok", "/sync": "ok"})
    client = AcqualifeRoCheckApiClient("192.168.1.50", session)  # type: ignore[arg-type]

    asyncio.run(client.async_set_tds_calibration(-7))
    asyncio.run(client.async_sync())

    assert session.calls == [
        ("http://192.168.1.50/", {"TARAQS": "-7"}),
        ("http://192.168.1.50/sync", {"SYNC": "1"}),
    ]
    assert normalize_host("http://192.168.1.50/") == "192.168.1.50"


def test_total_liters_helpers() -> None:
    """Verify active state detection, flow rate resolution, and volume math."""
    home = parse_home(_read_fixture("RO-Check Home.html"))
    unlocked = parse_settings(_read_fixture("RO-Check Impostazioni Admin.html"))

    assert is_machine_active("ATTIVO") is True
    assert is_machine_active("  attivo  ") is True
    assert is_machine_active("ATTESA") is False
    assert is_machine_active(None) is False

    # Model fallback (EVOLUTION 130 -> 130 L/h)
    data_locked = AcqualifeData(home=home, settings_unlocked=False, settings=None)
    assert resolve_flow_rate_lph(data_locked) == 130.0

    # Settings FR override (code "5" -> 200 L/h)
    assert unlocked.settings is not None
    settings_200 = dict(unlocked.settings, FR="5")
    data_unlocked = AcqualifeData(
        home=home, settings_unlocked=True, settings=settings_200
    )
    assert resolve_flow_rate_lph(data_unlocked) == 200.0

    # 36 seconds at 130 L/h = 1.3 L; 1800 seconds (30 min) = 65.0 L
    assert calculate_dispensed_liters(36.0, 130.0) == pytest.approx(1.3)
    assert calculate_dispensed_liters(1800.0, 130.0) == pytest.approx(65.0)
    assert calculate_dispensed_liters(0.0, 130.0) == 0.0
    assert calculate_dispensed_liters(-5.0, 130.0) == 0.0


def test_flood_alarm_acknowledge_and_retrigger() -> None:
    """Verify historical flood alarm acknowledge and automatic re-trigger on new events."""
    home = parse_home(_read_fixture("RO-Check Home.html"))  # flood_count == 1
    alarms = parse_alarms(_read_fixture("RO-Check Allarmi.html"))  # ["Allagamento"]
    data = AcqualifeData(home=home, alarms=alarms)

    # 1. Before acknowledge: alarm is active because "Allagamento" is in /alarms
    assert count_flood_alarms_in_history(alarms) == 1
    assert (
        evaluate_flood_alarm_active(
            data,
            acknowledged_at=None,
            acknowledged_flood_count=None,
            acknowledged_history_count=None,
        )
        is True
    )

    # 2. After acknowledge at flood_count=1, history_count=1: sensor clears to OFF
    assert (
        evaluate_flood_alarm_active(
            data,
            acknowledged_at="2026-12-20T00:00:00+00:00",
            acknowledged_flood_count=1,
            acknowledged_history_count=1,
        )
        is False
    )

    # 3. Re-triggers automatically if ALLAGAMENTI counter increments (even with same /alarms list!)
    home_new_count = parse_home(
        _read_fixture("RO-Check Home.html").replace("ALLAGAMENTI:1", "ALLAGAMENTI:2")
    )
    data_new_count = AcqualifeData(home=home_new_count, alarms=alarms)
    assert (
        evaluate_flood_alarm_active(
            data_new_count,
            acknowledged_at="2026-12-20T00:00:00+00:00",
            acknowledged_flood_count=1,
            acknowledged_history_count=1,
        )
        is True
    )

    # 4. Re-triggers automatically if a new "Allagamento" entry appears in /alarms
    data_new_entry = AcqualifeData(home=home, alarms=["Allagamento", "Allagamento"])
    assert (
        evaluate_flood_alarm_active(
            data_new_entry,
            acknowledged_at="2026-12-20T00:00:00+00:00",
            acknowledged_flood_count=1,
            acknowledged_history_count=1,
        )
        is True
    )

    # 5. Always triggers if live machine state explicitly reports flooding
    home_live_flood = parse_home(
        _read_fixture("RO-Check Home.html").replace("ATTESA", "ALLAGAMENTO")
    )
    data_live_flood = AcqualifeData(home=home_live_flood, alarms=alarms)
    assert (
        evaluate_flood_alarm_active(
            data_live_flood,
            acknowledged_at="2026-12-20T00:00:00+00:00",
            acknowledged_flood_count=1,
            acknowledged_history_count=1,
        )
        is True
    )


def test_coordinator_tiered_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify fixed tiered polling intervals and on-change alarm polling."""
    from custom_components.acqualife_rocheck import coordinator as coord_mod

    home_html = _read_fixture("RO-Check Home.html")
    home_html_new_alarm = home_html.replace("ALLAGAMENTI:1", "ALLAGAMENTI:2")
    alarms_html = _read_fixture("RO-Check Allarmi.html")
    logs_html = _read_fixture("RO-Check Registri.html")
    login_html = _read_fixture("RO-Check Impostazioni login.html")

    now = [1000.0]
    monkeypatch.setattr(coord_mod.time, "monotonic", lambda: now[0])

    session = _FakeSession(
        {
            "/": [home_html, home_html, home_html_new_alarm, home_html_new_alarm, home_html_new_alarm],
            "/alarms": alarms_html,
            "/logs": logs_html,
            "/settings": login_html,
        }
    )
    client = AcqualifeRoCheckApiClient("192.168.1.50", session)  # type: ignore[arg-type]
    entry = types.SimpleNamespace(
        entry_id="test_entry",
        unique_id="293890",
        data={"host": "192.168.1.50", "scan_interval": 300},
        options={},
    )
    coordinator = coord_mod.AcqualifeRoCheckCoordinator(object(), entry, client)  # type: ignore[arg-type]

    # 1. First poll fetches all 4 endpoints sequentially
    coordinator.data = asyncio.run(coordinator._async_update_data())
    assert [u.split("://192.168.1.50")[1] for u, _ in session.calls] == [
        "/",
        "/alarms",
        "/settings",
        "/logs",
    ]
    session.calls.clear()

    # 2. Poll 5 min later (no alarm counter change): only `/` fetched
    now[0] += 300
    coordinator.data = asyncio.run(coordinator._async_update_data())
    assert [u.split("://192.168.1.50")[1] for u, _ in session.calls] == ["/"]
    session.calls.clear()

    # 3. Poll 10 min total with alarm counter increment: `/` + `/alarms` fetched immediately
    now[0] += 300
    coordinator.data = asyncio.run(coordinator._async_update_data())
    assert [u.split("://192.168.1.50")[1] for u, _ in session.calls] == [
        "/",
        "/alarms",
    ]
    session.calls.clear()

    # 4. Poll at 15 min total: `/` + `/settings` fetched (alarms was just fetched 5 min ago)
    now[0] += 300
    coordinator.data = asyncio.run(coordinator._async_update_data())
    assert [u.split("://192.168.1.50")[1] for u, _ in session.calls] == [
        "/",
        "/settings",
    ]
    session.calls.clear()

    # 5. Poll at 60 min later: all 4 endpoints fetched
    now[0] += 3600
    coordinator.data = asyncio.run(coordinator._async_update_data())
    assert [u.split("://192.168.1.50")[1] for u, _ in session.calls] == [
        "/",
        "/alarms",
        "/settings",
        "/logs",
    ]
