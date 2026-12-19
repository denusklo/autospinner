"""Test support of work order 92: a device and a reader that run the walker on `fake_stage.FakeStage` (no phone, no OCR)."""
import atexit
import shutil
import tempfile

import fake_stage as F
import stage_info as S
import stage_reader as R


class SimDevice:
    def __init__(self, stage):
        self.stage = stage

    def capture(self):
        return self.stage.capture()

    def tap(self, x, y):
        self.stage.tap(x, y)

    def swipe(self, x1, y1, x2, y2, ms):
        self.stage.swipe(x1, y1, x2, y2, ms)


class FakeReader(S.Reader):
    """The OCR stand-in: rows come from `frame.meta` (an edge row is garbled, as the real OCR garbles a half drawn row)."""

    def __init__(self, known=()):
        self.known = list(known)
        import concurrent.futures
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)

    def band_label(self, frame, y):
        near = min(frame.meta['bands'], key=lambda k: abs(k - y), default=None)
        return frame.meta['bands'][near] if near is not None and abs(near - y) <= 4 else '?'

    def phase_number(self, frame, y):
        near = min(frame.meta['phases'], key=lambda k: abs(k - y), default=None)
        return frame.meta['phases'][near] if near is not None and abs(near - y) <= 20 else None

    def read_section(self, section, frames):
        per_shot, sticky = [], []
        for k, sh in enumerate(section['shots']):
            meta = frames[sh['id']].meta
            items = []
            inner = sh.get('inner') or R.INNER
            for row in meta['rows']:
                if row['y'] < inner[1] - 10 or row['y'] > inner[3] + 20:
                    continue
                edge = row['edge']
                text = '###' if edge else row['text']
                score = 0.5 if edge else 0.99
                if row['kind'] in ('phase', 'skill'):
                    items.append(R.Item(doc_y=row['y'] + sh['offset'], y=row['y'], kind=row['kind'], text=text, score=score, expanded=row['expanded'],
                                        shot=k, tri_x=row['tri_x'], x=row['x'], edge=edge))
                else:
                    line = R.Line(row['y'], row['x'], text, text, score, row.get('glyph'), [], (row['x'], row['y'] - 14, row['x'] + 200, row['y'] + 14))
                    items.append(R.Item(doc_y=row['y'] + sh['offset'], y=row['y'], kind='line', text=text, line=line, score=score, edge=edge, shot=k, x=row['x']))
            per_shot.append(sorted(items, key=lambda i: i.doc_y))
        for sid in section['sticky']:
            st = frames[sid].meta['sticky']
            sticky.append(dict(icons=R.icon_count(frames[sid]), name=st['name'], cd=st['cd'], hp=dict(text=st['hp'], value=st['hp']), atk=dict(text=st['atk'], value=st['atk']),
                               defense=dict(text=st['defense'], value=st['defense'])))
        stats, bad = R.stats_agree(sticky)
        merged = R.merge_items(per_shot)
        phases, skills, flags = R.skills_of(merged, self.known)
        phases, flags = R.only_bar(phases, section.get('bar'), flags)
        phases, skills = R.one_bar(phases, skills, section.get('bar'))
        notes = [f[6:] for f in flags if f.startswith('note: ')]
        flags = [f for f in flags if not f.startswith('note: ')]
        flags = flags + R.icon_flags(stats.get('icons'), phases, skills)
        return dict(stats=stats, stats_flags=bad, phases=phases, skills=skills, flags=flags, notes=notes, rows=len(merged))


def make_walker(stage, out_dir=None, known=(), **kw):
    if out_dir is None:
        out_dir = tempfile.mkdtemp(prefix='stage-info-')
        atexit.register(shutil.rmtree, out_dir, True)   # work order 97: every walk writes frames (3 MB each); the folders of older runs had filled the disk
    pilot = S.Pilot(SimDevice(stage), out_dir, settle=0, gap=0, **{k: v for k, v in kw.items() if k in ('max_actions',)})
    return S.Walker(pilot, FakeReader(known), out_dir, say=lambda *a: None, **{k: v for k, v in kw.items() if k in ('resume', 'max_waves')}), out_dir


def demo_stage():
    def sk(title, n, glyph='•'):
        return F.SSkill(title, [f'{title} 行{i + 1}' for i in range(n)], [glyph if i % 2 == 0 else '⇒' for i in range(n)])
    return F.FakeStage([
        F.SWave('WAVE 1', [F.SEnemy('甲', '2', [F.SBar(skills=[sk('【一盾】', 4), sk('【二律】', 2), sk('【三禁】', 1)])])]),
        F.SWave('WAVE 2', [F.SEnemy('乙', '1', [F.SBar(hp='327 兆', skills=[sk('【甲1】', 2), sk('【甲2】', 3)], note='每回合敵人發動攻擊時扣除生命力'),
                                                  F.SBar(hp='363 兆', skills=[sk('【乙1】', 3), sk('【乙2】', 2), sk('【乙3】', 5)])])]),
        F.SWave('WAVE 3', [F.SEnemy('丙', '1', [F.SBar(skills=[sk('【丙1】', 2)])]), F.SEnemy('丁', '1', [F.SBar(skills=[sk('【丁1】', 3), sk('【丁2】', 1)])])]),
        F.SWave('BOSS', [F.SEnemy('王', '1', [F.SBar(skills=[sk('【王1】', 6), sk('【王2】', 6), sk('【王3】', 2)])])]),
    ], opened=0)
