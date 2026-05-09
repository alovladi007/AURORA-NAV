"""
Kafka Event Publisher for Original Backend
Publishes events from monolith to Kafka topics
"""
from confluent_kafka import Producer
import json
from datetime import datetime
from typing import Dict, Any

class EventPublisher:
    """Publishes domain events to Kafka from the monolith"""

    def __init__(self, bootstrap_servers='localhost:9092'):
        self.producer = Producer({
            'bootstrap.servers': bootstrap_servers,
            'client.id': 'aurora-backend-publisher'
        })

    def publish(self, topic: str, event_type: str, data: Dict[str, Any]):
        """Publish event to Kafka"""
        event = {
            'event_type': event_type,
            'timestamp': datetime.utcnow().isoformat(),
            'data': data
        }

        self.producer.produce(
            topic,
            key=str(data.get('id', '')).encode('utf-8'),
            value=json.dumps(event).encode('utf-8'),
            callback=self._delivery_callback
        )
        self.producer.poll(0)

    def _delivery_callback(self, err, msg):
        if err:
            print(f'Event delivery failed: {err}')
        else:
            print(f'Event delivered to {msg.topic()}')

# Global publisher
publisher = EventPublisher()

# Integration in backend/app/api/routes.py:
"""
from integration.middleware.kafka_publisher import publisher

@router.post("/simulations")
async def create_simulation(...):
    # Existing code
    simulation = create_simulation_in_db(...)

    # NEW: Publish to Kafka
    publisher.publish(
        'aurora.simulation.events',
        'simulation.started',
        {
            'simulation_id': simulation.id,
            'mission_id': simulation.mission_id,
            'status': 'running'
        }
    )

    return simulation
"""
