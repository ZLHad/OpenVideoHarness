import glob, struct, sys, zlib
def first_pixel(p):   # the top-left pixel: row 0's first pixel is stored as it is under every PNG filter
    d = open(p, "rb").read(); i, z = 8, b""
    while i < len(d):
        n, k = struct.unpack(">I4s", d[i:i + 8])
        if k == b"IDAT": z += d[i + 8:i + 8 + n]
        i += 12 + n
    return tuple(zlib.decompress(z)[1:4])
m = lambda p: first_pixel(p) == (255, 0, 255)
sys.exit(0 if m(sys.argv[1]) and m(sys.argv[2]) and not any(m(f) for f in glob.glob(sys.argv[3] + "/*.png")) else 1)
