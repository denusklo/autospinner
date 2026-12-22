"""Build phone/tools/fixtures/goend-110/*.png: small CROPS (whole cells, 90x90 each) of the board of recorded GO/END captures, work order 110 (issues #10, #9, #40).

  python make_wo110_fixtures.py            needs the recordings of the main folder (read only)

Each crop holds the cells around a GO tag and an END mark that the tools used to stop on (the neighbour that the green burst of GO or the red sparks of END cover): runes only, no HUD, no name,
no number. The tests paste a crop at its own place (x0, y0) into a board of exact gallery runes (turn-plain.png) and run the cell check of the planning side on it (test_wo110_planning.py).
`index.json` holds, per crop: the place, the GO and END cells (board coordinates), the colour of every cell of the crop as the typed plan of the recorded send or the plan of the tool says (checked
by eye on the crops and by the hue vote of replay110.py), and the neighbour cell that used to stop (stop).
  m177   gods-night/b m177: GO 2,0; END 3,2; the Water rune at 3,1 under the END sparks (stopped: 43 strong pixels left)
  cd355  gods-night/b cd355: GO 2,4; END 0,3; the Dark rune at 0,2 above END (the magenta of the rim is in the colour of the sparks)
  w3z    yz-1217 w3z: GO 4,3; END 3,4; the Water rune at 3,3 under the burst of GO and the sparks of END
  w4e    yz-1217 w4e: GO 5,4; END 4,2; the Dark rune at 3,2 next to END
  w4i    yz-1217 w4i: GO 2,0; END 0,3; the Light rune at 0,2 that the reader flags `Light$` (the sparks)
  w2o    yz-1217 w2o: GO 3,0; END 1,4; the Light rune at 2,4 that the reader flags `Light$` (the sparks)
"""
import json
from pathlib import Path
import sys

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks
import replay93

OUT = HERE.parents[3] / 'phone/tools/fixtures/goend-110'
S = replay93.SHOTS
# name: (source, x0, y0, columns, rows, GO cell, END cell, stop cell, letters of the cells row by row: w Water, f Fire, g Wood, l Light, d Dark, h Heart; read by eye on the crop and equal to the plan letters of
# the typed plan (gods-night) or of the tool (yz-1217, whose recorded plans have no board lines), see replay110.py)
CROPS = {
    'm177': ('gods-night/b/m177.ref.png', 2, 0, 3, 3, (2, 0), (3, 2), (3, 1), 'lfdhwdghl'),
    'cd355': ('gods-night/b/cd355.ref.raw', 0, 2, 3, 3, (2, 4), (0, 3), (0, 2), 'dfglwhhgg'),
    'w3z': ('yz-1217/w3z.ref.png', 2, 2, 2, 3, (4, 3), (3, 4), (3, 3), 'lffwdg'),   # two columns: GO 4,3 is outside the crop (the cell 4,4 under it is an enhanced Light that needs the cell classifier)
    'w4e': ('yz-1217/w4e.ref.png', 3, 2, 3, 3, (5, 4), (4, 2), (3, 2), 'dfhhdwwlg'),
    'w4i': ('yz-1217/w4i.ref.png', 0, 0, 3, 4, (2, 0), (0, 3), (0, 2), 'lwghwdllfldg'),
    'w2o': ('yz-1217/w2o.ref.png', 0, 2, 3, 3, (3, 0), (1, 4), (2, 4), 'dwdhfllfl'),
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    index = {}
    for name, (source, x0, y0, cols, rows, go, end, stop, letters) in CROPS.items():
        frame = replay93.frame_of(S / source)
        if frame.shape[:2] == (2340, 1080):
            frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
        board = marks.board(frame)
        crop = board[y0 * 90:(y0 + rows) * 90, x0 * 90:(x0 + cols) * 90]
        cv2.imwrite(str(OUT / f'{name}.png'), crop, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        index[name] = dict(source=source, x0=x0, y0=y0, cols=cols, rows=rows, go=go, end=end, stop=stop, letters=letters)
        print(name, source, 'GO', marks.find_go(frame), 'END', marks.find_end(frame))
    (OUT / 'index.json').write_text(json.dumps(index, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
