"""Read text from a local screenshot. Use the repository's .venv Python."""
import argparse
import helptext
import json
from pathlib import Path
import sys
import unicodedata

import cv2
import numpy as np
from opencc import OpenCC
from rapidocr_onnxruntime import RapidOCR

CONVERTER = OpenCC('t2s')


def load_corrections(path):
    rules={}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line or line.startswith('#'): continue
        wrong,right,evidence=line.split('\t')
        if not all((wrong,right,evidence)) or wrong in rules: raise ValueError('Invalid OCR correction.')
        rules[wrong]=right
    return rules


RULES=load_corrections(Path(__file__).with_name('ocr_corrections.tsv'))


def corrected(text):
    for wrong,right in RULES.items(): text=text.replace(wrong,right)
    return text


def normalize(text):
    text = CONVERTER.convert(corrected(unicodedata.normalize('NFKC', text))).casefold()
    return ''.join(c for c in text if c.isalnum())


def contains(line, target):
    """Match a substring with edit similarity >= 0.8 relative to the target length."""
    if not target:
        return False
    if target in line:
        return True
    budget = len(target) // 5
    if not budget or len(line) + budget < len(target):
        return False
    prev = [0] * (len(line) + 1)  # A match can start anywhere within one box.
    for i, a in enumerate(target, 1):
        row = [i]
        for j, b in enumerate(line, 1):
            row.append(min(prev[j] + 1, row[-1] + 1, prev[j-1] + (a != b)))
        prev = row
    return min(prev) <= budget


def region_arg(value):
    try:
        x1, y1, x2, y2 = map(int, value.split(','))
    except ValueError as error:
        raise argparse.ArgumentTypeError('Invalid crop. Use x1,y1,x2,y2 in device pixels.') from error
    if not (0 <= x1 < x2 <= 1080 and 0 <= y1 < y2 <= 2340):
        raise argparse.ArgumentTypeError('Invalid crop. Use a nonempty rectangle within the 1080x2340 screen.')
    # RapidOCR rounds resized dimensions to multiples of 32.
    if min(x2 - x1, y2 - y1) < 32:
        raise argparse.ArgumentTypeError('Crop too small. Width and height must each be at least 32 pixels.')
    return x1, y1, x2, y2


def read_boxes(path, region):
    data = path.read_bytes()
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if frame is None:
        raise ValueError(f'Cannot decode image: {path}')
    return read_image(frame, region)


def read_image(frame, region=None):
    """The boxes of a decoded BGR image (work order 114: the defender dialog reader has the frame in memory). Same result as read_boxes: text, score, box in the
    coordinates of FRAME. REGION (x1, y1, x2, y2) needs a full 1080x2340 image. With the OCR cache installed (ocr_cache.install) the model does not run for a recorded crop."""
    x1 = y1 = 0
    if region:
        if frame.shape[:2] != (2340, 1080):
            raise ValueError('Invalid crop: --region requires a full 1080x2340 image.')
        x1, y1, x2, y2 = region
        frame = frame[y1:y2, x1:x2]
    engine = RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)
    result, _ = engine(frame)
    return [dict(text=text, score=float(score), box=[[round(x + x1), round(y + y1)] for x, y in quad])
            for quad, text, score in (result or [])]


def main():
    parser = argparse.ArgumentParser(epilog=helptext.text('phone+backpack'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--region', type=region_arg)
    parser.add_argument('--json', action='store_true', help='Print a JSON array. Box coordinates refer to the input image.')
    parser.add_argument('--expect', action='append', default=[], metavar='TEXT')
    args = parser.parse_args()
    try:
        boxes = read_boxes(args.image, args.region)
    except (OSError, ValueError, cv2.error) as error:
        parser.exit(2, f'{error}\n')
    if args.json:
        print(json.dumps(boxes, ensure_ascii=False))
    else:
        for box in boxes:
            print(f"{box['text']}\t{box['score']:.3f}\t{box['box']}")
    lines = [normalize(box['text']) for box in boxes]
    queries = [(q, normalize(q)) for q in args.expect]
    missing = [q for q, target in queries if not any(contains(line, target) for line in lines)]
    if missing:
        print('Missing: ' + ', '.join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(main())
