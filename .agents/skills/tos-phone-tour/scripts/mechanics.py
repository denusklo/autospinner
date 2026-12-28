"""Work order 75: the rule side of five enemy mechanics (docs/game/mechanics-plan.md a to f), behind the optional wave field `mechanics`.

A wave without the field behaves exactly as before. Nothing here reads the screen: no saved frame exists of any of the five
mechanics, so the values that live on the screen (aura layers, marked runes, flow, spirit layers, enemy attacks) are given by the operator
for ONE move with `turn.py --mech-read key=value,...  --max-turns 1`. Without them turn.py stops with `plan_handoff:<mechanic>:read` and
says what to read. Pure functions, no device imports (a Python first-batch simulator in the model of algorithm.js findComboGroups).

Wave field (all keys optional, at least one):
  aura    {kind: cold|thunder|flame|yin|yang, layers: 5..30 step 5 (entry layers), mark: colour, survival: text (thunder only)}
  flow    {scene: 10922..10927, required: water|fire|wood|light|dark|non-white, casts: [caster attribute, ...], start: white|attribute (the flow on entry; required for casts in wave 2 or later)}
  replace {colour: w|f|g|l|d|h|random}
  l-shield{groups: 1..3, colour: w|f|g|l|d|h (optional), shape: L|T|+ (optional, L)}   L字限盾, T字限盾, 十字限盾 (issue #192)
  spirit  {size: 3|4, colour: w|f|g|l|d|h|any, drain: 1..10 layers per enemy attack}
Solver targets (one per wave): aura (not flame) -> --colour-runes, l-shield -> --l-groups (L) or --shape-groups (T and +), spirit -> --squares (phone/mech-search.js).
"""
import re

NAMES = dict(w='Water', f='Fire', g='Wood', l='Light', d='Dark', h='Heart')
LETTER = {v: k for k, v in NAMES.items()}
ORDER = 'wfgldh'
LONG = {'water': 'w', 'fire': 'f', 'wood': 'g', 'light': 'l', 'dark': 'd', 'heart': 'h'}
COLOUR_RE = r'(?:[wfgldh]|water|fire|wood|light|dark|heart)'
WIDTH, HEIGHT = 6, 5

# ------------------------------------------------------------------------------------------------ the rule texts (quoted, mechanics-plan.md)
AURA = {
    'cold': dict(zh='寒之氣', ids='7849-7854', mark='冰炎印記 7855-7860',
                 quote='「場上符石不能轉化、引爆或移除」「不能額外增加符石」「只能消除首批符石」; mark: 「每回合所有木符石 ⇒ 添加冰炎印記」「每消除 1 粒冰炎印記符石 ⇒ 敵人減少 1 層寒之氣」',
                 rule='only first-batch runes can be cleared: maximise the marked runes in the first batch, no cascade planning'),
    'thunder': dict(zh='雷之氣', ids='7861-7866', mark='除雷印記 7867-7872',
                    quote='「對每個發動攻擊及擊中敵人的成員 ⇒ 造成 1,000,000 點的傷害」; 觸電: 「不能發動主動技能」「不能發動角色符石」',
                    rule='every attacking member takes 1,000,000 damage and gets permanent 觸電: refuse a move without a verified survival plan'),
    'flame': dict(zh='炎之氣', ids='7873-7878', mark='消炎印記 7879-7884',
                  quote='「『數值護盾』、『次數護盾』失效」「敵人無視所有減傷效果和意志技能」「敵人死亡後 ⇒ 消耗召喚師 100% 生命力」',
                  rule='do not kill the enemy until the aura has disappeared (at turn end, not on the last match)'),
    'yin': dict(zh='陰之氣', ids='7407-7412', mark='淨化印記 7413-7418',
                quote='「拘束所有成員：不能發動龍刻脈動、主動技能及龍刻技能」',
                rule='members are bound: no active skill, no gauge, no 龍刻 skill; clear the marked runes by ordinary matches'),
    'yang': dict(zh='陽之氣', ids='7419-7424', mark='淡化印記 7425-7430',
                 quote='「無法對敵人造成傷害、消耗」「敵人回復相等於該傷害、消耗的血量」「敵人不會被附上狀態」',
                 rule='damage is nullified and heals the enemy: save damage skills for the next turn; clear the marked runes'),
}
# NOTE (review 75 L): only the 寒 mark text (冰炎印記 - 木, ES7857) is quoted; that ALL runes of the colour carry the mark is applied to the other four families by analogy,
# and protected at run time by the check marked == board count of the colour (aura:marked_differs_from_board).
# Marked runes: 「每回合所有<colour>符石 ⇒ 添加…印記」 = every rune of the paired colour carries the mark, so the marked count of a turn is the count of that colour.
FLOW_TEXT = ('「進場時，添加白芒脈流；若場上已存有脈流時則不變」「與當前脈流不同屬性的成員 (不包括白芒脈流) ⇒ 不能發動主動技能」「召喚師死亡後 ⇒ 重置為白芒脈流」')
FLOW_SCENES = {
    10922: ('脈流 - 發動技能成員屬性', '「隊伍成員發動主動技能 ⇒ 脈流變為該成員的屬性脈流」'),
    10923: ('脈流 - 發動技能成員以外屬性', 'a casting member sets the flow to an attribute other than its own (which one is not in the quoted text)'),
    10924: ('脈流 - 水、火、木', 'from white: Light/Dark select Water; other casters select the attribute they counter'),
    10925: ('脈流 - 光、暗', 'from white: Water/Fire/Wood select Light; other casters select the attribute they counter'),
    10926: ('脈流 - 五屬', '「脈流會按五屬順序變更」「白芒脈流時，隊伍成員發動主動技能 ⇒ 變為該成員的下一個屬性脈流」'),
    10927: ('脈流 - 隨機屬性', 'a random attribute'),
}
REQUIRED_TEXT = ('ES7935-7940 (脈流 - 弱攻): 「場上有水屬脈流 ⇒ 才能對敵人造成傷害」 (7936); the enemy takes damage only while the field flow matches. '
                 '7935 (非白芒) is read from its title: any flow but white. Unverified on any stage.')
REPLACE_TEXT = ('ES7926 符石佑律: 「進場時、每回合結束時及每次發動主動技能 ⇒ 所有被移除及引爆的符石 ⇒ 以隨機種類符石代替」; ES7920-7925: 以水/火/木/光/暗/心符石代替. '
                'It does NOT say that an ordinary dissolve, conversion or skill rerolls every cell.')
L_TEXT = ('ES7281 L字盾【≥3組】: 「以【L】形首批消除 ≥3 組 5 粒符石 ⇒ 才能對敵人造成傷害 ⇒ 否則敵人承受傷害變為 1」 (7279/7280: one/two; 7284 水, 7287 火, 7290 木, 7293 光, 7296 暗). '
          'L = two arms of 3 runes sharing the elbow (X../X../XXX, 4 rotations); each group one colour, the colours need not differ; cascades and bonus combos do not count. '
          'T字限盾 and 十字限盾 have the same text with 【T】 (three in a row and two more from the middle, 4 rotations) and 【十】 (one rune with four neighbours): the field `shape`.')
SPIRIT_TEXT = ('靈罩: 「以指定【正方 3×3】或【正方 4×4】形首批消除 ≥1 組 9 粒 / 16 粒指定種類符石，增加 1 重『靈罩』(上限 99 重)」; '
               'ES7800-7809: 「每當敵人發動攻擊 ⇒ 扣除 1 重『靈罩』」「當『靈罩』數量為 0 時 ⇒ 扣除召喚師 100% 生命力」 (higher IDs remove more). One layer per turn at most, not one per rune; no initial balance and no grace hit at zero is assumed.')

FIELDS = ('aura', 'flow', 'replace', 'l-shield', 'spirit')
ATTRS = ('water', 'fire', 'wood', 'light', 'dark')
COUNTER = {'water': 'fire', 'fire': 'wood', 'wood': 'water', 'light': 'dark', 'dark': 'light'}   # the attribute that an attribute counters (game rule 水剋火, 火剋木, 木剋水, 光暗互剋)


def letter(value):
    return value if value in NAMES else LONG[value]


class Handoff(Exception):
    """A stop before any touch: turn.py turns it into `plan_handoff:<text>`."""


# ------------------------------------------------------------------------------------------------ schema and validation
def schema(obj, arr, num, string, text):
    """The JSON Schema object of the wave field (stage_plan.py supplies its own builders)."""
    return obj(dict(
        aura=obj(dict(kind=dict(type='string', enum=list(AURA)), layers=num(5, 30), mark=string(COLOUR_RE), survival=text), ['kind', 'layers', 'mark']),
        flow=obj(dict(scene=num(10922, 10927), required=dict(type='string', enum=list(ATTRS) + ['non-white']), casts=arr(dict(type='string', enum=list(ATTRS)), 1), start=dict(type='string', enum=['white'] + list(ATTRS))), []),
        replace=obj(dict(colour=string(r'(?:' + COLOUR_RE + r'|random)')), ['colour']),
        **{'l-shield': obj(dict(groups=num(1, 3), colour=string(COLOUR_RE), shape=dict(type='string', enum=['L', 'T', '+'])), ['groups'])},
        spirit=obj(dict(size=dict(type='integer', enum=[3, 4]), colour=string(r'(?:' + COLOUR_RE + r'|any)'), drain=num(1, 10)), ['size', 'colour', 'drain']),
    ), [])


def targets(mech):
    """The solver targets this field asks for, as a list of names (at most one is allowed)."""
    found = []
    aura = mech.get('aura')
    if aura and aura['kind'] != 'flame':
        found.append('aura')
    if 'l-shield' in mech:
        found.append('l-shield')
    if 'spirit' in mech:
        found.append('spirit')
    return found


def validate(wave, flags, index, kind='pve'):
    """Refuse a wave whose `mechanics` field cannot be played as written (stage_plan.load). FLAGS: the merged solver keys of the wave."""
    mech = wave.get('mechanics')
    if mech is None:
        return
    where = f'Wave {index}: mechanics'
    if kind == 'arena':
        raise ValueError(f'{where}: not supported in an arena plan (the defender is read by defender.py)')
    if not mech:
        raise ValueError(f'{where}: empty (leave the field out)')
    found = targets(mech)
    if len(found) > 1:
        raise ValueError(f'{where}: one solver target per wave ({", ".join(found)} each need their own search)')
    if found:
        extra = sorted(set(flags) - {'max-path', 'beam'})
        if extra:
            raise ValueError(f'{where}: {found[0]} is solved alone; remove the solver keys {", ".join(extra)} (beam and max-path stay allowed, beam is not used)')
    aura = mech.get('aura')
    if aura:
        if aura['layers'] % 5:
            raise ValueError(f'{where}: aura layers are 5, 10, 15, 20, 25 or 30 at entry')
        if aura['kind'] == 'thunder' and not aura.get('survival'):
            raise ValueError(f'{where}: a 雷之氣 wave needs the field survival (the verified survival plan of the members); every attacking member takes 1,000,000 damage')
        if aura['kind'] != 'thunder' and 'survival' in aura:
            raise ValueError(f'{where}: survival belongs to the thunder aura')
        if aura['kind'] == 'yin' and wave.get('skills_to_use'):
            raise ValueError(f'{where}: 陰之氣 binds every member (no active skill): skills_to_use must be empty')
    flow = mech.get('flow')
    if flow is not None:
        if 'scene' not in flow and 'required' not in flow:
            raise ValueError(f'{where}: flow needs scene or required')
        if 'casts' in flow:
            if 'scene' not in flow:
                raise ValueError(f'{where}: casts need the scene (WS10922 to 10927)')
            if wave['mode'] == 'ordinary':
                raise ValueError(f'{where}: planned casts need mode agent (the fast loop casts no active skill)')
            # 「進場時，添加白芒脈流；若場上已存有脈流時則不變」: white on entry only when no flow exists, and a flow of an earlier wave can still be on
            if index > 1 and 'start' not in flow:
                raise ValueError(f'{where}: casts in wave {index} need flow.start (the flow of the earlier wave may still be on; the operator reads it before the first cast)')
            flow_plan(flow['scene'], flow['casts'], flow.get('start', 'white'))
        elif 'start' in flow:
            raise ValueError(f'{where}: flow.start belongs to planned casts')
    if 'spirit' in mech and 'aura' in mech:
        raise ValueError(f'{where}: spirit and aura both need the reading `layers` (two different counters): one wave, one counter')


# ------------------------------------------------------------------------------------------------ flow rules (b, d)
def next5(attr):
    return ATTRS[(ATTRS.index(attr) + 1) % 5]


def may_cast(flow, caster):
    """「與當前脈流不同屬性的成員 (不包括白芒脈流) ⇒ 不能發動主動技能」: white is neutral, otherwise only the flow's attribute."""
    return flow == 'white' or flow == caster


def flow_after(scene, flow, caster):
    """(flow after a cast by CASTER, how sure) with how sure in 'text' (quoted), 'inferred', 'unknown' (read it again)."""
    if scene == 10922:
        return caster, 'text'
    if scene == 10923:
        return None, 'unknown'
    if scene == 10924:
        return ('water' if caster in ('light', 'dark') else COUNTER[caster]), ('text' if flow == 'white' else 'inferred')
    if scene == 10925:
        return ('light' if caster in ('water', 'fire', 'wood') else COUNTER[caster]), ('text' if flow == 'white' else 'inferred')
    if scene == 10926:
        return (next5(caster) if flow == 'white' else next5(flow)), ('text' if flow == 'white' else 'inferred')
    if scene == 10927:
        return None, 'unknown'
    raise ValueError('unknown scene')


def flow_plan(scene, casts, start='white'):
    """Steps [(caster, flow_before, flow_after, sure)] of the planned casts. A caster that the flow does not allow, or a cast after a flow that is
    not predictable (10923, 10927), is refused: such a plan needs a reading between the casts (handoff)."""
    flow, steps = start, []
    for i, caster in enumerate(casts, 1):
        if flow is None:
            raise ValueError(f'cast {i}: the flow after cast {i - 1} is not predictable in scene {scene}; read it and plan again')
        if not may_cast(flow, caster):
            raise ValueError(f'cast {i}: a {caster} member cannot cast while the flow is {flow}')
        after, sure = flow_after(scene, flow, caster)
        steps.append((caster, flow, after, sure))
        flow = after
    return steps


def required_ok(required, flow):
    return flow != 'white' if required == 'non-white' else flow == required


# ------------------------------------------------------------------------------------------------ first-batch model (same model as algorithm.js findComboGroups)
def first_groups(types):
    """Combo groups of a 30 letter board (row-major, None = empty): [(colour, [index, ...])]: runs of 3+ in a row or column, merged when connected."""
    marked = [False] * 30
    for y in range(HEIGHT):
        x = 0
        while x < WIDTH:
            c = types[y * WIDTH + x]
            end = x + 1
            while c is not None and end < WIDTH and types[y * WIDTH + end] == c:
                end += 1
            if c is not None and end - x >= 3:
                for i in range(x, end): marked[y * WIDTH + i] = True
            x = end
    for x in range(WIDTH):
        y = 0
        while y < HEIGHT:
            c = types[y * WIDTH + x]
            end = y + 1
            while c is not None and end < HEIGHT and types[end * WIDTH + x] == c:
                end += 1
            if c is not None and end - y >= 3:
                for i in range(y, end): marked[i * WIDTH + x] = True
            y = end
    seen, groups = set(), []
    for start in range(30):
        if not marked[start] or start in seen:
            continue
        colour, stack, cells = types[start], [start], []
        seen.add(start)
        while stack:
            i = stack.pop(); cells.append(i)
            x, y = i % WIDTH, i // WIDTH
            for j in ((i + 1) if x + 1 < WIDTH else -1, (i - 1) if x else -1, (i + WIDTH) if y + 1 < HEIGHT else -1, (i - WIDTH) if y else -1):
                if j >= 0 and marked[j] and j not in seen and types[j] == colour:
                    seen.add(j); stack.append(j)
        groups.append((colour, sorted(cells)))
    return groups


def replay(types, path):
    """The board after the drag along PATH ((x, y) cells): the touched rune swaps with each cell it passes."""
    flat = list(types)
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        a, b = ay * WIDTH + ax, by * WIDTH + bx
        flat[a], flat[b] = flat[b], flat[a]
    return flat


def _norm(cells):
    xs, ys = [i % WIDTH for i in cells], [i // WIDTH for i in cells]
    return tuple(sorted((x - min(xs), y - min(ys)) for x, y in zip(xs, ys)))


def _rotations(shape):
    out, cur = set(), shape
    for _ in range(4):
        out.add(tuple(sorted(cur)))
        cur = [(-y, x) for x, y in cur]
        mx, my = min(x for x, _ in cur), min(y for _, y in cur)
        cur = [(x - mx, y - my) for x, y in cur]
    return out


L_SHAPES = _rotations([(0, 0), (0, 1), (0, 2), (1, 2), (2, 2)])   # X.. / X.. / XXX
FIVES = {'L': L_SHAPES, 'T': _rotations([(0, 0), (1, 0), (2, 0), (1, 1), (1, 2)]), '+': _rotations([(1, 0), (0, 1), (1, 1), (2, 1), (1, 2)])}   # issue #192: the shapes of five runes of a shield
SQUARES = {k: {tuple(sorted((x, y) for y in range(k) for x in range(k)))} for k in (3, 4)}


def shape_groups(types, shapes, colour=None):
    """First-batch groups whose cell set is exactly one of SHAPES (normalised cell tuples), of COLOUR (letter) when given."""
    return [(c, cells) for c, cells in first_groups(types) if (colour is None or c == colour) and _norm(cells) in shapes]


def l_groups(types, colour=None):
    return shape_groups(types, L_SHAPES, colour)


def square_groups(types, size, colour=None):
    return shape_groups(types, SQUARES[size], colour)


def colour_count(types, colour):
    return sum(len(cells) for c, cells in first_groups(types) if c == colour)


def cascade(types, fill=None):
    """Dissolve the first batch of TYPES, drop the runes, fill the emptied top cells with FILL (a colour letter) and repeat.
    Returns [combos of wave 1, of wave 2, ...]; with FILL None only the first wave (what falls in is not known)."""
    board, waves = list(types), []
    while True:
        groups = first_groups(board)
        if not groups:
            return waves
        waves.append(len(groups))
        if fill is None:
            return waves
        for _, cells in groups:
            for i in cells: board[i] = None
        for x in range(WIDTH):
            column = [board[y * WIDTH + x] for y in range(HEIGHT) if board[y * WIDTH + x] is not None]
            column = [fill] * (HEIGHT - len(column)) + column
            for y in range(HEIGHT): board[y * WIDTH + x] = column[y]
        if len(waves) > 20:
            return waves


def types_of(labels):
    """The 30 colour letters of 30 labels (`Water`, ...); a label with a mark suffix is refused."""
    if len(labels) != 30 or any(label not in LETTER for label in labels):
        raise ValueError('Expected 30 plain colour labels')
    return [LETTER[label] for label in labels]


# ------------------------------------------------------------------------------------------------ operator readings
READ_RE = r'[a-z-]+=[a-z0-9-]+(?:,[a-z-]+=[a-z0-9-]+)*'
READ_KEYS = {'layers': (0, 99), 'marked': (0, 30), 'attacks': (0, 9)}
READ_WORDS = {'survives': ('yes',), 'flow': ('white',) + ATTRS}


def parse_read(text):
    """`layers=7,marked=8,flow=white` -> dict; unknown keys and out-of-range values are refused."""
    if text is None:
        return {}
    if not re.fullmatch(READ_RE, text, re.ASCII):
        raise ValueError('--mech-read: write key=value pairs joined by commas, e.g. layers=7,marked=8')
    out = {}
    for pair in text.split(','):
        key, _, value = pair.partition('=')
        if key in out:
            raise ValueError('--mech-read: repeated key ' + key)
        if key in READ_KEYS:
            low, high = READ_KEYS[key]
            if not value.isdigit() or not low <= int(value) <= high:
                raise ValueError(f'--mech-read: {key} must be a number from {low} to {high}')
            out[key] = int(value)
        elif key in READ_WORDS:
            if value not in READ_WORDS[key]:
                raise ValueError(f'--mech-read: {key} must be one of {", ".join(READ_WORDS[key])}')
            out[key] = value
        else:
            raise ValueError('--mech-read: unknown key ' + key)
    return out


def needs(mech):
    """{key: what the operator reads} for the readings that this wave needs (empty = nothing to read)."""
    out = {}
    aura = mech.get('aura')
    if aura:
        out['layers'] = f'the layer numeral on the {AURA[aura["kind"]]["zh"]} badge of the enemy'
        if aura['kind'] != 'flame':
            out['marked'] = f'the number of runes that carry the {AURA[aura["kind"]]["mark"].split()[0]} (all runes of the colour {NAMES[letter(aura["mark"])]} are expected)'
        if aura['kind'] == 'thunder':
            out['survives'] = 'yes only if every member that attacks survives 1,000,000 damage and may take 觸電 (the survival plan: ' + aura['survival'] + ')'
    flow = mech.get('flow')
    if flow and 'required' in flow:
        out['flow'] = 'the current field flow (white, water, fire, wood, light or dark) on the scene panel (SKI1598)'
    spirit = mech.get('spirit')
    if spirit:
        out['layers'] = 'the 靈罩 layer counter of the player'
        out['attacks'] = 'the number of enemy attacks that come after this move (enemy CD)'
    return out


def read_text(mech):
    return '; '.join(f'{k}= {v}' for k, v in needs(mech).items())


def label_of(mech):
    """The mechanic that asks for a reading (the name in `plan_handoff:<mechanic>:read`)."""
    return next((m for m in ('aura', 'spirit', 'flow') if m in mech and needs(mech)), 'mechanics')


def note(wave):
    """Text for a handoff line of a wave with a mechanics field: what the rules say."""
    mech = wave.get('mechanics')
    if not mech:
        return ''
    parts = []
    flow = mech.get('flow')
    if flow and 'scene' in flow:
        parts.append(f'flow WS{flow["scene"]} {FLOW_SCENES[flow["scene"]][0]}')
        if 'casts' in flow:
            parts.append(f'start flow {flow.get("start", "white")} (read the field flow before the first cast)')
            parts.append('casts ' + ', '.join(f'{c}: {b}->{a or "?"}' for c, b, a, _ in flow_plan(flow['scene'], flow['casts'], flow.get('start', 'white'))))
    if flow and 'required' in flow:
        parts.append('required flow ' + flow['required'])
    for key in ('aura', 'l-shield', 'spirit', 'replace'):
        if key in mech:
            parts.append(key + (f' {mech[key]["shape"]}' if key == 'l-shield' and mech[key].get('shape', 'L') != 'L' else ''))
    return ' [mechanics: ' + '; '.join(parts) + ']'


# ------------------------------------------------------------------------------------------------ one turn
class Turn:
    """What the mechanics of a wave mean for ONE move: extra solver flags, flags to drop, rule texts, post-plan checks."""

    def __init__(self, mech, reading, labels=None):
        self.mech, self.reading, self.labels = mech, reading, labels
        self.flags, self.rules, self.target = [], [], None
        self.drop = ()
        self._build()

    # -- before the plan
    def _build(self):
        mech, read = self.mech, self.reading
        missing = [k for k in needs(mech) if k not in read]
        if missing:
            raise Handoff(f'{label_of(mech)}:read: read {read_text(mech)}; then run turn.py with --max-turns 1 --mech-read ' + ','.join(f'{k}=..' for k in needs(mech)) +
                          ' (no on-screen reader exists for these values: no saved frame)')
        aura = mech.get('aura')
        if aura:
            self._aura(aura)
        flow = mech.get('flow')
        if flow:
            self._flow(flow)
        if 'l-shield' in mech:
            shield = mech['l-shield']
            colour = f',{letter(shield["colour"])}' if 'colour' in shield else ''
            shape = shield.get('shape', 'L')
            self.flags.append(f'--l-groups={shield["groups"]}{colour}' if shape == 'L' else f'--shape-groups={shape},{shield["groups"]}{colour}')
            self.target = 'l-shield'
            self.rules.append(f'l-shield({"" if shape == "L" else f"shape={shape},"}groups>={shield["groups"]}{"," + NAMES[letter(shield["colour"])] if "colour" in shield else ""},first_batch_only'
                              + (',L=3+3_arms)' if shape == 'L' else ')'))
        if 'spirit' in mech:
            self._spirit(mech['spirit'])
        if 'replace' in mech:
            self.rules.append('replace(colour=' + (mech['replace']['colour'] if mech['replace']['colour'] == 'random' else NAMES[letter(mech['replace']['colour'])]) + ',estimate_only)')
        if self.flags:
            self.drop = ('beam', 'max-path')   # not part of a mechanic search; max-path stays the cap of the route (turn.py move_limit)

    def _aura(self, aura):
        read, kind = self.reading, aura['kind']
        layers = read['layers']
        zh = AURA[kind]['zh']
        if kind == 'thunder' and read.get('survives') != 'yes':
            raise Handoff(f'aura:thunder_survival_unverified: {AURA["thunder"]["rule"]}')
        if kind == 'flame':
            if layers > 0:
                raise Handoff(f'aura:flame_kill_risk: {zh} has {layers} layer(s) left; {AURA["flame"]["rule"]}; this loop cannot bound the damage of a move')
            self.rules.append('aura(flame,layers=0,no_aura_rule)')
            return
        mark = letter(aura['mark'])
        if self.labels is not None:
            on_board = sum(1 for label in self.labels if LETTER.get(label) == mark)
            if on_board != read['marked']:
                raise Handoff(f'aura:marked_differs_from_board: you read {read["marked"]} marked runes, the board has {on_board} {NAMES[mark]} runes '
                              f'(the mark is added to ALL runes of its colour each turn); read the marks again')
        marked = read['marked']
        if layers == 0 or marked == 0:
            self.rules.append(f'aura({kind},layers={layers},marked={marked},no_target)')
            return
        cap = min(layers, marked)
        self.flags.append(f'--colour-runes={mark},{cap}')
        self.target = 'aura'
        extra = {'cold': 'first_batch_only', 'yin': 'no_actives', 'yang': 'no_damage_skills'}.get(kind, 'first_batch_target')
        self.rules.append(f'aura({kind},layers={layers},marked={marked},target={mark}>={cap},{extra})')

    def _flow(self, flow):
        parts = []
        if 'required' in flow:
            now = self.reading['flow']
            if not required_ok(flow['required'], now):
                raise Handoff(f'flow:required_flow_not_matching: the enemy takes damage only while the flow is {flow["required"]}, the field shows {now}: a drag now deals no damage; '
                              f'change the flow with an active skill (agent wave) first')
            parts.append(f'required={flow["required"]},now={now},ok')
        if 'scene' in flow:
            parts.append(f'WS{flow["scene"]},drag_unrestricted')
        self.rules.append('flow(' + ','.join(parts) + ')')

    def _spirit(self, spirit):
        read = self.reading
        colour = None if spirit['colour'] == 'any' else letter(spirit['colour'])
        self.flags.append(f'--squares={spirit["size"]},{colour or "a"}')
        self.target = 'spirit'
        layers, attacks = read['layers'], read['attacks']
        best = min(99, layers + 1) - attacks * spirit['drain']
        if best <= 0:
            raise Handoff(f'spirit:forecast_zero: layers {layers} (+1 if a square is made) minus {attacks} attack(s) x {spirit["drain"]} = {best}; '
                          f'at zero layers the summoner loses 100% HP: do not rely on a result at or below 0')
        self.rules.append(f'spirit(size={spirit["size"]},layers={layers},attacks={attacks},drain={spirit["drain"]},target={"any" if colour is None else NAMES[colour]})')

    # -- after the plan
    def check(self, path, labels, text, record=None):
        """Verify the planned route against the rules on an independent replay; return the rule texts for STATUS. Raises Handoff."""
        types = types_of(labels)
        after = replay(types, path)
        rules = list(self.rules)
        mech = self.mech
        if 'l-shield' in mech:
            shield = mech['l-shield']
            colour = letter(shield['colour']) if 'colour' in shield else None
            shape = shield.get('shape', 'L')
            hits = shape_groups(after, FIVES[shape], colour)
            if len(hits) < shield['groups'] or not re.search(rf'^\[TOS\] {"L" if shape == "L" else "SHAPE"}_GROUPS_RESULT={len(hits)}/{shield["groups"]} ok$', text, re.M):
                raise Handoff(f'l-shield:plan_unverified: the replay of the route shows {len(hits)} {shape} group(s), {shield["groups"]} needed, or the solver log does not say ok')
            rules[self._index('l-shield', rules)] = f'l-shield({"" if shape == "L" else f"shape={shape},"}groups={len(hits)}/{shield["groups"]},first_batch_only,ok)'
        aura = mech.get('aura')
        if aura and self.target == 'aura':
            mark = letter(aura['mark'])
            n = colour_count(after, mark)
            m = re.search(r'^\[TOS\] COLOUR_RUNES_RESULT=\w+:(\d+)/(\d+) ok$', text, re.M)
            if not m or int(m[1]) != n or n < 3:
                raise Handoff(f'aura:plan_unverified: the replay shows {n} {NAMES[mark]} runes in the first batch, the solver log says {m[1] if m else "nothing"}')
            rules[self._index('aura', rules)] += f'[plan={n}]'
            self.predicted = n
        if 'spirit' in mech:
            spirit = mech['spirit']
            colour = None if spirit['colour'] == 'any' else letter(spirit['colour'])
            hits = square_groups(after, spirit['size'], colour)
            earned = 1 if hits else 0
            if not re.search(rf'^\[TOS\] SQUARES_RESULT={len(hits)}/1 ok$', text, re.M) or not hits:
                raise Handoff('spirit:plan_unverified: the replay of the route shows no exact first-batch square of the required size and colour')
            layers, attacks = self.reading['layers'], self.reading['attacks']
            forecast = min(99, layers + earned) - attacks * spirit['drain']
            if forecast <= 0:
                raise Handoff(f'spirit:forecast_zero: {layers} + {earned} - {attacks}x{spirit["drain"]} = {forecast}')
            rules[self._index('spirit', rules)] = (f'spirit(size={spirit["size"]},earned={earned},layers={layers},attacks={attacks},drain={spirit["drain"]},forecast={forecast},unverified_live)')
            self.forecast = forecast
        if 'replace' in mech:
            colour = mech['replace']['colour']
            if colour == 'random':
                rules[self._index('replace', rules)] = 'replace(random,no_estimate)'
            else:
                fill = letter(colour)
                waves = cascade(after, fill)
                first = waves[0] if waves else 0
                second = waves[1] if len(waves) > 1 else 0
                rules[self._index('replace', rules)] = (f'replace(colour={NAMES[fill]},first={first},second_batch_est={second},cascade_total_est={sum(waves)},'
                                                         f'assumes_top_cells_filled_with_{NAMES[fill]},unverified)')
        if record is not None:
            record['plan_rule'] = ';'.join(rules)
        self.rules = rules
        return rules

    @staticmethod
    def _index(name, rules):
        return next(i for i, r in enumerate(rules) if r.startswith(name + '('))


def prepare(mech, reading, labels=None):
    """The Turn of a wave's mechanics field with the operator's READING (dict from parse_read) and the labels of the board when known."""
    return Turn(mech, reading, labels)


def inspection_needed(mech):
    """True when the board labels are needed BEFORE the plan (the marked count is compared with the board)."""
    aura = mech.get('aura')
    return bool(aura and aura['kind'] not in ('flame',))


def rule_suffix(record):
    rule = record.get('plan_rule')
    return f' plan_rule={rule}' if rule else ''


def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--rules', action='store_true', help='print the quoted rule texts')
    a = p.parse_args()
    if a.rules:
        for k, v in AURA.items():
            print(f'aura {k} {v["zh"]} {v["ids"]} + {v["mark"]}: {v["quote"]}\n  -> {v["rule"]}')
        print('flow:', FLOW_TEXT)
        for k, (name, t) in FLOW_SCENES.items():
            print(f'  WS{k} {name}: {t}')
        print('required flow:', REQUIRED_TEXT)
        print('replace:', REPLACE_TEXT)
        print('l-shield:', L_TEXT)
        print('spirit:', SPIRIT_TEXT)


if __name__ == '__main__':
    main()
