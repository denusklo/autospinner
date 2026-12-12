"""Draw a picture in a terminal with half-block characters (work order 76). The Python twin of .pi/extensions/ask-user/halfblock.js.

One text cell shows two pixels: "▀" (upper half block) with the foreground colour = the upper pixel and the background colour = the
lower pixel. 24-bit colour when the terminal says so (COLORTERM=truecolor or 24bit), else the 256-colour palette; with colour=False the
picture is drawn in grey shades of block characters (no escape codes: logs, pipes, tests).

  blocks.py PNG [--cols N] [--rows N] [--plain]
"""
import argparse
import os
from pathlib import Path
import sys

from PIL import Image

RESET = '\x1b[0m'
SHADES = ' ░▒▓█'


def is_truecolor(env=None):
    return (os.environ if env is None else env).get('COLORTERM', '').lower() in ('truecolor', '24bit')


def _palette256(r, g, b):
    """The nearest index of the 6x6x6 colour cube or the grey ramp of the xterm 256-colour palette."""
    def level(v):
        return 0 if v < 48 else 1 if v < 115 else (v - 35) // 40
    ri, gi, bi = level(r), level(g), level(b)
    cube = 16 + 36 * ri + 6 * gi + bi
    steps = (0, 95, 135, 175, 215, 255)
    cube_d = sum((a - steps[i]) ** 2 for a, i in ((r, ri), (g, gi), (b, bi)))
    grey = max(0, min(23, round((((r + g + b) / 3) - 8) / 10)))
    grey_v = 8 + 10 * grey
    grey_d = sum((a - grey_v) ** 2 for a in (r, g, b))
    return 232 + grey if grey_d < cube_d else cube


def render(source, cols=24, rows=12, truecolor=None, color=True):
    """The picture as a list of text lines: `rows` lines of `cols` cells (two pixel rows per line). SOURCE: a PNG path, bytes or a PIL image.
    The aspect ratio is kept: the picture is fitted into cols x (2 * rows) pixels and centred by padding on the right only."""
    if cols < 1 or rows < 1:
        raise ValueError('cols and rows must be at least 1')
    if isinstance(source, (str, Path)):
        image = Image.open(source)
    elif isinstance(source, (bytes, bytearray)):
        from io import BytesIO
        image = Image.open(BytesIO(source))
    else:
        image = source
    image = image.convert('RGBA')
    background = Image.new('RGBA', image.size, (18, 18, 22, 255))
    image = Image.alpha_composite(background, image).convert('RGB')
    scale = min(cols / image.width, 2 * rows / image.height)
    width, height = max(1, round(image.width * scale)), max(1, round(image.height * scale))
    height += height % 2   # an even number of pixel rows
    small = image.resize((width, height), Image.LANCZOS)
    truecolor = is_truecolor() if truecolor is None else truecolor
    lines = []
    for y in range(0, height, 2):
        parts = []
        for x in range(width):
            upper, lower = small.getpixel((x, y)), small.getpixel((x, min(y + 1, height - 1)))
            if not color:
                grey = (sum(upper) + sum(lower)) / 6
                parts.append(SHADES[min(len(SHADES) - 1, int(grey / 256 * len(SHADES)))])
            elif truecolor:
                parts.append('\x1b[38;2;%d;%d;%dm\x1b[48;2;%d;%d;%dm▀' % (*upper, *lower))
            else:
                parts.append('\x1b[38;5;%dm\x1b[48;5;%dm▀' % (_palette256(*upper), _palette256(*lower)))
        lines.append(''.join(parts) + (RESET if color else ''))
    return lines


def main(argv=None, out=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('png', type=Path)
    p.add_argument('--cols', type=int, default=24)
    p.add_argument('--rows', type=int, default=12)
    p.add_argument('--plain', action='store_true', help='grey block shades, no colour codes')
    a = p.parse_args(argv)
    print('\n'.join(render(a.png, a.cols, a.rows, color=not a.plain)), file=out)
    return 0


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    sys.exit(main())
