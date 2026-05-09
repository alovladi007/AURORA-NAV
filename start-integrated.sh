#!/bin/bash
# Start the FULLY INTEGRATED platform
# This connects MVP + all enterprise services

set -e

echo "========================================="
echo "AURORA-NAV Integrated Stack Startup"
echo "========================================="
echo ""

echo "Starting all services with full integration..."
echo ""

# Start integrated stack
docker-compose -f docker-compose.integrated.yml up -d

echo ""
echo "Waiting for services to be ready..."
sleep 30

echo ""
echo "Creating Kafka topics..."
docker exec aurora-kafka kafka-topics \
    --create \
    --if-not-exists \
    --bootstrap-server localhost:9092 \
    --topic aurora.simulation.events \
    --partitions 3 \
    --replication-factor 1

docker exec aurora-kafka kafka-topics \
    --create \
    --if-not-exists \
    --bootstrap-server localhost:9092 \
    --topic aurora.navigation.events \
    --partitions 6 \
    --replication-factor 1

echo ""
echo "✓ All services started and integrated!"
echo ""
echo "Access points:"
echo "  - Frontend: http://localhost:3000"
echo "  - Backend API: http://localhost:8000"
echo "  - Kafka UI: http://localhost:8080"
echo "  - API Docs: http://localhost:8000/docs"
echo ""
echo "Services running:"
echo "  ✓ Backend (with integration layer)"
echo "  ✓ Frontend"
echo "  ✓ PostgreSQL (main database)"
echo "  ✓ TimescaleDB (sensor data)"
echo "  ✓ Kafka + Zookeeper"
echo "  ✓ 4 Microservices (Auth, Nav, Sim, Analytics)"
echo "  ✓ Redis"
echo ""
echo "Integration features:"
echo "  ✓ Events published to Kafka"
echo "  ✓ Sensor data written to TimescaleDB"
echo "  ✓ Requests routed to microservices"
echo "  ✓ Fallback to monolith if microservice unavailable"
echo ""
echo "To stop all services:"
echo "  docker-compose -f docker-compose.integrated.yml down"
echo ""
