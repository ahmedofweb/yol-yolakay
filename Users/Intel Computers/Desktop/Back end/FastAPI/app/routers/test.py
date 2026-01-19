from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
import app.models

router = APIRouter(prefix="/test", tags=["TEST"])

@router.get("/users")
def test_users(db: Session = Depends(get_db)):
    return db.query(app.models.User).all()
