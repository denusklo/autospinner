/*
Status: COMPLETE
Purpose: The check that worktree.js merge runs as ONE watched job after a merge (work order 99, part C): optionally regenerate the solver caches, then the full check.
Usage: node docs/shared-harness/merge-check.js --main MAIN_FOLDER [--regen]
  --regen  run MAIN_FOLDER/docs/shared-harness/regen-test-caches.js first (the merge touched a solver or reader file: see solver-files.js). It prints which files the
           regeneration changed and tells the commander to commit them. It NEVER commits and never stages. A failed regeneration stops here (exit 1): the full check
           would only fail on the stale caches.
  Then it runs MAIN_FOLDER/docs/shared-harness/harness-check.js --full and exits with its exit code.
Exit codes: 0 both passed, 1 a step failed, 2 usage.
Nothing here touches the phone. worktree.js starts it through watch-job.js, so the watchdog tells the commander when the whole job ended.
*/
'use strict';

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

function statusLines(main) {
  const status = spawnSync('git', ['-C', main, 'status', '--porcelain', '--untracked-files=all'], { encoding: 'utf8' });
  return status.status === 0 ? status.stdout.split(/\r?\n/).filter(Boolean) : null;
}

function step(main, label, script, args) {
  const file = path.join(main, 'docs', 'shared-harness', script);
  if (!fs.existsSync(file)) { console.error(`MERGE_CHECK FAIL ${label}: ${file} is missing`); return 1; }
  console.log(`MERGE_CHECK ${label}: node docs/shared-harness/${script} ${args.join(' ')}`.trim());
  return spawnSync(process.execPath, [file, ...args], { cwd: main, stdio: 'inherit' }).status;
}

function run(argv) {
  const at = argv.indexOf('--main');
  const main = at >= 0 && argv[at + 1] ? path.resolve(argv[at + 1]) : '';
  const regen = argv.includes('--regen');
  if (!main || argv.some((arg, i) => arg.startsWith('--') && !['--main', '--regen'].includes(arg) && argv[i - 1] !== '--main')) {
    console.error('usage: node docs/shared-harness/merge-check.js --main MAIN_FOLDER [--regen]');
    return 2;
  }
  if (regen) {
    const before = statusLines(main);   // review 99: a file that was dirty or untracked before the regeneration is not "changed by" it
    const code = step(main, 'step 1 of 2, the merge touched a solver or reader file: regenerate the solver caches', 'regen-test-caches.js', []);
    const after = statusLines(main);
    const files = after && before ? after.filter(line => !before.includes(line)) : after;
    if (files && files.length) {
      console.log(`MERGE_CHECK REGEN changed ${files.length} file(s), NOT committed:\n${files.map(line => `  ${line}`).join('\n')}\nCOMMANDER: review them, then commit them (git add the files above; git commit). The full check below runs on this working tree.`);
    } else if (files) console.log('MERGE_CHECK REGEN changed no file: the caches were current.');
    if (code !== 0) {
      console.error(`MERGE_CHECK FAIL regen-test-caches.js exited ${code}; the full check was not started (it would fail on stale caches)`);
      return 1;
    }
  }
  const code = step(main, regen ? 'step 2 of 2: the full check' : 'the full check', 'harness-check.js', ['--full']);
  return code === 0 ? 0 : 1;
}

if (require.main === module) process.exitCode = run(process.argv.slice(2));
module.exports = { run };
