"""Privacy test of the tracked tree (work order 100, issue #62). The repository is PUBLIC.

Fails when a tracked (or new, not ignored) text file holds data of a person or of the account again:
  uid       a game account ID (UID followed by 6 or more digits) that is not a placeholder
  balance   a coin / stone / soul amount of the account (3 digit groups or 7+ digits) next to the currency words, or behind the word coin in the same clause, not a placeholder, not a round fee
  count     a Magic Stone or soul count (1 to 6 digits) after the word and a space, colon, equals sign, quote or the end of bold text (a change such as +2 is fine). No placeholder passes here: a small
            count can have the shape of one. A number behind 魔法石 passes when it is a price or a reward, as in the rule held
  held      a sentence of the game (Traditional, Simplified, as OCR mixes them, or \\uXXXX) that says what the account holds: the refill offer (Magic Stones, potions and stamina, now and after), the
            donation (coins), the backpack (used/capacity) and the tickets left. The number can also be the next OCR text after its label. Only the values of ALLOW pass, each by its EXACT value and in its
            own kind of sentence. A price, a reward, a stage cost, the life points and percentages of a skill text and what a battle or an event has left are numbers of the game. NOT covered, because the
            same words also stand for a number of the game: a bare stamina, coin or soul number (a cost), and a stone number behind the sign x or directly behind a word for a price or a reward (GIVEN_RE, and
            CLEAR_RE with one digit). NOT covered either: the header of the backpack page (the sort key stands between the word and the number), a backpack count before its word, a number in Chinese
            characters, a count that OCR read as letters (l, O, S: found between 剩餘 and its unit only), HTML, and a label with its number in two texts of the OCR fixture, which has its own rule
  note      a balance in an English note: "+1 (N to M)", "coins N -> M", "stamina about N/M", "N/M stamina", "stones stayed at N", "N coins left", "has N coins", "stamina N" with three digits. The word (Magic Stone,
            stone, coin, stamina, soul, balance, or its Chinese word) stands in the same clause, or in the header or the first cell of the table row. Write the CHANGE (+1, the fee, the reward), never the
            balance. Only the value of ALLOW passes, by its EXACT value and beside the word stamina. NOT covered, because the same words also stand for a number of the game: a number before its word without such a verb
            ("N Magic Stones" is a price or a reward), "stamina N" and "N to M stamina" with two digits (stage costs), "N to M coins" with two round fees, a number alone in a table cell. NOT covered either:
            a range with a dash, a number in words, a word that stands only in the heading, on another line or in the sentence before, and the other counts of the account (keys, tickets, backpack, owned cards, revives)
  stamina   a stamina fraction (cur/max) next to the word stamina whose max is not the generic 100, not a placeholder
  mail      an e-mail address (not example.com, .org, .test, .invalid, .local)
  serial    a phone serial (8 hex characters with digits and letters) next to serial words or an adb -s flag
  ip        an IPv4 address that is not loopback, a documentation range, a version number or an allow-listed example
  userpath  a user home path (Windows, Git Bash, WSL, macOS, Linux) whose user name is not a placeholder
  localfile a file that must never be tracked, by its NAME: local.properties, keystore.properties, a key store, an Android package (work order 121)
  signing   a line about a key store, a key alias or a password in a build file (Gradle files, *.properties); this repository signs with the debug key of the machine
  sdkpath   an absolute path of a tool in a build file (sdk.dir, ndk.dir, org.gradle.java.home ...): the build finds the SDK through ANDROID_HOME
  ocr       the OCR fixture: an unscrubbed text (ID, own name, helper owner name, balance, stamina, soul and stone count) by ocr_scrub.pending_kinds

The test holds NO real value: every rule works by shape, and the allow-lists name made-up values only. The negative controls build their bad samples at run time, from made-up numbers: a count, a limit or an
amount of the account comes from MADE_UP, two ranges that no local recording has. For a count of one to three digits a test takes ALL of them (SMALL), or a part in equal steps, and names none. The class
MadeUpNumbers fails on a number that somebody typed. Placeholder digits are 1234567890123... or one repeated digit (ocr_scrub.is_placeholder_digits).
Run: python docs/shared-harness/test_privacy.py   (about 6 s)
"""
import ast
import ipaddress
import itertools
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / '.agents' / 'skills' / 'tos-phone-tour' / 'scripts'))
import ocr_scrub  # noqa: E402

BINARY = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.npz', '.npy', '.pyc', '.onnx', '.zip', '.gz', '.ico', '.woff', '.woff2', '.pdf'}
MAX_BYTES = 8_000_000
OCR_FIXTURE = '.agents/skills/tos-phone-tour/scripts/fixtures/ocr-cache.json'

# Allow-lists: (rule, value) pairs that are NOT private data, with the reason. A new entry needs a reason that a reviewer accepts.
ALLOW_IP = {
    '10.0.0.1': 'generic example address in serial-validator tests',
    '10.0.0.5': 'generic example address in serial-validator tests',
    '10.0.0.7': 'generic example address in serial-validator tests',
    '10.0.0.9': 'generic example address in serial-validator tests',
    '192.168.1.5': 'generic example address in tests of the ask-user / review tools',
    '192.168.1.50': 'generic example address in tests of the ask-user / review tools',
    '1.2.3.4': 'dummy address',
    '8.8.8.8': 'public DNS address used as a dummy',
    '9.9.9.9': 'public DNS address used as a dummy',
}
ALLOW_IP_FILES = {
    'requirements.txt': 'a 4-part package version, not an address',
}
ALLOW_USER_NAMES = {'user', 'user1', 'username', 'you', 'me', 'x', 'name', 'public', 'default', 'all users', 'runner', '<user>', '%username%', '$user'}
ALLOW_MAIL_DOMAINS = ('example.com', 'example.org', 'example.net', '.test', '.invalid', '.local', '.example')

UID_RE = re.compile(r'(?i)\bUID\s*[:：]?\s*(\d{6,})')
ID_CONTEXT_RE = re.compile(r'(?i)(?:friend|helper|player|guild|owner|好友|朋友|玩家|公會|召喚師)\W{0,6}(?:id|編號)\W{0,4}(\d{8,12})\b')
CURRENCY = r'(?:coins?|金幣|魔法石|magic[ _]?stones?|stones?|souls?|balance)'
BALANCE_RES = (
    re.compile(r'(?i)\b' + CURRENCY + r'\w{0,10}\W{0,12}(\d{1,3}(?:,\d{3}){2,}|\d{7,})(?!\d|,\d)'),
    re.compile(r'(?i)(?<![\d,])(\d{1,3}(?:,\d{3}){2,}|\d{7,})\W{0,4}' + CURRENCY + r'\b'),
    re.compile(r'(?i)(?:\bcoins?\b|金幣)(?:(?!\b(?:hp|exp|atk|rcv)\b)[^|;.\d]){0,60}(?:\b(?:to|at|is|was|are|were|now|about|from|of|after|before)\s|[:=~≈]\s?)\**(\d{1,3}(?:,\d{3}){2,}|\d{7,})(?!\d|,\d|\s?(?:hp|exp|atk|rcv)\b)'),   # "the coins fell to N" (work order 144)
)
DATE_STAMP_RE = re.compile(r'^20[2-3]\d(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])$')   # 8 digits YYYYMMDD: the name of an archive folder
STAMINA_RE = re.compile(r'(?i)(?:stamina|體力)\w{0,10}\W{0,12}(\d{1,5})\s*/\s*(\d{2,5})(?!\d)')   # max of 2 or more digits: \"7/7\" is a score, not a stamina
COUNT_RE = re.compile(r'(?i)\b(?:magic[ _]?stones?|stones?|souls?|魔法石)(?:\w{0,10}|\s?\([^()\d]{1,15}\))["\'*`\s:=]{1,6}(\d{1,3},\d{3}|\d{1,6})(?![\d/]|[,.]\d)')   # a stone or soul count next to its word ("**Stones:** N", "stones (HUD): N"), also before a comma or a full stop; "+2" or "-55" (a change) does not match
# Work order 144 (issue #116), rule `held`. The game puts the count into the middle of a sentence, so the three rules above never saw it. The patterns are in Simplified characters without blanks: a text is
# brought to that form first (ESCAPE_RE, FOLD, BLANK_RE). The line breaks stay (a finding has its line number), and the tabs (they end a text in the output of ocr.py).
ESCAPE_RE = re.compile(r'\\+u([0-9a-fA-F]{4})')
BLANK_RE = re.compile(r'[ \r\u3000\xa0]+')
FOLD = str.maketrans('餘馀剰體幣靈當擁現滿復複獲贈藥點戰數顆個張還時間獎勵門動關費／：，＝．（０１２３４５６７８９', '余余剩体币灵当拥现满复复获赠药点战数颗个张还时间奖励门动关费/:,=.(0123456789')
HELD_WORDS = ('剩', '剰', '持有', '擁有', '拥有', '現有', '现有', '目前', '當前', '当前', '尚有', '還有', '还有', '回復至', '回复至', '體力不足', '体力不足', '魔法石', '藥水', '药水',
              '挑戰次數', '挑战次数', '門票', '门票', '戰魄', '战魄', '背包')   # a text without any of them is not read further
_N = r'(?!0\.\d|1\.0(?!\d))(\d+(?:[,.]\d+)*)(?!\d|[,.]\d)'   # a whole number (OCR can read its comma as a point), not a score of OCR (0.98, 1.0)
_G = r'[^\d\t\n"\'\[\]{}]{0,6}?'                 # up to 6 characters of the SAME text: never over a quote, a bracket or a tab into a score or another text
_HAS = r'(?:持有|拥有|现有|目前|当前|尚有|还有)'
_WHAT = r'(?:魔法石|体力药水|金币?|灵魂)'
_LEFT = r'(?<!生命力)剩(?!余?(?:战?力点|生命|回合|时间|移动))'   # left after a use. Not what a battle or an event has left, not the life points of a skill (「生命力剩 1 點」)
HELD_RES = (   # (what the number says, pattern)
    ('left', re.compile(_LEFT + _G + _N + r'(?!回合|小时|日|天|分|秒|%|[粒个]或以)')),    # stones, potions, coins, tickets. Not the runes of a skill (「剩下 2 粒或以下的水符石」)
    ('left', re.compile(_LEFT + r'[\u3400-\u9fff]{0,6}?([lIiOoDQSsBZz]{1,4})[粒支]')),   # OCR read all its digits as letters. The N of a note is none of these
    ('stamina', re.compile(r'(?:当前|目前|现有|持有|拥有)体力' + _G + _N + r'(?!%)')),   # the stamina now
    ('stamina', re.compile(r'回复至' + _G + _N + r'(?!%)')),                              # the stamina after the refill: with a stone it is the limit, so it tells the level
    ('holds', re.compile(_HAS + _G + _WHAT + _G + _N)),                                   # the word, then the count
    ('holds', re.compile(_HAS + _G + _N + r'[粒颗个支瓶]?' + _WHAT)),                       # the count, then the word
    ('holds', re.compile(r'(?:(?:目前|当前|现在)(?:持有|拥有)|(?:持有|拥有)(?:数量?|:)|现有)' + _G + _N + r'(?!%)')),   # a shop or an exchange: held now. Not 每持有 (for each one it holds) and not 「現有 20% 生命力」 of a skill
)
# A stone or potion number is a price or a reward when such a word stands directly before it, also with a colon or the border of a table cell. Behind any other word it is a finding. The reward of a first clear has
# one digit: a count behind "first clear:" with more digits stays a finding.
GIVEN_RE = re.compile(r'(?:(?<!所)以|使用|需要|(?:消耗|花费)了?|获赠|获得|可得|奖励|★-)[:=|]{0,2}$')
CLEAR_RE = re.compile(r'(?:首次通关|首通|(?<!after)(?<!afterthe)first-?clear(?:reward)?|wikibox(?:ofthepagesays)?)[:=|]{0,2}$', re.I)
STONE_RES = (re.compile(r'(?<![\d,.])' + _N + r'[粒颗个支瓶]?(?:魔法石|体力药水)'), re.compile(r'(?:魔法石|体力药水)(?:数量?)?[:=(|*]{0,3}' + _N + r'(?!次|点)'))
# A label, and its count in the next text (OCR gives them as two texts, and it can cut a sentence at its number). 240 characters: a score and four corner points with all their digits stand between them.
_LABEL = r'((?:持有|拥有|现有)(?:/?(?:需要|需求))?|' + _LEFT + r'[\u3400-\u9fff]{0,6}|(?:当前|目前)体力|回复至|体力不足|魔法石|挑战次数|门票|战魄|背包[\u3400-\u9fff]{0,6})'
_LABEL_SAYS = {'持': 'holds', '拥': 'holds', '现': 'holds', '剩': 'left', '当': 'stamina', '目': 'stamina', '回': 'stamina', '体': 'stamina', '魔': 'stones', '背': 'backpack'}   # by its first character. The others: tickets
LABEL_RES = (
    re.compile(_LABEL + r'(?:[^A-Za-z\u3400-\u9fff]|text|score|box|row){0,240}?(?<=["\'])([\d,]*/?[\d,]*\d)(?=\\?["\'])'),   # the next quoted text that holds only digits: `N`, `/M` or `N/M`
    re.compile(r'(?!魔法石|回复至)' + _LABEL + r'[^\u3400-\u9fff]{0,240}?(?<![A-Za-z0-9_./-])(\d[\d,]*(?:/|of)\d[\d,]*)(?![\d/]|[.-]\w)'),   # `N/M` or `N of M` without quotes (ocr.py, a note), also behind some English words. These two labels never have an `N/M`
)
# The allow list of the rules `held` and `note`: {(rule, what the number says): {exact value: reason}}. A value passes in its own rule and its own kind of sentence, nowhere else, and never by its shape
# (is_placeholder_digits): a count of one, two or three digits can have the shape of a placeholder and be the count of the account. ONLY a made-up value of a fixture stands here. A number of the game never
# does: it would let the same number pass as a count of the account.
NEUTRAL = '1234567890'
ALLOW = {
    ('held', 'left'): {NEUTRAL: 'the refill offer of make_wo133_fixtures.py (NEUTRAL): more than a billion Magic Stones left, no account holds that many'},
    ('held', 'stones'): {NEUTRAL: 'the same number of the same sentence: it stands before 粒魔法石'},
    ('held', 'backpack'): {'51/50': 'BAG of make_entry_fixtures.py: made up, a backpack holds hundreds of cards'},
    ('note', 'stamina'): {'10/100': 'the made-up stamina of test_wo95_entry.py ("not enough stamina: N of M")'},
}
# Lines with a backpack count (used/capacity) in files of other work, which work order 144 did not change: (file, a part of the line, number of counts there). An entry opens that one line for that number of
# counts, nothing else. It is no allowed value. Whoever changes the line takes the entry out.
KNOWN_HELD = (
    ('docs/game/enemy-skills.md', '背包上限 dialog (', 1),
    ('.agents/skills/tos-phone-tour/scripts/test_screen.py', "full = [row('移至素材背包',", 1),
    ('.agents/skills/tos-phone-tour/scripts/test_screen.py', "'03:49', 12, 12345678,", 1),
    ('.agents/skills/tos-phone-tour/scripts/test_screen.py', "r = screen.parse([row('背包上限已满',", 1),
    ('.agents/skills/tos-phone-tour/scripts/test_screen.py', "and r['warnings'] == ['背包上限已满']", 1),
    ('phone/tools/bench_ocr.py', "case('tour-20261130-193329', '006-after', 'transfer',", 1),
)
# Work order 144 round 2 (issue #116), rule `note`: somebody wrote a balance into an English note. The forms are those of the local reports of 2026-12. Three searches in each line: every "N to M"
# and "N -> M" whose context names the currency (NOTE_FROM_TO_RE), the number directly before or after each word for the currency (NOTE_AFTER_RE, NOTE_DIRECT_RE, NOTE_BEFORE_RE), and "stayed at N" (NOTE_STAY_RE).
NOTE_HINTS = ('stone', 'coin', 'stamina', 'soul', 'balance', '魔法石', '金幣', '金币', '體力', '体力', '靈魂', '灵魂')   # a text without any of them is not read further
# The words for the currency. Not a "stone run" (a series of stages), not the "coin counter" (the loot of a battle).
_WORD = (r'(?:(?<![a-z])(?:magic[ _-]?stones?|stones?(?!\s(?:runs?|runes?|skin)\b)|coins?(?!\s(?:counters?|icons?|digits?)\b)|stamina|souls?|balances?)(?![a-z])'
         r'|魔法石|金[幣币]|[體体]力|[靈灵]魂)')
_COUNT = r'(?:\d{1,3}(?:,\d{3}){1,4}|\d{1,12})(?:(?:\.\d{1,3})?\s?[km])?'    # 1234, 1,234, 1.5M
_SUM = '(' + _COUNT + r'(?:\s?(?:/|of)\s?' + _COUNT + ')?)'                   # also with its limit: N/M, N of M
_FREE, _STOP = r'(?<![\w.,:/#+−×–—-])', r'(?![\w%]|[.:,/−–—-]\d)'             # not a part of a word, a date, a time, a path, an issue number, a decimal or a signed change
_ARROW = r'(?:-{1,2}>|=>|[\u2190-\u21ff\u2794-\u27be\u27f5-\u27ff])'          # -> => and every arrow sign
_ALONE = r'(?!\s{0,3}(?:to\s|' + _ARROW + r')\s{0,3}\d)'                      # not the first number of an "N to M": NOTE_FROM_TO_RE reads that one
NOTE_WORD_RE = re.compile(_WORD, re.I)
NOTE_LINK_RE = re.compile(r'\[([^\[\]\n]*)\]\([^()\n]*\)')                    # [N](file) of Markdown: only its text counts. Emphasis (**N**, `N`) goes too
# "N to M", "N -> M", also with the word or a measure word behind N. Group 2: the word "to" (it can also be a range of costs). An arrow is always a change.
NOTE_FROM_TO_RE = re.compile(_FREE + _SUM + r'(?:\s?[粒顆颗个個点點])?(?:\s{0,2}' + _WORD + r')?(?:(\s{1,3}(?:up |down |back )?to\s{1,3}|\s{0,2}(?:[降升回增減减]?[至到]|[變变][為为成]?)\s{0,2})|\s{0,3}' + _ARROW
                             + r'\s{0,3})' + _SUM + _STOP, re.I)
# The word stands before the number: only signs between them (also the border of a table cell), or words of the same clause. A clause ends at | ; a full stop and a closed quote (the next text of a list).
NOTE_NEAR_RE = re.compile(_WORD + r'(?:\W{0,8}|(?:[^|;."\']|\.(?!\s)|["\'](?![,:\])}]))*)$', re.I)
NOTE_OWNER_RE = re.compile(r'[\s():]{0,4}(?:[+−-]\d[\d,]*\s?)?(' + _WORD + ')', re.I)   # the word stands behind it: "N -> M stones", "N to M (+1 Magic Stone)"
NOTE_PRICE_RE = re.compile('(' + _WORD + r')\s(?:costs?|fees?|prices?)\W{0,3}$', re.I)   # "coin fee N to M"
# The number counts something else: "1 to 3 digits", "steps 5 to 7" (only up to 4 digits), "HP N to M", "y N to M".
NOTE_UNIT_RE = re.compile(r'\s?(?:hp|atk|rcv|def|exp|digits?|characters?|px|pixels?|ms|s|seconds?|min(?:utes?)?|hours?|days?|percent|times|per|battles?|waves?|turns?|rounds?|moves?|runs?|steps?|rows?|lines?|columns?|'
                          r'cells?|runes?|combos?|cards?|stages?|frames?|files?|tests?)\b', re.I)
_THING = r'(?:battle|wave|turn|round|move|run|step|row|line|column|rank|stage|lv|item|issue|order|part|page|day|slot|section)'
NOTE_THING_RE = re.compile(r'(?<![a-z])(?:' + _THING + r's|(?<!the )(?<!this )(?<!that )(?<!one )(?<!each )(?<!a )' + _THING + r')\.?\s?$', re.I)   # not "the stones after this stage N to M"
NOTE_POWER_RE = re.compile(r'(?<![a-z])(?:hp|atk|rcv|def|exp|x|y)\W{0,3}$', re.I)
_NOW = r'(?:stay(?:s|ed)?|remain(?:s|ed|ing)?|still|now|left|currently|about|around|approximately|roughly|nearly|almost|before|after|went|rose|fell|dropped|unchanged|did not change)'   # "stamina still N" is a reading, "stamina is N" can be a cost
_IS = (r'(?:is|are|was|were|it|at|to|up|down|back|the|only|just|least|most|again|full|readings?|reads?|shows?|showed|(?:total|count|counter|balance|value|limit|cap|maximum|max)(?:\sof)?|bar|reached|reaches|matches|refilled|'
       r'recovered|increased|decreased|reduced)')
NOTE_NOW_RE = re.compile(r'(?<![a-z])(?:' + _NOW + r'|at the (?:start|end))(?![a-z])|[~≈]', re.I)
NOTE_AFTER_RE = re.compile(r'(?:(?:[\s:=,(]{1,3}(?:' + _NOW + '|' + _IS + r')(?![a-z])){1,5}[\s:=~≈(]{1,3}|\s(?:before|after|at the (?:start|end))(?![a-z])[^\n|;.]{0,30}?[:=]\s?|[\s:=(]{0,3}(?:' + _ARROW + r'|[~≈])\s?)' + _SUM + _STOP + _ALONE, re.I)
NOTE_DIRECT_RE = re.compile(r'(?:_[a-z]{1,12}){0,2}(?:["\']?[\s:=]{1,3}|\sof\s|\s?(\()(?=[^(),]{1,20}\)))' + _SUM + _STOP + _ALONE + r'(\s(?:before|now|left)(?![a-z]))?', re.I)   # group 1: "(N)", group 3: "N left"
_OWNS = (r'(?:has|have|had|holds?|held|owns?|owned|left with|down to|(?:end|start|finish)(?:s|ed)?\s(?:[a-z]+\s){0,3}with|(?:is|are|was|were|still|now|stays?|stayed) at|still|now|'
         r'my|his|her|our|your|their|user\'s|account(?:\'s)?)')
NOTE_BEFORE_RE = re.compile(r'(?:((?<![a-z])' + _OWNS + r'[\s:]{1,2})(?:(?:about|only|still|now|just|around)\s){0,2})?' + _FREE + _SUM + r'\s{0,2}$', re.I)   # group 1: such a verb stands before "N coins"
NOTE_LEFT_RE = re.compile(r'\s(?:left|now|remain(?:s|ed|ing)?|(?:in|on) (?:the|my|his|her|our|your) account|(before))(?![a-z])', re.I)
NOTE_NEXT_RE = re.compile(r'\s?' + _WORD, re.I)
# In a table row, or behind other words of the clause: "none (stayed at N)", "no stones spent, still at N", "about N/M".
NOTE_STAY_RE = re.compile(r'(?<![a-z])(?:(?:stay(?:s|ed)?|remain(?:s|ed)?|still|now)\s(?:at\s)?|(?:(?:about|around|approximately|roughly|nearly|almost)\s|[~≈]\s?)(?=' + _COUNT + r'\s?(?:/|of)\s?\d))' + _SUM + _STOP, re.I)
MAIL_RE = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}')
SERIAL_RE = re.compile(r'(?i)(?:serial\w{0,12}|adb[\'", \[]+-s|(?<![\w-])-s|Device\()[\'"=\s:,]{1,5}([0-9a-f]{8})(?![0-9a-zA-Z])')
IP_RE = re.compile(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])')
USERPATH_RE = re.compile(r'(?i)(?:[A-Z]\\?:[\\/]+Users[\\/]+|[\\/]c[\\/]Users[\\/]+|[\\/]mnt[\\/]c[\\/]Users[\\/]+|/Users/|/home/|(?<=\.\./)Users/)([^\\/\s"\'`:*?<>|]+)')

# Work order 121: the Gradle project in android/. The rules hold for the whole tree.
LOCAL_FILE_RE = re.compile(r'(?i)(?:^|/)(?:(?:local|keystore|signing|secrets?)\.properties|[^/]*\.(?:jks|keystore|p12|pfx|apk|apks|aab))(?:\.[^/]*)?$')   # also a copy such as x.jks.bak
BUILD_FILE_RE = re.compile(r'(?i)(?:\.gradle|\.gradle\.kts|\.properties|\.versions\.toml)$')
SIGNING_RE = re.compile(r'(?i)(?:store|key)[_.-]?(?:pass|file|alias)|passw(?:or)?d')
SDK_PATH_RE = re.compile(r'(?i)(?:\b(?:sdk|ndk|cmake)[._]?dir|java[._]?home|android[._]?home|sdk[._]?(?:root|path))\b[^=]{0,20}(?==).*?[="\'\s(](?:[A-Z]\\?:[\\/]|/\w)')


def is_placeholder_digits(text):
    return ocr_scrub.is_placeholder_digits(text)


def is_round(digits):
    return digits.endswith('0000') or digits.endswith('000')


def is_given(before, count):
    """The text BEFORE a stone number (folded, without blanks) ends with a word for a price or a reward: COUNT is a number of the game."""
    return bool(GIVEN_RE.search(before) or (len(count) == 1 and CLEAR_RE.search(before)))


def held_counts(text, labels=True):
    """[(line number, count)] of every number in TEXT that a sentence of the game gives to the account and that ALLOW does not name for this kind of sentence. LABELS: also a count that is the next text after
    its label."""
    if '\\u' in text:
        text = ESCAPE_RE.sub(lambda m: chr(int(m.group(1), 16)) if int(m.group(1), 16) > 127 else m.group(0), text)
    if not any(word in text for word in HELD_WORDS):
        return []
    flat, found = BLANK_RE.sub('', text.translate(FOLD)), {}   # found: place of the number -> the number, so a number that two patterns read is one finding. It passes only if both kinds of sentence allow it
    for says, rx in HELD_RES:
        for m in rx.finditer(flat):
            if m.group(1) not in ALLOW.get(('held', says), ()):
                found[m.start(1)] = m.group(1)
    for rx in STONE_RES:
        for m in rx.finditer(flat):
            if m.group(1) not in ALLOW['held', 'stones'] and not is_given(flat[max(0, m.start() - 40):m.start()], m.group(1)):
                found[m.start(1)] = m.group(1)
    for m in (m for rx in LABEL_RES for m in rx.finditer(flat)) if labels else ():
        count, says = m.group(2).replace('of', '/'), _LABEL_SAYS.get(m.group(1)[0], 'tickets')
        # The backpack: both numbers belong to the account. Elsewhere the second one is a price or a fixed limit. A lone `/M` is a finding: OCR read the count itself as another text.
        if (count if says == 'backpack' else count.split('/')[0]) not in ALLOW.get(('held', says), ()):
            found[m.start(2)] = count
    return sorted((flat.count('\n', 0, at) + 1, count) for at, count in found.items())


def held_lines(name, text):
    """The line numbers of the held counts of the file NAME, without the lines of KNOWN_HELD."""
    found, lines = [number for number, _ in held_counts(text, labels=name != OCR_FIXTURE)], text.split('\n')
    for file, part, count in KNOWN_HELD:
        here = [number for number in found if file == name and part in lines[number - 1]]
        if len(here) == count:   # one more count on that line: all of them are findings
            found = [number for number in found if number not in here]
    return found


def note_number(text):
    """The value of "1234", "1,234" or "1.5M"; of "N/M" and "N of M" the limit M."""
    text = re.split('/|of', text.lower().replace(',', ''))[-1].strip()
    return float(text.rstrip('km')) * {'k': 1000, 'm': 1000000}.get(text[-1], 1)


def is_millions(text):
    """A rounded amount ("12.3M") of ten million or more. In the local reports one price or one reward is at most 5M. An amount with all its digits belongs to the rule `balance`."""
    return text[-1] in 'mM' and note_number(text) >= 10000000


def is_cost_range(low, high, word):
    """A range of stage costs: it goes up, the stamina has two digits, the fees are round and not more than a million. In the local reports this takes 6 of 6 ranges and none of the balances."""
    if '/' in low + high or 'of' in low + high or note_number(low) >= note_number(high):
        return False
    if re.match('stamina|[體体]', word, re.I):
        return note_number(high) < 100
    return bool(re.match('coin|金', word, re.I)) and note_number(high) <= 1000000 and note_number(low) % 1000 == note_number(high) % 1000 == 0


def table_names_currency(lines, number):
    """The line is a row of a Markdown table, and the header or the first cell of the row has a word for the currency."""
    if not lines[number].lstrip().startswith('|'):
        return False
    top = number
    while top and lines[top - 1].lstrip().startswith('|'):
        top -= 1
    return bool(NOTE_WORD_RE.search(lines[top]) or NOTE_WORD_RE.search(lines[number].split('|')[1]))


def note_counts(text):
    """[(line number, number)] of every balance in an English note (rule `note`) that ALLOW does not name for its word."""
    def hint(low):
        return any(word in low for word in NOTE_HINTS)
    if not hint(text.lower()):
        return []
    flat = (NOTE_LINK_RE.sub(r'\1', text) if '](' in text else text).replace('*', '').replace('`', '')
    lines, found = flat.split('\n'), {}   # found: (line, place of the number) -> (what the number says, the number). The allow list has the readings of the stamina only, no change and no "stayed at N"
    for number, (line, low) in enumerate(zip(lines, flat.lower().split('\n'))):
        if not hint(low) and not line.lstrip().startswith('|'):   # no word and no table row: never a finding
            continue
        for m in NOTE_FROM_TO_RE.finditer(line):
            before, behind = line[max(0, m.start() - 60):m.start()], line[m.end():m.end() + 30]
            if NOTE_UNIT_RE.match(behind) or NOTE_POWER_RE.search(before) or (NOTE_THING_RE.search(before) and re.fullmatch(r'\d{1,4}', m.group(3))):
                continue
            owner = NOTE_OWNER_RE.match(behind)
            price = owner or NOTE_PRICE_RE.search(before)
            if price and m.group(2) and is_cost_range(m.group(1), m.group(3), price.group(1)):
                continue
            if owner or NOTE_WORD_RE.search(m.group(0)) or NOTE_NEAR_RE.search(before) or table_names_currency(lines, number):
                found[number, m.start(1)], found[number, m.start(3)] = ('change', m.group(1)), ('change', m.group(3))
        for word in NOTE_WORD_RE.finditer(line):
            name, tail, start = word.group(0).lower(), line[word.end():word.end() + 90], max(0, word.start() - 50)
            stamina, ahead = name in ('stamina', '體力', '体力'), NOTE_BEFORE_RE.search(line[start:word.start()])
            says = 'stamina' if stamina else 'money'

            def is_other(end):   # the number up to END counts something else, or it belongs to the next word: "30 stamina 200,000 coins"
                return NOTE_UNIT_RE.match(tail, end) or (ahead and NOTE_NEXT_RE.match(tail, end))
            m = NOTE_AFTER_RE.match(tail)   # "stones stayed at N". For the stamina a word such as "is" is not sufficient below 100: "stamina is 50" is a cost
            if m and not is_other(m.end(1)) and (not stamina or note_number(m.group(1)) >= 100 or NOTE_NOW_RE.search(tail[:m.start(1)])):
                found[number, word.end() + m.start(1)] = says, m.group(1)
            m = NOTE_DIRECT_RE.match(tail)   # "coins N left", "balance N", "+1 stone (N)", "coins N.NM", and "stamina N" with three digits if the rule `stamina` does not read it
            if m and not is_other(m.end(2)) and (m.group(3) or name.startswith('balance') or (m.group(1) and re.search('stone|soul|石|魂', name)) or is_millions(m.group(2))
                                                 or (stamina and note_number(m.group(2)) >= 100 and not STAMINA_RE.match(line, word.start()))):
                found[number, word.end() + m.start(2)] = says, m.group(2)
            if ahead:   # "has N coins", "N coins left", "N.NM coins", "N/M stamina"
                left, enough = NOTE_LEFT_RE.match(tail), not stamina or note_number(ahead.group(2)) >= 100
                if ahead.group(1) or is_millions(ahead.group(2)) or (left and (enough or not left.group(1))) or (stamina and enough and re.search('/|of', ahead.group(2))):
                    found[number, start + ahead.start(2)] = says, ahead.group(2)
        for m in NOTE_STAY_RE.finditer(line):
            if not NOTE_UNIT_RE.match(line, m.end(1)) and (NOTE_NEAR_RE.search(line[max(0, m.start() - 60):m.start()]) or table_names_currency(lines, number)):
                found[number, m.start(1)] = 'stay', m.group(1)
    return [(number + 1, count) for (number, _), (says, count) in sorted(found.items()) if re.sub(r'\s?(?:/|of)\s?', '/', count.lower()) not in ALLOW.get(('note', says), ())]


def scan_text(name, text):
    """All findings of one text as [(rule, line number)]. Never returns the matched text (no value in a message)."""
    found = [('held', number) for number in held_lines(name, text)] + [('note', number) for number, _ in note_counts(text)]
    if LOCAL_FILE_RE.search(name):
        found.append(('localfile', 0))
    build_file = bool(BUILD_FILE_RE.search(name))
    if name == OCR_FIXTURE:
        try:
            cache = json.loads(text)
        except ValueError:
            found.append(('ocr', 1))
        else:
            for kind, count in sorted(ocr_scrub.pending_kinds(cache).items()):
                found.extend([('ocr', 1)] * count)
    for number, line in enumerate(text.split('\n'), 1):
        l = line.lower()
        if build_file:
            if SIGNING_RE.search(line):
                found.append(('signing', number))
            if SDK_PATH_RE.search(line):
                found.append(('sdkpath', number))
        if 'uid' in l:
            for m in UID_RE.finditer(line):
                if not is_placeholder_digits(m.group(1)):
                    found.append(('uid', number))
        if 'id' in l:
            for m in ID_CONTEXT_RE.finditer(line):
                if not is_placeholder_digits(m.group(1)):
                    found.append(('uid', number))
        if any(w in l for w in ('coin', '金幣', '魔法石', 'stone', 'soul', 'balance')):
            for rx in BALANCE_RES:
                for m in rx.finditer(line):
                    digits = re.sub(r'\D', '', m.group(1))
                    if DATE_STAMP_RE.match(digits) and (m.group(1) == digits):
                        continue   # a folder name such as stones-run-YYYYMMDD-HHMMSS, not an amount
                    if not is_placeholder_digits(digits) and not is_round(digits):
                        found.append(('balance', number))
        if 'stone' in l or 'soul' in l or '魔法石' in l:
            found.extend(('count', number) for m in COUNT_RE.finditer(line) if not (m.group(0).startswith('魔法石') and is_given(BLANK_RE.sub('', line[max(0, m.start() - 60):m.start()].translate(FOLD)), m.group(1))))
        if 'stamina' in l or '體力' in l:
            for m in STAMINA_RE.finditer(line):
                if m.group(2) != '100' and not is_placeholder_digits(m.group(1) + m.group(2)):
                    found.append(('stamina', number))
        if '@' in line:
            for m in MAIL_RE.finditer(line):
                domain = m.group(0).split('@', 1)[1].lower()
                if not domain.endswith(ALLOW_MAIL_DOMAINS):
                    found.append(('mail', number))
        if 'serial' in l or '-s' in l or 'device(' in l:
            for m in SERIAL_RE.finditer(line):
                value = m.group(1)
                if re.search(r'\d', value) and re.search(r'[a-f]', value.lower()):
                    found.append(('serial', number))
        if '.' in line and re.search(r'\d\.\d', line):
            for m in IP_RE.finditer(line):
                if name in ALLOW_IP_FILES or m.group(0) in ALLOW_IP:
                    continue
                try:
                    ip = ipaddress.IPv4Address(m.group(0))
                except ValueError:
                    continue   # 300.1.1.1: not an address
                documentation = any(ip in ipaddress.IPv4Network(n) for n in ('192.0.2.0/24', '198.51.100.0/24', '203.0.113.0/24'))
                if ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip == ipaddress.IPv4Address('255.255.255.255') or documentation:
                    continue
                found.append(('ip', number))
        if 'users' in l or '/home/' in l:
            for m in USERPATH_RE.finditer(line):
                if m.group(1).lower() not in ALLOW_USER_NAMES:
                    found.append(('userpath', number))
    return found


def list_files(root):
    """Tracked files and new files that are not ignored (a file that is not yet added is checked too)."""
    out = subprocess.run(['git', '-C', str(root), 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], capture_output=True, check=True).stdout
    return sorted({p for p in out.decode('utf-8').split('\0') if p})


def scan_tree(root):
    """{(relative path, rule): [line numbers]} for the whole tree."""
    root = Path(root)
    result = {}
    for rel in list_files(root):
        path = root / rel
        if LOCAL_FILE_RE.search(rel):   # by name: such a file is often binary, and its text is not read below
            result[(rel, 'localfile')] = [0]
            continue
        if path.suffix.lower() in BINARY or not path.is_file():
            continue
        try:
            if path.stat().st_size > MAX_BYTES:
                continue
            data = path.read_bytes()
            if b'\0' in data[:4096]:
                continue
            text = data.decode('utf-8')
        except (OSError, UnicodeDecodeError):
            continue
        for rule, number in scan_text(rel, text):
            result.setdefault((rel, rule), []).append(number)
    return result


# The numbers of the tests (work order 144). Nobody can see if a typed number is a real one by chance. So each number that a test gives to the account (a count, a limit, an amount) comes from these two ranges.
# No label, log, report or other text of the local recordings has a number of them (searched on 2026-12-25), and an account does not hold that much. For a count of one to three digits there is no such range:
# there a test takes ALL of SMALL, or a part of it in equal steps, and names none. The class MadeUpNumbers checks this file and the class TheCount of test_wo133.py.
MADE_UP = (range(98200, 98250), range(982000000, 983000000))
SMALL = range(1000)
COUNT, AFTER, LIMIT, AMOUNT, AMOUNT_AFTER = '98207', '98208', '98240', '982,407,915', '982,226,540'


def sample(kind):
    """A made-up bad text per rule, built at run time (this file holds no such literal)."""
    return {
        'uid': 'UID:0' + AMOUNT.replace(',', ''),   # no account ID starts with 0
        'balance': 'coins ' + AMOUNT,
        'stamina': f'stamina {COUNT}/{LIMIT}',
        'mail': 'someone' + '@' + 'corp-' + 'mail.com',
        'count': 'souls ' + COUNT,
        'held': '使用後將剩餘' + COUNT + '粒魔法石',
        'note': f'+1 Magic Stone ({COUNT} to {AFTER})',
        'serial': 'adb -s ' + 'a1' + 'b2c3d4',
        'ip': 'host ' + '.'.join(map(str, (192, 168, 7, 21))),
        'userpath': 'C:' + '\\Users\\' + 'zz' + 'person' + '\\Desktop',
    }


# What a finding asks for, in this order. The allow list is the last way: a number of the game in it would also pass as a count of the account.
WHAT_TO_DO = (
    'private data, or a number that reads like it (no value is printed). Take the first of these that fits:\n'
    '1. A count, a balance or data of a person: take it out. A note says the change (+1, the fee, the reward), never the balance. A fixture gets its neutral value from the script that builds it.\n'
    '2. A number of the game (a skill text, a price, a reward, a cost): say what it is: "+1 for the first clear", "5 to 7 moves", "costs 10 to 40 stamina". If a text of the game must stay as it is (rule held), '
    'add the word before the number to GIVEN_RE, or a look-around to the pattern, and the text to GAME. Such a number never goes into an allow list.\n'
    '3. A made-up value of a fixture: one entry in the allow list, for this rule and this kind of sentence only, with its reason.\n')


class PrivacyTree(unittest.TestCase):
    def test_tree_is_clean(self):
        found = scan_tree(ROOT)
        lines = [f'{rel}: {rule} at line(s) {sorted(set(numbers))[:5]}' for (rel, rule), numbers in sorted(found.items())]
        self.assertEqual(lines, [], WHAT_TO_DO + '\n'.join(lines))

    def test_the_failure_text_names_the_allow_list_last(self):
        places = [WHAT_TO_DO.index(part) for part in ('take it out', 'say what it is', 'GIVEN_RE', 'never goes into an allow list', 'one entry in the allow list')]
        self.assertEqual(places, sorted(places))

    def test_regenerating_the_ocr_cache_scrubs_before_it_writes(self):
        source = (ROOT / '.agents' / 'skills' / 'tos-phone-tour' / 'scripts' / 'ocr_cache.py').read_text(encoding='utf-8')
        save = source[source.index('def _save'):source.index('atexit.register(_save)')]
        self.assertIn('ocr_scrub.scrub_cache(_cache)', save)
        self.assertLess(save.index('ocr_scrub.scrub_cache(_cache)'), save.index('FIXTURE.write_text'))

    def test_ocr_fixture_has_no_pending_scrub(self):
        cache = json.loads((ROOT / OCR_FIXTURE).read_text(encoding='utf-8'))
        self.assertEqual(ocr_scrub.pending_kinds(cache), {})
        self.assertGreater(len(cache), 100)   # the file is the real fixture, not an empty one


class HeldCounts(unittest.TestCase):
    """Work order 144 (issue #116): the rule `held`. A number meets its sentence at run time only (this file holds no such sentence with a number). {n}: the count, {m}: its limit."""
    RECORDED = (   # as the real OCR reads the two recorded refill offers and the three recorded donations of coins to the guild
        '使用後將剩餘{n}粒魔法石', '使用後將剩餘{n}支體力藥水', '使用後將剩餘{n}支體力藥水100點', '將當前體力{n}點回復至滿', '回復至{n}點', '後你将剩餘{n}金')
    OTHERS = (     # the same words in the other script, with blanks or signs, and forms that nobody recorded yet
        '使用后将剩余{n}粒魔法石', '使用後将剩馀 {n} 粒魔法石', '剩下 {n} 粒', '剩餘 **{n}** 粒魔法石', '當前體力：{n}', '目前體力 {n} 點', '現有魔法石：{n}', '持有 {n} 粒魔法石', '魔法石：{n}',
        '魔法石{n}粒', '{n}粒魔法石', '魔法石數量：{n}', '| 魔法石 | {n} |', '魔法石（{n}）', '擁有金幣 {n}', '持有 {n} 金幣', '目前 {n} 靈魂', '還有 {n} 靈魂', '現有 {n} 粒', '持有：{n}', '目前持有：{n}', '持有數量 {n}',
        '剩餘次數：{n}/5', '挑戰次數 {n}/5', '門票：{n} / 5', '戰魄 {n}/5', '目前持有 / 需要 {n} / 50', '體力不足 {n}/50', '背包 {n}', '召喚獸背包：{n}', '背包空間 {n}', '背包上限已滿 {n}')
    CLOSE = (      # a count beside the words that make a number of the game: still a finding
        '回復生命力後剩 {n} 粒', '剩下 {n} 粒，或以魔法石補充', '現有 {n} 粒，消耗現有 20% 生命力', '目前持有/需要 {n} 粒魔法石', '| 目前持有/需要 | 魔法石 {n} |', '消耗 5 粒魔法石後，魔法石 {n} 粒', '消耗後剩餘 {n} 粒魔法石', '消耗後：魔法石 {n} 粒', '所以魔法石 {n} 粒',
        '獎勵領取後：魔法石 {n} 粒', '首次通關後：{n} 粒魔法石', 'after first clear: {n} 魔法石', 'After the first clear: 魔法石 {n}', 'After the first clear reward: {n} 魔法石')
    CLEAR = ('First clear: {n} 魔法石', 'First clear: 魔法石 {n}', 'first-clear reward: {n} 魔法石', '首次通關：魔法石 {n} 粒', '首通 {n} 粒魔法石', 'wiki box: {n} 魔法石', 'the wiki box of the page says {n} 魔法石')   # one digit: the reward
    GAME = (       # a price, a reward, a stage cost, a task, a skill text, a battle, the time of an event: the same number for every player
        '以1粒魔法石完全回復體力', '使用1支體力藥水100點 回復體力', '使用1支體力藥水 回復體力', '獲贈 1 粒魔法石', '會獲得1粒魔法石', '可以獲得魔法石 1 粒', '9 ★-1粒魔法石', '魔法石×3', '魔法石, battle (3/5)', '進行魔法石抽卡10次',
        '消耗3000點體力', '體力：15', '所需金幣：200,000', '剩餘戰力點 1450', '剩餘力點 1522', '剩餘回合：3', '剩餘 21 小時', '剩餘生命力 45%', '剩餘的回復力會轉化為攻擊力', '進場時，敵人會擁有 30 層陰之氣',
        '該成員的心動值每持有 5：增加 3 連擊', '可以持有刻印 (上限 12)', '當前生命力變為 100%', '生命力回復至 100%', '背包上限已滿 (2026-12-17)', '背包 | 271,2196 |',
        # Skill texts and rewards of the local wiki copies and stage notes (review of order 144), and a price behind its word
        '首回合敵人會令召喚師生命力剩 1 點，並將心符石轉化為光符石', '首回合敵人會讓召喚師的生命力剩 1 點及隨機電擊 4 粒符石', '當敵人生命力剩 1 點時，會完全回復生命力', '若場上剩下 2 粒或以下的水符石，隨機將 2 直行的符石轉化為水符石',
        '消耗現有 20% 生命力 (生命力為 1 時無法發動技能)', '消除現有 30% 的生命力', '若敵方生命力 > 15% ⇒ 消耗敵方現有 40% 生命力', 'First clear: 1 魔法石 (wiki 「首次通關獎勵」 box)', 'first clear: 龍刻 自選; wiki box: 1 魔法石. Phone: NEW.',
        'Stone: the wiki box of the page says 1 魔法石', 'First clear reward: 魔法石 1', 'first-clear reward: 1 魔法石', '首次通關獎勵：魔法石 1 粒', '首次通關：1 粒魔法石', '| 首次通關獎勵 | 魔法石 1 粒 |', '每天可得魔法石 1 粒', '需要 5 粒魔法石', '需要：魔法石 5 粒', '| 需要 | 5 粒魔法石 |',
        '復活一次消耗 1 粒魔法石', '消耗魔法石 5 粒', '消耗：魔法石 5 粒', '花費了 5 粒魔法石')
    DIALOG = (     # the whole refill offer (text, x, y): six counts of the account in ten places, and the prices
        ('體力不足', 537, 736), ('目前持有/需要', 320, 865), ('{0} / 50', 822, 865), ('以1粒魔法石完全回復體力', 613, 963), ('將當前體力{0}點回復至{1}點', 614, 1010), ('使用後將剩餘{2}粒魔法石', 614, 1042),
        ('使用1支體力藥水100點回復體力', 613, 1141), ('將當前體力{0}點回復至{3}點', 614, 1187), ('使用後將剩餘{4}支體力藥水100點', 615, 1220), ('使用1支體力藥水回復體力', 614, 1317),
        ('將當前體力{0}點回復至{1}點', 614, 1364), ('使用後將剩餘{5}支體力藥水', 614, 1398), ('確定', 335, 1536), ('取消', 740, 1536))

    @staticmethod
    def files(rows):
        """{form: file text} of OCR rows (text, x, y) in every form that the tools and the fixtures of this repository write."""
        box = lambda x, y: [[x - 90, y - 20], [x + 90, y - 20], [x + 90, y + 20], [x - 90, y + 20]]
        short, long = [[t, .978, x, y] for t, x, y in rows], [dict(text=t, score=.978, box=box(x, y)) for t, x, y in rows]
        raw = [[[[a + 1 / 3, b + 1 / 7] for a, b in box(x, y)], t, 2.93 / 3] for t, x, y in rows]   # the numbers of RapidOCR have up to 17 digits
        return {
            'raw OCR (ocr_cache.py, replay133.py --ocr)': json.dumps(raw, ensure_ascii=False, separators=(',', ':')),
            'rows.json (work order 133)': '{\n"a.png": ' + json.dumps(short, ensure_ascii=False) + '\n}\n', 'boxes.json (work order 95)': json.dumps(short, ensure_ascii=False, indent=0, separators=(',', ':')),
            'ocr.py --json': json.dumps(long, ensure_ascii=False), 'ocr.py': '\n'.join(f"{r['text']}\t{r['score']:.3f}\t{r['box']}" for r in long),
            'escaped': json.dumps(short), 'escaped twice': json.dumps(json.dumps(short)), 'a typed list in a test': '    rows = [' + ',\n            '.join(f"('{t}', {.98}, {x}, {y})" for t, x, y in rows) + ']\n',
        }

    def test_every_count_of_a_sentence_is_found(self):
        """Counts of five and nine digits, with and without a comma, and in the recorded forms EVERY count of one to three digits (in the others every ninth): some of these have the shape of a placeholder
        (ocr_scrub.is_placeholder_digits), and none may pass by it."""
        for sentence in self.RECORDED + self.OTHERS + self.CLOSE:
            bag = '背包' in sentence
            for n in (COUNT, f'{int(COUNT):,}', AMOUNT):
                n += '/' + LIMIT if bag else ''
                with self.subTest(sentence=sentence, n=n):
                    text = 'one line\n' + sentence.format(n=n) + '\n'
                    self.assertEqual([number for number, _ in held_counts(text)], [2])
                    self.assertIn(('held', 2), scan_text('notes.md', text))
            small = SMALL if sentence in self.RECORDED else SMALL[::9]
            with self.subTest(sentence=sentence, n='small'):
                self.assertEqual([number for number, _ in held_counts('\n'.join(sentence.format(n=f'{n}/{n + 5}' if bag else n) for n in small))], list(range(1, len(small) + 1)))

    def test_the_reward_of_a_first_clear_has_one_digit(self):
        for sentence in self.CLEAR:
            text, more = '\n'.join(sentence.format(n=n) for n in SMALL[:200]), [n + 1 for n in SMALL[10:200]]
            self.assertEqual([number for number, _ in held_counts(text)], more, sentence)
            self.assertEqual([number for rule, number in scan_text('notes.md', text) if rule == 'count'], more if '魔法石 {n}' in sentence else [], sentence)

    def test_a_count_that_ocr_read_as_letters_is_found(self):
        for letters in ('l', 'O', 'S', 'lO', 'IB'):
            for sentence in ('使用後將剩餘{n}粒魔法石', '使用後將剩餘{n}支體力藥水', '剩下 {n} 粒', '剩餘魔法石 {n} 粒'):
                self.assertEqual([number for number, _ in held_counts('one line\n' + sentence.format(n=letters))], [2], (sentence, letters))
        for text in ('剩餘 N 粒魔法石', '剩餘 X 粒', '剩餘{n}粒', '剩餘{}粒', '| 剩餘 | 粒數 |', '剩餘粒數', '剩下 Boss', '生命力剩 l 粒'):
            self.assertEqual(held_counts(text), [], text)

    def test_the_whole_refill_offer_in_every_form_of_a_file(self):
        now, limit, stones, more, large, small = numbers = [str(n) for n in MADE_UP[0][3:43:7]]
        stamina = [self.DIALOG[2][0].format(now).replace(' ', ''), *[now, limit] * 2, now, more]
        for form, text in self.files([(t.format(*numbers), x, y) for t, x, y in self.DIALOG]).items():
            with self.subTest(form):
                self.assertEqual(sorted(count for _, count in held_counts(text)), sorted([*stamina, stones, large, small]))   # the ten places, no price
        for form, text in self.files([(t.format(now, limit, NEUTRAL, more, NEUTRAL, NEUTRAL), x, y) for t, x, y in self.DIALOG]).items():
            self.assertEqual(sorted(count for _, count in held_counts(text)), sorted(stamina), f'{form}: the neutral value stands for what is left, and only for it')

    def test_a_count_is_found_behind_its_label(self):
        """The label and the count are two OCR texts. OCR splits `N/M` too (recorded for the full backpack), and it can cut a sentence at its number."""
        labels = ((1, '目前持有/需要', '{n} / {m}'), (1, '持有/需求：', '{c}/{d}'), (1, '目前持有/需要', '{n}', '/{m}'), (1, '目前持有/需要', '/{m}', '{n}'), (1, '剩餘次數：', '{n}/{m}'),
                  (1, '背包上限已滿', '{n}/{m}'), (1, '背包上限已滿滿', '{n} /{m}'), (1, '背包已滿', '/{m}', '{n}'), (1, '使用後將剩餘', '{n}', '粒魔法石'), (2, '將當前體力', '{n}', '點回復至', '{m}', '點'),
                  (1, '體力不足', '{n} / {m}'), (1, '持有', '{n}'), (1, '魔法石', '{n}'), (1, '挑戰次數', '{n}/{m}'), (1, '戰魄', '{n}/{m}'))
        for numbers in (dict(n=COUNT, m=LIMIT, c=AMOUNT, d=AMOUNT_AFTER), *(dict(n=n, m=n + 5, c=n, d=n + 5) for n in SMALL[::97])):
            for want, *texts in labels:
                for form, text in self.files([(t.format(**numbers), 540, 700 + 60 * i) for i, t in enumerate(texts)]).items():
                    if form == 'ocr.py' and '{n}' in texts:
                        continue   # a lone number without quotes looks like a coordinate there
                    with self.subTest(texts=texts, form=form, made_up=numbers['n'] == COUNT):
                        self.assertEqual(len(held_counts(text)), want)
                        self.assertEqual(held_counts(text, labels=False), [])

    def test_the_ocr_fixture_is_checked_for_sentences_only(self):
        """The limit of this rule: a label and its number in two texts of the OCR fixture belong to ocr_scrub (rule `ocr`), a sentence with its number does not pass there either."""
        sentence, pair = self.files([(self.RECORDED[0].format(n=COUNT), 614, 1042)])['escaped'], self.files([('剩餘次數：', 540, 700), (f'{COUNT}/{LIMIT}', 540, 760)])['escaped']
        self.assertEqual((held_lines(OCR_FIXTURE, sentence), held_lines(OCR_FIXTURE, pair)), ([1], []))
        self.assertEqual((held_lines('fixtures/other.json', sentence), held_lines('fixtures/other.json', pair)), ([1], [1]))

    def test_the_numbers_of_the_game_do_not_fire(self):
        for text in self.GAME:
            with self.subTest(text):
                self.assertEqual(scan_text('notes.md', text), [])
                for form, written in self.files([(text, 540, 700), ('確定', 335, 1536)]).items():
                    self.assertEqual(held_lines('rows.json', written), [], form)
        self.assertEqual(held_counts(f"dict(word='魔法石', name='ab', port='{COUNT}')"), [], 'a lone number behind another text is not the count of the label')

    def test_a_value_of_the_allow_list_passes_in_its_own_kind_of_sentence_only(self):
        """Review of order 144: a list by value alone lets the number of one text pass in every sentence. {n}: the value."""
        bag = next(iter(ALLOW['held', 'backpack']))
        left, stones, holds, bags, others = (self.RECORDED[0], '剩餘次數：{n}'), ('{n} 粒魔法石', '魔法石：{n}'), ('持有 {n} 粒魔法石', '現有 {n} 粒', '目前持有 / 需要 {n}'), ('背包 {n}', '背包上限已滿 {n}'), ('將當前體力{n}點回復至滿', '回復至{n}點')
        for value, passes, fails in ((NEUTRAL, left + stones, holds + others + ('門票：{n} / 5', '背包 {n}/{n}', '背包上限已滿 {n}/{n}')), (bag, bags, left[1:] + holds[2:] + ('體力不足 {n}', '挑戰次數 {n}', '戰魄 {n}'))):
            for sentence in passes:
                self.assertEqual(held_counts(sentence.format(n=value)), [], sentence)
                for near in (value[:-1], value[1:], value + value[-1], value[0] + value, value[::-1], *([f'{int(value):,}'] if value == NEUTRAL else [])):
                    self.assertEqual(len(held_counts(sentence.format(n=near))), 1, (sentence, near))
            for sentence in fails:
                self.assertEqual(len(held_counts(sentence.format(n=value))), 1, sentence)
        cut = ((NEUTRAL, 0, '使用後將剩餘', '粒魔法石'), (NEUTRAL, 0, '魔法石'), (NEUTRAL, 1, '目前持有/需要'), (NEUTRAL, 1, '擁有'), (NEUTRAL, 1, '現有'), (NEUTRAL, 1, '將當前體力', '點'), (NEUTRAL, 1, '目前體力'), (NEUTRAL, 1, '回復至', '點'),
               (NEUTRAL, 1, '體力不足'), (NEUTRAL, 1, '門票'), (f'{NEUTRAL}/{LIMIT}', 0, '剩餘次數'), (f'{NEUTRAL}/{NEUTRAL}', 1, '背包已滿'), (bag, 0, '背包已滿'), (bag, 1, '目前持有/需要'), (bag, 1, '剩餘次數'), (bag, 1, '魔法石'))
        for value, want, label, *rest in cut:   # the same behind a label, as the next text
            for form, text in self.files([(t, 540, 700 + 60 * i) for i, t in enumerate((label, value, *rest))]).items():
                if form != 'ocr.py':   # a lone number without quotes looks like a coordinate there
                    self.assertEqual(len(held_counts(text)), want, (form, label))

    def test_each_entry_of_the_allow_list_still_has_its_place(self):
        """The list has four entries for three places of the tree. An entry without a place would only let a count in: take it out."""
        folder = '.agents/skills/tos-phone-tour/scripts/'
        places = {('held', 'left'): 'fixtures/wo133/rows.json', ('held', 'stones'): 'fixtures/wo133/rows.json', ('held', 'backpack'): 'fixtures/entry/boxes.json', ('note', 'stamina'): 'test_wo95_entry.py'}
        self.assertEqual({key: len(values) for key, values in ALLOW.items()}, dict.fromkeys(places, 1))
        for key, file in places.items():
            text = (ROOT / folder / file).read_text(encoding='utf-8')
            self.assertEqual(scan_text(folder + file, text), [])
            entry = dict(ALLOW[key])
            ALLOW[key].clear()
            try:
                self.assertEqual([rule for rule, _ in scan_text(folder + file, text)], [key[0]], key)
            finally:
                ALLOW[key].update(entry)

    def test_a_new_file_with_a_made_up_count_fails_the_tree_scan(self):
        """The case of issue #116: a fixture with the rows of a recorded dialog."""
        rows = [(self.RECORDED[0], 614, 1042), ('確定', 335, 1536)]
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['git', 'init', '-q', tmp], check=True)
            for count, want in ((NEUTRAL, {}), (COUNT, {('fixtures/rows.json', 'held'): [2]})):
                path = Path(tmp) / 'fixtures' / 'rows.json'
                path.parent.mkdir(exist_ok=True)
                path.write_text(self.files([(t.format(n=count), x, y) for t, x, y in rows])['rows.json (work order 133)'], encoding='utf-8')   # not added to git
                self.assertEqual(scan_tree(tmp), want, count)

    def test_a_known_line_opens_itself_only(self):
        one = self.RECORDED[0].format(n=COUNT)
        for file, part, count in KNOWN_HELD:
            line = part + ' ' + one * count
            self.assertEqual(held_lines(file, line), [], file)
            self.assertEqual(len(held_lines(file, line + one)), count + 1, 'one more count on the line')
            self.assertEqual(len(held_lines(file, one)), 1, 'another line of the file')
            self.assertEqual(len(held_lines('docs/other.md', line)), count, 'the same line in another file')

    def test_the_known_lines_still_need_their_entry(self):
        """After a scrub the entry would let a new count in: take it out of KNOWN_HELD."""
        for file, part, count in KNOWN_HELD:
            text = (ROOT / file).read_text(encoding='utf-8')
            lines = text.split('\n')
            here = [number for number, _ in held_counts(text) if part in lines[number - 1]]
            self.assertTrue(part not in text or len(here) == count, f'{file}: {len(here)} counts on this line, KNOWN_HELD says {count}')


class NoteBalances(unittest.TestCase):
    """Work order 144 round 2 (issue #116): the rule `note`. Every balance is made up and meets its words at run time only. {a}, {b}: the balance before and after, {m}: its limit, {c}, {d}: coins."""
    NUMBERS = ({'a': COUNT, 'b': AFTER, 'm': LIMIT, 'c': AMOUNT, 'd': AMOUNT_AFTER}, {'a': '98213', 'b': '98214', 'm': '98,240', 'c': '982407915', 'd': '982226540'}, {'a': AFTER, 'b': COUNT, 'm': LIMIT, 'c': '982.4M', 'd': '982.2M'})
    SCRUBBED = (   # small copies of tracked notes: (text, a balance at its place, what a note says instead)
        ('| Stage | Stones | Source |\n|---|---|---|\n| 特訓 II (10 stamina) | +1{} | SUN |\n', ' ({a} to {b})', ''),
        ('| Stage | Stones | Source |\n|---|---|---|\n| I, II, III | +1 each{} | SUN |\n', ' ({a} to {b})', ''),
        ('| Stage | Stones | Source |\n|---|---|---|\n| I (WEEKLY, 10 stamina, 5 battles) | **none** ({}) | SUN |\n', 'stayed at {a}', 'the count did not change'),
        ('| Group | Stamina | Coins at 確定 | Source |\n|---|---|---|---|\n| 地獄 | 50 | 250,000 | paid once ({} +55,382 reward) |\n', '{c} to {d} with', '-250,000 fee,'),
        ('{{\n "where": "Stage II (30 stamina)",\n "note": "6 moves (1 hand move); +1 Magic Stone{}."\n}}\n', ' ({a} to {b})', ' for the first clear'),
        ('file,lines,claim\nplaces.md,4,"Progress record of the task: {}, two stages open",history\n', 'stamina about {a}/{m}', 'goal 1,000 stamina'),
        ('file,lines,claim\nplaces.md,5,"Later readings: {}; read the board",history\n', 'stamina {m}', 'not written'),
    )
    FORMS = (      # forms of the local reports, and near ones
        'Magic Stones: {a} → {b}', 'Magic Stones **{a} → {b}** (+1)', '+1 stone ({a}→{b})', '+1 stone (→{b})', '+1 Magic Stone, {a} → {b}', 'stones {a} -> {b}, coins +300', 'First clear: **{a} → {b} stones**', 'stones {a} to {b}',
        'increased the stones from {a} to {b}', 'one stone. The balance rose from {a} to {b}.', '+1 stone for the first clear on 2026-12-13 ({a} to {b})', '{a} stones to {b} stones', '{a} → {b} (+1 Magic Stone)', 'coins **{a}** → **{b}**', '| 3 | Magic Stones | {a} to {b} |', '| 體力: the task of the week | about {a}/{m} (bar only) |', '| Stamina | bar | ~{a} of {m} |', 'the stamina task is at the bar, about {a}/{m}', '"stones": "{a} to {b}"', "stones of the user's account, {a} to {b}", '獲贈 1 粒魔法石 ({a} → {b})',
        '體力由 {a} 降至 {b}', '魔法石 {a} 粒變成 {b}', 'coins went {c} → {d} = -250,000 fee', 'coins {c} to {d}', '{c} => {d} coins', 'Stamina [{a}/{m}](a.png) → [{b}/{m}](b.png)', '| Magic Stones | {a} to {b} |', 'stones: from {a} down to {b}',
        'stamina about {a}', 'stamina about {a}/{m}', 'stamina: {a} of {m}', 'Stamina was {a}/{m} before the entry', 'Stamina: it reads {a}/{m}', 'the stamina reading was {a}/{m}', 'the stamina bar ~{a}/{m}', '{a}/{m} stamina', '[{a} of {m} stamina](x.png)',
        'stamina {m}', 'stamina: {m}', '"stamina": {m}', 'stamina_before = {m}', 'stamina now {a}', 'stamina {a} left', 'Stamina after stage 5: {a}', '{a} stamina left', 'the refill brought the stamina back to {m}', 'stamina is {m}',
        'stones stayed at {a}', 'no stones spent, still at {a}', 'Magic Stones unchanged at {a}', 'Magic Stones did not change ({a})', 'the stone count is unchanged: {a}', 'The user is at {a} stones', 'We ended the night with {a} Magic Stones',
        'stamina at the start of the run: {a}', 'Magic Stones: still {a}', 'Magic Stones went up to {a}', 'the stones are {a} now', 'stone count {a}', 'coins now {c}', 'Coins are at {c}', 'the coin balance is {c}', 'balance: {a}', '+1 stone ({a})', '+1 stone, now {a}',
        'stamina limit {m}', 'a balance of {a} stones', '30 stamina of {m}', 'the stones counter shows {a}', '{a} ⇢ {b} stones', 'his {a} stones', "the user's {a} stones", 'account: {a} stones', '{a} Magic Stones in the account',
        '{a} Magic Stones left', '{a} stones remain', '{a} stones before, more after', 'The user has {a} Magic Stones', 'You have about {a} coins', 'still {a} stones', 'stones before the run: {a}')
    GAME = (       # the change, a cost, a reward, a rate, a range of costs, a number of something else: the same for every player, or no balance
        '+1 Magic Stone', '+1 each, -55 keys, coins +8,540', 'costs 5 Magic Stones, ten cost 50', '3 stones per finished row', 'stones are 3 per row', 'gave 50 souls and 400 coins; eight gave 250 souls and 22,400 coins',
        'The coin balance changed by -49,500 fee + about 51,530 stage reward (net +2,030)', '30 stamina, 5 battles', '30 stamina 200,000 coins', 'stamina 30, coins 200000', 'stamina is 50 for this stage', 'spend 1,000 stamina in total',
        'costs 10 to 40 stamina', '(15 to 20 stamina)', 'a fee of 200,000 to 250,000 coins', 'stamina cost 10 to 40', 'coin fees 200,000 / 250,000 / 500,000', '10-40 stamina', 'one point of stamina per 8 minutes', 'stamina is about 8 minutes per point',
        'the Magic Stone count (1 to 3 digits)', 'a soul count of 1 to 5 digits', '15 stamina, 5 to 6 battles', '15 stamina, waves 2 to 3', 'stamina 30, HP 5,891,630 to 4,000,000', 'no coins, boss 5,891,630 to 4,000,000 HP', 'the stamina bar at y 2060 to 2150',
        'the stone run, rows 2 to 3', 'the stone run of group 2 to 3', 'levels 1 to 3 (5 stones each)', "['no stones', 'group 2 to 3']", '| Stage | Cost | Text |\n|---|---|---|\n| I | 30 stamina, 3 battles | group 2 to 3 |', '30 stamina, no fee; group 2 to 3',
        'full stamina at 16:20 to 17', '30 stamina, open 12-16 to 17', '30 stamina, open 12–16 to 17', 'no stones (12–15)', 'a stone each 5 to 6.5 minutes', 'the stamina bar is at 100%', 'the stamina (418, 2060) of a frame', 'a reward in coins (300)', 'coins of 3 chests', 'coins and stones in notes, items 1 to 5', 'the coins at 確定: 250,000', 'no stones, the file stays at 60 lines', 'the stamina of 2 entries is 60', 'spend 30 stamina before noon',
        'the coin counter went 5 -> 6', 'score of the coin template 0.71 to 1.0', 'stamina countdown 06:05 to 04:05', '30 stamina, open 2026-12-16 to 2026-12-17', 'stamina recovers (user, 2026-12-08)', "'stamina': (418, 2060, 660, 2150)",
        '| Stage | Stamina |\n|---|---|\n| I | 30 |\n| II | steps 5 to 7, HP 900 to 400, still 3 turns |\n| III | about 5 turns, about 20 percent |\n| IV | about 40 |', 'milestones 5 to 6, the coincidence went from 1 to 3', 'nothing about money: combos 5 -> 6, now 7',
        '- **Magic Stones:** +1 for the first clear', '| Stage | Stamina | Moves |\n|---|---|---|\n| I | 30 | 5 to 7 moves |')   # as the failure text says it (review of order 144)
    GAME_COSTS = (     # (form, ranges that pass, ranges that do not): stage costs and fees of the game, and the limits of the rule
        ('{} to {} stamina', (('10', '40'), ('10', '99')), (('10', '100'), ('40', '10'), ('40', '40'))), ('stamina cost {} to {}', (('10', '40'),), (('10', '100'), ('40', '10'))),
        ('{} to {} coins', (('200,000', '250,000'), ('200k', '250k'), ('200,000', '1,000,000')), (('250,000', '200,000'), ('200,000', '250,500'), ('200,500', '250,000'), ('200,000', '1,001,000'), ('3', '4'))),
        ('{} -> {} stamina', (), (('10', '40'),)), ('{} → {} coins', (), (('200,000', '250,000'),)), ('{} to {} stones', (), (('1', '3'), ('1,000', '2,000'))), ('stamina {} to {}', (), (('10', '40'),)))
    GAME_HP = '5,891,630'   # the life points of a boss
    GAME_AMOUNTS = (('coins {}', ('1.5M', '9.9 M', '250k'), ('10M', '982.4M', '982 M')), ('sold for {} coins', ('1.5M', '5 M', '400k'), ('10 M', '982.4M')), ('coins: about {}', (), ('1.5M', '982.4M')))   # prices that pass, amounts that do not

    @staticmethod
    def lines(text, rule='note'):
        return sorted({number for name, number in scan_text('docs/notes.md', text) if name == rule})

    @staticmethod
    def small(form, numbers=SMALL):
        """One text with a line of FORM for each count of NUMBERS ({n} or {a}, and the next one {k} or {b}). {m}: a limit of three digits."""
        return '\n'.join(form.format(n=n, a=n, k=n + 1, b=n + 1, m=100 + n % 900, c=AMOUNT, d=AMOUNT_AFTER) for n in numbers)

    def test_the_balance_of_a_scrubbed_note_fails_and_the_change_passes(self):
        for numbers in (*self.NUMBERS, *(dict(a=n, b=n + 1, m=1000 + n, c=AMOUNT, d=AMOUNT_AFTER) for n in SMALL[::37])):
            for text, balance, change in self.SCRUBBED:
                with self.subTest(text=text, made_up=numbers in self.NUMBERS):
                    self.assertEqual(self.lines(text.format(balance.format(**numbers))), [1 + text[:text.index('{}')].count('\n')])
                    self.assertEqual(scan_text('docs/notes.md', text.format(change)), [])

    def test_every_form_of_a_balance_is_found(self):
        for form in self.FORMS:
            for numbers in self.NUMBERS:
                with self.subTest(form=form, numbers=numbers['c']):
                    self.assertEqual(self.lines('one line\r\n' + form.format(**numbers) + '\r\nanother line'), [2])
            with self.subTest(form=form, numbers='small'):
                self.assertEqual(self.lines(self.small(form, SMALL[::37])), list(range(1, len(SMALL[::37]) + 1)))

    def test_the_changes_and_the_numbers_of_the_game_do_not_fire(self):
        for text in self.GAME:
            with self.subTest(text):
                self.assertEqual(scan_text('docs/notes.md', text), [])

    def test_no_small_count_has_a_shape_that_passes(self):
        """The trap of round 1: some small counts are placeholders by their shape (ocr_scrub.is_placeholder_digits). Each count from 0 to 999 must be found, here and by the rule `count`."""
        self.assertTrue(any(is_placeholder_digits(str(n)) for n in SMALL), 'why these rules ask for the exact value')
        for form in ('+1 Magic Stone ({n} to {k})', '+1 (→{n}) stone, now {n}', 'stones stayed at {n}', '{n} stones left'):
            self.assertEqual(self.lines(self.small(form)), [n + 1 for n in SMALL], form)
        for form in ('Magic Stones: {n}', 'souls {n}', '- 魔法石: {n}', 'First clear reward: Magic Stones {n}'):   # write +1 for an English reward
            self.assertEqual(self.lines(self.small(form), 'count'), [n + 1 for n in SMALL], form)

    def test_a_table_names_the_currency_in_its_header_or_in_its_first_cell(self):
        row = '| II | text | +1 ({a} to {b}) | none, stayed at {a} |'.format(**self.NUMBERS[0])
        table = lambda header, *rows: '\n'.join((header, '|---|---|---|---|', *rows))
        self.assertEqual(self.lines(table('| Stage | Text | Note | Source |', row, row)), [])
        self.assertEqual(self.lines(table('| Stage | Text | Note | Stones |', row, row)), [3, 4], 'the header, also of another column')
        self.assertEqual(self.lines(table('| Stage | Text | Note | Source |', row, row.replace('II', 'Magic Stones'), row)), [4], 'the first cell, for its own row only')
        self.assertEqual(self.lines(table('| Stage | Text | Note | Stones |', '| I | | | |') + '\n\n' + row), [], 'another table')

    def test_a_range_of_costs_passes_by_its_numbers(self):
        for form, passes, fails in self.GAME_COSTS:
            for want, pairs in (([], passes), ([1], fails)):
                for pair in pairs:
                    self.assertEqual(self.lines(form.format(*pair)), want, (form, pair))
        for low, high in ((f'{COUNT}/{LIMIT}', f'{AFTER}/{LIMIT}'), (COUNT, AFTER)):
            self.assertEqual(self.lines(f'{low} to {high} stamina'), [1])
        for text in (self.small('{n}/{m} to {k}/{m} stamina'), '\n'.join(f'{n}/{n + 5} to {n}/{n + 6} stamina' for n in SMALL)):
            self.assertEqual(self.lines(text), [n + 1 for n in SMALL], 'a reading with its limit is never a range of costs')

    def test_a_rounded_amount_of_coins_is_a_balance_from_ten_million_on(self):
        for form, passes, fails in self.GAME_AMOUNTS:
            for want, values in (([], passes), ([1], fails)):
                for value in values:
                    self.assertEqual(self.lines(form.format(value)), want, (form, value))

    def test_a_number_of_something_else_passes_only_beside_its_word(self):
        for form, found in (('stones, steps {n} to {k}', False), ('stones (steps, {n} to {k})', True), ('stones {n} to {k} digits', False), ('stones {n} to {k}, digits', True), ('stones, HP {n} to {k}', False),
                            ('stones and HP, now {n} to {k}', True), ('coins, stage {n} to {k}', False), ('the stones after this stage {n} to {k}', True), ('the coins of the run {n} to {k}', True)):
            self.assertEqual(self.lines(self.small(form, SMALL[:120])), [n + 1 for n in SMALL[:120]] if found else [], form)
        self.assertEqual(self.lines(f'coins over all runs {AMOUNT} to {AMOUNT_AFTER}'), [1], 'an amount is not the number of a run')

    def test_the_value_of_the_allow_list_passes_beside_the_word_stamina_only(self):
        value = next(iter(ALLOW['note', 'stamina']))
        now, limit = value.split('/')
        for form, sign in (('not enough stamina: {}', ' of '), ('{} stamina', '/')):   # "stamina: N/M" belongs to the older rule `stamina`
            for text in (value, f'{now} / {limit}', f'{now} of {limit}'):
                self.assertEqual(self.lines(form.format(text)), [], text)
            for near in ((now + now[-1], limit), (now[0] + now, limit), (now, limit + limit[-1]), (now, limit[0] + limit), (limit, limit)):
                self.assertEqual(self.lines(form.format(sign.join(near))), [1], near)
        for form in ('coins {} left', 'balance {}', 'the stones: about {}', 'stamina stayed at {}', '{} to {} stamina', 'stamina went {} -> {}'):
            self.assertEqual(self.lines(form.format(value, value)), [1], form)
        self.assertEqual(self.lines(f'stones {NEUTRAL} to {NEUTRAL}'), [1], 'the neutral value of a fixture has no place in a note')

    def test_the_older_rules_read_a_count_before_a_sign_and_coins_behind_words(self):
        for rule, text in (('count', f'Magic Stones {COUNT}.'), ('count', f'stones {COUNT}, keys'), ('count', f'"stones": {COUNT},'), ('count', f'- **Magic Stones:** {COUNT}'), ('count', f'Magic Stones (HUD): {COUNT}'),
                           ('count', f'souls {int(COUNT):,}'), ('balance', f'coins {AMOUNT}, keys'), ('balance', f'the coins fell by the fee to {AMOUNT}, keys'), ('balance', f'coins after the entry: {AMOUNT}')):
            self.assertEqual(self.lines(text, rule), [1], text)
        for text in ('stones +2, keys', 'stones 19/21', 'souls +250.', 'coins fell by 250,000', 'coins for the boss with HP: {hp}', 'coins for a boss of {hp} HP', 'no coins; the boss is at {hp}', 'coins, boss {hp}'):
            self.assertEqual(scan_text('docs/notes.md', text.format(hp=self.GAME_HP)), [], text)

    def test_what_the_rule_does_not_read(self):
        """The limits that the header of this file names. A form that a later order adds moves from here to FORMS."""
        for form in ('{a} Magic Stones and {a} stamina', 'stones {a}-{b}', 'stones {a}/{b}', 'stones: five to six', '# Magic Stones\n\n- 特訓 II: +1 ({a} to {b})', 'It gave a stone. Then {a} to {b}.', '| Stage | Stones |\n|---|---|\n| II | {a} |',
                     'keys {a} -> {b}', 'arena tickets {a} to {b}', 'backpack {a}/{b} to {b}/{b}', 'free revives {a} to {b}'):
            self.assertEqual(self.lines(form.format(**self.NUMBERS[0])), [], form)
        self.assertEqual(self.lines(self.small('stamina {n}')), [n + 1 for n in SMALL[100:]], 'two digits: a stage cost')

    def test_a_new_note_with_a_made_up_balance_fails_the_tree_scan(self):
        text, balance, change = self.SCRUBBED[0]
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['git', 'init', '-q', tmp], check=True)
            for part, want in ((change, {}), (balance.format(**self.NUMBERS[0]), {('docs/relics.md', 'note'): [3, 3]})):
                path = Path(tmp) / 'docs' / 'relics.md'
                path.parent.mkdir(exist_ok=True)
                path.write_text(text.format(part), encoding='utf-8')   # not added to git
                self.assertEqual(scan_tree(tmp), want, part)


class NegativeControls(unittest.TestCase):
    def test_every_rule_fires_on_a_made_up_sample(self):
        for rule, text in sample('x').items():
            with self.subTest(rule=rule):
                self.assertIn(rule, {r for r, _ in scan_text('sample.txt', text)}, text and rule)

    def test_placeholders_do_not_fire(self):
        ok = ['UID' + ':' + '123456789', 'UID:111111111', 'coins 123,456,789', 'coins=12345678', 'coins 150,000', 'coins 12,000,000',
              'stamina 90/100', 'stamina 12/345', 'person@example.com', 'adb -s FAKE0001', 'adb -s emulator-5554',
              'addr 127.0.0.1', 'addr 192.0.2.3:5555', r'C:\Users\user\x', '/Users/user1/x', '/home/user/x', '49,500 coins', '9,900 coins']
        for text in ok:
            with self.subTest(text=text):
                self.assertEqual(scan_text('sample.txt', text), [])

    def test_a_new_untracked_file_with_a_made_up_id_fails_the_tree_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['git', 'init', '-q', tmp], check=True)
            (Path(tmp) / 'clean.txt').write_text('nothing here\n', encoding='utf-8')
            self.assertEqual(scan_tree(tmp), {})
            (Path(tmp) / 'new-note.txt').write_text('helper dialog\n' + sample('x')['uid'] + '\n', encoding='utf-8')   # not added to git
            self.assertEqual(sorted(scan_tree(tmp)), [('new-note.txt', 'uid')])
            (Path(tmp) / '.gitignore').write_text('new-note.txt\n', encoding='utf-8')   # an ignored file is not scanned (screenshots, local data)
            self.assertEqual(scan_tree(tmp), {})

    def test_a_local_or_key_file_is_refused_by_its_name(self):
        for name in ('android/local.properties', 'local.properties', 'android/keystore.properties', 'android/app/release.jks', 'android/Debug.KeyStore', 'a/key.p12', 'key.pfx',
                     'android/app/app-debug.apk', 'app.aab', 'android/release.jks.bak', 'android/local.properties.bak.20260101-000000'):
            with self.subTest(name=name):
                self.assertIn(('localfile', 0), scan_text(name, ''))
        for name in ('android/gradle.properties', 'android/gradle/wrapper/gradle-wrapper.properties', 'android/gradle/wrapper/gradle-wrapper.jar', 'phone/keystore.py', 'docs/apk.md'):
            with self.subTest(name=name):
                self.assertEqual(scan_text(name, ''), [])
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['git', 'init', '-q', tmp], check=True)
            (Path(tmp) / 'app.apk').write_bytes(b'PK\0\0')   # binary: found by its name all the same
            (Path(tmp) / 'local.properties').write_text('', encoding='utf-8')
            self.assertEqual(sorted(scan_tree(tmp)), [('app.apk', 'localfile'), ('local.properties', 'localfile')])

    def test_a_key_or_a_tool_path_in_a_build_file_is_found(self):
        user = 'zz' + 'person'
        bad = {
            'signing': ['storePassword = "x"', 'keyPassword "x"', 'storeFile = file("k")', 'keyAlias=x', 'RELEASE_STORE_PASSWORD=x', 'key.alias=x', 'systemProp.http.proxyPassword=x'],
            'sdkpath': ['sdk.dir=' + 'D\\:\\\\Android\\\\Sdk', 'ndk.dir=/opt/ndk', 'org.gradle.java.home=' + 'C:/jdk-17', 'val sdkDir = "/opt/android"'],
            'userpath': ['x=' + 'C\\:\\\\Users\\\\' + user + '\\\\Sdk', 'x=' + 'C:/Users/' + user],
        }
        for rule, lines in bad.items():
            for line in lines:
                for name in ('android/app/build.gradle.kts', 'android/build.gradle', 'android/gradle.properties'):
                    with self.subTest(rule=rule, line=line, name=name):
                        self.assertIn((rule, 1), scan_text(name, line))
        for line in ('distributionPath=wrapper/dists', 'compileSdk = 35', 'org.gradle.jvmargs=-Xmx1g', 'android.useAndroidX=false', 'distributionUrl=https\\://services.gradle.org/x.zip'):
            with self.subTest(line=line):
                self.assertEqual(scan_text('android/gradle.properties', line), [])
        self.assertEqual(scan_text('docs/note.md', 'the word password in prose'), [], 'the signing rule reads build files only')

    def test_the_android_folder_ignores_its_outputs_and_local_files(self):
        ignored = ['local.properties', 'keystore.properties', 'release.jks', 'debug.keystore', 'key.p12', 'key.pfx', 'x.apk', 'x.aab', 'app/build/outputs/apk/debug/x.txt', 'build/reports/x.html',
                   '.gradle/x.lock', '.kotlin/sessions/x', '.idea/workspace.xml', 'app/app.iml', 'captures/x']
        kept = ['gradlew', 'gradle/wrapper/gradle-wrapper.jar', 'gradle/wrapper/gradle-wrapper.properties', 'app/build.gradle.kts', 'app/src/main/AndroidManifest.xml']
        done = subprocess.run(['git', '-C', str(ROOT), 'check-ignore', '--no-index', '--stdin'], input='\n'.join('android/' + n for n in ignored + kept).encode(), capture_output=True)
        self.assertEqual(done.stdout.decode().split(), ['android/' + n for n in ignored], done.stderr)

    @staticmethod
    def own_numbers(step=1):
        """(Magic Stones, level, percentage) of a top bar: every number of one to three digits, of three digits and of a percentage. Not the few with the shape of a placeholder: the scrub leaves them."""
        real = lambda numbers: [str(n) for n in numbers if not is_placeholder_digits(str(n))]
        return list(zip(real(SMALL), itertools.cycle(real(SMALL[100:])), itertools.cycle(real(range(101)))))[::step]

    def test_ocr_fixture_check_fires_on_each_unscrubbed_kind(self):
        box = lambda text, x, y: [[[x, y], [x + 60, y], [x + 60, y + 30], [x, y + 30]], text, 0.9]
        cases = {
            'uid': [box('Lv.5', 300, 800), box(sample('x')['uid'], 300, 850)],
            'balance': [box('Nm', 180, 62), box(AMOUNT, 740, 69)],
            'stamina': [box(f'{COUNT}/{LIMIT}', 460, 2089), box('BATTLE', 540, 2100)],
            'helper-name': [box('朋友Lv.10', 800, 300), box('SomeName', 280, 340)],
        }
        arena = [[box('Nm', 186, 74), box(stones, 794, 81), box('Lv.5', 40, 152)] for stones, _, _ in self.own_numbers()]    # arena result top bar: no + after the count
        for kind, result in [*cases.items(), *(('stones', result) for result in arena)]:
            with self.subTest(kind=kind):
                self.assertIn(kind, ocr_scrub.pending_kinds({'k': result}))
        scrubbed = json.loads(json.dumps(sum(cases.values(), []) + arena[-1]))
        ocr_scrub.scrub_cache({'k': scrubbed})
        self.assertEqual(ocr_scrub.pending_kinds({'k': scrubbed}), {})   # the scrub is complete and stable

    def test_stone_count_in_a_header_crop_is_found(self):
        box = lambda text, x, y: [[[x, y], [x + 60, y], [x + 60, y + 30], [x, y + 30]], text, 0.9]
        for stones, _, _ in self.own_numbers():
            self.assertIn('stones', ocr_scrub.pending_kinds({'k': [box(stones, 150, 44), box('+', 254, 44)]}))

    def test_own_counts_under_the_coin_text_of_each_top_bar_layout_are_scrubbed(self):
        """Work order 100 round 3: city / backpack / stage-list top bar (full scale), header crop (count under the coin text), half-scale frame."""
        def box(text, x, y, h):
            return [[[x, y], [x + 4 * h, y], [x + 4 * h, y + h], [x, y + h]], text, 0.9]
        for stones, level, exp in self.own_numbers(9):
            layouts = {
                'full': [box('Nm', 178, 62, 35), box(AMOUNT, 747, 69, 35), box(level, 81, 137, 35), box(exp + '%', 257, 136, 35), box(stones, 742, 143, 35)],
                'crop': [box(AMOUNT, 102, 36, 34), box(stones, 96, 108, 34)],
                'half': [box('Nm', 89, 31, 19), box(AMOUNT, 373, 34, 19), box(level, 41, 69, 19), box(stones, 372, 72, 19)],
            }
            for name, result in layouts.items():
                with self.subTest(layout=name):
                    found = ocr_scrub.pending_kinds({'k': result})
                    self.assertIn('stones', found)
                    self.assertIn('balance', found)
                    self.assertEqual({'level', 'exp'} <= set(found), name == 'full')
                    scrubbed = json.loads(json.dumps(result))
                    ocr_scrub.scrub_cache({'k': scrubbed})
                    self.assertEqual(ocr_scrub.pending_kinds({'k': scrubbed}), {})
                    texts = [e[1] for e in scrubbed]
                    for real in (stones, level, exp + '%', AMOUNT):
                        self.assertNotIn(real, texts)

    def test_a_number_under_an_amount_that_is_not_in_the_top_bar_stays(self):
        box = lambda text, x, y: [[[x, y], [x + 140, y], [x + 140, y + 35], [x, y + 35]], text, 0.9]
        for stones, _, _ in self.own_numbers():
            stage_list_row = [box('Title', 100, 273), box(AMOUNT, 740, 480), box(stones, 742, 555)]
            self.assertEqual(ocr_scrub.pending_kinds({'k': stage_list_row}), {})

    def test_a_named_top_bar_scrubs_level_and_percentage_and_an_unnamed_one_does_not(self):
        """Work order 115 (review 100 round 3): the coin text anchor needs a top-bar layout (a name before it, or the first text of a header crop with the count under it)."""
        def box(text, x, y, h=35):
            return [[[x, y], [x + 4 * h, y], [x + 4 * h, y + h], [x, y + h]], text, 0.9]
        for stones, level, exp in self.own_numbers(9):
            named = [box('Nm', 178, 62), box(AMOUNT, 747, 69), box(level, 81, 137), box(exp + '%', 257, 136), box(stones, 742, 143)]
            found = ocr_scrub.pending_kinds({'k': named})
            for kind in ('balance', 'stones', 'level', 'exp'):
                self.assertIn(kind, found, kind)
            # the header crop: the coin text first, the count under it, no name and no level
            crop = [box(AMOUNT, 102, 36, 34), box(stones, 96, 108, 34)]
            self.assertEqual(sorted(ocr_scrub.pending_kinds({'k': crop})), ['balance', 'stones'])
            # a crop that starts with a big number and has a 3-digit number and a percentage at the left, with no name before it: the level and percentage rule does not fire
            damage = [box(AMOUNT, 400, 40), box(level, 81, 137), box(exp + '%', 257, 136)]
            self.assertNotIn('level', ocr_scrub.pending_kinds({'k': damage}))
            self.assertNotIn('exp', ocr_scrub.pending_kinds({'k': damage}))
            self.assertNotIn('stones', ocr_scrub.pending_kinds({'k': damage}), 'no count under it')
            # the big number is not the first text and nothing before it is a name: no anchor
            later = [box('Result 12', 300, 20), box(AMOUNT, 600, 60), box(stones, 598, 150), box(level, 81, 137)]
            self.assertNotIn('stones', ocr_scrub.pending_kinds({'k': later}))
            self.assertNotIn('level', ocr_scrub.pending_kinds({'k': later}))

    def test_the_own_level_in_the_level_up_text_is_scrubbed(self):
        """Work order 115 (review 100 round 3): `等級提升到 Lv.N` repeats the own player level."""
        box = lambda text, x, y: [[[x, y], [x + 200, y], [x + 200, y + 30], [x, y + 30]], text, 0.9]
        for level, _, _ in self.own_numbers():
            for text in ('等級提升到 Lv.' + level, '等級提升到Lv ' + level, '等級提升到 LV' + level):
                result = [box(text, 300, 800)]
                self.assertEqual(ocr_scrub.pending_kinds({'k': result}), {'level-up': 1}, text)
                ocr_scrub.scrub_cache({'k': result})
                self.assertEqual(ocr_scrub.pending_kinds({'k': result}), {}, text)
                self.assertTrue(result[0][1].startswith('等級提升到'), result[0][1])
                self.assertTrue(ocr_scrub.is_placeholder_digits(result[0][1]), 'only placeholder digits are left')
            other = [box('Lv.' + level, 300, 800), box('等級 ' + level, 300, 900)]
            self.assertEqual(ocr_scrub.pending_kinds({'k': other}), {}, 'a level that is not in the level-up text is another rule (a helper level is game data)')

    def test_a_regeneration_run_sees_the_scrubbed_text(self):
        """Work order 100 round 2: with OCR_CACHE_WRITE the engine returns the same (scrubbed) text that a replay run reads from the file."""
        import numpy
        import ocr_cache
        uid = sample('x')['uid']
        raw = [[[[300, 850], [350, 850], [350, 880], [300, 880]], uid, 0.9]]

        class Model:
            def __init__(self, *a, **k):
                pass

            def __call__(self, image, *a, **k):
                return json.loads(json.dumps(raw)), [0.0, 0.0, 0.0]

        saved = (ocr_cache.WRITE, ocr_cache._cache, ocr_cache._dirty, ocr_cache.FIXTURE)
        try:
            ocr_cache.WRITE, ocr_cache._cache, ocr_cache._dirty = True, {}, False
            ocr_cache.FIXTURE = Path(tempfile.gettempdir()) / 'privacy-test-never-written.json'
            result, _ = ocr_cache.CachedEngine(Model, (), {})(numpy.zeros((4, 4, 3), numpy.uint8))
            stored = list(ocr_cache._cache.values())[0]
            self.assertEqual(result, stored)
            self.assertEqual(ocr_scrub.pending_kinds({'k': result}), {})
            self.assertNotIn(uid, json.dumps(result))
        finally:
            ocr_cache.WRITE, ocr_cache._cache, ocr_cache._dirty, ocr_cache.FIXTURE = saved

    def test_two_names_with_one_placeholder_are_refused(self):
        name = 'Name' + 'X1'
        placeholder = ocr_scrub.placeholder_name(name)
        ocr_scrub._SOURCES[placeholder] = 'Other' + 'Y2'
        try:
            with self.assertRaises(ValueError):
                ocr_scrub.placeholder_name(name)
        finally:
            ocr_scrub._SOURCES[placeholder] = name


class MadeUpNumbers(unittest.TestCase):
    """Work order 144: the tree scan reads a number inside a sentence. It does not see a number that stands alone in a test and meets its sentence at run time. So such a number is one of MADE_UP, or the test makes
    it from SMALL. Only the tables of the numbers of the game (their names begin with GAME) name others: prices, costs and the limits of a rule."""
    CHECKED = (('docs/shared-harness/test_privacy.py', ('sample', 'HeldCounts', 'NoteBalances', 'NegativeControls', 'MadeUpNumbers')), ('.agents/skills/tos-phone-tour/scripts/test_wo133.py', ('TheCount',)))

    @staticmethod
    def alone(source, names):
        """[(line, text)] of each number that stands alone in the classes and functions NAMES of a Python source: a text of digits and signs only ("N", "N/M", "N of M", "N.NM"), or a whole number that str.format, str or dict gets."""
        found = []

        def walk(node):
            if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id.startswith('GAME') for target in node.targets):
                return
            text = re.sub(r'\{\w*\}', 'x', node.value.lower()) if isinstance(node, ast.Constant) and isinstance(node.value, str) else ''   # a text with a place for a number is a sentence
            if re.search(r'\d', text) and not re.sub(r'[\d\W_]|of|[mk]', '', text):
                found.append((node.lineno, node.value))
            if isinstance(node, ast.Call) and (getattr(node.func, 'attr', '') == 'format' or getattr(node.func, 'id', '') in ('str', 'dict')):
                values = [*node.args, *(keyword.value for keyword in node.keywords)]
                found.extend((value.lineno, str(value.value)) for value in values if isinstance(value, ast.Constant) and isinstance(value.value, int))
            for child in ast.iter_child_nodes(node):
                walk(child)
        for node in ast.parse(source).body:
            if getattr(node, 'name', '') in names:
                walk(node)
        return found

    @staticmethod
    def is_made_up(text):
        """Each number of TEXT is one of MADE_UP, or a placeholder that is too long for a count."""
        parts = [part.replace(',', '') for part in re.findall(r'\d[\d,]*(?:\.\d+)?\s?[MKmk]?', text)]
        return all(any(numbers.start <= note_number(part) < numbers.stop for numbers in MADE_UP) or (len(part) > 6 and is_placeholder_digits(part)) for part in parts)

    def test_the_samples_of_an_account_are_made_up(self):
        self.assertTrue(all(map(self.is_made_up, (COUNT, AFTER, LIMIT, AMOUNT, AMOUNT_AFTER))))
        for file, names in self.CHECKED:
            source = (ROOT / file).read_text(encoding='utf-8')
            self.assertEqual({name for name in names if re.search(rf'(?m)^(?:class|def) {name}\b', source)}, set(names), f'{file}: a class of this list has another name now')
            self.assertEqual([line for line, text in self.alone(source, names) if not self.is_made_up(text)], [], f'{file}: a typed number at these lines. Take one of MADE_UP, or all of SMALL')

    def test_a_typed_number_is_found(self):
        for n in SMALL[::9]:
            source = f'class A:\n    GAME = ("{n}", "{n}/{n}")\n    x = "{n}", "{n}/{n}", "{n} of {n}", "~{n}%", "{n}/"\n    y = "{{a}}".format(a={n})\n    z = f("{{}}".format({n}), 1, y={n}, t="{n} moves")\n    w = str({n}), dict(n={n}, s=.98)\nclass B:\n    x = "{n}"\n'
            self.assertEqual([line for line, text in self.alone(source, ('A',)) if not self.is_made_up(text)], [3] * 5 + [4, 5, 6, 6], n)
        for text in (COUNT, f'{COUNT}/{LIMIT}', AMOUNT, '982.4M', f'({int(COUNT):,})', NEUTRAL):
            self.assertTrue(self.is_made_up(text), text)
        for text in (str(int(LIMIT) + 10), COUNT[:-1], COUNT * 2, AMOUNT[1:], f'{COUNT}/{int(COUNT) // 2}', NEUTRAL[:3], NEUTRAL[:6]):   # a short placeholder can be a count
            self.assertFalse(self.is_made_up(text), text)


if __name__ == '__main__':
    unittest.main()
