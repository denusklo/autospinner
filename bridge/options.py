"""Work order 154 (OP-1 of the options design, issue #119): the ONE table of the options. Every option of spin.sh (rules.FLAGS, SESSION, ALWAYS, NOT_HERE) and every field of a session start has
its class here, and a class A entry has what the app shows: its title, its choices, its short text for the bar, its group and the pairs that cannot go together. The app keeps no such table:
`GET /v1/options` gives this one (PROTOCOL.md, "The options"), and `session/rules` takes only what it offers.

  A   the app shows it as a choice
  B   later. No list offers it; the calls of before work order 154 (`session/start`, `session/wave`, `plan`) take it as before
  C   never a choice of a list (a cell of one board, a setting of the search, a mechanic without a live proof, what the service decides)

A rule of a wave has a group: `enemy` (it is the word of the user about ONE enemy in ONE phase: after a sign that the enemy may be another one it is to check), `path` (it is about the path only,
and it can only make the path shorter) or `team` (work order 168: it says what the TEAM can do, 2\u6d88, and no other enemy makes it wrong: it is never to check). A flag that this table does not offer counts as `enemy`. One value of an `enemy` row can be no word about an enemy (`no_word`): `max` of the two rows
of combos asks for as many as the search finds. It is no demand that another enemy could break, so it is as safe as the plain wave (the owner's battle of 2026-12-26: Auto waited for a look at
`total most` after each doubt). So is `most` of the row `Clear a colour`: a wish (work order 170).

Work order 158 (issue #143): each row says in plain words what the option does (`does`) and, when the Rules panel does not have it, why not (`why`) and what brings it (`comes`). `--page` makes
OPTIONS-TABLE.md, the page for the owner, from this table and from golden/typed-options.json (the recorded commands). THE PANEL OF THE APP HAS A FIXED ROOM: at most 14 lines of keys and 8 keys in
a line (Options.kt: MOST_LINES, MOST_KEYS), and an app from before work order 173 has 12 lines and does not know the kind `number`. An app that says `long_list` (work orders 177 and 178) has a panel that scrolls: 40 lines, and the kind `picks`. A list above the room of an app, or a `kind` or a rule of a pair that the app does not know, takes
the panel away from the app (before issue #134 it ended each start): test_options.py holds the list against the numbers of Options.kt. So a row that needs a newer app has `room`: the word with which an app says that
it has the room (`wave_rows`). Each other app gets the list of before, with its 12 lines. What a row has otherwise for an app that says a word stands in its `forms` (work order 177).

    python bridge/options.py --page                                                write OPTIONS-TABLE.md again (after each change of the table)
    python bridge/options.py --recorded [--keep] [--json FILE]                     the recorded spin.sh commands by class: how many the choices of the app cover. --keep: write their options into
                                                                                   golden/typed-options.json, for the counts of the page
    python bridge/options.py --by-rules [--having=TEXT] [--part I/N] [--only TEXT] [--states N] [--scans FILE] [--json FILE]
                                                                                   the recorded commands that the panel can make and whose planning frame exists (--having: only those with an
                                                                                   option that begins with TEXT): the plan with the typed options by `session/start`, and with the set of the panel
                                                                                   by `session/rules`
    python bridge/options.py --left-out [--part I/N] [--only TEXT] [--states N] [--scans FILE] [--json FILE]
                                                                                   the recorded commands with --move-time-ms, --beam, --max-path, --start, --end or --arena whose planning
                                                                                   frame exists: the plan of the service with these options and without them
    python bridge/options.py --left-out-table FILE [FILE ...]                      the table of the runs that --left-out --json kept
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rules  # noqa: E402  (FLAGS and check_flags: the patterns and the rules of spin.sh; it sets the import path of the tools)
import team_profile  # noqa: E402

A, B, C = 'A', 'B', 'C'
PAGE, TYPED = HERE / 'OPTIONS-TABLE.md', HERE / 'golden' / 'typed-options.json'
# Water, Fire, Wood, Light, Dark, Heart: the sign of the game for each one (the owner, 2026-12-26, work order 169). A row of 8 keys has no room for the words: the app broke them on the key.
COLOURS = (('w', '\u6c34'), ('f', '\u706b'), ('g', '\u6728'), ('l', '\u5149'), ('d', '\u6697'), ('h', '\u5fc3'))
FIVE = ('w', 'f', 'g', 'l', 'd')              # the five colours of a five-colour shield: Heart is no colour of it
LINE, PLAIN, JOIN = 40, 'plain', ' \u00b7 '   # `rules.line`: its longest text (a sign counts as two letters: `_room`), its text for no rule, and what stands between two rules
HP_FLOORS = (35, 40, 50, 60, 70)             # percent of the team HP below which auto-wave stops (35 is the lowest that the service takes)
ALWAYS = ('--2-match', '--convert', '--shield-rule')   # the rules that `rules.line` always names when they are set (the first two only for an app that knows how long they count: `line`)
LEFT_OUT = ('--move-time-ms', '--beam', '--max-path', '--start', '--end', '--arena')   # typed 469 times in the recorded commands; the PC tools do the same by themselves today (the design, section 2.4)
READ = ('--start', '--end', '--arena')        # of LEFT_OUT: what the PC reads on the picture by itself. Without them no recorded command got another path (98 commands, work order 154)
DEFAULTS = ('--combo-policy=auto', '--move-time-ms=5000')   # a typed option that says what the tools do without it: it is no rule of a wave
MOVE_TIMES = tuple(range(1000, 5000, 500))   # ms. Never 5000 or more: the tools count on 5000 ms, and a longer time opens a path that the game cuts in the middle (test_options.py)
# What brings an option that the panel does not have, for the page.
COMES = {
    'OP-3': 'the choices of the settings screen: order OP-3 of issue #119',
    '#129': 'a mark on the board: issue #129',
    '#144': 'the board editor: issue #144',
    '#48': 'a live proof first: issue #48',
    '#3': 'a live proof first: issue #3',
    '#24': 'the look of a shot rune first (issue #24), then a longer panel',
    '#170': 'a live proof first, then a row: issue #170',
    'line': 'a longer panel: no order yet',
    'row': 'nothing: the panel has it, in another row',
    'later': 'not planned: only when a battle shows that it is missing',
    'never': 'never'}


def _steps(first, last, word, exact=False):
    return [dict(value=f'{n}' if exact else f'{n}+', label=str(n), part='exactly' if exact else 'at least', short=f'{word} ={n}' if exact else f'{word} {n}+') for n in range(first, last + 1)]


def _most(label, short):
    """The value `max` as the last key of the line `at least`: a line of its own would cost one of the 12 lines of the panel."""
    return [dict(value='max', label=label, part='at least', short=short)]


def _colours():
    return [dict(value=value, label=label) for value, label in COLOURS]


def _pick(pick, *choices, part=None):
    """The CHOICES [(value, label)] of one group of keys (PICK) of a row of the kind `picks`. PART: the word in front of a line of their own."""
    return [dict(value=value, label=label, pick=pick, **({'part': part} if part else {})) for value, label in choices]


def _seconds(ms):
    return f'{ms / 1000:g} s'


# The ONE table. `id`: the option of spin.sh, or the field of `session/start`. `flag`: the option of spin.sh that a field stands for. `where`: `wave` (a rule of a wave: a flag), `session` (a
# field of a session start) or `service` (the service decides it, or does not take it). `no_word`: values of an `enemy` row that are no word about an enemy. `does`: what it does, in plain words
# for the owner. `why`: for a row of the panel what is good to know; for each other row why the panel does not have it, and then `comes` (a key of COMES) says what brings it. A class A row has `title` and `choices` (the team list is made at each call:
# `teams`), a class A rule of a wave also `group`, `kind` (`one`: one value of the choices or not set; `set`: one or more values, joined with `join` in the order of the list) and its words for
# `rules.line`: `short` of each choice (kind `one`) or of the row (kind `set`), and `word` for a value that another call set and that is no choice. Choices of one `part` stand in one line of keys.
# `room` (work order 173): only an app that says this word at `options?...` and at the session start has this row (it has the lines for it and knows its kind). `forms` (work orders 171 and 177): {word: what is otherwise in
# this row for an app that says it}. `gone` (work order 177): an app that says this word does NOT have the row, because another row says the same; a call in the form of before is taken from it all the same (`check`).
# `kind` `picks` (work order 177, only with the room `long_list`): groups of keys, `picks`, one marked choice of each. Its value is these choices in the order of the groups, joined with `join`: `T,2,w`. The FIRST group is the
# head of the row: without a mark there the row counts nothing. Each other group has `begin` (this value gets the mark together with the first mark of the head, and one value is always marked then) or `free` (it can stay
# without a mark), and never both. Each choice names its group (`pick`), all choices of one group stand together in the order of the groups, and all values of a row are distinct: else the app takes the list for none (Options.kt).
# `say`: the words of the row for `rules.line`, with the label of the marked choice in the place of each group. In a row of the kind `number` (work order 179): the words with the number, and those with the mark behind it.
# `equal` (work order 179): the sign between the colours of a set in `rules.line`. `two`: a set that needs two colours or more, with the words of the refusal.
# `kind` `number`: ONE number from `least` to `most`; its value is
# `before` and the number, and then the marked `choices`, joined with `join` in the order of the list. `begin`: the number that the row shows before the user has set one. The app has the keys for less and more.
# `batch` (work orders 168 and 170): the choices of a set that are no colour: they say in which batches (or how strictly) the colours count, each with its own words in front of the colours. At most one of them, never alone
# (`alone`: the words of the refusal). `place` (work order 170): a rule without a row that a call of before can still set has the `kind` and the `short` (or the `word`) of a row, and its text stands at the place of that row.
# An option that a KEY of another row says (rules.KEYS: `--first-wave-no` is `1st only` of `Never clear`) can have a row of its own for an app with the room (work order 177): such an app does not have the key.
TABLE = (
    # ---- the rules of a wave: rules.FLAGS ------------------------------------------------------------------------------------------
    dict(id='--first-combos', cls=A, where='wave', title='Combos, first batch', group='enemy', no_word=('max',), kind='one', word='first',
         choices=_steps(4, 10, 'first') + _most('try most', 'first try most') + _steps(3, 10, 'first', exact=True),   # (8 keys in a line: `10+` for the icon `>=10` of the owner's battle of 2026-12-26 took the key of `3+`, work order 168)
         does='The first batch makes at least N combos, or exactly N (enemy text: \u56fa\u5b9a N \u9023\u64ca\u76fe).',
         why='`try most` has no floor and is one short search: on 85 of 131 recorded boards it made fewer first-batch combos than `at least 5`. For many combos take a number. It goes with no rule '
             'for the whole move'),
    dict(id='--first-attr-combos', cls=A, where='wave', title='Non-Heart combos, 1st batch', group='enemy', kind='one', word='non-Heart',
         choices=[dict(value=f'{n}+', label=f'{n}+', short=f'first {n}+ non-Heart') for n in range(4, 8)] + [dict(value=f'{n}', label=f'={n}', short=f'first ={n} non-Heart') for n in range(4, 8)],
         does='The first batch makes at least N (`N+`) or exactly N (`=N`) combos that are not Heart (enemy text: \u9996\u6d88 N \u5c6c).',
         why='A Heart combo can clear too: it is not counted. All five colours count together, it is not one colour'),
    dict(id='--total-combos', cls=A, where='wave', title='Combos, whole move', group='enemy', no_word=('max',), kind='one', word='total', choices=_steps(5, 10, 'total') + _most('most', 'total most'),
         does='All batches of the move together make at least N combos.', why='Runes that fall in from above are not counted: 30 runes make at most 10 combos, and more only with `Clears in twos`. `most`: as many as the search finds'),
    dict(id='--first-wave-have', cls=A, where='wave', title='Must clear, 1st batch', group='enemy', kind='set', join=',', short='must', choices=_colours(),
         does='The first batch clears a group of EACH marked colour (enemy text: \u4e09\u5c6c\u76fe, \u4e94\u5c6c\u76fe).', why='The five-colour shield: mark the five colours without Heart'),
    dict(id='--keep', cls=A, where='wave', title='Never clear', group='enemy', kind='set', join=',', short='keep', choices=_colours() + [dict(value='first', label='1st only')], batch=dict(first='never 1st'),
         alone="Mark the colours too: '1st only' says only in which batch.", forms=dict(turned_runes=dict(choices=_colours(), batch={})),
         does='NO batch of the move clears a rune of a marked colour, so these runes stay on the board. The row below is for a colour that only the first batch must not clear.',
         why='New runes fall in at random and can still clear a marked rune. The PC takes a path with a small risk, and the status line says the rest: `\u706b stays 93%`. It counts with each type equally often: '
             'a team with a \u5929\u964d of its own changes that. More marked colours leave fewer combos, and the first batch is often small (3 or 4 combos): when it counts, set `Combos, first batch` too. With all six marked no rune can clear: the PC then says that there is no path. Under the green grid '
             'only the first batch clears. An app without the row `First runes turn` has the key `1st only` in this row in the place of the row below'),
    dict(id='--first-wave-no', cls=A, where='wave', room='turned_runes', title='Not in 1st batch', group='enemy', kind='set', join=',', short='never 1st', place='--keep', choices=_colours(),
         does='The first batch clears NO rune of a marked colour. A later batch can clear it (enemy text: \u9023\u64ca\u96f6\u5316).',
         why='It goes together with `Never clear` for another colour. When the two rows hold all six, no rune can clear, and the PC says so at once. More marked colours leave fewer combos of the first batch. An app '
             'without the row `First runes turn` does not have this row: there the key `1st only` says it for each marked colour of `Never clear`'),
    dict(id='--clear-all', cls=A, where='wave', title='Clear a colour', group='enemy', no_word=('most',), kind='set', join=',', short='every', choices=_colours() + [dict(value='most', label='most')],
         batch=dict(most='most'), alone="Mark the colours too: 'most' says only how many runes of them.",
         does='The first batch clears EVERY rune of a marked colour that is on the board (enemy text: \u9996\u6d88\u5168 X \u76fe). With `most` it is a wish and no rule: the path clears as many runes of the marked '
              'colours as it can in the whole move, and still makes good combos.',
         why='With one or two runes of the colour on the board there is no path that clears them all. `most` is never a reason for `No path`, and the status line says how many clear: `\u6c34\u706b 14/16`. A few more '
             'of these runes can cost a combo'),
    dict(id='--2-match', cls=A, where='wave', title='Clears in twos (2\u6d88)', group='team', kind='set', join=',', short='2\u6d88',
         choices=_colours() + [dict(value='first', label='1st only'), dict(value='later', label='not 1st')], batch=dict(first='2\u6d88 1st', later='2\u6d88 later'),
         alone="Mark the colours too: '1st only' and 'not 1st' say only in which batch.",
         forms=dict(twos_stay=dict(choices=_colours() + [dict(value='first', label='1st only'), dict(value='turn', label='1 turn')], alone="Mark the colours too: '1st only' and '1 turn' say only when.")),
         does='A line of TWO runes of a marked colour is a combo: in every batch, or with `1st only` in the first batch only. It counts for the whole battle, also after `Next wave` (a team skill). With `1 turn` '
              'it counts for one played move and then goes away by itself (the skill of a card); a 2\u6d88 of the battle that you had before comes back then. It is what your team can do, not what the enemy wants.',
         why='Mark it only when the team can do it: the path counts on these combos. No live wave has proven it yet: Auto holds, and you look at the path and tap Go. A new enemy does not put it in doubt. '
             'It goes away when the battle ends, and at Start. The PC does not always see a move that you play by hand: then mark this row as it was before the card. It goes with every other rule but the L shapes. '
             'Under the green grid it counts in the first batch, the only one that clears there. A colour under the no-entry sign cannot clear in twos: the PC then says so. An app without the key '
             '`1 turn` has `not 1st` in its place, and there 2\u6d88 goes at Next wave'),
    dict(id='--convert', cls=A, where='wave', room='turned_runes', title='First runes turn (\u8f49\u5316)', group='team', kind='number', before='start:', least=1, most=30, begin=5, join=',', short='\u8f49\u5316',
         choices=[dict(value='turn', label='1 turn')],
         does='The first N runes that the finger touches turn into the type of the start rune (\u8f49\u5316), before the first batch. The start rune does not count, and a rune that is touched two times counts two times. The PC '
              'picks the start rune and the path for the board after them. It counts for the whole battle, also after `Next wave` (a team skill). With `1 turn` it counts for one played move and then goes away by itself '
              '(the skill of a card); a \u8f49\u5316 of the battle that you had before comes back then.',
         why='It is off until you mark it. A tap on the number marks it or takes the mark away. The keys `\u2212` and `+` change the number (1 to 30) and mark it. A number without a mark counts nothing. Mark it only when a card '
             'or the team does it: without it the runes do not turn, and the move is another one. No live wave has proven it yet: Auto holds, and you look at the path and tap Go. It goes with every other rule but the L '
             'shapes. It goes away when the battle ends, and at Start. The PC does not always see a move that you play by hand: then set this row as it was before the card, the '
             'number of your team or no mark. When your app does not have this row, it is an older one'),
    dict(id='--shield-rule', cls=A, where='wave', title='Shielded runes', group='enemy', kind='one', word='shield:',
         choices=[dict(value='clear_all', label='all in 1st', short='shield: all in 1st'),   # (issue #138, L5: `clear all` did not say in which batch)
                  *(dict(value='keep_one' if n == 1 else f'keep:{n}', label=f'keep {n}+', short=f'shield: keep {n}+') for n in range(1, 7)),
                  dict(value='clear_none', label='clear none', short='shield: clear none')],
         does='What the path does with the shielded runes (\u52a0\u8b77): all of them clear in the first batch, none clears in the whole move, or at least N are still there after the move.',
         why='The enemy text says which. It is never set by itself, and it is never carried to the next wave. Keep 7, 8 or 9 has no key: the line has room for 8 keys, and nobody typed it'),
    dict(id='--l-groups', cls=A, where='wave', gone='long_list', title='L shapes alone, 1st batch', group='enemy', kind='one', word='L', choices=[dict(value=str(n), label=str(n), part='at least', short=f'L x{n}') for n in (1, 2, 3)],
         does='The first batch makes at least N groups that are each exactly an L of five runes (enemy text: L \u5b57\u9650\u76fe).',
         why='It goes alone: beside any other rule about the enemy or the team its keys are grey (clear the others first). Only `Green grid` and `Move time` can stand beside it. It needs a board without marks, '
             'also without shielded runes. `Move time` 2.5 s or more finds it about as often as no limit. When the PC finds none, try 2.5 s. 2 s finds it less often, 1.5 s much less often', comes='row'),
    dict(id='--shape-groups', cls=A, where='wave', room='long_list', title='Shape alone, 1st batch', group='enemy', kind='picks', join=',', word='shape', say='{shape} x{number} {type}',
         picks=[dict(id='shape'), dict(id='number', begin='1'), dict(id='type', free=True)],
         choices=[*_pick('shape', *((s, s) for s in 'LT+')), *_pick('number', *((n, n) for n in '123')), *_pick('type', *COLOURS, part='rune type')],
         does='The first batch makes at least N groups that are each exactly this shape of five runes: L, T or + (enemy text: L\u5b57\u9650\u76fe, T\u5b57\u9650\u76fe, \u5341\u5b57\u9650\u76fe), in any direction. With a rune type each of them has this type (\u6c34T\u5b57\u9650\u76fe).',
         why='One shape at a time. Without a rune type each group can have another one, and Heart comes last: only when the other types do not make the shapes. It goes alone: beside any other rule about the enemy or the team its '
             'keys are grey (clear the others first). Only `Green grid` and `Move time` can stand beside it. It needs a board without marks, also without shielded runes. One or two groups are found with each `Move time` '
             'from 1.5 s. Three need a longer path: with 2.5 s they are found nearly always, with 2 s three + on 3 of 5 boards, with 1.5 s three T on about half of the boards and three + on 1 of 7. All three shapes '
             'are proven on the phone, T and + with one group. An app without this row has the row `L shapes alone, 1st batch` in its place'),
    dict(id='--overlay', cls=A, where='wave', title='Green grid \u7d50\u754c\u5730\u578b', group='enemy', kind='one', word='overlay', choices=[dict(value='grid', label='only 1st batch clears', short='grid')],
         does='Only the first batch clears: the path is made for the most combos of the first batch, and a number for the whole move counts for the first batch (enemy text: \u7d50\u754c\u5730\u578b).',
         why='The PC sees the green grid on the picture by itself and does the same without this rule. Set it when the enemy text names the grid and the PC does not see it. It goes with every other rule'),
    dict(id='--move-time-ms', cls=A, where='wave', title='Move time, at most', group='path', kind='one', word='time', choices=[dict(value=str(ms), label=_seconds(ms), short=f'time {_seconds(ms)}') for ms in MOVE_TIMES],
         does='The path fits into this time. For an enemy that cuts the move time.', why='The PC keeps 0.15 s spare, and after the move it also looks if the finger was faster than this time. 1.5 s gives '
         'a path of 32 steps at most, 5 s one of 120. More than 5 s is never a choice: the game would cut such a path in the middle'),
    # ---- the shields of the game that count runes, groups or combos (work order 179, issue #183): only for an app whose panel scrolls, below the rows of before
    dict(id='--first-runes', cls=A, where='wave', room='long_list', title='Runes, 1st batch', group='enemy', kind='number', before='', least=3, most=30, begin=13, join=',', short='first',
         say=('first ={} runes', 'first {}+ runes'), choices=[dict(value='more', label='or more')],
         does='The first batch clears exactly N runes, or at least N with `or more` (enemy text: \u9996\u6d88 N \u7c92\u6578\u76fe).',
         why='The shield wants the exact number: 30 runes for 23 gave 7 counters. A tap on the number marks it, and `\u2212` and `+` change it (3 to 30). It goes without a number of combos in the first batch: the runes decide '
             'how many can be there. 13 to 23 runes were found on each of 60 recorded boards, 25 on 55. Auto holds until one live move has proven it: look at the path and tap Go'),
    dict(id='--first-wave-have-enhanced', cls=A, where='wave', room='long_list', title='Enhanced runes, 1st batch', group='enemy', kind='set', join=',', short='enhanced', choices=_colours(),
         does='The first batch clears an ENHANCED rune (its sign shines) of EACH marked colour (enemy text: \u5149\u6697, \u4e09\u539f\u5c6c, \u4e94\u5c6c\u5f37\u5316\u76fe).',
         why='The PC reads the enhanced runes on the picture. With no enhanced rune of a marked colour it says so. It does not go beside `First runes turn`: nobody has seen what a turned rune does there. Auto holds until '
             'one live move has proven it: look at the path and tap Go'),
    dict(id='--type-runes', cls=A, where='wave', room='long_list', title='Many runes of one colour', group='enemy', kind='picks', join=',', word='runes', say='{type} >= {number}',
         picks=[dict(id='type'), dict(id='number', begin='6')],
         choices=[*_pick('type', *COLOURS), *_pick('number', *((n, n) for n in ('5', '6', '9', '10', '12')), part='at least'), *_pick('number', *((n, n) for n in ('15', '20', '25', '30')), part='or')],
         does='At least N runes of the marked colour clear in the whole move, in all groups together (enemy text: \u2265N \u7c92 X \u7b26\u77f3\u76fe).',
         why='A path with all of them in the first batch comes first, because that batch is certain. When the board has too few of these runes the PC says so at once. Auto holds until one live move has proven it: look at the '
             'path and tap Go'),
    dict(id='--equal-groups', cls=A, where='wave', room='long_list', title='Equal groups, 1st batch', group='enemy', kind='set', join=',', short='equal', equal='=', two="Mark two colours or more for 'Equal groups'.",
         choices=_colours(), does='The first batch has the same number of groups of each marked colour, one at least (enemy text: \u9023\u64ca\u76f8\u7b49\u76fe, for example \u6c34\u706b).',
         why='Mark two colours or more. Other colours can clear too, as many as they like. Auto holds until one live move has proven it: look at the path and tap Go'),
    dict(id='--most-combos', cls=A, where='wave', room='long_list', title='Combos, at most', group='enemy', kind='number', before='', least=1, most=20, begin=4, join=',', short='combos', say=('combos <= {}',), choices=[],
         does='The whole move makes N combos at most (enemy text: \u2264N \u9023\u64ca\u76fe).',
         why='New runes fall in and can make combos too. So the path has fewer combos than the shield allows, and the status line says how sure the number is: `<= 4 holds 97%`. For more combos set a number in `Combos, '
             'whole move` too: then the risk is larger. Combos that a skill of the team adds are not known to the PC. Auto holds until one live move has proven it: look at the path and tap Go'),
    dict(id='--prefer', cls=B, where='wave', group='enemy', no_word=True, kind='set', join=',', short='most', place='--clear-all', does='The path clears as many runes of a named colour as it can, and still makes good combos.',
         why='It has no row of its own: the key `most` of the row `Clear a colour` says it', comes='row'),
    dict(id='--2-match-when', cls=B, where='wave', group='team', does='In which batches two runes are enough: in every batch (`all`), in the first one only (`first`), or in every one but the first (`later`).',
         why='It has no row of its own: the last two keys of the row `Clears in twos` say it', comes='row'),
    dict(id='--max-moves', cls=B, where='wave', group='path', kind='one', word='path', place='--move-time-ms', does='The path has N steps at most.',   # (`group`: a call of before can still set it, and it stays a rule about the path only)
         why='It had a line until 2026-12-26: `Clears in twos` has it now, and `Move time` makes the path shorter too', comes='line'),
    dict(id='--stop-rows', cls=B, where='wave', does='A touch on a rune of these rows ends the move (rows that the enemy shot): the path can end there and never goes through.',
         why='The PC does not know the look of a shot rune, and the panel has no free line', comes='#24'),
    dict(id='--combo-policy', cls=B, where='wave', does='`auto`: the PC tries for more combos by itself until its search time ends. `off`: one plain search.',
         why='`auto` is always on when you ask for no number of combos (`spin.sh` typed it by itself). For a short search there is the box Fast', comes='later'),
    dict(id='--beam', cls=C, where='wave', does='How many boards the search keeps at each step.', why='A setting of the search, not of the path. It switches the wider searches of the PC off', comes='never'),
    dict(id='--max-path', cls=C, where='wave', does='How long a path of the one fixed search can be.', why='As `--beam`. For a short path take `Move time`', comes='never'),
    dict(id='--start', cls=C, where='wave', does='The path starts on this cell.', why='The PC reads the GO mark on the picture by itself', comes='#129'),
    dict(id='--end', cls=C, where='wave', does='The path ends on this cell.', why='The PC reads the END mark on the picture by itself', comes='#129'),
    dict(id='--stop-cell', cls=C, where='wave', does='A touch on one of these cells ends the move: the path can end there and never goes through.', why='Cells of one board: true for one move only', comes='#144'),
    dict(id='--no-end-cell', cls=C, where='wave', does='The path does not end on one of these cells.', why='Cells of one board. The key Re-plan uses it by itself', comes='never'),
    dict(id='--enhanced-cell', cls=C, where='wave', does='These cells hold an enhanced rune that the PC did not see.', why='Cells of one board: true for one move only', comes='#144'),
    dict(id='--dissolve-later', cls=C, where='wave', does='The shocked rune (\u96fb\u64ca) on this cell clears in the second batch or later.', why='A cell of one board, and no live wave has proven it', comes='#144'),
    dict(id='--shock-bases', cls=C, where='wave', does='The colours under the shocked runes, when the PC cannot see them.', why='True for one board only: the order of its shocked runes', comes='#144'),
    dict(id='--squares', cls=C, where='wave', does='The first batch has one group that is exactly a square of 3 by 3 or 4 by 4 runes.', why='No live wave has proven it', comes='#48'),
    dict(id='--colour-runes', cls=C, where='wave', does='The first batch clears as many runes of one colour as it can, up to N.', why='No live wave has proven it', comes='#48'),
    # ---- the fields of a session start (server.FIELDS), with the options of spin.sh that they stand for (rules.SESSION) -------------------------
    dict(id='team', flag='--team', cls=A, where='session', title='Team', none='No profile', does='The team: its longest path and its own rules.',   # only the IDs that the service accepts (team_profile.for_tools); the label is the ID: a profile holds names of cards
         why='It is chosen before Start, not for a wave. Today you type its ID on the settings screen. The PC takes only a team whose skill texts were read in full on the phone: another one is refused at Start, and '
             'the text says what is missing', comes='OP-3'),
    dict(id='speed', cls=A, where='session', title='Search', choices=[dict(value='fast', label='Fast'), dict(value='full', label='Full')],   # no check depends on the speed
         does='Fast: 2 s of search, and the full search only when no path was found. Full: 8 s, for more combos.', why='It is chosen before Start. Today: the box Fast on the settings screen', comes='OP-3'),
    dict(id='hp_floor', cls=A, where='session', title='Auto stops below', choices=[dict(value=n, label=f'{n} %') for n in HP_FLOORS], default=HP_FLOORS[0],   # it can only stop more
         does='Auto stops when the HP of the team is below this part.', why='It is chosen before Start. Today it is always 35 %', comes='OP-3'),
    dict(id='arena', flag='--arena', cls=B, where='session', does='Says that this is a battle of the arena.', why='The PC sees the arena on the picture by itself', comes='later'),
    dict(id='defender', flag='--defender', cls=B, where='session', does='The name of the arena enemy whose text you read.',
         why='You say it after you read the enemy, with the key Enemy read. That key has no names yet: it says only that you read the text', comes='OP-3'),
    dict(id='use_team_ignores', flag='--use-team-ignores', cls=B, where='session', does='Plays a board with a shape shield as an ordinary board, when the team is proven to ignore the shape.',
         why='It takes a stop of the PC away: the owner decides that first', comes='OP-3'),
    dict(id='stage', cls=B, where='session', does='A text for the log.', why='Nothing reads it. Today you can type it on the settings screen', comes='later'),
    dict(id='mode', cls=C, where='session', does='Preview (a Go for each move) or auto.', why='The keys Plan and Auto say it', comes='never'),
    dict(id='flags', cls=C, where='session', does='Rules that count from Start on.', why='Each wave starts with no rule, so that no rule is forgotten in another battle', comes='never'),
    dict(id='enemy_read', cls=C, where='session', does='The PC asks about the enemy icon, or it does not.', why='It is the box Enemy read on the settings screen', comes='never'),   # work order 159
    dict(id='twos_stay', cls=C, where='session', does='The app knows 2\u6d88 for the battle and for one turn (`1 turn`).', why='The app says it by itself. One without the key `1 turn` does not: there 2\u6d88 counts for one wave', comes='never'),   # work order 171
    dict(id='turned_runes', cls=C, where='session', does='The app has the room for the row `First runes turn` and knows how long it counts.', why='The app says it by itself', comes='never'),   # work order 173
    dict(id='long_list', cls=C, where='session', does='The app has a panel that scrolls (40 lines of keys) and knows a row with groups of keys, as `Shape alone`.', why='The app says it by itself', comes='never'),   # work order 177
    # ---- what the service decides itself (rules.ALWAYS) or does not take (rules.NOT_HERE) ---------------------------------------------
    dict(id='--dry', cls=C, where='service', does='Plans and does not touch.', why='The box NO TOUCH on the settings screen does it', comes='never'),
    dict(id='--no-final', cls=C, where='service', does='Takes no picture after the move.', why='The app always looks at the board after a move', comes='never'),
    dict(id='--team-incomplete-ok', cls=C, where='service', does='Takes a team whose text was not read in full.', why='A decision at the PC', comes='never'),
    dict(id='--sticky', cls=C, where='service', does='The enemy text says sticky positions: the path keeps out of the glowing cells.', why='Proven with `spin.sh` on 2026-12-28. The app finds such runes in another way, and nobody has played a path of that way', comes='#3'),
    dict(id='--one-touch', cls=C, where='service', does='The path enters no cell two times (enemy text: \u9ecf\u8150\u4e4b\u8ecc, the second touch of a rune ends the move).', why='No row in the panel yet, and no live wave has proven it', comes='#170'),
    dict(id='--shocked-series', cls=C, where='service', does='Reads the shocked runes from 4 to 8 pictures.', why='It names files of the PC', comes='never'),
)
# The pairs of class A rules that cannot go together, as the list says them. `same_value`: the two sets cannot share a value; `both`: the two options cannot both be set. The app makes the keys
# that would break a pair grey. The solver refuses each of these pairs on each board (ABORT=keep-conflict, first-wave-have-conflict, first-wave-no-conflict, mech-combined); `session/rules` refuses it at once,
# with the words of `phone`, and so does a wave step (work order 166: `Enemy read` of the app adds the rule of the enemy icon to the rules of the wave). `session/start` and the flags of one plan are as before.
_L_ALONE = 'L shapes go alone: clear the other rules first.'   # work order 158: phone/mech-mode.js solves them with a path cap only (and counts lines of three: no 2\u6d88, work order 168). rules.WITH_MECHANIC and spin.sh let --shield-rule through too, and the solver then refuses it
_SHAPE_ALONE = 'A shape goes alone: clear the other rules first.'   # work order 177: the same for the row with the shapes L, T and +
_ONE_BATCH = "Take '1st only' or 'not 1st', not both."   # work order 168: the list cannot say it (its pairs are pairs of rows), so the panel lets the user mark the two, and `session/rules` refuses
NOT_TOGETHER = (
    dict(ids=['--first-wave-have', '--keep'], rule='same_value', phone="One colour cannot be 'must clear' and 'never' in the first batch."),
    dict(ids=['--clear-all', '--keep'], rule='same_value', phone="One colour cannot be in 'Clear a colour' and in 'Never clear'."),
    dict(ids=['--first-wave-have', '--first-wave-no'], rule='same_value', phone="One colour cannot be in 'Must clear, 1st batch' and in 'Not in 1st batch'."),   # work order 177
    dict(ids=['--clear-all', '--first-wave-no'], rule='same_value', phone="One colour cannot be in 'Clear a colour' and in 'Not in 1st batch'."),
    dict(ids=['--keep', '--first-wave-no'], rule='same_value', phone="One colour cannot be in 'Never clear' and in 'Not in 1st batch': the first is enough."),
    *(dict(ids=[shape, name], rule='both', phone=words) for shape, words in (('--l-groups', _L_ALONE), ('--shape-groups', _SHAPE_ALONE))
      for name in ('--first-combos', '--first-attr-combos', '--total-combos', '--first-wave-have', '--keep', '--first-wave-no', '--clear-all', '--2-match', '--convert', '--shield-rule')),
    # Work order 179: the shields that count. (Each other pair goes together. Two pairs hang on the numbers: `apart`.)
    *(dict(ids=['--first-runes', name], rule='both', phone="'Runes, 1st batch' goes without a number of combos in that batch.") for name in ('--first-combos', '--first-attr-combos')),   # spin.sh and rules.check_flags refuse it too
    dict(ids=['--first-wave-have-enhanced', '--convert'], rule='both', phone="'Enhanced runes' goes without 'First runes turn'."),   # ABORT=convert-combined
    *(dict(ids=[one, two], rule='same_value', phone=f"One colour cannot be in '{name}' and in '{row}'.") for one, name in (('--first-wave-have-enhanced', 'Enhanced runes'), ('--equal-groups', 'Equal groups'))
      for two, row in (('--keep', 'Never clear'), ('--first-wave-no', 'Not in 1st batch'))),
    dict(ids=['--type-runes', '--keep'], rule='same_value', phone="One colour cannot be in 'Many runes' and in 'Never clear'."),
    *(dict(ids=['--shape-groups', name], rule='both', phone=_SHAPE_ALONE) for name in ('--first-runes', '--first-wave-have-enhanced', '--type-runes', '--equal-groups', '--most-combos')),
)
ONE_PLACE = ['--keep', '--first-wave-no']   # work order 177: the one pair whose two demands hold together for one colour (what never clears does not clear in the first batch). Only the panel has one place for a colour, so only `session/rules` refuses it
# Work order 158: a value that does not go with another option at all (the solver refuses each board: ABORT=total-combos-unsupported). The list cannot say it: the app knows `same_value` and
# `both` only, and any other rule of a pair ends each of its starts. `same_value` on the two combo rows would forbid `first 5+` beside `total 5+`, and `both` would forbid `first 5+` beside
# `total 8+`, which the solver plays. So the panel lets the user mark such a set, and `session/rules` refuses it, with the words of `phone`.
ALONE = (dict(ids=['--first-combos', '--total-combos'], value='max', phone="'Try most' goes without a rule for 'Combos, whole move'."),
         dict(ids=['--first-combos', '--most-combos'], value='max', phone="'Try most' goes without 'Combos, at most'."),   # work order 179
         dict(ids=['--total-combos', '--most-combos'], value='max', phone="'Combos, whole move: most' goes without 'Combos, at most'."))
_ROWS = {name: row for row in TABLE for name in (row['id'], row.get('flag')) if name}
_NAMES = rules._LETTER   # rules.TYPES takes the words too


class NotTaken(Exception):
    """A set of rules that `session/rules` does not take. OPTION: the flag at fault (the first one), or None."""
    def __init__(self, option, text):
        super().__init__(text)
        self.option, self.text = option, text


def row(name):
    """The row of an option of spin.sh or of a field of a session start, or None."""
    return _ROWS.get(name) if isinstance(name, str) else None


def cls(name):
    """The class (A, B or C) of an option of spin.sh or of a field of a session start, or None: nobody classed it."""
    return (row(name) or {}).get('cls')


def wave_rows(twos_stay=False, turned_runes=False, long_list=False):
    """The rows of the panel for an app that says these words. TWOS_STAY (work order 171): it knows 2\u6d88 for the battle and for one turn; else the row of 2\u6d88 is the one of before. TURNED_RUNES (work order 173): it has
    the room for more lines and knows the kind `number`; else the list has the 12 lines of before. LONG_LIST (work order 177): its panel scrolls, and it knows the kind `picks`. (`room`, `gone` and `forms` of the table say
    what a word brings and what it takes away.)"""
    said = [word for word, yes in (('twos_stay', twos_stay), ('turned_runes', turned_runes), ('long_list', long_list)) if yes]
    rows = [r for r in TABLE if r['cls'] == A and r['where'] == 'wave' and r.get('room') in (None, *said) and r.get('gone') not in said]
    return [dict(r, **{k: v for word in said for k, v in r.get('forms', {}).get(word, {}).items()}) for r in rows]


def own_rows(**knows):
    """The options of rules.KEYS that have a row of their own in the panel of an app that says KNOWS (`wave_rows`), and the row of the shapes and the one of the number of runes, when it has them: work orders 177 and 179.
    The FORM of a rule depends on them (rules.form)."""
    return tuple(r['id'] for r in wave_rows(**knows) if r['id'] in (*rules.KEYS, rules.SHAPES, rules.RUNES))


def shown(flags, **knows):
    """The rules FLAGS of a wave as the panel of an app that says KNOWS can mark them (`rules_now.flags`): each one in the form of its rows (rules.form). A colour that never clears stands in that row alone, as the panel
    has it (ONE_PLACE)."""
    out, (never, first) = rules.form(flags, own_rows(**knows)), ONE_PLACE
    if first in own_rows(**knows) and never in out and first in out:
        rest = [c for c in _members(out[first]) if c not in _members(out[never])]
        out = {name: ','.join(rest) if name == first else value for name, value in out.items() if name != first or rest}
    return out


def title(name, app=None):
    """The title of the row NAME, or None. APP (the words of an app, as in `wave_rows`): None too for a row that this app does not have. Its panel does not show it, so the title says nothing to him."""
    r = row(name) or {}
    return None if app is not None and ('room' in r or 'gone' in r) and name not in [mine['id'] for mine in wave_rows(**app)] else r.get('title')


def teams():
    """The IDs of the team profiles that a session start accepts (core.Bridge.start asks team_profile.for_tools in the same way)."""
    out = []
    for name in team_profile.ids():
        try:
            team_profile.for_tools(name, False)
        except (ValueError, OSError):
            continue
        out.append(name)
    return out


def listing(speed='full', team_ids=None, **knows):
    """`options` of `GET /v1/options`: the class A part of the table, with its version (a hash of the rest: it changes when a title, a choice or a rule changes). SPEED: the search of a session
    that names none. TEAM_IDS: the team list (tests); else the profiles that the service accepts now. KNOWS: the words of an app that asks `options?twos_stay&turned_runes` (`wave_rows`)."""
    session = []
    for r in TABLE:
        if r['cls'] != A or r['where'] != 'session':
            continue
        if r['id'] == 'team':
            choices, default = [dict(value=None, label=r['none'])] + [dict(value=name, label=name) for name in (teams() if team_ids is None else team_ids)], None
        else:
            choices, default = [dict(c) for c in r['choices']], r.get('default', speed)
        session.append(dict(id=r['id'], title=r['title'], choices=choices, default=default))
    wave = [dict({k: r[k] for k in ('id', 'title', 'group', 'kind', 'before', 'least', 'most', 'begin', 'join', 'short', 'picks') if k in r}, choices=[dict(c) for c in r['choices']]) for r in wave_rows(**knows)]
    mine = {r['id'] for r in wave}   # (a pair with a row that this app does not have is not for it: its list, and the version of it, are those of before)
    out = dict(session=session, wave=wave, not_together=[dict(pair, ids=list(pair['ids'])) for pair in NOT_TOGETHER if mine >= set(pair['ids'])], presets=[])
    return dict(version=sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()[:12], **out)


_members = rules.members   # the colours of a set value as letters, as they were written (rules.TYPES: letters or words)


def valid(flags):
    """FLAGS of `session/rules` have the form of a request: an object of short names and short texts. Else a ValueError (status 400). What the names and the texts say is judged by `check`."""
    if not isinstance(flags, dict):
        raise ValueError('flags: an object of flag names and texts')
    for name, value in flags.items():
        if len(name) > 40:
            raise ValueError('flags: a name of at most 40 characters')
        if not isinstance(value, str) or len(value) > 80:
            raise ValueError(f'flags: the value of {name[:40]} is a text of at most 80 characters')


def number(r, value):
    """(the number, the other marked choices) of VALUE in a row R of the kind `number`: `start:5,turn` is (5, ['turn']). None: no value of this row (another number, or a choice that it does not have, comes twice or
    stands in another order)."""
    said, *others = value.split(r['join'])
    digits = said.removeprefix(r['before'])
    good = said == r['before'] + digits and re.fullmatch(r'[1-9][0-9]?', digits, re.A) and r['least'] <= int(digits) <= r['most'] and others == [c['value'] for c in r['choices'] if c['value'] in others]
    return (int(digits), others) if good else None


def picked(r, value):
    """The choices that VALUE names in a row R of the kind `picks`, or None: it is no value of this row. One choice of each group, in the order of the groups; only a `free` group can be missing. (The rule of the app:
    `picked` in Options.kt. It is not trusted: the service judges each value again.)"""
    said = [next((c for c in r['choices'] if c['value'] == one), None) for one in value.split(r['join'])]
    if None in said:
        return None
    named = [c['pick'] for c in said]
    return said if named == [p['id'] for p in r['picks'] if p['id'] in named or not p.get('free')] else None


def check(flags, **knows):
    """FLAGS of `session/rules` as the service takes them, or NotTaken: only class A rules of a wave, each value a choice of its row (a set: one or more choices, each one time, in the order of
    the list), no pair of NOT_TOGETHER, no pair of ALONE, and nothing that rules.check_flags refuses. A ValueError is a request that is not valid (status 400). KNOWS: as in `listing`. (Work order 177: a rule that a key
    of another row says for each app of before is taken in that form too, also from an app that has a row of its own for it.)"""
    valid(flags)
    mine, own = {r['id']: r for r in wave_rows(**knows)}, own_rows(**knows)
    for name, value in flags.items():
        before = any(rules.KEYS.get(option) == (name, rules.twos(value)[1]) for option in own) or knows.get((row(name) or {}).get('gone'))   # the form of a call of before
        r = row(name) if before else mine.get(name)
        if r is None:
            r = row(name) or {}
            raise NotTaken(name, f'{name} is no rule of a wave that the app can choose' + (' (this app does not have its row)' if 'room' in r else f' (class {r["cls"]}: {r["why"]})' if r else ''))
        allowed = [c['value'] for c in r['choices']]
        if (r['kind'] == 'one' and value not in allowed) or (r['kind'] == 'number' and number(r, value) is None) or (r['kind'] == 'picks' and picked(r, value) is None):
            raise NotTaken(name, f'the value of {name} is no choice of the list')
        if r['kind'] == 'set' and value.split(r['join']) != [v for v in allowed if v in value.split(r['join'])]:
            raise NotTaken(name, f'the value of {name} is not one or more choices of the list, each one time, in the order of the list')
        if 'two' in r and r['join'] not in value:   # work order 179: the list cannot say it, so the panel lets the user mark one
            raise NotTaken(name, f'{name}={value}: one colour cannot go together (two): {r["two"]}')
        when = [v for v in value.split(r['join']) if v in r['batch']] if 'batch' in r else []
        if len(when) > 1:
            raise NotTaken(name, f'{name}={value}: two kinds of batch cannot go together (batch): {_ONE_BATCH}')
        if 'batch' in r and not any(v in _NAMES.values() for v in value.split(r['join'])):
            raise NotTaken(name, f'{name}={value}: a kind of batch without a colour cannot go together (batch): {r["alone"]}')
    broken = apart(flags, panel=True, **knows)
    if broken:
        raise broken
    try:
        return rules.check_flags(flags)
    except ValueError as error:
        named = re.search(r'--[a-z0-9-]+', str(error))
        raise NotTaken(named[0] if named else None, str(error)) from error


def apart(flags, panel=False, **knows):
    """The NotTaken of the first pair of FLAGS that cannot go together (NOT_TOGETHER, ALONE), with the words for the phone; None when each two can. An option of a call of before that is a key of a row of this app
    (KNOWS: as in `wave_rows`) counts as this row (`place`, work order 170): `--first-wave-no=w` beside `--first-wave-have=w` is refused as before. For an app with a row of its own for the option the key counts as
    that row (work order 177), and the words name it. PANEL: the set comes from the panel, which has one place for a colour (ONE_PLACE)."""
    rows, mine = {}, {r['id'] for r in wave_rows(**knows)}
    for name, value in rules.form(flags, own_rows(**knows)).items():
        rows.setdefault(name if name in mine else (row(name) or {}).get('place', name), set()).update(_members(value))
    for pair in NOT_TOGETHER:
        one, two = (rows.get(name) for name in pair['ids'])
        if one is not None and two is not None and (pair['rule'] == 'both' or one & two) and (panel or pair['ids'] != ONE_PLACE):
            return NotTaken(pair['ids'][0], f'{pair["ids"][0]} and {pair["ids"][1]} cannot go together ({pair["rule"]}): {pair["phone"]}')
    for pair in ALONE:
        if flags.get(pair['ids'][0]) == pair['value'] and pair['ids'][1] in flags:
            return NotTaken(pair['ids'][0], f'{pair["ids"][0]}={pair["value"]} and {pair["ids"][1]} cannot go together (alone): {pair["phone"]}')
    # Work order 179: `Combos, at most` below a number that another row asks for. The solver proves it by counting on each board (ABORT=most-combos-count); here it is refused at once, as a pair of the list
    if '--most-combos' in flags:
        most = int(flags['--most-combos'])
        for name in ('--first-combos', '--first-attr-combos', '--total-combos'):
            if int(re.match(r'\d*', flags.get(name, ''))[0] or 0) > most:
                return NotTaken('--most-combos', f'{name}={flags[name]} and --most-combos={most} cannot go together (number): At most {most} combo{"" if most == 1 else "s"}, and \'{row(name)["title"]}\' asks for more.')
    return None


def in_order(flags):
    """FLAGS of a typed command as the list writes them: the members of a set as letters, each one time, in the order of the list. Nothing else changes: `check` judges the result."""
    out = {}
    for name, value in flags.items():
        r = row(name) or {}
        order = [c['value'] for c in r.get('choices', ())] if r.get('kind') == 'set' else []
        out[name] = r['join'].join(v for v in order if v in _members(value)) if order and set(_members(value)) <= set(order) else value
    return out


def signs(letters):
    """The signs of the colours LETTERS, in the order of the list, without a space: `fw` is \u6c34\u706b."""
    return ''.join(label for letter, label in COLOURS if letter in letters)


def _set_text(value):
    """The colours of a set: all six, the five colours of a shield, else the sign of each one, without a space."""
    have = set(_members(value))
    names = [label for letter, label in COLOURS if letter in have]
    if len(names) == 6:
        return 'all 6'
    return '5 colours' if have == set(FIVE) else ''.join(names) or value[:12]


def _said(flags):
    """FLAGS without `--combo-policy=auto`: it is no rule. spin.sh added it to each command that pins no search, and the service adds it in the same way when the flags do not have it."""
    return {name: value for name, value in flags.items() if (name, value) != ('--combo-policy', 'auto')}


def parts(flags):
    """The rules FLAGS ({name: text}) as short texts, in the order of the list. A flag that the list does not offer (another call set it) is counted in the last text: it is never left out. One with a `place`
    (`--prefer`, work order 170) has its own words at the place of that row. It is one text for each app, whatever form its rows have: `never 1st: \u706b` for the key and for the row."""
    out, named = [], []
    for r in (r for a in TABLE if a['cls'] == A and a['where'] == 'wave' and 'place' not in a for r in (a, *(b for b in TABLE if b.get('place') == a['id']))):
        value = flags.get(r['id'])
        if value is None:
            continue
        named.append(r['id'])
        if r['kind'] == 'number' and 'say' in r:   # work order 179: its words with the number, and those with the mark behind it
            digits, *marked = rules.form({r['id']: value}, (r['id'],))[r['id']].split(r['join'])
            out.append(r['say'][len(marked[:1])].format(digits[:2]))
        elif r['kind'] == 'number':
            said, turn = rules.one_turn(value)
            out.append(f'{r["short"]} {said.removeprefix(r["before"])[:12]}' + ' (1 turn)' * turn)
        elif r['kind'] == 'picks' and picked(r, value):
            labels = {c['pick']: c['label'] for c in picked(r, value)}
            out.append(r['say'].format(**{p['id']: labels.get(p['id'], '') for p in r['picks']}).strip())
        elif 'equal' in r:   # work order 179: `\u6c34=\u706b`
            out.append(r['equal'].join(label for letter, label in COLOURS if letter in _members(value)) or value[:12])
        elif r['kind'] == 'set':
            colours, when = rules.twos(value) if 'batch' in r else (value, 'all')
            out.append(f'{r["batch"][when] if when != "all" else r["short"]}: {_set_text(colours)}' + ' (1 turn)' * rules.one_turn(value)[1])
        else:
            out.append(next((c['short'] for c in r.get('choices', ()) if c['value'] == value), f'{r["word"]} {value[:12]}'))
    others = sum(name not in named for name in _said(flags))
    return out + ([f'other: {others}'] if others else [])


def _room(text):
    """The room of TEXT in the status line, in letters: a Chinese sign is as wide as two (review 169, L1: three rows of colours pushed the end of the status out of the two lines of the bar)."""
    return len(text) + sum(ord(c) > 0x2e80 for c in text)


def line(flags, twos_stay=False, turned_runes=False, long_list=False):
    """`rules.line`: the rules of a wave for the status line of the app; `plain` for no rule. At most LINE letters of room (a sign counts as two). More rules than fit: the first ones and `+N` for the rest.

    The shield rule is never one of the rest: a wrong one hurts the most, and the owner must read it at each plan. It stands before the `+N`. TWOS_STAY (an app that knows how long 2\u6d88 counts, work order 171):
    2\u6d88 neither (ALWAYS), because the path counts on its combos and `+N` could hide it (issue #151); each other rule gives way first. When the two alone need more room, the line is longer: 54 letters at most,
    with ` +N` behind it. Then the END of the text behind the line gives way on the bar (Presenter.kt), and the caution of a first live use and the combos are still whole there while Go can touch. An app from
    before that order cuts a line at LINE characters, so it gets the line of before. TURNED_RUNES (an app with the row, work order 173): \u8f49\u5316 neither, for the same reason: 73 letters at most with all three. LONG_LIST says nothing more here: a shape goes alone, so its words are never cut."""
    texts = parts(flags)
    if not texts:
        return PLAIN
    knows = {'--2-match': twos_stay, '--convert': turned_runes}
    named = [parts({name: flags[name]})[0] for name in ALWAYS if name in flags and knows.get(name, True)]
    for kept in range(len(texts), -1, -1):
        shown = texts[:kept] + [t for t in named if t not in texts[:kept]]
        text, rest = JOIN.join(shown), len(texts) - len(shown)
        if shown and (_room(f'{text}{JOIN}+{rest}' if rest else text) <= LINE):
            return f'{text}{JOIN}+{rest}' if rest else text
        if shown and not kept:
            return f'{text} +{rest}' if rest else text
        if kept <= 1 and not named:
            return (f'{text}{JOIN}+{rest}' if rest else text)[:LINE]


def enemy(flags):
    """True when FLAGS hold a rule about the enemy: every flag but a rule of the group `path` or `team` and a value of `no_word`. A plain wave and a wave with only such rules have nothing to
    check after a doubt. Beside any other rule they change nothing: the wave is to check because of that rule."""
    def no_word(r, value):
        words = r.get('no_word', ())
        return words is True or value in words or ('batch' in r and rules.twos(value)[1] in words)
    return any(r.get('group') not in ('path', 'team') and not no_word(r, value) for r, value in ((row(name) or {}, value) for name, value in _said(flags).items()))


# ---- the page for the owner (work order 158) ----------------------------------------------------------------------------------------
def keys(r):
    """The lines of keys of the class A rule R as the panel of the app draws them, [(part or None, [labels])]: a new line where `part` changes (Options.kt, `Entry.lines`). A number has the keys for less and for more
    beside it (NumberRow.kt), and it is itself a key."""
    if r['kind'] == 'number':
        return [(None, ['\u2212', str(r['begin']), '+', *(c['label'] for c in r['choices'])])]
    out = []
    for c in r['choices']:
        if not out or out[-1][0] != c.get('part'):
            out.append((c.get('part'), []))
        out[-1][1].append(c['label'])
    return out


def used(sets):
    """{option: how many commands of SETS have it}. SETS: [[number of commands, [their options]]] (golden/typed-options.json)."""
    out = Counter()
    for number, options in sets:
        out.update({name: number for name in {o.partition('=')[0] for o in options}})
    return out


def counts(sets):
    """How many commands of SETS the app can make: `typed` as they were typed; `read` without the options of READ (the PC reads them on the picture by itself, and no recorded path changed);
    `search` without --beam and --max-path too (another search then: not always the same path)."""
    made = lambda leave: sum(number for number, options in sets if panel(options, leave) is not None)   # noqa: E731
    return dict(all=sum(number for number, _ in sets), typed=made(()), read=made(READ), search=made((*READ, '--beam', '--max-path')))


def page():
    """The text of OPTIONS-TABLE.md: every option of the table, what it does, if the Rules panel has it, and for each other one why not and what brings it, with the number of recorded commands
    that have it. Made from TABLE and golden/typed-options.json only, so that a test can make it again without the recordings."""
    kept = json.loads(TYPED.read_text(encoding='utf-8'))
    times, made, shown = used(kept['sets']), counts(kept['sets']), wave_rows(twos_stay=True, turned_runes=True, long_list=True)
    lines = [(r['title'] if n == 0 else '', part or '', labels) for r in shown for n, (part, labels) in enumerate(keys(r))]
    wide = [max(len(line[i]) for line in lines) + 2 for i in (0, 1)]
    typed = lambda r: times[r.get('flag', r['id'])] if r['where'] != 'session' or 'flag' in r else None   # noqa: E731
    cell = lambda text: text.replace('|', '\\|')   # noqa: E731

    def one(r):
        inside, name = r in shown, f'`{r["id"]}`' + (f' (`{r["flag"]}`)' if 'flag' in r else '')
        note = f'{r["why"]}.' + ('' if inside else ' **' + COMES[r['comes']][:1].upper() + COMES[r['comes']][1:] + '**')
        return f'| {name} | {cell(r["does"])} | {"**yes**: " + r["title"] if inside else "no"} | {cell(note)} | {"-" if typed(r) is None else typed(r)} |'
    others = sorted((r for r in TABLE if r['id'] not in [s['id'] for s in shown]), key=lambda r: -(typed(r) or 0))   # the most typed one first; else the order of the table
    return '\n'.join([
        '# The options of the PC tools, and where they are in the app', '',
        'This page is made from the one table in `options.py`. Do not change it by hand: `python bridge/options.py --page` writes it, and a test compares it with the table (`test_options.py`).', '',
        '**In short**', '',
        f'- The PC tools and the PC service have {len(TABLE)} options. The Rules panel of the app has {len(shown)} of them, in {len(lines)} lines of keys. The panel scrolls and has room for 40 lines.',
        f'- {made["all"]} commands were typed with the PC tools until {kept["counted"]}. The app can make {made["typed"]} of them as they were typed. It can make {made["read"]} when the PC reads the arena '
        'and the GO and END marks on the picture by itself, as it does today.',
        f'- With the wider searches of the PC in the place of `--beam` and `--max-path` it is {made["search"]}. The path is then not always the same one.',
        f'- The largest gap is `--use-team-ignores`: {times["--use-team-ignores"]} commands. {times["--defender"]} of them also name the enemy of the arena.', '',
        '## The panel, as the app draws it', '', '```', *(''.join((title.ljust(wide[0]), part.ljust(wide[1]), ' | '.join(labels))).rstrip() for title, part, labels in lines), '```', '',
        'Each row has one value or none. In the seven rows with the colours each colour is its own switch. A colour stands in one of the rows `Never clear` and `Not in 1st batch`, not in both. `1st only` in the row '
        '`Clears in twos` says in which batch the marked colours count, `1 turn` says how long 2\u6d88 counts (the two can go together), and `most` in the row `Clear a colour` makes a wish of the rule. None of these '
        'keys goes without a colour. A mark counts only after the key Use.', '',
        'The rows `First runes turn`, `Runes, 1st batch` and `Combos, at most` have a number and no keyboard. A tap on the number marks the row, or takes the mark away. `\u2212` and `+` change the number and mark the row. '
        'The number stays there when the row has no mark, and then it counts nothing.', '',
        'The row `Shape alone` has three groups of keys: the shape, the number and the rune type. Mark the shape first: the other keys are grey before that. The number begins with 1. The rune type can stay without a mark: '
        'then each type counts, and Heart comes last. A second tap on the shape takes the whole row away. The row `Many runes of one colour` has two such groups: the colour first, and the number begins with 6.', '',
        'The last five rows are for the shields that count runes, groups or combos (work order 179). They go together with each other and with nearly every other row. `Equal groups` needs two colours or more.', '',
        'The signs: ' + ', '.join(f'{sign} {word.capitalize()}' for (_, sign), word in zip(COLOURS, _NAMES)) + '.', '',
        '## Every option', '',
        'The last column says how many of the recorded commands have the option. A `-` is a setting that the tools have in no command.', '',
        '| Option | What it does | In the panel | Good to know, or why not and what brings it | Typed |', '|---|---|---|---|---|', *map(one, (*shown, *others)), ''])


# ---- the recorded commands (the table "before" of work order 154; the counts of the page of work order 158) -----------------------------
def offered(name, value):
    """True when the option NAME with VALUE of a typed command is a choice of the app: a class A rule with a value of its choices (a set in any order), the team of the list."""
    r = row(name)
    if r is None or r['cls'] != A:
        return False
    if r['id'] == 'team':
        return value in teams()
    if r['where'] != 'wave':
        return False
    value = rules.form({name: value}, (name,))[name]   # (work order 179: `--first-runes=20+` is `20,more` there)
    if r['kind'] in ('number', 'picks'):
        return (number if r['kind'] == 'number' else picked)(r, value) is not None
    allowed = [c['value'] for c in r['choices']]
    return value in allowed if r['kind'] == 'one' else bool(value) and set(_members(value)) <= set(allowed)


def covered(option):
    """True when a typed command needs nothing for OPTION (`--name=value`) that the app does not offer: a choice (`offered`), an option that the service decides itself (rules.ALWAYS), or one
    that says what the tools do without it (DEFAULTS)."""
    name, _, value = option.partition('=')
    if name in ('--2-match-when', '--prefer'):   # keys of the rows `Clears in twos` and `Clear a colour` (`panel` puts them into the values of these rows)
        return bool(re.fullmatch(rules.FLAGS[name], value))
    return option in DEFAULTS or name in rules.ALWAYS or offered(name, value)


def panel(options, leave=()):
    """(the fields of the session start, the rules of the wave) with which the app makes the typed command OPTIONS: the team, and the set that `session/rules` takes (`check`). None: the command
    has an option that the app does not offer, or a set that the service refuses. The options with a name of LEAVE are left out."""
    rest = [o for o in options if o.partition('=')[0] not in leave and o not in DEFAULTS]
    if not all(map(covered, rest)):
        return None
    fields, _ = fields_of(rest)
    try:
        newest = dict(turned_runes=True, long_list=True)   # (not `twos_stay`: the key `not 1st` of an app of before counts too)
        flags = check(in_order(rules.form(rules.check_flags(fields.pop('flags')), own_rows(**newest))), **newest)
    except (NotTaken, ValueError):
        return None
    return fields, flags


def commands(root):
    """[(folder, name, [options])] of every recorded spin.sh command: the lines `NAME | guarded spin OPTIONS | NAME.log` of the actions.log files under ROOT (phone/screenshots). Not the run
    folders of the service itself (a folder with bridge.jsonl; the folders `bridge` and `emulator`): the service wrote these lines, nobody typed them."""
    import replay_session
    out = []
    for log in sorted(Path(root).rglob('actions.log')):
        folder = log.parent.relative_to(root)
        if not log.is_file() or folder.parts[:1] in (('bridge',), ('emulator',)) or (log.parent / 'bridge.jsonl').is_file():
            continue
        try:
            text = log.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        for raw in text.splitlines():
            fields = [p.strip() for p in raw.split(' | ')]
            typed = re.fullmatch(r'guarded spin(?: (?!exit\b)(.*))?', fields[2]) if len(fields) >= 3 else None
            if typed:
                out.append((folder.as_posix(), fields[1], replay_session.tokens(typed[1] or '')))
    return out


def recorded(found):
    """The table of the recorded commands FOUND (`commands`): how many the app can make, and what the others have."""
    sets, folders = [[1, options] for _, _, options in found], {f for f, _, _ in found}
    made = counts(sets)
    lines = [f'{len(found)} recorded spin.sh commands in {len(folders)} actions.log files of {len({f.split("/")[0] for f in folders})} top folders',
             f'the app can make them as they were typed: {made["typed"]}',
             f'the same when {", ".join(READ)} are left out (the PC reads them on the picture by itself): {made["read"]}',
             f'the same when --beam and --max-path are left out too (another search: not always the same path): {made["search"]}']
    rest, typed = Counter(), Counter()
    for _, _, options in found:
        typed.update(o.partition('=')[0] for o in options if o.partition('=')[0] in LEFT_OUT)
        missing = sorted({o if cls(o.partition('=')[0]) == A else o.partition('=')[0] for o in options if o.partition('=')[0] not in (*READ, '--beam', '--max-path') and not covered(o)})
        if missing:
            rest[' '.join(missing)] += 1
    lines.append('typed: ' + ', '.join(f'{name} {n}' for name, n in typed.most_common()) + f'; commands with one of them: {sum(any(o.partition("=")[0] in LEFT_OUT for o in options) for _, _, options in found)}')
    lines.append(f'what the other {sum(rest.values())} commands have that the app does not offer:')
    return '\n'.join(lines + [f'  {n:4d}  {what}' for what, n in rest.most_common()])


def keep_typed(found, day):
    """golden/typed-options.json from the recorded commands FOUND: the options of each command, without its folder and its name, the same ones counted together. DAY: until when."""
    sets = Counter(tuple(sorted(options)) for _, _, options in found)
    rows = ',\n'.join('  ' + json.dumps([n, list(options)], ensure_ascii=False) for options, n in sorted(sets.items(), key=lambda s: (-s[1], s[0])))
    head = 'The options of the recorded spin.sh commands (lines `NAME | guarded spin OPTIONS | NAME.log` of the actions.log files; nobody typed the lines of the service itself). Made by `python bridge/options.py --recorded --keep`.'
    TYPED.write_text(f'{{"about": {json.dumps(head)},\n "counted": "{day}",\n "sets": [\n{rows}]}}\n', encoding='utf-8', newline='\n')


def fields_of(options):
    """(fields of a session start, options that the service does not take) of the typed OPTIONS of spin.sh."""
    fields, flags, left = {}, {}, []
    for option in options:
        name, _, value = option.partition('=')
        if name in rules.FLAGS:
            flags[name] = value
        elif name in ('--team', '--defender'):
            fields[name[2:]] = value
        elif name in ('--arena', '--use-team-ignores'):
            fields[name[2:].replace('-', '_')] = True
        elif name not in rules.ALWAYS:
            left.append(option)
    return dict(fields, flags=flags), left


def answer_of(service, app, raw, fields, later=None):
    """What the service says to the planning frame RAW in a new session with FIELDS; with LATER, the set of rules that `session/rules` brings after the start. In the arena the read step comes
    first, with the typed defender or `unlisted`; GO and END marks: five captures of the same picture. dict(code): `plan` with the path, the combos and `got`, every option that the solver
    got; else the code of the refusal."""
    import shutil
    import replay_client
    marks = iter(range(2, 99))
    refused = lambda answer, front='': dict(code=front + answer['refused']['code'], text=answer['refused']['text'][:200])   # noqa: E731
    try:
        app.start(**fields)
        if later is not None:
            answer = app.rules(later)
            if 'refused' in answer:
                return refused(answer, 'rules:')
        if replay_client.arena(raw):
            answer = app.read(replay_client.another(raw, next(marks)), fields.get('defender', 'unlisted'))
            if 'refused' in answer:
                return refused(answer, 'read:')
        answer = app.plan(replay_client.another(raw, next(marks)))
        if 'need' in answer:
            answer = app.plan(*[replay_client.another(raw, next(marks)) for _ in range(answer['need']['frames'])])
    except ValueError as error:   # a status that is not 200 (a session start that the service refuses, a fault)
        return dict(code='status_' + str(error)[:3], text=str(error)[:200])
    shutil.rmtree(service.bridge.session.folder, ignore_errors=True)   # a frame has 1.9 MB
    service.bridge.session.folder.mkdir()
    if 'refused' in answer:
        return refused(answer)
    if 'plan' not in answer:
        return dict(code='need', text=str(answer.get('need')))
    return dict(code='plan', path=answer['path'], first=answer['first_batch']['combos'], combos=answer['combos'], moves=answer['moves'], line=answer['rules_now']['line'],
                got={r['rule']: r['value'] for r in answer['rules']})


def _frame(path):
    """The raw bytes of a recorded planning frame."""
    import replay_client
    raw = path.read_bytes()
    return replay_client.seam.decode(raw)[0] if raw.startswith(b'\x89PNG') else raw


def _verdict(one, two):
    if one['code'] == two['code'] == 'plan':
        return 'same path' if one['path'] == two['path'] else 'other path'
    return 'same refusal' if one['code'] == two['code'] else 'other answer'


def _show(a):
    return f'{a["first"]}/{a["combos"]} combos, {a["moves"]} moves' if a['code'] == 'plan' else a['code']


def by_rules(service, app, todo, after_each=lambda rows: None):
    """Work order 158: each recorded command of TODO ([(folder, name, options, path of its planning frame)]; `panel` makes each of them) is planned two times on its planning frame: with the
    typed options by `session/start` (the way of before), and with the set of the panel by `session/rules` after a plain start. `solver`: both ways gave the solver the same options."""
    rows = []
    for folder, name, options, path in todo:
        raw, (typed, _), (fields, flags) = _frame(path), fields_of(options), panel(options, READ)
        flags = rules.form(flags)   # (work order 177: this session says no word, so its list is the first one of before)
        row_ = dict(name=f'{folder}/{name}', typed=sorted(options), flags=flags, start=answer_of(service, app, raw, typed), rules=answer_of(service, app, raw, fields, flags))
        row_.update(verdict=_verdict(row_['start'], row_['rules']), solver=row_['start'].get('got') == row_['rules'].get('got'))
        rows.append(row_)
        after_each(rows)
        print(f'{row_["name"]} | {" ".join(f"{k}={v}" for k, v in flags.items())} | session/start: {_show(row_["start"])} | session/rules: {_show(row_["rules"])} | {row_["verdict"]}'
              + ('' if row_['solver'] else ' | OTHER OPTIONS OF THE SOLVER'), flush=True)
    return rows


def by_rules_table(rows):
    """The table of the rows of `by_rules`: by the names of the rules, how often the two ways gave the same answer."""
    groups = {}
    for r in rows:
        groups.setdefault(' '.join(r['flags']), []).append(r)
    verdicts = lambda mine: ', '.join(f'{v} {n}' for v, n in Counter(r['verdict'] for r in mine).most_common())   # noqa: E731
    return '\n'.join([f'{len(rows)} recorded commands that the panel can make, on their planning frames: {verdicts(rows)}; the solver got the same options: {sum(r["solver"] for r in rows)}',
                      *(f'  {len(mine):4d}  {key}: {verdicts(mine)}' for key, mine in sorted(groups.items(), key=lambda g: -len(g[1])))])


def left_out(service, app, todo, after_each=lambda rows: None):
    """For each recorded command of TODO ([(folder, name, options, path of its planning frame)]) with an option of LEFT_OUT: the plan of the service for the planning frame with the typed options,
    and the plan without the options of LEFT_OUT (`answer_of`: a new session for each). Returns the rows."""
    rows = []
    for folder, name, options, path in todo:
        raw, (fields, left) = _frame(path), fields_of(options)
        row_ = dict(name=f'{folder}/{name}', typed=sorted(o for o in options if o.partition('=')[0] in LEFT_OUT), not_taken=left)
        without = dict({k: v for k, v in fields.items() if k != 'arena'}, flags={k: v for k, v in fields['flags'].items() if k not in LEFT_OUT})
        row_['with'], row_['without'] = answer_of(service, app, raw, fields), answer_of(service, app, raw, without)
        row_['verdict'] = _verdict(row_['with'], row_['without'])
        rows.append(row_)
        after_each(rows)
        print(f'{row_["name"]} | {" ".join(row_["typed"])} | with: {_show(row_["with"])} | without: {_show(row_["without"])} | {row_["verdict"]}', flush=True)
    return rows


def left_out_table(rows):
    """The table of the rows of `left_out`: by the options that were left out, how often the plan is the same, and how the combos differ where it is not."""
    out = [f'{len(rows)} recorded commands with an option of {", ".join(LEFT_OUT)} and their planning frame']
    groups = {}
    for r in rows:
        groups.setdefault(' '.join(sorted({o.partition('=')[0] for o in r['typed']})), []).append(r)
    for key, mine in sorted(groups.items(), key=lambda g: -len(g[1])):
        verdicts = Counter(r['verdict'] for r in mine)
        out.append(f'  {key}: {len(mine)}: ' + ', '.join(f'{v} {n}' for v, n in verdicts.most_common()))
        other = [r for r in mine if r['verdict'] == 'other path']
        if other:
            total = Counter((r['without']['combos'] > r['with']['combos']) - (r['without']['combos'] < r['with']['combos']) for r in other)
            first = Counter((r['without']['first'] > r['with']['first']) - (r['without']['first'] < r['with']['first']) for r in other)
            moves = sorted(r['without']['moves'] - r['with']['moves'] for r in other)
            out.append(f'      other path, without the options: combos of the whole move more {total[1]}, equal {total[0]}, fewer {total[-1]}; of the first batch more {first[1]}, equal {first[0]}, fewer {first[-1]}; '
                       f'moves of the path: median {moves[len(moves) // 2]:+d}, {moves[0]:+d} to {moves[-1]:+d}')
        answers = Counter(f'{r["with"]["code"]} -> {r["without"]["code"]}' for r in mine if r['verdict'] in ('other answer', 'same refusal'))
        if answers:
            out.append('      no plan on one side or on both (with -> without): ' + ', '.join(f'{k} {n}' for k, n in answers.most_common()))
    return '\n'.join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('--page', action='store_true')
    p.add_argument('--recorded', action='store_true')
    p.add_argument('--keep', action='store_true')
    p.add_argument('--by-rules', action='store_true')
    p.add_argument('--having', action='append', metavar='TEXT', help='with --by-rules: only the commands with an option that begins with TEXT, for example --having=--first-combos=max (can be given again)')
    p.add_argument('--left-out', action='store_true')
    p.add_argument('--left-out-table', type=Path, nargs='+', metavar='FILE')
    p.add_argument('--part', metavar='I/N')
    p.add_argument('--only', metavar='TEXT')
    p.add_argument('--states', type=int, default=None, help='the work of one search (default: replay_session.WORK_STATES)')
    p.add_argument('--scans', type=Path, metavar='FILE', help='keep the text readings of the frames for the next run (the read step of the arena)')
    p.add_argument('--json', type=Path)
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if a.page:
        PAGE.write_text(page(), encoding='utf-8', newline='\n')
        print(f'{PAGE.name}: written')
        return 0
    if a.left_out_table:
        print(left_out_table([row_ for file in a.left_out_table for row_ in json.loads(file.read_text(encoding='utf-8'))]))
        return 0
    import replay_session
    replay_session.use_main_folder_data()
    root = replay_session.data_root()
    found = commands(root)
    if a.recorded:
        print(recorded(found))
        if a.json:
            a.json.write_text(json.dumps(found, ensure_ascii=False), encoding='utf-8')
        if a.keep:
            import datetime
            keep_typed(found, datetime.date.today().isoformat())
            print(f'{TYPED.name}: written. Now make the page again (--page)')
        return 0
    if a.left_out or a.by_rules:
        import os
        import tempfile
        import auto_stops
        import clock as clocks
        import replay_client
        if os.environ.get('TOS_REVIEW'):   # a builder worktree has no saved answers of the user
            import known_states
            known_states.REVIEW = Path(os.environ['TOS_REVIEW'])
        wanted = (lambda options: any(o.partition('=')[0] in LEFT_OUT for o in options)) if a.left_out else (   # noqa: E731
            lambda options: any(o.startswith(text) for o in options for text in a.having or ['--']) and (panel(options, READ) or (None, None))[1])
        todo = [(folder, name, options, root / folder / f'{name}.ref.raw') for folder, name, options in found if wanted(options)]
        todo = [t for t in todo if t[3].is_file() and (not a.only or a.only in f'{t[0]}/{t[1]}')]
        todo = todo[int(a.part.split('/')[0])::int(a.part.split('/')[1])] if a.part else todo
        save = auto_stops.remember(a.scans) if a.scans else lambda: None

        def keep(rows):
            save()
            if a.json:
                a.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
        speeds = dict(full=(('--search-ms=0', f'--search-states={a.states or replay_session.WORK_STATES}'), None))
        run, table = (left_out, left_out_table) if a.left_out else (by_rules, by_rules_table)
        with tempfile.TemporaryDirectory(prefix='bridge-options-') as runs, replay_client.Service(Path(runs), clock=clocks.Hand(), speeds=speeds) as service:
            rows = run(service, service.app(), todo, keep)
        print(table(rows))
        return 0
    p.print_help()
    return 0


if __name__ == '__main__':
    sys.exit(main())
