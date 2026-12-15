from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import create_token, get_current_user, get_user_by_email, hash_password, normalize_email, verify_password
from app.database import get_db
from app.models import User
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut

router = APIRouter()


def _token(user: User) -> TokenOut:
    return TokenOut(access_token=create_token(user), user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = normalize_email(body.email)
    name = body.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="El nombre debe tener al menos 2 caracteres")
    if get_user_by_email(db, email):
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo")
    user = User(email=email, name=name, password_hash=hash_password(body.password), role="user")
    db.add(user)
    db.commit()
    db.refresh(user)
    return _token(user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    email = normalize_email(body.email)
    user = get_user_by_email(db, email)
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos")
    return _token(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
