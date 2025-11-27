"""
AURORA-NAV System Configuration Presets

Based on comprehensive analysis for missions with:
- Depth: 50-100m nominal, 150m max
- Range: 3-8km radius, 10-15km total path
- Duration: 1.5-3 hours + reserve
- Navigation: <2% drift, <20m CEP
- Communications: 0.5-1.5km acoustic, 10-30kHz, 300-1000bps
"""
import numpy as np
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from enum import Enum


class NavigationGrade(str, Enum):
    """Navigation system grade levels."""
    BASIC = "basic"           # Consumer IMU, DVL only
    TACTICAL = "tactical"     # Tactical IMU + DVL (recommended)
    PRECISION = "precision"   # Tactical IMU + DVL + LBL
    SURVEY = "survey"         # Navigation IMU + DVL + LBL + GPS surface fixes


class CommunicationsMode(str, Enum):
    """Communications configuration modes."""
    SHORT_RANGE = "short_range"    # 500m, 25kHz, high rate
    STANDARD = "standard"          # 1km, 15kHz, medium rate (recommended)
    LONG_RANGE = "long_range"      # 1.5km, 10kHz, low rate
    SATELLITE = "satellite"        # With Iridium uplink


class MissionType(str, Enum):
    """Pre-defined mission types."""
    SURVEY = "survey"              # Area coverage survey
    INSPECTION = "inspection"      # Close-range infrastructure inspection
    TRANSIT = "transit"            # Long-range point-to-point
    SEARCH = "search"              # Spiral/expanding search pattern


@dataclass
class IMUPreset:
    """IMU configuration preset."""
    grade: str
    gyro_noise_density: float      # rad/s/sqrt(Hz)
    accel_noise_density: float     # m/s^2/sqrt(Hz)
    gyro_bias_instability: float   # rad/s
    accel_bias_instability: float  # m/s^2

    @classmethod
    def consumer(cls) -> 'IMUPreset':
        return cls(
            grade="consumer",
            gyro_noise_density=0.1,
            accel_noise_density=0.01,
            gyro_bias_instability=0.01,
            accel_bias_instability=0.001
        )

    @classmethod
    def tactical(cls) -> 'IMUPreset':
        """Recommended: HG1700-class tactical IMU."""
        return cls(
            grade="tactical",
            gyro_noise_density=0.01,
            accel_noise_density=0.001,
            gyro_bias_instability=0.001,
            accel_bias_instability=0.0001
        )

    @classmethod
    def navigation(cls) -> 'IMUPreset':
        """Premium: Navigation-grade IMU for long missions."""
        return cls(
            grade="navigation",
            gyro_noise_density=0.001,
            accel_noise_density=0.0001,
            gyro_bias_instability=0.0001,
            accel_bias_instability=0.00001
        )


@dataclass
class DVLPreset:
    """DVL configuration preset."""
    velocity_noise_std: float = 0.005  # m/s
    max_altitude_m: float = 200.0
    beam_angle_deg: float = 30.0
    rate_hz: float = 5.0
    bottom_track: bool = True
    water_track: bool = True


@dataclass
class LBLPreset:
    """LBL array configuration preset."""
    num_transponders: int = 4
    baseline_m: float = 3000.0
    range_noise_std_m: float = 0.5
    update_rate_hz: float = 0.1
    transponder_positions: List[List[float]] = field(default_factory=list)

    def __post_init__(self):
        if not self.transponder_positions:
            # Default square array
            half = self.baseline_m / 2
            self.transponder_positions = [
                [-half, -half, 0.0],
                [half, -half, 0.0],
                [half, half, 0.0],
                [-half, half, 0.0]
            ]


@dataclass
class AcousticModemPreset:
    """Acoustic modem configuration preset."""
    frequency_khz: float
    bandwidth_hz: float
    data_rate_bps: float
    max_range_m: float
    tx_power_db: float = 185.0
    fec_type: str = "convolutional"
    fec_rate: float = 0.5
    modulation: str = "qpsk"

    @classmethod
    def short_range(cls) -> 'AcousticModemPreset':
        """500m range, high data rate."""
        return cls(
            frequency_khz=25.0,
            bandwidth_hz=5000.0,
            data_rate_bps=1000.0,
            max_range_m=500.0
        )

    @classmethod
    def standard(cls) -> 'AcousticModemPreset':
        """Recommended: 1km range, balanced performance."""
        return cls(
            frequency_khz=15.0,
            bandwidth_hz=3000.0,
            data_rate_bps=500.0,
            max_range_m=1000.0
        )

    @classmethod
    def long_range(cls) -> 'AcousticModemPreset':
        """1.5km range, low data rate."""
        return cls(
            frequency_khz=10.0,
            bandwidth_hz=2000.0,
            data_rate_bps=300.0,
            max_range_m=1500.0
        )


@dataclass
class RelayBuoyPreset:
    """Relay buoy network configuration."""
    num_buoys: int = 3
    acoustic_config: AcousticModemPreset = field(default_factory=AcousticModemPreset.standard)
    rf_frequency_ghz: float = 2.4
    rf_data_rate_bps: float = 1e6
    buffer_size_bytes: int = 100000
    positions: List[List[float]] = field(default_factory=list)

    def __post_init__(self):
        if not self.positions:
            # Default linear array for 8km radius coverage
            self.positions = [
                [0.0, 0.0, 0.0],
                [3000.0, 0.0, 0.0],
                [6000.0, 0.0, 0.0]
            ]


@dataclass
class NavigationPreset:
    """Complete navigation system preset."""
    grade: NavigationGrade
    imu: IMUPreset
    dvl: DVLPreset
    lbl: Optional[LBLPreset]
    pressure_sensor: bool = True
    gps_surface_fixes: bool = False
    expected_drift_percent: float = 1.5
    expected_cep_m: float = 20.0

    @classmethod
    def tactical_dvl(cls) -> 'NavigationPreset':
        """Recommended: Tactical IMU + DVL configuration."""
        return cls(
            grade=NavigationGrade.TACTICAL,
            imu=IMUPreset.tactical(),
            dvl=DVLPreset(),
            lbl=None,
            expected_drift_percent=0.2,
            expected_cep_m=50.0
        )

    @classmethod
    def precision_lbl(cls) -> 'NavigationPreset':
        """Precision: Tactical IMU + DVL + LBL for high accuracy."""
        return cls(
            grade=NavigationGrade.PRECISION,
            imu=IMUPreset.tactical(),
            dvl=DVLPreset(),
            lbl=LBLPreset(),
            expected_drift_percent=0.1,
            expected_cep_m=5.0
        )

    @classmethod
    def survey_grade(cls) -> 'NavigationPreset':
        """Survey: Navigation IMU + DVL + LBL + GPS."""
        return cls(
            grade=NavigationGrade.SURVEY,
            imu=IMUPreset.navigation(),
            dvl=DVLPreset(),
            lbl=LBLPreset(),
            gps_surface_fixes=True,
            expected_drift_percent=0.05,
            expected_cep_m=2.0
        )


@dataclass
class CommunicationsPreset:
    """Complete communications system preset."""
    mode: CommunicationsMode
    acoustic_modem: AcousticModemPreset
    relay_buoys: Optional[RelayBuoyPreset]
    satellite_uplink: bool = False
    mac_protocol: str = "pure_aloha"
    fec_enabled: bool = True

    @classmethod
    def standard(cls) -> 'CommunicationsPreset':
        """Recommended: Standard acoustic with relay buoys."""
        return cls(
            mode=CommunicationsMode.STANDARD,
            acoustic_modem=AcousticModemPreset.standard(),
            relay_buoys=RelayBuoyPreset(),
            mac_protocol="pure_aloha",
            fec_enabled=True
        )

    @classmethod
    def long_range_satellite(cls) -> 'CommunicationsPreset':
        """Long range with satellite backup."""
        return cls(
            mode=CommunicationsMode.SATELLITE,
            acoustic_modem=AcousticModemPreset.long_range(),
            relay_buoys=RelayBuoyPreset(num_buoys=4),
            satellite_uplink=True,
            mac_protocol="csma_ca",
            fec_enabled=True
        )


@dataclass
class MissionPreset:
    """Complete mission configuration preset."""
    mission_type: MissionType
    navigation: NavigationPreset
    communications: CommunicationsPreset

    # Mission parameters
    depth_range_m: tuple = (50, 100)
    max_depth_m: float = 150.0
    operating_radius_km: float = 5.0
    total_path_km: float = 12.0
    duration_hr: float = 2.5
    speed_ms: float = 1.5

    # Safety parameters
    battery_reserve_percent: float = 25.0
    abort_on_comms_loss_min: float = 5.0
    emergency_surface_enabled: bool = True

    @classmethod
    def deep_water_survey(cls) -> 'MissionPreset':
        """Deep water scientific survey (100-150m)."""
        return cls(
            mission_type=MissionType.SURVEY,
            navigation=NavigationPreset.tactical_dvl(),
            communications=CommunicationsPreset.standard(),
            depth_range_m=(100, 150),
            max_depth_m=150.0,
            operating_radius_km=6.0,
            total_path_km=12.0,
            duration_hr=2.5,
            speed_ms=1.5
        )

    @classmethod
    def harbor_inspection(cls) -> 'MissionPreset':
        """Harbor infrastructure inspection (5-25m)."""
        return cls(
            mission_type=MissionType.INSPECTION,
            navigation=NavigationPreset.precision_lbl(),
            communications=CommunicationsPreset(
                mode=CommunicationsMode.SHORT_RANGE,
                acoustic_modem=AcousticModemPreset.short_range(),
                relay_buoys=RelayBuoyPreset(num_buoys=1),
                mac_protocol="csma_ca",
                fec_enabled=True
            ),
            depth_range_m=(5, 25),
            max_depth_m=30.0,
            operating_radius_km=1.0,
            total_path_km=3.0,
            duration_hr=1.5,
            speed_ms=0.8,
            battery_reserve_percent=30.0
        )

    @classmethod
    def long_range_transit(cls) -> 'MissionPreset':
        """Long-range transit mission (15km)."""
        nav = NavigationPreset.survey_grade()
        nav.gps_surface_fixes = True

        return cls(
            mission_type=MissionType.TRANSIT,
            navigation=nav,
            communications=CommunicationsPreset.long_range_satellite(),
            depth_range_m=(50, 100),
            max_depth_m=100.0,
            operating_radius_km=8.0,
            total_path_km=15.0,
            duration_hr=3.0,
            speed_ms=2.0,
            battery_reserve_percent=20.0,
            abort_on_comms_loss_min=60.0
        )


def get_navigation_preset(grade: str) -> NavigationPreset:
    """Get navigation preset by grade name."""
    presets = {
        "basic": NavigationPreset(
            grade=NavigationGrade.BASIC,
            imu=IMUPreset.consumer(),
            dvl=DVLPreset(),
            lbl=None,
            expected_drift_percent=2.0,
            expected_cep_m=100.0
        ),
        "tactical": NavigationPreset.tactical_dvl(),
        "precision": NavigationPreset.precision_lbl(),
        "survey": NavigationPreset.survey_grade()
    }
    return presets.get(grade, presets["tactical"])


def get_communications_preset(mode: str) -> CommunicationsPreset:
    """Get communications preset by mode name."""
    presets = {
        "short_range": CommunicationsPreset(
            mode=CommunicationsMode.SHORT_RANGE,
            acoustic_modem=AcousticModemPreset.short_range(),
            relay_buoys=RelayBuoyPreset(num_buoys=1),
            fec_enabled=True
        ),
        "standard": CommunicationsPreset.standard(),
        "long_range": CommunicationsPreset(
            mode=CommunicationsMode.LONG_RANGE,
            acoustic_modem=AcousticModemPreset.long_range(),
            relay_buoys=RelayBuoyPreset(num_buoys=4),
            fec_enabled=True
        ),
        "satellite": CommunicationsPreset.long_range_satellite()
    }
    return presets.get(mode, presets["standard"])


def get_mission_preset(mission_type: str) -> MissionPreset:
    """Get mission preset by type name."""
    presets = {
        "survey": MissionPreset.deep_water_survey(),
        "inspection": MissionPreset.harbor_inspection(),
        "transit": MissionPreset.long_range_transit(),
        "search": MissionPreset(
            mission_type=MissionType.SEARCH,
            navigation=NavigationPreset.tactical_dvl(),
            communications=CommunicationsPreset.standard(),
            depth_range_m=(50, 100),
            total_path_km=10.0,
            duration_hr=2.0
        )
    }
    return presets.get(mission_type, presets["survey"])


def preset_to_dict(preset: Any) -> Dict[str, Any]:
    """Convert any preset dataclass to dictionary."""
    if hasattr(preset, '__dataclass_fields__'):
        result = {}
        for field_name in preset.__dataclass_fields__:
            value = getattr(preset, field_name)
            if hasattr(value, '__dataclass_fields__'):
                result[field_name] = preset_to_dict(value)
            elif isinstance(value, Enum):
                result[field_name] = value.value
            elif isinstance(value, (list, tuple)):
                result[field_name] = list(value)
            else:
                result[field_name] = value
        return result
    return preset


# Export all presets as API-ready dictionaries
NAVIGATION_PRESETS = {
    "basic": preset_to_dict(get_navigation_preset("basic")),
    "tactical": preset_to_dict(get_navigation_preset("tactical")),
    "precision": preset_to_dict(get_navigation_preset("precision")),
    "survey": preset_to_dict(get_navigation_preset("survey"))
}

COMMUNICATIONS_PRESETS = {
    "short_range": preset_to_dict(get_communications_preset("short_range")),
    "standard": preset_to_dict(get_communications_preset("standard")),
    "long_range": preset_to_dict(get_communications_preset("long_range")),
    "satellite": preset_to_dict(get_communications_preset("satellite"))
}

MISSION_PRESETS = {
    "survey": preset_to_dict(get_mission_preset("survey")),
    "inspection": preset_to_dict(get_mission_preset("inspection")),
    "transit": preset_to_dict(get_mission_preset("transit")),
    "search": preset_to_dict(get_mission_preset("search"))
}
