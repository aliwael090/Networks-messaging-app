"""
make_charts.py - turns the measurement CSVs into charts and tables for the PDF
(Student 4: Omar).

Reads (from benchmarks/results/):
  protocol_<run>_summary.csv   newest one, from:  python -m benchmarks.load_test protocol
  scale_<run>_summary.csv      newest one, from:  python -m benchmarks.load_test scale
  distance*.csv                every file, columns label,sample,rtt_ms, pasted from
                               the phone's latency test (page opened with ?bench=1)

Writes (to benchmarks/results/):
  charts/*.png   one chart per measure, ready for the PDF
  tables.md      the same numbers as tables (for the README / PDF)

Run from the main project folder:   python -m benchmarks.make_charts
Needs matplotlib:                   pip install matplotlib
"""

import csv
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")   # draw to files, no window
import matplotlib.pyplot as plt

RESULTS = Path(__file__).parent / "results"
CHARTS = RESULTS / "charts"

# Colours: blue and orange, checked for colour-blind separation. Every bar also
# carries its number as a label, so colour is never the only way to read it.
BLUE, ORANGE = "#257de0", "#f47230"
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
NAMES = {"json": "JSON", "text": "CTP/1"}


# ------------------------------------------------------------------ reading

def newest(pattern):
    files = sorted(RESULTS.glob(pattern))
    return files[-1] if files else None


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(value):
    return float(value) if value not in ("", None) else None


# ------------------------------------------------------------------ styling

def new_axes(title, ylabel):
    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=200)
    ax.set_title(title, loc="left", fontsize=11, color=TEXT, fontweight="bold")
    ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    ax.tick_params(colors=MUTED, labelsize=8, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#bbbbbb")
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def label_bars(ax, bars, fmt):
    for bar in bars:
        height = bar.get_height()
        ax.annotate(fmt.format(height), (bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 2), textcoords="offset points",
                    ha="center", va="bottom", fontsize=7, color=TEXT)


def grouped_bars(ax, cases, series, fmt):
    """series = [(name, colour, [values per case])]"""
    width = 0.38
    for k, (name, colour, values) in enumerate(series):
        xs = [i + (k - 0.5) * width for i in range(len(cases))]
        # small gap between neighbouring bars (edge in the background colour)
        bars = ax.bar(xs, values, width, label=name, color=colour,
                      edgecolor="white", linewidth=1.5)
        label_bars(ax, bars, fmt)
    ax.set_xticks(range(len(cases)))
    ax.set_xticklabels(cases)
    ax.set_ylim(0, ax.get_ylim()[1] * 1.12)   # room for the number labels
    # legend above the plot, so it never covers a bar
    ax.legend(frameon=False, fontsize=8, ncol=len(series), loc="lower right",
              bbox_to_anchor=(1, 1.0))


def save(fig, name):
    CHARTS.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(CHARTS / name, facecolor="white")
    plt.close(fig)
    print("  chart:", CHARTS / name)


def md_table(rows, keys):
    lines = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    for r in rows:
        lines.append("| " + " | ".join(str(r[k]) for k in keys) + " |")
    return "\n".join(lines)


# ------------------------------------------------------------- the metrics

def protocol_metric(tables):
    path = newest("protocol_*_summary.csv")
    if not path:
        print("  (no protocol results yet)")
        return
    rows = read_csv(path)
    cases = list(dict.fromkeys(r["case"] for r in rows))
    by = {(r["protocol"], r["case"]): r for r in rows}

    fig, ax = new_axes("Message size on the wire (one SEND)", "bytes")
    grouped_bars(ax, cases, [
        (NAMES["json"], BLUE, [num(by["json", c]["wire_bytes"]) for c in cases]),
        (NAMES["text"], ORANGE, [num(by["text", c]["wire_bytes"]) for c in cases])], "{:.0f}")
    save(fig, "protocol_size.png")

    fig, ax = new_axes("Latency, sender to receiver (mean)", "ms")
    grouped_bars(ax, cases, [
        (NAMES["json"], BLUE, [num(by["json", c]["mean_ms"]) for c in cases]),
        (NAMES["text"], ORANGE, [num(by["text", c]["mean_ms"]) for c in cases])], "{:.1f}")
    save(fig, "protocol_latency.png")

    for r in rows:
        r["protocol"] = NAMES[r["protocol"]]
    tables.append("## Metric 1 - JSON vs CTP/1 (source: " + path.name + ")\n\n" + md_table(
        rows, ["protocol", "case", "wire_bytes", "samples", "mean_ms", "median_ms", "p95_ms", "max_ms"]))


def scale_metric(tables):
    path = newest("scale_*_summary.csv")
    if not path:
        print("  (no scale results yet)")
        return
    rows = read_csv(path)
    clients = [int(r["clients"]) for r in rows]
    labels = [str(c) for c in clients]
    positions = range(len(clients))

    fig, ax = new_axes("Latency vs connected clients", "ms (log scale)")
    for key, name, colour, style in (("mean_ms", "mean", BLUE, "-"), ("p95_ms", "95th percentile", ORANGE, "--")):
        values = [num(r[key]) for r in rows]
        ax.plot(positions, values, style, color=colour, linewidth=2, marker="o",
                markersize=6, markeredgecolor="white", markeredgewidth=1.5, label=name)
        ax.annotate(f"{values[-1]:.0f} ms", (positions[-1], values[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=7, color=TEXT)
    ax.set_yscale("log")
    ax.set_xticks(list(positions))
    ax.set_xticklabels(labels)
    ax.set_xlabel("connected clients", color=MUTED, fontsize=9)
    ax.legend(frameon=False, fontsize=8, ncol=2, loc="lower right", bbox_to_anchor=(1, 1.0))
    save(fig, "scale_latency.png")

    fig, ax = new_axes("Throughput: messages delivered per second", "messages / s")
    bars = ax.bar(positions, [num(r["throughput_msg_s"]) for r in rows], 0.55,
                  color=BLUE, edgecolor="white", linewidth=1.5)
    label_bars(ax, bars, "{:.0f}")
    ax.set_xticks(list(positions))
    ax.set_xticklabels([f"{r['clients']} clients\n(offered {float(r['offered_msg_s']):.0f}/s)" for r in rows])
    save(fig, "scale_throughput.png")

    tables.append("## Metric 2 - Scalability (source: " + path.name + ")\n\n" + md_table(
        rows, ["clients", "offered_msg_s", "sent", "delivered", "lost", "throughput_msg_s",
               "mean_ms", "median_ms", "p95_ms", "max_ms"]))


def distance_metric(tables):
    samples = {}   # label -> [rtt]
    lost = {}
    for path in sorted(RESULTS.glob("distance*.csv")):
        for r in read_csv(path):
            samples.setdefault(r["label"], [])
            lost.setdefault(r["label"], 0)
            if num(r["rtt_ms"]) is None:
                lost[r["label"]] += 1
            else:
                samples[r["label"]].append(num(r["rtt_ms"]))
    if not samples:
        print("  (no distance results yet: paste the phone's CSV into benchmarks/results/distance_<label>.csv)")
        return

    labels = list(samples)
    fig, ax = new_axes("Phone round trip (SEND to ACK) by distance", "ms")
    colours = [BLUE, ORANGE] + ["#00b894", "#6a4ce2"]
    for i, label in enumerate(labels):
        values = samples[label]
        # every sample as a dot (slightly spread sideways), the mean as a bar
        xs = [i + ((j % 7) - 3) * 0.04 for j in range(len(values))]
        ax.scatter(xs, values, s=14, color=colours[i % 4], alpha=0.7,
                   edgecolors="white", linewidths=0.6, zorder=3)
        mean = statistics.mean(values)
        ax.hlines(mean, i - 0.25, i + 0.25, color=TEXT, linewidth=2, zorder=4)
        ax.annotate(f"mean {mean:.1f} ms", (i + 0.27, mean), va="center", fontsize=7, color=TEXT)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels)
    ax.set_xlim(-0.6, len(labels) - 0.2)
    save(fig, "distance.png")

    rows = []
    for label in labels:
        got = sorted(samples[label])
        rows.append({"position": label, "samples": len(got), "lost": lost[label],
                     "mean_ms": round(statistics.mean(got), 1),
                     "median_ms": round(statistics.median(got), 1),
                     "p95_ms": round(got[min(len(got) - 1, round(0.95 * (len(got) - 1)))], 1),
                     "min_ms": round(got[0], 1), "max_ms": round(got[-1], 1)})
    tables.append("## Metric 3 - Distance to the Wi-Fi router (phone ?bench=1 test)\n\n" + md_table(
        rows, ["position", "samples", "lost", "mean_ms", "median_ms", "p95_ms", "min_ms", "max_ms"]))


def main():
    tables = []
    protocol_metric(tables)
    scale_metric(tables)
    distance_metric(tables)
    if tables:
        (RESULTS / "tables.md").write_text("\n\n".join(tables) + "\n", encoding="utf-8")
        print("  tables:", RESULTS / "tables.md")


if __name__ == "__main__":
    main()
