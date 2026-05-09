"""
Event Bus for Async Communication Between Microservices
Uses Redis Pub/Sub for now, will be replaced with Kafka in Session 2
"""
import asyncio
import json
import logging
from typing import Callable, Dict, List, Optional, Type
from redis.asyncio import Redis
from pydantic import BaseModel

from services.shared.events.base import BaseEvent

logger = logging.getLogger(__name__)


class EventBus:
    """
    Event Bus for publishing and subscribing to domain events
    """

    def __init__(self, redis_url: str):
        self.redis_url = redis_url
        self.redis: Optional[Redis] = None
        self.subscribers: Dict[str, List[Callable]] = {}
        self.running = False

    async def connect(self):
        """Connect to Redis"""
        self.redis = await Redis.from_url(
            self.redis_url,
            encoding="utf-8",
            decode_responses=True
        )
        logger.info("EventBus connected to Redis")

    async def disconnect(self):
        """Disconnect from Redis"""
        self.running = False
        if self.redis:
            await self.redis.close()
            logger.info("EventBus disconnected from Redis")

    async def publish(self, event: BaseEvent):
        """
        Publish event to all subscribers

        Args:
            event: Event to publish
        """
        if not self.redis:
            raise RuntimeError("EventBus not connected")

        channel = f"events.{event.event_type}"
        message = event.model_dump_json()

        await self.redis.publish(channel, message)

        logger.info(
            f"Published event: {event.event_type} "
            f"(id={event.event_id}, source={event.source_service})"
        )

    def subscribe(self, event_type: str, handler: Callable):
        """
        Subscribe to event type

        Args:
            event_type: Type of event to subscribe to (e.g., "user.created")
            handler: Async function to handle the event
        """
        if event_type not in self.subscribers:
            self.subscribers[event_type] = []

        self.subscribers[event_type].append(handler)
        logger.info(f"Subscribed to event: {event_type}")

    async def start_consuming(self):
        """Start consuming events"""
        if not self.redis:
            raise RuntimeError("EventBus not connected")

        self.running = True
        pubsub = self.redis.pubsub()

        # Subscribe to all registered event types
        channels = [f"events.{event_type}" for event_type in self.subscribers.keys()]
        if not channels:
            logger.warning("No event subscriptions registered")
            return

        await pubsub.subscribe(*channels)
        logger.info(f"Consuming events from channels: {channels}")

        try:
            while self.running:
                message = await pubsub.get_message(
                    ignore_subscribe_messages=True,
                    timeout=1.0
                )

                if message and message["type"] == "message":
                    await self._handle_message(message)

        except asyncio.CancelledError:
            logger.info("Event consumer cancelled")
        finally:
            await pubsub.unsubscribe(*channels)
            await pubsub.close()

    async def _handle_message(self, message: dict):
        """Handle incoming message"""
        try:
            channel = message["channel"]
            event_type = channel.replace("events.", "")
            data = json.loads(message["data"])

            # Get handlers for this event type
            handlers = self.subscribers.get(event_type, [])

            # Execute all handlers
            for handler in handlers:
                try:
                    await handler(data)
                except Exception as e:
                    logger.error(
                        f"Error in event handler for {event_type}: {str(e)}",
                        exc_info=True
                    )

        except Exception as e:
            logger.error(f"Error handling message: {str(e)}", exc_info=True)


# Global event bus instance
_event_bus: Optional[EventBus] = None


async def get_event_bus() -> EventBus:
    """Get global event bus instance"""
    global _event_bus
    if _event_bus is None:
        raise RuntimeError("EventBus not initialized")
    return _event_bus


async def init_event_bus(redis_url: str) -> EventBus:
    """Initialize global event bus"""
    global _event_bus
    _event_bus = EventBus(redis_url)
    await _event_bus.connect()
    return _event_bus


async def close_event_bus():
    """Close global event bus"""
    global _event_bus
    if _event_bus:
        await _event_bus.disconnect()
        _event_bus = None
