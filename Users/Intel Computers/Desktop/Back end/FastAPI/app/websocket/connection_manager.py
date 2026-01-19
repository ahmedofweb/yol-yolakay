from typing import Dict, List
from fastapi import WebSocket


class ConnectionManager:
    def __init__(self):
        # Keeps track of active websocket connections per chat
        # Example: {1: [ws_user1, ws_user2]} means chat_id=1 has two connected users
        self.active_connections: Dict[int, List[WebSocket]] = {}

    async def connect(self, chat_id: int, websocket: WebSocket):
        """
        Register a new WebSocket connection to a specific chat.
        The WebSocket should already be accepted in the endpoint.
        """
        if chat_id not in self.active_connections:
            self.active_connections[chat_id] = []
        self.active_connections[chat_id].append(websocket)

    def disconnect(self, chat_id: int, websocket: WebSocket):
        """
        Remove a WebSocket connection when a user disconnects.
        """
        if chat_id in self.active_connections:
            if websocket in self.active_connections[chat_id]:
                self.active_connections[chat_id].remove(websocket)
            if not self.active_connections[chat_id]:
                del self.active_connections[chat_id]

    async def broadcast(self, chat_id: int, message: dict):
        """
        Send a message to all participants in the given chat,
        including the sender.
        """
        for connection in self.active_connections.get(chat_id, []):
            await connection.send_json(message)

    async def broadcast_to_others(self, chat_id: int, sender_ws: WebSocket, message: dict):
        """
        Send a message to all participants in the given chat
        except for the sender.
        """
        for connection in self.active_connections.get(chat_id, []):
            if connection != sender_ws:
                await connection.send_json(message)
