"""
RF Relay Buoy Model

Models a surface gateway buoy that relays communications between:
- Underwater: Acoustic link to AUV
- Surface: RF link to satellite/shore station

Simulates end-to-end latency, throughput, and reliability for
AUV → Buoy → Satellite/Shore communications chain.
"""
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum
import heapq

from app.sim.comms.link_budget import (
    calculate_acoustic_link_budget,
    calculate_rf_link_budget,
    AcousticLinkParams,
    RFLinkParams
)


class PacketPriority(str, Enum):
    """Packet priority levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class RelayPacket:
    """Packet being relayed through buoy."""
    packet_id: int
    source: str  # "auv", "shore"
    destination: str  # "auv", "shore"
    size_bytes: int
    priority: PacketPriority
    arrival_time: float
    departure_time: Optional[float] = None
    total_latency: Optional[float] = None


@dataclass
class BuoyConfig:
    """RF relay buoy configuration."""
    # Position
    position: NDArray[np.float64] = field(default_factory=lambda: np.array([0.0, 0.0, 0.0]))

    # Acoustic link (buoy to AUV)
    acoustic_range_m: float = 1000.0
    acoustic_frequency_khz: float = 25.0
    acoustic_data_rate_bps: float = 1000.0

    # RF link (buoy to satellite/shore)
    rf_range_km: float = 500.0  # To satellite
    rf_frequency_ghz: float = 2.4
    rf_data_rate_bps: float = 1e6  # 1 Mbps

    # Buffer and queueing
    buffer_size_bytes: int = 100000  # 100 KB buffer
    queue_discipline: str = "priority"  # "fifo", "priority"

    # Processing delays
    processing_delay_ms: float = 10.0  # Packet processing overhead
    retransmission_timeout_s: float = 5.0


@dataclass
class LinkStatus:
    """Status of a communication link."""
    is_available: bool
    snr_db: float
    data_rate_bps: float
    packet_error_rate: float
    link_budget_margin_db: float


@dataclass
class BuoyState:
    """Current state of relay buoy."""
    current_time: float = 0.0
    uplink_queue: List[RelayPacket] = field(default_factory=list)  # AUV → Shore
    downlink_queue: List[RelayPacket] = field(default_factory=list)  # Shore → AUV
    buffer_occupancy_bytes: int = 0

    # Link states
    acoustic_link_status: Optional[LinkStatus] = None
    rf_link_status: Optional[LinkStatus] = None

    # Statistics
    packets_received: int = 0
    packets_transmitted: int = 0
    packets_dropped: int = 0
    total_delay_sum: float = 0.0


class RFRelayBuoy:
    """
    Simulates RF relay buoy operations.

    Handles queueing, buffering, and transmission scheduling for
    bidirectional relay between underwater and surface domains.
    """

    def __init__(self, config: BuoyConfig):
        """
        Initialize relay buoy.

        Args:
            config: Buoy configuration
        """
        self.config = config
        self.state = BuoyState()

        # Initialize link status
        self._update_link_status()

        # Event queue for discrete-event simulation
        self.events: List[Tuple[float, str, Any]] = []
        self.packet_counter = 0

    def _update_link_status(self):
        """Update status of acoustic and RF links based on link budgets."""
        # Acoustic link
        acoustic_params = AcousticLinkParams(
            range_m=self.config.acoustic_range_m,
            frequency_khz=self.config.acoustic_frequency_khz,
            bandwidth_hz=self.config.acoustic_data_rate_bps  # Simplified
        )
        acoustic_budget = calculate_acoustic_link_budget(acoustic_params)

        self.state.acoustic_link_status = LinkStatus(
            is_available=acoustic_budget.fade_margin_db > 0,
            snr_db=acoustic_budget.snr_db,
            data_rate_bps=self.config.acoustic_data_rate_bps,
            packet_error_rate=self._ber_to_per(1e-3, 1000),  # Assume BER=10^-3, 1000 bit packets
            link_budget_margin_db=acoustic_budget.fade_margin_db
        )

        # RF link
        rf_params = RFLinkParams(
            range_km=self.config.rf_range_km,
            frequency_ghz=self.config.rf_frequency_ghz,
            bandwidth_hz=self.config.rf_data_rate_bps  # Simplified
        )
        rf_budget = calculate_rf_link_budget(rf_params)

        self.state.rf_link_status = LinkStatus(
            is_available=rf_budget.fade_margin_db > 0,
            snr_db=rf_budget.snr_db,
            data_rate_bps=self.config.rf_data_rate_bps,
            packet_error_rate=self._ber_to_per(1e-6, 1000),  # Better BER for RF
            link_budget_margin_db=rf_budget.fade_margin_db
        )

    def _ber_to_per(self, ber: float, packet_size_bits: int) -> float:
        """Convert BER to packet error rate."""
        return 1.0 - (1.0 - ber) ** packet_size_bits

    def receive_packet(
        self,
        source: str,
        destination: str,
        size_bytes: int,
        priority: PacketPriority = PacketPriority.MEDIUM
    ) -> bool:
        """
        Receive packet at buoy.

        Args:
            source: Packet source ("auv" or "shore")
            destination: Packet destination ("auv" or "shore")
            size_bytes: Packet size in bytes
            priority: Packet priority

        Returns:
            True if packet accepted, False if buffer full
        """
        # Check buffer space
        if self.state.buffer_occupancy_bytes + size_bytes > self.config.buffer_size_bytes:
            self.state.packets_dropped += 1
            return False

        # Create packet
        packet = RelayPacket(
            packet_id=self.packet_counter,
            source=source,
            destination=destination,
            size_bytes=size_bytes,
            priority=priority,
            arrival_time=self.state.current_time
        )
        self.packet_counter += 1

        # Add to appropriate queue
        if destination == "shore":
            self.state.uplink_queue.append(packet)
        else:
            self.state.downlink_queue.append(packet)

        self.state.buffer_occupancy_bytes += size_bytes
        self.state.packets_received += 1

        # Sort queue if priority-based
        if self.config.queue_discipline == "priority":
            self._sort_queue_by_priority()

        return True

    def _sort_queue_by_priority(self):
        """Sort queues by priority."""
        priority_order = {
            PacketPriority.CRITICAL: 0,
            PacketPriority.HIGH: 1,
            PacketPriority.MEDIUM: 2,
            PacketPriority.LOW: 3
        }

        self.state.uplink_queue.sort(key=lambda p: priority_order[p.priority])
        self.state.downlink_queue.sort(key=lambda p: priority_order[p.priority])

    def transmit_next_packet(self) -> Optional[RelayPacket]:
        """
        Transmit next packet from queue.

        Returns:
            Transmitted packet, or None if no packets or link unavailable
        """
        # Determine which queue to serve (simple round-robin or priority)
        packet = None

        # Try uplink first (AUV → Shore)
        if self.state.uplink_queue and self.state.rf_link_status.is_available:
            packet = self.state.uplink_queue.pop(0)
            transmission_time = (packet.size_bytes * 8) / self.config.rf_data_rate_bps

        # If no uplink, try downlink (Shore → AUV)
        elif self.state.downlink_queue and self.state.acoustic_link_status.is_available:
            packet = self.state.downlink_queue.pop(0)
            transmission_time = (packet.size_bytes * 8) / self.config.acoustic_data_rate_bps

        else:
            return None

        if packet:
            # Processing delay
            processing_delay = self.config.processing_delay_ms / 1000.0

            # Total latency
            packet.departure_time = self.state.current_time + transmission_time + processing_delay
            packet.total_latency = packet.departure_time - packet.arrival_time

            self.state.buffer_occupancy_bytes -= packet.size_bytes
            self.state.packets_transmitted += 1
            self.state.total_delay_sum += packet.total_latency

        return packet

    def simulate_traffic(
        self,
        duration_s: float,
        uplink_packet_rate_hz: float = 0.5,
        downlink_packet_rate_hz: float = 0.2,
        packet_size_bytes: int = 1000
    ) -> Dict[str, Any]:
        """
        Simulate traffic through buoy over a duration.

        Args:
            duration_s: Simulation duration
            uplink_packet_rate_hz: Packet arrival rate from AUV
            downlink_packet_rate_hz: Packet arrival rate from shore
            packet_size_bytes: Average packet size

        Returns:
            Simulation results
        """
        rng = np.random.RandomState(42)

        # Generate packet arrival events
        current_time = 0.0
        latencies_uplink = []
        latencies_downlink = []

        while current_time < duration_s:
            self.state.current_time = current_time

            # Uplink packet arrival
            if rng.random() < uplink_packet_rate_hz * 0.01:  # 10 ms time steps
                success = self.receive_packet(
                    source="auv",
                    destination="shore",
                    size_bytes=packet_size_bytes,
                    priority=PacketPriority.MEDIUM
                )

            # Downlink packet arrival
            if rng.random() < downlink_packet_rate_hz * 0.01:
                success = self.receive_packet(
                    source="shore",
                    destination="auv",
                    size_bytes=packet_size_bytes,
                    priority=PacketPriority.MEDIUM
                )

            # Try to transmit packets
            packet = self.transmit_next_packet()
            if packet:
                if packet.destination == "shore":
                    latencies_uplink.append(packet.total_latency)
                else:
                    latencies_downlink.append(packet.total_latency)

            current_time += 0.01  # 10 ms time step

        # Compute statistics
        avg_latency_uplink = np.mean(latencies_uplink) if latencies_uplink else 0.0
        avg_latency_downlink = np.mean(latencies_downlink) if latencies_downlink else 0.0
        avg_latency_total = np.mean(latencies_uplink + latencies_downlink) if (latencies_uplink + latencies_downlink) else 0.0

        throughput_uplink_bps = (len(latencies_uplink) * packet_size_bytes * 8) / duration_s
        throughput_downlink_bps = (len(latencies_downlink) * packet_size_bytes * 8) / duration_s

        packet_delivery_ratio = self.state.packets_transmitted / max(self.state.packets_received, 1)
        packet_drop_ratio = self.state.packets_dropped / max(self.state.packets_received, 1)

        return {
            "simulation_duration_s": duration_s,
            "packets_received": self.state.packets_received,
            "packets_transmitted": self.state.packets_transmitted,
            "packets_dropped": self.state.packets_dropped,
            "packet_delivery_ratio": float(packet_delivery_ratio),
            "packet_drop_ratio": float(packet_drop_ratio),
            "latency": {
                "uplink_avg_ms": float(avg_latency_uplink * 1000.0),
                "downlink_avg_ms": float(avg_latency_downlink * 1000.0),
                "total_avg_ms": float(avg_latency_total * 1000.0),
                "uplink_max_ms": float(max(latencies_uplink) * 1000.0) if latencies_uplink else 0.0,
                "downlink_max_ms": float(max(latencies_downlink) * 1000.0) if latencies_downlink else 0.0
            },
            "throughput": {
                "uplink_bps": float(throughput_uplink_bps),
                "uplink_kbps": float(throughput_uplink_bps / 1000.0),
                "downlink_bps": float(throughput_downlink_bps),
                "downlink_kbps": float(throughput_downlink_bps / 1000.0)
            },
            "link_status": {
                "acoustic": {
                    "available": bool(self.state.acoustic_link_status.is_available),
                    "snr_db": float(self.state.acoustic_link_status.snr_db),
                    "margin_db": float(self.state.acoustic_link_status.link_budget_margin_db)
                },
                "rf": {
                    "available": bool(self.state.rf_link_status.is_available),
                    "snr_db": float(self.state.rf_link_status.snr_db),
                    "margin_db": float(self.state.rf_link_status.link_budget_margin_db)
                }
            },
            "buffer": {
                "max_size_bytes": self.config.buffer_size_bytes,
                "max_size_kb": self.config.buffer_size_bytes / 1000.0,
                "final_occupancy_bytes": self.state.buffer_occupancy_bytes,
                "final_occupancy_kb": self.state.buffer_occupancy_bytes / 1000.0
            }
        }


def end_to_end_latency_breakdown(buoy_config: BuoyConfig) -> Dict[str, Any]:
    """
    Compute end-to-end latency breakdown for AUV → Buoy → Shore path.

    Args:
        buoy_config: Buoy configuration

    Returns:
        Dictionary with latency components
    """
    # Acoustic propagation delay
    acoustic_prop_delay_ms = (buoy_config.acoustic_range_m / 1500.0) * 1000.0

    # Acoustic transmission delay (for 1000 byte packet)
    packet_size_bits = 1000 * 8
    acoustic_tx_delay_ms = (packet_size_bits / buoy_config.acoustic_data_rate_bps) * 1000.0

    # Buoy processing delay
    buoy_processing_ms = buoy_config.processing_delay_ms

    # RF propagation delay (to satellite)
    # Speed of light: 3e8 m/s
    rf_prop_delay_ms = (buoy_config.rf_range_km * 1000.0 / 3e8) * 1000.0

    # RF transmission delay
    rf_tx_delay_ms = (packet_size_bits / buoy_config.rf_data_rate_bps) * 1000.0

    # Total end-to-end latency
    total_latency_ms = (
        acoustic_prop_delay_ms +
        acoustic_tx_delay_ms +
        buoy_processing_ms +
        rf_prop_delay_ms +
        rf_tx_delay_ms
    )

    return {
        "components_ms": {
            "acoustic_propagation": float(acoustic_prop_delay_ms),
            "acoustic_transmission": float(acoustic_tx_delay_ms),
            "buoy_processing": float(buoy_processing_ms),
            "rf_propagation": float(rf_prop_delay_ms),
            "rf_transmission": float(rf_tx_delay_ms)
        },
        "total_latency_ms": float(total_latency_ms),
        "total_latency_s": float(total_latency_ms / 1000.0),
        "meets_250ms_target": bool(total_latency_ms < 250.0),
        "dominant_component": max(
            [
                ("acoustic_propagation", acoustic_prop_delay_ms),
                ("acoustic_transmission", acoustic_tx_delay_ms),
                ("buoy_processing", buoy_processing_ms),
                ("rf_propagation", rf_prop_delay_ms),
                ("rf_transmission", rf_tx_delay_ms)
            ],
            key=lambda x: x[1]
        )[0]
    }
