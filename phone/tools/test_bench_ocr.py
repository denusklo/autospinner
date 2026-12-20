"""Offline checks for the scope of the recorded benchmark labels."""
import json
from bench_ocr import A, A1, ARCHIVE, CASES, D5, P, PRIVATE_FIELDS, score_record, warning_checks


def main():
    labels = {path: truth for path, _, _, truth in CASES}
    assert 'stamina' not in labels[f'{P}/r1/prep-before.png']
    documented = {f'{A1}/08-before.png', *(f'{A}/b{n}/enter-before.png' for n in (3,4,5))}
    assert {p for p,t in labels.items() if t.get('warnings',{}).get('購買') is False} == documented
    for path in documented:
        log = (ARCHIVE/path).with_name('actions.log').read_text(encoding='utf-8')
        assert any(path.split('/')[-1] in line and 'no purchase prompt' in line.lower() for line in log.splitlines())
        known = labels[path]['warnings']
        assert known == {'購買': False}
        assert warning_checks(['稀有'], known) == {'購買': True}  # Unrelated category is unknown.
        assert warning_checks(['確定購買'], known) == {'購買': False}
    assert 'warnings' not in labels[f'{A}/b5/list-before.png']
    assert warning_checks(['有潛力'], labels[f'{D5}/003-after.png']['warnings']) == {'稀有/潛力': False}
    assert warning_checks(['購買'], {}) == {}
    assert warning_checks(None, {'購買': False}) == {'購買': None}
    marker = 'DO_NOT_EXPORT'
    truth = dict(warnings={'購買': True}, buttons=['確定'], card_name_fragment='科雷', title='競技場大廳')
    sample = dict(warnings=['購買 '+marker], buttons=['確定', marker], card_name='科雷'+marker, title=marker,
                  text=[marker], guard_text=[marker], new_reader_field=marker)
    record = score_record('sample.png', 'dialog', 'sample.log', truth, sample, 1.234)
    assert record['correct'] == dict(warnings=True, buttons=True, card_name_fragment=True, title=False)
    assert marker not in json.dumps(record) and record['warning_checks'] == {'購買': True}
    fields = {'image', 'category', 'source', 'seconds', 'expected', 'correct', 'warning_checks'}
    assert set(record) == fields
    records = json.loads((ARCHIVE/'skill-task-20261203/OCR-BENCH.json').read_bytes())
    assert len(records) == len(CASES) and {r['image'] for r in records} == set(labels)
    for r in records:
        expected = labels[r['image']]
        # work order 100: the private labels (stamina, Magic Stones, coins) come from the local bench-private-truth.json; without it they are not compared
        recorded = {k: v for k, v in r['expected'].items() if k in expected or k not in PRIVATE_FIELDS}
        scored = {k: v for k, v in r['correct'].items() if k in expected or k not in PRIVATE_FIELDS}
        assert set(r) == fields and recorded == expected and scored.keys() == expected.keys()
        assert r['warning_checks'].keys() == expected.get('warnings', {}).keys()
        assert all(type(v) is bool for v in r['correct'].values())
        assert all(v is None or type(v) is bool for v in r['warning_checks'].values())
    print('PASS: source-backed labels, per-category scores and allowlisted records. No OCR text in the export.')


if __name__ == '__main__':
    main()
