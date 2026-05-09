#!/bin/bash
# Create Kafka topics for AURORA-NAV

set -e

KAFKA_CONTAINER="aurora-kafka"
PARTITIONS=3
REPLICATION_FACTOR=1

echo "Creating Kafka topics..."

# Wait for Kafka to be ready
echo "Waiting for Kafka to start..."
sleep 10

# Auth events topic
docker exec $KAFKA_CONTAINER kafka-topics \
    --create \
    --if-not-exists \
    --bootstrap-server localhost:9092 \
    --topic aurora.auth.events \
    --partitions $PARTITIONS \
    --replication-factor $REPLICATION_FACTOR \
    --config retention.ms=604800000 \
    --config compression.type=snappy

echo "✓ Created aurora.auth.events"

# Navigation events topic (higher partitions for volume)
docker exec $KAFKA_CONTAINER kafka-topics \
    --create \
    --if-not-exists \
    --bootstrap-server localhost:9092 \
    --topic aurora.navigation.events \
    --partitions 6 \
    --replication-factor $REPLICATION_FACTOR \
    --config retention.ms=2592000000 \
    --config compression.type=snappy

echo "✓ Created aurora.navigation.events"

# Simulation events topic
docker exec $KAFKA_CONTAINER kafka-topics \
    --create \
    --if-not-exists \
    --bootstrap-server localhost:9092 \
    --topic aurora.simulation.events \
    --partitions $PARTITIONS \
    --replication-factor $REPLICATION_FACTOR \
    --config retention.ms=604800000 \
    --config compression.type=snappy

echo "✓ Created aurora.simulation.events"

# Analytics events topic
docker exec $KAFKA_CONTAINER kafka-topics \
    --create \
    --if-not-exists \
    --bootstrap-server localhost:9092 \
    --topic aurora.analytics.events \
    --partitions $PARTITIONS \
    --replication-factor $REPLICATION_FACTOR \
    --config retention.ms=1209600000 \
    --config compression.type=snappy

echo "✓ Created aurora.analytics.events"

# Dead letter queue
docker exec $KAFKA_CONTAINER kafka-topics \
    --create \
    --if-not-exists \
    --bootstrap-server localhost:9092 \
    --topic aurora.dead-letter-queue \
    --partitions 1 \
    --replication-factor $REPLICATION_FACTOR \
    --config retention.ms=2592000000

echo "✓ Created aurora.dead-letter-queue"

echo ""
echo "All topics created successfully!"
echo ""
echo "List all topics:"
docker exec $KAFKA_CONTAINER kafka-topics --list --bootstrap-server localhost:9092
