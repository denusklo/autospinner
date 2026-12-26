/*
Status: COMPLETE
Purpose: Check the shared repository policy tokens, router markers, size limits, links and secrets.
Readers: Codex, Claude Code, harness maintainers, and independent reviewers.
Source of truth: docs/shared-harness/REPOSITORY-POLICY.md.
*/
'use strict';

const fs = require('fs');
const path = require('path');
const { rootState } = require('./platform.js');   // work order 135: the fixed root of the PC, or a root that another machine declares

const ROOT = path.resolve(__dirname, '..', '..');
const ROUTER_MAX_LINES = 100; // CLAUDE.md is an auto-loaded router; a growing router is an early failure sign
const POLICY = 'docs/shared-harness/REPOSITORY-POLICY.md';
const MARKER = 'SHARED_POLICY_AUTHORITY=docs/shared-harness/REPOSITORY-POLICY.md';
const REQUIRED = [
  'AGENTS.md',
  'CLAUDE.md',
  POLICY,
  'docs/shared-harness/validate-shared-harness.js'
];
const CONSTANTS = [
  'SHARED_POLICY_VERSION=1',
  'SHARED_REPOSITORY_ROOT=C:\\Projects\\autospinner',
  'SHARED_RETRY_BUDGET=2_PER_CAPABILITY_TIER',
  'SHARED_RETRY_RESET=NO_RESET_FOR_SAME_PATCH_CHAIN',
  'SHARED_REVIEW=FRESH_READ_ONLY_FOR_ANY_WRITE',
  'SHARED_COMMIT_AUTHORITY=EXPLICIT_USER_ONLY',
  'SHARED_FACTS_LOADING=TARGETED_ONLY',
  'SHARED_PARALLEL_WRITES=PROHIBITED_BY_DEFAULT'
];
const SECRET_PATTERNS = [
  ['private key block', /-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/],
  ['OpenAI-style key', /\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b/],
  ['GitHub-style token', /\bgh[pousr]_[A-Za-z0-9]{20,}\b/],
  ['bearer credential', /\bBearer\s+[A-Za-z0-9._~-]{24,}\b/],
  ['JWT credential', /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/]
];

function full(relative) {
  return path.join(ROOT, ...relative.split('/'));
}

function read(relative) {
  return fs.readFileSync(full(relative), 'utf8');
}

function count(text, literal) {
  return text.split(literal).length - 1;
}

function metrics(text) {
  const lines = text.replace(/\r\n/g, '\n').split('\n');
  return {
    bytes: Buffer.byteLength(text, 'utf8'),
    lines: lines.length,
    maxLine: lines.reduce((value, line) => Math.max(value, line.length), 0)
  };
}

function localLinks(relative, text) {
  const links = [];
  const pattern = /(?<!!)\[[^\]]+\]\(([^)]+)\)/g;
  let match;
  while ((match = pattern.exec(text)) !== null) {
    let target = match[1].trim().replace(/^<|>$/g, '');
    if (/^(?:https?:|mailto:|app:)/i.test(target) || target.startsWith('#')) continue;
    const hash = target.indexOf('#');
    if (hash >= 0) target = target.slice(0, hash);
    try { target = decodeURIComponent(target); }
    catch (_) { links.push({ source: match[1], error: 'invalid URL encoding' }); continue; }
    links.push({ source: match[1], resolved: path.resolve(path.dirname(full(relative)), target || '.') });
  }
  return links;
}

function validate() {
  const errors = [];
  let checks = 0;
  const check = (condition, message) => {
    checks += 1;
    if (!condition) errors.push(message);
  };

  // Review 135, L1: on the PC the text of before order 135; a declared root exists on another platform only, and there the reason is told.
  check(rootState(ROOT).ok, process.platform === 'win32' ? `root mismatch: ${ROOT}` : `root mismatch: ${rootState(ROOT).why}`);
  const files = new Map();
  for (const relative of REQUIRED) {
    check(fs.existsSync(full(relative)), `missing required path ${relative}`);
    if (fs.existsSync(full(relative))) {
      const text = read(relative);
      files.set(relative, text);
      check(Buffer.byteLength(text, 'utf8') > 0, `empty required path ${relative}`);
    }
  }

  const policy = files.get(POLICY) || '';
  check(/\*\*Status:\*\* COMPLETE/.test(policy), `${POLICY}: status must be COMPLETE`);
  for (const literal of CONSTANTS) check(count(policy, literal) === 1, `${POLICY}: constant must appear once: ${literal}`);

  for (const router of ['AGENTS.md', 'CLAUDE.md']) {
    const text = files.get(router) || '';
    check(count(text, MARKER) === 1, `${router}: shared-policy marker must appear once`);
    check(/shared (?:repository )?policy/i.test(text) && /cross-runtime invariant/i.test(text), `${router}: shared-policy precedence missing`);
    check(/validate-shared-harness\.js/.test(text), `${router}: shared validator command missing`);
  }

  for (const relative of ['AGENTS.md', 'CLAUDE.md', POLICY]) {
    const text = files.get(relative) || '';
    const value = metrics(text);
    check(value.lines <= 450, `${relative}: ${value.lines} lines exceeds 450`);
    if (relative === 'CLAUDE.md') check(value.lines <= ROUTER_MAX_LINES, `${relative}: ${value.lines} lines exceeds router limit ${ROUTER_MAX_LINES}`);
    check(value.bytes <= 32 * 1024, `${relative}: ${value.bytes} bytes exceeds 32 KiB`);
    check(value.maxLine <= 500, `${relative}: maximum line ${value.maxLine} exceeds 500`);
    for (const link of localLinks(relative, text)) {
      if (link.error) errors.push(`${relative}: ${link.error} in ${link.source}`);
      else {
        const escaped = path.relative(ROOT, link.resolved);
        if (escaped.startsWith('..') || path.isAbsolute(escaped)) errors.push(`${relative}: local link escapes repository: ${link.source}`);
        else if (!fs.existsSync(link.resolved)) errors.push(`${relative}: missing local link ${link.source}`);
      }
    }
    for (const [label, pattern] of SECRET_PATTERNS) if (pattern.test(text)) errors.push(`${relative}: possible ${label}`);
  }

  return { checks, errors: [...new Set(errors)] };
}

function selfTest() {
  const failures = [];
  let checks = 0;
  const expect = (condition, label) => { checks += 1; if (!condition) failures.push(label); };
  expect(count('A TOKEN B TOKEN', 'TOKEN') === 2, 'literal count');
  expect(metrics('a\nb').lines === 2, 'line metrics');
  expect(ROUTER_MAX_LINES === 100 && metrics('x\n'.repeat(120)).lines > ROUTER_MAX_LINES, 'router line limit');
  expect(SECRET_PATTERNS[1][1].test(`sk-${'A'.repeat(24)}`), 'secret detection');
  if (failures.length) {
    console.error(`SHARED_VALIDATOR_SELF_TEST FAIL ${failures.join('; ')}`);
    process.exit(1);
  }
  console.log(`SHARED_VALIDATOR_SELF_TEST PASS ${checks}/${checks}`);
}

if (process.argv.includes('--self-test')) selfTest();
else {
  let result;
  try { result = validate(); }
  catch (error) {
    console.error(`SHARED_HARNESS_VALIDATION FAIL fatal: ${error.message}`);
    process.exit(1);
  }
  if (result.errors.length) {
    for (const error of result.errors) console.error(`FAIL ${error}`);
    console.error(`SHARED_HARNESS_VALIDATION FAIL checks=${result.checks} errors=${result.errors.length}`);
    process.exit(1);
  }
  console.log(`SHARED_HARNESS_VALIDATION PASS checks=${result.checks}`);
}

module.exports = { count, localLinks, metrics, validate };
