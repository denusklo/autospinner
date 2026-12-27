"""Work order 138: the enemy icon against the rules of a wave (rules.icon_question), the choices that an answer offers, and the list of the refusals after which the word of the user still
counts. No service, no recording, no device: the readings are made by hand (defender.Reading), the defender list is the tracked one."""
import ast
from pathlib import Path
import re
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402, F401  (the import path of the tools)
import core  # noqa: E402
import defender  # noqa: E402
import defender_list  # noqa: E402
import options  # noqa: E402
import phone_texts  # noqa: E402
import rules  # noqa: E402
import special_cells  # noqa: E402


def reading(label, *flags):
    """A reading of defender.py with LABEL (`kind[:detail][+mark]`) and the FLAGS that it asks for."""
    first, *marks = label.split('+')
    kind, _, detail = first.partition(':')
    return defender.Reading(kind, detail, flags, marks=marks)


UNKNOWN, NONE = reading('unknown'), reading('none')
FLOOR, FIRE = reading('combo_floor:5', '--total-combos=5+'), reading('clear_all:f', '--clear-all=f')
CROSS, GLASS = reading('light_cross'), reading('time_cut+combo_floor:6@side', '--total-combos=6+')
BOTH = reading('clear_all:w+combo_floor:6@side', '--clear-all=w', '--total-combos=6+')


class Question(unittest.TestCase):
    def ask(self, seen, flags=None, word=None, name=None):
        return rules.icon_question(seen, flags or {}, word, name)[0]

    def test_the_labels_are_those_of_the_reader(self):
        self.assertEqual([r.label for r in (UNKNOWN, FLOOR, CROSS, GLASS, BOTH)], ['unknown', 'combo_floor:5', 'light_cross', 'time_cut+combo_floor:6@side', 'clear_all:w+combo_floor:6@side'])
        self.assertEqual([r.stop for r in (UNKNOWN, NONE, FLOOR, CROSS, GLASS)], [True, False, False, True, True])

    def test_an_icon_that_the_pc_cannot_name_needs_the_word_for_this_label(self):
        self.assertEqual(self.ask(UNKNOWN), 'icon_unnamed')
        self.assertIsNone(self.ask(UNKNOWN, word='unknown'))
        self.assertEqual(self.ask(UNKNOWN, word='none'), 'icon_unnamed')          # a word for another label
        self.assertEqual(self.ask(UNKNOWN, word=''), 'icon_unnamed')              # the empty text is no word
        self.assertEqual(self.ask(UNKNOWN, {'--total-combos': '5+'}), 'icon_unnamed')   # no flag answers it

    def test_a_named_icon_needs_its_rule_and_no_word_opens_it(self):
        self.assertIsNone(self.ask(NONE))
        self.assertEqual(self.ask(FLOOR), 'icon_uncovered')
        self.assertEqual(self.ask(FLOOR, word='combo_floor:5'), 'icon_uncovered')   # negative, point 1: before this order the word opened every label
        self.assertIsNone(self.ask(FLOOR, {'--total-combos': '5+'}))
        self.assertIsNone(self.ask(FLOOR, {'--total-combos': '7+'}))                 # a higher floor holds it
        self.assertEqual(self.ask(FLOOR, {'--total-combos': '4+'}), 'icon_uncovered')
        self.assertIsNone(self.ask(FIRE, {'--clear-all': 'f,w'}))                    # the colours of the wave contain the colour of the icon
        self.assertEqual(self.ask(FIRE, {'--clear-all': 'w'}), 'icon_uncovered')
        self.assertEqual(self.ask(FIRE, {'--first-wave-no': 'f'}), 'icon_uncovered')   # the two cannot both hold

    def test_a_kept_colour_holds_the_demand_of_a_crest(self):
        """Work order 170: the row `Never clear` in the place of `Never in 1st batch`. A colour that clears in no batch does not clear in the first one, so both forms of the row answer the crest of a colour, and so does
        the flag of a call of before. The rule stands in the words of the question in the form of the row: the app takes it out of them (Answers.kt, ICON and OPTION), and its panel can then show it."""
        crest = reading('first_no:d', '--first-wave-no=d')
        for flags in ({'--keep': 'd'}, {'--keep': 'd,first'}, {'--keep': 'w,d'}, {'--keep': 'w,d,first'}, {'--first-wave-no': 'd'}, {'--keep': 'w', '--first-wave-no': 'd'}, {'--keep': 'w,f,g,l,d,h,first'}):
            self.assertIsNone(self.ask(crest, flags), flags)
            self.assertIsNone(self.ask(crest, flags, name='tsukuyomi'), flags)      # the entry of the list with `--first-wave-no=d`
        for flags in ({}, {'--keep': 'l'}, {'--keep': 'l,first'}, {'--first-wave-no': 'l'}, {'--2-match': 'd'}):
            self.assertEqual(self.ask(crest, flags), 'icon_uncovered', flags)
            self.assertEqual(self.ask(crest, flags, name='tsukuyomi'), 'icon_uncovered', flags)
        self.assertEqual(self.ask(FIRE, {'--keep': 'f'}), 'icon_uncovered')         # the two cannot both hold
        self.assertIsNone(self.ask(FIRE, {'--keep': 'w', '--clear-all': 'f'}))
        text = rules.icon_question(crest, {}, None, None)[1]
        self.assertTrue(text.startswith('the enemy icon reads `first_no:d` (its rule: --keep=d,first) and the flags of this wave do not cover it'), text)
        taken = dict(re.fullmatch('(--[a-z-]+)=([^=]+)', part).groups() for part in re.search(r'\(its rule: ([^()]*)\)', text)[1].split(' '))   # as the app does
        self.assertEqual((taken, rules.icon_flags(crest)), ({'--keep': 'd,first'}, taken))
        self.assertEqual(rules.check_flags(taken), taken)                           # the app compares the flags of the answer with the ones that it sent
        self.assertIsNone(self.ask(crest, taken))
        self.assertEqual([(c['defender'], c['flags']) for c in rules.defender_choices(crest)], [('first-no-colour', {'--keep': 'd,first'}), ('tsukuyomi', {'--keep': 'd,first'})])
        self.assertEqual(rules.defender_choices(reading('first_no_colour'))[0]['needs'], ['--keep'])   # the crossed swords name no colour: the user sets it in this row

    def test_the_rule_of_a_crest_beside_a_kept_colour_is_one_that_the_app_can_add(self):
        """Issue #161, L4. The app adds the rule of the question to the rules of the wave, but not when the wave has ANOTHER value for one of its options (Turns.kt, `reading`): then its key is dead. The owner keeps
        Fire, and the crest says Dark not in the first batch: two values of the one row `Never clear`. So the rule has the name of the option of before there."""
        crest = reading('first_no:d', '--first-wave-no=d')
        for wave, holds in (({'--keep': 'f'}, 'keep: \u706b \u00b7 never 1st: \u6697'), ({'--keep': 'f,first'}, 'never 1st: \u706b \u00b7 never 1st: \u6697')):
            code, text = rules.icon_question(crest, wave, None, None)
            rule = dict(re.fullmatch('(--[a-z-]+)=([^=]+)', part).groups() for part in re.search(r'\(its rule: ([^()]*)\)', text)[1].split(' '))
            self.assertEqual((code, rule, rules.icon_flags(crest, wave)), ('icon_uncovered', {'--first-wave-no': 'd'}, rule))
            self.assertFalse([name for name in rule if name in wave])                 # the app adds it, as it is today
            both = rules.check_flags({**wave, **rule})
            self.assertIsNone(options.apart(both))
            self.assertIsNone(self.ask(crest, both))
            self.assertEqual(options.line(both), holds)
        self.assertEqual(rules.typed({'--keep': 'f', '--first-wave-no': 'd'}), {'--keep': 'f', '--first-wave-no': 'd'})   # Fire in no batch, Dark not in the first one
        for wave in ({}, {'--total-combos': '5+'}, {'--keep': 'd,first'}):
            self.assertEqual(rules.icon_flags(crest, wave), {'--keep': 'd,first'}, wave)       # the form of the row, as before

    def test_a_kept_colour_is_no_answer_to_a_text_that_names_a_colour(self):
        """Issue #161, L6: the crossed swords want the colour of the enemy text (`--first-wave-no=X`). A wave that keeps Heart in the whole move does so for the team. `1st only`, or the option of before, is an answer."""
        swords = reading('first_no_colour')
        for wave in ({}, {'--keep': 'h'}, {'--keep': 'h,l'}, {'--clear-all': 'w,most'}):
            self.assertEqual(rules.entry_lacks(rules.entry_of('first-no-colour'), swords, wave), ['--first-wave-no=X'], wave)
        for wave in ({'--keep': 'l,first'}, {'--first-wave-no': 'l'}, {'--keep': 'h', '--first-wave-no': 'l'}):
            self.assertEqual(rules.entry_lacks(rules.entry_of('first-no-colour'), swords, wave), [], wave)

    def test_an_icon_for_which_the_tools_stop_stays_closed(self):
        for seen in (CROSS, GLASS):
            self.assertEqual(self.ask(seen), 'icon_stops')
            self.assertEqual(self.ask(seen, word=seen.label), 'icon_stops')
            self.assertEqual(self.ask(seen, {'--total-combos': '6+'}, seen.label), 'icon_stops')
        self.assertEqual(set(defender.KINDS_STOP) - {'unknown'}, {k for k in defender.KINDS_STOP if self.ask(reading(k)) == 'icon_stops'})

    def test_unlisted_names_no_entry(self):
        """Point 1 (review 132, new issue 1): after a read with `unlisted` the reading of an icon that the PC can name stays what it says. Before, any name opened every icon. The read still
        answers for an icon that the PC cannot name: the user read the text."""
        for name in ('unlisted', 'UNLISTED', ' unlisted '):
            self.assertIsNone(rules.entry_of(name))
            self.assertEqual([self.ask(seen, name=name) for seen in (UNKNOWN, FLOOR, CROSS, GLASS, NONE)], [None, 'icon_uncovered', 'icon_stops', 'icon_stops', None])
            self.assertEqual(self.ask(FLOOR, word='combo_floor:5', name=name), 'icon_uncovered')
            self.assertEqual(self.ask(CROSS, {'--first-wave-no': 'l'}, name=name), 'icon_stops')
        self.assertIsNone(self.ask(FLOOR, {'--total-combos': '5+'}, name='unlisted'))

    def test_a_named_entry_opens_the_icon_only_with_its_rule(self):
        """Stricter than `only a named entry opens that check`: the flags of the wave must hold the demands of the entry, and the demands of the icon that the entry does not contradict."""
        self.assertEqual(rules.entry_of('move-time-light')['key'], 'move-time-light')
        self.assertEqual(self.ask(CROSS, name='move-time-light'), 'icon_uncovered')                       # the entry says --first-wave-no=l
        self.assertIsNone(self.ask(CROSS, {'--first-wave-no': 'l'}, name='move-time-light'))                 # a stop icon is open with the name and the rule of the entry
        self.assertEqual(self.ask(CROSS, {'--first-wave-no': 'd'}, name='move-time-light'), 'icon_uncovered')
        self.assertEqual(self.ask(CROSS, name='clear-all-shield'), 'icon_uncovered')                      # a placeholder (--clear-all=X): the option must be there
        self.assertIsNone(self.ask(CROSS, {'--clear-all': 'l'}, name='clear-all-shield'))
        self.assertIsNone(self.ask(UNKNOWN, name='shape-loose'))                                             # an entry without flags asks for nothing
        self.assertEqual(self.ask(GLASS, {'--total-combos': '6+'}, name='combo-side-mark'), 'icon_stops')   # the entry fits the side mark and says nothing about the hourglass
        self.assertEqual(self.ask(CROSS, name='shape-loose'), 'icon_stops')                               # an entry about another kind of icon opens no stop
        self.assertEqual(self.ask(reading('time_cut'), name='shape-loose'), 'icon_stops')
        self.assertEqual(self.ask(FLOOR, name='shape-loose'), 'icon_uncovered')                           # the icon still asks for its combo floor (turn.py adds it too)
        self.assertEqual(self.ask(BOTH, {'--clear-all': 'w'}, name='clear-all-shield'), 'icon_uncovered')   # the side mark is an added demand
        self.assertIsNone(self.ask(BOTH, {'--clear-all': 'w', '--total-combos': '6+'}, name='clear-all-shield'))
        self.assertEqual(self.ask(BOTH, {'--clear-all': 'f', '--total-combos': '6+'}, name='clear-all-shield'), 'icon_uncovered')   # the icon reads Water
        dark = reading('first_no:l', '--first-wave-no=l')
        self.assertIsNone(self.ask(dark, {'--first-wave-no': 'd'}, name='tsukuyomi'))   # the entry of the NAME decides against a flag of the icon that it contradicts (defender_list.contradicts)
        self.assertEqual(self.ask(dark, {'--first-wave-no': 'l'}, name='tsukuyomi'), 'icon_uncovered')
        text = rules.icon_question(CROSS, {}, None, 'move-time-light')[1]
        self.assertIn('`move-time-light`', text)
        self.assertIn('--first-wave-no=l', text)

    def test_an_entry_that_is_not_about_the_icon_in_the_slot_waives_nothing(self):
        """Review 138, L2. The entry of the NAME decides against a flag of the icon only when the entry is about the icon in the slot (one of its icon patterns fits it). Before, each entry
        with flags of its own closed the question of every rule icon: `tsukuyomi` with `--first-wave-no=d` played against the five colours, `combo-shield-8` against a clear-all shield."""
        five, dark = reading('five_colour', '--first-wave-have=w,f,g,l,d'), reading('first_no:l', '--first-wave-no=l')
        for seen, name, own in ((five, 'tsukuyomi', {'--first-wave-no': 'd'}), (FIRE, 'combo-shield-8', {'--total-combos': '8+'}), (FIRE, 'start-end', {}), (FIRE, 'sticky', {}),
                                (FLOOR, 'tsukuyomi', {'--first-wave-no': 'd'}), (dark, 'n-colour-shield', {'--first-wave-have': 'w,f,g,l,d'})):
            with self.subTest((seen.label, name)):
                entry = rules.entry_of(name)
                self.assertFalse(rules._fits(entry, seen))
                self.assertFalse(rules._slot(entry, seen))
                self.assertEqual(rules.entry_lacks(entry, seen, own), list(seen.flags))   # the demands of the entry are there; every demand of the icon is still open
                code, text = rules.icon_question(seen, own, None, name)
                self.assertEqual(code, 'icon_uncovered')
                self.assertIn(seen.flags[0], text)
        # the flags of the icon answer it, when the two can hold together
        self.assertIsNone(self.ask(FIRE, {'--total-combos': '8+', '--clear-all': 'f'}, name='combo-shield-8'))
        self.assertIsNone(self.ask(FLOOR, {'--first-wave-no': 'd', '--total-combos': '5+'}, name='tsukuyomi'))
        # an entry that fits only a MARK beside the slot is not about the icon in the slot: the side-mark entry does not speak against the clear-all shield in the slot
        side = rules.entry_of('combo-side-mark')
        self.assertEqual((rules._fits(side, BOTH), rules._slot(side, BOTH)), (True, False))
        self.assertEqual(rules.entry_lacks(side, BOTH, {'--total-combos': '6+'}), ['--clear-all=w'])
        self.assertEqual(self.ask(BOTH, {'--total-combos': '6+'}, name='combo-side-mark'), 'icon_uncovered')   # before: nothing open, and Water was not asked
        self.assertIsNone(self.ask(BOTH, {'--total-combos': '6+', '--clear-all': 'w'}, name='combo-side-mark'))
        self.assertTrue(rules._slot(side, FLOOR))   # the same entry is about a combo floor in the slot
        # an entry that is about the slot decides, as before (and as the tools read a named defender)
        self.assertTrue(rules._slot(rules.entry_of('tsukuyomi'), dark))
        self.assertIsNone(self.ask(dark, {'--first-wave-no': 'd'}, name='tsukuyomi'))
        self.assertIsNone(self.ask(CROSS, {'--first-wave-no': 'l'}, name='move-time-light'))
        self.assertTrue(rules._slot(rules.entry_of('shock-first-no'), reading('first_no:f+shock', '--first-wave-no=f')))
        # every tracked entry against these icons: an entry that is not about the slot never makes the question smaller than `unlisted` does, and each entry is about the slot of its own patterns
        for entry in defender_list.current()['entries']:
            own = {f.partition('=')[0]: f.partition('=')[2] for f in entry['move']['flags'] if f.partition('=')[0] in rules.FLAGS and re.fullmatch(rules.FLAGS[f.partition('=')[0]], f.partition('=')[2])}
            for seen in (five, FIRE, FLOOR, dark, BOTH):
                if not rules._slot(entry, seen):
                    self.assertEqual(self.ask(seen, own, name=entry['key']) is None, self.ask(seen, own, name='unlisted') is None, (entry['key'], seen.label))
            self.assertTrue(any(rules._slot(entry, reading(pattern.replace('*', 'f'))) for pattern in entry['icons'] if not pattern.startswith('*')), entry['key'])

    def test_an_entry_never_asks_for_what_the_app_cannot_send(self):
        for entry in defender_list.current()['entries']:
            lacking = rules.entry_lacks(entry, NONE, {})
            self.assertEqual([f for f in lacking if f.partition('=')[0] not in rules.FLAGS or f.partition('=')[0] in rules.ONE_BOARD], [], entry['key'])
            have = {f.partition('=')[0]: f.partition('=')[2] for f in lacking}
            if all(re.fullmatch(rules.FLAGS[k], v) for k, v in have.items()):   # an entry whose demands all have values: with them the wave lacks nothing
                self.assertEqual(rules.entry_lacks(entry, NONE, have), [], entry['key'])

    def test_the_texts_begin_with_the_sentence_that_the_app_reads(self):
        """`Answers.icon` of the app of work order 132 reads the label and the rule from the start of the text; the three codes keep that start (a named entry has other words: the app then offers nothing)."""
        sentence = re.compile(r'the enemy icon reads `([^`]{1,80})`(?: \(its rule: ([^()]*)\))? and the flags of this wave do not cover it')
        for seen in (UNKNOWN, FLOOR, CROSS, GLASS, BOTH):
            code, text = rules.icon_question(seen, {}, None, None)
            found = sentence.match(text)
            self.assertTrue(found, text)
            self.assertEqual((found[1], found[2]), (seen.label, ' '.join(seen.flags) or None))
            self.assertEqual('icon_read' in text, code == 'icon_unnamed', text)   # the word is offered only where it can answer
        self.assertEqual(rules.icon_question(NONE, {}, None, None), (None, ''))

    def test_each_code_has_its_words_for_the_phone(self):
        codes = {rules.icon_question(seen, {}, None, name)[0] for seen in (UNKNOWN, FLOOR, CROSS) for name in (None, 'shape-loose')} - {None}
        self.assertEqual(codes, set(phone_texts.ICONS))
        for code in codes:
            self.assertEqual(core.phone_text(code), phone_texts.ICONS[code])


class Choices(unittest.TestCase):
    def test_the_entries_that_fit_an_icon(self):
        keys = lambda seen: [c['defender'] for c in rules.defender_choices(seen)]   # noqa: E731
        self.assertEqual(keys(UNKNOWN), [])
        self.assertEqual(keys(FIRE), ['clear-all-shield'])
        self.assertEqual(keys(CROSS), ['clear-all-shield', 'move-time-light'])
        self.assertEqual(keys(FLOOR), ['combo-side-mark', 'combo-shield-8'])
        self.assertEqual(keys(reading('first_no:l', '--first-wave-no=l')), ['first-no-colour'])   # not tsukuyomi: its Dark contradicts the Light of the icon
        self.assertEqual(keys(reading('first_no:d', '--first-wave-no=d')), ['first-no-colour', 'tsukuyomi'])

    def test_a_choice_is_what_session_wave_takes_today(self):
        """Negative, point 3: no choice is a new way in. Its name is a key of the defender list (`_wave_rules` checks the name as before), its flags pass check_flags and name no cell of one
        board, and a placeholder of the list is never sent: it is in `needs`."""
        seen = 0
        for entry in defender_list.current()['entries']:
            for pattern in entry['icons']:
                label = pattern.replace('*', 'f')
                flags = [f'{f.partition("=")[0]}=f' for f in entry['move']['flags'] if f.endswith('=X')]
                for choice in rules.defender_choices(reading(label, *flags)):
                    seen += 1
                    self.assertEqual(set(choice), {'defender', 'names', 'flags', 'needs', 'route'})
                    listed = defender_list.entry(defender_list.current(), choice['defender'])
                    self.assertEqual((defender_list.next_lines(None, choice['defender'])[1], choice['names'], choice['route']), (listed, listed['names'], listed['move']['route']))
                    self.assertEqual(rules.check_flags(choice['flags']), choice['flags'])
                    self.assertFalse(set(choice['flags']) & set(rules.ONE_BOARD))
                    self.assertFalse([v for v in choice['flags'].values() if re.search(r'\b[XNCR]\b', v)], choice)
                    self.assertEqual(set(choice['flags']) | set(choice['needs']), {'--keep' if f.startswith('--first-wave-no=') else f.partition('=')[0] for f in listed['move']['flags']})   # (work order 170: in the form of the panel)
        self.assertGreater(seen, 15)
        fire = rules.defender_choices(FIRE)[0]
        self.assertEqual((fire['flags'], fire['needs']), ({'--clear-all': 'f'}, []))                      # the placeholder X has the colour that the icon gives
        cross = rules.defender_choices(CROSS)[0]
        self.assertEqual((cross['flags'], cross['needs']), ({}, ['--clear-all']))                         # this icon gives no colour: the user sets it
        self.assertEqual(rules.defender_choices(reading('sticky'))[0]['needs'], ['--sticky'])             # an option that the app cannot set
        self.assertEqual([c['needs'] for c in rules.defender_choices(reading('start_end'))], [['--start', '--end']])

    def test_the_shield_rules_are_those_that_the_flags_permit(self):
        """A change of the pattern of --shield-rule (rules.FLAGS, spin.sh) or of special_cells.SHIELD_RULES fails here until the choices follow."""
        pattern = rules.FLAGS['--shield-rule']
        tried = ['clear_all', 'keep_one', 'clear_none', 'floor', 'keep', 'keep:0', *(f'keep:{n}' for n in range(1, 12))]
        permitted = [value for value in tried if re.fullmatch(pattern, value)]
        offered = [c['flags']['--shield-rule'] for c in rules.shield_choices()]
        self.assertEqual(sorted(offered), sorted(set(permitted) - {'keep:1'}))   # keep:1 is keep_one
        self.assertEqual({re.sub(r':\d', ':N', value) for value in offered}, set(special_cells.SHIELD_RULES))
        for choice in rules.shield_choices():
            self.assertEqual(set(choice), {'flags', 'phone'})
            self.assertEqual(rules.check_flags(choice['flags']), choice['flags'])
            self.assertLessEqual(len(choice['phone']), 90)
            self.assertRegex(choice['phone'], r'^[A-Z][^_`{}\n]*\.$')
            self.assertNotIn('--', choice['phone'])
        self.assertEqual([c['flags']['--shield-rule'] for c in rules.shield_choices(3)], ['clear_all', 'keep_one', 'keep:2', 'clear_none'])   # 3 of 3 kept is clear_none
        self.assertEqual([c['flags']['--shield-rule'] for c in rules.shield_choices(1)], ['clear_all', 'keep_one', 'clear_none'])
        self.assertEqual(len(rules.shield_choices(0)), len(rules.shield_choices()))   # a refusal that names no cell: every rule


class Word(unittest.TestCase):
    def test_the_refusals_that_keep_the_word_are_those_of_the_app(self):
        """rules.KEEPS_WORD against the list `KEPT` of the app of work order 132 (Turns.kt, tracked): every code of the service after which the service keeps `icon_read` is one after which that app
        says the word again. So the service never has a word that the app of today took for gone because of an answer that it got."""
        self.assertTrue(set(rules.KEEPS_WORD) <= set(core.PHONE))
        turns = HERE.parent / 'android' / 'app' / 'src' / 'main' / 'kotlin' / 'dev' / 'autospinner' / 'client' / 'session' / 'Turns.kt'
        text = turns.read_text(encoding='utf-8') if turns.is_file() else ''
        if 'val KEPT = setOf(' not in text:
            self.skipTest('the app has no list KEPT any more: compare its new list with rules.KEEPS_WORD by hand')
        kept = set(re.findall(r'"([a-z_]+)"', text[text.index('val KEPT = setOf('):text.index(')', text.index('val KEPT = setOf('))]))
        self.assertGreater(len(kept), 15)
        self.assertEqual(set(rules.KEEPS_WORD) - kept, set())
        self.assertEqual(kept & set(core.PHONE) - set(rules.KEEPS_WORD), set())   # and no code of the service that the app keeps is dropped here without a reason

    def test_the_word_is_dropped_in_one_function(self):
        """Every place of core.py that takes the word away calls `_doubt` (the log says why); `s.icon` is assigned in `wave` and in `_doubt` only."""
        tree = ast.parse(Path(core.__file__).read_text(encoding='utf-8'))
        owners = set()
        for function in ast.walk(tree):
            if isinstance(function, ast.FunctionDef):
                for node in ast.walk(function):
                    targets = node.targets if isinstance(node, ast.Assign) else []
                    names = [t for target in targets for t in (target.elts if isinstance(target, ast.Tuple) else [target])]
                    if any(isinstance(t, ast.Attribute) and t.attr == 'icon' and isinstance(t.value, ast.Name) and t.value.id in ('s', 'self') for t in names):
                        owners.add(function.name)
        self.assertEqual(owners, {'__init__', 'wave', '_doubt'})


if __name__ == '__main__':
    unittest.main()
