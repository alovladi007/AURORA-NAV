"""
Main FastAPI application.
Initializes the application, configures middleware, and includes routers.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.audit import AuditMiddleware
from app.api import auth, organizations, projects, missions, simulation_runs, simulations, communications, ml_models, websocket, audit, presets, hardware

# Create FastAPI application
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Advanced Multi-Sensor Fusion Framework for Autonomous Underwater Vehicles (AUVs)",
    version="0.1.0",
    docs_url=f"{settings.API_V1_PREFIX}/docs",
    redoc_url=f"{settings.API_V1_PREFIX}/redoc",
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
)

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


# Health check endpoint
@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """
    Health check endpoint.
    Returns the application status.
    """
    return {
        "status": "healthy",
        "environment": settings.ENVIRONMENT,
        "version": "0.1.0",
    }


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
async def global_exception_handler(request, exc):
    """
    Global exception handler for uncaught exceptions.
    """
    if settings.DEBUG:
        # In debug mode, return detailed error info
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal server error",
                "detail": str(exc),
                "type": type(exc).__name__,
            },
        )
    else:
        # In production, return generic error
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error"},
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
