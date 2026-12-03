"""Save one 450-pixel-wide navigation preview."""
from pathlib import Path
import subprocess as sp
import sys
from drag import adb_command, device_ready


def main():
    adb = adb_command()
    if len(sys.argv) != 2 or Path(sys.argv[1]).suffix.lower() != '.jpg':
        raise ValueError('Usage: fast.py OUT.jpg')
    import cv2
    import numpy as np
    device_ready(adb)
    raw = sp.check_output(adb + ['exec-out', 'screenrecord --size 540x1170 --output-format=raw-frames '
                                '--time-limit 1 - 2>/dev/null | head -c 1895400'], timeout=30)
    rgb = np.frombuffer(raw, np.uint8).reshape(1170, 540, 3)
    ok, jpg = cv2.imencode('.jpg', cv2.resize(rgb[:, :, ::-1], (450, 975)))
    if not ok:
        raise ValueError('Cannot encode the preview.')
    with Path(sys.argv[1]).open('xb') as out:
        out.write(jpg.tobytes())


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, sp.SubprocessError) as error:
        sys.exit(str(error))
