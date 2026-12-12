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
"""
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


def load(path=None):
    """The validated policy dict. Raises PolicyError for anything unexpected (the callers fail closed)."""
    path = Path(path or POLICY_FILE)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise PolicyError(f'cannot read the judge policy {path.name}: {error}') from error
    if not isinstance(data, dict) or set(data) - {'version', 'note', 'models', 'classes'} or data.get('version') != 1:
        raise PolicyError('the judge policy needs version 1 and only the keys version, note, models, classes')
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
    return data


def decide(answer, policy, klass):
    """(True, '') when the provisional ANSWER (a dict: base, states, handling, confidence) may count like a user answer for the
    device class KLASS; else (False, reason). POLICY is the dict of load()."""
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
                          mode=entry.get('mode', 'off'), counts=entry['use'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
