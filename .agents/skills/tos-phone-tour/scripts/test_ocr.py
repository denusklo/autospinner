"""Local OCR regressions. Use .venv/Scripts/python from the repository root."""
import os
import contextlib
import io
import json
from pathlib import Path
import sys

import ocr
import ocr_cache
from ocr import contains, normalize

ocr_cache.install()  # model output replayed from fixtures/ocr-cache.json; everything after the model runs for real

SCRIPT = Path(__file__).resolve().with_name('ocr.py')
ARCHIVE = Path(os.environ.get('TOS_SHOTS') or SCRIPT.parents[4] / 'phone/screenshots')
WARNING = '分解內容包含稀有或有潛力的封印卡'


def trial(image, code, *args):
    """Run the ocr.py command line in-process (same parser, exit codes and streams as the script)."""
    out, err = io.StringIO(), io.StringIO()
    argv = ['ocr.py', str(ARCHIVE / image), '--json', *args]
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        old, sys.argv = sys.argv, argv
        try:
            try:
                status = ocr.main()
            except SystemExit as exit_:
                status = exit_.code
        finally:
            sys.argv = old
    result = type('R', (), dict(returncode=status or 0, stdout=out.getvalue(), stderr=err.getvalue()))
    if result.returncode != code:
        raise AssertionError((image, result.returncode, result.stderr))
    if code == 2:
        assert not result.stdout and 'Traceback' not in result.stderr
        return [], result.stderr
    boxes = json.loads(result.stdout)
    assert boxes and all(isinstance(b['text'], str) and 0 <= b['score'] <= 1 and len(b['box']) == 4 for b in boxes)
    return boxes, result.stderr


def main():
    assert contains(normalize('警告：稀有 或有潜力！'), normalize('稀有或有潛力'))
    assert contains('甲乙正丁戊', '甲乙丙丁戊') and not contains('甲乙正误戊', '甲乙丙丁戊')
    trial('dismantle8b-20261203-000956/004-after.png', 0, '--expect', WARNING, '--expect', '確定')
    _, missing = trial('dismantle-souls-20261203-142654/003-after.png', 1, '--expect', '確定', '--expect', WARNING)
    assert missing.strip() == 'Missing: ' + WARNING
    prep = 'enota4-20261203-001504/p4-after.png'
    trial(prep, 0, '--expect', '隊伍資訊', '--expect', '關卡資訊', '--expect', '第四話 莫名的危機')
    for region, message in [('0,0,10,2340', 'Crop too small'), ('0,0,1080,10', 'Crop too small'),
                            ('0,0,1081,100', 'Invalid crop')]:
        _, error = trial(prep, 2, '--region', region, '--expect', '隊伍資訊')
        assert message in error, error
    boxes, missing = trial(prep, 1, '--region', '20,860,1060,995', '--expect', '隊伍資訊', '--expect', WARNING,
                           '--expect', '不存在的測試文字')
    assert WARNING in missing and '不存在的測試文字' in missing and '隊伍資訊' not in missing
    assert all(20 <= x <= 1060 and 860 <= y <= 995 for b in boxes for x, y in b['box'])
    print('PASS: warnings, preparation tabs and stage, cropped boxes, invalid crops, and missing labels.')


if __name__ == '__main__':
    main()
