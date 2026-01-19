from fastapi import APIRouter, WebSocket, Query, WebSocketDisconnect
from app.websocket.manager_instance import notification_manager
from app.auth import verify_token  # your JWT verify function

router = APIRouter(prefix="/notifications", tags=["notifications"])

manager = notification_manager

@router.websocket("/ws/{user_id}")
async def notifications_websocket(websocket: WebSocket, user_id: int, token: str = Query(...)):
    # --- STEP 1: Verify JWT token BEFORE accept() ---
    try:
        user_data = verify_token(token)
        token_user_id = user_data.get("user_id")

        if token_user_id is None or token_user_id != user_id:
            # ❌ Reject the WebSocket properly (NO silent return)
            await websocket.close(code=4401)
            return

    except Exception:
        # ❌ Reject invalid/malformed token
        await websocket.close(code=4401)
        return

    # --- STEP 2: Accept valid connection ---
    await websocket.accept()

    # --- STEP 3: Register user connection in manager ---
    await manager.connect(user_id, websocket)

    # Optional: welcome message
    await websocket.send_json({"message": f"Connected to notifications as user {user_id}"})

    # --- STEP 4: Keep WebSocket listener running ---
    try:
        while True:
            await websocket.receive_text()

    except WebSocketDisconnect:
        manager.disconnect(user_id, websocket)

    except Exception as e:
        print("❌ WebSocket error:", e)
        manager.disconnect(user_id, websocket)
        try:
            await websocket.close(code=1011)
        except:
            pass
