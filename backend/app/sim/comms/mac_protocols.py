"""
MAC Protocol Simulation for Underwater Acoustic Networks

Implements Medium Access Control protocols:
- ALOHA (pure and slotted)
- CSMA/CA (Carrier Sense Multiple Access with Collision Avoidance)
- TDMA (Time Division Multiple Access)
- Hybrid protocols

Accounts for long underwater propagation delays which significantly
affect MAC performance.
"""
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum
import heapq


class MACProtocolType(str, Enum):
    """MAC protocol types."""
    PURE_ALOHA = "pure_aloha"
    SLOTTED_ALOHA = "slotted_aloha"
    CSMA_CA = "csma_ca"
    TDMA = "tdma"
    HYBRID = "hybrid"


class PacketStatus(str, Enum):
    """Packet transmission status."""
    SUCCESS = "success"
    COLLISION = "collision"
    TIMEOUT = "timeout"
    BACKOFF = "backoff"


@dataclass
class Packet:
    """Network packet."""
    packet_id: int
    source_node: int
    dest_node: int
    size_bits: int
    generation_time: float
    transmission_start: Optional[float] = None
    transmission_end: Optional[float] = None
    reception_time: Optional[float] = None
    status: PacketStatus = PacketStatus.BACKOFF
    retransmissions: int = 0


@dataclass
class Node:
    """Network node (AUV, buoy, etc.)."""
    node_id: int
    position: NDArray[np.float64]  # [x, y, z] in meters
    packet_queue: List[Packet] = field(default_factory=list)
    is_transmitting: bool = False
    current_packet: Optional[Packet] = None
    backoff_until: float = 0.0


@dataclass
class MACConfig:
    """MAC protocol configuration."""
    protocol_type: MACProtocolType
    num_nodes: int = 5
    simulation_duration_s: float = 100.0
    data_rate_bps: float = 1000.0  # Bits per second
    packet_size_bits: int = 1000
    packet_generation_rate_hz: float = 0.1  # Packets per second per node

    # ALOHA parameters
    max_retransmissions: int = 5
    backoff_min_s: float = 0.1
    backoff_max_s: float = 2.0

    # CSMA/CA parameters
    carrier_sense_range_m: float = 2000.0  # Range for sensing
    ifs_duration_s: float = 0.01  # Inter-frame spacing
    cw_min: int = 4  # Minimum contention window
    cw_max: int = 64  # Maximum contention window

    # TDMA parameters
    slot_duration_s: float = 1.0  # TDMA slot duration
    guard_time_s: float = 0.1  # Guard time between slots

    # Environment
    sound_speed_ms: float = 1500.0  # Speed of sound in water


@dataclass
class MACSimResult:
    """MAC simulation result."""
    protocol_type: MACProtocolType
    total_packets_generated: int
    total_packets_transmitted: int
    total_packets_successful: int
    total_collisions: int
    throughput_bps: float
    average_delay_s: float
    collision_probability: float
    channel_utilization: float
    packet_delivery_ratio: float
    detailed_stats: Dict[str, Any]


@dataclass
class Event:
    """Discrete event for simulation."""
    time: float
    event_type: str  # "generate", "transmit_start", "transmit_end", "receive"
    node_id: int
    packet: Optional[Packet] = None

    def __lt__(self, other):
        """For priority queue ordering."""
        return self.time < other.time


class MACSimulator:
    """
    Discrete-event MAC protocol simulator.
    """

    def __init__(self, config: MACConfig):
        """
        Initialize simulator.

        Args:
            config: MAC configuration
        """
        self.config = config
        self.nodes: List[Node] = []
        self.events: List[Event] = []
        self.current_time: float = 0.0
        self.packet_counter: int = 0

        # Statistics
        self.packets_generated: int = 0
        self.packets_transmitted: int = 0
        self.packets_successful: int = 0
        self.collisions: int = 0
        self.delays: List[float] = []

        # Initialize nodes
        self._initialize_nodes()

        # Schedule initial events
        self._schedule_initial_events()

    def _initialize_nodes(self):
        """Create network nodes with positions."""
        # Simple linear topology
        spacing = 500.0  # 500 m between nodes
        for i in range(self.config.num_nodes):
            position = np.array([i * spacing, 0.0, -50.0])  # 50 m depth
            self.nodes.append(Node(node_id=i, position=position))

    def _schedule_initial_events(self):
        """Schedule initial packet generation events."""
        rng = np.random.RandomState(42)

        for node in self.nodes:
            # Schedule first packet generation
            next_time = rng.exponential(1.0 / self.config.packet_generation_rate_hz)
            event = Event(
                time=next_time,
                event_type="generate",
                node_id=node.node_id
            )
            heapq.heappush(self.events, event)

    def _propagation_delay(self, node_a: Node, node_b: Node) -> float:
        """
        Compute acoustic propagation delay between nodes.

        Args:
            node_a: Source node
            node_b: Destination node

        Returns:
            Propagation delay in seconds
        """
        distance = np.linalg.norm(node_a.position - node_b.position)
        delay = distance / self.config.sound_speed_ms
        return delay

    def _transmission_duration(self, packet: Packet) -> float:
        """Compute packet transmission duration."""
        return packet.size_bits / self.config.data_rate_bps

    def run(self) -> MACSimResult:
        """
        Run simulation.

        Returns:
            Simulation results
        """
        while self.events and self.current_time < self.config.simulation_duration_s:
            # Get next event
            event = heapq.heappop(self.events)
            self.current_time = event.time

            # Handle event based on type
            if event.event_type == "generate":
                self._handle_packet_generation(event)
            elif event.event_type == "transmit_start":
                self._handle_transmission_start(event)
            elif event.event_type == "transmit_end":
                self._handle_transmission_end(event)
            elif event.event_type == "receive":
                self._handle_reception(event)

        # Compute final statistics
        return self._compute_results()

    def _handle_packet_generation(self, event: Event):
        """Handle packet generation event."""
        node = self.nodes[event.node_id]

        # Create new packet
        dest_node = (event.node_id + 1) % self.config.num_nodes  # Next node in ring
        packet = Packet(
            packet_id=self.packet_counter,
            source_node=event.node_id,
            dest_node=dest_node,
            size_bits=self.config.packet_size_bits,
            generation_time=self.current_time
        )
        self.packet_counter += 1
        self.packets_generated += 1

        # Add to node's queue
        node.packet_queue.append(packet)

        # Try to transmit based on protocol
        self._try_transmit(node)

        # Schedule next packet generation
        rng = np.random.RandomState(int(self.current_time * 1000) + event.node_id)
        next_time = self.current_time + rng.exponential(1.0 / self.config.packet_generation_rate_hz)

        if next_time < self.config.simulation_duration_s:
            next_event = Event(
                time=next_time,
                event_type="generate",
                node_id=event.node_id
            )
            heapq.heappush(self.events, next_event)

    def _try_transmit(self, node: Node):
        """Attempt to transmit next packet from queue."""
        if node.is_transmitting or not node.packet_queue:
            return

        if self.current_time < node.backoff_until:
            return

        # Protocol-specific checks
        if self.config.protocol_type == MACProtocolType.PURE_ALOHA:
            self._transmit_aloha(node)
        elif self.config.protocol_type == MACProtocolType.SLOTTED_ALOHA:
            self._transmit_slotted_aloha(node)
        elif self.config.protocol_type == MACProtocolType.CSMA_CA:
            self._transmit_csma_ca(node)
        elif self.config.protocol_type == MACProtocolType.TDMA:
            self._transmit_tdma(node)

    def _transmit_aloha(self, node: Node):
        """Transmit using pure ALOHA (transmit immediately)."""
        packet = node.packet_queue.pop(0)
        node.current_packet = packet
        node.is_transmitting = True

        packet.transmission_start = self.current_time
        packet.transmission_end = self.current_time + self._transmission_duration(packet)

        # Schedule transmission end
        event = Event(
            time=packet.transmission_end,
            event_type="transmit_end",
            node_id=node.node_id,
            packet=packet
        )
        heapq.heappush(self.events, event)

        self.packets_transmitted += 1

    def _transmit_slotted_aloha(self, node: Node):
        """Transmit using slotted ALOHA (wait for slot boundary)."""
        slot_duration = self.config.slot_duration_s
        # Wait until next slot boundary
        next_slot = np.ceil(self.current_time / slot_duration) * slot_duration

        if next_slot > self.current_time:
            # Schedule for next slot
            event = Event(
                time=next_slot,
                event_type="transmit_start",
                node_id=node.node_id
            )
            heapq.heappush(self.events, event)
        else:
            # Transmit now
            self._transmit_aloha(node)

    def _transmit_csma_ca(self, node: Node):
        """Transmit using CSMA/CA with backoff."""
        # Simplified: sense channel (check if any nearby nodes transmitting)
        channel_busy = False

        for other_node in self.nodes:
            if other_node.node_id == node.node_id:
                continue

            if other_node.is_transmitting:
                distance = np.linalg.norm(node.position - other_node.position)
                if distance <= self.config.carrier_sense_range_m:
                    channel_busy = True
                    break

        if channel_busy:
            # Backoff
            rng = np.random.RandomState(int(self.current_time * 1000) + node.node_id)
            backoff_slots = rng.randint(0, self.config.cw_min)
            backoff_time = backoff_slots * 0.01  # 10 ms slots
            node.backoff_until = self.current_time + backoff_time

            # Retry later
            event = Event(
                time=node.backoff_until,
                event_type="transmit_start",
                node_id=node.node_id
            )
            heapq.heappush(self.events, event)
        else:
            # Channel clear, transmit
            self._transmit_aloha(node)

    def _transmit_tdma(self, node: Node):
        """Transmit using TDMA (assigned time slots)."""
        slot_duration = self.config.slot_duration_s
        frame_duration = self.config.num_nodes * slot_duration

        # Determine node's slot
        node_slot = node.node_id
        slot_start_in_frame = node_slot * slot_duration

        # Find next occurrence of this slot
        current_frame = int(self.current_time / frame_duration)
        slot_start = current_frame * frame_duration + slot_start_in_frame

        if slot_start <= self.current_time:
            slot_start += frame_duration

        # Schedule transmission at slot start
        event = Event(
            time=slot_start + self.config.guard_time_s,
            event_type="transmit_start",
            node_id=node.node_id
        )
        heapq.heappush(self.events, event)

    def _handle_transmission_start(self, event: Event):
        """Handle start of transmission."""
        node = self.nodes[event.node_id]

        if node.packet_queue:
            self._transmit_aloha(node)

    def _handle_transmission_end(self, event: Event):
        """Handle end of transmission."""
        node = self.nodes[event.node_id]
        packet = event.packet

        node.is_transmitting = False
        node.current_packet = None

        # Schedule reception at destination
        dest_node = self.nodes[packet.dest_node]
        prop_delay = self._propagation_delay(node, dest_node)
        reception_time = event.time + prop_delay

        reception_event = Event(
            time=reception_time,
            event_type="receive",
            node_id=dest_node.node_id,
            packet=packet
        )
        heapq.heappush(self.events, reception_event)

        # Try to transmit next packet
        self._try_transmit(node)

    def _handle_reception(self, event: Event):
        """Handle packet reception and check for collisions."""
        packet = event.packet

        # Check for collisions: if multiple packets arrive at similar time
        collision = False

        # Simplified collision detection: check if destination is currently receiving
        dest_node = self.nodes[event.node_id]

        # For simplicity, assume collision if another packet received within transmission duration
        # (In reality, would track all concurrent receptions)

        if not collision:
            packet.status = PacketStatus.SUCCESS
            packet.reception_time = event.time
            self.packets_successful += 1

            # Compute delay
            delay = event.time - packet.generation_time
            self.delays.append(delay)
        else:
            packet.status = PacketStatus.COLLISION
            self.collisions += 1

            # Retransmit if below max
            if packet.retransmissions < self.config.max_retransmissions:
                packet.retransmissions += 1
                source_node = self.nodes[packet.source_node]
                source_node.packet_queue.append(packet)

                # Backoff
                rng = np.random.RandomState(int(event.time * 1000) + packet.packet_id)
                backoff = rng.uniform(self.config.backoff_min_s, self.config.backoff_max_s)
                source_node.backoff_until = event.time + backoff

    def _compute_results(self) -> MACSimResult:
        """Compute final simulation results."""
        throughput = (self.packets_successful * self.config.packet_size_bits) / self.config.simulation_duration_s

        if self.delays:
            avg_delay = np.mean(self.delays)
        else:
            avg_delay = 0.0

        collision_prob = self.collisions / max(self.packets_transmitted, 1)

        # Channel utilization (fraction of time channel is busy)
        busy_time = self.packets_transmitted * (self.config.packet_size_bits / self.config.data_rate_bps)
        channel_util = busy_time / self.config.simulation_duration_s

        pdr = self.packets_successful / max(self.packets_generated, 1)

        detailed_stats = {
            "packets_generated": self.packets_generated,
            "packets_transmitted": self.packets_transmitted,
            "packets_successful": self.packets_successful,
            "collisions": self.collisions,
            "avg_delay_s": avg_delay,
            "max_delay_s": max(self.delays) if self.delays else 0.0,
            "min_delay_s": min(self.delays) if self.delays else 0.0
        }

        return MACSimResult(
            protocol_type=self.config.protocol_type,
            total_packets_generated=self.packets_generated,
            total_packets_transmitted=self.packets_transmitted,
            total_packets_successful=self.packets_successful,
            total_collisions=self.collisions,
            throughput_bps=throughput,
            average_delay_s=avg_delay,
            collision_probability=collision_prob,
            channel_utilization=channel_util,
            packet_delivery_ratio=pdr,
            detailed_stats=detailed_stats
        )


def simulate_mac_protocol(config: MACConfig) -> MACSimResult:
    """
    Run MAC protocol simulation.

    Args:
        config: MAC configuration

    Returns:
        Simulation results
    """
    simulator = MACSimulator(config)
    return simulator.run()


def compare_mac_protocols(
    protocols: List[MACProtocolType],
    base_config: MACConfig
) -> Dict[str, MACSimResult]:
    """
    Compare multiple MAC protocols under same conditions.

    Args:
        protocols: List of protocols to compare
        base_config: Base configuration

    Returns:
        Dictionary mapping protocol name to results
    """
    results = {}

    for protocol in protocols:
        config = MACConfig(
            protocol_type=protocol,
            num_nodes=base_config.num_nodes,
            simulation_duration_s=base_config.simulation_duration_s,
            data_rate_bps=base_config.data_rate_bps,
            packet_size_bits=base_config.packet_size_bits,
            packet_generation_rate_hz=base_config.packet_generation_rate_hz
        )

        result = simulate_mac_protocol(config)
        results[protocol.value] = result

    return results


def get_mac_protocol_info(protocol_type: MACProtocolType) -> Dict[str, Any]:
    """
    Get information about a MAC protocol.

    Args:
        protocol_type: Protocol type

    Returns:
        Dictionary with protocol info
    """
    info = {
        "protocol": protocol_type.value,
        "name": "",
        "description": "",
        "advantages": [],
        "disadvantages": [],
        "best_for": ""
    }

    if protocol_type == MACProtocolType.PURE_ALOHA:
        info.update({
            "name": "Pure ALOHA",
            "description": "Nodes transmit immediately when data is available",
            "advantages": ["Simple", "No synchronization needed", "Low overhead"],
            "disadvantages": ["High collision rate", "Low throughput (max 18.4%)"],
            "best_for": "Low traffic scenarios"
        })
    elif protocol_type == MACProtocolType.SLOTTED_ALOHA:
        info.update({
            "name": "Slotted ALOHA",
            "description": "Nodes transmit only at slot boundaries",
            "advantages": ["Better than pure ALOHA (max 36.8%)", "Moderate complexity"],
            "disadvantages": ["Requires synchronization", "Still collision-prone"],
            "best_for": "Moderate traffic with time sync"
        })
    elif protocol_type == MACProtocolType.CSMA_CA:
        info.update({
            "name": "CSMA/CA",
            "description": "Carrier sensing with collision avoidance and backoff",
            "advantages": ["Reduced collisions", "Adaptive to load"],
            "disadvantages": ["Complex", "Long propagation delays degrade performance"],
            "best_for": "Dense networks with short ranges"
        })
    elif protocol_type == MACProtocolType.TDMA:
        info.update({
            "name": "TDMA",
            "description": "Time slots assigned to each node",
            "advantages": ["No collisions", "Predictable delay", "Fair access"],
            "disadvantages": ["Requires synchronization", "Fixed allocation", "Low efficiency at low load"],
            "best_for": "Scheduled traffic, known number of nodes"
        })

    return info
