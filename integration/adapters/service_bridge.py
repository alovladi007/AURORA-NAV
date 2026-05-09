"""
Integration Bridge: Original Backend → Microservices
Forwards requests from monolith to appropriate microservices
"""
from fastapi import FastAPI, Request, HTTPException
from httpx import AsyncClient
import asyncio
from typing import Optional

class ServiceBridge:
    """Routes requests to microservices while maintaining backward compatibility"""

    def __init__(self):
        self.services = {
            'auth': 'http://auth-service:8001',
            'navigation': 'http://navigation-service:8002',
            'simulation': 'http://simulation-service:8003',
            'analytics': 'http://analytics-service:8004'
        }
        self.client = AsyncClient(timeout=30.0)

    async def route_request(self, service: str, path: str, method: str, **kwargs):
        """Route request to appropriate microservice"""
        base_url = self.services.get(service)
        if not base_url:
            raise HTTPException(404, f"Service {service} not found")

        url = f"{base_url}{path}"

        try:
            response = await self.client.request(method, url, **kwargs)
            return response.json()
        except Exception as e:
            # Fallback to local implementation
            return None

bridge = ServiceBridge()

# Add to backend/app/main.py:
# from integration.adapters.service_bridge import bridge
#
# @app.get("/api/v1/users/me")
# async def get_current_user():
#     # Try microservice first
#     result = await bridge.route_request('auth', '/api/v1/users/me', 'GET')
#     if result:
#         return result
#     # Fallback to local implementation
#     return local_get_current_user()
