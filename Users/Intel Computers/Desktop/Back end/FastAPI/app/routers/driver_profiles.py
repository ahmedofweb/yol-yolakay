# driver_profiles.py
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from .. import schemas, crud, models, database

router = APIRouter(prefix="/driver_profiles", tags=["driver_profiles"])

def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Create driver profile (compatibility: mark user as driver + create profile)
@router.post("/", response_model=schemas.DriverProfileOut, status_code=status.HTTP_201_CREATED)
def create_driver_profile(profile: schemas.DriverProfileCreate, db: Session = Depends(get_db)):
    # Ensure user exists
    user = db.query(models.User).filter(models.User.id == profile.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Prevent duplicate profile
    existing = db.query(models.DriverProfile).filter(models.DriverProfile.user_id == profile.user_id).first()
    if existing:
        raise HTTPException(status_code=409, detail="Driver profile already exists for this user")

    try:
        # mark user as driver and create profile
        user.is_driver = True
        db.add(user)
        db.commit()
        db.refresh(user)
        dp = crud.create_driver_profile(db=db, profile=profile)
        return dp
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/", response_model=list[schemas.DriverProfileOut])
def read_driver_profiles(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    return crud.get_driver_profiles(db=db, skip=skip, limit=limit)


@router.get("/{user_id}", response_model=schemas.DriverProfileOut)
def read_driver_profile(user_id: int, db: Session = Depends(get_db)):
    dp = crud.get_driver_profile(db=db, user_id=user_id)
    if not dp:
        raise HTTPException(status_code=404, detail="Driver profile not found")
    return dp


# Get driver (user) with journeys (preserves previous endpoint)
@router.get("/{driver_id}/with-journeys", response_model=schemas.DriverWithJourneys)
def get_driver_journeys(driver_id: int, db: Session = Depends(get_db)):
    driver = crud.get_driver_with_journeys(db, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    return driver
