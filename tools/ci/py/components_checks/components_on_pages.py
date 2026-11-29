import struct, sys, zlib
def rows(f):   # the PNG's pixel rows (8-bit RGB or RGBA, filter bytes kept; enough to tell a drawn frame from an empty one)
    d = open(f, "rb").read(); i = 8; idat = b""
    while i < len(d):
        n, kind = struct.unpack(">I4s", d[i:i + 8]); body = d[i + 8:i + 8 + n]; i += 12 + n
        if kind == b"IHDR": w, h = struct.unpack(">II", body[:8])
        if kind == b"IDAT": idat += body
    return w, h, zlib.decompress(idat)
for f in sys.argv[1:]:
    w, h, raw = rows(f)
    if (w, h) != (640, 360) or len(set(raw[::97])) < 8:   # a frame of one flat colour has a handful of byte values
        sys.exit(f"{f}: {w}x{h}, {len(set(raw[::97]))} values")
