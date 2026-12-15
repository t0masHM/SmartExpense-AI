from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import settings
from app.models import User


def seed_demo_user(db: Session) -> None:
    exists = db.scalar(select(User).where(User.email == settings.demo_email))
    if exists:
        return
    db.add(
        User(
            email=settings.demo_email,
            name=settings.demo_name,
            password_hash=hash_password(settings.demo_password),
            role="admin",
        )
    )
    db.commit()
