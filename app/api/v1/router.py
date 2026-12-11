from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    attendance,
    auth,
    events,
    face,
    integrations,
    kiosks,
    reports,
    ruang_rapat,
    visitors,
    visits,
)
from app.api.v1.endpoints.room import router as rooms_router

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(visitors.router)
api_router.include_router(face.router)
api_router.include_router(attendance.router)
api_router.include_router(visits.router)

api_router.include_router(events.router)
api_router.include_router(integrations.router)
api_router.include_router(ruang_rapat.router)
api_router.include_router(reports.router)
api_router.include_router(kiosks.router)
api_router.include_router(rooms_router)
api_router.include_router(admin.router)
