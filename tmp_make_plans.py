"""Scratch generator for plans/diva-hell.json and plans/gods-rift-nightmare.json (work order 89). Not tracked."""
import json
from pathlib import Path

OUT = Path('.agents/skills/tos-phone-tour/plans')
GN = 'phone/screenshots/arena-task/GODS-NIGHT-REPORT.md'
DH = 'phone/screenshots/arena-task/DIVA-HELL-REPORT.md'
RS = 'phone/screenshots/arena-task/DIVA-HELL-RUNSHEET.md'

PA = '士道 -> 聖潔約會'
SD, KILL, ICE, DATA = '聖潔約會', '鏖殺公', '冰結傀儡', '數據解析'


def cast(active, target, note=None):
    c = {'active': active, 'target': target}
    if note:
        c['note'] = note
    return c


def move(bar, casts, hearts, launch, route='two-phase', solver=None, kills=False, expect='', target=100, flags=None, hand=None, note=None):
    m = {'bar': bar, 'casts': casts, 'hearts': hearts, 'target': target, 'launch': launch, 'route': route, 'solver': solver or {}, 'kills': kills, 'expect': expect}
    if flags:
        m['launch_flags'] = flags
    if hand:
        m['hand'] = hand
    if note:
        m['note'] = note
    return m


def bar(n, hp, enemies, hits, skills, danger=None, note=None):
    b = {'bar': n, 'hp_trillions': hp, 'enemies': enemies, 'hits': hits, 'skills': skills}
    if danger:
        b['danger'] = danger
    if note:
        b['note'] = note
    return b


def wave(n, enemies, skills, note, heart, mode='agent'):
    return {'wave': n, 'enemies': enemies, 'skills': [{'id': None, 'rule': s} for s in skills], 'mode': mode, 'solver': {}, 'min_hp_percent': 50,
            'untouchable': [], 'skills_to_use': [], 'note': note, 'heart': heart}


ONE = {'min_groups': 1, 'tap_short_max': 3}
BASE = ['--touch-two-phase', '--touch-hearts 0:a,1:b,5:c', '--touch-target 100', '--touch-steps 120']

# ------------------------------------------------------------------------------------------------------------------ 為歌姬獻上喝采 地獄級
diva_stop = [
    '悸動 under 50 before a cast: stop.',
    'Exit 3, 4 or 5 of a drag, or no reaction: stop, inspect, never resend.',
    'A skill dialog is open after a move: press 取消.',
    'Fewer hits than planned on a wave that must die in this move (W3, W6, a frozen bar): stop and report, do not move again.',
    'W6 alive after an enemy 90% attack: no kill attempt at low HP; heal first (Hearts, 冰結傀儡 RCV x4) and kill only at gauge 0 or less.',
    'launched=n below the planned launches (still_charged lists the slots): read the banner, tell the commander; the tool never retries a tap.',
]
diva = {
    'version': 1, 'id': 'diva-hell', 'kind': 'pve', 'name': '為歌姬獻上喝采 地獄級 (team 1-29 + official 十香, 7 waves, cleared 2026-12-15 in 14 moves)',
    'path': ['心動之約', '古神遺跡', '為歌姬獻上喝采', '地獄級'], 'cost': {'stamina': 50, 'coins': 0, 'tickets': 0},
    'team': '1-29 四糸乃, 四糸乃, 琴里, 令音, 士道 (unchanged)', 'helper': 'Official 公主 ‧ 夜刀神十香 (dialog name read; 系列 約會大作戰 filter)',
    'sources': [RS, DH, 'phone/screenshots/arena-task/DIVA-PLAN.md', 'phone/screenshots/diva/STAGE-INFO.md', 'phone/screenshots/gods-night/b/ (plans m90..m103, refs, actions.log)', 'docs/game/touch-route.md', 'docs/game/enemy-skills.md'],
    'preview': ['The user enters the stage (50 stamina) and presses 確定; the operator plays. Before any input: team and helper against the profile, the 悸動 number (50 or more), 關卡資訊 (gear, 關卡資訊, open the waves, close with 取消, never 離開戰鬥): the W1 label (random) and the W3 enemy (夢魘 ‧ 時崎狂三 or 華霜婷).'],
    'defaults': {}, 'team_profile': '1-29',
    'engine': {
        'entry': ['Team: five portraits of the profile 1-29 plus 十香; her dialog shows 鏖殺公 EP 10, 最後之劍 and EP 100/100; close with 取消.',
                  'Read the 悸動 number under the enemy: 50 or more (it was 50, then 55).',
                  '關卡資訊 > open the waves: note the W1 label and the W3 variant; close with 取消 (785,2159).'],
        'base_flags': BASE, 'gauge_min': 50, 'stop': diva_stop,
        'hand': ['Position frames (yellow corners) on a badge board and GO/END with a badge: the gate decides; a refusal names the state and the cells (hand-off: frame, rows, framed and badged cells, plan file, launch flags).'],
        'never': ['The 龍刻 dial.', '離開戰鬥.', 'Stones or a revive.', 'BACK on a result screen.', 'A resend after a timeout.'],
        'after_clear': ['Game buttons only, read every screen: new-card page tap (540,300); SKILL LV UP, 刷新個人紀錄, 成就達成 tap (540,1800) each; 戰鬥結算 read, then 返回選單 (90,2160); the stage list; back arrow (105,290) x2; 獲得任務獎賞 dialog: 確定; a mission page: close with X (980,95), claim nothing; never BACK first.'],
    },
    'waves': [],
}
W = diva['waves']
W.append(wave(1, ['體鳴清脆 ‧ 鐵片琴'], ['【攻前盾】 no damage until its first attack: 攻略 lands on turn 1 (phone-proven).', '【暗連擊零化】 a Dark first batch = team ATK 0 and extra hits: no Dark in the first batch.', '【符石轉暗】 every turn end: runes of the marked position type become Dark.'],
              'RANDOM first wave (4 portraits, same stats, only the label differs). 276兆, 3 hits. Run 2026-12-15 m90.',
              {'variants': [{'label': '連鎖龍紋 (2026-12-15)', 'enemies': ['體鳴清脆 ‧ 鐵片琴'], 'rules': ['276兆, 攻前盾, 暗連擊零化, 符石轉暗, 無法控制']},
                            {'label': '鏡像龍力 / 落影龍璃 / others (seen in the pool row)', 'enemies': ['體鳴清脆 ‧ 鐵片琴'], 'rules': ['same stats and rows: read the label, the plan is the same']}],
               'bars': [bar(1, 276, 1, 3, ['攻前盾', '暗連擊零化', '符石轉暗', '無法控制'])],
               'moves': [move(1, [cast(SD, 'column taps 0,0,1,1,5 at y=1692, x=90+180*col')], '200/200/100', [1, 2, 6], solver={'first-wave-no': 'd'}, kills=True,
                              expect='W1 dead in 1 move (board w w h h h d x5, hearts 200/200/100 -> banner 300兆)',
                              hand=['position frames at 0,4 and 5,4 made the gate refuse (GuardRefusal 5,4:Dark+): the commander sent m90 with position allowances (work order 89 item 4 opens it for the answered state).'])],
               'hand': ['The gate refuses a board with position frames until item 4 of work order 89 is proven on the phone.'], 'stop': []}))
W.append(wave(2, ['萌龍響樂 ‧ 卑彌呼'], ['Bar 1: 20 次受擊護盾 - 暗, 減傷抗性, 反擊 100%, 防禦崩壞 (counter 821k per move and attack 821k per turn, both ignore 意志).', 'Bar 2: 全版消除盾, 符石轉換, 首消 >=10 組盾 and the 100 percent line: its first attack ends the run.'],
              'Two bars: 327兆 (4 hits) and 363兆 (4 hits). Bar 2 appears without attacking; 冰結傀儡 gives 2 safe moves.',
              {'bars': [bar(1, 327, 1, 4, ['反擊 100%', '防禦崩壞'], ['counter 821k per move + attack 821k per turn: HP must stay above; Hearts in the first batch heal']),
                        bar(2, 363, 1, 4, ['100 percent line', '全版消除盾', '首消 >=10 組盾'], ['its first attack ends the run: freeze it before the first move'])],
               'moves': [move(1, [cast(SD, 'column taps 0,0,1,1,5')], '200/200/100', [1, 2, 6], solver={'first-wave-no': 'd,w', 'first-combos': '3+'}, expect='~27兆 left on bar 1; 悸動 50 -> 55; HP stayed full', note='Hearts first in the first batch: the heal comes before the counter.'),
                         move(1, [], '0/0/0', [1], solver={'first-wave-no': 'd,w,f,g,l'}, kills=True, flags={'min_groups': 1}, expect='bar 1 dead; bar 2 appears, no attack in that turn', note='Hearts-only first batch.'),
                         move(2, [cast(ICE, '四糸乃 A (EP 4 of 12, icon 2)', 'before the first move of bar 2')], '0/100/100', [1, 2, 6], solver={'first-combos': '3+'}, expect='~63兆 left, freeze 1 of 2 moves', note='Bank: slots 2 and 6 were kept charged by m92.'),
                         move(2, [], '0/0/0', [1], kills=True, flags={'min_groups': 1}, expect='bar 2 dead inside the 2 frozen moves (100 percent line)')],
               'hand': [], 'stop': ['Bar 2 alive after the 2 frozen moves: stop and tell the commander.']}))
W.append(wave(3, ['夢魘 ‧ 時崎狂三 or 孤寂心 ‧ 華霜婷 (variant)'], ['Both variants: 首消 23 粒數盾 - 反擊 (a first batch under 23 runes counters once per missing rune), 消暗禁咒, 無法控制.', '夢魘 ‧ 時崎狂三: 魂暈 after its first attack. 華霜婷: 隱身 (does not stop 攻略).'],
              '282兆, 3 hits, MUST die in its first move (魂暈 / 11+ counters). 鏖殺公 makes a 30-rune board: no counter, no attack.',
              {'variants': [{'label': '夢魘 ‧ 時崎狂三 (2026-12-15)', 'enemies': ['夢魘 ‧ 時崎狂三'], 'rules': ['282兆, 魂暈 after its first attack, 首消23粒數盾-反擊, 消暗禁咒, 無法控制'], 'must_die_in_move': 1},
                            {'label': '孤寂心 ‧ 華霜婷', 'enemies': ['孤寂心 ‧ 華霜婷'], 'rules': ['282兆, 隱身 (not stopping 攻略), 首消23粒數盾-反擊, 消暗禁咒, 無法控制'], 'must_die_in_move': 1}],
               'bars': [bar(1, 282, 1, 3, ['首消 23 粒數盾 - 反擊', '消暗禁咒', '無法控制'], ['11+ counters x 727k = death if the first batch has under 23 runes'])],
               'moves': [move(1, [cast(KILL, 'a NON-Dark rune (Water used)')], '0/0/0', [1, 2, 6], kills=True, flags=ONE, expect='dead in its first move: no counter, no attack, no 魂暈 (m95: 30 Water, banner 300兆)',
                              note='If only 2 can launch: do not move, tell the commander.')],
               'hand': [], 'stop': ['Fewer than 3 hits landed: stop and report.']}))
W.append(wave(4, ['邦德思基', '邦德思基'], ['能力繼承: one 攻略 hit lands on every enemy, both die together.', '全消光盾 / 全消暗盾, 反首消暗 / 光符石盾 - 反擊, 防禦崩壞 (mirror on the right one).'],
              '196兆 each, 2 hits (AoE). No Light or Dark in the first batch.',
              {'bars': [bar(1, 196, 2, 2, ['能力繼承', '全消光盾', '反首消暗符石盾 - 反擊', '防禦崩壞'], note='hp is the HP of each enemy')],
               'moves': [move(1, [], '0/0/0', [1, 2], solver={'first-wave-no': 'd,l', 'first-combos': '2+'}, kills=True, expect='both dead together (m96)')], 'hand': [], 'stop': []}))
W.append(wave(5, ['空靈音色 ‧ 言洛語'], ['起結有序 - 光: start on GO (green swirl), end on END (red swirl) or ATK 0.', '轉化符石技能無效, 首消不同種類盾 - 5 組, 愈攻愈強 (25% attack, ignores 意志).'],
              '295兆, 3 hits. GO 0,0 / END 0,1 today (read them). --touch-two-phase refuses pins: use --touch-route with --start/--end.',
              {'bars': [bar(1, 295, 1, 3, ['起結有序 - 光', '轉化符石技能無效', '愈攻愈強'])],
               'moves': [move(1, [], '0/0/0', [1, 2, 6], route='touch-route', solver={'first-combos': '3+'}, kills=True,
                              expect='dead in 1 move (m97: 117 of 120 cells, first batch 4 combos)', note='--touch-route --touch-hearts 0:0,1:0,5:c --touch-target 100 --touch-steps 120 --first-combos=3+ --start GO --end END')],
               'hand': ['GO and END cells: item 6 of work order 89 (badge board) opens the gate only on the proof named in the report.'], 'stop': []}))
W.append(wave(6, ['魅魔奏音 ‧ 艾莉亞'], ['深淵滅 300%: every Light rune cleared -10%, every Dark +10%; on a KILL it costs our HP by the gauge. 暗之佑律: removed runes become Dark.', '嗜血屠刀 90%: its attack takes 90% HP (ignores 意志). 無法控制.'],
              '304兆 = 3 launches + ~29兆 normal damage (令音 ATK x3). Must die in ONE move at full HP with an all-Light first batch.',
              {'bars': [bar(1, 304, 1, 3, ['深淵滅 300%', '暗之佑律', '嗜血屠刀 90%'], ['a kill at gauge over the HP percent = GAME OVER', 'a Dark rune in the first batch raises the gauge'],
                            'hits is the number of launches; the 4th 100兆 is the normal damage of 令音 ATK x3')],
               'moves': [move(1, [cast(DATA, 'first and only use (CD 0 at entry)'), cast(KILL, 'a plain LIGHT rune; check 30 Light, no shield-shaped or Dark cell')], '0/0/0', [2, 1, 6], kills=True, flags=ONE,
                              expect='banner 3 x 100兆 + normal; gauge -300% after the 30-Light batch; kill costs 0 (m99). m98 landed 2 of 3 launches (banner 200兆): then cast 鏖殺公 on a plain Light rune again and move once more',
                              note='Surest members first: 2,1,6.')],
               'hand': [], 'stop': ['Hits fewer than planned: stop and report (m98).', 'No kill attempt at low HP after the 90% attack: heal first.']}))
W.append(wave(7, ['歌姬 ‧ 誘宵美九'], ['Bar 1: 力的印記 - 暗, 反首消光符石盾 - 反擊, 回復顛倒 (Hearts hurt), 無法控制.', 'Bar 2: 首攻 CD1, 首消相同種類盾 - 5 組, 消光禁咒, >=29 連擊盾 and the 100 percent line.'],
              'BOSS: bar 1 338兆 (4 hits, 2 moves, one 837k attack), bar 2 385兆 (4 hits, 冰結傀儡 B, 2 safe moves). 鏖殺公 on Water every move: no Hearts, no Light.',
              {'bars': [bar(1, 338, 1, 4, ['力的印記 - 暗', '反首消光符石盾 - 反擊', '回復顛倒'], ['one 837k attack between the two moves']),
                        bar(2, 385, 1, 4, ['100 percent line', '首攻 CD1', '≥29 連擊盾'], ['its first attack ends the run: freeze it before the first move'])],
               'moves': [move(1, [cast(SD, 'column taps 0,0,1,1,5'), cast(KILL, 'a WATER rune')], '200/200/100', [2, 1, 6], expect='~38兆 left (m100)'),
                         move(1, [cast(KILL, 'a WATER rune')], '0/0/0', [2, 1], kills=True, expect='bar 1 dead; bar 2 appears, no attack (m101)', note='Keep 十香 charged: she was banked at ~105 (the plan counted 0).'),
                         move(2, [cast(ICE, '四糸乃 B', 'before the first move of bar 2'), cast(KILL, 'a WATER rune')], '0/0/0', [6, 1, 2], expect='~85兆 left, freeze 1 (m102)'),
                         move(2, [cast(KILL, 'a WATER rune')], '0/0/0', [1, 2, 6], kills=True, expect='BOSS dead: stage cleared (m103)')],
               'hand': [], 'stop': ['Bar 2 alive after the 2 frozen moves: stop.']}))

# ------------------------------------------------------------------------------------------------------------------ 諸神的決裂 夢魘級
gods_stop = [
    'Exit 3, 4 or 5 of a tap move: reaction check (gear, 取消); exit 4 or no reaction: stop everything.',
    'A skill dialog after a move: 取消, one tap fewer, tell the commander.',
    'HP at 1 or under 30% with an enemy alive that hits this turn: tell the commander before the move.',
    'A wave that did not die on its planned hits (banner shows the hits, bar stays): stop and report banner and bar.',
    'Turn counter (RD) at 8 or less with a wave still to come: tell the commander.',
]
gods = {
    'version': 1, 'id': 'gods-rift-nightmare', 'kind': 'pve', 'name': '諸神的決裂 夢魘級 (team 1-29 + official 十香, 9 waves, CLOSED: cleared 2026-12-15 in 13 moves; a record)',
    'path': ['心動之約', '古神遺跡', '諸神的決裂', '夢魘級'], 'cost': {'stamina': 50, 'coins': 0, 'tickets': 0},
    'team': '1-29 四糸乃, 四糸乃, 琴里, 令音, 士道', 'helper': 'Official 公主 ‧ 夜刀神十香 (dialog name read; 系列 filter on)',
    'sources': [GN, 'phone/screenshots/arena-task/GODS-PLAN.md', 'phone/screenshots/gods/STAGE-INFO.md', 'phone/screenshots/gods-night/b/ (plans m31..m45, refs, actions.log)', 'docs/game/touch-route.md'],
    'preview': ['The stage ended on 2026-12-15 (row ULTIMATE, 尚餘 21 小時 at 02:47). The plan is a record of the clear and the shape of a plan for a later run.'],
    'defaults': {}, 'team_profile': '1-29',
    'engine': {
        'entry': ['Row NEW, 體力 50, no 所需金幣 (else stop).', '戰鬥準備: team 1-29, helper the official 十香 through the filter (dialog name read).', 'Recorder on; never tap the 龍刻 dial.'],
        'base_flags': BASE, 'gauge_min': 0, 'stop': gods_stop,
        'hand': ['GO/END with the badge board (W4), the 血浴 overlay (W7) and the position frames (W9 bar 2) were commander moves.'],
        'never': ['The 龍刻 dial.', 'Stones or a revive.', '離開戰鬥.', 'BACK on result screens.'],
    },
    'waves': [],
}
G = gods['waves']
G.append(wave(1, ['2 enemies, 130兆 each'], ['能力繼承: 2 hits in the SAME turn.'], 'W1 2 x 130兆, turn 1 (RD 30).',
              {'bars': [bar(1, 130, 2, 2, ['能力繼承'])],
               'moves': [move(1, [cast(SD, 'column taps 0,0,1,1,5')], '200/200/100', [1, 2, 6], target=200, solver={'first-wave-no': 'd,l'}, kills=True, expect='both dead, HP full (m31, 3/3 taps)')], 'hand': [], 'stop': []}))
G.append(wave(2, ['W2 enemy 165兆'], ['電擊: shocked Light runes at entry (the tool refused m32), 加護.'], 'W2 165兆, turn 2 (RD 29). 8 shocked cells at entry.',
              {'bars': [bar(1, 165, 1, 2, ['電擊 shocked Light', '加護'])],
               'moves': [move(1, [cast(KILL, 'rune 0,2: all enhanced Water (EP 100/100)')], '0/0/100', [1, 2], kills=True, expect='banner 210兆; W3 appears (m33; 2/2, one group)',
                              note='Without the cast the tool refused the shocked cells (m32): work order 89 item 5.')],
               'hand': ['Shocked cells: item 5 of work order 89.'], 'stop': []}))
G.append(wave(3, ['W3 enemy (two bars)'], ['Bar 1: 暴風 on columns 0 and 5. Bar 2: 錮縛 (士道 locked; 鏖殺公 works through it).'], 'W3 two bars: 231兆 (3 hits) and 195兆 (2 hits).',
              {'bars': [bar(1, 231, 1, 3, ['暴風 columns 0, 5']), bar(2, 195, 1, 2, ['錮縛', '技能封鎖'])],
               'moves': [move(1, [cast(KILL, 'rune 1,0 (暴風 gone)')], '0/0/240', [1, 2, 6], flags={'tap_short_max': 3}, kills=True, expect='bar 1 dead (m34, 3/3)'),
                         move(2, [cast(KILL, 'castable through the lock; it also frees the members')], '0/0/100', [1, 2], kills=True, expect='W4 (m36, 2/2); m35 was a stale reference (refused before touch)')],
               'hand': [], 'stop': []}))
G.append(wave(4, ['W4 左 95兆', 'W4 middle 122兆', 'W4 right 95兆'], ['亡命爆擊 800,000 on death (two enemies), 消心禁咒, 起結有序 GO 4,3 / END 4,0.'], 'W4 95 + 122 + 95兆, 2 hits. HP above 1.7M before the kill turn.',
              {'bars': [bar(1, 122, 3, 2, ['亡命爆擊 800,000', '消心禁咒 98 回合', '起結有序'], ['2 x 800,000 on the kill: HP 571,205 left of 2.17M'])],
               'moves': [move(1, [cast(KILL, 'rune 0,3 (GO and END stay)')], '0/0/100', [1, 6], route='hand', kills=True, expect='all three dead (m37)',
                              hand=['touch-route GO 4,3 to END 4,0 with a badge: the commander sent m37.'])], 'hand': ['GO/END on a badge board: item 6 of work order 89.'], 'stop': []}))
G.append(wave(5, ['W5 enemy 163兆'], ['虛之印記 - 暗, 轉化無效 (士道 rewrite cancelled, hearts and 強減傷 held; 鏖殺公 worked).'], 'W5 163兆, 2 hits. HP stayed 571,205.',
              {'bars': [bar(1, 163, 1, 2, ['虛之印記 - 暗', '轉化符石技能無效'])],
               'moves': [move(1, [cast(SD, 'taps as always; the rewrite is cancelled'), cast(KILL, 'removes and drops')], '0/0/100', [1, 2], kills=True, expect='W6 appears (m38, 2/2)')], 'hand': [], 'stop': []}))
G.append(wave(6, ['W6 enemy'], ['Bar 1: 連環光牢 (edges stay after 鏖殺公). Bar 2 plain.'], 'W6 two bars: 198兆 (2 hits), 245兆 (3 hits).',
              {'bars': [bar(1, 198, 1, 2, ['連環光牢']), bar(2, 245, 1, 3, [])],
               'moves': [move(1, [cast(KILL, 'a plain rune')], '0/0/100', [2, 6], route='touch-route', kills=True, expect='bar 1 dead (m39: farm column 1 inside the beams 1,1-1,3)'),
                         move(2, [cast(KILL, 'a plain rune')], '100/0/0', [1, 2, 6], kills=True, expect='W7 (m40, 3/3; farm columns 1, 5)')], 'hand': [], 'stop': []}))
G.append(wave(7, ['骸骨巫妖 125兆', 'W7 right 139兆'], ['血浴地型 30 cells (end the move on one: ATK 0), 能力繼承, 防禦崩壞.'], 'W7 125 + 139兆, 2 hits in the same turn (AoE). The overlay: item 7 of work order 89.',
              {'bars': [bar(1, 139, 2, 2, ['血浴地型', '能力繼承', '防禦崩壞'])],
               'moves': [move(1, [cast(SD, 'column taps 0,0,1,1,5'), cast(KILL, 'a plain rune')], '200/200/100', [1, 2, 6], route='hand', kills=True, expect='both dead (banner 200兆 per enemy); HP healed to FULL during the dissolve (m41)',
                              hand=['the 血浴 overlay: the commander sent m41 with 3 taps.'])], 'hand': ['血浴地型: item 7 of work order 89 (named state, refused).'], 'stop': []}))
G.append(wave(8, ['W8 enemy 170兆'], ['兩相消耗 (not triggered by damage).'], 'W8 170兆, 2 hits; 十香 banked.',
              {'bars': [bar(1, 170, 1, 2, ['兩相消耗'])],
               'moves': [move(1, [cast(KILL, 'a plain rune')], '0/0/0', [1, 2], kills=True, expect='W9 (m42: farm 0, 1, 5; 2/2)')], 'hand': [], 'stop': []}))
G.append(wave(9, ['W9 enemy (three bars)'], ['Bar 1: 轉化無效. Bar 2: 角色符石地型盾 (position frames 5,0 5,3). Bar 3: 陰之氣 - 拘束 (our team immune).'], 'W9 three bars: 236, 253, 272兆, 3 hits each.',
              {'bars': [bar(1, 236, 1, 3, ['轉化符石技能無效']), bar(2, 253, 1, 3, ['角色符石地型盾']), bar(3, 272, 1, 3, ['陰之氣 - 拘束'])],
               'moves': [move(1, [cast(KILL, 'plain rune')], '0/0/100', [1, 2, 6], kills=True, expect='bar 1 dead (m43)'),
                         move(2, [cast(SD, 'column taps 0,0,1,1,5'), cast(KILL, 'plain rune')], '200/200/100', [1, 2, 6], route='hand', kills=True, expect='bar 2 dead (m44)',
                              hand=['position frames: the commander sent m44 (work order 89 item 4).']),
                         move(3, [cast(KILL, 'plain rune')], '0/0/0', [1, 2, 6], kills=True, expect='VICTORY (m45: 109 cells, 4,016 ms)')],
               'hand': ['position frames: item 4 of work order 89.'], 'stop': []}))

for name, plan in (('diva-hell', diva), ('gods-rift-nightmare', gods)):
    (OUT / f'{name}.json').write_text(json.dumps(plan, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
print('written')
