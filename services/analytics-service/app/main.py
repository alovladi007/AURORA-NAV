"""
Analytics Service - Handles metrics collection, analysis, and reporting
"""
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.config import settings
from app.core.database import get_db, init_db
from app.models import Metric, Report
from app.schemas import (
    MetricCreate,
    MetricResponse,
    ReportCreate,
    ReportResponse,
    DashboardMetrics,
)
from services.shared.utils import init_event_bus, close_event_bus, get_event_bus
from services.shared.events import (
    MetricRecordedEvent,
    ReportGeneratedEvent,
    DashboardUpdatedEvent,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager"""
    await init_db()
    event_bus = await init_event_bus(settings.REDIS_URL)

    # Subscribe to other services' events
    event_bus.subscribe("simulation.completed", handle_simulation_completed)
    event_bus.subscribe("navigation.solution_computed", handle_navigation_solution)
    event_bus.subscribe("user.login", handle_user_login)

    logger.info("Analytics Service started")
    yield
    await close_event_bus()
    logger.info("Analytics Service stopped")


app = FastAPI(
    title="AURORA-NAV Analytics Service",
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


# Event handlers
async def handle_simulation_completed(event_data: dict):
    """Handle simulation completed event"""
    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        metric = Metric(
            metric_name="simulation_completed",
            metric_type="counter",
            metric_value=1.0,
            tags={
                "simulation_id": event_data.get("simulation_id"),
                "mission_id": event_data.get("mission_id"),
                "success": event_data.get("success")
            }
        )
        db.add(metric)
        await db.commit()

    logger.info(f"Recorded simulation completion metric")


async def handle_navigation_solution(event_data: dict):
    """Handle navigation solution event"""
    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        position_error = event_data.get("uncertainty", {}).get("position_std", 0)
        metric = Metric(
            metric_name="navigation_position_error",
            metric_type="gauge",
            metric_value=position_error,
            tags={"mission_id": event_data.get("mission_id")}
        )
        db.add(metric)
        await db.commit()


async def handle_user_login(event_data: dict):
    """Handle user login event"""
    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        metric = Metric(
            metric_name="user_login",
            metric_type="counter",
            metric_value=1.0,
            tags={
                "user_id": event_data.get("user_id"),
                "success": event_data.get("success")
            }
        )
        db.add(metric)
        await db.commit()


@app.get("/health")
async def health():
    """Health check"""
    return {"status": "healthy", "service": "analytics-service"}


@app.post("/api/v1/metrics", response_model=MetricResponse, status_code=201)
async def record_metric(
    metric_data: MetricCreate,
    db: AsyncSession = Depends(get_db)
):
    """Record a metric"""
    metric = Metric(
        metric_name=metric_data.metric_name,
        metric_type=metric_data.metric_type,
        metric_value=metric_data.metric_value,
        tags=metric_data.tags or {}
    )
    db.add(metric)
    await db.commit()
    await db.refresh(metric)

    # Publish event
    event_bus = await get_event_bus()
    await event_bus.publish(MetricRecordedEvent(
        metric_name=metric.metric_name,
        metric_value=metric.metric_value,
        metric_type=metric.metric_type,
        tags=metric.tags,
        timestamp=metric.timestamp
    ))

    return metric


@app.get("/api/v1/metrics", response_model=List[MetricResponse])
async def get_metrics(
    metric_name: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    limit: int = Query(default=100, le=1000),
    db: AsyncSession = Depends(get_db)
):
    """Get metrics with optional filtering"""
    query = select(Metric)

    if metric_name:
        query = query.where(Metric.metric_name == metric_name)

    if start_time:
        query = query.where(Metric.timestamp >= start_time)

    if end_time:
        query = query.where(Metric.timestamp <= end_time)

    query = query.order_by(Metric.timestamp.desc()).limit(limit)

    result = await db.execute(query)
    metrics = result.scalars().all()

    return metrics


@app.get("/api/v1/dashboard", response_model=DashboardMetrics)
async def get_dashboard_metrics(
    time_range_hours: int = 24,
    db: AsyncSession = Depends(get_db)
):
    """Get aggregated dashboard metrics"""
    start_time = datetime.utcnow() - timedelta(hours=time_range_hours)

    # Total simulations
    sim_result = await db.execute(
        select(func.count(Metric.id))
        .where(Metric.metric_name == "simulation_completed")
        .where(Metric.timestamp >= start_time)
    )
    total_simulations = sim_result.scalar() or 0

    # Total logins
    login_result = await db.execute(
        select(func.count(Metric.id))
        .where(Metric.metric_name == "user_login")
        .where(Metric.timestamp >= start_time)
    )
    total_logins = login_result.scalar() or 0

    # Average position error
    error_result = await db.execute(
        select(func.avg(Metric.metric_value))
        .where(Metric.metric_name == "navigation_position_error")
        .where(Metric.timestamp >= start_time)
    )
    avg_position_error = error_result.scalar() or 0.0

    dashboard = {
        "total_simulations": int(total_simulations),
        "total_users_active": int(total_logins),
        "avg_position_error": float(avg_position_error),
        "system_uptime_hours": time_range_hours,
        "time_range_hours": time_range_hours
    }

    # Publish dashboard updated event
    event_bus = await get_event_bus()
    await event_bus.publish(DashboardUpdatedEvent(
        dashboard_id="main",
        metrics=dashboard
    ))

    return dashboard


@app.post("/api/v1/reports", response_model=ReportResponse, status_code=201)
async def generate_report(
    report_data: ReportCreate,
    db: AsyncSession = Depends(get_db)
):
    """Generate a report"""
    report = Report(
        report_type=report_data.report_type,
        time_range_start=report_data.time_range_start,
        time_range_end=report_data.time_range_end,
        generated_for_user_id=report_data.generated_for_user_id,
        data={},  # Would contain actual report data
        file_url=f"/reports/{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.pdf"
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)

    # Publish event
    event_bus = await get_event_bus()
    await event_bus.publish(ReportGeneratedEvent(
        report_id=report.id,
        report_type=report.report_type,
        time_range={
            "start": report.time_range_start,
            "end": report.time_range_end
        },
        generated_for=report.generated_for_user_id,
        file_url=report.file_url
    ))

    return report


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8004)
