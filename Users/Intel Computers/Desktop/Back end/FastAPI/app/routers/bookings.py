from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from .. import schemas, crud, database
from ..websocket.manager_instance import notification_manager  # shared singleton
from app.models import User  # <-- important import


router = APIRouter(prefix="/bookings", tags=["bookings"])


def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/", response_model=schemas.Booking, status_code=status.HTTP_201_CREATED)
async def create_booking(booking: schemas.BookingCreate, db: Session = Depends(get_db)):

    # 🔍 1. Check if user exists (YOU MISSED THIS)
    user = db.query(User).filter(User.id == booking.user_id).first()
    if not user:
        raise HTTPException(
            status_code=404,
            detail=f"User with id {booking.user_id} does not exist"
        )

    try:
        # 2. Create booking
        created = crud.create_booking(db=db, booking=booking)

        # 3. Notifications
        await notification_manager.send_personal_notification(
            created.user_id,
            {
                "type": "booking_created",
                "booking_id": created.id,
                "status": created.status,
                "message": "Your booking request has been created.",
            },
        )

        journey = getattr(created, "journey", None)
        driver_id = getattr(journey, "driver_id", None) if journey else None
        if driver_id:
            await notification_manager.send_personal_notification(
                driver_id,
                {
                    "type": "new_booking_request",
                    "booking_id": created.id,
                    "status": created.status,
                    "message": "You have a new booking request.",
                },
            )

        return created

    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

    except Exception as e:
        import traceback
        print("🔥 DEBUG ERROR:", e)
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("", response_model=list[schemas.Booking])
@router.get("/", response_model=list[schemas.Booking])
def read_bookings(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    return crud.get_bookings(db=db, skip=skip, limit=limit)


@router.put("/{booking_id}/confirm", response_model=schemas.Booking)
async def confirm_booking(booking_id: int, driver_id: int, db: Session = Depends(get_db)):
    """
    Driver confirms a booking.
    Sends real-time notification to the passenger.
    """
    try:
        updated = crud.confirm_booking(db=db, booking_id=booking_id, driver_id=driver_id)

        # 🔔 Notify passenger
        await notification_manager.send_personal_notification(
            updated.user_id,
            {
                "type": "booking_confirmed",
                "booking_id": updated.id,
                "status": updated.status,
                "message": "Your booking has been confirmed by the driver.",
            },
        )

        return updated

    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/{booking_id}/cancel", response_model=schemas.Booking)
async def cancel_booking(booking_id: int, db: Session = Depends(get_db)):
    """
    User cancels a booking.
    Sends real-time notification to the user (and optionally to driver).
    """
    try:
        updated = crud.cancel_booking(db=db, booking_id=booking_id, by_user=True)

        # 🔔 Notify passenger
        await notification_manager.send_personal_notification(
            updated.user_id,
            {
                "type": "booking_cancelled",
                "booking_id": updated.id,
                "status": updated.status,
                "message": "Your booking has been cancelled.",
            },
        )

        # 🔔 Notify driver (optional)
        journey = getattr(updated, "journey", None)
        driver_id = getattr(journey, "driver_id", None) if journey is not None else None
        if driver_id:
            await notification_manager.send_personal_notification(
                driver_id,
                {
                    "type": "booking_cancelled_driver",
                    "booking_id": updated.id,
                    "status": updated.status,
                    "message": "A passenger cancelled their booking.",
                },
            )

        return updated

    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{booking_id}/details", response_model=schemas.BookingWithUserJourney)
def get_booking_details(booking_id: int, db: Session = Depends(get_db)):
    booking = crud.get_booking_with_details(db, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    return booking


@router.get("/active/{user_id}", response_model=list[schemas.BookingWithUserJourney])
def get_active_bookings(user_id: int, db: Session = Depends(get_db), skip: int = 0, limit: int = 50):
    bookings = crud.get_active_bookings_for_user(db=db, user_id=user_id, skip=skip, limit=limit)
    return bookings
