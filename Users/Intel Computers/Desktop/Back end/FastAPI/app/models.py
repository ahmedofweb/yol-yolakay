# models.py
from sqlalchemy import (
    Column, Integer, String, Date, DateTime, Time, SmallInteger,
    ForeignKey, Boolean, Text, CheckConstraint, UniqueConstraint
)
from sqlalchemy.sql import func
from .database import Base
from datetime import datetime
from sqlalchemy.orm import relationship, foreign

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    phone = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    # general profile fields you asked to keep inside User
    avatar_url = Column(String, nullable=True)
    bio = Column(Text, nullable=True)
    language = Column(String(10), nullable=True)
    is_driver = Column(Boolean, default=False, nullable=False)

    # relationships
    bookings = relationship("Booking", back_populates="user", cascade="all, delete-orphan")
    # chats where this user is participant (see Chat.foreign_keys)
    chats_as_a = relationship("Chat", back_populates="user_a", foreign_keys="Chat.user_a_id", cascade="all, delete-orphan")
    chats_as_b = relationship("Chat", back_populates="user_b", foreign_keys="Chat.user_b_id", cascade="all, delete-orphan")

    # journeys where this user acts as the driver
    driver_journeys = relationship("Journey", back_populates="driver", cascade="all, delete-orphan")

    # cars belonging to this user
    cars = relationship("Car", back_populates="user", cascade="all, delete-orphan")

    # one-to-one driver profile (if present)
    driver_profile = relationship("DriverProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")

    # all sent messages by this user
    sent_messages = relationship(
        "Message",
        primaryjoin="User.id==foreign(Message.sender_id)",
        viewonly=True
    )


class DriverProfile(Base):
    __tablename__ = "driver_profiles"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    rate = Column(String, nullable=True)               # e.g. average rating as text or float stored as string here
    experience = Column(SmallInteger, nullable=True)   # years of experience
    license_number = Column(String, nullable=True)
    verified = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="driver_profile")


class Journey(Base):
    __tablename__ = "journeys"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    from_ = Column("from", String, nullable=False)
    to_ = Column("to", String, nullable=False)

    # driver is a user
    driver_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    car_id = Column(Integer, ForeignKey("cars.id"), nullable=True)

    price = Column(Integer, nullable=False)
    created_at = Column(Date, server_default=func.current_date())
    departure_day = Column(Date, nullable=False)
    departure_time = Column(Time, nullable=False)
    estimated_traveltime = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    available_seats = Column(SmallInteger, nullable=False)
    drivermessage = Column(String, nullable=True)

    __table_args__ = (
        CheckConstraint("available_seats >= 0", name="ck_available_seats_nonnegative"),
    )

    driver = relationship("User", back_populates="driver_journeys")
    car = relationship("Car", back_populates="journeys")
    bookings = relationship("Booking", back_populates="journey", cascade="all, delete-orphan")
    chats = relationship("Chat", back_populates="journey")


class Booking(Base):
    __tablename__ = "bookings"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    journey_id = Column(Integer, ForeignKey("journeys.id"), nullable=False)
    seats_reserved = Column(SmallInteger, nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    time = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="bookings")
    journey = relationship("Journey", back_populates="bookings")
    payments = relationship("Payment", back_populates="booking")



class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False)
    amount = Column(Integer, nullable=False)
    method = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    time = Column(DateTime(timezone=True), server_default=func.now())

    booking = relationship("Booking", back_populates="payments")


class Chat(Base):
    __tablename__ = "chats"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    # participants (2 users)
    user_a_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    user_b_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    # optional journey context (chat about a ride)
    journey_id = Column(Integer, ForeignKey("journeys.id"), nullable=True)

    # metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_message = Column(String, nullable=True)
    last_message_time = Column(DateTime(timezone=True))

    # relationships
    user_a = relationship("User", foreign_keys=[user_a_id], back_populates="chats_as_a")
    user_b = relationship("User", foreign_keys=[user_b_id], back_populates="chats_as_b")
    journey = relationship("Journey", back_populates="chats")
    messages = relationship("Message", back_populates="chat", cascade="all, delete-orphan")

    __table_args__ = (
        # ensure unique chat per user pair per journey, regardless of user order
        UniqueConstraint("user_a_id", "user_b_id", "journey_id", name="uq_chat_participants_journey"),
    )



class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(Integer, ForeignKey("chats.id"), nullable=False)
    sender_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    text = Column(Text, nullable=True)
    attachment_url = Column(String, nullable=True)  # optional file/image
    sent_at = Column(DateTime(timezone=True), server_default=func.now())
    read_at = Column(DateTime(timezone=True), nullable=True)
    is_read = Column(Boolean, default=False)

    chat = relationship("Chat", back_populates="messages")
    sender = relationship("User")


class Car(Base):
    __tablename__ = "cars"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))   # car owner (previously driver_id)
    model  = Column(String, nullable=True)
    ac = Column(Boolean, default=False)
    color = Column(String, nullable=True)
    vehicle_number = Column(String, unique=True, index=True)
    vehicle_photo = Column(String, nullable=True)  # path or URL
    extra_features = Column(Text, nullable=True)

    user = relationship("User", back_populates="cars")
    journeys = relationship("Journey", back_populates="car")


