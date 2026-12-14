#!/usr/bin/env python3
import glob, os, struct

paths = glob.glob('/home/labsim/summit_ai/src/fanuc/fanuc_lrmate200id_support/meshes/lrmate200id*/visual/*.stl')
for path in sorted(paths):
    with open(path, 'rb') as f:
        data = f.read()
    count = struct.unpack_from('<I', data, 80)[0]
    if 84 + count * 50 != len(data):
        print('ASCII_OR_INVALID', path, len(data), count)
        continue
    mins = [float('inf')] * 3; maxs = [float('-inf')] * 3
    for i in range(count):
        off = 84 + i * 50 + 12
        for vertex in range(3):
            xyz = struct.unpack_from('<fff', data, off + vertex * 12)
            for axis, value in enumerate(xyz):
                mins[axis] = min(mins[axis], value); maxs[axis] = max(maxs[axis], value)
    size = [maxs[i] - mins[i] for i in range(3)]
    print(os.path.relpath(path, '/home/labsim/summit_ai/src/fanuc/fanuc_lrmate200id_support/meshes'), 'size=', [round(v,4) for v in size], 'min=', [round(v,4) for v in mins])
