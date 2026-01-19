# journeys.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from .. import schemas, crud, models, database

router = APIRouter(prefix="/journeys", tags=["journeys"])

def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/", response_model=schemas.Journey)
def create_journey(journey: schemas.JourneyCreate, db: Session = Depends(get_db)):
    # ✅ Check driver exists (User with is_driver True or driver_profile present)
    driver_user = db.query(models.User).filter(models.User.id == journey.driver_id).first()
    if not driver_user or (not driver_user.is_driver and not driver_user.driver_profile):
        raise HTTPException(status_code=404, detail="Driver (user) not found or not a driver")

    # ✅ Check car exists if provided
    if journey.car_id:
        car = db.query(models.Car).filter(models.Car.id == journey.car_id).first()
        if not car:
            raise HTTPException(status_code=404, detail="Car not found")

    # ✅ Prevent duplicate journey (same driver, from, to, day, and time)
    duplicate = (
        db.query(models.Journey)
        .filter(
            models.Journey.driver_id == journey.driver_id,
            models.Journey.from_ == journey.from_,
            models.Journey.to_ == journey.to_,
            models.Journey.departure_day == journey.departure_day,
            models.Journey.departure_time == journey.departure_time,
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail="A journey with the same driver, route, and time already exists"
        )

    try:
        return crud.create_journey(db=db, journey=journey)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.get("", response_model=list[schemas.Journey])
@router.get("/", response_model=list[schemas.Journey])
def read_journeys(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    return crud.get_journeys(db=db, skip=skip, limit=limit)


@router.get("/{journey_id}/", response_model=schemas.JourneyDetail)
def get_journey_details(journey_id: int, db: Session = Depends(get_db)):
    journey = crud.get_journey_with_relations(db, journey_id)
    if not journey:
        raise HTTPException(status_code=404, detail="Journey not found")

    reserved = sum(
        (b.seats_reserved or 0)
        for b in journey.bookings
        if b.status != "cancelled"
    )

    remaining = (journey.available_seats or 0) - reserved

    driver_schema = None
    if journey.driver:
        driver_schema = crud.get_driver_with_journeys(db, journey.driver.id)

    return {
        "id": journey.id,
        "driver": driver_schema,
        "remaining_seats": remaining,
    }
