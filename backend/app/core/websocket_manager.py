"""
WebSocket Connection Manager
=============================

Manages active WebSocket connections and provides utilities for
broadcasting, personal messaging, and JSON-based communication.

Usage in FastAPI:

    manager = get_ws_manager()

    @app.websocket("/ws/{client_id}")
    async def ws_endpoint(ws: WebSocket, client_id: str):
        await manager.connect(client_id, ws)
        try:
            while True:
                data = await ws.receive_text()
                await manager.broadcast(f"{client_id}: {data}")
        except WebSocketDisconnect:
            manager.disconnect(client_id)
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages multiple WebSocket connections keyed by client ID.

    Thread-safety note: FastAPI runs WebSocket handlers within a single
    asyncio event loop, so no locks are needed for the connection dict.
    """

    def __init__(self) -> None:
        self._connections: dict[str, WebSocket] = {}
        logger.info("WebSocketManager initialised")

    # ------------------------------------------------------------------
    # Connection lifecycle
    # ------------------------------------------------------------------

    async def connect(self, client_id: str, websocket: WebSocket) -> None:
        """Accept and register a new WebSocket connection.

        If a connection with the same ``client_id`` already exists it is
        silently replaced (the old socket is **not** closed — the caller
        should handle stale connections).

        Parameters
        ----------
        client_id : str
            Unique identifier for the client.
        websocket : WebSocket
            The FastAPI WebSocket instance.
        """
        await websocket.accept()
        self._connections[client_id] = websocket
        logger.info(
            "WebSocket connected — client_id=%s  total=%d",
            client_id,
            len(self._connections),
        )

    def disconnect(self, client_id: str) -> None:
        """Unregister a WebSocket connection.

        Parameters
        ----------
        client_id : str
            The client to disconnect.
        """
        removed = self._connections.pop(client_id, None)
        if removed is not None:
            logger.info(
                "WebSocket disconnected — client_id=%s  total=%d",
                client_id,
                len(self._connections),
            )
        else:
            logger.debug(
                "disconnect() called for unknown client_id=%s", client_id
            )

    # ------------------------------------------------------------------
    # Sending helpers
    # ------------------------------------------------------------------

    async def send_personal(self, client_id: str, message: str) -> bool:
        """Send a plain-text message to a specific client.

        Parameters
        ----------
        client_id : str
            Target client identifier.
        message : str
            The message text.

        Returns
        -------
        bool
            *True* if the message was sent, *False* if the client is
            not connected.
        """
        ws = self._connections.get(client_id)
        if ws is None:
            logger.warning("send_personal() — client %s not connected", client_id)
            return False

        try:
            await ws.send_text(message)
            return True
        except Exception as exc:
            logger.error(
                "Failed to send text to client %s: %s", client_id, exc
            )
            self.disconnect(client_id)
            return False

    async def send_json(self, client_id: str, data: dict[str, Any]) -> bool:
        """Send a JSON-serialisable dict to a specific client.

        Parameters
        ----------
        client_id : str
            Target client identifier.
        data : dict
            The payload to send as JSON.

        Returns
        -------
        bool
            *True* if sent successfully, *False* otherwise.
        """
        ws = self._connections.get(client_id)
        if ws is None:
            logger.warning("send_json() — client %s not connected", client_id)
            return False

        try:
            await ws.send_json(data)
            return True
        except Exception as exc:
            logger.error(
                "Failed to send JSON to client %s: %s", client_id, exc
            )
            self.disconnect(client_id)
            return False

    async def broadcast(self, message: str) -> int:
        """Broadcast a plain-text message to **all** connected clients.

        Parameters
        ----------
        message : str
            The message text.

        Returns
        -------
        int
            Number of clients the message was successfully sent to.
        """
        sent = 0
        stale: list[str] = []

        for client_id, ws in self._connections.items():
            try:
                await ws.send_text(message)
                sent += 1
            except Exception as exc:
                logger.error(
                    "broadcast() failed for client %s: %s", client_id, exc
                )
                stale.append(client_id)

        # Clean up broken connections
        for cid in stale:
            self.disconnect(cid)

        logger.debug("broadcast() delivered to %d/%d clients", sent, sent + len(stale))
        return sent

    async def broadcast_json(self, data: dict[str, Any]) -> int:
        """Broadcast a JSON payload to all connected clients.

        Parameters
        ----------
        data : dict
            JSON-serialisable payload.

        Returns
        -------
        int
            Number of successful deliveries.
        """
        sent = 0
        stale: list[str] = []

        for client_id, ws in self._connections.items():
            try:
                await ws.send_json(data)
                sent += 1
            except Exception as exc:
                logger.error(
                    "broadcast_json() failed for client %s: %s", client_id, exc
                )
                stale.append(client_id)

        for cid in stale:
            self.disconnect(cid)

        logger.debug("broadcast_json() delivered to %d clients", sent)
        return sent

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    @property
    def active_connections(self) -> int:
        """Return the number of currently connected clients."""
        return len(self._connections)

    @property
    def connected_client_ids(self) -> list[str]:
        """Return a list of currently connected client IDs."""
        return list(self._connections.keys())

    def is_connected(self, client_id: str) -> bool:
        """Check whether a specific client is connected."""
        return client_id in self._connections


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_ws_manager: WebSocketManager | None = None


def get_ws_manager() -> WebSocketManager:
    """Return (or create) the global WebSocketManager singleton."""
    global _ws_manager
    if _ws_manager is None:
        _ws_manager = WebSocketManager()
    return _ws_manager


get_websocket_manager = get_ws_manager

