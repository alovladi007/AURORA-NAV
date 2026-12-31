"""
Main FastAPI application.
Initializes the application, configures middleware, and includes routers.
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.api import (
    audit,
    auth,
    communications,
    hardware,
    missions,
    ml_models,
    organizations,
    presets,
    projects,
    simulation_runs,
    simulations,
    websocket,
)
from app.buoys.api import router as buoy_router
from app.core.audit import AuditMiddleware
from app.core.config import settings
from app.core.logging import get_logger, setup_logging
from app.hydrography.api import router as hydrography_router
from app.ocean_ai.api import router as ocean_ai_router
from app.relief.api import router as relief_router
from app.storms.api import router as storm_router

# Initialize logging
setup_logging()
logger = get_logger(__name__)

# Initialize Prometheus metrics
REQUEST_COUNT = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)
REQUEST_LATENCY = Histogram(
    'http_request_duration_seconds',
    'HTTP request latency',
    ['method', 'endpoint']
)
ACTIVE_SIMULATIONS = Gauge(
    'active_simulations',
    'Number of currently active simulations'
)
DB_CONNECTIONS = Gauge(
    'database_connections_total',
    'Total database connections'
)

# Initialize rate limiter
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[f"{settings.RATE_LIMIT_PER_MINUTE}/minute"] if settings.RATE_LIMIT_ENABLED else [],
    storage_uri=settings.REDIS_URL if settings.RATE_LIMIT_ENABLED else None,
    enabled=settings.RATE_LIMIT_ENABLED,
)

# Create FastAPI application
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Advanced Multi-Sensor Fusion Framework for Autonomous Underwater Vehicles (AUVs)",
    version="0.1.0",
    docs_url=f"{settings.API_V1_PREFIX}/docs",
    redoc_url=f"{settings.API_V1_PREFIX}/redoc",
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
)

# Attach rate limiter to app
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add audit logging middleware
app.add_middleware(AuditMiddleware)

logger.info(f"Application starting: {settings.PROJECT_NAME} v0.1.0 ({settings.ENVIRONMENT})")


# Health check endpoint
@app.get("/health", tags=["Health"])
async def health_check() -> dict:
    """
    Comprehensive health check endpoint.
    Checks database, Redis, and Celery connectivity.
    """
    import redis
    from sqlalchemy import text

    from app.db.session import SessionLocal

    health_status = {
        "status": "healthy",
        "environment": settings.ENVIRONMENT,
        "version": "0.1.0",
        "checks": {
            "database": "unknown",
            "redis": "unknown",
            "celery": "unknown"
        }
    }

    # Check database
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
        health_status["checks"]["database"] = "healthy"
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        health_status["checks"]["database"] = f"unhealthy: {str(e)}"
        health_status["status"] = "degraded"

    # Check Redis
    try:
        redis_client = redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        redis_client.ping()
        health_status["checks"]["redis"] = "healthy"
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        health_status["checks"]["redis"] = f"unhealthy: {str(e)}"
        health_status["status"] = "degraded"

    # Check Celery (optional - just ping Redis for broker)
    try:
        from celery import Celery
        celery_app = Celery(broker=settings.REDIS_URL)
        inspect = celery_app.control.inspect(timeout=2)
        active = inspect.active()
        if active:
            health_status["checks"]["celery"] = "healthy"
        else:
            health_status["checks"]["celery"] = "no workers"
            health_status["status"] = "degraded"
    except Exception as e:
        logger.warning(f"Celery health check failed: {e}")
        health_status["checks"]["celery"] = f"unavailable: {str(e)}"

    return health_status


# Prometheus metrics endpoint
@app.get("/metrics", tags=["Monitoring"])
async def metrics() -> Response:
    """
    Prometheus metrics endpoint.
    Exposes application metrics in Prometheus format.
    """
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# Root endpoint
@app.get("/", tags=["Root"])
def root() -> dict[str, str]:
    """
    Root endpoint.
    Returns API information.
    """
    return {
        "name": settings.PROJECT_NAME,
        "version": "0.1.0",
        "docs": f"{settings.API_V1_PREFIX}/docs",
    }


# Include routers
app.include_router(buoy_router, prefix=settings.API_V1_PREFIX)
app.include_router(hydrography_router, prefix=settings.API_V1_PREFIX)
app.include_router(ocean_ai_router, prefix=settings.API_V1_PREFIX)
app.include_router(relief_router, prefix=settings.API_V1_PREFIX)
app.include_router(storm_router, prefix=settings.API_V1_PREFIX)
app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(organizations.router, prefix=settings.API_V1_PREFIX)
app.include_router(projects.router, prefix=settings.API_V1_PREFIX)
app.include_router(missions.router, prefix=settings.API_V1_PREFIX)
app.include_router(simulation_runs.router, prefix=settings.API_V1_PREFIX)
app.include_router(simulations.router, prefix=settings.API_V1_PREFIX)
app.include_router(communications.router, prefix=f"{settings.API_V1_PREFIX}/communications", tags=["Communications"])
app.include_router(ml_models.router, prefix=settings.API_V1_PREFIX)
app.include_router(websocket.router, prefix=settings.API_V1_PREFIX, tags=["WebSocket"])
app.include_router(audit.router, prefix=settings.API_V1_PREFIX)
app.include_router(presets.router, prefix=settings.API_V1_PREFIX, tags=["System Presets"])
app.include_router(hardware.router, prefix=settings.API_V1_PREFIX, tags=["Hardware Sensors"])


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Global exception handler for uncaught exceptions.

    Starlette serves bare-Exception handlers from OUTSIDE the middleware
    stack, so CORS headers are NOT applied automatically — without echoing
    them here, browsers mask every real 500 as a CORS failure.
    """
    logger.error(f"Unhandled exception: {type(exc).__name__}: {str(exc)}", exc_info=exc)

    headers = {}
    origin = request.headers.get("origin")
    if origin and origin in settings.cors_origins_list:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"

    if settings.DEBUG:
        # In debug mode, return detailed error info
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal server error",
                "detail": str(exc),
                "type": type(exc).__name__,
            },
            headers=headers,
        )
    else:
        # In production, return generic error
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error"},
            headers=headers,
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
    )
