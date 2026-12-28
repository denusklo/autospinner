"""Work order 130: every refusal, every stop of auto-wave and every wish for another capture has a short text for the phone. No service, no recording, no device: the codes come from the source of the
service and of the tools that run inside it (each `raise` of them goes through core.named, as in the running service)."""
import ast
import inspect
import itertools
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402  (the import path of the tools)
import core  # noqa: E402
import first_live  # noqa: E402
import phone_texts  # noqa: E402
import turn  # noqa: E402
import wave_look  # noqa: E402

TABLES = dict(PHONE=core.PHONE, LATER=phone_texts.LATER, ICONS=phone_texts.ICONS, TOOLS=phone_texts.TOOLS, STOPS=phone_texts.STOPS, AGAIN={code: text for code, (_, _, text) in wave_look.AGAIN.items()})
CORE = ast.parse(Path(core.__file__).read_text(encoding='utf-8'))
# A `raise` whose code is made of a part that the source does not show: file, start of the text -> every end that it can have (read in the tool).
OPEN = {('spin_one.py', 'typed_'): ('start_differs_from_the_mark', 'end_differs_from_the_mark')}


def known(code):
    return any(code in table for table in TABLES.values())


def called(node):
    return node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, 'attr', '')


def starts(node):
    """[(text, whole)] of the texts that an expression can start with; WHOLE is false when more follows that the source does not show."""
    if isinstance(node, ast.Constant):
        return [(node.value, True)] if isinstance(node.value, str) else []
    if isinstance(node, ast.JoinedStr):
        first = node.values[0] if node.values else ast.Constant('')
        return [(first.value, len(node.values) == 1)] if isinstance(first, ast.Constant) else []
    if isinstance(node, ast.IfExp):
        return starts(node.body) + starts(node.orelse)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = starts(node.left)
        right = starts(node.right) or [('', False)]
        return [(a + (b if whole else ''), whole and end) for (a, whole), (b, end) in itertools.product(left, right)]
    if isinstance(node, ast.BinOp):   # 'text %s' % value
        return [(text.partition('%')[0], False) for text, _ in starts(node.left)]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'format':
        return [(text.partition('{')[0], False) for text, _ in starts(node.func.value)]
    return []


def tools():
    """The files of the tools that a running service has loaded."""
    folders = (seam.SCRIPTS, seam.ROOT / 'phone' / 'tools')
    return sorted({Path(m.__file__).resolve() for m in list(sys.modules.values()) if getattr(m, '__file__', None) and Path(m.__file__).resolve().parent in folders and not Path(m.__file__).name.startswith('test_')})


class Service(unittest.TestCase):
    OF_A_TOOL = {'owner_cell_mark'}   # work order 161: the tool gives this code (`owner_cells` of spin_one.run); its text is in LATER, because the frozen interface names it there

    def codes(self, name):
        """The first argument of every call of NAME(...) in core.py."""
        return {node.args[0].value for node in ast.walk(CORE) if isinstance(node, ast.Call) and called(node) == name and node.args and isinstance(node.args[0], ast.Constant)}

    def test_every_refusal_of_the_service(self):
        codes = self.codes('Refusal') | {code for _, code, _ in core.TEXTS} | {'gate_refused'}
        self.assertGreaterEqual(len(codes), 30)
        self.assertEqual({c for c in codes if c not in core.PHONE and c not in phone_texts.LATER}, set())
        self.assertEqual(set(phone_texts.LATER) - self.codes('Refusal') - self.codes('Why'), self.OF_A_TOOL, 'a text that no refusal has')   # work order 138: core.PHONE is the copy of the app and does not grow; a later refusal has its text in LATER
        self.assertEqual(len(core.PHONE), 40, 'core.PHONE changed: Words.TABLE of the app must change with it (bridge/README.md)')
        # every other way to make a Refusal names its code by a variable: only `named` does
        dynamic = [ast.unparse(node.args[0]) for node in ast.walk(CORE) if isinstance(node, ast.Call) and called(node) == 'Refusal' and node.args and not isinstance(node.args[0], ast.Constant)]
        self.assertEqual(set(dynamic), {'code', "m[1] if m else 'gate_refused'"})

    def test_every_stop_of_auto_wave(self):
        """Why('code', ...), the rows (wrong, 'code', text) of the two lists of reasons, and what _enemy_code returns. A plain text as a stop is not possible: _auto reads its code."""
        rows = set()
        for node in ast.walk(CORE):
            if isinstance(node, ast.GeneratorExp) and isinstance(node.elt, ast.Call) and called(node.elt) == 'Why':
                rows |= {part.value for row in node.generators[0].iter.elts for part in row.elts[1:2] if isinstance(part, ast.Constant)}
        found, = [node for node in ast.walk(CORE) if isinstance(node, ast.FunctionDef) and node.name == '_enemy_code']
        enemy = {part.value for node in ast.walk(found) if isinstance(node, ast.Return) for part in ast.walk(node.value) if isinstance(part, ast.Constant) and isinstance(part.value, str) and '_' in part.value}
        self.assertTrue({'board_unsettled', 'time_wrong', 'battle_over', 'hard_hit'} <= rows, rows)
        self.assertTrue({'wave_changed', 'no_damage', 'bar_unreadable'} <= enemy, enemy)
        stops = self.codes('Why') | rows | enemy
        self.assertEqual({c for c in stops if not known(c)}, set())
        self.assertEqual(set(phone_texts.STOPS) - stops, set(), 'a text that no stop has')
        for node in ast.walk(CORE):   # every value of `stop` and `need_step` is a Why, None, or another one of them
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Attribute) and t.attr in ('stop', 'need_step') for t in node.targets):
                self.assertRegex(ast.unparse(node.value), r"^(None|Why\(.*\)|s\.stop or (Why\(.*\)|stop))$")
        self.assertIsInstance(phone_texts.Why('fault', 'x'), str)
        self.assertEqual(phone_texts.Why('fault', 'x').code, 'fault')

    def test_every_wish_for_another_capture(self):
        """The codes that wave_look.again can return, the one of a board that moves, the one of a live frame that was too old when its checks ended, and the one of a green grid that the picture does
        not show, or under which a plain rune is flagged (work order 166: core.Bridge._look_again and _grid_go), and the one of a spark beside a locked rune (issue #185)."""
        source = ast.parse(Path(wave_look.__file__).read_text(encoding='utf-8'))
        again, = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name == 'again']
        codes = {node.value.value for node in ast.walk(again) if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant)} - {None}
        self.assertEqual(codes | {'board_moves', 'too_old', 'grid_hidden', 'grid_doubt', 'lock_sparkle'}, set(wave_look.AGAIN))


class Tools(unittest.TestCase):
    def test_every_reason_of_the_tools(self):
        """The service sends the name in front of a reason as its code (core.named). A new reason of a tool without a text for the phone fails here."""
        names, missing, dynamic = set(), {}, set()
        files = tools()
        self.assertTrue({'spin_one.py', 'drag.py', 'turn.py', 'special_cells.py', 'marks.py', 'defender_list.py', 'team_profile.py'} <= {p.name for p in files})
        for path in files:
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if not (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and node.exc.args):
                    continue
                for text, whole in starts(node.exc.args[0]):
                    if not whole and re.fullmatch(r'(?:plan_handoff:)?[a-z_]+', text) and not text.endswith(':'):
                        dynamic.add((path.name, text))
                        texts = [text + end for end in OPEN.get((path.name, text), ('',))]
                    else:
                        texts = [text + ('' if whole else 'x')]
                    for full in texts:
                        code = core.named(full).code
                        names.add(code)
                        if not known(code):
                            missing.setdefault(code, set()).add(f'{path.name}:{node.lineno}')
        self.assertEqual(missing, {})
        self.assertEqual(dynamic, set(OPEN))
        self.assertGreater(len(names), 90)

    def test_the_names_that_no_raise_shows(self):
        """Reasons that come from another function as a text: the stop of the defender list, a refused prompt, an answer of the user that is not there, the reasons of the cell reader and the solver."""
        for text, code in (('plan_handoff:defender_list:sticky: the route of this defender is hand', 'defender_list'), ('selection_prompt: the game waits', 'selection_prompt'),
                           ('selection_prompt_maybe: the game may wait', 'selection_prompt_maybe'), ('iced_answer_missing:0,0: x', 'answer_missing'), ('ABORT=unknown-or-special 1,1', 'unknown_rune'),
                           ('owner_cell_board:3,1 the route enters a rune that the owner set as not to be touched', 'owner_cell_board'), ('owner_cell_mark:3,1 frozen: the readers see a mark', 'owner_cell_mark'),
                           ('solver_refused:[TOS] ABORT=first-combos first=1', 'no_plan'), ('ABORT=puzzle_outline', 'shape_outline'), ('GuardRefusal: Capture age 3.2 s exceeds 3.0 s. No touch.', 'capture_too_old'),
                           ('Rune state frozen at 1,1', 'gate_refused')):
            self.assertEqual(core.named(text).code, code)
            self.assertTrue(code in core.PHONE or code in phone_texts.LATER or code in phone_texts.TOOLS, code)


class Texts(unittest.TestCase):
    def test_the_texts_are_for_the_phone(self):
        for name, table in TABLES.items():
            for code, text in table.items():
                with self.subTest((name, code)):
                    self.assertLessEqual(len(text), 90)
                    self.assertRegex(text, r'^[A-Z].*[.?]$')
                    self.assertNotRegex(text, r'\.py|\.sh|--|RUN|HAND\b|[_{}`\n]')   # no command, no option and no name of the PC
        for code in ('a_new_reason', 'gate_refused'):
            self.assertLessEqual(len(core.phone_text(code, [(1, 1)])), 90)

    def test_the_texts_after_a_bar_that_is_still_full(self):
        """Review 138 round 2 (R2-M1): the stop of auto-wave and the line of a preview plan name both readings (no damage, a NEW enemy) and the key Next wave. The line has no code (it is a
        warning), so it is in no table: the rules of the short texts are held here. `core.PHONE` has no text for this case."""
        stop, line = phone_texts.STOPS['no_damage'], phone_texts.STILL_FULL
        for text in (stop, line):
            self.assertLessEqual(len(text), 90)
            self.assertRegex(text, r'^[A-Z].*[.?]$')
            self.assertNotRegex(text, r'\.py|\.sh|--|RUN|HAND\b|[_{}`\n]')
            self.assertIn('still full', text)
            self.assertIn('NEW enemy', text)
            self.assertIn('tap Next wave', text)
        self.assertIn('No damage: tap Auto', stop)   # in auto-wave the key for the same enemy is Auto
        self.assertIn('no damage', line)
        self.assertNotIn('no_damage', core.PHONE)
        self.assertFalse([code for code, text in core.PHONE.items() if 'still full' in text])

    def test_the_texts_about_the_battle_before(self):
        """Issue #152: the words of a stop that keeps its code (`hard_hit`), and a line of `warnings` with the rules of the wave in it. So they are in no table."""
        self.assertLessEqual(len(phone_texts.HP_BEFORE), 90)
        self.assertRegex(phone_texts.HP_BEFORE, r'^The team HP [a-zA-Z ,]+\. Look at it, then tap Auto\.$')
        self.assertRegex(phone_texts.OLD_RULES.format('total most'), r'^The battle before is over\. [A-Za-z ]+: total most\.$')

    def test_the_line_about_another_enemy(self):
        """Work order 172: the words of the question of auto-wave, with the key of preview for the same enemy. It is a line for an app with the switch "no Go", so it has no code and is in no table."""
        self.assertEqual(phone_texts.OTHER_ENEMY, core.phone_text('another_enemy').replace('tap Auto again.', 'tap Go.'))
        self.assertLessEqual(len(phone_texts.OTHER_ENEMY), 90)
        self.assertNotIn(phone_texts.OTHER_ENEMY, [text for table in TABLES.values() for text in table.values()])

    def test_the_words_when_auto_wave_holds_for_a_rule_of_the_owner(self):
        """Review 173P, L5: 2消 and 轉化 come from his own panel, so the words name the rule. Each other kind keeps the text of the code. Each name of the two rules in first_live.HELD is one of them."""
        for kinds, rule in ((['two_match'], '2\u6d88'), (['two_match_first'], '2\u6d88'), (['turned_runes', 'turned_number'], '\u8f49\u5316'), (['sticky', 'two_match_later', 'turned_start'], '2\u6d88 and \u8f49\u5316'), (['t_shape'], 'T shapes'), (['plus_shape'], '+ shapes'),
                            (['rune_count'], 'a rune number'), (['enhanced_runes'], 'enhanced runes'), (['type_runes'], 'many of a colour'), (['equal_groups'], 'equal groups'), (['most_combos'], 'few combos'),   # work order 179
                            (['two_match', 'most_combos'], '2\u6d88 and few combos'), (['type_runes', 'equal_groups'], 'these rules'), (['turned_runes', 'rune_count', 'equal_groups', 'most_combos'], 'these rules')):   # more than the line has room for
            text = phone_texts.not_yet(kinds)
            self.assertEqual(text, f'Auto does not play with {rule} yet. Tap Plan, look at the path, then tap Go.')
            self.assertLessEqual(len(text), 90)
        own = [kind for kind in first_live.HELD if phone_texts.not_yet([kind])]
        self.assertEqual(own, [kind for kind in first_live.HELD if 'two_match' in kind or 'turned' in kind or kind.endswith('_shape') or kind in ('rune_count', 'enhanced_runes', 'type_runes', 'equal_groups', 'most_combos')])   # (work order 177: T and + come from the row of the shapes)
        for n in range(1, len(own) + 1):   # whatever he sets together: one line
            self.assertLessEqual(max(len(phone_texts.not_yet(some)) for some in itertools.islice(itertools.combinations(own, n), 400)), 90)
        self.assertIsNone(phone_texts.not_yet([kind for kind in first_live.HELD if kind not in own]))

    def test_the_text_of_a_bar_that_still_falls(self):
        """Work order 167: a wish with the code `board_moves` and its own words, because the board stands still there. It is in no table (it has no code of its own)."""
        pairs = phone_texts.pairs_left('\u6c34\u706b\u6728\u5149\u6697\u5fc3')   # issue #151: with all six types
        self.assertLessEqual(len(pairs), 90)
        self.assertRegex(pairs, r'^Pairs of \w{6} did not clear\. Does 2\u6d88 count in the 1st batch only\? Tap Strategy\.$')
        six = '\u6c34\u706b\u6728\u5149\u6697\u5fc3'   # issue #179: with all six types too
        for said, text in (((six, ''), f'The board fits pairs of {six}. Tap Strategy.'), ((six[:3], six[3:]), f'The board fits pairs of {six[:3]}, not of {six[3:]}. Tap Strategy.'), (('', six), f'The board does not fit pairs of {six}. Tap Strategy.')):
            self.assertEqual(phone_texts.pairs_fit(*said), text)
            self.assertLessEqual(len(text), 90)
        self.assertRegex(phone_texts.BAR_MOVES, r'^An enemy HP bar [a-z ]+\. Looking again\.$')
        self.assertLessEqual(len(phone_texts.BAR_MOVES), 90)
        self.assertNotIn(phone_texts.BAR_MOVES, [text for table in TABLES.values() for text in table.values()])

    def test_a_reason_that_the_solver_has_proven(self):
        """Work order 158, from the owner's battle of 2026-12-26: `No path meets the rules of this wave.` came four times, and the solver had said that the board had 1 Dark rune. Each proof line of
        autospin.js, made by the real solver on a typed board (dry) and taken as the tools take it (turn.parse_plan, core.named), gives a text that names the rule and the reason."""
        def refused(flags, rows):
            board = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'board.txt'
            board.write_text(rows.replace('/', '\n') + '\n', encoding='utf-8')
            done = subprocess.run(['node', str(seam.ROOT / 'phone' / 'autospin.js'), '--board', str(board), '--dry', *(() if re.match('--(?:l|shape)-groups', flags[0]) else ('--workers=2', '--search-ms=2000', '--search-states=20000')), *flags],
                                  capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
            with self.assertRaises(turn.Stop) as stop:
                turn.parse_plan(0, done.stdout)
            return core.named(str(stop.exception)).answer()
        one = 'g g w h l l/h g g l f l/w f l g l d/f g w g l l/h h f h f l'   # the board of the owner's battle: 3 Water, 5 Fire, 7 Wood, 9 Light, 1 Dark, 5 Heart
        two = 'w w g h l l/h g g l w l/d f l g l d/w g w g l l/h h f h g l'   # 2 Fire and 2 Dark
        cases = {
            'Clear ALL Dark is not possible: the board has 1 Dark rune. Tap Rules.': (['--clear-all=d', '--total-combos=max'], one),
            'Clear ALL is not possible: the board has only 2 Fire, 2 Dark. Tap Rules.': (['--clear-all=w,f,d'], two),
            'Must clear Dark is not possible: 1 Dark rune can clear, 3 are necessary. Tap Rules.': (['--first-wave-have=w,d'], one),
            'Must clear is not possible: only 2 Fire, 2 Dark can clear (3 are necessary). Tap Rules.': (['--first-wave-have=w,f,d'], two),   # three colours: another line of the solver
            'This board has runes for 2 L shapes at most.': (['--l-groups=3', '--max-moves=48'], 'w w w w w w/w w f f f f/f f g g g g/l l l l d d/d d h h h h'),
            'The PC cannot make L shapes on a board with these marks. Play this turn by hand.': (['--l-groups=1', '--start=0,0'], one),
            # work order 177: T and +, and a type that he marked
            'This board has runes for 2 T shapes at most.': (['--shape-groups=T,3', '--max-moves=48'], 'w w w w w w/w w f f f f/f f g g g g/l l l l d d/d d h h h h'),
            'This board has Light runes for 1 + shape at most.': (['--shape-groups=+,2,l'], one),
            'This board has 1 Dark rune, and a T shape needs five.': (['--shape-groups=T,1,d'], one),
            'This board has 3 Water runes, and an L shape needs five.': (['--l-groups=1,w'], one),
            'The PC cannot make T shapes on a board with these marks. Play this turn by hand.': (['--shape-groups=T,1', '--start=0,0'], one),
            'The PC cannot make + shapes on a board with these marks. Play this turn by hand.': (['--shape-groups=+,1', '--start=0,0'], one),
            'Must clear enhanced Water is not possible: the PC sees no such rune. Tap Rules.': (['--first-wave-have-enhanced=w'], one),
            'Must clear enhanced Dark is not possible: the board has 1 Dark rune. Tap Rules.': (['--first-wave-have-enhanced=d'], one.replace('d', 'de')),
            'So many non-Heart combos are not possible: with these rules 6 at most. Tap Rules.': (['--first-attr-combos=7+', '--first-wave-no=f'], one),
            'So many combos are not possible: this board can make 7 at most. Tap Rules.': (['--total-combos=10+'], two),
            'Keep 4 shielded runes is not possible: the board has 2. Tap Rules.': (['--shield-rule=keep:4'], one.replace('l l/h g', 'l+ l+/h g')),
            # work order 168: the counts with 2消: two runes of a marked colour are enough, and the words say so
            'Clear ALL Dark is not possible: the board has 1 Dark rune. Tap Rules. ': (['--clear-all=d', '--2-match=d'], one),
            'Must clear Dark is not possible: 1 Dark rune can clear, 2 are necessary. Tap Rules.': (['--first-wave-have=w,d', '--2-match=d'], one),
            'Must clear is not possible: only 2 Fire, 1 Dark can clear (2 or 3 needed). Tap Rules.': (['--first-wave-have=l,f,d', '--2-match=d'], two.replace('d', 'g', 1)),
            'So many combos are not possible: this board can make 9 at most. Tap Rules.': (['--total-combos=10+', '--2-match=f,d'], two),
            'No-entry sign: Water cannot clear in twos now. Tap Rules.': (['--2-match=w,h', '--no-solvable=w'], one),
            # work order 170: the runes that stay on the board
            'No path: all six types are marked, so no rune can clear. Tap Rules.': (['--keep=w,f,g,l,d,h', '--first-combos=5+'], one),
            'No path: all six types are marked, so no rune can clear. Tap Rules. ': (['--keep=w,f,g,l,d,h', '--combo-policy=auto'], one),
            'No path: the runes that can clear in the 1st batch are too few for a combo. Tap Rules.': (['--keep=w,f,g,l,h'], one),
            'With these rules only 6 combos in the 1st batch are possible at most. Tap Rules.': (['--keep=l', '--first-combos=7+'], one.replace('l l/h', 'w w/h')),
            'With these rules only 1 combo in the 1st batch is possible. Tap Rules.': (['--keep=l,g,h,w', '--first-combos=2'], one),
            'With these rules only 5 combos are possible at most. Tap Rules.': (['--keep=l', '--total-combos=8+'], one),
            # work order 177: beside types that only do not clear in the first batch. The words are true for the two rows together
            'No path: the runes that can clear in the 1st batch are too few for a combo. Tap Rules. ': (['--keep=l,g', '--first-wave-no=w,f,h'], one),
            'With these rules only 3 combos in the 1st batch are possible at most. Tap Rules.': (['--keep=l', '--first-wave-no=g', '--first-combos=5+'], one.replace('d', 'g')),
            'With these rules only 3 combos in the 1st batch are possible at most. Tap Rules. ': (['--first-wave-no=l,g', '--first-combos=5+'], one.replace('d', 'g')),   # issue #188: also without a kept type
            'Shielded Light runes must clear, and you keep them. Tap Rules.': (['--keep=l', '--shield-rule=clear_all'], one.replace('l l/h g', 'l+ l+/h g')),
            'Shielded Light runes must clear in the 1st batch, and you keep them out. Tap Rules.': (['--first-wave-no=f,l', '--shield-rule=clear_all'], one.replace('l l/h g', 'l+ l+/h g')),   # issue #191, L3
            'Light cannot stay and clear in one move. Tap Rules.': (['--keep=l,f', '--clear-all=l'], one),
            'So many non-Heart combos are not possible: with these rules 4 at most. Tap Rules.': (['--first-attr-combos=5+', '--keep=l'], one),
            # work order 179: the shields that count runes, groups or combos
            'Water >= 6 is not possible: only 3 Water runes can clear. Tap Rules.': (['--type-runes=w,6'], one),
            'Dark >= 5 is not possible: only 1 Dark rune can clear. Tap Rules.': (['--type-runes=d,5', '--combo-policy=auto'], one),
            'Light >= 8 is not possible: only 7 Light runes can clear. Tap Rules.': (['--type-runes=l,8', '--shield-rule=clear_none'], one.replace('l l/h g', 'l+ l+/h g')),   # issue #205, L3: the board has 9, two of them shielded
            'Water >= 9 is not possible: 5 can clear at most with 2 turned runes. Tap Rules.': (['--type-runes=w,9', '--convert=start:2'], one),
            'Equal groups: only 1 Dark rune can clear. Tap Rules.': (['--equal-groups=w,d'], one),
            'Equal groups: only 2 Fire, 2 Dark can clear. Tap Rules.': (['--equal-groups=w,f,d'], two),
            '4 combos at most, and another rule asks for 5. Tap Rules.': (['--first-combos=5+', '--most-combos=4'], one),
            '1 combo at most, and another rule asks for 3. Tap Rules.': (['--total-combos=3+', '--most-combos=1'], one),
            '3 colours must clear: that is 3 combos at least, and 2 may come. Tap Rules.': (['--equal-groups=w,g,l', '--most-combos=2'], one),
            'As many combos as possible, and few combos: both are not possible. Tap Rules.': (['--total-combos=max', '--most-combos=4'], one),
            'No-entry sign: Water cannot clear now. Tap Rules.': (['--type-runes=w,5', '--no-solvable=w'], one),
            'Light cannot stay and clear in one move. Tap Rules. ': (['--keep=l,f', '--type-runes=l,5'], one),
            'So many runes are not possible: 29 can clear in the 1st batch at most. Tap Rules.': (['--first-runes=30'], one),
            'So few runes are not possible: a combo needs 3. Tap Rules.': (['--first-runes=2'], one),
        }
        for phone, (flags, rows) in cases.items():
            with self.subTest(phone):
                answer = refused(flags, rows)
                self.assertEqual((answer['code'], answer['phone'], len(phone) <= 90), ('no_plan', phone.strip(), True), answer)
        self.assertEqual(refused(['--first-combos=9+', '--max-moves=4'], one)['phone'], core.PHONE['no_plan'])   # a search that found nothing is no proof: the text of before
        self.assertEqual(refused(['--keep=w,g,l,d,h', '--max-moves=1'], one)['phone'], core.PHONE['no_plan'])   # work order 170: nor beside kept runes
        # work order 166 (review 158, M1): nor is a search for L shapes that ran out of room. The text says what the PC did, and what to try
        self.assertEqual(refused(['--l-groups=3', '--max-moves=4', '--search-states=20000'], one)['phone'], 'The PC found no path with so many L shapes. Play this turn by hand.')
        self.assertEqual(refused(['--shape-groups=T,3', '--max-moves=4', '--search-states=20000'], one)['phone'], 'The PC found no path with so many T shapes. Play this turn by hand.')
        self.assertEqual(core.PHONE['no_plan'], 'No path meets the rules of this wave.')   # the copy of the app

    def test_the_last_look_of_the_solver_at_turned_runes(self):
        """Review 173, L4: autospin.js plays the route of its plan again and finds another board: a fault of the program, and no word about the rules of the wave. The phone has the words of `turned_count`, the same
        look of the tools."""
        line = "`[TOS] ABORT=convert-replay ${look.problem} (no touch sent)`"
        self.assertIn(line, (seam.ROOT / 'phone' / 'autospin.js').read_text(encoding='utf-8'))
        with self.assertRaises(turn.Stop) as stop:
            turn.parse_plan(0, line.strip('`').replace('${look.problem}', 'the replay of the route leaves another board than the search at 3,3') + '\n')
        answer = core.named(str(stop.exception)).answer()
        self.assertEqual((answer['code'], answer['phone']), ('no_plan', phone_texts.TOOLS['turned_count']), answer)
        self.assertIn('two times', answer['phone'])

    def test_a_search_for_l_shapes_that_found_nothing_is_no_proof(self):
        """Review 158, M1: `No path makes so many L shapes on this board.` was not true in 4 of 4 cases. The lines are those of phone/mech-search.js."""
        source = (seam.ROOT / 'phone' / 'mech-search.js').read_text(encoding='utf-8')
        self.assertIn("'no configuration of ' + o.count + ' separate group(s)", source)
        self.assertIn('`no exact route within ${o.maxMoves} moves and ', source)
        said = lambda why: phone_texts.no_path('no_plan', f'solver_refused:[TOS] ABORT=mech-not-found {why} (no touch sent)')   # noqa: E731
        for moves, advice in ((120, 'Try Move time 2.5 s, or play by hand.'), (58, 'Try Move time 2.5 s, or play by hand.'), (57, 'Play this turn by hand.'), (45, 'Play this turn by hand.'),
                              (32, 'Play this turn by hand.')):   # never a longer limit than the one that was set: an enemy can cut the move time. (2 s finds none of the boards that 2.5 s does not find)
            self.assertEqual(said(f'no exact route within {moves} moves and 360000 states (60 configurations tried; NOT a proof)'), f'The PC found no path with so many L shapes. {advice}')
        profile = core.touch_profile.named(seam.PROFILE)   # the steps that these choices of the panel give
        self.assertEqual([core.route_limit.max_moves(ms, profile) for ms in (2500, 2000)], [57, 45])
        self.assertIn('2500', {c['value'] for c in core.options.row('--move-time-ms')['choices']})
        self.assertEqual(said('no configuration of 3 separate group(s) fits the colour counts'), 'The PC found no places for 3 L shapes on this board. Play this turn by hand.')
        self.assertEqual(said('no configuration of 1 separate group(s) fits the colour counts'), 'The PC found no places for 1 L shape on this board. Play this turn by hand.')
        for shape in 'T+':   # work order 177: the same lines, with the name of the shape in front
            self.assertEqual(said(f'{shape} shape: no configuration of 2 separate group(s) fits the colour counts'), f'The PC found no places for 2 {shape} shapes on this board. Play this turn by hand.')
            self.assertEqual(said(f'{shape} shape: no exact route within 120 moves and 360000 states (60 configurations tried; NOT a proof)'), f'The PC found no path with so many {shape} shapes. Try Move time 2.5 s, or play by hand.')
        for _, words in phone_texts.PROOFS:   # nothing here says `No path makes`
            self.assertNotIn('No path makes', inspect.getsource(words))

    def test_every_proof_of_the_solver_has_its_words(self):
        """A new line `X_INFEASIBLE=` or `ABORT=x-infeasible`, `-impossible`, `-too-few` in autospin.js fails here until phone_texts.PROOFS has a text for it, or this list says why it needs none."""
        source = ''.join((seam.ROOT / 'phone' / name).read_text(encoding='utf-8') for name in ('autospin.js', 'shield-demands.js'))
        names = set(re.findall(r'(?:abort: `|return \{ abort: `)([a-z-]+-(?:count|conflict|too-few))\b', source))   # work order 179: phone/shield-demands.js gives the text behind ABORT=
        self.assertEqual(names, {'type-runes-count', 'equal-groups-too-few', 'most-combos-count', 'demand-conflict'})
        self.assertEqual({name for name in names if not any(name in pattern for pattern, _ in phone_texts.PROOFS)}, set())
        found = set(re.findall(r'\b([A-Z_]+_INFEASIBLE)=', source)) | set(re.findall(r'ABORT=([a-z-]+-(?:infeasible|impossible|too-few))\b', source))
        said = {'CLEAR_ALL_INFEASIBLE', 'FIRST_WAVE_HAVE_INFEASIBLE', 'first-wave-have-too-few', 'first-wave-have-enhanced-impossible', 'first-attr-combos-infeasible', 'total-combos-infeasible', 'shield-rule-keep-impossible', 'keep-too-few'}   # (the L shapes are in mech-search.js: `mech-not-found`)
        self.assertEqual({name for name in said if not any(name in pattern for pattern, _ in phone_texts.PROOFS)}, set())
        self.assertEqual(found - said, {'clear-all-infeasible', 'first-wave-have-infeasible'})   # each stands behind its *_INFEASIBLE line, and the tools take the first line

    def test_a_long_list_of_colours_stays_short(self):
        colours = ('Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart')
        for n in range(1, 7):
            for some in itertools.combinations(colours, n):
                for text in ('CLEAR_ALL_INFEASIBLE=' + ','.join(f'{c}=2' for c in some), 'FIRST_WAVE_HAVE_INFEASIBLE=' + ','.join(f'{c}=0 dissolvable (need 3)' for c in some),
                             'ABORT=first-wave-have-too-few ' + '; '.join(f'need 3 {c}, board has 2' for c in some), 'ABORT=first-wave-have-too-few ' + '; '.join(f'need {2 + (c == "Fire")} {c}, board has 1' for c in some)):
                    phone = phone_texts.no_path('no_plan', f'solver_refused:[TOS] {text}')
                    self.assertLessEqual(len(phone), 90, phone)
                    self.assertTrue(phone.endswith(' Tap Rules.') and (n > 3 or all(c in phone for c in some)), phone)
            for some in itertools.combinations(colours, n):   # work order 179
                few = phone_texts.no_path('no_plan', 'solver_refused:[TOS] ABORT=equal-groups-too-few ' + '; '.join(f'need 3 {c}, board has 2' for c in some))
                self.assertTrue(len(few) <= 90 and few.endswith(' Tap Rules.') and (n > 5 or all(c in few for c in some)), few)
            for told in ('--equal-groups and --keep', '--type-runes and --no-solvable'):
                self.assertLessEqual(len(phone_texts.no_path('no_plan', f'solver_refused:[TOS] ABORT=demand-conflict {",".join(colours[:min(n, 5)])} cannot be both {told} (no touch sent)')), 90)
            self.assertLessEqual(len(phone_texts.no_path('no_plan', f'solver_refused:[TOS] ABORT=no-solvable-conflict {",".join(colours[:n])} cannot be both --2-match and --no-solvable (no touch sent)')), 90)
            for option in ('--clear-all', '--shield-rule=clear_all (every shielded rune must clear)'):   # (work order 170: six kept types have an answer of their own)
                self.assertLessEqual(len(phone_texts.no_path('no_plan', f'solver_refused:[TOS] ABORT=keep-conflict {",".join(colours[:min(n, 5)])} cannot be both --keep and {option} (no touch sent)')), 90)
            out = phone_texts.no_path('no_plan', f'solver_refused:[TOS] ABORT=first-wave-no-conflict {",".join(colours[:min(n, 5)])} cannot be both --shield-rule=clear_all (every shielded rune must clear in the first batch) and --first-wave-no (no touch sent)')
            self.assertTrue(len(out) <= 90 and out.endswith(' Tap Rules.') and (n > 2 or all(c in out for c in colours[:n])), out)
        self.assertIsNone(phone_texts.no_path('unknown_rune', 'CLEAR_ALL_INFEASIBLE=Dark=1'))   # another code keeps its own text
        self.assertIsNone(phone_texts.no_path('no_plan', 'FIRST_WAVE_HAVE_INFEASIBLE=Dark=shield-conflict (2 shielded, 1 plain'))   # only without a shield rule, and then the tools stop before the search

    def test_no_code_is_in_two_tables(self):
        for one, two in itertools.combinations(TABLES, 2):
            self.assertEqual(set(TABLES[one]) & set(TABLES[two]), set(), (one, two))

    def test_the_answers_carry_the_text(self):
        answer = core.Refusal('go_mark_without_end_mark', 'go_mark_without_end_mark').answer()
        self.assertEqual(answer['phone'], phone_texts.TOOLS['go_mark_without_end_mark'])
        repeats = core.Refusal('auto_stopped', 'auto-wave has stopped: x', why=phone_texts.Why('team_hp_low', 'x')).answer()
        self.assertEqual((repeats['code'], repeats['phone']), ('auto_stopped', phone_texts.STOPS['team_hp_low']))   # the phone says why, not only that it stopped
        self.assertEqual(core.phone_text('bar_hidden'), TABLES['AGAIN']['bar_hidden'])
        asked = core.Refusal('enemy_rule', 'the enemy icon reads `unknown` and the flags of this wave do not cover it', cells=[], why=phone_texts.Why('icon_unnamed', 'x'), more=dict(icon=dict(label='unknown'))).answer()
        self.assertEqual((asked['code'], asked['phone'], asked['icon']), ('enemy_rule', phone_texts.ICONS['icon_unnamed'], dict(label='unknown')))   # work order 138: the code of before, the words of the open question, and a new field
        self.assertEqual(list(core.Refusal('no_plan', 'x').answer()), ['code', 'phone', 'text', 'cells', 'again'])   # a refusal without more has the five fields of before
        self.assertIn(core.phone_text('a_new_reason', [(1, 1)]), ('The PC cannot play this board. Look at the marked runes.',))
        self.assertTrue(first_live.reason(['sticky']))


if __name__ == '__main__':
    unittest.main()
