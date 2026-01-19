# message.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from starlette.responses import JSONResponse
from .. import schemas, crud, models, database

router = APIRouter(prefix="/messages", tags=["messages"])

def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/", response_model=schemas.MessageDetail)
def create_message(message: schemas.MessageCreate, db: Session = Depends(get_db)):
    # Validate chat exists
    chat = db.query(models.Chat).filter(models.Chat.id == message.chat_id).first()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")

    # Validate sender exists (User only)
    sender = db.query(models.User).filter(models.User.id == message.sender_id).first()
    if not sender:
        raise HTTPException(status_code=404, detail="Sender user not found")

    # Validate participant relation: ensure sender is in chat participants
    if sender.id not in (chat.user_a_id, chat.user_b_id):
        raise HTTPException(status_code=400, detail="Sender is not a participant of this chat")

    try:
        msg = crud.create_message(db=db, message=message)
        db.refresh(msg)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Database error while creating message")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

    # Build sender dict
    sender_dict = {
        "id": sender.id,
        "name": getattr(sender, "name", None),
        "phone": getattr(sender, "phone", None),
        "email": getattr(sender, "email", None),
    }

    response = {
        "id": msg.id,
        "chat_id": msg.chat_id,
        "text": msg.text,
        "sender_id": msg.sender_id,
        "attachment_url": msg.attachment_url,
        "sent_at": msg.sent_at.isoformat() if msg.sent_at else None,
        "read_at": msg.read_at.isoformat() if msg.read_at else None,
        "is_read": msg.is_read,
        "sender": sender_dict,
    }

    return JSONResponse(content=response, status_code=201)


@router.get("", response_model=list[schemas.Message])
@router.get("/", response_model=list[schemas.Message])
def read_messages(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    return crud.get_messages(db=db, skip=skip, limit=limit)


@router.get("/{message_id}", response_model=schemas.MessageDetail)
def read_message_details(message_id: int, db: Session = Depends(get_db)):
    msg = crud.get_message_with_relations(db, message_id)
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")

    # Resolve sender (User only)
    sender = db.query(models.User).filter(models.User.id == msg.sender_id).first()
    sender_dict = None
    if sender:
        sender_dict = {
            "id": sender.id,
            "name": getattr(sender, "name", None),
            "phone": getattr(sender, "phone", None),
            "email": getattr(sender, "email", None),
        }

    return {
        "id": msg.id,
        "chat_id": msg.chat_id,
        "text": msg.text,
        "sender_id": msg.sender_id,
        "attachment_url": msg.attachment_url,
        "sent_at": msg.sent_at,
        "read_at": msg.read_at,
        "is_read": msg.is_read,
        "sender": sender_dict,
    }
