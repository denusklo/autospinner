"""Usage text for the phone tools. The tools print these topics in --help; run `python helptext.py TOPIC` too.

Topics: prep, turn, freeze, spin, drag, states, plan, backpack, inventory, replay, helper, team, fake_session (files in scripts/help/; the operator brief for the fake phone is help/fake-operator-brief.md).
"""
import sys
from pathlib import Path

HELP = Path(__file__).resolve().parent/'help'


def utf8_streams():
    """Help holds CJK text; a pipe on a cp1252 console would crash the tool. Never fail on a bad stream."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')


def text(topic):
    utf8_streams()
    return chr(10).join((HELP/f'{t}.txt').read_text(encoding='utf-8') for t in topic.split('+'))


def topics():
    return sorted(p.stem for p in HELP.glob('*.txt'))


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in topics():
        sys.exit(__doc__)
    print(text(sys.argv[1]))
