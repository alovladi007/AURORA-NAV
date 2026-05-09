#!/usr/bin/env python3
"""
Test Kafka producer - sends sample events to test event streaming
"""
import asyncio
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from services.shared.utils.kafka_bus import init_kafka_bus, close_kafka_bus
from services.shared.events import (
    UserCreatedEvent,
    NavigationSolutionComputedEvent,
    SimulationCompletedEvent,
    MetricRecordedEvent,
)


async def main():
    """Test Kafka event publishing"""
    print("Initializing Kafka event bus...")

    # Initialize Kafka
    event_bus = await init_kafka_bus(
        bootstrap_servers="localhost:9092",
        consumer_group_id="test-producer"
    )

    print("Publishing test events...")

    # Test 1: User Created Event
    await event_bus.publish(UserCreatedEvent(
        user_id=1,
        email="test@example.com",
        full_name="Test User",
        organization_id=1,
        role="admin"
    ))
    print("✓ Published UserCreatedEvent")

    await asyncio.sleep(0.5)

    # Test 2: Navigation Solution Event
    await event_bus.publish(NavigationSolutionComputedEvent(
        mission_id=1,
        position=[37.7749, -122.4194, 100.0],
        velocity=[0.5, 0.3, 0.1],
        attitude=[0.0, 0.0, 45.0],
        uncertainty={"position_std": 0.5, "velocity_std": 0.1},
        sensor_status={"imu": "ok", "dvl": "ok"}
    ))
    print("✓ Published NavigationSolutionComputedEvent")

    await asyncio.sleep(0.5)

    # Test 3: Simulation Completed Event
    await event_bus.publish(SimulationCompletedEvent(
        simulation_id=1,
        mission_id=1,
        success=True,
        total_waypoints=10,
        final_position_error=0.5,
        execution_time_seconds=3600.0
    ))
    print("✓ Published SimulationCompletedEvent")

    await asyncio.sleep(0.5)

    # Test 4: Metric Recorded Event
    await event_bus.publish(MetricRecordedEvent(
        metric_name="test_metric",
        metric_value=42.0,
        metric_type="gauge",
        tags={"environment": "test"}
    ))
    print("✓ Published MetricRecordedEvent")

    print("\nAll test events published successfully!")
    print("Check Kafka UI at http://localhost:8080 to view messages")

    # Wait for delivery
    await asyncio.sleep(2)

    # Cleanup
    await close_kafka_bus()
    print("✓ Kafka event bus closed")


if __name__ == "__main__":
    asyncio.run(main())
