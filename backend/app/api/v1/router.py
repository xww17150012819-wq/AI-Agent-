from fastapi import APIRouter

from app.api.v1.admin import admin_router, apps_router
from app.api.v1.auth import router as auth_router
from app.api.v1.documents import jobs_router, router as documents_router
from app.api.v1.graph import router as graph_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.metadata import router as metadata_router


api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(documents_router)
api_router.include_router(jobs_router)
api_router.include_router(knowledge_router)
api_router.include_router(graph_router)
api_router.include_router(metadata_router)
api_router.include_router(apps_router)
api_router.include_router(admin_router)
