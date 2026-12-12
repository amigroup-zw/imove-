"""Aggregate API router."""

from fastapi import APIRouter

from app.api import agents, approvals, auth, desktop, memory, missions, reasoning, stream

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(missions.router)
api_router.include_router(agents.router)
api_router.include_router(approvals.router)
api_router.include_router(reasoning.router)
api_router.include_router(memory.router)
api_router.include_router(stream.router)
api_router.include_router(desktop.router)
