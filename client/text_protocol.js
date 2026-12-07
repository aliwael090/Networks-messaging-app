/*
 * text_protocol.js - Protocol B for the page: "CTP/1" (Chat Text Protocol).
 * (Student 3: Mahmoud)
 *
 * JavaScript twin of protocols/text_protocol.py: same format, same rules,
 * same bytes for the same message.
 *
 * Format:
 *     Line 1 (header):  CTP/1 <TYPE> <NUMBER_OF_FIELDS>
 *     Then one line per field, in the order of FIELDS[TYPE]:
 *                       <LENGTH_IN_BYTES>:<VALUE>
 *
 * Lengths count BYTES in UTF-8 (an Arabic letter is 2 bytes), never
 * JavaScript characters, so they match what Python counts.
 */

import { FIELDS, floatText, isKnownType, validate } from "./message_types.js";

// The name the page uses in the address:  /ws?proto=text
export const NAME = "text";

// The first word of every message.
export const VERSION = "CTP/1";

const encoder = new TextEncoder();                          // text  -> UTF-8 bytes
const decoder = new TextDecoder("utf-8", { fatal: true });  // bytes -> text (throws on broken bytes)
const NEWLINE = 10;   // the byte value of "\n"
const COLON = 58;     // the byte value of ":"

/** Turn a message object into a CTP/1 string. */
export function encode(msg) {
  // 1. Never send a broken message.
  validate(msg);

  const fields = FIELDS[msg.type];
  const names = Object.keys(fields);   // the fixed order of the fields

  // 2. Header line: version, type, number of fields.
  let out = VERSION + " " + msg.type + " " + names.length + "\n";

  // 3. One line per field: <length in bytes>:<value>
  for (const name of names) {
    const value = fields[name] === "float" ? floatText(msg[name]) : String(msg[name]);
    const size = encoder.encode(value).length;   // BYTES, not characters
    out += size + ":" + value + "\n";
  }
  return out;
}

/** Turn a CTP/1 string back into a message object. */
export function decode(text) {
  // Work on bytes, because the lengths are counted in bytes.
  const data = encoder.encode(text);

  // ---- 1. Read the header line ----
  const headerEnd = data.indexOf(NEWLINE);
  if (headerEnd === -1) throw new Error("no header line");
  const header = decoder.decode(data.subarray(0, headerEnd)).split(" ");
  if (header.length !== 3 || header[0] !== VERSION) {
    throw new Error("bad header, expected 'CTP/1 <TYPE> <N>'");
  }
  const type = header[1];
  if (!isKnownType(type)) throw new Error("unknown message type: " + type);
  const fields = FIELDS[type];
  const count = Object.keys(fields).length;
  if (header[2] !== String(count)) throw new Error(type + " must have " + count + " fields");

  // ---- 2. Read each field: <length>:<value>\n ----
  const msg = { type };
  let pos = headerEnd + 1;                  // where the next field starts
  for (const [name, kind] of Object.entries(fields)) {
    const colon = data.indexOf(COLON, pos);
    if (colon === -1) throw new Error("field '" + name + "' has no length");
    const lengthText = decoder.decode(data.subarray(pos, colon));
    if (!/^[0-9]+$/.test(lengthText)) throw new Error("field '" + name + "' has a bad length");
    const length = Number(lengthText);

    const start = colon + 1;
    const stop = start + length;            // the value is data[start .. stop-1]
    // Right after the value there MUST be a line break, otherwise the length
    // was wrong (message cut short or merged with another).
    if (data[stop] !== NEWLINE) throw new Error("field '" + name + "' length does not match");

    msg[name] = convert(decoder.decode(data.subarray(start, stop)), kind, name);
    pos = stop + 1;                         // jump past the line break
  }

  // ---- 3. Nothing may come after the last field ----
  if (pos !== data.length) throw new Error("extra data after the last field");

  return validate(msg);
}

/** Turn the text of a value back into its type (from FIELDS). */
function convert(text, kind, name) {
  if (kind === "str") return text;
  // Only plain numbers are accepted: Number("") would give 0, Number(" 5") 5.
  const pattern = kind === "int"
    ? /^-?[0-9]+$/
    : /^-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?$/;
  if (!pattern.test(text)) throw new Error("field '" + name + "' must be " + kind);
  return Number(text);
}