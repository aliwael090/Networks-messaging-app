"""
main.py - the chat server (Student 2: Anas).

STEP 1 version: a tiny WebSocket server.
- Opening http://<laptop-ip>:8000 on a phone shows a test page.
- The page opens a WebSocket to /ws.
- Every message one phone sends is forwarded to ALL connected phones.

Run from the main project folder:
    uvicorn server.main:app --host 0.0.0.0 --port 8000
"""

from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

app = FastAPI()

# The folder this file is in, so paths work wherever the server is started.
HERE = Path(__file__).parent

# All phones that are connected right now.
connected = []


@app.get("/")
async def home():
    """When a phone opens the address, send it the test page."""
    return FileResponse(HERE / "static" / "test.html")


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    """Runs once for EACH phone, for as long as that phone stays connected."""
    # 1. Accept the connection (finishes the WebSocket handshake).
    await ws.accept()
    connected.append(ws)
    print("Phone connected. Total:", len(connected))

    try:
        # 2. Wait for messages from this phone, forever.
        while True:
            text = await ws.receive_text()   # waits here without blocking other phones
            print("Received:", text)

            # 3. Forward the message to every connected phone.
            for other in connected:
                await other.send_text(text)

    except WebSocketDisconnect:
        # 4. The phone closed the page: forget it, other phones are not affected.
        connected.remove(ws)
        print("Phone disconnected. Total:", len(connected))
