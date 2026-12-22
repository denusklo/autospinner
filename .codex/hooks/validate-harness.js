/*
Status: COMPLETE
Purpose: Validate Codex config, agents, hook wiring, router limits, links, and secret patterns.
Readers: Harness maintainers, workers, reviewers, and future CI.
Source of truth: .codex/config.toml, .codex/agents/*.toml, .codex/hooks.json and the hook scripts here.
*/
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..', '..');
const EXPECTED_ROOT = path.win32.normalize('C:\\Projects\\autospinner').toLowerCase();
const REQUIRED = [
  'AGENTS.md', '.codex/config.toml', '.codex/hooks.json',
  '.codex/agents/coding-worker.toml', '.codex/agents/harness-explorer.toml',
  '.codex/agents/harness-worker.toml', '.codex/agents/fresh-context-reviewer.toml',
  '.codex/hooks/pre-tool-use-guard.js', '.codex/hooks/kill-by-name.js', '.codex/hooks/completion-evidence-guard.js',
  '.codex/hooks/test-hooks.js', '.codex/hooks/validate-harness.js'
];
const SECRET_PATTERNS = [
  ['private key block', /-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/],
  ['OpenAI-style key', /\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b/],
  ['GitHub-style token', /\bgh[pousr]_[A-Za-z0-9]{20,}\b/],
  ['AWS access key', /\bAKIA[A-Z0-9]{16}\b/],
  ['bearer credential', /\bBearer\s+[A-Za-z0-9._~-]{24,}\b/],
  ['JWT credential', /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/]
];
const TRIPLE = `'''`;

function full(relative) { return path.join(ROOT, ...relative.split('/')); }
function read(relative) { return fs.readFileSync(full(relative), 'utf8'); }
function rows(text) { return text.replace(/\r\n/g, '\n').split('\n'); }
function metrics(text) {
  const all = rows(text);
  return { bytes: Buffer.byteLength(text, 'utf8'), lines: all.length,
    maxLine: all.reduce((max, line) => Math.max(max, line.length), 0) };
}

function parseTomlSubset(text, label = 'TOML') {
  const values = new Map();
  let section = '';
  let pending = null;
  let pendingValue = [];
  for (const [offset, raw] of rows(text).entries()) {
    const line = raw.trim();
    if (pending) {
      if (line === TRIPLE) {
        values.set(pending, pendingValue.join('\n'));
        pending = null;
        pendingValue = [];
      } else pendingValue.push(raw);
      continue;
    }
    if (!line || line.startsWith('#')) continue;
    const sectionMatch = line.match(/^\[([A-Za-z0-9_.-]+)\]$/);
    if (sectionMatch) { section = sectionMatch[1]; continue; }
    const keyMatch = line.match(/^([A-Za-z0-9_.-]+)\s*=\s*(.*)$/);
    if (!keyMatch) throw new Error(`${label}:${offset + 1} invalid TOML subset syntax`);
    const key = section ? `${section}.${keyMatch[1]}` : keyMatch[1];
    if (values.has(key)) throw new Error(`${label}:${offset + 1} duplicate key ${key}`);
    const value = keyMatch[2].trim();
    if (value === TRIPLE) pending = key;
    else if (/^'[^']*'$/.test(value)) values.set(key, value.slice(1, -1));
    else if (/^\x22(?:[^\x22\\]|\\.)*\x22$/.test(value)) values.set(key, value.slice(1, -1));
    else if (/^(?:true|false)$/.test(value)) values.set(key, value === 'true');
    else if (/^-?\d+$/.test(value)) values.set(key, Number(value));
    else if (/^\[[^\]]*\]$/.test(value)) values.set(key, value);
    else throw new Error(`${label}:${offset + 1} TOML value must be quoted, boolean, integer, or simple array`);
  }
  if (pending) throw new Error(`${label}: unclosed multiline literal for ${pending}`);
  return values;
}

function fileStatus(text) {
  const head = rows(text).slice(0, 12).join('\n');
  const match = head.match(/(?:\*\*Status:\*\*|#\s*Status:|Status:)\s*([A-Z ]+)/);
  return match ? match[1].trim() : null;
}
function walk(directory, predicate, found = []) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const item = path.join(directory, entry.name);
    if (entry.isDirectory()) walk(item, predicate, found);
    else if (predicate(item)) found.push(item);
  }
  return found;
}
function slug(value) {
  return value.trim().toLowerCase().replace(/[`*_~]/g, '')
    .replace(/[^\p{L}\p{N}\s-]/gu, '').replace(/\s+/g, '-').replace(/-+/g, '-');
}
function links(file, text) {
  const result = [];
  const pattern = /(?<!!)\[[^\]]+\]\(([^)]+)\)/g;
  let match;
  while ((match = pattern.exec(text)) !== null) {
    let target = match[1].trim().replace(/^<|>$/g, '');
    if (/^(?:https?:|mailto:|app:)/i.test(target) || target.startsWith('#')) continue;
    const hash = target.indexOf('#');
    const fragment = hash >= 0 ? target.slice(hash + 1) : '';
    if (hash >= 0) target = target.slice(0, hash);
    try { target = decodeURIComponent(target); }
    catch (_) { result.push({ error: 'invalid URL encoding' }); continue; }
    result.push({ resolved: path.resolve(path.dirname(file), target || '.'), fragment, source: match[1] });
  }
  return result;
}
function secretFindings(relative, text) {
  return SECRET_PATTERNS.filter(item => item[1].test(text)).map(item => `${relative}: possible ${item[0]}`);
}

function validateBudget(relative, limits, errors, warnings) {
  const value = metrics(read(relative));
  if (value.lines > limits.lines) errors.push(`${relative}: ${value.lines} lines exceeds ${limits.lines}`);
  if (value.bytes > limits.bytes) errors.push(`${relative}: ${value.bytes} bytes exceeds ${limits.bytes}`);
  if (value.maxLine > limits.maxLine) errors.push(`${relative}: max line ${value.maxLine} exceeds ${limits.maxLine}`);
  if (limits.warnLines && value.lines > limits.warnLines) warnings.push(`${relative}: line warning ${value.lines}`);
  if (limits.warnBytes && value.bytes > limits.warnBytes) warnings.push(`${relative}: byte warning ${value.bytes}`);
}

function runValidation() {
  const errors = [];
  const warnings = [];
  let checks = 0;
  const check = (condition, message) => { checks += 1; if (!condition) errors.push(message); };

  check(path.win32.normalize(ROOT).toLowerCase() === EXPECTED_ROOT, `validator root mismatch: ${ROOT}`);
  for (const relative of REQUIRED) {
    check(fs.existsSync(full(relative)), `missing required file ${relative}`);
    if (fs.existsSync(full(relative))) check(fs.statSync(full(relative)).size > 0, `empty required file ${relative}`);
  }
  const override = full('AGENTS.override.md');
  check(!fs.existsSync(override) || fs.statSync(override).size === 0, 'non-empty root AGENTS.override.md masks AGENTS.md');
  for (const relative of REQUIRED.filter(item => item !== '.codex/hooks.json')) {
    if (fs.existsSync(full(relative))) check(fileStatus(read(relative)) === 'COMPLETE', `${relative}: status must be COMPLETE`);
  }

  try {
    const config = parseTomlSubset(read('.codex/config.toml'), '.codex/config.toml');
    check(config.get('model') === 'gpt-5.6-sol', 'Commander/planning model must be gpt-5.6-sol');
    check(config.get('model_reasoning_effort') === 'max', 'Commander/planning reasoning effort must be max');
    check(config.get('sandbox_mode') === 'workspace-write', 'sandbox_mode must be workspace-write');
    check(config.get('approval_policy') === 'on-request', 'approval_policy must be on-request');
    check(config.get('sandbox_workspace_write.network_access') === false, 'network_access must be false');
    check(config.get('agents.max_depth') === 1, 'agents.max_depth must be 1');
    check(config.get('agents.max_threads') === 3, 'agents.max_threads must be 3');
    check(config.get('features.hooks') === true, 'features.hooks must be true');
    check(config.get('features.multi_agent') === true, 'features.multi_agent must be true');
    check(![...config.keys()].some(key => key.startsWith('hooks.')), 'hooks may not be inline in config.toml');
    check(![...config.keys()].some(key => key.startsWith('mcp_servers.')), 'project config adds an unreviewed MCP server');
  } catch (error) { errors.push(error.message); }

  const agents = {
    'coding-worker': { sandbox: 'workspace-write', model: 'gpt-5.6-sol', effort: 'high' },
    'harness-explorer': { sandbox: 'read-only', model: 'gpt-5.6-terra', effort: 'high' },
    'harness-worker': { sandbox: 'workspace-write', model: 'gpt-5.6-luna', effort: 'medium' },
    'fresh-context-reviewer': { sandbox: 'read-only', model: null, effort: /^(?:high|xhigh|max)$/ }
  };
  for (const [name, expected] of Object.entries(agents)) {
    const relative = `.codex/agents/${name}.toml`;
    try {
      const agent = parseTomlSubset(read(relative), relative);
      check(agent.get('name') === name, `${relative}: name mismatch`);
      check((agent.get('description') || '').length >= 30, `${relative}: description too vague`);
      check((agent.get('developer_instructions') || '').length >= 300, `${relative}: instructions incomplete`);
      check(agent.get('sandbox_mode') === expected.sandbox, `${relative}: sandbox must be ${expected.sandbox}`);
      if (expected.model) check(agent.get('model') === expected.model, `${relative}: model must be ${expected.model}`);
      else check(Boolean(agent.get('model')), `${relative}: model must be set`);
      check(expected.effort instanceof RegExp ? expected.effort.test(String(agent.get('model_reasoning_effort'))) : agent.get('model_reasoning_effort') === expected.effort, `${relative}: reasoning effort must be ${expected.effort}`);
      check(/Do not spawn subagents/i.test(agent.get('developer_instructions') || ''), `${relative}: recursion prohibition missing`);
      check(/ten summary bullets|No more than ten summary bullets/i.test(agent.get('developer_instructions') || ''), `${relative}: report cap missing`);
    } catch (error) { errors.push(error.message); }
  }

  try {
    const hooks = JSON.parse(read('.codex/hooks.json'));
    check(Object.keys(hooks).length === 1 && Boolean(hooks.hooks), 'hooks.json must contain only hooks');
    check(Array.isArray(hooks.hooks.PreToolUse) && hooks.hooks.PreToolUse.length > 0, 'PreToolUse hook missing');
    check(Array.isArray(hooks.hooks.Stop) && hooks.hooks.Stop.length > 0, 'Stop hook missing');
    const serialized = JSON.stringify(hooks);
    check(/pre-tool-use-guard\.js/.test(serialized), 'PreToolUse command missing');
    check(/completion-evidence-guard\.js/.test(serialized), 'Stop command missing');
    check(/commandWindows/.test(serialized), 'Windows hook command missing');
  } catch (error) { errors.push(`hooks.json invalid: ${error.message}`); }

  validateBudget('AGENTS.md', { lines: 300, bytes: 24 * 1024, maxLine: 500, warnLines: 220, warnBytes: 16 * 1024 }, errors, warnings);
  const markdown = [full('AGENTS.md'), full('CLAUDE.md')];
  for (const file of markdown) {
    for (const link of links(file, fs.readFileSync(file, 'utf8'))) {
      if (link.error) { errors.push(`${path.relative(ROOT, file)}: ${link.error}`); continue; }
      const relativeTarget = path.relative(ROOT, link.resolved);
      if (relativeTarget.startsWith('..') || path.isAbsolute(relativeTarget)) {
        errors.push(`${path.relative(ROOT, file)}: local link escapes repository`); continue;
      }
      if (!fs.existsSync(link.resolved)) {
        errors.push(`${path.relative(ROOT, file)}: missing link ${link.source}`); continue;
      }
      if (link.fragment && fs.statSync(link.resolved).isFile()) {
        const slugs = rows(fs.readFileSync(link.resolved, 'utf8'))
          .map(line => (line.match(/^#{1,6}\s+(.+)$/) || [null, null])[1])
          .filter(Boolean).map(slug);
        if (!slugs.includes(link.fragment.toLowerCase())) errors.push(`${path.relative(ROOT, file)}: missing anchor ${link.source}`);
      }
    }
  }

  check(!/\b(?:3|three)\s+(?:materially different\s+)?(?:repair|diagnostic)?\s*attempts\b/i.test(read('AGENTS.md')), 'conflicting three-attempt rule found');
  check(!/148 checks|verify_hazard\.js/i.test(read('AGENTS.md')), 'root router repeats stale verification data');

  const secretFiles = new Set([full('AGENTS.md')]);
  for (const relative of ['.codex']) {
    const directory = full(relative);
    if (!fs.existsSync(directory)) continue;
    for (const file of walk(directory, item => /\.(?:md|toml|json|js|ya?ml|txt)$/i.test(item) || path.basename(item).includes('.bak.'))) {
      secretFiles.add(file);
    }
  }
  for (const file of secretFiles) {
    const relative = path.relative(ROOT, file).replace(/\\/g, '/');
    errors.push(...secretFindings(relative, fs.readFileSync(file, 'utf8')));
  }
  return { checks, errors: [...new Set(errors)], warnings: [...new Set(warnings)] };
}

function selfTest() {
  const failures = [];
  let count = 0;
  const expect = (condition, name) => { count += 1; if (!condition) failures.push(name); };
  const expectThrow = (fn, name) => {
    let threw = false;
    try { fn(); } catch (_) { threw = true; }
    expect(threw, name);
  };
  const valid = parseTomlSubset(`name = 'sample'\nflag = true\ncount = 2\ntext = '''\nbody\n'''`, 'fixture');
  expect(valid.get('name') === 'sample' && valid.get('flag') === true && valid.get('count') === 2, 'valid TOML');
  expectThrow(() => parseTomlSubset('name = bare-word', 'fixture'), 'invalid TOML');
  expectThrow(() => JSON.parse('{invalid'), 'invalid JSON');
  expect(secretFindings('fixture', `sk-${'A'.repeat(24)}`).length === 1, 'secret pattern');
  expect(metrics('a\n'.repeat(10)).lines > 9, 'budget metric');
  if (failures.length) {
    console.error(`VALIDATOR_SELF_TEST FAIL ${failures.join('; ')}`);
    process.exit(1);
  }
  console.log(`VALIDATOR_SELF_TEST PASS ${count}/${count}`);
}

if (process.argv.includes('--self-test')) selfTest();
else {
  let result;
  try { result = runValidation(); }
  catch (error) {
    console.error(`HARNESS_VALIDATION FAIL fatal: ${error.message}`);
    process.exit(1);
  }
  for (const warning of result.warnings) console.warn(`WARN ${warning}`);
  if (result.errors.length) {
    for (const error of result.errors) console.error(`FAIL ${error}`);
    console.error(`HARNESS_VALIDATION FAIL checks=${result.checks} errors=${result.errors.length} warnings=${result.warnings.length}`);
    process.exit(1);
  }
  console.log(`HARNESS_VALIDATION PASS checks=${result.checks} warnings=${result.warnings.length}`);
}

module.exports = { links, metrics, parseTomlSubset, runValidation, secretFindings, status: fileStatus };
