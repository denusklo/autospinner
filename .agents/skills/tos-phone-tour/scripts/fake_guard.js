'use strict';
// Work order 69. Preloaded into every node process of a fake session (NODE_OPTIONS=--require this file).
// With TOS_FAKE_SESSION set (not empty, not 0) no node tool may start an adb: phone/autospin.js talks to a phone by itself with
// execSync('adb ...'), and the fake phone does not serve it. The call throws before any process starts. Without the variable this
// file changes nothing.
const flag = (process.env.TOS_FAKE_SESSION || '').trim();   // the same rule as adb_seam.py and snap.sh: trimmed, empty and 0 are off
const on = flag !== '' && flag !== '0';
if (on) {
  const childProcess = require('child_process');
  const ADB = /(^|[\\/\s"'])adb(\.exe|\.cmd)?(["'\s]|$)/i;
  for (const name of ['exec', 'execSync', 'execFile', 'execFileSync', 'spawn', 'spawnSync']) {
    const real = childProcess[name];
    childProcess[name] = function (command, ...rest) {
      const text = [command, ...(Array.isArray(rest[0]) ? rest[0] : [])].join(' ');
      if (ADB.test(text)) {
        throw new Error('TOS_FAKE_SESSION is set: this tool does not talk to a phone in a fake session (no adb is started). Use the skill tools (snap.sh, step.sh, spin.sh, turn.py).');
      }
      return real.call(this, command, ...rest);
    };
  }
}
