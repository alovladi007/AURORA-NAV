# Hardware drivers for real-world AUV integration
# These drivers replace simulation endpoints with actual hardware interfaces

from .acoustic_modem import (
    EvoLogicsModem,
    LinkQuestModem,
    SimulatedAcousticModem,
    TeledyneBenthosModem,
)
from .base import (
    EthernetSensorDriver,
    SensorConfig,
    SensorDriver,
    SensorType,
    SerialSensorDriver,
    SimulatedSensor,
)
from .dvl import (
    LinkQuestDVL,
    NortekDVL,
    SimulatedDVL,
    TeledyneDVL,
)
from .ins import (
    KVH1750,
    PhinsINS,
    SBGEllipse,
    SimulatedINS,
)
from .sensor_manager import (
    OperationMode,
    SensorManager,
    SensorManagerConfig,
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
