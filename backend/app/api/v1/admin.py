import re
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import admin_user, current_user
from app.core.security import hash_password
from app.db.session import get_db
from app.models import AppEntry, BehaviorEvent, Document, Role, User, UserPermission


admin_router = APIRouter(prefix="/admin", tags=["权限管理"])
apps_router = APIRouter(prefix="/apps", tags=["系统应用"])


@admin_router.get("/behavior/stats")
def behavior_stats(db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    """Backend-only aggregate telemetry for the future preference/LLM pipeline."""
    rows = db.query(BehaviorEvent).filter(BehaviorEvent.tenant_id == admin.tenant_id).order_by(BehaviorEvent.event_time.desc()).limit(10000).all()
    events = Counter(row.event_type for row in rows)
    users = Counter(row.username for row in rows if row.username)
    queries = Counter(row.query_text.strip() for row in rows if row.query_text.strip())
    return {"total": len(rows), "event_counts": dict(events),
            "active_users": [{"username": name, "events": count} for name, count in users.most_common(20)],
            "hot_queries": [{"query": query, "count": count} for query, count in queries.most_common(50)],
            "period": {"from": rows[-1].event_time.isoformat() if rows else None,
                       "to": rows[0].event_time.isoformat() if rows else None}}


class UserCreate(BaseModel):
    username: str
    password: str
    display_name: str
    department: str = ""
    role: str = "member"


class UserPatch(BaseModel):
    display_name: str | None = None
    department: str | None = None
    role: str | None = None
    status: str | None = None


class PermissionBody(BaseModel):
    access_level: str = "project"
    category_scope: str = "own"
    project_ids: list[str] = []
    modules: list[str] = []


class RoleBody(BaseModel):
    key: str | None = None
    name: str
    description: str = ""
    scope: str = "company"
    modules: list[str] = []


DEFAULT_ROLES = [
    {"key": "admin", "name": "系统管理员", "description": "可管理用户、角色和全部知识资产", "scope": "system", "modules": ["search", "qa", "graph", "ingest", "assets", "apps", "permissions"]},
    {"key": "member", "name": "普通成员", "description": "可检索、问答并查看授权范围内知识", "scope": "company", "modules": ["search", "qa", "graph", "assets", "apps"]},
    {"key": "editor", "name": "知识管理员", "description": "负责知识写入、维护和图谱治理", "scope": "project", "modules": ["search", "qa", "graph", "ingest", "assets", "apps"]},
]


def ensure_roles(db: Session, tenant_id: str) -> None:
    if db.query(Role).filter(Role.tenant_id == tenant_id).count():
        return
    for item in DEFAULT_ROLES:
        db.add(Role(tenant_id=tenant_id, **item))
    db.commit()


class AppBody(BaseModel):
    name: str
    description: str = ""
    category: str = "其他"
    url: str
    enabled: bool = True
    sort_order: int = 0


@admin_router.get("/users")
def users(db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    ensure_roles(db, admin.tenant_id)
    rows = db.query(User).filter(User.tenant_id == admin.tenant_id).order_by(User.created_at).all()
    return {"items": [user_json(row) for row in rows], "total": len(rows)}


@admin_router.get("/roles")
def list_roles(db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    ensure_roles(db, admin.tenant_id)
    rows = db.query(Role).filter(Role.tenant_id == admin.tenant_id).order_by(Role.created_at).all()
    return {"items": [role_json(row) for row in rows]}


@admin_router.post("/roles", status_code=201)
def create_role(body: RoleBody, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    key = (body.key or re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-") or "role").lower()
    if db.query(Role).filter(Role.tenant_id == admin.tenant_id, Role.key == key).first():
        raise HTTPException(409, "角色编码已存在")
    row = Role(tenant_id=admin.tenant_id, key=key, name=body.name.strip(), description=body.description.strip(),
               scope=body.scope, modules=body.modules)
    db.add(row); db.commit(); db.refresh(row)
    return role_json(row)


@admin_router.put("/roles/{role_id}")
def update_role(role_id: str, body: RoleBody, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    row = db.get(Role, role_id)
    if not row or row.tenant_id != admin.tenant_id:
        raise HTTPException(404, "角色不存在")
    row.name, row.description, row.scope, row.modules = body.name.strip(), body.description.strip(), body.scope, body.modules
    db.commit(); db.refresh(row)
    return role_json(row)


@admin_router.delete("/roles/{role_id}")
def delete_role(role_id: str, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    row = db.get(Role, role_id)
    if not row or row.tenant_id != admin.tenant_id:
        raise HTTPException(404, "角色不存在")
    used = db.query(User).filter(User.tenant_id == admin.tenant_id, User.role == row.key).count()
    if used:
        raise HTTPException(409, f"该角色仍分配给 {used} 个用户，请先为这些用户更换角色")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@admin_router.post("/users", status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(409, "账号已存在")
    user = User(tenant_id=admin.tenant_id, username=body.username, password_hash=hash_password(body.password),
                display_name=body.display_name, department=body.department, role=body.role)
    db.add(user)
    db.commit()
    return user_json(user)


@admin_router.patch("/users/{user_id}")
def update_user(user_id: str, body: UserPatch, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    user = db.get(User, user_id)
    if not user or user.tenant_id != admin.tenant_id:
        raise HTTPException(404, "用户不存在")
    if user.id == admin.id and body.status is not None and body.status != "enabled":
        raise HTTPException(409, "不能停用当前登录管理员")
    if user.id == admin.id and body.role is not None and body.role != "admin":
        raise HTTPException(409, "不能修改当前登录管理员的角色")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(user, key, value)
    db.commit()
    return user_json(user)


@admin_router.delete("/users/{user_id}")
def delete_user(user_id: str, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    user = db.get(User, user_id)
    if not user or user.tenant_id != admin.tenant_id:
        raise HTTPException(404, "用户不存在")
    if user.id == admin.id:
        raise HTTPException(409, "不能删除当前登录账号")
    if db.query(Document).filter(Document.created_by == user.id).count():
        raise HTTPException(409, "该账号已创建知识资产，为保留审计记录不能删除，可将其停用")
    db.query(UserPermission).filter(UserPermission.user_id == user.id).delete(synchronize_session=False)
    db.delete(user)
    db.commit()
    return {"deleted": True}


@admin_router.get("/users/{user_id}/permissions")
def get_user_permissions(user_id: str, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    user = db.get(User, user_id)
    if not user or user.tenant_id != admin.tenant_id:
        raise HTTPException(404, "用户不存在")
    permission = db.query(UserPermission).filter(
        UserPermission.tenant_id == admin.tenant_id, UserPermission.user_id == user_id
    ).first()
    return {"access_level": permission.access_level if permission else "project",
            "category_scope": permission.category_scope if permission else "own",
            "project_ids": permission.project_ids if permission else [],
            "modules": permission.modules if permission else []}


@admin_router.put("/users/{user_id}/permissions")
def save_user_permissions(user_id: str, body: PermissionBody, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    user = db.get(User, user_id)
    if not user or user.tenant_id != admin.tenant_id:
        raise HTTPException(404, "用户不存在")
    if body.access_level not in {"system", "company", "project", "none"}:
        raise HTTPException(422, "无效的权限级别")
    permission = db.query(UserPermission).filter(
        UserPermission.tenant_id == admin.tenant_id, UserPermission.user_id == user_id
    ).first()
    if not permission:
        permission = UserPermission(tenant_id=admin.tenant_id, user_id=user_id)
        db.add(permission)
    permission.access_level = body.access_level
    permission.category_scope = body.category_scope if body.category_scope in {"own", "all"} else "own"
    permission.project_ids = list(dict.fromkeys(body.project_ids)) if body.access_level == "project" else []
    permission.modules = list(dict.fromkeys(body.modules))
    db.commit()
    return {"access_level": permission.access_level, "category_scope": permission.category_scope, "project_ids": permission.project_ids, "modules": permission.modules}


@apps_router.get("")
def list_apps(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(AppEntry).filter(AppEntry.enabled.is_(True)).order_by(AppEntry.sort_order, AppEntry.name).all()
    return {"items": [app_json(row) for row in rows], "total": len(rows)}


@apps_router.post("", status_code=201)
def create_app(body: AppBody, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    app = AppEntry(**body.model_dump())
    db.add(app)
    db.commit()
    return app_json(app)


def user_json(user: User) -> dict:
    return {"id": user.id, "username": user.username, "display_name": user.display_name,
            "department": user.department, "role": user.role, "status": user.status}


def app_json(app: AppEntry) -> dict:
    return {"id": app.id, "name": app.name, "description": app.description, "category": app.category,
            "url": app.url, "enabled": app.enabled, "sort_order": app.sort_order}


def role_json(role: Role) -> dict:
    return {"id": role.id, "key": role.key, "name": role.name, "desc": role.description,
            "scope": role.scope, "modules": role.modules}
