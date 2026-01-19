from typing import Dict, List
from fastapi import WebSocket

class NotificationManager:
    def __init__(self):
        # active connections per user_id
        self.active_connections: Dict[int, List[WebSocket]] = {}

    async def connect(self, user_id: int, websocket: WebSocket):
        # ❗ DO NOT CALL websocket.accept() HERE
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)

    def disconnect(self, user_id: int, websocket: WebSocket):
        if user_id in self.active_connections:
            if websocket in self.active_connections[user_id]:
                self.active_connections[user_id].remove(websocket)
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]

    async def send_personal_notification(self, user_id: int, message: dict):
        """Send message to all sockets belonging to a specific user."""
        for connection in self.active_connections.get(user_id, []):
            await connection.send_json(message)

    async def broadcast_all(self, message: dict):
        """Send message to everyone connected."""
        for user_sockets in self.active_connections.values():
            for ws in user_sockets:
                await ws.send_json(message)

