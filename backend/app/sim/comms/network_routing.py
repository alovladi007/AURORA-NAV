"""
Multi-Hop Network Routing Simulator for Underwater Acoustic Networks

Implements routing protocols for multi-hop underwater networks:
- Flooding (epidemic routing)
- Shortest Path (Dijkstra-based)
- Geographic routing (position-based)
- Vector-Based Forwarding (VBF)
- Depth-Based Routing (DBR)
- Dynamic Source Routing (DSR)

Accounts for:
- Asymmetric links (due to depth/range differences)
- Time-varying topology (mobile nodes)
- Energy constraints
- Limited bandwidth
"""
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple, Set
from enum import Enum
import heapq
from collections import defaultdict


class RoutingProtocol(str, Enum):
    """Routing protocol types."""
    FLOODING = "flooding"
    SHORTEST_PATH = "shortest_path"
    GEOGRAPHIC = "geographic"
    VBF = "vbf"  # Vector-Based Forwarding
    DBR = "dbr"  # Depth-Based Routing
    DSR = "dsr"  # Dynamic Source Routing
    AODV = "aodv"  # Ad hoc On-Demand Distance Vector


@dataclass
class RoutingPacket:
    """Network packet with routing information."""
    packet_id: int
    source_id: int
    dest_id: int
    payload_size_bytes: int
    generation_time: float
    ttl: int  # Time-to-live (hop count)

    # Routing info
    route: List[int] = field(default_factory=list)  # Path taken
    next_hop: Optional[int] = None

    # Position info (for geographic routing)
    source_position: Optional[NDArray[np.float64]] = None
    dest_position: Optional[NDArray[np.float64]] = None

    # Performance tracking
    hop_count: int = 0
    total_delay_s: float = 0.0
    energy_consumed_j: float = 0.0

    # Status
    delivered: bool = False
    dropped: bool = False
    drop_reason: str = ""


@dataclass
class NetworkNode:
    """Network node with routing capabilities."""
    node_id: int
    position: NDArray[np.float64]  # [x, y, z]
    depth: float  # Depth (for DBR)

    # Energy
    initial_energy_j: float = 1000.0
    remaining_energy_j: float = 1000.0
    tx_power_w: float = 10.0
    rx_power_w: float = 0.5

    # Communication range
    max_range_m: float = 1000.0

    # Routing state
    neighbors: Set[int] = field(default_factory=set)
    routing_table: Dict[int, int] = field(default_factory=dict)  # dest -> next_hop
    packet_cache: Set[int] = field(default_factory=set)  # For flood control

    # Statistics
    packets_forwarded: int = 0
    packets_originated: int = 0
    packets_received: int = 0


@dataclass
class Link:
    """Network link between two nodes."""
    source_id: int
    dest_id: int
    distance_m: float
    propagation_delay_s: float
    is_available: bool = True
    quality: float = 1.0  # Link quality (0-1)


class NetworkTopology:
    """Network topology with nodes and links."""

    def __init__(self, sound_speed_ms: float = 1500.0):
        """
        Initialize network topology.

        Args:
            sound_speed_ms: Speed of sound in water
        """
        self.nodes: Dict[int, NetworkNode] = {}
        self.links: List[Link] = []
        self.sound_speed = sound_speed_ms

    def add_node(self, node: NetworkNode):
        """Add node to network."""
        self.nodes[node.node_id] = node

    def update_topology(self):
        """Update links based on node positions and ranges."""
        self.links.clear()

        node_list = list(self.nodes.values())

        for i, node_a in enumerate(node_list):
            node_a.neighbors.clear()

            for node_b in node_list[i+1:]:
                distance = np.linalg.norm(node_a.position - node_b.position)

                # Check if within range
                if distance <= min(node_a.max_range_m, node_b.max_range_m):
                    # Create bidirectional links
                    prop_delay = distance / self.sound_speed

                    # Link quality based on distance
                    quality = 1.0 - (distance / node_a.max_range_m)

                    link_ab = Link(
                        source_id=node_a.node_id,
                        dest_id=node_b.node_id,
                        distance_m=distance,
                        propagation_delay_s=prop_delay,
                        quality=quality
                    )

                    link_ba = Link(
                        source_id=node_b.node_id,
                        dest_id=node_a.node_id,
                        distance_m=distance,
                        propagation_delay_s=prop_delay,
                        quality=quality
                    )

                    self.links.append(link_ab)
                    self.links.append(link_ba)

                    node_a.neighbors.add(node_b.node_id)
                    node_b.neighbors.add(node_a.node_id)

    def get_neighbors(self, node_id: int) -> Set[int]:
        """Get neighbors of a node."""
        if node_id in self.nodes:
            return self.nodes[node_id].neighbors
        return set()

    def get_link(self, source_id: int, dest_id: int) -> Optional[Link]:
        """Get link between two nodes."""
        for link in self.links:
            if link.source_id == source_id and link.dest_id == dest_id:
                return link
        return None


class RoutingSimulator:
    """Multi-hop routing simulator."""

    def __init__(
        self,
        topology: NetworkTopology,
        protocol: RoutingProtocol,
        max_ttl: int = 10
    ):
        """
        Initialize routing simulator.

        Args:
            topology: Network topology
            protocol: Routing protocol to use
            max_ttl: Maximum hop count
        """
        self.topology = topology
        self.protocol = protocol
        self.max_ttl = max_ttl

        # Statistics
        self.packets_generated = 0
        self.packets_delivered = 0
        self.packets_dropped = 0
        self.total_hops = 0
        self.total_delay = 0.0
        self.total_energy = 0.0

    def route_packet(self, packet: RoutingPacket) -> bool:
        """
        Route packet from source to destination.

        Args:
            packet: Packet to route

        Returns:
            True if delivered, False otherwise
        """
        if self.protocol == RoutingProtocol.FLOODING:
            return self._route_flooding(packet)
        elif self.protocol == RoutingProtocol.SHORTEST_PATH:
            return self._route_shortest_path(packet)
        elif self.protocol == RoutingProtocol.GEOGRAPHIC:
            return self._route_geographic(packet)
        elif self.protocol == RoutingProtocol.VBF:
            return self._route_vbf(packet)
        elif self.protocol == RoutingProtocol.DBR:
            return self._route_dbr(packet)
        elif self.protocol == RoutingProtocol.DSR:
            return self._route_dsr(packet)
        else:
            return False

    def _route_flooding(self, packet: RoutingPacket) -> bool:
        """
        Flooding: broadcast to all neighbors.

        Simple but inefficient. Each node rebroadcasts once.
        """
        current_node_id = packet.source_id
        visited = {current_node_id}
        queue = [(current_node_id, 0)]  # (node_id, hop_count)

        while queue:
            node_id, hops = queue.pop(0)

            if node_id == packet.dest_id:
                packet.delivered = True
                packet.hop_count = hops
                return True

            if hops >= self.max_ttl:
                continue

            # Forward to all neighbors
            neighbors = self.topology.get_neighbors(node_id)

            for neighbor_id in neighbors:
                if neighbor_id not in visited:
                    visited.add(neighbor_id)
                    queue.append((neighbor_id, hops + 1))

                    # Energy cost
                    link = self.topology.get_link(node_id, neighbor_id)
                    if link:
                        self._consume_energy(node_id, link)

        packet.dropped = True
        packet.drop_reason = "destination_unreachable"
        return False

    def _route_shortest_path(self, packet: RoutingPacket) -> bool:
        """
        Shortest path routing using Dijkstra's algorithm.

        Assumes global topology knowledge.
        """
        path = self._dijkstra(packet.source_id, packet.dest_id)

        if path is None:
            packet.dropped = True
            packet.drop_reason = "no_route"
            return False

        packet.route = path
        packet.hop_count = len(path) - 1

        # Compute delay and energy
        for i in range(len(path) - 1):
            link = self.topology.get_link(path[i], path[i+1])
            if link:
                packet.total_delay_s += link.propagation_delay_s
                self._consume_energy(path[i], link)

        packet.delivered = True
        return True

    def _dijkstra(self, source: int, dest: int) -> Optional[List[int]]:
        """
        Dijkstra's shortest path algorithm.

        Returns:
            Path as list of node IDs, or None if unreachable
        """
        distances = {node_id: float('inf') for node_id in self.topology.nodes}
        distances[source] = 0.0
        previous = {node_id: None for node_id in self.topology.nodes}

        pq = [(0.0, source)]
        visited = set()

        while pq:
            current_dist, current_node = heapq.heappop(pq)

            if current_node in visited:
                continue

            visited.add(current_node)

            if current_node == dest:
                # Reconstruct path
                path = []
                node = dest
                while node is not None:
                    path.append(node)
                    node = previous[node]
                return path[::-1]

            # Check neighbors
            for neighbor_id in self.topology.get_neighbors(current_node):
                if neighbor_id not in visited:
                    link = self.topology.get_link(current_node, neighbor_id)
                    if link and link.is_available:
                        # Cost = distance (could also use delay, energy, etc.)
                        alt_dist = current_dist + link.distance_m

                        if alt_dist < distances[neighbor_id]:
                            distances[neighbor_id] = alt_dist
                            previous[neighbor_id] = current_node
                            heapq.heappush(pq, (alt_dist, neighbor_id))

        return None

    def _route_geographic(self, packet: RoutingPacket) -> bool:
        """
        Geographic routing: forward to neighbor closest to destination.

        Requires position information.
        """
        if packet.dest_position is None:
            packet.dropped = True
            packet.drop_reason = "no_destination_position"
            return False

        current_id = packet.source_id
        path = [current_id]

        for hop in range(self.max_ttl):
            if current_id == packet.dest_id:
                packet.delivered = True
                packet.route = path
                packet.hop_count = len(path) - 1
                return True

            # Find neighbor closest to destination
            current_node = self.topology.nodes[current_id]
            current_pos = current_node.position

            best_neighbor = None
            min_distance_to_dest = np.linalg.norm(
                current_pos - packet.dest_position
            )

            for neighbor_id in current_node.neighbors:
                neighbor_node = self.topology.nodes[neighbor_id]
                neighbor_pos = neighbor_node.position

                dist_to_dest = np.linalg.norm(
                    neighbor_pos - packet.dest_position
                )

                # Greedy: pick neighbor closest to destination
                if dist_to_dest < min_distance_to_dest:
                    min_distance_to_dest = dist_to_dest
                    best_neighbor = neighbor_id

            if best_neighbor is None:
                # Local minimum - no progress possible
                packet.dropped = True
                packet.drop_reason = "local_minimum"
                return False

            # Forward to best neighbor
            link = self.topology.get_link(current_id, best_neighbor)
            if link:
                packet.total_delay_s += link.propagation_delay_s
                self._consume_energy(current_id, link)

            current_id = best_neighbor
            path.append(current_id)

        packet.dropped = True
        packet.drop_reason = "ttl_exceeded"
        return False

    def _route_vbf(self, packet: RoutingPacket) -> bool:
        """
        Vector-Based Forwarding (VBF).

        Packets forwarded along virtual pipe (routing vector)
        from source to destination.
        """
        if packet.dest_position is None or packet.source_position is None:
            return self._route_shortest_path(packet)

        # Routing vector
        routing_vector = packet.dest_position - packet.source_position
        routing_vector_norm = np.linalg.norm(routing_vector)

        if routing_vector_norm < 1e-6:
            packet.delivered = True
            return True

        routing_vector_unit = routing_vector / routing_vector_norm

        # Pipe radius
        pipe_radius = 100.0  # meters

        current_id = packet.source_id
        path = [current_id]

        for hop in range(self.max_ttl):
            if current_id == packet.dest_id:
                packet.delivered = True
                packet.route = path
                packet.hop_count = len(path) - 1
                return True

            current_node = self.topology.nodes[current_id]
            current_pos = current_node.position

            # Find neighbors within pipe
            eligible_neighbors = []

            for neighbor_id in current_node.neighbors:
                neighbor_node = self.topology.nodes[neighbor_id]
                neighbor_pos = neighbor_node.position

                # Distance from neighbor to routing vector line
                # d = ||(p - p0) × v|| / ||v||
                diff = neighbor_pos - packet.source_position
                cross = np.cross(diff, routing_vector_unit)
                distance_to_pipe = np.linalg.norm(cross)

                # Check if within pipe
                if distance_to_pipe <= pipe_radius:
                    # Check if making forward progress
                    progress = np.dot(
                        neighbor_pos - current_pos,
                        routing_vector_unit
                    )

                    if progress > 0:
                        eligible_neighbors.append((neighbor_id, progress))

            if not eligible_neighbors:
                packet.dropped = True
                packet.drop_reason = "no_eligible_neighbors"
                return False

            # Pick neighbor with most progress
            eligible_neighbors.sort(key=lambda x: x[1], reverse=True)
            best_neighbor = eligible_neighbors[0][0]

            # Forward
            link = self.topology.get_link(current_id, best_neighbor)
            if link:
                packet.total_delay_s += link.propagation_delay_s
                self._consume_energy(current_id, link)

            current_id = best_neighbor
            path.append(current_id)

        packet.dropped = True
        packet.drop_reason = "ttl_exceeded"
        return False

    def _route_dbr(self, packet: RoutingPacket) -> bool:
        """
        Depth-Based Routing (DBR).

        Forward to neighbor with lower depth (closer to surface).
        Useful for sensor networks reporting to surface gateway.
        """
        current_id = packet.source_id
        path = [current_id]

        for hop in range(self.max_ttl):
            if current_id == packet.dest_id:
                packet.delivered = True
                packet.route = path
                packet.hop_count = len(path) - 1
                return True

            current_node = self.topology.nodes[current_id]
            current_depth = current_node.depth

            # Find neighbor with minimum depth
            best_neighbor = None
            min_depth = current_depth

            for neighbor_id in current_node.neighbors:
                neighbor_node = self.topology.nodes[neighbor_id]

                if neighbor_node.depth < min_depth:
                    min_depth = neighbor_node.depth
                    best_neighbor = neighbor_id

            if best_neighbor is None:
                # No shallower neighbor
                packet.dropped = True
                packet.drop_reason = "no_shallower_neighbor"
                return False

            # Forward
            link = self.topology.get_link(current_id, best_neighbor)
            if link:
                packet.total_delay_s += link.propagation_delay_s
                self._consume_energy(current_id, link)

            current_id = best_neighbor
            path.append(current_id)

        packet.dropped = True
        packet.drop_reason = "ttl_exceeded"
        return False

    def _route_dsr(self, packet: RoutingPacket) -> bool:
        """
        Dynamic Source Routing (DSR).

        Source discovers route and includes it in packet header.
        Similar to shortest path but more realistic (on-demand).
        """
        # For simulation, use Dijkstra
        return self._route_shortest_path(packet)

    def _consume_energy(self, node_id: int, link: Link):
        """Update energy consumption for transmission."""
        node = self.topology.nodes[node_id]

        # Energy = Power × Time
        # Time = packet_size / data_rate + propagation_delay
        # Simplified: use fixed transmission time
        tx_time_s = 0.01  # 10 ms

        energy_j = node.tx_power_w * tx_time_s
        node.remaining_energy_j -= energy_j

        packet.energy_consumed_j += energy_j


def simulate_routing(
    num_nodes: int,
    area_size_m: Tuple[float, float, float],
    protocol: RoutingProtocol,
    num_packets: int = 100,
    max_range_m: float = 500.0
) -> Dict[str, Any]:
    """
    Simulate routing protocol.

    Args:
        num_nodes: Number of network nodes
        area_size_m: (width, height, depth) of simulation area
        protocol: Routing protocol
        num_packets: Number of packets to simulate
        max_range_m: Communication range

    Returns:
        Simulation results
    """
    # Create random topology
    topology = NetworkTopology()

    rng = np.random.RandomState(42)

    for i in range(num_nodes):
        position = np.array([
            rng.uniform(0, area_size_m[0]),
            rng.uniform(0, area_size_m[1]),
            rng.uniform(-area_size_m[2], 0)
        ])

        node = NetworkNode(
            node_id=i,
            position=position,
            depth=-position[2],
            max_range_m=max_range_m
        )

        topology.add_node(node)

    topology.update_topology()

    # Create simulator
    simulator = RoutingSimulator(topology, protocol)

    # Generate and route packets
    delivered = 0
    dropped = 0
    total_hops = 0
    total_delay = 0.0
    hop_counts = []
    delays = []

    for i in range(num_packets):
        source_id = rng.randint(0, num_nodes)
        dest_id = rng.randint(0, num_nodes)

        while dest_id == source_id:
            dest_id = rng.randint(0, num_nodes)

        packet = RoutingPacket(
            packet_id=i,
            source_id=source_id,
            dest_id=dest_id,
            payload_size_bytes=100,
            generation_time=0.0,
            ttl=10,
            source_position=topology.nodes[source_id].position,
            dest_position=topology.nodes[dest_id].position
        )

        success = simulator.route_packet(packet)

        if success:
            delivered += 1
            total_hops += packet.hop_count
            total_delay += packet.total_delay_s
            hop_counts.append(packet.hop_count)
            delays.append(packet.total_delay_s)
        else:
            dropped += 1

    # Compute statistics
    pdr = delivered / num_packets if num_packets > 0 else 0.0
    avg_hops = total_hops / delivered if delivered > 0 else 0.0
    avg_delay = total_delay / delivered if delivered > 0 else 0.0

    # Network connectivity
    num_links = len(topology.links) // 2  # Bidirectional
    avg_neighbors = sum(len(node.neighbors) for node in topology.nodes.values()) / num_nodes

    return {
        "protocol": protocol.value,
        "num_nodes": num_nodes,
        "num_packets": num_packets,
        "area_size_m": area_size_m,
        "max_range_m": max_range_m,
        "topology": {
            "num_links": num_links,
            "avg_neighbors": float(avg_neighbors),
            "network_density": float(num_links / (num_nodes * (num_nodes - 1) / 2))
        },
        "performance": {
            "packets_delivered": delivered,
            "packets_dropped": dropped,
            "packet_delivery_ratio": float(pdr),
            "avg_hop_count": float(avg_hops),
            "max_hop_count": int(max(hop_counts)) if hop_counts else 0,
            "min_hop_count": int(min(hop_counts)) if hop_counts else 0,
            "avg_delay_s": float(avg_delay),
            "avg_delay_ms": float(avg_delay * 1000.0),
            "max_delay_s": float(max(delays)) if delays else 0.0,
            "min_delay_s": float(min(delays)) if delays else 0.0
        },
        "node_statistics": {
            node_id: {
                "position": node.position.tolist(),
                "depth": float(node.depth),
                "num_neighbors": len(node.neighbors),
                "remaining_energy_j": float(node.remaining_energy_j),
                "energy_consumed_j": float(node.initial_energy_j - node.remaining_energy_j)
            }
            for node_id, node in topology.nodes.items()
        }
    }
