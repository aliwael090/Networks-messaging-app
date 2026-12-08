/*
 * bench.js - latency test run FROM A REAL PHONE (Student 4: Omar).
 *
 * Used for the report's "network conditions" metric (phone near vs far from
 * the Wi-Fi router). Hidden unless the page is opened with ?bench=1 :
 *     http://<laptop-ip>:8000/?bench=1
 *
 * What it measures: round-trip time (RTT) of one chat message,
 *     phone --SEND--> server (saves it in the database) --ACK--> phone
 * timed with performance.now() on the phone only, so the laptop's clock and
 * the phone's clock never have to agree. Messages are sent one at a time
 * (the next one only after the previous ACK), so they never queue behind
 * each other.
 *
 * The test messages are real chat messages ("bench near 3/30") to the chosen
 * user, so they also show up in that chat.
 */

const $ = (id) => document.getElementById(id);
const TIMEOUT = 5000;   // ms; no ACK by then = counted as lost

let sendText = null;      // provided by app.js: (to, content) -> uuid
let waiting = null;       // {uuid, startedAt, resolve} for the message in flight
let lastResults = [];

/** Show the panel if the address has ?bench=1. */
export function initBench(sendTextFn) {
  if (new URLSearchParams(location.search).get("bench") !== "1") return;
  sendText = sendTextFn;
  $("bench-panel").classList.remove("hidden");
  $("bench-start").addEventListener("click", runTest);
}

/** Called by app.js for every ACK from the server. */
export function benchOnAck(uuid) {
  if (waiting && waiting.uuid === uuid) {
    const rtt = performance.now() - waiting.startedAt;
    waiting.resolve(rtt);
    waiting = null;
  }
}

async function runTest() {
  const to = $("bench-to").value.trim();
  const label = $("bench-label").value.trim() || "test";
  const count = parseInt($("bench-count").value, 10) || 30;
  const gap = parseInt($("bench-gap").value, 10) || 300;
  if (!to) { show("Enter a username to send the test messages to."); return; }

  $("bench-start").disabled = true;
  lastResults = [];
  for (let i = 1; i <= count; i++) {
    show(`Running ${label}: ${i}/${count}...`);
    const rtt = await measureOne(to, `bench ${label} ${i}/${count}`);
    lastResults.push({ label, sample: i, rtt });
    await sleep(gap);
  }
  $("bench-start").disabled = false;
  showResults(label);
}

/** Send one message and wait for its ACK. Returns the RTT in ms, or null if lost. */
function measureOne(to, content) {
  return new Promise((resolve) => {
    const startedAt = performance.now();
    const uuid = sendText(to, content);
    waiting = { uuid, startedAt, resolve };
    setTimeout(() => {
      if (waiting && waiting.uuid === uuid) { waiting = null; resolve(null); }
    }, TIMEOUT);
  });
}

function showResults(label) {
  const got = lastResults.filter((r) => r.rtt !== null).map((r) => r.rtt).sort((a, b) => a - b);
  const lost = lastResults.length - got.length;
  const mean = got.reduce((a, b) => a + b, 0) / (got.length || 1);
  const pick = (q) => got[Math.min(got.length - 1, Math.round(q * (got.length - 1)))];
  show(`${label}: ${got.length} samples, lost ${lost}\n` +
       `mean ${mean.toFixed(1)} ms | median ${pick(0.5).toFixed(1)} | ` +
       `p95 ${pick(0.95).toFixed(1)} | min ${got[0].toFixed(1)} | max ${got.at(-1).toFixed(1)}`);

  // Raw numbers as CSV, to copy into benchmarks/results/ on the laptop.
  $("bench-csv").value = "label,sample,rtt_ms\n" + lastResults
    .map((r) => `${r.label},${r.sample},${r.rtt === null ? "" : r.rtt.toFixed(2)}`).join("\n");
  $("bench-csv").classList.remove("hidden");
}

function show(text) { $("bench-out").textContent = text; }
function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
