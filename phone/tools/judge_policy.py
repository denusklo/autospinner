"""What a PROVISIONAL judge answer may open (work order 76). The policy is a file, `judge-policy.json`, read by the pre-touch checks.

A provisional answer (judge_store.py) is a model's reading of a rune that the user has not confirmed yet. It is never a user answer:
it does not train the classifier and is never an exemplar. This module decides only whether a provisional answer may COUNT like a
user answer in the pre-touch checks (known_states.KnownStates, board_answers.recent), per DEVICE CLASS:

  fake      the fake phone (TOS_FAKE_SESSION)       provisional answers at or above the threshold count like user answers
  emulator  an Android emulator (serial emulator-N)  the same
  phone     every other device, and "no device known"   default NONE. One switch, `use: true`, set by the commander after the user
            approved it (2026-12-12: the judge on the real phone, state `normal` only), only for the states listed in `states`, and only when the colour of
            the judge agrees with the colour that the reader sees in the cell (`reader_colour`, judge_store.decide).

A judge `unknown`, a type `unknown`, or a confidence below the threshold never counts. A file that cannot be read, has an unknown key,
a bad value or a class that is not listed fails CLOSED: nothing counts. There is no environment override of what counts.

Work order 79: the policy also holds the judge MODE of each class (`mode`: off | first | after:SECONDS; fake and emulator `first`, phone `after:90`).
judge_mode() resolves it for the device that gets the input. The environment variable ASK_USER_JUDGE, when it is set in the process that asks
(for the pi tool: the pi process, not the shell of the operator), and an explicit --judge option override the policy; the reason is always said.

  judge_policy.py [--class CLASS] [--file FILE]    print the effective policy for a device class

Only the models listed under `models` (each with its own threshold, from the benchmark) may count; an answer of another model never does.

Work order 145 (issue #123): the optional key `sources` holds the entry of a source that is NOT a judge model. The one source is `app`: the word of
the user about one cell of one frame, given in the phone app (judge_store.make_app_record: who `app`, no model, no confidence). Its entry names the
device classes, the states and the handling that may count, the scope and the approval of the owner (date and text). The file can only NARROW what the
code was reviewed for: the states normal and enhanced (the states that rule b of the turn reads, board_answers.OK_STATES), the ordinary handling, the
scope `cell and board of the answer`. An entry with anything else, or without the approval, is a broken policy (nothing counts, for the judge too).
Without the entry (or without the key) an answer of the app counts nothing; the judge rules do not change. The class switch `use` and the list
`models` are for judge answers only: they do not open or close the source `app`.

THE SWITCH `open` of the entry (decision of the commander, 2026-12-25, after the table of work order 136). The entry ships CLOSED (`open: false`, and
`closed`: one line that says why). A closed entry lets an answer of the app count for NOTHING at the gate, on any device class: it is stored for the
confirmation of the user on the PC only. Reason: with an answer "normal" from the phone, 4 of the 19 recorded frames that such an answer opens show a rune
that is not normal (weathered runes, Light under a no-entry sign, a burning glow), and they still got a GO of the check before the touch, because after the answer nothing
sees a mark that no reader knows. A later order sets `open: true`, after a guard for such marks exists and after the owner has heard the finding. `open`
must be true or false; a closed entry without its `closed` line is a broken policy. Everything else of the entry (classes, states, handling, scope, the
approval of the owner as he gave it) is what counts once it is open.

Review 145, round 2. (L2) The line `closed` says that the entry counts for nothing, so it is true only while `open` is false: an entry with `open: true`
AND the line `closed` says two things and is a broken policy. The order that opens the entry sets `open: true` and DELETES the line `closed`. (L1) A key
that is written two times in one object of the file (`"open": false, "open": true`) is a broken policy: the JSON reader would take the last one without a
word. (L3) class_known(): `phone` is also the answer of device_class() when NO device is known, because it is the strict class for the judge. For the
source `app` the phone is the ONLY class that counts, so there the fallback would be the open side: judge_store.current gives an answer of the app only
when the class comes from a named device. (M1) A closed entry opens nothing, but a record of the app still STOPS a judge answer that says something else
about the same rune (judge_store.app_against): that rule does not read this file.
"""
import datetime
import argparse
import json
import math
import os
from pathlib import Path
import re
import sys

POLICY_FILE = Path(__file__).resolve().with_name('judge-policy.json')
CLASSES = ('fake', 'emulator', 'phone')
COLOURS = ('water', 'fire', 'wood', 'light', 'dark', 'heart')
SOURCES = ('app',)                       # the sources that are not a judge model (work order 145)
SOURCE_KEYS = {'open', 'classes', 'states', 'handling', 'scope', 'approval'}   # each one is necessary
SOURCE_OPTIONAL = {'closed'}             # the line that says why the entry is closed: necessary while `open` is false, and refused while `open` is true
SOURCE_STATES = ('normal', 'enhanced')   # the widest list that an entry may name: the states that rule b reads (board_answers.OK_STATES)
SOURCE_SCOPE = 'cell and board of the answer'   # the one scope that the code has: judge_store.provisional_entries gives such a record to rule b only
FAKE_ENV = 'TOS_FAKE_SESSION'
MODE_ENV = 'ASK_USER_JUDGE'
EMULATOR_SERIAL = re.compile(r'emulator-\d+')


class PolicyError(ValueError):
    pass


def device_class(env=None, serial=None):
    """'fake', 'emulator' or 'phone'. The fake phone wins. Otherwise the class comes from the serial of the device that gets the input:
    SERIAL when the caller gives one (freeze_live.py --serial), else TOS_SERIAL (what drag.py and turn.py use). ANDROID_SERIAL is not read.
    When a serial is given and TOS_SERIAL names another device, the class is phone. Only an exact emulator-N serial is an emulator;
    anything else, also no serial at all, is a real phone (the strict class)."""
    env = os.environ if env is None else env
    if (env.get(FAKE_ENV) or '').strip() not in ('', '0'):
        return 'fake'
    tos = (env.get('TOS_SERIAL') or '').strip()
    if serial is None:
        serial = tos
    else:
        serial = str(serial).strip()
        if tos and tos != serial:
            return 'phone'
    return 'emulator' if EMULATOR_SERIAL.fullmatch(serial) else 'phone'


def class_known(env=None, serial=None):
    """True when device_class() has its answer from ONE NAMED device: the fake phone, or a serial that is not empty (SERIAL, else TOS_SERIAL) and that, when
    both are given, is the same in both. False for "no serial at all" and for two different serials: device_class() says `phone` for them because that is
    the STRICT class of the judge. For a source that counts ONLY on the phone (the app) the same fallback would be the open side (review 145 L3), so
    judge_store.current gives an answer of such a source only when this is True. The same arguments as device_class()."""
    env = os.environ if env is None else env
    if (env.get(FAKE_ENV) or '').strip() not in ('', '0'):
        return True
    tos = (env.get('TOS_SERIAL') or '').strip()
    if serial is None:
        return bool(tos)
    serial = str(serial).strip()
    return bool(serial) and (not tos or tos == serial)


def _one_of_each_key(pairs):
    """object_pairs_hook of load(): the object as a dict; a key that is there two times is an error (review 145 L1: json.loads takes the LAST value without a
    word, so `"open": false, "open": true` after a hand edit or a bad merge would read as an open entry)."""
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f'the key "{key}" is there two times in one object (only the last one would count)')
        out[key] = value
    return out


def load(path=None):
    """The validated policy dict. Raises PolicyError for anything unexpected (the callers fail closed)."""
    path = Path(path or POLICY_FILE)
    try:
        data = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_one_of_each_key)
    except (OSError, ValueError) as error:
        raise PolicyError(f'cannot read the judge policy {path.name}: {error}') from error
    if not isinstance(data, dict) or set(data) - {'version', 'note', 'models', 'classes', 'sources'} or data.get('version') != 1:
        raise PolicyError('the judge policy needs version 1 and only the keys version, note, models, classes, sources')
    models = data.get('models')
    if not isinstance(models, dict) or not models:
        raise PolicyError('the judge policy needs models: {model: threshold}')
    for model, threshold in models.items():
        if (not isinstance(model, str) or not model or isinstance(threshold, bool) or not isinstance(threshold, (int, float))
                or not math.isfinite(threshold) or not 0 < threshold <= 1):
            raise PolicyError('each model threshold must be a number above 0 and at most 1')
    classes = data.get('classes')
    if not isinstance(classes, dict) or set(classes) != set(CLASSES):
        raise PolicyError(f'the judge policy needs exactly the classes {", ".join(CLASSES)}')
    import review_queue as q
    for name, entry in classes.items():
        if not isinstance(entry, dict) or set(entry) - {'use', 'states', 'mode', 'reader_colour'} or not isinstance(entry.get('use'), bool):
            raise PolicyError(f'class {name}: use must be true or false (and only use, states, mode, reader_colour are allowed)')
        if 'reader_colour' in entry and not isinstance(entry['reader_colour'], bool):
            raise PolicyError(f'class {name}: reader_colour must be true or false')
        if 'mode' in entry:
            import judge_store
            try:
                if not isinstance(entry['mode'], str) or not entry['mode'].strip():
                    raise judge_store.StoreError('the mode must be a text')
                judge_store.parse_mode(entry['mode'])
            except judge_store.StoreError as error:
                raise PolicyError(f'class {name}: mode must be off, first or after:SECONDS ({error})') from error
        states = entry.get('states')
        if states is not None and (not isinstance(states, list) or any(s not in q.STATES or s == 'new' for s in states)):
            raise PolicyError(f'class {name}: states must be a list of known rune states')
        if name == 'phone' and entry['use'] and not states:
            raise PolicyError('class phone: use true needs a non-empty list of states (the states the benchmark shows safe)')
        if name == 'phone' and entry['use'] and entry.get('reader_colour') is not True:
            raise PolicyError('class phone: use true needs reader_colour true (the judge colour must agree with the colour that the reader sees in the cell)')
    if 'sources' in data:
        check_sources(data['sources'], q.ORDINARY)
    return data


def check_sources(sources, ordinary):
    """Raise PolicyError unless SOURCES is {} or {'app': entry} with exactly: classes (device classes, not empty), states (not empty, inside SOURCE_STATES),
    handling (the ordinary handling ORDINARY, nothing else), scope (SOURCE_SCOPE, nothing else), approval {date: YYYY-MM-DD, text: the words of the owner}
    and the switch `open` (true or false, nothing else). `closed` (a text, one line: why it is closed) is necessary while `open` is false, and must NOT be
    there while `open` is true (review 145 L2: the line says that the entry counts for nothing; the order that opens the entry deletes it)."""
    if not isinstance(sources, dict) or set(sources) - set(SOURCES):
        raise PolicyError(f'sources must be an object with only the sources {", ".join(SOURCES)}')
    for name, entry in sources.items():
        if not isinstance(entry, dict) or set(entry) - SOURCE_OPTIONAL != SOURCE_KEYS:
            raise PolicyError(f'source {name}: the entry needs exactly the keys {", ".join(sorted(SOURCE_KEYS))} (and, while it is closed, {", ".join(SOURCE_OPTIONAL)})')
        if entry['open'] is not True and entry['open'] is not False:
            raise PolicyError(f'source {name}: open must be true or false')
        if 'closed' in entry and (not isinstance(entry['closed'], str) or not entry['closed'].strip() or '\n' in entry['closed']):
            raise PolicyError(f'source {name}: closed must be one line of text that says why the entry is closed')
        if entry['open'] is False and 'closed' not in entry:
            raise PolicyError(f'source {name}: a closed entry (open false) needs the line `closed` that says why')
        if entry['open'] is True and 'closed' in entry:
            raise PolicyError(f'source {name}: an open entry (open true) still has the line `closed`, which says that the entry counts for nothing: '
                              f'the order that opens the entry deletes that line (the file must not say two things)')
        for key, allowed in (('classes', CLASSES), ('states', SOURCE_STATES)):
            values = entry[key]
            if (not isinstance(values, list) or not values or any(not isinstance(v, str) or v not in allowed for v in values)
                    or len(set(values)) != len(values)):
                raise PolicyError(f'source {name}: {key} must be a list, not empty, with no repeat, of: {", ".join(allowed)}')
        if entry['handling'] != ordinary:
            raise PolicyError(f'source {name}: the handling must be "{ordinary}" (an answer of the {name} never names another handling for the gate)')
        if entry['scope'] != SOURCE_SCOPE:
            raise PolicyError(f'source {name}: the scope must be "{SOURCE_SCOPE}" (the code has no wider one)')
        approval = entry['approval']
        if (not isinstance(approval, dict) or set(approval) != {'date', 'text'} or not isinstance(approval['date'], str)
                or not isinstance(approval['text'], str) or not approval['text'].strip()):
            raise PolicyError(f'source {name}: approval must be {{date, text}}: the day and the words of the owner')
        try:
            if datetime.date.fromisoformat(approval['date']).isoformat() != approval['date']:
                raise ValueError(approval['date'])
        except ValueError as error:
            raise PolicyError(f'source {name}: the approval date must be YYYY-MM-DD ({error})') from error


def decide_source(answer, policy, klass):
    """decide() for an ANSWER whose `who` names a source that is not a judge model (work order 145: `app`). (True, '') only when ALL hold: the policy has
    an entry for the source; the entry is OPEN (`open` is exactly true: a closed entry counts nothing on any device class); the device class KLASS is in its
    `classes`; the rune type is one of the six colours; the handling is the handling of the entry (the ordinary one); the answer has exactly ONE state and it
    is in `states` of the entry. No model, no threshold and no confidence are read: the answer is the word of the user. The scope of the entry (the cell and
    the board of the answer) is kept by judge_store.provisional_entries, not here."""
    who = answer.get('who')
    sources = policy.get('sources')
    entry = sources.get(who) if isinstance(sources, dict) and isinstance(who, str) else None
    if not isinstance(entry, dict):
        return False, f'the judge policy has no entry for the source {who}: such an answer is stored for the confirmation of the user and counts nothing'
    if entry.get('open') is not True:
        return False, (f'the source {who} is closed in the judge policy ({entry.get("closed") or "no reason given"}): an answer of the {who} is stored for the '
                       f'confirmation of the user on the PC and counts nothing at the gate, on any device class')
    if klass not in entry['classes']:
        return False, f'the judge policy lets an answer of the {who} count only on the device class {", ".join(entry["classes"])}, not on the device class {klass}'
    if answer.get('base') not in COLOURS:
        return False, f'an answer of the {who} counts only for a rune of one of the six colours'
    if answer.get('handling') != entry['handling']:
        return False, f'an answer of the {who} counts only with the handling "{entry["handling"]}"'
    import review_queue as q
    states = answer.get('states')
    states = q.canonical_states(states) if isinstance(states, (list, tuple)) else []
    if len(states) != 1 or states[0] not in entry['states']:
        return False, (f'the state {", ".join(states) or "(none)"} is not one state of the list that may count for an answer of the {who} '
                       f'({", ".join(entry["states"])})')
    return True, ''


def decide(answer, policy, klass):
    """(True, '') when the provisional ANSWER (a dict: base, states, handling, confidence) may count like a user answer for the
    device class KLASS; else (False, reason). POLICY is the dict of load(). Work order 145: an answer whose `who` is not a judge (`judge:<model>`, or no
    `who` at all: the dicts of the judge flow) is decided by its SOURCE entry alone (decide_source); a source without an entry counts nothing."""
    who = answer.get('who')
    if who is not None and not (isinstance(who, str) and who.startswith('judge:')):
        return decide_source(answer, policy, klass)
    entry = policy['classes'].get(klass)
    if not entry or not entry['use']:
        return False, f'the judge policy does not let provisional answers count on a {klass} (the user must answer)'
    threshold = policy['models'].get(answer.get('model'))
    if threshold is None:
        return False, f'the model {answer.get("model")} is not in the judge policy (only benchmarked models may count)'
    confidence = answer.get('confidence')
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence):
        return False, 'the provisional answer has no usable confidence'
    if confidence < threshold:
        return False, f'confidence {confidence:.2f} is below the threshold {threshold:.2f} of {answer["model"]}'
    if answer.get('base') in (None, '', 'unknown') and 'hidden' not in (answer.get('states') or ()):
        return False, 'the judge did not name a rune type'
    allowed = entry.get('states')
    if allowed is not None:
        # A class that counts only some states (the real phone: normal) counts only a plain rune of a colour with the ordinary handling.
        import review_queue as q
        if answer.get('base') not in COLOURS:
            return False, 'on this device only a plain rune of one of the six colours counts'
        if answer.get('handling') != q.ORDINARY:
            return False, f'on this device only the handling "{q.ORDINARY}" counts'
        outside = [s for s in q.canonical_states(answer.get('states') or []) if s not in allowed]
        if outside:
            return False, f'the state {", ".join(outside)} is not in the list of states that may count on a {klass}'
    return True, ''


def effective(klass=None, path=None, env=None, serial=None):
    """(policy or None, class, error text): the policy for this process. Never raises; a broken file gives (None, class, why)."""
    klass = klass or device_class(env, serial)
    try:
        return load(path), klass, ''
    except PolicyError as error:
        return None, klass, str(error)


def judge_mode(klass=None, path=None, env=None, serial=None, flag=None):
    """The judge mode in force for the device that gets the input (work order 79). Returns a dict: kind ('off' | 'first' | 'after'), seconds,
    text (the mode as text), source ('option' | 'environment' | 'policy' | 'default'), device_class, why (one sentence), line (one line for the
    form footer and the command line) and warning (a text when a given value was wrong; the mode is then off).

    Order: the --judge option (FLAG) first, then the environment variable ASK_USER_JUDGE when it is set and not empty in THIS process (ENV),
    then the policy file (`mode` of the class). A policy that cannot be read, or a class without `mode`, gives `off` (fail closed: the user
    answers). A wrong value in the option or in the environment gives `off` with a warning; it does not fall back to the policy."""
    import judge_store
    env = os.environ if env is None else env
    klass = klass or device_class(env, serial)
    policy, _, error = effective(klass, path, env, serial)
    entry = (policy or {}).get('classes', {}).get(klass) or {}
    if policy is None:
        policy_text, policy_why = 'off', f'the judge policy cannot be read ({error}): off'
    elif 'mode' in entry:
        policy_text, policy_why = entry['mode'].strip().lower(), f'judge-policy.json sets it for the {klass} class'
    else:
        policy_text, policy_why = 'off', f'judge-policy.json gives class {klass} no mode: off'
    given, source, label = None, 'policy', policy_why
    if flag is not None:
        given, source, label = flag, 'option', 'the --judge option'
    elif (env.get(MODE_ENV) or '').strip():
        given, source, label = env[MODE_ENV], 'environment', f'the environment variable {MODE_ENV} of this process'
    text, warning = (given if given is not None else policy_text), ''
    if given is not None:
        text = given.strip().lower()
        try:
            judge_store.parse_mode(text)
        except judge_store.StoreError as problem:
            warning = str(problem)
            text = 'off'
    kind, seconds = judge_store.parse_mode(text)
    shown = 'off' if kind == 'off' else 'first' if kind == 'first' else f'after:{seconds:g}'
    if source == 'policy':
        why = policy_why
    elif warning:
        why = f'{label} has a wrong value, so the judge is off'
    else:
        why = f'{label} overrides the policy of the {klass} class ({policy_text})'
    return dict(kind=kind, seconds=seconds, text=shown, source=source, device_class=klass, why=why, warning=warning,
                line=f'Judge mode: {shown} ({klass} class; {why})')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--class', dest='klass', choices=CLASSES)
    p.add_argument('--file', type=Path)
    p.add_argument('--serial', help='the serial of the device that gets the input (default: TOS_SERIAL; none = phone)')
    p.add_argument('--mode', action='store_true', help='print the judge mode in force (work order 79)')
    a = p.parse_args(argv)
    if a.mode:
        print(json.dumps(judge_mode(a.klass, a.file, serial=a.serial), ensure_ascii=False))
        return 0
    policy, klass, error = effective(a.klass, a.file, serial=a.serial)
    if policy is None:
        print(json.dumps(dict(device_class=klass, error=error, counts=False)))
        return 1
    entry = policy['classes'][klass]
    print(json.dumps(dict(device_class=klass, models=policy['models'], use=entry['use'], states=entry.get('states'),
                          mode=entry.get('mode', 'off'), counts=entry['use'],
                          sources={name: dict(source, counts=source['open'] is True and klass in source['classes']) for name, source in (policy.get('sources') or {}).items()})))
    return 0


if __name__ == '__main__':
    sys.exit(main())
