"""
Kafka Event Bus for Production-Grade Event Streaming
Replaces Redis Pub/Sub with durable, scalable message broker
"""
import asyncio
import json
import logging
from typing import Callable, Dict, List, Optional
from confluent_kafka import Producer, Consumer, KafkaException, KafkaError
from confluent_kafka.admin import AdminClient, NewTopic

from services.shared.events.base import BaseEvent

logger = logging.getLogger(__name__)


class KafkaEventBus:
    """
    Production-grade event bus using Apache Kafka

    Features:
    - Durable message storage (7-day retention)
    - At-least-once delivery guarantee
    - Consumer groups for load balancing
    - Exactly-once semantics (optional)
    - Event replay capability
    """

    def __init__(
        self,
        bootstrap_servers: str,
        consumer_group_id: str,
        schema_registry_url: Optional[str] = None
    ):
        self.bootstrap_servers = bootstrap_servers
        self.consumer_group_id = consumer_group_id
        self.schema_registry_url = schema_registry_url

        self.producer: Optional[Producer] = None
        self.consumer: Optional[Consumer] = None
        self.subscribers: Dict[str, List[Callable]] = {}
        self.running = False

        # Topic configuration
        self.topics = [
            "aurora.auth.events",
            "aurora.navigation.events",
            "aurora.simulation.events",
            "aurora.analytics.events",
        ]

    async def connect(self):
        """Initialize Kafka producer and consumer"""
        # Create topics if they don't exist
        await self._create_topics()

        # Initialize producer
        producer_config = {
            'bootstrap.servers': self.bootstrap_servers,
            'client.id': 'aurora-producer',
            'acks': 'all',  # Wait for all replicas
            'compression.type': 'snappy',
            'max.in.flight.requests.per.connection': 5,
            'retries': 10,
            'enable.idempotence': True,  # Exactly-once semantics
        }
        self.producer = Producer(producer_config)

        # Initialize consumer
        consumer_config = {
            'bootstrap.servers': self.bootstrap_servers,
            'group.id': self.consumer_group_id,
            'auto.offset.reset': 'earliest',
            'enable.auto.commit': False,  # Manual commit for reliability
            'max.poll.interval.ms': 300000,  # 5 minutes
        }
        self.consumer = Consumer(consumer_config)

        logger.info(f"KafkaEventBus connected to {self.bootstrap_servers}")

    async def disconnect(self):
        """Disconnect from Kafka"""
        self.running = False

        if self.producer:
            self.producer.flush(timeout=10)
            logger.info("Kafka producer flushed")

        if self.consumer:
            self.consumer.close()
            logger.info("Kafka consumer closed")

    async def _create_topics(self):
        """Create Kafka topics if they don't exist"""
        admin_client = AdminClient({'bootstrap.servers': self.bootstrap_servers})

        # Get existing topics
        metadata = admin_client.list_topics(timeout=10)
        existing_topics = set(metadata.topics.keys())

        # Create missing topics
        new_topics = []
        for topic in self.topics:
            if topic not in existing_topics:
                new_topics.append(NewTopic(
                    topic,
                    num_partitions=3,  # 3 partitions for parallelism
                    replication_factor=1,  # 1 for development (3 for production)
                    config={
                        'retention.ms': '604800000',  # 7 days
                        'compression.type': 'snappy',
                    }
                ))

        if new_topics:
            futures = admin_client.create_topics(new_topics)
            for topic, future in futures.items():
                try:
                    future.result()
                    logger.info(f"Created topic: {topic}")
                except Exception as e:
                    logger.error(f"Failed to create topic {topic}: {e}")

    def _get_topic_for_event(self, event_type: str) -> str:
        """Determine Kafka topic based on event type"""
        if event_type.startswith("user.") or event_type.startswith("organization."):
            return "aurora.auth.events"
        elif event_type.startswith("navigation."):
            return "aurora.navigation.events"
        elif event_type.startswith("simulation.") or event_type.startswith("mission."):
            return "aurora.simulation.events"
        elif event_type.startswith("analytics."):
            return "aurora.analytics.events"
        else:
            return "aurora.general.events"

    async def publish(self, event: BaseEvent):
        """
        Publish event to Kafka

        Args:
            event: Event to publish
        """
        if not self.producer:
            raise RuntimeError("KafkaEventBus not connected")

        topic = self._get_topic_for_event(event.event_type)
        message = event.model_dump_json()

        # Use event_id as partition key for ordering
        key = event.event_id.encode('utf-8')

        try:
            # Produce message
            self.producer.produce(
                topic,
                key=key,
                value=message.encode('utf-8'),
                callback=self._delivery_callback
            )

            # Trigger any pending callbacks
            self.producer.poll(0)

            logger.info(
                f"Published event: {event.event_type} "
                f"(id={event.event_id}, topic={topic})"
            )

        except BufferError:
            logger.error(f"Producer queue full, waiting...")
            self.producer.flush()
            # Retry
            self.producer.produce(topic, key=key, value=message.encode('utf-8'))

    def _delivery_callback(self, err, msg):
        """Callback for message delivery confirmation"""
        if err:
            logger.error(f'Message delivery failed: {err}')
        else:
            logger.debug(
                f'Message delivered to {msg.topic()} '
                f'[partition {msg.partition()}]'
            )

    def subscribe(self, event_type: str, handler: Callable):
        """
        Subscribe to event type

        Args:
            event_type: Type of event to subscribe to
            handler: Async function to handle the event
        """
        if event_type not in self.subscribers:
            self.subscribers[event_type] = []

        self.subscribers[event_type].append(handler)
        logger.info(f"Subscribed to event: {event_type}")

    async def start_consuming(self):
        """Start consuming events from Kafka"""
        if not self.consumer:
            raise RuntimeError("KafkaEventBus not connected")

        # Subscribe to all topics
        self.consumer.subscribe(self.topics)
        logger.info(f"Consuming events from topics: {self.topics}")

        self.running = True

        try:
            while self.running:
                # Poll for messages
                msg = self.consumer.poll(timeout=1.0)

                if msg is None:
                    continue

                if msg.error():
                    if msg.error().code() == KafkaError._PARTITION_EOF:
                        continue
                    else:
                        logger.error(f"Consumer error: {msg.error()}")
                        continue

                # Process message
                try:
                    await self._handle_message(msg)

                    # Commit offset after successful processing
                    self.consumer.commit(asynchronous=False)

                except Exception as e:
                    logger.error(f"Error processing message: {e}", exc_info=True)
                    # Don't commit - message will be reprocessed

        except Exception as e:
            logger.error(f"Consumer loop error: {e}", exc_info=True)
        finally:
            self.consumer.close()

    async def _handle_message(self, msg):
        """Handle incoming Kafka message"""
        try:
            data = json.loads(msg.value().decode('utf-8'))
            event_type = data.get('event_type')

            if not event_type:
                logger.warning("Message missing event_type")
                return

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

            logger.debug(f"Processed event: {event_type}")

        except Exception as e:
            logger.error(f"Error handling message: {str(e)}", exc_info=True)


# Global Kafka event bus instance
_kafka_bus: Optional[KafkaEventBus] = None


async def get_kafka_bus() -> KafkaEventBus:
    """Get global Kafka event bus instance"""
    global _kafka_bus
    if _kafka_bus is None:
        raise RuntimeError("KafkaEventBus not initialized")
    return _kafka_bus


async def init_kafka_bus(
    bootstrap_servers: str,
    consumer_group_id: str,
    schema_registry_url: Optional[str] = None
) -> KafkaEventBus:
    """Initialize global Kafka event bus"""
    global _kafka_bus
    _kafka_bus = KafkaEventBus(
        bootstrap_servers,
        consumer_group_id,
        schema_registry_url
    )
    await _kafka_bus.connect()
    return _kafka_bus


async def close_kafka_bus():
    """Close global Kafka event bus"""
    global _kafka_bus
    if _kafka_bus:
        await _kafka_bus.disconnect()
        _kafka_bus = None
