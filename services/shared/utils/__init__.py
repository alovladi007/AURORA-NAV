"""
Shared utilities for microservices
"""
from .event_bus import EventBus, get_event_bus, init_event_bus, close_event_bus
from .kafka_bus import KafkaEventBus, get_kafka_bus, init_kafka_bus, close_kafka_bus

__all__ = [
    # Redis Event Bus (legacy)
    "EventBus",
    "get_event_bus",
    "init_event_bus",
    "close_event_bus",
    # Kafka Event Bus (production)
    "KafkaEventBus",
    "get_kafka_bus",
    "init_kafka_bus",
    "close_kafka_bus",
]
