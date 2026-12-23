"""Privacy test of the tracked tree (work order 100, issue #62). The repository is PUBLIC.

Fails when a tracked (or new, not ignored) text file holds data of a person or of the account again:
  uid       a game account ID (UID followed by 6 or more digits) that is not a placeholder
  balance   a coin / stone / soul amount of the account (3 digit groups or 7+ digits) next to the currency words, not a placeholder, not a round fee
  count     a Magic Stone or soul count (1 to 5 digits) after the word and a space, colon or equals sign, not a placeholder (a change such as +2 is fine)
  stamina   a stamina fraction (cur/max) next to the word stamina whose max is not the generic 100, not a placeholder
  mail      an e-mail address (not example.com, .org, .test, .invalid, .local)
  serial    a phone serial (8 hex characters with digits and letters) next to serial words or an adb -s flag
  ip        an IPv4 address that is not loopback, a documentation range, a version number or an allow-listed example
  userpath  a user home path (Windows, Git Bash, WSL, macOS, Linux) whose user name is not a placeholder
  localfile a file that must never be tracked, by its NAME: local.properties, keystore.properties, a key store, an Android package (work order 121)
  signing   a line about a key store, a key alias or a password in a build file (Gradle files, *.properties); this repository signs with the debug key of the machine
  sdkpath   an absolute path of a tool in a build file (sdk.dir, ndk.dir, org.gradle.java.home ...): the build finds the SDK through ANDROID_HOME
  ocr       the OCR fixture: an unscrubbed text (ID, own name, helper owner name, balance, stamina, soul and stone count) by ocr_scrub.pending_kinds

The test holds NO real value: every rule works by shape, and the allow-lists name placeholders only. The negative controls build their bad
samples at run time. Placeholder digits are 1234567890123... or one repeated digit (ocr_scrub.is_placeholder_digits).
Run: python docs/shared-harness/test_privacy.py   (about 3 s)
"""
import ipaddress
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
    re.compile(r'(?i)\b' + CURRENCY + r'\w{0,10}\W{0,12}(\d{1,3}(?:,\d{3}){2,}|\d{7,})(?![\d,])'),
    re.compile(r'(?i)(?<![\d,])(\d{1,3}(?:,\d{3}){2,}|\d{7,})\W{0,4}' + CURRENCY + r'\b'),
)
DATE_STAMP_RE = re.compile(r'^20[2-3]\d(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])$')   # 8 digits YYYYMMDD: the name of an archive folder
STAMINA_RE = re.compile(r'(?i)(?:stamina|體力)\w{0,10}\W{0,12}(\d{1,5})\s*/\s*(\d{2,5})(?!\d)')   # max of 2 or more digits: \"7/7\" is a score, not a stamina
COUNT_RE = re.compile(r'(?i)\b(?:magic[ _]?stones?|stones?|souls?|魔法石)\w{0,10}[\s:=]{1,3}(\d{1,5})(?![\d,/.])')   # a stone or soul count next to its word; "+2" or "-55" (a change) does not match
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


def scan_text(name, text):
    """All findings of one text as [(rule, line number)]. Never returns the matched text (no value in a message)."""
    found = []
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
            for m in COUNT_RE.finditer(line):
                if not is_placeholder_digits(m.group(1)):
                    found.append(('count', number))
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


def sample(kind):
    """A made-up bad text per rule, built at run time (this file holds no such literal)."""
    digits = ''.join(str((i * 7 + 3) % 10) for i in range(9))      # not 1234..., not one repeated digit
    groups = f'{digits[:3]},{digits[3:6]},{digits[6:9]}'
    return {
        'uid': 'UID' + ':' + digits,
        'balance': 'coins ' + groups,
        'stamina': 'stamina ' + '47/' + '230',
        'mail': 'someone' + '@' + 'corp-' + 'mail.com',
        'count': 'souls ' + '73' + '915',
        'serial': 'adb -s ' + 'a1' + 'b2c3d4',
        'ip': 'host ' + '.'.join(['192', '168', '7', '21']),
        'userpath': 'C:' + '\\Users\\' + 'zz' + 'person' + '\\Desktop',
    }


class PrivacyTree(unittest.TestCase):
    def test_tree_is_clean(self):
        found = scan_tree(ROOT)
        lines = [f'{rel}: {rule} at line(s) {sorted(set(numbers))[:5]}' for (rel, rule), numbers in sorted(found.items())]
        self.assertEqual(lines, [], 'private data in the tree (values are not printed); scrub it or, for a placeholder, extend the allow-list with a reason:\n' + '\n'.join(lines))

    def test_regenerating_the_ocr_cache_scrubs_before_it_writes(self):
        source = (ROOT / '.agents' / 'skills' / 'tos-phone-tour' / 'scripts' / 'ocr_cache.py').read_text(encoding='utf-8')
        save = source[source.index('def _save'):source.index('atexit.register(_save)')]
        self.assertIn('ocr_scrub.scrub_cache(_cache)', save)
        self.assertLess(save.index('ocr_scrub.scrub_cache(_cache)'), save.index('FIXTURE.write_text'))

    def test_ocr_fixture_has_no_pending_scrub(self):
        cache = json.loads((ROOT / OCR_FIXTURE).read_text(encoding='utf-8'))
        self.assertEqual(ocr_scrub.pending_kinds(cache), {})
        self.assertGreater(len(cache), 100)   # the file is the real fixture, not an empty one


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

    def test_ocr_fixture_check_fires_on_each_unscrubbed_kind(self):
        box = lambda text, x, y: [[[x, y], [x + 50, y], [x + 50, y + 30], [x, y + 30]], text, 0.9]
        digits = ''.join(str((i * 7 + 3) % 10) for i in range(9))
        cases = {
            'uid': [box('Lv.5', 300, 800), box('UID' + ':' + digits, 300, 850)],
            'balance': [box('Nm', 180, 62), box(f'{digits[:3]},{digits[3:6]},{digits[6:]}', 740, 69)],
            'stamina': [box('47/230', 460, 2089), box('BATTLE', 540, 2100)],
            'helper-name': [box('朋友Lv.10', 800, 300), box('SomeName', 280, 340)],
            'stones': [box('Nm', 186, 74), box('47', 794, 81), box('10', 47, 152)],    # arena result top bar: no + after the count
        }
        for kind, result in cases.items():
            with self.subTest(kind=kind):
                self.assertIn(kind, ocr_scrub.pending_kinds({'k': result}))
        scrubbed = json.loads(json.dumps(cases['uid'] + cases['balance'] + cases['stamina'] + cases['helper-name'] + cases['stones']))
        ocr_scrub.scrub_cache({'k': scrubbed})
        self.assertEqual(ocr_scrub.pending_kinds({'k': scrubbed}), {})   # the scrub is complete and stable

    def test_stone_count_in_a_header_crop_is_found(self):
        box = lambda text, x, y: [[[x, y], [x + 50, y], [x + 50, y + 30], [x, y + 30]], text, 0.9]
        self.assertIn('stones', ocr_scrub.pending_kinds({'k': [box('47', 150, 46), box('+', 254, 52)]}))

    def test_own_counts_under_the_coin_text_of_each_top_bar_layout_are_scrubbed(self):
        """Work order 100 round 3: city / backpack / stage-list top bar (full scale), header crop (count under the coin text), half-scale frame."""
        def box(text, x, y, h):
            return [[[x, y], [x + 4 * h, y], [x + 4 * h, y + h], [x, y + h]], text, 0.9]
        amount = '987,' + '654,' + '321'
        layouts = {
            'full': [box('Nm', 178, 62, 35), box(amount, 747, 69, 35), box('377', 81, 137, 35), box('63%', 257, 136, 35), box('47', 742, 143, 35)],
            'crop': [box(amount, 102, 36, 34), box('47', 96, 108, 34)],
            'half': [box('Nm', 89, 31, 19), box(amount, 373, 34, 19), box('377', 41, 69, 19), box('47', 372, 72, 19)],
        }
        for name, result in layouts.items():
            with self.subTest(layout=name):
                found = ocr_scrub.pending_kinds({'k': result})
                self.assertIn('stones', found)
                self.assertIn('balance', found)
                scrubbed = json.loads(json.dumps(result))
                ocr_scrub.scrub_cache({'k': scrubbed})
                self.assertEqual(ocr_scrub.pending_kinds({'k': scrubbed}), {})
                texts = [e[1] for e in scrubbed]
                for real in ('47', '377', '63%', amount):
                    self.assertNotIn(real, texts)
        self.assertIn('level', ocr_scrub.pending_kinds({'k': layouts['full']}))
        self.assertIn('exp', ocr_scrub.pending_kinds({'k': layouts['full']}))

    def test_a_number_under_an_amount_that_is_not_in_the_top_bar_stays(self):
        box = lambda text, x, y: [[[x, y], [x + 140, y], [x + 140, y + 35], [x, y + 35]], text, 0.9]
        stage_list_row = [box('Title', 100, 273), box('123,456,780', 740, 480), box('46', 742, 555)]
        self.assertEqual(ocr_scrub.pending_kinds({'k': stage_list_row}), {})

    def test_a_named_top_bar_scrubs_level_and_percentage_and_an_unnamed_one_does_not(self):
        """Work order 115 (review 100 round 3): the coin text anchor needs a top-bar layout (a name before it, or the first text of a header crop with the count under it)."""
        def box(text, x, y, h=35):
            return [[[x, y], [x + 4 * h, y], [x + 4 * h, y + h], [x, y + h]], text, 0.9]
        amount = '987,' + '654,' + '321'
        named = [box('Nm', 178, 62), box(amount, 747, 69), box('377', 81, 137), box('63%', 257, 136), box('47', 742, 143)]
        found = ocr_scrub.pending_kinds({'k': named})
        for kind in ('balance', 'stones', 'level', 'exp'):
            self.assertIn(kind, found, kind)
        # the header crop: the coin text first, the count under it, no name and no level
        crop = [box(amount, 102, 36, 34), box('47', 96, 108, 34)]
        self.assertEqual(sorted(ocr_scrub.pending_kinds({'k': crop})), ['balance', 'stones'])
        # a crop that starts with a big number and has a 3-digit number and a percentage at the left, with no name before it: the level and percentage rule does not fire
        damage = [box(amount, 400, 40), box('377', 81, 137), box('63%', 257, 136)]
        self.assertNotIn('level', ocr_scrub.pending_kinds({'k': damage}))
        self.assertNotIn('exp', ocr_scrub.pending_kinds({'k': damage}))
        self.assertNotIn('stones', ocr_scrub.pending_kinds({'k': damage}), 'no count under it')
        # the big number is not the first text and nothing before it is a name: no anchor
        later = [box('Result 12', 300, 20), box(amount, 600, 60), box('47', 598, 150), box('377', 81, 137)]
        self.assertNotIn('stones', ocr_scrub.pending_kinds({'k': later}))
        self.assertNotIn('level', ocr_scrub.pending_kinds({'k': later}))

    def test_the_own_level_in_the_level_up_text_is_scrubbed(self):
        """Work order 115 (review 100 round 3): `等級提升到 Lv.N` repeats the own player level."""
        box = lambda text, x, y: [[[x, y], [x + 200, y], [x + 200, y + 30], [x, y + 30]], text, 0.9]
        for text in ('等級提升到 Lv.' + '57', '等級提升到Lv ' + '312', '等級提升到 LV' + '90'):
            result = [box(text, 300, 800)]
            self.assertEqual(ocr_scrub.pending_kinds({'k': result}), {'level-up': 1}, text)
            ocr_scrub.scrub_cache({'k': result})
            self.assertEqual(ocr_scrub.pending_kinds({'k': result}), {}, text)
            self.assertTrue(result[0][1].startswith('等級提升到'), result[0][1])
            self.assertTrue(ocr_scrub.is_placeholder_digits(result[0][1]), 'only placeholder digits are left')
        other = [box('Lv.' + '57', 300, 800), box('等級 57', 300, 900)]
        self.assertEqual(ocr_scrub.pending_kinds({'k': other}), {}, 'a level that is not in the level-up text is another rule (a helper level is game data)')

    def test_a_regeneration_run_sees_the_scrubbed_text(self):
        """Work order 100 round 2: with OCR_CACHE_WRITE the engine returns the same (scrubbed) text that a replay run reads from the file."""
        import numpy
        import ocr_cache
        digits = ''.join(str((i * 7 + 3) % 10) for i in range(9))
        raw = [[[[300, 850], [350, 850], [350, 880], [300, 880]], 'UID' + ':' + digits, 0.9]]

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
            self.assertNotIn(digits, json.dumps(result))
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


if __name__ == '__main__':
    unittest.main()
