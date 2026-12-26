"""Work order 164: make fixtures/grid (the picture of the green grid 結界地型 that grid_board.py takes out of a frame) from the recorded frames of the main folder. Read only there; no device.

    python make_wo164_grid.py [--out DIR] [--without NAME]     --without: leave one board out (first, owner2, A to J) and judge it with a grid that never saw it

The game draws the grid as one picture over the board: seen = rune * (1 - G / WHITE) + L, and L pulses along one line: L = L0 + phase * step. Of each pixel the light of three channels at two phases is
unknown (six numbers); each recorded frame gives three equations, because the rune under it is known: the letters of the board were read by eye, and the plain picture of each of the six runes at each of the
30 places comes from the recorded frames WITHOUT a grid of the same two days. The phase of a frame is read on the wood between the runes, where all frames show the same picture.
"""
import argparse
from pathlib import Path
import re
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import grid_board
import marks
import replay93
import turn

SHOTS = replay93.SHOTS
LAST_RUN = '20261226-160807-7329'   # newer recordings are left out, so the tool makes the same pictures again
NIGHT, LOOK = 'gods-night/b/', 'commander/look-20261226/'
FRAMES = {   # board -> (letters, cells that are no plain rune, recorded frames of it)
    'first': ('lhhgdd hglwdf dwdwwl hdffgh lffwhh', (), ['tailscale-test-20261225/runs/20261226-123028-55e1/t020.ref.raw']),
    'second': ('wlghld whfgfg fllhdd fdwwlh hlddhd', (), [NIGHT + f for f in ('m367.ref.png', 'cd368.ref.raw', 'm366.ref.png', 'm368.ref.png', 'drag-gate-1797414733094314500.raw')] + ['gods-night/rc-m365b.png']),
    'owner2': ('dglhhf gglddw wgldlf dwhglf dfhgfd', ((0, 0), (4, 0), (5, 0), (2, 2), (3, 2), (5, 4)), [LOOK + f for f in ('look1.png', '2-before.png', '6-closed.png')]),   # native pictures made smaller here
}
# Recorded pictures that did NOT make the grid (board -> (letters, cells that are no plain rune, frames)): the tests judge them. `third` is a board of a third battle, of 2026-12-01, with two Pandora skulls
# and an enhanced Light; its letters are the board file that was typed for the move that was then played on it (ep13-20261201-151947/six.txt).
UNSEEN = {
    'third': ('gghfhh gdwdhw fghgdd dwlglw wffwgl', ((0, 2), (5, 0), (5, 4)), ['ep13-20261201-151947/boss1.png']),
    'second': (FRAMES['second'][0], (), ['relic9/S7/b/d4.png', 'relic9/S7/b/a365.png', 'gods-night/m365-after.png', NIGHT + 'drag-gate-1797414335263330300.post.raw']),
}
# Work order 166: the owner's battle of 2026-12-26, 15:43 to 16:12: ten boards on 36 pictures of the recorder, over the WHOLE pulse (-0.73 to 1.77). The ten pictures above went to 0.99 only, and the light at
# the white lines was not exact enough for the brightest pictures: up to 43.5 levels outside between two pictures of one board (the limit of the gate is 40), now 28.5. The letters are those of the
# plan logs, each cell compared by eye with the picture; the cells that are no plain rune (enhanced, an eye badge, a skull) are left out.
A, B, C, D = ('tailscale-test-20261225/runs/20261226-' + run + '/' for run in ('154419-db26', '155227-4504', '160002-ba23', '160807-7329'))
G = 'drag-gate-1798'
BATTLE = {
    'A': ('dglhhf gglddw wgldlf dwhglf dfhgfd', ((0, 0), (4, 0), (5, 0), (2, 2), (3, 2), (5, 4)), [A + 't002.ref.raw', A + G + '271197919738700.raw']),
    'B': ('ddfddh ggdlwf hwldhd ddghwh dwhddd', ((0, 0), (2, 0), (5, 0), (0, 1), (2, 2), (5, 3), (3, 4), (4, 4)), [A + G + '271197919738700.post.raw', A + 't004.ref.raw', A + G + '271322822896400.raw']),
    'C': ('hfddhl hhdwdh fglflg dwlgfd hwglwd', ((4, 0), (5, 0), (2, 1), (3, 2), (0, 3), (3, 3), (0, 4), (3, 4)), [A + G + '271322822896400.post.raw', B + 't001.ref.raw', B + G + '271612725039800.raw']),
    'D': ('hllfgf hlfhdd hhffwh ggldfh fldfdg', ((0, 0), (5, 0), (1, 1), (4, 3), (5, 3), (2, 4)),
          [B + 't002.ref.raw', B + 't003.ref.raw', C + 't001.ref.raw', C + G + '272059902383300.raw', C + 't002.ref.raw', C + G + '272116610380100.raw']),
    'E': ('wlddgw gdwfhd lgfwdh fgwlhf flfwhl', ((2, 0), (5, 0), (2, 2), (5, 2), (0, 3), (4, 4)), [C + G + '272116610380100.post.raw', C + 't003.ref.raw', C + G + '272173432628500.raw']),
    'F': ('hdwlgf ldwhww hllhff lfgwlg gwdllf', ((5, 0), (2, 1), (5, 3), (2, 4)), [C + G + '272173432628500.post.raw', C + 't004.ref.raw', C + G + '272227955643900.raw']),
    'G': ('ffwfdw gffwlf wlgwwh ddhdhg wdhhlg', ((3, 0), (5, 0), (0, 2), (1, 4), (4, 4)), [C + G + '272227955643900.post.raw', C + 't005.ref.raw', C + G + '272283832795400.raw']),
    'H': ('fghghl ghflfl wfdwhf ghhwff wlfdwd', ((4, 0), (0, 2), (1, 2), (4, 4), (5, 4)),
          [C + G + '272283832795400.post.raw', C + 't006.ref.raw', C + 't007.ref.raw', D + 't001.ref.raw', D + G + '272533829661200.raw']),
    'I': ('whwlhl ldfwwf ghdffw fhllhl lglfll', ((4, 1), (0, 3), (4, 3)),
          [D + G + '272533829661200.post.raw', D + 't002.ref.raw', D + G + '272590043953700.raw', D + 't003.ref.raw', D + 't004.ref.raw', D + G + '272633056575400.raw']),
    'J': ('llwfhg hlgldw hlghld gfllfd gddwfl', ((5, 0), (5, 1), (0, 3), (2, 3), (4, 3)), [D + 't005.ref.raw', D + G + '272697009444700.raw']),
}
WEIGHT = {'first': 1.0, 'second': 1.0, 'owner2': 0.1, **{board: 1.0 for board in BATTLE}}   # a picture made smaller here has other edges than one of the recorder: it only helps where the others say little


def frame_of(name):
    data = (SHOTS / name).read_bytes()
    if name.endswith('.raw'):
        return drag.raw_frame(data)
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA) if image.shape[0] == 2340 else image


def plain_cells():
    """{(x, y, letter): the plain rune at that place, float 90x90x3} from the recorded frames without a grid (two runs, plans with BOARD_ROW lines)."""
    seen, saved = {}, turn.atlas()
    logs = [(p, p.with_name(p.name[:-8] + '.log')) for p in sorted(SHOTS.glob('tailscale-test-20261225/runs/*/t*.ref.raw')) if p.parent.name <= LAST_RUN] + [(p, p.with_name(p.name[:-8] + '.plan')) for p in sorted(SHOTS.glob(NIGHT + 'm*.ref.png'))]
    for path, log in logs:
        rows = dict(re.findall(r'^\[TOS\] BOARD_ROW(\d)=(.*)$', log.read_text(encoding='utf-8-sig', errors='replace') if log.is_file() else '', re.M))
        frame = frame_of(path.relative_to(SHOTS).as_posix())
        if len(rows) != 5 or frame.shape != (1170, 540, 3) or marks.find_overlays(frame) or marks.find_go(frame):
            continue
        for y in range(5):
            for x, name in enumerate(rows[str(y)].split(',')):
                if name in marks.LETTERS:
                    seen.setdefault((x, y, marks.LETTERS[name]), []).append(marks.cell_of(marks.board(frame), x, y))
    out = {}
    for key, cells in seen.items():
        small = np.stack([cv2.resize(c, (30, 30), interpolation=cv2.INTER_AREA) for c in cells]).astype(int).reshape(len(cells), -1)
        apart, left = np.stack([np.abs(small - s).mean(1) for s in small]), set(range(len(cells)))
        while left:   # the largest group of equal pictures that looks like a saved plain rune (an enhanced rune or an eye badge does not)
            index = sorted(left)
            first = index[int(np.argmax((apart[np.ix_(index, index)] < 3).sum(1)))]
            near = [j for j in index if apart[first, j] < 3]
            cell = np.median(np.stack([cells[j] for j in near]), axis=0).astype(np.uint8)
            if turn.tolerant_cell_match(cell, turn.NAMES[key[2]], saved, bottom=key[1] == 4):
                out[key] = cell.astype(np.float32)
                break
            left -= set(near)
    if len(out) != 180:
        raise SystemExit(f'only {len(out)} of 180 plain cells: a recording is missing')
    return out


def board_of(cells, letters):
    return np.vstack([np.hstack([cells[x, y, k] for x, k in enumerate(row)]) for y, row in enumerate(letters.split())])


def wood_of(cells):
    """(picture, mask) of the wood between the runes: the pixels that are the same under all six runes, without the corner where an eye badge lies."""
    wood = np.vstack([np.hstack([np.median(np.stack([cells[x, y, k] for k in marks.LETTERS.values()]), axis=0) for x in range(6)]) for y in range(5)])
    same = np.vstack([np.hstack([np.ptp(np.stack([cells[x, y, k] for k in marks.LETTERS.values()]), axis=0).max(axis=2) <= 4 for x in range(6)]) for y in range(5)])
    yy, xx = np.mgrid[:450, :540]
    corner = ((xx % 90 >= 48) & (yy % 90 <= 46)) | ((xx % 90 <= 5) & (yy % 90 <= 46))
    return wood, same & ~corner


def phases(boards, mask):
    """{frame: phase}: the first frame of the board `second` is 0, its second one is 1; every other frame lies on that line (on the wood, which all boards share)."""
    names = FRAMES['second'][2]
    low, step = boards[names[0]][mask], (boards[names[1]] - boards[names[0]])[mask]
    out = {}
    for name, board in boards.items():
        off, weight = board[mask] - low, np.ones(int(mask.sum()))
        for _ in range(8):
            phase = float((weight[:, None] * off * step).sum() / (weight[:, None] * step * step).sum())
            rest = np.abs(off - phase * step).max(axis=1)
            weight = (rest <= max(6, 2 * np.median(rest))).astype(float)
        out[name] = phase
    return out


def fit(cells, boards, phase, use):
    """(L0, step) of each pixel: weighted least squares over the frames of the boards in USE. A pixel that they hardly tell apart (a white edge in each of them) follows its neighbours."""
    normal, right = np.zeros((450, 540, 6, 6)), np.zeros((450, 540, 6))   # the light of green, blue and red: at phase 0 and the step
    white = grid_board.WHITE
    for board in use:
        letters, special, names = {**FRAMES, **BATTLE}[board]
        clean, weight = board_of(cells, letters), np.full((450, 540), WEIGHT[board] / len(names))
        for x, y in special:
            weight[max(0, 90 * y - 6):90 * y + 96, max(0, 90 * x - 6):90 * x + 96] = 0
        for name in names:
            one, t, off = np.ones((450, 540)), phase[name], boards[name] - clean
            for channel, own in ((1, None), (0, (2, 3)), (2, (4, 5))):
                share = -clean[..., channel] / white + (channel == 1)
                terms = [(0, share), (1, t * share)] + ([(own[0], one), (own[1], t * one)] if own else [])
                for i, a in terms:
                    right[..., i] += weight * a * off[..., channel]
                    for j, b in terms:
                        normal[..., i, j] += weight * a * b
    weak = np.eye(6) * 1e-4
    free = np.linalg.solve(normal + weak, right[..., None])[..., 0]
    sure = np.minimum(normal[..., 0, 0], 0.5) * ((free[..., 0] > -5) & (free[..., 0] < 160) & (np.abs(free[..., 1]) < 60))   # how well green (the opacity) is known
    for i in (0, 1):   # a weak pull to the mean of the neighbours that are known well
        near = cv2.GaussianBlur(free[..., i] * sure, (0, 0), 3) / np.maximum(cv2.GaussianBlur(sure, (0, 0), 3), 1e-6)
        normal[..., i, i] += 0.02
        right[..., i] += 0.02 * near
    green0, green1, blue0, blue1, red0, red1 = np.moveaxis(np.linalg.solve(normal + weak, right[..., None])[..., 0], -1, 0)
    return np.dstack([blue0, green0, red0]), np.dstack([blue1, green1, red1])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, default=HERE / 'fixtures' / 'grid')
    parser.add_argument('--without', choices=('first', 'owner2', *BATTLE))
    args = parser.parse_args(argv)
    if SHOTS is None:
        raise SystemExit('the recordings of the main folder are not here')
    if args.without and args.out == HERE / 'fixtures' / 'grid':
        raise SystemExit('--without is a check: give --out')
    cells = plain_cells()
    wood, mask = wood_of(cells)
    every = {**FRAMES, **BATTLE}
    boards = {name: marks.board(frame_of(name)).astype(np.float32) for _, _, names in every.values() for name in names}
    phase = phases(boards, mask)
    low, step = fit(cells, boards, phase, [b for b in every if b != args.without])
    args.out.mkdir(parents=True, exist_ok=True)
    whole = lambda picture: picture.round().clip(0, 255).astype(np.uint8)   # noqa: E731
    for name, picture in (('light-0.png', whole(low)), ('light-1.png', whole(low + step)), ('wood.png', np.dstack([whole(np.where(mask[..., None], wood, 0)), mask.astype(np.uint8) * 255]))):
        cv2.imwrite(str(args.out / name), picture, [cv2.IMWRITE_PNG_COMPRESSION, 9])
    grid_board.FOLDER = args.out
    grid_board._picture.cache_clear()
    for board, (letters, special, names) in every.items():
        clean = board_of(cells, letters)
        for name in names:
            found = grid_board.look(frame_of(name))
            off = np.abs(found.frame[620:1070].astype(float) - clean).max(axis=2)
            for x, y in special:
                off[90 * y:90 * y + 90, 90 * x:90 * x + 90] = 0
            print(f'{board:7} {Path(name).name:34} phase {found.phase:5.2f} wood {found.share:.3f}  the board without the grid against the plain runes: mean {off.mean():.2f}, 99 percent {np.percentile(off, 99):.0f}, 99.9 percent {np.percentile(off, 99.9):.0f}')


if __name__ == '__main__':
    main()
