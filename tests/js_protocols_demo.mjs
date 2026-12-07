/*
 * js_protocols_demo.mjs - quick check of the JavaScript protocols (Student 3: Mahmoud).
 *
 * Encodes the same tricky message as the Python self-checks
 * (py -m protocols.json_protocol / py -m protocols.text_protocol),
 * so you can compare the output with your own eyes.
 *
 * Run from the main project folder:   node tests/js_protocols_demo.mjs
 */

import * as jsonProtocol from "../client/json_protocol.js";
import * as textProtocol from "../client/text_protocol.js";

const tricky = 'مرحبا "quotes" {braces} | pipe \\ backslash \\n \\t\nsecond line';
const msg = { type: "SEND", uuid: "a1b2", conv_id: 3, from: "ali", to: "anas",
              content: tricky, ts: 1733500000.123 };

for (const protocol of [jsonProtocol, textProtocol]) {
  const wire = protocol.encode(msg);
  console.log("=== " + protocol.NAME + " on the wire:");
  console.log(wire);
  console.log("size in bytes:", new TextEncoder().encode(wire).length);
  const back = protocol.decode(wire);
  console.log("same as original?", JSON.stringify(back) === JSON.stringify(msg));
  console.log();
}
