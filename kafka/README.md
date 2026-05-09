# Apache Kafka Event Streaming for AURORA-NAV

Production-grade event streaming infrastructure replacing Redis Pub/Sub.

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                     Kafka Topics                              │
├──────────────────────────────────────────────────────────────┤
│  aurora.auth.events (3 partitions)                           │
│  aurora.navigation.events (6 partitions - high volume)       │
│  aurora.simulation.events (3 partitions)                     │
│  aurora.analytics.events (3 partitions)                      │
│  aurora.dead-letter-queue (1 partition)                      │
└──────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
   ┌────▼─────┐         ┌─────▼────┐        ┌──────▼─────┐
   │ Producer │         │ Consumer │        │  Consumer  │
   │ Services │         │  Group 1 │        │  Group 2   │
   └──────────┘         └──────────┘        └────────────┘
```

## Components

### 1. Zookeeper
- Coordinates Kafka cluster
- Manages broker metadata
- Port: 2181

### 2. Kafka Broker
- Message broker
- Ports: 9092 (clients), 9101 (JMX metrics)
- Retention: 7 days
- Compression: Snappy

### 3. Schema Registry
- Manages Avro schemas
- Ensures backward compatibility
- Port: 8081

### 4. Kafka UI
- Web interface for monitoring
- Port: 8080
- Features: Topic browser, consumer groups, schema viewer

### 5. Kafka Connect
- Integration framework
- Connects Kafka to external systems
- Port: 8083

## Running Kafka

```bash
# Start Kafka cluster
docker-compose -f kafka/docker-compose.kafka.yml up -d

# View logs
docker-compose -f kafka/docker-compose.kafka.yml logs -f kafka

# Stop cluster
docker-compose -f kafka/docker-compose.kafka.yml down
```

## Accessing Kafka UI

Open http://localhost:8080 to view:
- Topics and messages
- Consumer groups and lag
- Broker metrics
- Schema registry

## Topic Configuration

### aurora.auth.events (3 partitions)
- User creation, login, permissions
- Retention: 7 days
- Volume: Low

### aurora.navigation.events (6 partitions)
- Navigation solutions, sensor data
- Retention: 30 days
- Volume: High (1000+ msg/sec)

### aurora.simulation.events (3 partitions)
- Mission lifecycle, simulation results
- Retention: 7 days
- Volume: Medium

### aurora.analytics.events (3 partitions)
- Metrics, reports, dashboards
- Retention: 14 days
- Volume: Medium

## Event Bus Usage

### Publishing Events

```python
from services.shared.utils.kafka_bus import init_kafka_bus, get_kafka_bus
from services.shared.events import UserCreatedEvent

# Initialize (in service startup)
await init_kafka_bus(
    bootstrap_servers="localhost:9092",
    consumer_group_id="auth-service",
    schema_registry_url="http://localhost:8081"
)

# Publish event
event_bus = await get_kafka_bus()
await event_bus.publish(UserCreatedEvent(
    user_id=123,
    email="user@example.com",
    full_name="Test User",
    organization_id=1,
    role="user"
))
```

### Subscribing to Events

```python
# Subscribe to events
event_bus = await get_kafka_bus()

async def handle_user_created(event_data: dict):
    print(f"User created: {event_data['email']}")

event_bus.subscribe("user.created", handle_user_created)

# Start consuming
await event_bus.start_consuming()
```

## Features

### ✅ Durability
- Events persisted to disk
- Survives broker restarts
- 7-day retention (configurable)

### ✅ Scalability
- Horizontal scaling via partitions
- Consumer groups for load balancing
- 1000+ messages/sec per partition

### ✅ Reliability
- At-least-once delivery
- Exactly-once semantics (optional)
- Automatic retries

### ✅ Event Replay
- Re-process historical events
- Debug production issues
- Populate new services

### ✅ Monitoring
- Kafka UI for real-time monitoring
- JMX metrics export
- Consumer lag tracking

## Production Configuration

For production deployment:

1. **Replication**: Set `replication_factor: 3`
2. **Min ISR**: Set `min.insync.replicas: 2`
3. **Acks**: Producer `acks: all`
4. **Retention**: Increase based on replay requirements
5. **Partitions**: Scale based on throughput needs

## Kafka vs Redis Pub/Sub

| Feature | Redis Pub/Sub | Kafka |
|---------|---------------|-------|
| Durability | ❌ In-memory only | ✅ Disk-based |
| Retention | ❌ No history | ✅ Configurable (days/weeks) |
| Replay | ❌ Not possible | ✅ Full replay |
| Scalability | ⚠️  Limited | ✅ Horizontal scaling |
| Ordering | ⚠️  Best effort | ✅ Guaranteed per partition |
| Delivery | ⚠️  Fire-and-forget | ✅ At-least-once/exactly-once |
| Monitoring | ⚠️  Basic | ✅ Advanced (UI, metrics) |

## Next Steps

- **Session 3**: Add Istio service mesh for mTLS between services
- **Session 4**: Deploy Kong API Gateway for unified API management
- **Session 5**: Implement TimescaleDB for time-series sensor data
- **Session 7**: Add Apache Flink for stream processing on Kafka topics
