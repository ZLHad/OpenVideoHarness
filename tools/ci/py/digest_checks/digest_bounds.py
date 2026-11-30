import sys; sys.path.insert(0, "tools"); from scout import digest
b = digest.bounds(1500, 600, [(590.0, 592.0), (600.5, 601.0), (1195.0, 1199.0)])
sys.exit(0 if b == [(0.0, 591.0), (591.0, 1197.0), (1197.0, 1500)] and digest.bounds(630, 600) == [(0.0, 630)] else 1)
