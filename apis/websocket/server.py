"""WebSocket Server with Socket.IO"""
import socketio
from aioredis import Redis

# Create Socket.IO server with Redis adapter
mgr = socketio.AsyncRedisManager('redis://localhost:6379')
sio = socketio.AsyncServer(
    async_mode='asgi',
    client_manager=mgr,
    cors_allowed_origins='*'
)

@sio.event
async def connect(sid, environ):
    print(f"Client {sid} connected")

@sio.event
async def subscribe_mission(sid, mission_id):
    """Subscribe to mission updates"""
    await sio.enter_room(sid, f"mission_{mission_id}")
    await sio.emit('subscribed', {'mission_id': mission_id}, room=sid)

@sio.event
async def navigation_update(sid, data):
    """Broadcast navigation update"""
    mission_id = data['mission_id']
    await sio.emit('nav_update', data, room=f"mission_{mission_id}")

@sio.event
async def disconnect(sid):
    print(f"Client {sid} disconnected")

# FastAPI integration
from fastapi import FastAPI
app = FastAPI()
socket_app = socketio.ASGIApp(sio, app)
