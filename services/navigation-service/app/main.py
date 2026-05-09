"""
Navigation Service - Handles navigation algorithms and sensor processing
"""
import logging
from contextlib import asynccontextmanager
from typing import List
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.core.database import get_db, init_db
from app.models import NavigationSolution, SensorReading
from app.schemas import (
    NavigationSolutionCreate,
    NavigationSolutionResponse,
    INSDriftRequest,
    DVLAidingRequest,
    AcousticFixRequest,
)
from app.services.navigation import (
    compute_navigation_solution,
    detect_ins_drift,
    apply_dvl_aiding,
    compute_acoustic_fix,
)
from services.shared.utils import init_event_bus, close_event_bus, get_event_bus
from services.shared.events import (
    NavigationSolutionComputedEvent,
    INSDriftDetectedEvent,
    DVLAidingAppliedEvent,
    AcousticFixObtainedEvent,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager"""
    await init_db()
    await init_event_bus(settings.REDIS_URL)
    logger.info("Navigation Service started")
    yield
    await close_event_bus()
    logger.info("Navigation Service stopped")


app = FastAPI(
    title="AURORA-NAV Navigation Service",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    """Health check"""
    return {"status": "healthy", "service": "navigation-service"}


@app.post("/api/v1/navigation/solution", response_model=NavigationSolutionResponse)
async def create_navigation_solution(
    data: NavigationSolutionCreate,
    db: AsyncSession = Depends(get_db)
):
    """Compute navigation solution"""
    # Compute solution
    solution = compute_navigation_solution(
        imu_data=data.imu_data,
        dvl_data=data.dvl_data,
        depth_data=data.depth_data
    )

    # Save to database
    nav_solution = NavigationSolution(
        mission_id=data.mission_id,
        position=solution["position"],
        velocity=solution["velocity"],
        attitude=solution["attitude"],
        uncertainty=solution["uncertainty"]
    )
    db.add(nav_solution)
    await db.commit()
    await db.refresh(nav_solution)

    # Publish event
    event_bus = await get_event_bus()
    await event_bus.publish(NavigationSolutionComputedEvent(
        mission_id=data.mission_id,
        timestamp=nav_solution.timestamp,
        position=nav_solution.position,
        velocity=nav_solution.velocity,
        attitude=nav_solution.attitude,
        uncertainty=nav_solution.uncertainty,
        sensor_status={"imu": "ok", "dvl": "ok", "depth": "ok"}
    ))

    return nav_solution


@app.post("/api/v1/navigation/ins-drift")
async def check_ins_drift(request: INSDriftRequest):
    """Check for INS drift"""
    drift_info = detect_ins_drift(
        current_position=request.current_position,
        last_fix_position=request.last_fix_position,
        time_elapsed=request.time_since_last_fix
    )

    if drift_info["drift_detected"]:
        # Publish event
        event_bus = await get_event_bus()
        await event_bus.publish(INSDriftDetectedEvent(
            mission_id=request.mission_id,
            drift_magnitude=drift_info["magnitude"],
            drift_direction=drift_info["direction"],
            time_since_last_fix=request.time_since_last_fix,
            recommended_action=drift_info["recommendation"]
        ))

    return drift_info


@app.post("/api/v1/navigation/dvl-aiding")
async def process_dvl_aiding(request: DVLAidingRequest):
    """Apply DVL aiding to navigation solution"""
    result = apply_dvl_aiding(
        ins_velocity=request.ins_velocity,
        dvl_velocity=request.dvl_velocity,
        quality_factor=request.quality_factor
    )

    # Publish event
    event_bus = await get_event_bus()
    await event_bus.publish(DVLAidingAppliedEvent(
        mission_id=request.mission_id,
        timestamp=request.timestamp,
        dvl_velocity=request.dvl_velocity,
        correction_applied=result["correction"],
        quality_factor=request.quality_factor
    ))

    return result


@app.post("/api/v1/navigation/acoustic-fix")
async def compute_acoustic_position(request: AcousticFixRequest):
    """Compute acoustic positioning fix"""
    fix = compute_acoustic_fix(
        beacon_ranges=request.beacon_ranges,
        beacon_positions=request.beacon_positions
    )

    # Publish event
    event_bus = await get_event_bus()
    await event_bus.publish(AcousticFixObtainedEvent(
        mission_id=request.mission_id,
        timestamp=request.timestamp,
        position=fix["position"],
        beacon_ranges=request.beacon_ranges,
        gdop=fix["gdop"],
        fix_quality=fix["quality"]
    ))

    return fix


@app.get("/api/v1/navigation/solutions/{mission_id}")
async def get_mission_solutions(
    mission_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    """Get navigation solutions for mission"""
    result = await db.execute(
        select(NavigationSolution)
        .where(NavigationSolution.mission_id == mission_id)
        .order_by(NavigationSolution.timestamp.desc())
        .limit(limit)
    )
    solutions = result.scalars().all()
    return solutions


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
