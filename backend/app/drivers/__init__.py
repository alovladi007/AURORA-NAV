# Hardware drivers for real-world AUV integration
# These drivers replace simulation endpoints with actual hardware interfaces

from .base import (
    SensorDriver,
    SensorConfig,
    SensorType,
    SimulatedSensor,
    SerialSensorDriver,
    EthernetSensorDriver,
)

from .dvl import (
    TeledyneDVL,
    NortekDVL,
    LinkQuestDVL,
    SimulatedDVL,
)

from .ins import (
    PhinsINS,
    SBGEllipse,
    KVH1750,
    SimulatedINS,
)

from .acoustic_modem import (
    EvoLogicsModem,
    LinkQuestModem,
    TeledyneBenthosModem,
    SimulatedAcousticModem,
)

from .sensor_manager import (
    SensorManager,
    SensorManagerConfig,
    OperationMode,
    create_sensor_manager,
)

__all__ = [
    # Base classes
    "SensorDriver",
    "SensorConfig",
    "SensorType",
    "SimulatedSensor",
    "SerialSensorDriver",
    "EthernetSensorDriver",
    # DVL drivers
    "TeledyneDVL",
    "NortekDVL",
    "LinkQuestDVL",
    "SimulatedDVL",
    # INS drivers
    "PhinsINS",
    "SBGEllipse",
    "KVH1750",
    "SimulatedINS",
    # Acoustic modem drivers
    "EvoLogicsModem",
    "LinkQuestModem",
    "TeledyneBenthosModem",
    "SimulatedAcousticModem",
    # Sensor manager
    "SensorManager",
    "SensorManagerConfig",
    "OperationMode",
    "create_sensor_manager",
]
