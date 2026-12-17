from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import Base, SessionLocal, engine
from app.models import AppEntry, GraphEdge, GraphNode, User
from app.providers.models import model_provider
from sqlalchemy import text
import httpx


def seed_data() -> None:
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.username == "admin").first():
            db.add(User(username="admin", password_hash=hash_password("Admin@123"),
                        display_name="系统管理员", department="技术管理部", role="admin"))
        demo_accounts = [
            ("knowledge_admin", "知识管理员", "知识治理部", "editor"),
            ("company_member", "公司级成员", "综合管理部", "member"),
            ("project_member", "项目成员", "华能智慧应急项目组", "member"),
        ]
        for username, display_name, department, role in demo_accounts:
            if not db.query(User).filter(User.username == username).first():
                db.add(User(username=username, password_hash=hash_password("Admin@123"),
                            display_name=display_name, department=department, role=role))
        if not db.query(AppEntry).first():
            db.add_all([
                AppEntry(name="智慧监盘", description="新能源场站统一监盘", category="生产运营", url="#", sort_order=1),
                AppEntry(name="AI 虚拟安监员", description="安全行为智能识别", category="安全管控", url="#", sort_order=2),
                AppEntry(name="在线考试", description="培训考试与智能组卷", category="培训考试", url="#", sort_order=3),
            ])
        if not db.query(GraphNode).first():
            inspection = GraphNode(canonical_name="风机巡检", normalized_name="风机巡检", entity_type="Procedure",
                                   description="风机日常巡检作业流程", source_count=1)
            tools = GraphNode(canonical_name="安全工器具", normalized_name="安全工器具", entity_type="Product",
                              description="巡检前应检查和携带的安全装备", source_count=1)
            db.add_all([inspection, tools])
            db.flush()
            db.add(GraphEdge(src_node_id=inspection.id, tgt_node_id=tools.id, relation_type="REQUIRES",
                             description="巡检作业要求准备安全工器具", confidence=0.95))
        db.commit()
    finally:
        db.close()

def migrate_permissions() -> None:
    """Keep the lightweight SQLite/MySQL deployments compatible."""
    with engine.begin() as connection:
        try:
            connection.execute(text("ALTER TABLE user_permission ADD COLUMN category_scope VARCHAR(16) DEFAULT 'own'"))
        except Exception:
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    migrate_permissions()
    seed_data()
    if settings.model_enabled:
        # Harness is a process-scoped runtime. Starting it here avoids one process
        # launch per answer while still allowing lazy SDK initialization.
        model_provider.start()
    try:
        yield
    finally:
        model_provider.close()


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(api_router, prefix=settings.api_prefix)


@app.get("/health/live", tags=["运维"])
def live():
    return {"status": "ok"}


@app.get("/health/ready", tags=["运维"])
def ready():
    dependencies = {"database": False, "search": settings.search_backend == "local",
                    "model": not settings.model_enabled, "object_store": settings.object_store}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        dependencies["database"] = True
    except Exception:
        pass
    if settings.search_backend == "elasticsearch":
        try:
            dependencies["search"] = httpx.get(settings.elasticsearch_url, timeout=1).is_success
        except httpx.HTTPError:
            pass
    if settings.model_enabled:
        dependencies["model"] = model_provider.health()
    required_ok = dependencies["database"] and dependencies["search"]
    return {"status": "ready" if required_ok else "degraded", "dependencies": dependencies,
            "search_backend": settings.search_backend, "task_mode": settings.task_mode,
            "model_runtime": settings.model_runtime}
