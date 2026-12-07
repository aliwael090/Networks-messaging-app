"""
load_test.py - end-to-end performance measurements for the report (Student 4: Omar).

Mahmoud's protocol_benchmark.py measures the protocols OFFLINE (bytes and
encode/decode time, no network). This script measures the WHOLE system: fake
phones log in to the real server over WebSockets and chat through it, exactly
like the chat page does.

Two experiments:

  protocol  Metric 1 - JSON vs CTP/1 over the network.
            Two clients, same protocol. Client A sends N messages to client B,
            one at a time, for each of Mahmoud's test messages (short, normal,
            Arabic, special chars, long). Repeated for both protocols.

  scale     Metric 2 - scalability.
            N clients connect at once (e.g. 2, 5, 10, 20, 50) and chat in a ring
            (client i -> client i+1), all at the same time. Shows how latency,
            throughput and loss change as more phones are connected.
            Each client sends one message every --interval seconds, so the
            offered load is N / interval messages per second. When it is higher
            than what the server can save to the database per second, messages
            queue up and latency jumps (look at the 50-client row).

How latency is measured:
  Sender and receiver are in THIS program, so they share one clock
  (time.perf_counter). latency = time B received the DELIVER - time A sent the
  SEND. This covers: A -> server, server saves to the database, server -> B.
  No phone clocks are involved, so clock differences cannot spoil the numbers.

Every run uses new usernames (bench_<run>_<n>), so old data never interferes.

Run from the main project folder, with the server already running
(python -m server) in another terminal:

    python -m benchmarks.load_test protocol
    python -m benchmarks.load_test scale
    python -m benchmarks.load_test scale --clients 2,5,10,20,50 --messages 20

    --host 192.168.1.20:8000   measure over Wi-Fi from a second laptop

Results: benchmarks/results/<experiment>_<run>.csv  (raw samples)
         benchmarks/results/<experiment>_<run>_summary.csv  (one row per setup)
"""

import argparse
import asyncio
import csv
import statistics
import time
from pathlib import Path

import websockets

from benchmarks.protocol_benchmark import TEST_MESSAGES
from protocols import json_protocol, text_protocol

PROTOCOLS = {"json": json_protocol, "text": text_protocol}
RESULTS = Path(__file__).parent / "results"
PASSWORD = "bench-password"
DELIVERY_TIMEOUT = 5.0   # seconds; a message not delivered by then counts as LOST
WARMUP = 3               # messages sent first and not recorded (first ones are slower)


# --------------------------------------------------------------------------
# A fake phone
# --------------------------------------------------------------------------

class BenchClient:
    """One fake phone: logs in, sends SENDs, ACKs every DELIVER (like the page)."""

    def __init__(self, host, username, protocol_name, waiting):
        self.host = host
        self.username = username
        self.protocol = PROTOCOLS[protocol_name]
        self.waiting = waiting   # shared: uuid -> (send time, future), see send()
        self.ws = None
        self.reader_task = None
        self.counter = 0

    async def start(self):
        url = "ws://" + self.host + "/ws?proto=" + self.protocol.NAME
        self.ws = await websockets.connect(url, max_size=None)
        await self.log_in()
        self.reader_task = asyncio.create_task(self.read_forever())

    async def log_in(self):
        """REGISTER a new account (or LOGIN if the name already exists)."""
        for kind in ("REGISTER", "LOGIN"):
            await self.ws.send(self.protocol.encode(
                {"type": kind, "username": self.username, "password": PASSWORD}))
            reply = self.protocol.decode(await self.ws.recv())
            if reply["type"] == "LOGIN_OK":
                return
        raise RuntimeError(self.username + " could not log in: " + reply["reason"])

    async def read_forever(self):
        """Handle everything the server sends to this client."""
        async for raw in self.ws:
            received_at = time.perf_counter()
            msg = self.protocol.decode(raw)
            if msg["type"] == "DELIVER":
                # ACK it, like the page does, so the server marks it delivered.
                await self.ws.send(self.protocol.encode(
                    {"type": "ACK", "uuid": msg["uuid"], "msg_id": msg["msg_id"]}))
                entry = self.waiting.pop(msg["uuid"], None)
                if entry is not None:
                    sent_at, future = entry
                    if not future.done():
                        future.set_result(received_at - sent_at)

    async def send(self, to, content):
        """Send one message. Returns (future that gives the latency in s, bytes on the wire)."""
        self.counter += 1
        uuid = self.username + "-" + str(self.counter)
        wire = self.protocol.encode({
            "type": "SEND", "uuid": uuid, "conv_id": 0, "from": self.username,
            "to": to, "content": content, "ts": time.time()})
        future = asyncio.get_running_loop().create_future()
        self.waiting[uuid] = (time.perf_counter(), future)
        await self.ws.send(wire)
        return future, len(wire.encode("utf-8"))

    async def close(self):
        if self.reader_task:
            self.reader_task.cancel()
        if self.ws:
            await self.ws.close()


async def wait_latency_ms(future):
    """Latency in ms, or None if the message never arrived (lost)."""
    try:
        return await asyncio.wait_for(future, DELIVERY_TIMEOUT) * 1000
    except asyncio.TimeoutError:
        return None


# --------------------------------------------------------------------------
# Experiment 1: JSON vs CTP/1 over the network
# --------------------------------------------------------------------------

async def run_protocol(host, run, messages):
    rows = []
    for proto in PROTOCOLS:
        waiting = {}
        a = BenchClient(host, f"bench_{run}_{proto}_a", proto, waiting)
        b = BenchClient(host, f"bench_{run}_{proto}_b", proto, waiting)
        await a.start()
        await b.start()

        for _ in range(WARMUP):
            future, _ = await a.send(b.username, "warm-up")
            await wait_latency_ms(future)

        for label, content in TEST_MESSAGES:
            for i in range(1, messages + 1):
                future, size = await a.send(b.username, content)
                latency = await wait_latency_ms(future)   # one at a time
                rows.append({"protocol": proto, "case": label, "sample": i,
                             "wire_bytes": size, "latency_ms": fmt(latency)})
            print(f"  {proto:4} {label:18} done")

        await a.close()
        await b.close()

    summary = []
    for proto in PROTOCOLS:
        for label, _ in TEST_MESSAGES:
            subset = [r for r in rows if r["protocol"] == proto and r["case"] == label]
            summary.append({"protocol": proto, "case": label,
                            "wire_bytes": subset[0]["wire_bytes"],
                            **stats([r["latency_ms"] for r in subset])})
    return rows, summary


# --------------------------------------------------------------------------
# Experiment 2: scalability
# --------------------------------------------------------------------------

async def run_scale(host, run, client_counts, messages, interval):
    rows, summary = [], []
    for n in client_counts:
        waiting = {}
        clients = [BenchClient(host, f"bench_{run}_n{n}_{i}", "json", waiting)
                   for i in range(n)]
        await asyncio.gather(*(c.start() for c in clients))   # all connect together

        async def chat(i):
            """Client i sends `messages` messages to client i+1, one every `interval` s."""
            me, peer = clients[i], clients[(i + 1) % n]
            await asyncio.sleep(interval * i / n)   # spread the senders out a little
            futures = []
            for k in range(1, messages + 1):
                future, _ = await me.send(peer.username, f"msg {k} from {i}")
                futures.append((k, future))
                await asyncio.sleep(interval)
            return [(i, k, await wait_latency_ms(f)) for k, f in futures]

        start = time.perf_counter()
        results = await asyncio.gather(*(chat(i) for i in range(n)))
        elapsed = time.perf_counter() - start

        latencies = []
        for client_rows in results:
            for sender, k, latency in client_rows:
                rows.append({"clients": n, "sender": sender, "sample": k,
                             "latency_ms": fmt(latency)})
                latencies.append(fmt(latency))

        delivered = sum(1 for x in latencies if x != "")
        summary.append({"clients": n, "offered_msg_s": round(n / interval, 1),
                        "sent": len(latencies), "delivered": delivered,
                        "lost": len(latencies) - delivered,
                        "throughput_msg_s": round(delivered / elapsed, 1),
                        **stats(latencies)})
        print(f"  {n:3} clients: {delivered}/{len(latencies)} delivered, "
              f"mean {summary[-1]['mean_ms']} ms, p95 {summary[-1]['p95_ms']} ms")

        await asyncio.gather(*(c.close() for c in clients))
    return rows, summary


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def fmt(latency_ms):
    return "" if latency_ms is None else round(latency_ms, 3)


def stats(values):
    """mean / median / p95 / min / max of the delivered samples (ms)."""
    got = sorted(v for v in values if v != "")
    if not got:
        return {"samples": 0, "mean_ms": "", "median_ms": "", "p95_ms": "",
                "min_ms": "", "max_ms": ""}
    p95 = got[min(len(got) - 1, round(0.95 * (len(got) - 1)))]
    return {"samples": len(got), "mean_ms": round(statistics.mean(got), 2),
            "median_ms": round(statistics.median(got), 2), "p95_ms": round(p95, 2),
            "min_ms": round(got[0], 2), "max_ms": round(got[-1], 2)}


def save(name, rows):
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / (name + ".csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return path


def print_table(rows):
    keys = list(rows[0].keys())
    widths = [max(len(k), *(len(str(r[k])) for r in rows)) for k in keys]
    print("  ".join(k.ljust(w) for k, w in zip(keys, widths)))
    for r in rows:
        print("  ".join(str(r[k]).ljust(w) for k, w in zip(keys, widths)))


def main():
    parser = argparse.ArgumentParser(description="End-to-end chat performance tests")
    parser.add_argument("experiment", choices=["protocol", "scale"])
    parser.add_argument("--host", default="localhost:8000", help="server address")
    parser.add_argument("--messages", type=int, default=20,
                        help="messages per case (protocol) or per client (scale)")
    parser.add_argument("--clients", default="2,5,10,20,50",
                        help="client counts for the scale test, e.g. 2,5,10")
    parser.add_argument("--interval", type=float, default=0.2,
                        help="seconds between messages of one client (scale)")
    args = parser.parse_args()

    run = time.strftime("%m%d_%H%M%S")
    print(f"Run {run}: {args.experiment} test against {args.host}")

    if args.experiment == "protocol":
        rows, summary = asyncio.run(run_protocol(args.host, run, args.messages))
    else:
        counts = [int(x) for x in args.clients.split(",")]
        rows, summary = asyncio.run(run_scale(args.host, run, counts,
                                              args.messages, args.interval))

    print()
    print_table(summary)
    raw = save(f"{args.experiment}_{run}", rows)
    summ = save(f"{args.experiment}_{run}_summary", summary)
    print(f"\nSaved {raw}\n      {summ}")


if __name__ == "__main__":
    main()
