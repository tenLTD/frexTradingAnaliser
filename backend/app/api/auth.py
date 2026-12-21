from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import User
from app.schemas.auth import LoginRequest, Token
from app.authentication.security import verify_password, create_access_token, get_password_hash

router = APIRouter(prefix="/auth", tags=["auth"])


def ensure_local_admin(db: Session) -> None:
    # Local-dev bootstrap only. No default credentials are exposed to clients.
    # Real user management will be added in later phases.
    existing = db.query(User).filter(User.email == "admin@local").first()
    if not existing:
        db.add(User(email="admin@local", hashed_password=get_password_hash("admin-change-me"), is_active=True))
        db.commit()


@router.post("/login", response_model=Token)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    ensure_local_admin(db)
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return Token(access_token=create_access_token(subject=user.email))
