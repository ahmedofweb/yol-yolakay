# chat.py
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, Query
from sqlalchemy.orm import Session
from .. import schemas, crud, models, database
from app.websocket.connection_manager import ConnectionManager
from app.database import SessionLocal
from app.auth import verify_token  # your JWT verify function
from datetime import datetime

router = APIRouter(prefix="/chats", tags=["chats"])
manager = ConnectionManager()

def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

# WebSocket endpoint (token-based access)
@router.websocket("/ws/chat/{chat_id}")
async def websocket_endpoint(websocket: WebSocket, chat_id: int, token: str = Query(...)):
    db: Session = SessionLocal()
    try:
        # --- Authenticate user ---
        try:
            user_data = verify_token(token)
        except HTTPException as e:
            await websocket.accept()
            await websocket.send_text(f"❌ Authentication failed: {e.detail}")
            await websocket.close(code=4001)
            return

        user_id = user_data.get("user_id")
        if not user_id:
            await websocket.accept()
            await websocket.send_text("❌ Invalid token payload: user_id missing")
            await websocket.close(code=4002)
            return

        # --- Accept connection and track it ---
        await websocket.accept()
        await manager.connect(chat_id, websocket)
        await websocket.send_text(f"✅ Connected to chat {chat_id}")

        # --- Main message loop ---
        while True:
            data = await websocket.receive_text()

            # Save message to DB
            msg = models.Message(
                chat_id=chat_id,
                text=data,
                sender_id=user_id,
            )
            db.add(msg)
            db.commit()
            db.refresh(msg)

            # Broadcast to all other participants in this chat
            await manager.broadcast_to_others(chat_id, websocket, f"User ({user_id}): {data}")

    except WebSocketDisconnect:
        manager.disconnect(chat_id, websocket)
    finally:
        db.close()

@router.post("/", response_model=schemas.Chat)
def create_chat(chat: schemas.ChatCreate, db: Session = Depends(get_db)):
    # ChatCreate maps legacy user_id/driver_id to user_a_id/user_b_id if provided
    payload = chat.model_dump()
    a = payload.get("user_a_id") or payload.get("user_id")
    b = payload.get("user_b_id") or payload.get("driver_id")
    if not a or not b:
        raise HTTPException(status_code=400, detail="Both participant IDs must be provided")

    # Validate participants exist
    user_a = db.query(models.User).filter(models.User.id == a).first()
    if not user_a:
        raise HTTPException(status_code=404, detail="User A not found")
    user_b = db.query(models.User).filter(models.User.id == b).first()
    if not user_b:
        raise HTTPException(status_code=404, detail="User B not found")

    # Validate journey if provided
    if payload.get("journey_id"):
        journey = db.query(models.Journey).filter(models.Journey.id == payload.get("journey_id")).first()
        if not journey:
            raise HTTPException(status_code=404, detail="Journey not found")

    # Normalize order to avoid duplicate (store smaller id first)
    if a > b:
        a, b = b, a

    existing = (
        db.query(models.Chat)
        .filter(models.Chat.user_a_id == a, models.Chat.user_b_id == b, models.Chat.journey_id == payload.get("journey_id"))
        .first()
    )
    if existing:
        return existing

    return crud.create_chat(db=db, chat=chat)


@router.get("", response_model=list[schemas.Chat])
def read_chats(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    return crud.get_chats(db=db, skip=skip, limit=limit)


@router.get("/{chat_id}", response_model=schemas.Chat)
def read_chat(chat_id: int, db: Session = Depends(get_db)):
    db_chat = crud.get_chat(db, chat_id=chat_id)
    if db_chat is None:
        raise HTTPException(status_code=404, detail="Chat not found")
    return db_chat


@router.get("/{chat_id}/details", response_model=schemas.ChatWithMessages)
def get_chat_details(chat_id: int, db: Session = Depends(get_db)):
    chat = crud.get_chat_with_messages(db, chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")

    messages_out = []
    for m in getattr(chat, "messages", []):
        sender_obj = getattr(m, "sender_obj", None)
        sender_data = None
        if sender_obj is not None:
            sender_data = {
                "id": getattr(sender_obj, "id", None),
                "name": getattr(sender_obj, "name", None),
                "phone": getattr(sender_obj, "phone", None),
                "email": getattr(sender_obj, "email", None),
                "created_at": getattr(sender_obj, "created_at", None),
            }

        messages_out.append({
            "id": m.id,
            "chat_id": m.chat_id,
            "text": m.text,
            "sender_type": getattr(m, "sender_type", None),
            "sender_id": getattr(m, "sender_id", None),
            "sent_at": getattr(m, "sent_at", None),
            "is_read": getattr(m, "is_read", None),
            "attachment_url": getattr(m, "attachment_url", None),
            "delivered_at": getattr(m, "delivered_at", None),
            "read_at": getattr(m, "read_at", None),
            "sender": sender_data,
        })

    chat_out = {
        "id": chat.id,
        "user_a_id": chat.user_a_id,
        "user_b_id": chat.user_b_id,
        "journey_id": chat.journey_id,
        "created_at": chat.created_at,
        "last_message": getattr(chat, "last_message", None),
        "last_message_time": getattr(chat, "last_message_time", None),
        "user_a": chat.user_a,
        "user_b": chat.user_b,
        "messages": messages_out,
    }
    return chat_out
