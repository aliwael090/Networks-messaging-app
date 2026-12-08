/*
 * check_js_protocols.mjs - proves the JavaScript protocols agree with Python.
 * (Student 3: Mahmoud)
 *
 * Reads tests/protocol_vectors.json (made by Python) and, for every message
 * and for BOTH protocols, checks:
 *   1. JS encode(msg) gives EXACTLY the same text as Python's encode(msg).
 *   2. JS decode(Python's text) gives back the same message.
 *
 * Run from the main project folder:
 *     py -m tests.make_protocol_vectors      (Python writes the answer key)
 *     node tests/check_js_protocols.mjs      (JavaScript is checked against it)
 */

import { readFileSync } from "node:fs";
import * as jsonProtocol from "../client/json_protocol.js";
import * as textProtocol from "../client/text_protocol.js";

const vectors = JSON.parse(readFileSync("tests/protocol_vectors.json", "utf-8"));
// Python's protocol name -> the JS module and the key in the vector file.
const PROTOCOLS = [
  { module: jsonProtocol, key: "json" },
  { module: textProtocol, key: "text" },
];

/** Same message? Same keys, and every value equal (numbers compared as numbers). */
function sameMessage(a, b) {
  const keysA = Object.keys(a).sort();
  const keysB = Object.keys(b).sort();
  if (keysA.join(",") !== keysB.join(",")) return false;
  return keysA.every((key) => a[key] === b[key]);
}

let passed = 0;
let failed = 0;

for (const vector of vectors) {
  for (const { module, key } of PROTOCOLS) {
    const label = module.NAME + " | " + vector.name;
    const pythonText = vector[key];

    // Check 1: JavaScript writes exactly what Python writes.
    const jsText = module.encode(vector.msg);
    if (jsText !== pythonText) {
      failed++;
      console.log("FAIL encode  " + label);
      console.log("   Python: " + JSON.stringify(pythonText));
      console.log("   JS:     " + JSON.stringify(jsText));
      continue;
    }

    // Check 2: JavaScript reads Python's text back into the same message.
    const decoded = module.decode(pythonText);
    if (!sameMessage(decoded, vector.msg)) {
      failed++;
      console.log("FAIL decode  " + label);
      continue;
    }
    passed++;
  }
}

console.log(passed + " passed, " + failed + " failed (" + vectors.length +
            " messages x " + PROTOCOLS.length + " protocols)");
// A non-zero exit code tells scripts and teammates that something is wrong.
process.exitCode = failed === 0 ? 0 : 1;