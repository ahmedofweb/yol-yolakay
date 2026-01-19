# schemas.py (updated to match your current models)
from datetime import date, time as time_t, datetime
from pydantic import (
    BaseModel, Field, EmailStr, ConfigDict, constr, conint, confloat,
    field_validator, model_validator, ValidationError
)
from typing import Optional, List, Dict

# ---------------- Auth ----------------
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    id: Optional[int] = None
    email: Optional[EmailStr] = None
    role: Optional[str] = None

# ---------------- User ----------------
class UserBase(BaseModel):
    name: constr(min_length=2, max_length=50)
    phone: constr(pattern=r"^\+?\d{9,15}$")
    email: EmailStr

class UserCreate(UserBase):
    password: constr(min_length=6, max_length=50)

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(UserBase):
    id: int
    created_at: Optional[datetime] = None
    avatar_url: Optional[str] = None
    bio: Optional[str] = None
    language: Optional[str] = None
    is_driver: bool = False

    model_config = ConfigDict(from_attributes=True)

class UserUpdate(BaseModel):
    name: Optional[str]
    phone: Optional[str]
    email: Optional[str]
    bio: Optional[str]
    language: Optional[str]
    avatar_url: Optional[str]
    is_driver: Optional[bool]

    model_config = ConfigDict(from_attributes=True)
class DriverProfileBase(BaseModel):
    user_id: int                      # 🔑 MUST stay (link to User)
    license_number: Optional[str] = None
    experience: Optional[conint(ge=0, le=50)] = None
    rate: Optional[confloat(ge=0, le=5)] = None
    verified: bool = False


class DriverProfileCreate(DriverProfileBase):
    """
    Used when creating a driver profile for an existing user.
    """
    pass


class DriverProfileUpdate(BaseModel):
    """
    Used for updating an existing driver profile.
    """
    license_number: Optional[str] = None
    experience: Optional[conint(ge=0, le=50)] = None
    rate: Optional[confloat(ge=0, le=5)] = None
    verified: Optional[bool] = None


class DriverProfileOut(BaseModel):
    id: int
    user_id: int                      # 🔑 CRITICAL FOR FRONTEND CHECKS
    license_number: Optional[str] = None
    experience: Optional[int] = None
    rate: Optional[float] = None
    verified: bool
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

# ---------------- Journey ----------------
class JourneyBase(BaseModel):
    # use alias "from" and "to" when parsing JSON, but internal attr names are from_ and to_
    from_: constr(min_length=2, max_length=100) = Field(alias="from")
    to_: constr(min_length=2, max_length=100) = Field(alias="to")
    driver_id: int
    car_id: Optional[int] = None
    price: conint(gt=0)
    departure_day: date
    departure_time: time_t
    estimated_traveltime: Optional[constr(max_length=50)] = None
    available_seats: conint(ge=0, le=8)
    drivermessage: Optional[constr(max_length=250)] = None

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("from_", "to_")
    @classmethod
    def validate_location(cls, v: str, info):
        # keep your simpler validation: letters and spaces only
        if not v.replace(" ", "").isalpha():
            raise ValueError(f"{info.field_name.capitalize()} place name is incorrect, only letters allowed")
        return v

    @field_validator("departure_time")
    @classmethod
    def strip_seconds(cls, v: time_t):
        return v.replace(second=0, microsecond=0)


class JourneyCreate(JourneyBase):
    @field_validator("departure_day")
    @classmethod
    def check_departure_day(cls, v: date):
        if v < date.today():
            raise ValueError("Departure day cannot be in the past")
        return v


class Journey(JourneyBase):
    id: int
    is_active: bool
    created_at: Optional[date] = None

    model_config = ConfigDict(
        from_attributes=True,     # ✅ REQUIRED for from_orm
        populate_by_name=True
    )

    @field_validator("departure_time", mode="before")
    @classmethod
    def serialize_departure_time(cls, v: time_t):
        return v.replace(second=0, microsecond=0)

# ---------------- Booking ----------------
class BookingBase(BaseModel):
    user_id: int
    journey_id: int
    seats_reserved: conint(ge=1, le=8)
    status: Optional[str] = "pending"


class BookingCreate(BookingBase):
    pass


class Booking(BookingBase):
    id: int
    time: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ---------------- Payment ----------------
class PaymentBase(BaseModel):
    booking_id: int
    method: constr(min_length=2, max_length=20)
    status: Optional[str] = "pending"


class PaymentCreate(PaymentBase):
    pass


class Payment(PaymentBase):
    id: int
    amount: int
    time: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

# ---------------- Car ----------------
class CarBase(BaseModel):
    # model uses user_id (owner) not driver_id
    user_id: int = Field(..., alias="user_id")
    model: Optional[str] = None
    ac: bool = False
    color: Optional[str] = None
    vehicle_number: constr(strip_whitespace=True, min_length=3, max_length=20)
    vehicle_photo: Optional[str] = None
    extra_features: Optional[str] = None

    model_config = ConfigDict(populate_by_name=True)


class CarCreate(CarBase):
    pass


class Car(CarBase):
    id: int

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# ---------------- Message ----------------
class MessageBase(BaseModel):
    chat_id: int
    sender_id: int
    # optional compatibility field - you keep it in model, but it's optional
    text: Optional[constr(strip_whitespace=True, min_length=1)] = None
    attachment_url: Optional[str] = None
    read_at: Optional[datetime] = None
    is_read: Optional[bool] = False

    model_config = ConfigDict(populate_by_name=True)

    @model_validator(mode="after")
    def check_text_or_attachment(self):
        # ensure at least text or attachment is present
        if not (self.text or self.attachment_url):
            raise ValueError("Message must contain text or an attachment_url")
        return self


class MessageCreate(MessageBase):
    pass


class Message(MessageBase):
    id: int
    sent_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class MessageDetail(Message):
    # unified sender payload (populated by router/service)
    sender: Optional[Dict] = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# ---------------- Chat ----------------
class ChatBase(BaseModel):
    # current model uses user_a_id and user_b_id.
    # Keep backward-compatible aliases for older API where you had `user_id` and `driver_id`.
    user_a_id: int = Field(..., alias="user_a_id")
    user_b_id: int = Field(..., alias="user_b_id")
    journey_id: Optional[int] = None

    model_config = ConfigDict(populate_by_name=True)


class ChatCreate(ChatBase):
    pass


class Chat(ChatBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    # keep both old and new preview fields for compatibility
    last_message: Optional[str] = None
    last_message_time: Optional[datetime] = None

    # keep old naming so existing clients can still read these properties
    last_message_text: Optional[str] = None
    last_message_time_legacy: Optional[datetime] = None

    # keep unread counters compatibility: unread_user / unread_driver
    unread_user: Optional[int] = 0
    unread_driver: Optional[int] = 0

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ChatWithMessages(Chat):
    participant_a: Optional[User] = None
    participant_b: Optional[User] = None
    messages: List[MessageDetail] = []

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# ---------------- Other Nested DTOs ----------------
class DriverWithJourneys(BaseModel):
    id: int
    name: str
    user_id: int
    # optional fields kept for compatibility
    phone: Optional[str] = None
    email: Optional[str] = None
    journeys: List["Journey"] = []

    model_config = ConfigDict(from_attributes=True)


class JourneyDetail(BaseModel):
    id: int
    driver: Optional["DriverWithJourneys"] = None
    remaining_seats: int

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class CarShort(BaseModel):
    id: int
    model: Optional[str] = None
    plate_number: Optional[str] = None
    color: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class JourneyWithDriver(BaseModel):
    id: int
    driver: Optional[DriverWithJourneys] = None
    car: Optional[CarShort] = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class BookingWithUserJourney(BaseModel):
    id: int
    user_id: int
    journey_id: int
    seats_reserved: int
    status: str
    time: Optional[datetime]

    user: Optional[User] = None
    journey: Optional[JourneyWithDriver] = None

    model_config = ConfigDict(from_attributes=True)


# Resolve forward references
DriverWithJourneys.update_forward_refs()
JourneyDetail.update_forward_refs()
JourneyWithDriver.update_forward_refs()
BookingWithUserJourney.update_forward_refs()
ChatWithMessages.update_forward_refs()
MessageDetail.update_forward_refs()
