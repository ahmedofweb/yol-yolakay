# auth.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import timedelta

from .. import schemas, models, database, auth

router = APIRouter(prefix="/auth", tags=["auth"])

def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ---------------------- USER LOGIN ----------------------
@router.post("/login/user")
def login_user(form: schemas.UserLogin, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == form.email).first()
    if not user or not auth.verify_password(form.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    # Determine if the user has a driver profile
    is_driver = bool(user.driver_profile) if hasattr(user, "driver_profile") else False

    access_token = auth.create_access_token(
        data={"sub": user.email, "user_id": user.id, "is_driver": is_driver},
        expires_delta=timedelta(minutes=auth.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    return {"access_token": access_token, "token_type": "bearer"}
