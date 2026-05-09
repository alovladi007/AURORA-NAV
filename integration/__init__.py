"""
Complete Integration Module
Connects MVP backend to all enterprise services
"""
from integration.adapters.service_bridge import bridge
from integration.middleware.kafka_publisher import publisher
from integration.bridges.timescale_writer import timescale

__all__ = ['bridge', 'publisher', 'timescale']

# Usage in backend/app/main.py:
"""
from integration import bridge, publisher, timescale
from fastapi import FastAPI

app = FastAPI()

@app.on_event("startup")
async def startup():
    # Connect to TimescaleDB
    await timescale.connect()

@app.middleware("http")
async def route_to_microservices(request, call_next):
    # Try microservices first for specific paths
    if request.url.path.startswith("/api/v1/auth"):
        try:
            result = await bridge.route_request(
                'auth', request.url.path, request.method
            )
            if result:
                return JSONResponse(result)
        except:
            pass  # Fallback to monolith

    return await call_next(request)
"""
