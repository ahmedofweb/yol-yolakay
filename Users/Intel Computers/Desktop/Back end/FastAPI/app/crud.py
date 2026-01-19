# crud.py (updated to match new models & schemas)
from sqlalchemy.orm import Session, selectinload, joinedload
from . import models, schemas
from datetime import date
from .auth import get_password_hash, verify_password
from typing import Optional
from sqlalchemy.exc import SQLAlchemyError


# -------------------- User --------------------
def create_user(db: Session, user: schemas.UserCreate):
    hashed_pw = get_password_hash(user.password)
    db_user = models.User(
        name=user.name,
        phone=user.phone,
        email=user.email,
        hashed_password=hashed_pw,
        created_at=date.today()
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

def get_users(db: Session, skip: int = 0, limit: int = 10):
    return db.query(models.User).offset(skip).limit(limit).all()

def authenticate_user(db: Session, email: str, password: str) -> Optional[models.User]:
    db_user = db.query(models.User).filter(models.User.email == email).first()
    if not db_user:
        return None
    if not verify_password(password, db_user.hashed_password):
        return None
    return db_user

def update_user(db: Session, db_user: models.User, user_update: schemas.UserUpdate):
    for field, value in user_update.dict(exclude_unset=True).items():
        setattr(db_user, field, value)
    db.commit()
    db.refresh(db_user)
    return db_user


# -------------------- Driver Profile --------------------
def create_driver_profile(db: Session, profile: schemas.DriverProfileCreate):
    """
    Create or update a driver profile for an existing user.
    """
    user = db.query(models.User).filter(models.User.id == profile.user_id).first()
    if not user:
        raise ValueError("User not found")

    user.is_driver = True  # mark as driver

    db_profile = models.DriverProfile(
        user_id=profile.user_id,
        license_number=profile.license_number,
        experience=profile.experience,
        verified=False,
    )
    db.add(db_profile)
    db.commit()
    db.refresh(db_profile)
    return db_profile


def get_driver_profiles(db: Session, skip: int = 0, limit: int = 10):
    return db.query(models.DriverProfile).offset(skip).limit(limit).all()


def get_driver_profile(db: Session, user_id: int):
    return (
        db.query(models.DriverProfile)
        .options(joinedload(models.DriverProfile.user))
        .filter(models.DriverProfile.user_id == user_id)
        .first()
    )

# -------------------- Journey --------------------
def create_journey(db: Session, journey: schemas.JourneyCreate):
    """Create a journey safely with validation and cleaned departure_time."""
    # Defensive validation (in addition to schema checks)
    if journey.available_seats < 1:
        raise ValueError("available_seats must be at least 1")
    if journey.available_seats > 8:
        raise ValueError("available_seats cannot exceed 8")
    if journey.departure_day < date.today():
        raise ValueError("Departure day cannot be in the past")

    # Clean up the departure time (no seconds/micros)
    clean_time = journey.departure_time.replace(second=0, microsecond=0)

    data = journey.model_dump(by_alias=True)

    db_obj = models.Journey(
        from_=data["from"],
        to_=data["to"],
        driver_id=data["driver_id"],     # your model uses driver_id
        car_id=data.get("car_id"),
        price=data["price"],
        departure_day=data["departure_day"],
        departure_time=clean_time,
        estimated_traveltime=data.get("estimated_traveltime"),
        available_seats=data["available_seats"],
        drivermessage=data.get("drivermessage")
    )

    try:
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj
    except SQLAlchemyError as e:
        db.rollback()
        raise e


def get_journeys(db: Session, skip: int = 0, limit: int = 10):
    return db.query(models.Journey).offset(skip).limit(limit).all()


def get_journey(db: Session, journey_id: int):
    return db.get(models.Journey, journey_id)


# -------------------- Booking --------------------
MAX_ACTIVE_BOOKINGS_PER_USER = 3

def create_booking(db: Session, booking: schemas.BookingCreate):
    journey = db.query(models.Journey).filter(models.Journey.id == booking.journey_id).first()
    if not journey:
        raise ValueError("Journey not found")
    if booking.seats_reserved <= 0:
        raise ValueError("seats_reserved must be positive")

    # Prevent duplicate or too many active bookings
    existing = db.query(models.Booking).filter(
        models.Booking.user_id == booking.user_id,
        models.Booking.journey_id == booking.journey_id,
        models.Booking.status.in_(["pending", "confirmed"])
    ).first()
    if existing:
        raise ValueError("You already have an active booking for this journey")
    active_count = db.query(models.Booking).filter(
        models.Booking.user_id == booking.user_id,
        models.Booking.status.in_(["pending", "confirmed"])
    ).count()
    if active_count >= MAX_ACTIVE_BOOKINGS_PER_USER:
        raise ValueError(f"User has reached the limit of {MAX_ACTIVE_BOOKINGS_PER_USER} active bookings")

    if booking.seats_reserved > journey.available_seats:
        raise ValueError("Not enough available seats for this booking request")

    try:
        db_obj = models.Booking(
            user_id=booking.user_id,
            journey_id=booking.journey_id,
            seats_reserved=booking.seats_reserved,
            status="pending"
        )
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)

        # Auto-create pending payment
        payment_obj = models.Payment(
            booking_id=db_obj.id,
            amount=journey.price * booking.seats_reserved,
            method=getattr(booking, "method", "card"),
            status="pending"
        )
        db.add(payment_obj)
        db.commit()
        db.refresh(payment_obj)

        return db_obj
    except Exception:
        db.rollback()
        raise


def confirm_booking(db: Session, booking_id: int, driver_id: int = None):
    booking = db.query(models.Booking).filter(models.Booking.id == booking_id).first()
    if not booking:
        raise ValueError("Booking not found")
    if booking.status != "pending":
        raise ValueError(f"Only pending bookings can be confirmed (current: {booking.status})")

    # lock journey row for update
    journey = db.query(models.Journey).filter(models.Journey.id == booking.journey_id).with_for_update().first()
    if not journey:
        raise ValueError("Journey not found")
    # driver_id param should match journey.driver_id (keep old behavior)
    if driver_id is not None and journey.driver_id != driver_id:
        raise PermissionError("Driver not authorized to confirm this booking")

    if journey.available_seats < booking.seats_reserved:
        raise ValueError("Not enough available seats to confirm this booking")

    # Reduce seats
    journey.available_seats -= booking.seats_reserved
    if journey.available_seats <= 0:
        journey.is_active = False
    booking.status = "confirmed"

    try:
        db.add_all([journey, booking])
        db.commit()
        db.refresh(booking)

        # Capture Payment
        payment = db.query(models.Payment).filter(models.Payment.booking_id == booking.id).first()
        if not payment:
            raise ValueError("Associated payment not found")

        # Payme SDK capture simulation (keep as placeholder)
        success = True  # replace with actual SDK call
        if success:
            payment.status = "paid"
        else:
            payment.status = "failed"
            booking.status = "pending"
            journey.available_seats += booking.seats_reserved
            journey.is_active = True
            db.add_all([booking, journey])

        db.add(payment)
        db.commit()
        db.refresh(payment)
        return booking
    except Exception:
        db.rollback()
        raise


def cancel_booking(db: Session, booking_id: int, by_user: bool = True):
    booking = db.query(models.Booking).filter(models.Booking.id == booking_id).first()
    if not booking:
        raise ValueError("Booking not found")

    if booking.status == "cancelled":
        return booking

    try:
        if booking.status == "confirmed" and booking.seats_reserved > 0:
            journey = db.query(models.Journey).filter(models.Journey.id == booking.journey_id).first()
            if journey:
                journey.available_seats += booking.seats_reserved
                if journey.available_seats > 0:
                    journey.is_active = True
                db.add(journey)

        booking.status = "cancelled"
        db.add(booking)
        db.commit()
        db.refresh(booking)
        return booking
    except SQLAlchemyError:
        db.rollback()
        raise


def get_bookings(db: Session, skip: int = 0, limit: int = 10):
    return db.query(models.Booking).offset(skip).limit(limit).all()


def get_booking(db: Session, booking_id: int):
    return db.get(models.Booking, booking_id)


def get_booking_with_details(db: Session, booking_id: int):
    booking = (
        db.query(models.Booking)
        .options(
            joinedload(models.Booking.user),
            joinedload(models.Booking.journey)
                .joinedload(models.Journey.driver)
                .joinedload(models.User.driver_profile),
            joinedload(models.Booking.journey).joinedload(models.Journey.car),
        )
        .filter(models.Booking.id == booking_id)
        .first()
    )

    if not booking:
        return None

    journey = booking.journey
    driver_user = journey.driver
    driver_profile = driver_user.driver_profile

    journey_out = schemas.JourneyWithDriver(
        id=journey.id,
        driver=schemas.DriverWithJourneys(
            id=driver_profile.id,      # DriverProfile.id
            user_id=driver_user.id,    # 🔑 REQUIRED
            name=driver_user.name,
            phone=driver_user.phone,
            email=driver_user.email,
            journeys=[],               # not needed here
        ),
        car=schemas.CarShort.from_orm(journey.car) if journey.car else None,
    )

    return schemas.BookingWithUserJourney(
        id=booking.id,
        user_id=booking.user_id,
        journey_id=booking.journey_id,
        seats_reserved=booking.seats_reserved,
        status=booking.status,
        time=booking.time,
        user=schemas.User.from_orm(booking.user),
        journey=journey_out,
    )


def get_active_bookings_for_user(db: Session, user_id: int, skip: int = 0, limit: int = 50):
    return (
        db.query(models.Booking)
        .options(joinedload(models.Booking.journey), joinedload(models.Booking.user))
        .filter(models.Booking.user_id == user_id, models.Booking.status.in_(["pending", "confirmed"]))
        .offset(skip)
        .limit(limit)
        .all()
    )


def create_payment(db: Session, payment: schemas.PaymentCreate):
    # 1️⃣ Fetch booking
    booking = db.query(models.Booking).filter(models.Booking.id == payment.booking_id).first()
    if not booking:
        raise ValueError("Booking not found")

    # 2️⃣ Fetch journey
    journey = db.query(models.Journey).filter(models.Journey.id == booking.journey_id).first()
    if not journey:
        raise ValueError("Journey not found")

    # 3️⃣ Auto-calc amount
    total_amount = journey.price * booking.seats_reserved

    # 4️⃣ Create payment
    db_obj = models.Payment(
        booking_id=payment.booking_id,
        amount=total_amount,
        method=payment.method,
        status=getattr(payment, "status", "pending")
    )

    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)

    # 5️⃣ Attach booking object for WS notification usage
    db_obj.booking = booking

    return db_obj


def get_payments(db: Session, skip: int = 0, limit: int = 10):
    return (
        db.query(models.Payment)
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_payment(db: Session, payment_id: int):
    payment = db.get(models.Payment, payment_id)
    if payment:
        # 🔥 FIX: load booking relationship
        payment.booking = db.query(models.Booking).filter(models.Booking.id == payment.booking_id).first()
    return payment

# -------------------- Chat --------------------
def create_chat(db: Session, chat: schemas.ChatCreate):
    # ChatCreate schema maps legacy user_id/driver_id to user_a_id/user_b_id if provided
    data = chat.model_dump()
    a = data.get("user_a_id") or data.get("user_id")
    b = data.get("user_b_id") or data.get("driver_id")
    if not a or not b:
        raise ValueError("Both participant IDs must be provided")

    # Optional: normalize order to reduce duplicates (store smaller id as user_a_id)
    if a > b:
        a, b = b, a

    db_obj = models.Chat(
        user_a_id=a,
        user_b_id=b,
        journey_id=data.get("journey_id")
    )
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj


def get_chats(db: Session, skip: int = 0, limit: int = 10):
    return db.query(models.Chat).offset(skip).limit(limit).all()


def get_chat(db: Session, chat_id: int):
    return db.get(models.Chat, chat_id)


# ---------------- Car ----------------
def create_car(db: Session, car: schemas.CarCreate):
    db_car = models.Car(**car.model_dump(by_alias=True))
    db.add(db_car)
    db.commit()
    db.refresh(db_car)
    return db_car


def get_cars(db: Session, skip: int = 0, limit: int = 10):
    return db.query(models.Car).offset(skip).limit(limit).all()


def get_car(db: Session, car_id: int):
    return db.get(models.Car, car_id)


# ---------------- Message ----------------
def create_message(db: Session, message: schemas.MessageCreate):
    # Validate existence of referenced chat & sender (optional)
    if not db.get(models.Chat, message.chat_id):
        raise ValueError("Chat not found")
    if not db.get(models.User, message.sender_id):
        raise ValueError("Sender user not found")

    db_msg = models.Message(**message.model_dump())
    db.add(db_msg)

    # update chat last message preview atomically
    try:
        # flush so we have db_msg.id etc if needed
        db.flush()
        # update chat summary
        chat = db.get(models.Chat, message.chat_id)
        if chat:
            chat.last_message = message.text if getattr(message, "text", None) else "Attachment"
            chat.last_message_time = db_msg.sent_at or db_msg.read_at
            db.add(chat)

        db.commit()
        db.refresh(db_msg)
        return db_msg
    except Exception:
        db.rollback()
        raise


def get_messages(db: Session, skip: int = 0, limit: int = 10):
    return db.query(models.Message).offset(skip).limit(limit).all()


def get_message(db: Session, message_id: int):
    return db.get(models.Message, message_id)

def get_driver_with_journeys(db: Session, user_id: int):
    user = (
        db.query(models.User)
        .options(selectinload(models.User.driver_journeys))
        .filter(models.User.id == user_id, models.User.is_driver == True)
        .first()
    )

    if not user or not user.driver_profile:
        return None

    dp = user.driver_profile

    return schemas.DriverWithJourneys(
        id=dp.id,                    # DriverProfile.id
        user_id=user.id,             # User.id (FK)
        name=user.name,
        phone=user.phone,
        email=user.email,
        journeys=[schemas.Journey.from_orm(j) for j in user.driver_journeys],
    )


def get_journey_with_relations(db: Session, journey_id: int):
    return (
        db.query(models.Journey)
        .options(
            joinedload(models.Journey.driver).joinedload(models.User.driver_profile),
            selectinload(models.Journey.bookings),
        )
        .filter(models.Journey.id == journey_id)
        .first()
    )
def get_bookings_with_user_and_journey(db: Session, skip: int = 0, limit: int = 100):
    return (
        db.query(models.Booking)
        .options(joinedload(models.Booking.user), joinedload(models.Booking.journey))
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_chat_with_messages(db: Session, chat_id: int):
    """
    Return a chat with all messages, and participants.
    Resolves each message.sender to the User model (compat with old sender_type).
    """
    chat = (
        db.query(models.Chat)
        .options(
            joinedload(models.Chat.user_a),
            joinedload(models.Chat.user_b),
            selectinload(models.Chat.messages)
        )
        .filter(models.Chat.id == chat_id)
        .first()
    )

    if chat and chat.messages:
        for msg in chat.messages:
            # resolve sender from users only (Driver model removed)
            msg.sender_obj = db.query(models.User).filter(models.User.id == msg.sender_id).first()
    return chat


def get_message_with_relations(db: Session, message_id: int):
    msg = (
        db.query(models.Message)
        .options(joinedload(models.Message.chat))
        .filter(models.Message.id == message_id)
        .first()
    )

    if not msg:
        return None

    # Attach sender object dynamically (User only)
    msg.sender_obj = db.query(models.User).filter(models.User.id == msg.sender_id).first()
    return msg
