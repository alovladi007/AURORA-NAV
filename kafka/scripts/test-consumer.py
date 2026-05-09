#!/usr/bin/env python3
"""
Test Kafka consumer - subscribes to events and prints them
"""
import asyncio
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from services.shared.utils.kafka_bus import init_kafka_bus, close_kafka_bus


async def handle_user_event(event_data: dict):
    """Handle user events"""
    print(f"[USER EVENT] {event_data['event_type']}: {event_data.get('email', 'N/A')}")


async def handle_navigation_event(event_data: dict):
    """Handle navigation events"""
    print(f"[NAVIGATION EVENT] {event_data['event_type']}: Mission {event_data.get('mission_id', 'N/A')}")


async def handle_simulation_event(event_data: dict):
    """Handle simulation events"""
    print(f"[SIMULATION EVENT] {event_data['event_type']}: Simulation {event_data.get('simulation_id', 'N/A')}")


async def handle_analytics_event(event_data: dict):
    """Handle analytics events"""
    print(f"[ANALYTICS EVENT] {event_data['event_type']}: {event_data.get('metric_name', 'N/A')}")


async def main():
    """Test Kafka event consumption"""
    print("Initializing Kafka event bus...")

    # Initialize Kafka
    event_bus = await init_kafka_bus(
        bootstrap_servers="localhost:9092",
        consumer_group_id="test-consumer"
    )

    print("Subscribing to events...\n")

    # Subscribe to all event types
    event_bus.subscribe("user.created", handle_user_event)
    event_bus.subscribe("user.login", handle_user_event)
    event_bus.subscribe("navigation.solution_computed", handle_navigation_event)
    event_bus.subscribe("navigation.ins_drift_detected", handle_navigation_event)
    event_bus.subscribe("simulation.started", handle_simulation_event)
    event_bus.subscribe("simulation.completed", handle_simulation_event)
    event_bus.subscribe("analytics.metric_recorded", handle_analytics_event)

    print("Listening for events... (Ctrl+C to stop)\n")

    try:
        # Start consuming
        await event_bus.start_consuming()
    except KeyboardInterrupt:
        print("\n\nStopping consumer...")
    finally:
        await close_kafka_bus()
        print("✓ Kafka event bus closed")


if __name__ == "__main__":
    asyncio.run(main())
