"""
Simulation Service - Handles mission simulation and scenario execution
"""
import logging
from contextlib import asynccontextmanager
from typing import List
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.core.database import get_db, init_db
from app.models import Mission, Simulation, SimulationResult
from app.schemas import (
    MissionCreate,
    MissionResponse,
    SimulationCreate,
    SimulationResponse,
    SimulationResultResponse,
)
from app.services.simulator import run_simulation
from services.shared.utils import init_event_bus, close_event_bus, get_event_bus
from services.shared.events import (
    MissionCreatedEvent,
    SimulationStartedEvent,
    SimulationCompletedEvent,
    SimulationFailedEvent,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager"""
    await init_db()
    await init_event_bus(settings.REDIS_URL)
    logger.info("Simulation Service started")
    yield
    await close_event_bus()
    logger.info("Simulation Service stopped")


app = FastAPI(
    title="AURORA-NAV Simulation Service",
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
    return {"status": "healthy", "service": "simulation-service"}


@app.post("/api/v1/missions", response_model=MissionResponse, status_code=201)
async def create_mission(
    mission_data: MissionCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create new mission"""
    mission = Mission(
        name=mission_data.name,
        mission_type=mission_data.mission_type,
        project_id=mission_data.project_id,
        start_location=mission_data.start_location,
        waypoints=mission_data.waypoints,
        parameters=mission_data.parameters or {}
    )
    db.add(mission)
    await db.commit()
    await db.refresh(mission)

    # Publish event
    event_bus = await get_event_bus()
    await event_bus.publish(MissionCreatedEvent(
        mission_id=mission.id,
        project_id=mission.project_id,
        name=mission.name,
        mission_type=mission.mission_type,
        created_by=1  # Placeholder
    ))

    return mission


@app.get("/api/v1/missions/{mission_id}", response_model=MissionResponse)
async def get_mission(
    mission_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Get mission by ID"""
    result = await db.execute(
        select(Mission).where(Mission.id == mission_id)
    )
    mission = result.scalar_one_or_none()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found")
    return mission


@app.post("/api/v1/simulations", response_model=SimulationResponse, status_code=201)
async def create_simulation(
    sim_data: SimulationCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """Start new simulation"""
    # Verify mission exists
    result = await db.execute(
        select(Mission).where(Mission.id == sim_data.mission_id)
    )
    mission = result.scalar_one_or_none()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found")

    # Create simulation record
    simulation = Simulation(
        mission_id=sim_data.mission_id,
        scenario_type=sim_data.scenario_type,
        parameters=sim_data.parameters or {},
        status="running"
    )
    db.add(simulation)
    await db.commit()
    await db.refresh(simulation)

    # Publish started event
    event_bus = await get_event_bus()
    await event_bus.publish(SimulationStartedEvent(
        simulation_id=simulation.id,
        mission_id=simulation.mission_id,
        scenario_type=simulation.scenario_type,
        duration_hours=sim_data.parameters.get("duration_hours", 2.0),
        parameters=simulation.parameters
    ))

    # Run simulation in background
    background_tasks.add_task(
        run_simulation_task,
        simulation.id,
        mission,
        simulation.parameters
    )

    return simulation


@app.get("/api/v1/simulations/{simulation_id}", response_model=SimulationResponse)
async def get_simulation(
    simulation_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Get simulation status"""
    result = await db.execute(
        select(Simulation).where(Simulation.id == simulation_id)
    )
    simulation = result.scalar_one_or_none()
    if not simulation:
        raise HTTPException(status_code=404, detail="Simulation not found")
    return simulation


@app.get("/api/v1/simulations/{simulation_id}/results")
async def get_simulation_results(
    simulation_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Get simulation results"""
    result = await db.execute(
        select(SimulationResult).where(SimulationResult.simulation_id == simulation_id)
    )
    results = result.scalars().all()
    return results


async def run_simulation_task(simulation_id: int, mission: Mission, parameters: dict):
    """Background task to run simulation"""
    from app.core.database import AsyncSessionLocal

    try:
        # Run simulation
        result = await run_simulation(mission, parameters)

        # Update simulation status
        async with AsyncSessionLocal() as db:
            sim_result = await db.execute(
                select(Simulation).where(Simulation.id == simulation_id)
            )
            simulation = sim_result.scalar_one()
            simulation.status = "completed"
            simulation.progress = 100.0

            # Save results
            sim_result_record = SimulationResult(
                simulation_id=simulation_id,
                metrics=result["metrics"],
                trajectory_data=result["trajectory"],
                sensor_data=result["sensors"]
            )
            db.add(sim_result_record)
            await db.commit()

        # Publish completed event
        event_bus = await get_event_bus()
        await event_bus.publish(SimulationCompletedEvent(
            simulation_id=simulation_id,
            mission_id=mission.id,
            success=True,
            total_waypoints=len(mission.waypoints),
            final_position_error=result["metrics"]["final_position_error"],
            execution_time_seconds=result["execution_time"]
        ))

    except Exception as e:
        logger.error(f"Simulation {simulation_id} failed: {str(e)}")

        # Update status
        async with AsyncSessionLocal() as db:
            sim_result = await db.execute(
                select(Simulation).where(Simulation.id == simulation_id)
            )
            simulation = sim_result.scalar_one()
            simulation.status = "failed"
            await db.commit()

        # Publish failed event
        event_bus = await get_event_bus()
        await event_bus.publish(SimulationFailedEvent(
            simulation_id=simulation_id,
            mission_id=mission.id,
            error_type=type(e).__name__,
            error_message=str(e)
        ))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8003)
