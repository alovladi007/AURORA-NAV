"""
WebSocket endpoints for real-time simulation updates.

Provides:
- Real-time simulation progress updates
- Live sensor data streaming
- Multi-user collaboration notifications
"""
import asyncio
import json
import logging
from typing import Dict, Set, Optional
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from jose import JWTError, jwt
from celery.result import AsyncResult

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.user import User

router = APIRouter()
logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages WebSocket connections for real-time updates.

    Supports:
    - Simulation run subscriptions
    - Organization-wide broadcasts
    - User-specific notifications
    """

    def __init__(self):
        # Active connections by simulation run ID
        self.simulation_connections: Dict[int, Set[WebSocket]] = {}
        # Active connections by organization ID
        self.org_connections: Dict[int, Set[WebSocket]] = {}
        # Active connections by user ID
        self.user_connections: Dict[int, Set[WebSocket]] = {}
        # All active connections
        self.active_connections: Set[WebSocket] = set()

    async def connect(
        self,
        websocket: WebSocket,
        user_id: int,
        org_id: Optional[int] = None,
        simulation_run_id: Optional[int] = None
    ):
        """Accept connection and register it."""
        await websocket.accept()
        self.active_connections.add(websocket)

        # Register user connection
        if user_id not in self.user_connections:
            self.user_connections[user_id] = set()
        self.user_connections[user_id].add(websocket)

        # Register org connection
        if org_id:
            if org_id not in self.org_connections:
                self.org_connections[org_id] = set()
            self.org_connections[org_id].add(websocket)

        # Register simulation subscription
        if simulation_run_id:
            if simulation_run_id not in self.simulation_connections:
                self.simulation_connections[simulation_run_id] = set()
            self.simulation_connections[simulation_run_id].add(websocket)

        logger.info(f"WebSocket connected: user={user_id}, org={org_id}, sim={simulation_run_id}")

    def disconnect(self, websocket: WebSocket):
        """Remove connection from all registries."""
        self.active_connections.discard(websocket)

        # Remove from all simulation subscriptions
        for sim_id in list(self.simulation_connections.keys()):
            self.simulation_connections[sim_id].discard(websocket)
            if not self.simulation_connections[sim_id]:
                del self.simulation_connections[sim_id]

        # Remove from org connections
        for org_id in list(self.org_connections.keys()):
            self.org_connections[org_id].discard(websocket)
            if not self.org_connections[org_id]:
                del self.org_connections[org_id]

        # Remove from user connections
        for user_id in list(self.user_connections.keys()):
            self.user_connections[user_id].discard(websocket)
            if not self.user_connections[user_id]:
                del self.user_connections[user_id]

        logger.info("WebSocket disconnected")

    async def send_personal_message(self, message: dict, user_id: int):
        """Send message to specific user."""
        if user_id in self.user_connections:
            for connection in self.user_connections[user_id]:
                try:
                    await connection.send_json(message)
                except Exception as e:
                    logger.error(f"Error sending to user {user_id}: {e}")

    async def broadcast_to_simulation(self, message: dict, simulation_run_id: int):
        """Broadcast message to all subscribers of a simulation run."""
        if simulation_run_id in self.simulation_connections:
            for connection in self.simulation_connections[simulation_run_id]:
                try:
                    await connection.send_json(message)
                except Exception as e:
                    logger.error(f"Error broadcasting to sim {simulation_run_id}: {e}")

    async def broadcast_to_org(self, message: dict, org_id: int):
        """Broadcast message to all organization members."""
        if org_id in self.org_connections:
            for connection in self.org_connections[org_id]:
                try:
                    await connection.send_json(message)
                except Exception as e:
                    logger.error(f"Error broadcasting to org {org_id}: {e}")

    async def broadcast_all(self, message: dict):
        """Broadcast to all connected clients."""
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Error broadcasting: {e}")

    def subscribe_to_simulation(self, websocket: WebSocket, simulation_run_id: int):
        """Subscribe a connection to simulation updates."""
        if simulation_run_id not in self.simulation_connections:
            self.simulation_connections[simulation_run_id] = set()
        self.simulation_connections[simulation_run_id].add(websocket)

    def unsubscribe_from_simulation(self, websocket: WebSocket, simulation_run_id: int):
        """Unsubscribe from simulation updates."""
        if simulation_run_id in self.simulation_connections:
            self.simulation_connections[simulation_run_id].discard(websocket)


# Global connection manager
manager = ConnectionManager()


async def get_current_user_ws(token: str) -> Optional[User]:
    """Validate WebSocket token and return user."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: int = payload.get("sub")
        if user_id is None:
            return None

        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == int(user_id)).first()
            return user
        finally:
            db.close()
    except JWTError:
        return None


@router.websocket("/ws/simulations/{simulation_run_id}")
async def simulation_websocket(
    websocket: WebSocket,
    simulation_run_id: int,
    token: str = Query(...)
):
    """
    WebSocket endpoint for real-time simulation updates.

    Connect with: ws://host/api/v1/ws/simulations/{id}?token=<jwt_token>

    Receives:
    - Progress updates (percent_complete, current_step)
    - Intermediate results (position, errors)
    - Status changes (running, completed, failed)
    """
    # Authenticate user
    user = await get_current_user_ws(token)
    if not user:
        await websocket.close(code=4001, reason="Authentication failed")
        return

    # Connect and subscribe to simulation
    await manager.connect(websocket, user.id, simulation_run_id=simulation_run_id)

    try:
        # Send initial status
        await websocket.send_json({
            "type": "connected",
            "simulation_run_id": simulation_run_id,
            "timestamp": datetime.utcnow().isoformat()
        })

        while True:
            try:
                # Wait for client messages (ping, subscribe, unsubscribe)
                data = await asyncio.wait_for(websocket.receive_json(), timeout=30.0)

                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})

                elif data.get("type") == "get_status":
                    # Get current task status from Celery
                    from app.db.session import SessionLocal
                    from app.models.simulation_run import SimulationRun

                    db = SessionLocal()
                    try:
                        run = db.query(SimulationRun).filter(
                            SimulationRun.id == simulation_run_id
                        ).first()

                        if run:
                            status_data = {
                                "type": "status",
                                "status": run.status.value,
                                "started_at": run.started_at.isoformat() if run.started_at else None,
                                "completed_at": run.completed_at.isoformat() if run.completed_at else None,
                            }

                            # Get Celery task progress if running
                            task_id = run.parameters.get("task_id") if run.parameters else None
                            if task_id:
                                task_result = AsyncResult(task_id)
                                status_data["task_status"] = task_result.status
                                if task_result.info and isinstance(task_result.info, dict):
                                    status_data["progress"] = task_result.info.get("progress")
                                    status_data["percent_complete"] = task_result.info.get("percent_complete")

                            await websocket.send_json(status_data)
                    finally:
                        db.close()

                elif data.get("type") == "subscribe":
                    # Subscribe to another simulation
                    new_sim_id = data.get("simulation_run_id")
                    if new_sim_id:
                        manager.subscribe_to_simulation(websocket, new_sim_id)
                        await websocket.send_json({
                            "type": "subscribed",
                            "simulation_run_id": new_sim_id
                        })

                elif data.get("type") == "unsubscribe":
                    unsub_sim_id = data.get("simulation_run_id")
                    if unsub_sim_id:
                        manager.unsubscribe_from_simulation(websocket, unsub_sim_id)
                        await websocket.send_json({
                            "type": "unsubscribed",
                            "simulation_run_id": unsub_sim_id
                        })

            except asyncio.TimeoutError:
                # Send heartbeat on timeout
                await websocket.send_json({"type": "heartbeat"})

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)


@router.websocket("/ws/organization/{org_id}")
async def organization_websocket(
    websocket: WebSocket,
    org_id: int,
    token: str = Query(...)
):
    """
    WebSocket endpoint for organization-wide notifications.

    Broadcasts:
    - New simulation runs started
    - Mission updates
    - Team collaboration events
    """
    user = await get_current_user_ws(token)
    if not user:
        await websocket.close(code=4001, reason="Authentication failed")
        return

    # Verify org membership
    from app.models.membership import Membership
    db = SessionLocal()
    try:
        membership = db.query(Membership).filter(
            Membership.user_id == user.id,
            Membership.organization_id == org_id
        ).first()
        if not membership and not user.is_superadmin:
            await websocket.close(code=4003, reason="Not a member of this organization")
            return
    finally:
        db.close()

    await manager.connect(websocket, user.id, org_id=org_id)

    try:
        await websocket.send_json({
            "type": "connected",
            "organization_id": org_id,
            "timestamp": datetime.utcnow().isoformat()
        })

        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_json(), timeout=30.0)

                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})

            except asyncio.TimeoutError:
                await websocket.send_json({"type": "heartbeat"})

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)


@router.websocket("/ws/user")
async def user_websocket(
    websocket: WebSocket,
    token: str = Query(...)
):
    """
    WebSocket endpoint for user-specific notifications.

    Sends:
    - Personal notifications
    - Task completion alerts
    - System messages
    """
    user = await get_current_user_ws(token)
    if not user:
        await websocket.close(code=4001, reason="Authentication failed")
        return

    await manager.connect(websocket, user.id)

    try:
        await websocket.send_json({
            "type": "connected",
            "user_id": user.id,
            "timestamp": datetime.utcnow().isoformat()
        })

        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_json(), timeout=30.0)

                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})

            except asyncio.TimeoutError:
                await websocket.send_json({"type": "heartbeat"})

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)


# Utility functions for broadcasting from other parts of the application
async def notify_simulation_progress(
    simulation_run_id: int,
    progress: dict
):
    """Send simulation progress update to subscribers."""
    await manager.broadcast_to_simulation({
        "type": "progress",
        "simulation_run_id": simulation_run_id,
        "timestamp": datetime.utcnow().isoformat(),
        **progress
    }, simulation_run_id)


async def notify_simulation_complete(
    simulation_run_id: int,
    summary_metrics: dict
):
    """Notify subscribers that simulation completed."""
    await manager.broadcast_to_simulation({
        "type": "completed",
        "simulation_run_id": simulation_run_id,
        "timestamp": datetime.utcnow().isoformat(),
        "summary_metrics": summary_metrics
    }, simulation_run_id)


async def notify_simulation_failed(
    simulation_run_id: int,
    error_message: str
):
    """Notify subscribers that simulation failed."""
    await manager.broadcast_to_simulation({
        "type": "failed",
        "simulation_run_id": simulation_run_id,
        "timestamp": datetime.utcnow().isoformat(),
        "error": error_message
    }, simulation_run_id)


async def notify_org_event(
    org_id: int,
    event_type: str,
    data: dict
):
    """Send organization-wide notification."""
    await manager.broadcast_to_org({
        "type": event_type,
        "organization_id": org_id,
        "timestamp": datetime.utcnow().isoformat(),
        **data
    }, org_id)
