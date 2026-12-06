"""
metrics.py - live server statistics for monitoring and debugging (Student 2: Anas).

What we measure:
- open sockets / users online : how many phones are connected right now
- messages per second         : chat messages (SEND) received in the last 10 seconds / 10
- throughput (bytes/second)   : bytes received + sent in the last 10 seconds / 10
- delivery latency            : time from the server receiving a SEND until the
                                receiver's phone ACKs it (server -> phone -> server).
                                Measured with the SERVER's clock only, so phone
                                clocks that are a bit wrong do not matter.
"""

import time
from collections import deque

WINDOW = 10          # seconds used for the "per second" rates
LATENCY_SAMPLES = 50  # average over the last 50 delivered messages


class Metrics:
    def __init__(self):
        self.started = time.time()
        self.open_sockets = 0
        self.total_messages = 0
        self.total_bytes_in = 0
        self.total_bytes_out = 0
        self.message_times = deque()     # time of each recent SEND
        self.byte_events = deque()       # (time, bytes) of each recent frame
        self.latencies = deque(maxlen=LATENCY_SAMPLES)   # in milliseconds
        self.waiting_for_ack = {}        # (msg_id, receiver) -> time it was received

    # ---- called by main.py ----
    def socket_opened(self):
        self.open_sockets += 1

    def socket_closed(self):
        self.open_sockets -= 1

    def bytes_in(self, text):
        n = len(text.encode("utf-8"))
        self.total_bytes_in += n
        self.byte_events.append((time.time(), n))

    def bytes_out(self, text):
        n = len(text.encode("utf-8"))
        self.total_bytes_out += n
        self.byte_events.append((time.time(), n))

    def message_received(self):
        self.total_messages += 1
        self.message_times.append(time.time())

    def delivery_started(self, msg_id, receiver):
        """A message was just pushed to an online receiver: start its timer."""
        self.waiting_for_ack[(msg_id, receiver)] = time.time()

    def delivery_cancelled(self, msg_id, receiver):
        """The receiver was offline: no live delivery to time."""
        self.waiting_for_ack.pop((msg_id, receiver), None)

    def delivery_confirmed(self, msg_id, receiver):
        """The receiver ACKed: stop the timer and keep the latency."""
        start = self.waiting_for_ack.pop((msg_id, receiver), None)
        if start is not None:
            self.latencies.append((time.time() - start) * 1000)

    # ---- read by the dashboard ----
    def snapshot(self, manager):
        now = time.time()
        # Drop events older than the window, so rates describe "right now".
        while self.message_times and now - self.message_times[0] > WINDOW:
            self.message_times.popleft()
        while self.byte_events and now - self.byte_events[0][0] > WINDOW:
            self.byte_events.popleft()

        recent_bytes = sum(n for _, n in self.byte_events)
        avg_latency = (sum(self.latencies) / len(self.latencies)) if self.latencies else None

        return {
            "uptime_s": round(now - self.started),
            "open_sockets": self.open_sockets,
            "users_online": manager.count(),
            "online": manager.online_list(),
            "messages_per_s": round(len(self.message_times) / WINDOW, 2),
            "bytes_per_s": round(recent_bytes / WINDOW, 1),
            "total_messages": self.total_messages,
            "total_bytes_in": self.total_bytes_in,
            "total_bytes_out": self.total_bytes_out,
            "avg_latency_ms": round(avg_latency, 1) if avg_latency is not None else None,
            "latency_samples": len(self.latencies),
        }
