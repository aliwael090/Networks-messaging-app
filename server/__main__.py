"""
Start the chat server with:   python3 -m server

Why not just "uvicorn server.main:app"? Because we need the HEARTBEAT settings:
- Every PING_INTERVAL seconds the server sends a WebSocket "ping" to each phone.
- If a phone does not answer with a "pong" within PING_TIMEOUT seconds, the
  server closes that connection.
A phone in airplane mode never says goodbye, it just goes silent. Without the
heartbeat the server would think it is online forever. With it, the phone is
detected as gone within PING_INTERVAL + PING_TIMEOUT = 8 seconds at most.
"""

import uvicorn

PING_INTERVAL = 4   # seconds between pings
PING_TIMEOUT = 4    # seconds to wait for the pong

if __name__ == "__main__":
    uvicorn.run(
        "server.main:app",
        host="0.0.0.0",          # accept connections from other devices (phones)
        port=8000,
        ws_ping_interval=PING_INTERVAL,
        ws_ping_timeout=PING_TIMEOUT,
    )
