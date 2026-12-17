from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.models import User
from app.services.behavior import record_event


router = APIRouter(prefix="/auth", tags=["认证"])


class LoginBody(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginBody, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "账号或密码错误")
    if user.status != "enabled":
        raise HTTPException(403, "账号已停用")
    record_event(db, user, "login", metadata={"auth": "password"})
    return {"access_token": create_access_token(user.id), "token_type": "bearer", "expires_in": 1800,
            "user": {"id": user.id, "username": user.username, "display_name": user.display_name, "role": user.role}}


@router.get("/me")
def me(user: User = Depends(current_user)):
    modules = ["search", "qa", "graph", "ingest", "assets", "apps"]
    if user.role == "admin":
        modules.append("permissions")
    return {"id": user.id, "username": user.username, "display_name": user.display_name,
            "department": user.department, "role": user.role, "modules": modules}
