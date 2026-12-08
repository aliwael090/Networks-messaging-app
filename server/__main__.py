"""
Start the chat server with:   python3 -m server

Why not just "uvicorn server.main:app"? Because we need the HEARTBEAT settings:
- Every PING_INTERVAL seconds the server sends a WebSocket "ping" to each phone.
- If a phone does not answer with a "pong" within PING_TIMEOUT seconds, the
  server closes that connection.
- CLOSE_TIMEOUT: when closing, the server normally waits up to 10 s for the
  phone to close its side too. A phone in airplane mode never answers, so we
  only wait 1 s and then drop the connection.

A phone in airplane mode never says goodbye, it just goes silent. Without the
heartbeat the server would think it is online forever. With it, the phone is
detected as gone within about PING_INTERVAL + PING_TIMEOUT + 2 * CLOSE_TIMEOUT
= 3 + 3 + 2 = 8 seconds at most (the TA's limit is about 10 s).
"""

import logging

import uvicorn
from uvicorn.protocols.websockets.websockets_impl import WebSocketProtocol

PING_INTERVAL = 3   # seconds between pings
PING_TIMEOUT = 3    # seconds to wait for the pong
CLOSE_TIMEOUT = 1   # seconds to wait for a dead phone during the closing handshake


class FastCloseWebSocketProtocol(WebSocketProtocol):
    """uvicorn's normal WebSocket handler, but it gives up on dead phones faster."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.close_timeout = CLOSE_TIMEOUT   # the library default is 10 seconds


class HideMetricsPolling(logging.Filter):
    """The stats page asks for /metrics/data every second. Hide those log lines,
    so the terminal only shows the interesting events (logins, disconnects...)."""

    def filter(self, record):
        return "/metrics/data" not in record.getMessage()


if __name__ == "__main__":
    logging.getLogger("uvicorn.access").addFilter(HideMetricsPolling())
    uvicorn.run(
        "server.main:app",
        host="0.0.0.0",          # accept connections from other devices (phones)
        port=8000,
        ws=FastCloseWebSocketProtocol,
        ws_ping_interval=PING_INTERVAL,
        ws_ping_timeout=PING_TIMEOUT,
    )
