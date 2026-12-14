"""R14 emoji support: differential test of the three patched text converters.

The stock routines run from the unmodified player, the replacements through the PATCHED
entry points (so the jump patches are exercised too). For every input without a valid
4-byte UTF-8 sequence / valid surrogate pair, outputs, return values and untouched buffer
bytes must be identical. With them, the result must be correct UTF-8 / UTF-16.
"""
import random, struct
from emu import Emu, ROOT

rnd = random.Random(14)
stock = Emu(player=ROOT / 'build/hiby_player.stock'); new = Emu()
for e in (stock, new):
    e.allow(0x47a840, 0x47a9d0); e.allow(0x47b300, 0x47b490)
SRC = 0x02300000; DST = 0x02310000


def run(e, fn, data, *args):
    e.u.mem_write(SRC, data + b'\0' * 8); e.u.mem_write(DST, b'\xaa' * 4096)
    bad = 0x02320000; e.w32(bad, 0x55555555)
    r = e.call(fn, SRC, DST, *args, bad) if fn == 0x47b3c0 else e.call(fn, SRC, DST, *args)
    return r, bytes(e.u.mem_read(DST, 4096)), e.r32(bad)


def utf8_input():
    parts = []
    for _ in range(rnd.randint(0, 30)):
        k = rnd.random()
        if k < .35: parts.append(bytes([rnd.randint(1, 127)]))
        elif k < .55: parts.append(chr(rnd.randint(0x80, 0xffff)).encode('utf-8', 'surrogatepass'))
        elif k < .70: parts.append(chr(rnd.choice([0x1f1e9, 0x1f1ea, 0x1f600, 0x10000, 0x10ffff, rnd.randint(0x10000, 0x10ffff)])).encode())
        else: parts.append(bytes([rnd.randint(0x80, 0xff)]))            # stray / truncated bytes
    return b''.join(parts)


def has_four(b):
    return any((b[i] & 0xf8) == 0xf0 and 0x10000 <= int.from_bytes(b[i:i+4], 'big') and
               all((x & 0xc0) == 0x80 for x in b[i+1:i+4]) and len(b[i:i+4]) == 4 for i in range(len(b)))


same = diff = 0
for n in range(1500):
    data = utf8_input(); mx = rnd.choice([0, 1, 2, 3, 5, 8, 40, 300])
    for fn in (0x47b300, 0x47b3c0):
        a = run(stock, fn, data, mx); b = run(new, fn, data, mx)
        four = any(0x10000 <= ord(c) for c in data.decode('utf-8', 'ignore'))
        if not four:
            assert a == b, (fn, data, mx, a[0], b[0]); same += 1
        else:
            diff += 1
            assert b[1][2 * max(mx, 0):] == b'\xaa' * (4096 - 2 * max(mx, 0)), ('wrote past max', data, mx)
            if mx == 300:        # roomy buffer: must equal Python's decoding with stock 0x7f rules
                r, out, bad = b; units = r - 1
                got = out[:2 * units].decode('utf-16le', 'surrogatepass')
                ref = []; i = 0; d = data + b'\0\0\0'
                while i < len(data):
                    c = d[i]
                    four = (c & 0xf8) == 0xf0 and all((x & 0xc0) == 0x80 for x in d[i+1:i+4])
                    cp = ((c & 7) << 18 | (d[i+1] & 63) << 12 | (d[i+2] & 63) << 6 | (d[i+3] & 63)) if four else 0
                    if four and 0x10000 <= cp <= 0x10ffff: ref.append(chr(cp)); i += 4
                    elif c < 0x80: ref.append(chr(c)); i += 1
                    elif (c & 0xe0) == 0xc0 and (d[i+1] & 0xc0) == 0x80: ref.append(chr((c & 31) << 6 | (d[i+1] & 63))); i += 2
                    elif (c & 0xf0) == 0xe0 and (d[i+1] & 0xc0) == 0x80 and (d[i+2] & 0xc0) == 0x80:
                        ref.append(chr((c << 12 | (d[i+1] & 63) << 6 | (d[i+2] & 63)) & 0xffff)); i += 3
                    else: ref.append('\x7f'); i += 1
                assert got.encode('utf-16le', 'surrogatepass') == ''.join(ref).encode('utf-16le', 'surrogatepass'), (data, got, ref)
                assert out[2 * units:2 * units + 2] == b'\0\0'
for n in range(2000):                         # extra emoji-free inputs: must be identical
    data = b''.join(rnd.choice([bytes([rnd.randint(1, 127)]), chr(rnd.randint(0x80, 0xffff)).encode('utf-8', 'surrogatepass'),
                                bytes([rnd.randint(0x80, 0xf7)])]) for _ in range(rnd.randint(0, 25)))
    if has_four(data): continue
    mx = rnd.choice([0, 1, 2, 7, 300])
    for fn in (0x47b300, 0x47b3c0):
        assert run(stock, fn, data, mx) == run(new, fn, data, mx), (fn, data, mx); same += 1
print(f'PASS utf8_to_unicode(2): {same} BMP/invalid cases identical to stock; {diff} emoji cases decoded to surrogate pairs')

same = diff = 0
for n in range(1500):
    units = []
    for _ in range(rnd.randint(0, 30)):
        k = rnd.random()
        if k < .4: units.append(rnd.randint(1, 0x7f))
        elif k < .7: units.append(rnd.randint(0x80, 0xffff))
        elif k < .85: c = rnd.randint(0x10000, 0x10ffff) - 0x10000; units += [0xd800 + (c >> 10), 0xdc00 + (c & 1023)]
        else: units.append(rnd.randint(0xd800, 0xdfff))                       # lone surrogate
    data = struct.pack(f'<{len(units)}H', *units)
    a = run(stock, 0x47a840, data); b = run(new, 0x47a840, data)
    pair = any(0xd800 <= units[i] <= 0xdbff and 0xdc00 <= units[i+1] <= 0xdfff for i in range(len(units) - 1))
    if not pair:
        assert a == b, (units, a[0], b[0]); same += 1
    else:
        diff += 1; r, out, _ = b
        # Valid pairs become 4-byte UTF-8; lone surrogates keep the stock 3-byte form.
        ref = data.decode('utf-16le', 'surrogatepass').encode('utf-8', 'surrogatepass')
        assert out[:r] == ref and out[r] == 0, (units, out[:r], ref)
print(f'PASS UnicodeToUtf8: {same} cases identical to stock; {diff} cases with emoji encoded as 4-byte UTF-8')

# The concrete failing file from the 2026-12-14 report.
name = '13 - DEUTSCHLAND 🇩🇪 (MIT IKKIMEL).flac'
r, out, _ = run(stock, 0x47a840, name.encode('utf-16le') + b'\0\0')
assert out[:r] != name.encode()
r, out, _ = run(new, 0x47a840, name.encode('utf-16le') + b'\0\0')
assert out[:r] == name.encode()
r, out, _ = run(stock, 0x47b300, name.encode(), 300); assert '\x7f' in out[:2 * (r - 1)].decode('utf-16le', 'surrogatepass')
r, out, _ = run(new, 0x47b300, name.encode(), 300); assert out[:2 * (r - 1)].decode('utf-16le', 'surrogatepass') == name
print('PASS "13 - DEUTSCHLAND 🇩🇪 (MIT IKKIMEL).flac": stock garbles it both ways, R14 round-trips it exactly')
