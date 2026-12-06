"""
connection_manager.py - keeps track of which users are online (Student 2: Anas).

It answers three questions for the rest of the server:
  - Who is connected right now?
  - How do I send a message to user X?
  - What happens when someone disconnects?
"""


class ConnectionManager:
    def __init__(self, metrics):
        self.metrics = metrics   # to count the bytes we send
        # username -> (websocket, protocol module)
        # We store the protocol too, because each phone may use a different one
        # (JSON or CTP/1), so every message must be encoded for ITS receiver.
        self.active = {}

    def add(self, username, ws, protocol):
        """Remember that this user is online on this socket."""
        # If the same user logs in again (e.g. reconnects after airplane mode),
        # the new socket simply replaces the old one.
        self.active[username] = (ws, protocol)

    def remove(self, username, ws):
        """Forget a user when THEIR socket closes."""
        # Only remove it if it is still the same socket. If the user already
        # reconnected on a new socket, the old socket closing must not
        # remove the new one.
        if username in self.active and self.active[username][0] is ws:
            del self.active[username]

    def is_online(self, username):
        return username in self.active

    def count(self):
        """Number of users online right now (shown on the metrics page)."""
        return len(self.active)

    def online_list(self):
        """[{"username": ..., "protocol": ...}] for the metrics page."""
        return [{"username": name, "protocol": protocol.NAME}
                for name, (ws, protocol) in self.active.items()]

    async def send_to(self, username, msg):
        """Send a message dict to one user.
        Returns True if it was sent, False if the user is offline or the send failed.
        """
        if username not in self.active:
            return False
        ws, protocol = self.active[username]
        try:
            # Encode with the RECEIVER's protocol, then send it as one WebSocket frame.
            text = protocol.encode(msg)
            await ws.send_text(text)
            self.metrics.bytes_out(text)
            return True
        except Exception:
            # The socket died while sending (phone vanished). Treat as offline.
            self.remove(username, ws)
            return False
