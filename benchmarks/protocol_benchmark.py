"""
protocol_benchmark.py - compares Protocol A (JSON) and Protocol B (CTP/1).

Measures two things for the report's protocol-comparison metric:
  1. SIZE:  how many bytes each protocol puts on the wire for the same message.
  2. SPEED: how long encode + decode takes (10 samples, each sample
            = 1000 messages, timed with time.perf_counter).

Run from the main project folder:   py -m benchmarks.protocol_benchmark
Results are printed as tables and saved to benchmarks/protocol_results.csv
"""

import csv
import statistics
import time

from protocols import json_protocol, text_protocol

PROTOCOLS = [json_protocol, text_protocol]
SAMPLES = 10              # the rubric asks for at least 10 samples
MESSAGES_PER_SAMPLE = 1000
CSV_PATH = "benchmarks/protocol_results.csv"

# Realistic test messages: (label, content)
TEST_MESSAGES = [
    ("short English", "ok see you at 5"),
    ("normal English", "Hey, are we still meeting at the library after the networks lecture?"),
    ("Arabic", "مرحبا يا جماعة، هنتقابل بعد محاضرة الشبكات في المكتبة؟"),
    ("special chars", 'he said "hi" {x} | C:\\path \\n\nnew line'),
    ("long (1000 chars)", "a" * 1000),
]


def make_deliver(content):
    """A typical DELIVER message, as the server sends it to a phone."""
    return {"type": "DELIVER", "uuid": "0b5f3c2e-1a2b-4c3d-9e8f-123456789abc",
            "msg_id": 1024, "conv_id": 3, "from": "ali", "to": "anas",
            "content": content, "ts": 1733500000.123}


def measure_sizes():
    """Return rows of (label, json_bytes, text_bytes, saving_percent)."""
    rows = []
    for label, content in TEST_MESSAGES:
        msg = make_deliver(content)
        json_bytes = len(json_protocol.encode(msg).encode("utf-8"))
        text_bytes = len(text_protocol.encode(msg).encode("utf-8"))
        saving = 100 * (json_bytes - text_bytes) / json_bytes
        rows.append((label, json_bytes, text_bytes, round(saving, 1)))
    return rows


def measure_speed(protocol):
    """Return a list of SAMPLES timings, in microseconds per message."""
    msg = make_deliver(TEST_MESSAGES[1][1])   # the "normal English" message
    timings = []
    for _ in range(SAMPLES):
        start = time.perf_counter()           # high-precision clock
        for _ in range(MESSAGES_PER_SAMPLE):
            protocol.decode(protocol.encode(msg))
        elapsed = time.perf_counter() - start
        timings.append(elapsed / MESSAGES_PER_SAMPLE * 1_000_000)  # -> us
    return timings


def main():
    # ---- 1. Size ----
    size_rows = measure_sizes()
    print("MESSAGE SIZE (bytes on the wire, one DELIVER message)")
    print("| Message | JSON | CTP/1 | CTP/1 smaller by |")
    print("|---|---|---|---|")
    for label, j, t, saving in size_rows:
        print("| " + label + " | " + str(j) + " | " + str(t) + " | " + str(saving) + "% |")

    # ---- 2. Speed ----
    print()
    print("ENCODE + DECODE TIME (microseconds per message, "
          + str(SAMPLES) + " samples x " + str(MESSAGES_PER_SAMPLE) + " messages)")
    print("| Protocol | Mean | Std dev | Min | Max |")
    print("|---|---|---|---|---|")
    speed_rows = []
    for protocol in PROTOCOLS:
        t = measure_speed(protocol)
        row = (protocol.NAME, round(statistics.mean(t), 2), round(statistics.stdev(t), 2),
               round(min(t), 2), round(max(t), 2))
        speed_rows.append((protocol.NAME, t))
        print("| " + " | ".join(str(x) for x in row) + " |")

    # ---- 3. Save everything to a CSV file (for charts in the report) ----
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["metric", "case", "json", "ctp1"])
        for label, j, t, _ in size_rows:
            writer.writerow(["size_bytes", label, j, t])
        json_times = speed_rows[0][1]
        text_times = speed_rows[1][1]
        for i in range(SAMPLES):
            writer.writerow(["encode_decode_us", "sample " + str(i + 1),
                             round(json_times[i], 2), round(text_times[i], 2)])
    print()
    print("Saved all samples to " + CSV_PATH)


if __name__ == "__main__":
    main()
    