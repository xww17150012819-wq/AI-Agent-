from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import Document, User, UserPermission


bearer = HTTPBearer(auto_error=False)


def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录")
    user_id = decode_access_token(credentials.credentials)
    user = db.get(User, user_id) if user_id else None
    if not user or user.status != "enabled":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已失效")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员权限")
    return user


def document_scope_query(db: Session, user: User):
    """Return the document query restricted by the user's explicit grant."""
    query = db.query(Document).filter(Document.tenant_id == user.tenant_id)
    if user.role == "admin":
        return query
    grant = db.query(UserPermission).filter(
        UserPermission.tenant_id == user.tenant_id, UserPermission.user_id == user.id
    ).first()
    if not grant or grant.access_level == "none":
        return query.filter(Document.id == "__no_document__")
    if grant.access_level == "system":
        return query
    # 上传者始终可以访问自己创建的材料，避免个人知识资产因组织/项目权限被隐藏。
    own = Document.created_by == user.id
    category_filter = True
    if getattr(grant, "category_scope", "own") == "own" and user.department:
        department = user.department.replace("部", "").replace("中心", "")
        if department:
            category_filter = Document.category.contains(department)
    if grant.access_level == "company":
        return query.filter(or_(and_(Document.scope_type == "company", category_filter), own))
    if grant.access_level == "project" and grant.project_ids:
        return query.filter(or_(and_(Document.scope_type == "project", Document.project_id.in_(grant.project_ids), category_filter), own))
    return query.filter(own)


def document_allowed(db: Session, user: User, doc: Document | None) -> bool:
    if not doc or doc.tenant_id != user.tenant_id:
        return False
    return document_scope_query(db, user).filter(Document.id == doc.id).first() is not None
