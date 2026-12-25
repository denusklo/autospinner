"""Work order 134 (issue #85): the enlarged half-size frame has the same pixels on every machine (phone/tools/native_frame.py).

No recording is needed for the core tests (the probe and a picture made from it). One test reads 12 recorded half frames when the
recordings are there (TOS_SHOTS or phone/screenshots) and is skipped without them.
"""
import base64
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import native_frame as nf  # noqa: E402
import native_frame_probe  # noqa: E402
import rune_data  # noqa: E402

SHOTS = Path(os.environ.get('TOS_SHOTS') or HERE.parent / 'screenshots')
F = np.float32
sha = lambda a: hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()

# The reference pixels (the x86-64 build of opencv-python of requirements.txt), as SHA-256 of the enlarged picture.
PROBE_SHA = '4976a332d8e0a916'      # first 16 hex digits
PICTURE_SHA = 'e05bec0ed3fef10f'
# 12 recorded half frames (540x1170 RGB bytes) and the first 20 hex digits of SHA-256 of cv2.resize on the development machine.
RECORDED = {
    'arena-1209/c4c.ref.raw': 'a690e63c6295c6355a16',
    'arena-1209/drag-gate-1796830642882069100.post.raw': '62bd16e2d1fc8529866d',
    'arena-1214/cmd/b4w5.ref.raw': '0bf15f27a163b2e930fe',
    'arena-1214/cmd/drag-gate-1797185926864112300.post.raw': '6a82c1aadd594ba9d935',
    'arena-1214/cmd/drag-gate-1797188496910374400.raw': 'c1fea7c70a8beada6f7d',
    'arena-1214/cmd/drag-gate-1797192039716994400.raw': '7b23138f909547a02fb5',
    'arena-1214/cmd/drag-gate-1797193496276238000.raw': '2a11596a38115795aa5a',
    'arena-1214/cmd/drag-gate-1797336275213687000.raw': '90f3734826a27e5b4521',
    'arena-1214c/b3/m1.ref.raw': 'e34573eb2b2ea4ea0203',
    'arena-1209/drag-gate-1796815684976843800.post.raw': '78c8a5185e1954c2f757',
    'arena-1209/drag-gate-1796816754093257500.post.raw': '964490d521bf6adc7cbc',
    'arena-1209/p6.ref.raw': 'd076cfdd5a5e6d2f0833',
}


def picture():
    """A 540x1170 picture made of the probe neighbourhoods (no screen content), the same on every machine."""
    patches = np.frombuffer(base64.b64decode(''.join(native_frame_probe.PATCHES)), np.uint8).reshape(-1, 4, 4, 3)
    out = np.zeros(nf.HALF, np.uint8)
    for band in range(nf.HALF[0] // 4):
        for col in range(nf.HALF[1] // 4):
            out[4 * band:4 * band + 4, 4 * col:4 * col + 4] = patches[(band * 7 + col * 3 + (band * col) % 5) % len(patches)]
    out[-2:] = out[-4:-2]
    return out


def other_order(im, order):
    """The cubic enlargement with ANOTHER order of the vertical sums or another rounding: what the reference is NOT."""
    h, w, c = im.shape
    t = [int(x) for x in nf._TAPS]
    a = np.pad(im.astype(np.int64), ((0, 0), (2, 2), (0, 0)), mode='edge')
    hor = np.empty((h, 2 * w, c), np.int64)
    hor[:, 0::2] = t[0] * a[:, 0:w] + t[1] * a[:, 1:w + 1] + t[2] * a[:, 2:w + 2] + t[3] * a[:, 3:w + 3]
    hor[:, 1::2] = t[3] * a[:, 1:w + 1] + t[2] * a[:, 2:w + 2] + t[1] * a[:, 3:w + 3] + t[0] * a[:, 4:w + 4]
    q = np.pad(hor, ((2, 2), (0, 0), (0, 0)), mode='edge')
    out = np.empty((2 * h, 2 * w, c), np.uint8)
    for phase, k in ((0, (0, 1, 2, 3)), (1, (3, 2, 1, 0))):
        rows = [q[phase + j:phase + j + h] for j in range(4)]
        s = [r.astype(F) for r in rows]
        b = [nf._BETA[i] for i in k]
        if order == 'arm64':
            v = np.rint(s[0] * b[0] + (s[1] * b[1] + (s[2] * b[2] + s[3] * b[3])))
        elif order == 'left to right':
            v = np.rint(((s[0] * b[0] + s[1] * b[1]) + s[2] * b[2]) + s[3] * b[3])
        elif order == 'half up':
            v = (rows[0] * t[k[0]] + rows[1] * t[k[1]] + rows[2] * t[k[2]] + rows[3] * t[k[3]] + (1 << 21)) >> 22
        else:
            raise ValueError(order)
        out[phase::2] = np.clip(v, 0, 255)
    return out


class Reference(unittest.TestCase):
    def test_the_probe_and_the_picture_give_the_recorded_pixels_on_this_machine(self):
        probe = nf.probe()
        self.assertEqual(probe.shape, (8, 540, 3))
        self.assertEqual(sha(nf.exact_up2(probe))[:16], PROBE_SHA)
        self.assertEqual(sha(nf.exact_up2(picture()))[:16], PICTURE_SHA)
        self.assertEqual(sha(nf.up2(picture()))[:16], PICTURE_SHA)          # whichever way this machine takes
        self.assertEqual(nf.up2(picture()).shape, (2340, 1080, 3))

    def test_the_probe_is_not_blind(self):
        """The other orders and the other rounding give other pixels on the probe: a build that uses one of them fails the probe."""
        probe, want = nf.probe(), nf.exact_up2(nf.probe())
        counts = {order: int(np.count_nonzero(other_order(probe, order) != want)) for order in ('arm64', 'left to right', 'half up')}
        self.assertEqual(counts, {'arm64': 96, 'left to right': 63, 'half up': 420})
        whole = picture()
        self.assertGreater(int(np.count_nonzero(other_order(whole, 'arm64') != nf.exact_up2(whole))), 1000)

    def test_opencv_of_this_machine_is_used_only_when_it_gives_the_reference(self):
        probe = nf.probe()
        native = cv2.resize(probe, (1080, 16), interpolation=cv2.INTER_CUBIC)
        same = bool(np.array_equal(native, nf.exact_up2(probe)))
        self.assertEqual(nf.native_is_reference(), same)
        whole = picture()
        if same:   # the development machine (x86-64): OpenCV is the reference, on the whole picture too
            self.assertTrue(np.array_equal(cv2.resize(whole, nf.NATIVE, interpolation=cv2.INTER_CUBIC), nf.exact_up2(whole)))
        else:      # another build: its own resize is NOT used
            self.assertFalse(np.array_equal(cv2.resize(whole, nf.NATIVE, interpolation=cv2.INTER_CUBIC), nf.exact_up2(whole)))
            with patch.object(nf.cv2, 'resize', side_effect=AssertionError('the resize of this machine was used')):
                self.assertEqual(sha(nf.up2(whole))[:16], PICTURE_SHA)

    def test_a_machine_that_fails_the_probe_takes_the_exact_way(self):
        whole = picture()
        with patch.object(nf, '_native_ok', False), patch.object(nf.cv2, 'resize', side_effect=AssertionError('the resize of this machine was used')):
            self.assertEqual(sha(nf.up2(whole))[:16], PICTURE_SHA)
            self.assertEqual(sha(nf.to_native(whole))[:16], PICTURE_SHA)
        with patch.object(nf, '_native_ok', None):   # the probe is asked again, and a resize that gives other pixels fails it
            real = cv2.resize
            with patch.object(nf.cv2, 'resize', side_effect=lambda *a, **k: np.clip(real(*a, **k).astype(np.int16) + 1, 0, 255).astype(np.uint8)):
                self.assertFalse(nf.native_is_reference())
                self.assertEqual(sha(nf.up2(whole))[:16], PICTURE_SHA)

    def test_the_variable_forces_the_exact_way(self):
        with patch.dict(os.environ, {'TOS_EXACT_UPSCALE': '1'}), patch.object(nf.cv2, 'resize', side_effect=AssertionError('the resize of this machine was used')):
            self.assertEqual(sha(nf.up2(picture()))[:16], PICTURE_SHA)

    def test_only_the_half_frame_is_changed(self):
        whole = picture()
        for bad in (whole[:, :, 0], whole[:1168], whole.astype(np.float32), None):
            with self.assertRaises(ValueError):
                nf.up2(bad)
        big = nf.up2(whole)
        same = nf.to_native(big)
        self.assertTrue(np.array_equal(same, big))                                  # a native frame comes back as it is
        small = whole[:585, :270]
        self.assertTrue(np.array_equal(nf.to_native(small), cv2.resize(small, nf.NATIVE, interpolation=cv2.INTER_CUBIC)))   # other sizes: OpenCV, as before
        self.assertTrue(np.array_equal(nf.to_native(whole, (540, 1170)), whole))
        gray = whole[:, :, 0]
        self.assertEqual(nf.exact_up2(gray).shape, (2340, 1080))
        self.assertTrue(np.array_equal(nf.exact_up2(gray), nf.exact_up2(whole)[:, :, 0]))
        with self.assertRaises(ValueError):
            nf.exact_up2(whole.astype(np.int32))

    def test_the_frame_reader_of_the_cell_data_uses_it(self):
        whole = picture()
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'half.png'
            self.assertTrue(cv2.imwrite(str(file), whole))
            self.assertEqual(sha(rune_data.frame(file, allow_half=True))[:16], PICTURE_SHA)
            with patch.object(nf, '_native_ok', False), patch.object(nf.cv2, 'resize', side_effect=AssertionError('the resize of this machine was used')):
                self.assertEqual(sha(rune_data.frame(file, allow_half=True))[:16], PICTURE_SHA)

    def test_no_reader_enlarges_a_frame_to_the_native_size_by_itself(self):
        """The call that differs between the builds must not come back: a reader, gate or tool that enlarges to 1080x2340 goes through native_frame."""
        root = HERE.parents[1]
        call = __import__('re').compile(r'cv2\.resize\([^\n]*(\(1080, ?2340\)|NATIVE|\(W, ?H\))[^\n]*INTER_CUBIC')
        found = []
        for folder in ('phone/tools', '.agents/skills/tos-phone-tour/scripts', '.agents/skills/tos-backpack/scripts', '.agents/skills/tos-team-glossary/scripts', 'bridge'):
            for file in sorted((root / folder).glob('*.py')):
                if file.name.startswith(('test_', 'make_')) or file.name == 'native_frame.py':
                    continue   # a test or a fixture maker may enlarge a picture of its own
                for n, line in enumerate(file.read_text(encoding='utf-8').splitlines(), 1):
                    if call.search(line):
                        found.append(f'{folder}/{file.name}:{n}')
        self.assertEqual(found, [])

    @unittest.skipUnless(all((SHOTS / name).is_file() for name in RECORDED), 'the recorded half frames are not on this machine')
    def test_twelve_recorded_frames_give_the_pixels_of_the_development_machine(self):
        for name, want in RECORDED.items():
            with self.subTest(name=name):
                frame = cv2.cvtColor(np.frombuffer((SHOTS / name).read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
                self.assertEqual(sha(nf.exact_up2(frame))[:20], want)
                self.assertEqual(sha(nf.up2(frame))[:20], want)


if __name__ == '__main__':
    unittest.main()
