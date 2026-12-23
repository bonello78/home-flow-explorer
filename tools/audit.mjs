#!/usr/bin/env node
// Audit of the Lovelace card shipped with Home Flow Explorer.
//
// The card runs inside the Home Assistant frontend with the user's session, so it
// must do nothing beyond drawing the map. This script fails (exit 1) when it finds
// anything outside that scope.
//
//   node tools/audit.mjs [file ...]      audit the given files (default: both copies of the card)
//   node tools/audit.mjs --self-test     prove the audit catches a planted fetch and an extra global
import fs from 'node:fs';
import vm from 'node:vm';

const CARD_TAG = 'home-flow-explorer';
const DEFAULT_FILES = ['home-flow-explorer.js', 'custom_components/home_flow_explorer/www/home-flow-explorer.js'];
const EXPECTED_GLOBALS = ['customCards'];

// Tokens the card has no reason to use. Each entry is a regular expression on the source.
const FORBIDDEN = [
  [/\bfetch\s*\(/, 'network request (fetch)'],
  [/\bXMLHttpRequest\b/, 'network request (XMLHttpRequest)'],
  [/\bWebSocket\b/, 'own WebSocket connection'],
  [/\bEventSource\b/, 'server-sent events'],
  [/\bsendBeacon\b/, 'beacon request'],
  [/\beval\s*\(/, 'eval'],
  [/\bFunction\s*\(/, 'Function constructor'],
  [/\bimport\s*\(/, 'dynamic import'],
  [/\bimportScripts\b/, 'importScripts'],
  [/\b(localStorage|sessionStorage|indexedDB)\b/, 'browser storage'],
  [/\bcookie\b/, 'cookies'],
  [/\bpostMessage\b/, 'postMessage'],
  [/\batob\s*\(|\bfromCharCode\b/, 'decoding hidden text'],
  [/\\u[0-9a-fA-F]{4}|\\x[0-9a-fA-F]{2}/, 'escaped characters (possible obfuscation)'],
  [/\blocation\b/, 'page location'],
  [/\bdocument\.(cookie|write|domain)\b/, 'document access'],
  [/\bcallApi\b/, 'Home Assistant REST call'],
  [/\bconnection\.sendMessage\b|\bsendMessagePromise\b/, 'raw Home Assistant WebSocket message'],
  [/\bsubscribe(Events|Message)\b/, 'Home Assistant event subscription'],
];

// Allowed on purpose, with the reason. Every other use of these tokens fails.
const ALLOWED = [
  // The whole SVG is built by the HTML parser (the only approach that renders reliably in Safari).
  // Every value that comes from the configuration or from Home Assistant goes through esc() or Number().
  [/\binnerHTML\b/g, 'innerHTML', null],
  // Two websocket commands of the integration, both admin only on the server side.
  // graph: the map data, with the viewer's interface language so the map text follows it.
  // save_layout: the node positions the user dragged, sent as one object built by the card (or empty, to reset).
  [/\bcallWS\s*\(/g, 'callWS', /\bcallWS\s*\(\s*\{\s*type:\s*'home_flow_explorer\/graph'\s*,\s*language:\s*String\(this\._h\.language\s*\|\|\s*''\)\s*\}\s*\)|\bcallWS\s*\(\s*\{\s*type:\s*'home_flow_explorer\/save_layout'\s*,\s*layout:\s*lay\s*\}\s*\)/g],
  // Optional `debug: true`: writes layout figures to Home Assistant's own log, nowhere else.
  [/\bcallService\s*\(/g, 'callService', /\bcallService\s*\(\s*'system_log'\s*,\s*'write'\s*,/g],
  // Same debug line: the browser name helps tell Safari layout problems apart.
  [/\bnavigator\b/g, 'navigator', /\bnavigator\.userAgent\.slice\(0,\s*\d+\)/g],
];

function count(re, text) { return (text.match(re) || []).length; }

function scan(src) {
  const problems = [];
  for (const [re, why] of FORBIDDEN) if (re.test(src)) problems.push(`forbidden: ${why}`);
  for (const [any, name, exact] of ALLOWED) {
    if (!exact) continue;
    const total = count(any, src), ok = count(exact, src);
    if (total !== ok) problems.push(`${name}: ${total - ok} use(s) outside the allowed form`);
  }
  return problems;
}

function run(src) {
  // Executed only after the text scan passed. A fake browser records what the card defines.
  const defined = [];
  const sandbox = {
    HTMLElement: class {},
    customElements: { get: () => undefined, define: (name) => defined.push(name) },
    console,
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  const before = new Set(Object.keys(sandbox));
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox, { timeout: 2000 });
  const added = Object.keys(sandbox).filter(k => !before.has(k)).sort();
  const problems = [];
  if (JSON.stringify(added) !== JSON.stringify(EXPECTED_GLOBALS)) problems.push(`globals written: ${added.join(',') || 'none'} (expected ${EXPECTED_GLOBALS.join(',')})`);
  if (JSON.stringify(defined) !== JSON.stringify([CARD_TAG])) problems.push(`custom elements defined: ${defined.join(',') || 'none'} (expected ${CARD_TAG})`);
  const cards = sandbox.customCards || [];
  if (cards.length !== 1 || cards[0].type !== CARD_TAG) problems.push('customCards entry is not the single home-flow-explorer card');
  return problems;
}

function audit(src) {
  const p = scan(src);
  return p.length ? p : run(src);
}

function selfTest(file) {
  const src = fs.readFileSync(file, 'utf8');
  const cases = [
    ['planted fetch', src + "\nfetch('https://example.invalid/x');\n"],
    ['planted global', src + '\nwindow.hfeLeak = 1;\n'],
    ['planted websocket command', src + "\nthis._h.callWS({type: 'config/auth/list'});\n"],
  ];
  let ok = audit(src).length === 0;
  console.log(`${ok ? 'ok  ' : 'FAIL'} clean card passes`);
  for (const [name, text] of cases) {
    const caught = audit(text).length > 0;
    console.log(`${caught ? 'ok  ' : 'FAIL'} ${name} is caught`);
    ok = ok && caught;
  }
  return ok;
}

const args = process.argv.slice(2);
if (args[0] === '--self-test') process.exit(selfTest(args[1] || DEFAULT_FILES[0]) ? 0 : 1);

let failed = false;
for (const file of args.length ? args : DEFAULT_FILES) {
  const problems = audit(fs.readFileSync(file, 'utf8'));
  if (problems.length) { failed = true; console.log(`FAIL ${file}`); problems.forEach(p => console.log(`  - ${p}`)); }
  else console.log(`ok   ${file}`);
}
process.exit(failed ? 1 : 0);
