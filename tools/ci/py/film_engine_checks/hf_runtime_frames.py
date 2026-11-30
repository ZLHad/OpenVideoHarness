import sys, zlib, struct
def first_pixel(f):   # the PNG's first pixel, enough to tell the two clips apart
    d = open(f, "rb").read(); i = 8; idat = b""
    while i < len(d):
        n, kind = struct.unpack(">I4s", d[i:i + 8]); body = d[i + 8:i + 8 + n]; i += 12 + n
        if kind == b"IHDR": bpp = {2: 3, 6: 4}[body[9]]
        if kind == b"IDAT": idat += body
    row = zlib.decompress(idat)
    return tuple(row[1:1 + bpp][:3])
a, b = first_pixel(sys.argv[1] + "/index-t0000.500.png"), first_pixel(sys.argv[1] + "/index-t0001.500.png")
sys.exit(0 if a[0] > 150 and a[1] < 100 and b[1] > 150 and b[0] < 100 else 1)
