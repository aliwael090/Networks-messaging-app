/*
 * json_protocol.js - Protocol A for the page: every message is one JSON object.
 * (Student 3: Mahmoud)
 *
 * JavaScript twin of protocols/json_protocol.py: for the same message it
 * produces exactly the same text, byte for byte, so the server and the phone
 * always agree.
 *
 * Example on the wire:
 * {"type":"SEND","uuid":"a1b2","conv_id":3,"from":"ali","to":"anas","content":"hi","ts":1733500000.123}
 */

import { FIELDS, floatText, validate } from "./message_types.js";

// The name the page uses in the address:  /ws?proto=json
export const NAME = "json";

/** Turn a message object into a JSON string to send over the WebSocket. */
export function encode(msg) {
  // 1. Never send a broken message.
  validate(msg);

  // 2. Build the JSON by hand, field by field, in the contract's order:
  //    "type" first, then FIELDS order. Python does the same, so the text matches.
  //    JSON.stringify(value) escapes quotes, backslashes, line breaks and tabs.
  //    Like Python's ensure_ascii=False, it keeps Arabic as real letters.
  const parts = ['"type":' + JSON.stringify(msg.type)];
  for (const [field, kind] of Object.entries(FIELDS[msg.type])) {
    const value = msg[field];
    const text = kind === "float" ? floatText(value) : JSON.stringify(value);
    parts.push(JSON.stringify(field) + ":" + text);
  }
  return "{" + parts.join(",") + "}";
}

/** Turn a JSON string from the WebSocket back into a message object. */
export function decode(text) {
  // 1. Parse the text. Bad JSON becomes one clear Error.
  let msg;
  try {
    msg = JSON.parse(text);
  } catch (error) {
    throw new Error("not valid JSON: " + error.message);
  }

  // 2. A message must be a JSON object {...}, not a list or a number.
  if (typeof msg !== "object" || msg === null || Array.isArray(msg)) {
    throw new Error("a JSON message must be an object {...}");
  }

  // 3. Check it against the contract.
  return validate(msg);
}