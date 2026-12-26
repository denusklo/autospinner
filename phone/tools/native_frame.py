"""The 1080x2340 picture of a half-size frame (540x1170), with the SAME pixels on every machine (work order 134, issue #85).

Why: the readers enlarge a half-size frame (the fast capture, a `.ref.raw` file) with `cv2.resize(frame, (1080, 2340), INTER_CUBIC)` and then
cut crops, hash them (saved user answers, the OCR cache) and read them. The OpenCV build for x86-64 and the build for arm64 (same version,
opencv-python of requirements.txt) give DIFFERENT pixels for that call: 0 to 3 values of 7.6 million differ by 1 (measured on 142 recorded frames: 87 of
142 frames differ). One other value changes the hash of a crop, so a saved answer is not found and a cached reading misses.

The cause (measured, not from the OpenCV source): both builds make the horizontal pass in whole numbers (taps -72, 536, 1800, -216 of 2048) and
the vertical pass in float32, and round to the nearest even number. They add the four products of the vertical pass in another order:
    x86-64:  (s0*b0 + s1*b1) + (s2*b2 + s3*b3)        arm64:  s0*b0 + (s1*b1 + (s2*b2 + s3*b3))
A float32 sum rounds after every step, so the two orders differ where the value is next to a half.

What this module does: `up2` gives the pixels of the x86-64 build (the machine on which every saved answer, crop hash and OCR cache entry was
made), on every machine. `exact_up2` computes them with numpy in the x86-64 order: every step is one IEEE float32 operation, numpy never joins
a product and a sum, so it is the same on every machine (about 20 times slower than OpenCV). `up2` uses OpenCV itself when OpenCV on this
machine gives the reference pixels for the PROBE (native_frame_probe.py: 91 recorded 4x4 neighbourhoods on which the other known orders and
"round half up" give another pixel; a noise picture does not show the difference), else `exact_up2`. TOS_EXACT_UPSCALE=1 forces `exact_up2`. So nothing changes on the development machine, and another machine cannot drift:
phone/tools/test_native_frame.py fails when `exact_up2` and OpenCV differ on a recorded frame of a machine that passed the probe, and when
the pixels of the fixtures are not the recorded ones.
Limit: the probe proves the order of the sums for one picture. A build with a third order that agrees on the probe and differs elsewhere
would pass it; the test with the recorded frames is the second witness (run it on a new machine).
Only the exact case 540x1170x3 uint8 -> 1080x2340 is covered. Every other size goes to OpenCV as before (not equal between the builds: see
the report of work order 134).
"""
import os

import base64

import cv2
import numpy as np

import native_frame_probe

HALF = (1170, 540, 3)
NATIVE = (1080, 2340)   # (width, height), as cv2.resize takes it
_F = np.float32
_TAPS = (_F(-72), _F(536), _F(1800), _F(-216))                    # cubic (A = -0.75) at the phase 0.75, times 2048; the phase 0.25 is the reverse
_BETA = tuple(t * (_F(1.0) / _F(2048 * 2048)) for t in _TAPS)     # exact: a division by a power of two
PROBE_BANDS = 2          # bands of 135 neighbourhoods (4 rows x 540 columns: the row width of a half frame)
_native_ok = None


def exact_up2(im):
    """Twice the size of IM (HxWx3 or HxW uint8), cubic, with the pixels of cv2.resize of the x86-64 build. Pure numpy, the same on every machine."""
    if im.dtype != np.uint8 or im.ndim not in (2, 3):
        raise ValueError('exact_up2 takes a uint8 picture.')
    flat = im.ndim == 2
    if flat:
        im = im[:, :, None]
    h, w, c = im.shape
    if h < 2 or w < 2:
        raise ValueError('exact_up2 takes a picture of at least 2x2.')
    t = _TAPS
    p = np.empty((h, w + 4, c), _F)                                # the columns, the edge repeated twice on each side
    p[:, 2:w + 2] = im
    p[:, :2] = im[:, :1]
    p[:, w + 2:] = im[:, w - 1:]
    q = np.empty((h + 4, 2 * w, c), _F)                            # the horizontal pass: whole numbers below 2^24, so float32 holds them exactly
    m = q[2:h + 2]
    even, odd = m[:, 0::2], m[:, 1::2]
    np.multiply(p[:, 0:w], t[0], out=even)
    even += t[1] * p[:, 1:w + 1]
    even += t[2] * p[:, 2:w + 2]
    even += t[3] * p[:, 3:w + 3]
    np.multiply(p[:, 1:w + 1], t[3], out=odd)
    odd += t[2] * p[:, 2:w + 2]
    odd += t[1] * p[:, 3:w + 3]
    odd += t[0] * p[:, 4:w + 4]
    q[:2] = m[:1]                                                  # the rows, the edge repeated twice on each side
    q[h + 2:] = m[h - 1:]
    prod = [q * b for b in _BETA]                                  # one float32 rounding per product
    out = np.empty((2 * h, 2 * w, c), np.uint8)
    for phase, k in ((0, (0, 1, 2, 3)), (1, (3, 2, 1, 0))):
        a = prod[k[0]][phase:phase + h] + prod[k[1]][phase + 1:phase + 1 + h]
        b = prod[k[2]][phase + 2:phase + 2 + h] + prod[k[3]][phase + 3:phase + 3 + h]
        a += b                                                     # (s0*b0 + s1*b1) + (s2*b2 + s3*b3): the order of the x86-64 build
        np.rint(a, out=a)                                          # to the nearest even number
        np.clip(a, 0, 255, out=a)
        out[phase::2] = a
    return out[:, :, 0] if flat else out


def probe():
    """The probe picture, 8 x 540 x 3: the recorded 4x4 neighbourhoods side by side (repeated to fill the bands). The pixel that showed the
    difference in the recorded frame is computed again from the same 16 pixels (the four taps of a row and of a column lie inside one neighbourhood)."""
    data = base64.b64decode(''.join(native_frame_probe.PATCHES))
    patches = np.frombuffer(data, np.uint8).reshape(-1, 4, 4, 3)
    per_band = HALF[1] // 4
    out = np.empty((4 * PROBE_BANDS, HALF[1], 3), np.uint8)
    for n in range(PROBE_BANDS * per_band):
        band, col = divmod(n, per_band)
        out[4 * band:4 * band + 4, 4 * col:4 * col + 4] = patches[n % len(patches)]
    return out


def native_is_reference():
    """True when cv2.resize of this machine gives the reference pixels for the probe (asked once per process)."""
    global _native_ok
    if _native_ok is None:
        p = probe()
        _native_ok = bool(np.array_equal(cv2.resize(p, (2 * p.shape[1], 2 * p.shape[0]), interpolation=cv2.INTER_CUBIC), exact_up2(p)))
    return _native_ok


def up2(frame):
    """The 1080x2340 picture of a 540x1170x3 uint8 FRAME: the reference pixels on every machine."""
    if getattr(frame, 'shape', None) != HALF or frame.dtype != np.uint8:
        raise ValueError(f'up2 takes a 540x1170 BGR frame (uint8), got {getattr(frame, "shape", None)}.')
    if os.environ.get('TOS_EXACT_UPSCALE') != '1' and native_is_reference():
        return cv2.resize(frame, NATIVE, interpolation=cv2.INTER_CUBIC)
    return exact_up2(frame)


def to_native(frame, size=NATIVE):
    """What `cv2.resize(frame, size, interpolation=cv2.INTER_CUBIC)` gave before, with the reference pixels for a half-size frame.
    Any other shape or size goes to OpenCV unchanged (a frame of the native size comes back as a copy)."""
    if tuple(size) == NATIVE and getattr(frame, 'shape', None) == HALF and frame.dtype == np.uint8:
        return up2(frame)
    return cv2.resize(frame, tuple(size), interpolation=cv2.INTER_CUBIC)
