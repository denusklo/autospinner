"""Work order 122: the frames of a request before the tools see them: the head that the app gives each frame, and the exact bytes of a frame that came packed or as a difference. See PROTOCOL.md.

`pack` is what the app does (java.util.zip.Deflater writes the same format), `unpack` is what the service does. A frame that is not rebuilt byte for byte (its SHA-256 says so) is refused.
"""
from collections import namedtuple
from hashlib import sha256
import re
import zlib

import numpy as np

# data: the bytes in the body. stamp: the time stamp of the capture (ns, the steady clock of the phone), None for a bare size. format: one of FORMATS, None for a bare size.
# packed: the bytes are a zlib stream. base: the ID of the frame that this one is a difference to. digest: SHA-256 (hex) of the whole frame.
Sent = namedtuple('Sent', 'data stamp format packed base digest', defaults=(None, None, False, None, None))
SIZES = {'recorder': 540 * 1170 * 3, 'reduced': 540 * 1170 * 3, 'screencap': 16 + 1080 * 2340 * 4, 'png': None}   # bytes of the whole frame; a PNG is packed already
FORMATS = tuple(SIZES)
HEAD = {'bytes', 'stamp', 'format', 'packed', 'base', 'sha256'}


class BadHead(ValueError):
    """The head of a frame is not valid: the request is refused (400)."""


class NotRebuilt(ValueError):
    """The bytes are not the frame that the head promises."""


def head(entry):
    """(size in the body, Sent without its data) of one entry of the field `frames`: an object, or a number (the bytes of a frame, as in order 120: no format and no stamp, so never a frame of a plan or a confirm)."""
    if type(entry) is int:
        entry, bare = dict(bytes=entry), True
    else:
        bare = False
    if not isinstance(entry, dict) or set(entry) - HEAD:
        raise BadHead('frames: a size, or an object with ' + ', '.join(sorted(HEAD)))
    size, stamp, kind, packed, base, digest = (entry.get(k) for k in ('bytes', 'stamp', 'format', 'packed', 'base', 'sha256'))
    if type(size) is not int or size <= 0:
        raise BadHead('frames: the sizes in bytes of the frames that follow the JSON line')
    if bare:
        return size, Sent(None)
    if type(stamp) is not int or not 0 < stamp < 2 ** 63:
        raise BadHead('frames: stamp is the time stamp of the capture in nanoseconds (the steady clock of the phone)')
    if kind not in FORMATS:
        raise BadHead('frames: format is one of ' + ', '.join(FORMATS))
    if type(entry.get('packed', False)) is not bool or (packed and SIZES[kind] is None):
        raise BadHead('frames: packed is true or false, and a PNG is never packed')
    if base is not None and not (packed and isinstance(base, str) and re.fullmatch(r'f[1-9][0-9]{0,8}', base, re.A)):
        raise BadHead('frames: base is the ID of a frame, for a packed frame')
    if packed != (digest is not None) and (packed or digest is not None):
        raise BadHead('frames: a packed frame has the sha256 of the whole frame, another frame has none')
    if digest is not None and not (isinstance(digest, str) and re.fullmatch(r'[0-9a-f]{64}', digest, re.A)):
        raise BadHead('frames: sha256 is 64 hexadecimal digits')
    return size, Sent(None, stamp, kind, bool(packed), base, digest)


def _xor(a, b):
    return np.bitwise_xor(np.frombuffer(a, np.uint8), np.frombuffer(b, np.uint8)).tobytes()


def pack(frame, base=None, level=1):
    """FRAME (whole bytes) as a zlib stream; with BASE (whole bytes of an earlier frame of the same size) the stream holds FRAME xor BASE."""
    if base is not None and len(base) != len(frame):
        raise ValueError('the base has another size')
    return zlib.compress(frame if base is None else _xor(frame, base), level)


def unpack(sent, base=None):
    """The whole bytes of a packed frame. BASE: the whole bytes of the frame that SENT.base names. Never more than the size of the format is unpacked."""
    size = SIZES[sent.format]
    if base is not None and len(base) != size:
        raise NotRebuilt('the base frame has another size')
    stream = zlib.decompressobj()
    try:
        data = stream.decompress(sent.data, size + 1)
    except zlib.error as error:
        raise NotRebuilt('the packed bytes are broken') from error
    if len(data) != size or not stream.eof or stream.unused_data:
        raise NotRebuilt(f'the packed bytes are not one frame of {size} bytes')
    if base is not None:
        data = _xor(data, base)
    if sha256(data).hexdigest() != sent.digest:
        raise NotRebuilt('the rebuilt frame is not the frame that the phone captured (sha256)')
    return data
