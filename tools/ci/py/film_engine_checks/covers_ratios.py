import struct, sys
size = lambda f: struct.unpack(">II", open(f"{sys.argv[1]}/{f}", "rb").read()[16:24])
sys.exit(0 if (size("A-9x16.png"), size("A-3x4.png"), size("A-4x3.png")) == ((1080, 1920), (1080, 1440), (1440, 1080)) else 1)
