import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import Organization, Project, User


router = APIRouter(prefix="/metadata", tags=["基础数据"])


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    code: str | None = Field(default=None, max_length=64)
    parent_id: str | None = None


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    code: str | None = Field(default=None, max_length=64)
    org_id: str | None = None


@router.get("/organizations")
def list_organizations(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(Organization).filter(Organization.tenant_id == user.tenant_id,
                                         Organization.status == "active").order_by(Organization.created_at).all()
    return {"items": [{"id": row.id, "name": row.name, "code": row.code,
                        "parent_id": row.parent_id} for row in rows]}


@router.post("/organizations", status_code=201)
def create_organization(body: OrganizationCreate, db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    name = body.name.strip()
    if db.query(Organization).filter(Organization.tenant_id == user.tenant_id,
                                      Organization.name == name).first():
        raise HTTPException(409, "组织名称已存在")
    code = (body.code or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or f"org-{Organization.__tablename__}")[:64]
    if db.query(Organization).filter(Organization.tenant_id == user.tenant_id,
                                      Organization.code == code).first():
        raise HTTPException(409, "组织编码已存在")
    row = Organization(tenant_id=user.tenant_id, name=name, code=code, parent_id=body.parent_id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name, "code": row.code, "parent_id": row.parent_id}


@router.get("/projects")
def list_projects(org_id: str | None = None, db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    query = db.query(Project).filter(Project.tenant_id == user.tenant_id, Project.status == "active")
    if org_id:
        query = query.filter((Project.org_id == org_id) | (Project.org_id.is_(None)))
    rows = query.order_by(Project.created_at).all()
    return {"items": [{"id": row.id, "name": row.name, "code": row.code, "org_id": row.org_id} for row in rows]}


@router.post("/projects", status_code=201)
def create_project(body: ProjectCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    name = body.name.strip()
    if db.query(Project).filter(Project.tenant_id == user.tenant_id, Project.name == name).first():
        raise HTTPException(409, "项目名称已存在")
    code = (body.code or f"project-{abs(hash(name)) % 100000000}")[:64]
    if db.query(Project).filter(Project.tenant_id == user.tenant_id, Project.code == code).first():
        raise HTTPException(409, "项目编码已存在")
    row = Project(tenant_id=user.tenant_id, name=name, code=code, org_id=body.org_id)
    db.add(row); db.commit(); db.refresh(row)
    return {"id": row.id, "name": row.name, "code": row.code, "org_id": row.org_id}
