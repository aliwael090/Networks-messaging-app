"""
main.py - the chat server (Student 2: Anas).

STEP 2 version:
- A phone connects to /ws?proto=json (or ?proto=text for Mahmoud's CTP/1).
- Its first message must be LOGIN. After that it can SEND messages.
- Each message is delivered ONLY to the user named in its "to" field.
- The sender gets an ACK back ("the server got your message").

Run from the main project folder:
    uvicorn server.main:app --host 0.0.0.0 --port 8000
"""

from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from protocols import json_protocol, text_protocol
from protocols.message_types import LOGIN, LOGIN_OK, SEND, DELIVER, ACK, ERROR
from server.connection_manager import ConnectionManager

app = FastAPI()

HERE = Path(__file__).parent

# The two application-layer protocols (Mahmoud's code), chosen by ?proto=...
PROTOCOLS = {json_protocol.NAME: json_protocol, text_protocol.NAME: text_protocol}

# Who is online right now.
manager = ConnectionManager()

# Temporary message numbering. In step 3 the database will give the real msg_id.
next_msg_id = 1


@app.get("/")
async def home():
    """When a phone opens the address, send it the test page."""
    return FileResponse(HERE / "static" / "test.html")


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, proto: str = "json"):
    """Runs once for EACH phone, for as long as that phone stays connected."""
    # 1. Pick the protocol the phone asked for. Unknown -> refuse the connection.
    protocol = PROTOCOLS.get(proto)
    if protocol is None:
        await ws.close(code=1008)   # 1008 = "policy violation"
        return

    await ws.accept()
    username = None   # nobody has logged in on this socket yet

    async def reply(msg):
        """Send a message back to THIS phone, in its own protocol."""
        await ws.send_text(protocol.encode(msg))

    try:
        while True:
            # 2. Wait for the next message (does not block other phones).
            raw = await ws.receive_text()

            # 3. Turn the text into a dict. Bad input -> ERROR, never a crash.
            try:
                msg = protocol.decode(raw)
            except ValueError as error:
                await reply({"type": ERROR, "code": 400, "reason": str(error)})
                continue

            # 4. The first message must be LOGIN.
            if username is None:
                if msg["type"] != LOGIN:
                    await reply({"type": ERROR, "code": 401, "reason": "log in first"})
                    continue
                username = msg["username"]      # step 3: check the password in the DB
                manager.add(username, ws, protocol)
                print(username, "logged in using", protocol.NAME,
                      "| online:", manager.count())
                await reply({"type": LOGIN_OK, "user_id": 0, "username": username})
                continue

            # 5. Logged in: handle the message by its type.
            if msg["type"] == SEND:
                await handle_send(username, msg, reply)
            else:
                await reply({"type": ERROR, "code": 400,
                             "reason": msg["type"] + " is not supported yet"})

    except WebSocketDisconnect:
        pass   # the phone closed the page; cleanup happens below

    finally:
        # 6. Runs however the connection ended: forget this phone only.
        if username is not None:
            manager.remove(username, ws)
            print(username, "disconnected | online:", manager.count())


async def handle_send(sender, msg, reply):
    """A logged-in user sent a chat message: forward it to the receiver only."""
    global next_msg_id
    msg_id = next_msg_id
    next_msg_id += 1

    # The server decides who the sender is (from the login), so nobody can
    # pretend to be someone else by writing a fake "from".
    deliver = {"type": DELIVER, "uuid": msg["uuid"], "msg_id": msg_id,
               "conv_id": msg["conv_id"], "from": sender, "to": msg["to"],
               "content": msg["content"], "ts": msg["ts"]}

    delivered = await manager.send_to(msg["to"], deliver)
    if not delivered:
        print("  ", msg["to"], "is offline (step 3 will store the message)")

    # Tell the sender the server received the message.
    await reply({"type": ACK, "uuid": msg["uuid"], "msg_id": msg_id})
