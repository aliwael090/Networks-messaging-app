"""
connection_manager.py - keeps track of which users are online (Student 2: Anas).

It answers three questions for the rest of the server:
  - Who is connected right now?
  - How do I send a message to user X?
  - What happens when someone disconnects?

A user can be connected from several devices at once (e.g. phone + laptop,
or logging in on a second phone). Every device gets the user's messages.
"""


class ConnectionManager:
    def __init__(self, metrics):
        self.metrics = metrics   # to count the bytes we send
        # username -> {websocket: protocol module}, one entry per device.
        # We store the protocol too, because each device may use a different
        # one (JSON or CTP/1), so every message is encoded for ITS receiver.
        self.active = {}

    def add(self, username, ws, protocol):
        """Remember that this user is online on this socket (one more device)."""
        self.active.setdefault(username, {})[ws] = protocol

    def remove(self, username, ws):
        """Forget ONE socket when it closes. The user's other devices stay online.
        (A reconnect adds the new socket before the old one is noticed dead,
        so removing exactly this socket never touches the new connection.)"""
        devices = self.active.get(username)
        if devices is None or ws not in devices:
            return
        del devices[ws]
        if not devices:            # last device gone: the user is offline
            del self.active[username]

    def is_online(self, username):
        return username in self.active

    def count(self):
        """Number of users online right now (shown on the metrics page)."""
        return len(self.active)

    def online_list(self):
        """[{"username": ..., "protocol": ...}] for the metrics page, one row per device."""
        return [{"username": name, "protocol": protocol.NAME}
                for name, devices in self.active.items()
                for protocol in devices.values()]

    async def send_to(self, username, msg, exclude=None):
        """Send a message dict to every device of one user (except `exclude`).
        Returns True if at least one device got it, False if the user is
        offline or every send failed.
        """
        sent = False
        for ws, protocol in list(self.active.get(username, {}).items()):
            if ws is exclude:
                continue
            try:
                # Encode with THIS device's protocol, then send it as one frame.
                text = protocol.encode(msg)
                await ws.send_text(text)
                self.metrics.bytes_out(text)
                sent = True
            except Exception:
                # The socket died while sending (phone vanished): forget it.
                self.remove(username, ws)
        return sent
