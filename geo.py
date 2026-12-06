# -*- coding: utf-8 -*-
"""Геометрия, процедурные текстуры и шейдеры (без Kivy, чтобы можно было тестировать).
Формат вершины (13 float): pos3, normal3, color3, uv2, mat2(emissive, spec).
В режиме u_mode=2 (без освещения) mat.y используется как альфа."""
import math
import random
from core import ARENA, hexrgb, hexstr, clamp

FLOATS = 13
MAX_V = 60000


def smooth(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def rot_matrix(rx, ry, rz):
    """углы в градусах; R = Rz * Ry * Rx"""
    ax, ay, az = math.radians(rx), math.radians(ry), math.radians(rz)
    cx, sx = math.cos(ax), math.sin(ax)
    cy, sy = math.cos(ay), math.sin(ay)
    cz, sz = math.cos(az), math.sin(az)
    return (
        (cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
        (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
        (-sy, cy * sx, cy * cx),
    )


def mat_mul(A, B):
    return tuple(tuple(sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def mat_vec(R, v):
    return (R[0][0] * v[0] + R[0][1] * v[1] + R[0][2] * v[2],
            R[1][0] * v[0] + R[1][1] * v[1] + R[1][2] * v[2],
            R[2][0] * v[0] + R[2][1] * v[1] + R[2][2] * v[2])


def mul(c, k):
    return (c[0] * k, c[1] * k, c[2] * k)


def mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


class Geo(object):
    def __init__(self):
        self.v = []
        self.idx = []
        self.n = 0

    def vert(self, p, n, c, uv, emis, spec):
        self.v.extend((p[0], p[1], p[2], n[0], n[1], n[2], c[0], c[1], c[2], uv[0], uv[1], emis, spec))
        self.n += 1

    def quad(self, p, n, cols, uvs, emis=0.0, spec=0.0):
        i0 = self.n
        for k in range(4):
            self.vert(p[k], n, cols[k], uvs[k], emis, spec)
        self.idx.extend((i0, i0 + 1, i0 + 2, i0, i0 + 2, i0 + 3))

    def tri(self, p, n, cols, uvs, emis=0.0, spec=0.0):
        i0 = self.n
        for k in range(3):
            self.vert(p[k], n, cols[k], uvs[k], emis, spec)
        self.idx.extend((i0, i0 + 1, i0 + 2))

    # ---------------------------------------------------------------- box
    def box(self, cx, cy, cz, sx, sy, sz, col, rot=None, ao=0.7, emis=0.0, spec=0.1, uvs=0.0, top=1.08):
        hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
        R = rot_matrix(*rot) if rot else None
        faces = [
            ((1, 0, 0), [(hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz)], 's', (sz, sy)),
            ((-1, 0, 0), [(-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz)], 's', (sz, sy)),
            ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)], 's', (sx, sy)),
            ((0, 0, -1), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)], 's', (sx, sy)),
            ((0, 1, 0), [(-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz)], 't', (sx, sz)),
            ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)], 'b', (sx, sz)),
        ]
        dark = mul(col, ao)
        for nrm, pts, kind, dim in faces:
            if R:
                nrm = mat_vec(R, nrm)
                pts = [mat_vec(R, p) for p in pts]
            pts = [(p[0] + cx, p[1] + cy, p[2] + cz) for p in pts]
            if kind == 's':
                cols = [dark, dark, col, col]
            elif kind == 't':
                tc = mul(col, top)
                cols = [tc] * 4
            else:
                bc = mul(dark, 0.6)
                cols = [bc] * 4
            u, v = dim[0] * uvs, dim[1] * uvs
            self.quad(pts, nrm, cols, [(0, 0), (u, 0), (u, v), (0, v)], emis, spec)

    # ---------------------------------------------------------------- cylinder
    def cyl(self, cx, cy, cz, r, length, seg, col, axis='z', rot=None, emis=0.0, spec=0.4, r2=None, caps=True):
        R = None
        if axis == 'y':
            R = rot_matrix(-90, 0, 0)
        elif axis == 'x':
            R = rot_matrix(0, 90, 0)
        if rot:
            Ru = rot_matrix(*rot)
            R = mat_mul(Ru, R) if R else Ru
        if r2 is None:
            r2 = r
        h = length / 2.0
        base = self.n
        for i in range(seg + 1):
            a = 2 * math.pi * i / seg
            ca, sa = math.cos(a), math.sin(a)
            n = (ca, sa, 0)
            if R:
                n = mat_vec(R, n)
            for z, rr in ((-h, r), (h, r2)):
                p = (ca * rr, sa * rr, z)
                if R:
                    p = mat_vec(R, p)
                self.vert((p[0] + cx, p[1] + cy, p[2] + cz), n, col, (i / float(seg), 0.0 if z < 0 else 1.0), emis, spec)
        for i in range(seg):
            a0 = base + i * 2
            self.idx.extend((a0, a0 + 1, a0 + 3, a0, a0 + 3, a0 + 2))
        if caps:
            for z, rr, nz in ((-h, r, -1), (h, r2, 1)):
                n = (0, 0, nz)
                if R:
                    n = mat_vec(R, n)
                c0 = self.n
                p = (0, 0, z)
                if R:
                    p = mat_vec(R, p)
                self.vert((p[0] + cx, p[1] + cy, p[2] + cz), n, col, (0.5, 0.5), emis, spec)
                for i in range(seg + 1):
                    a = 2 * math.pi * i / seg
                    p = (math.cos(a) * rr, math.sin(a) * rr, z)
                    if R:
                        p = mat_vec(R, p)
                    self.vert((p[0] + cx, p[1] + cy, p[2] + cz), n, col, (0.5, 0.5), emis, spec)
                for i in range(seg):
                    self.idx.extend((c0, c0 + 1 + i, c0 + 2 + i))

    # ---------------------------------------------------------------- призма (нож)
    def prism_x(self, pts_zy, thick, col, x0=0.0, emis=0.0, spec=0.9, edge_col=None):
        """профиль в плоскости (z,y), выдавливается вдоль X. Выпуклый/звёздный многоугольник."""
        cz = sum(p[0] for p in pts_zy) / len(pts_zy)
        cy = sum(p[1] for p in pts_zy) / len(pts_zy)
        h = thick / 2.0
        for sgn in (1, -1):
            n = (sgn, 0, 0)
            c0 = self.n
            self.vert((x0 + sgn * h, cy, cz), n, col, (0.5, 0.5), emis, spec)
            for (z, y) in pts_zy:
                self.vert((x0 + sgn * h, y, z), n, col, (0.5, 0.5), emis, spec)
            m = len(pts_zy)
            for i in range(m):
                a, b = c0 + 1 + i, c0 + 1 + (i + 1) % m
                if sgn > 0:
                    self.idx.extend((c0, a, b))
                else:
                    self.idx.extend((c0, b, a))
        m = len(pts_zy)
        for i in range(m):
            z0, y0 = pts_zy[i]
            z1, y1 = pts_zy[(i + 1) % m]
            ez, ey = z1 - z0, y1 - y0
            l = math.hypot(ez, ey) or 1.0
            n = (0, ey / l, -ez / l)
            ec = edge_col or col
            self.quad([(x0 - h, y0, z0), (x0 + h, y0, z0), (x0 + h, y1, z1), (x0 - h, y1, z1)], n, [ec] * 4,
                      [(0, 0), (1, 0), (1, 1), (0, 1)], emis, spec)

    def billboard_quads(self):
        pass


def chunks(geo):
    """разбивает Geo на куски <= MAX_V вершин. возвращает [(verts, idx)]"""
    if geo.n <= MAX_V:
        return [(geo.v, geo.idx)]
    out = []
    # простое разбиение по треугольникам (вершины не разделяются между треугольниками куска)
    v, idx = geo.v, geo.idx
    cv, ci, remap = [], [], {}
    for t in range(0, len(idx), 3):
        tri = idx[t:t + 3]
        need = [k for k in tri if k not in remap]
        if len(remap) + len(need) > MAX_V:
            out.append((cv, ci))
            cv, ci, remap = [], [], {}
        for k in tri:
            if k not in remap:
                remap[k] = len(remap)
                cv.extend(v[k * FLOATS:(k + 1) * FLOATS])
            ci.append(remap[k])
    if ci:
        out.append((cv, ci))
    return out


# ====================================================================== текстуры (RGBA bytes)
def tex_panel(size=64):
    """серая панельная текстура для ящиков/стен (множится на цвет вершин)"""
    buf = bytearray(size * size * 4)
    rng = random.Random(7)
    for y in range(size):
        for x in range(size):
            v = 0.86 + rng.random() * 0.08
            # швы панелей
            if x % 32 < 2 or y % 32 < 2:
                v *= 0.55
            elif x % 32 == 2 or y % 32 == 2:
                v *= 1.12
            # заклёпки
            if (x % 32 in (5, 6) or x % 32 in (25, 26)) and (y % 32 in (5, 6) or y % 32 in (25, 26)):
                v *= 1.25
            # лёгкая полоска грязи
            v *= 0.92 + 0.08 * math.sin(y * 0.4 + x * 0.05)
            c = int(clamp(v, 0, 1.2) * 214)
            c = min(c, 255)
            i = (y * size + x) * 4
            buf[i] = c
            buf[i + 1] = c
            buf[i + 2] = c
            buf[i + 3] = 255
    return size, size, bytes(buf)


def tex_floor(M, size=128):
    base = hexstr(M['floor'][0])
    line = hexstr(M['floor'][1])
    tile = hexstr(M['floor'][2])
    buf = bytearray(size * size * 4)
    rng = random.Random(11)
    cell = size // 4
    for y in range(size):
        for x in range(size):
            cx, cy = x // cell, y // cell
            col = tile if (cx + cy) % 2 == 0 else base
            fx, fy = x % cell, y % cell
            edge = min(fx, fy, cell - 1 - fx, cell - 1 - fy)
            k = 1.0
            if edge < 2:
                col = line
                k = 1.25 if edge == 0 else 1.0
            elif edge == 2:
                k = 0.8
            n = 0.93 + rng.random() * 0.14
            # шероховатость + диагональные потёртости
            if (x * 3 + y * 5) % 37 == 0:
                n *= 1.15
            r = clamp(col[0] * k * n * 1.9, 0, 1)
            g = clamp(col[1] * k * n * 1.9, 0, 1)
            b = clamp(col[2] * k * n * 1.9, 0, 1)
            i = (y * size + x) * 4
            buf[i] = int(r * 255)
            buf[i + 1] = int(g * 255)
            buf[i + 2] = int(b * 255)
            buf[i + 3] = 255
    return size, size, bytes(buf)


def tex_windows(M, size=64):
    buf = bytearray(size * size * 4)
    rng = random.Random(5)
    gl = hexrgb(M['glow'])
    warm = (1.0, 0.82, 0.45)
    for y in range(size):
        for x in range(size):
            i = (y * size + x) * 4
            wx, wy = x % 8, y % 8
            lit = 0
            if 2 <= wx <= 5 and 2 <= wy <= 5:
                if rng.random() < 0.0:
                    lit = 1
            buf[i] = buf[i + 1] = buf[i + 2] = 22
            buf[i + 3] = 255
    # окна: решаем на уровне ячеек, чтобы окно было целым
    for cy in range(size // 8):
        for cx in range(size // 8):
            r = rng.random()
            if r < 0.28:
                c = gl if r < 0.1 else warm
                k = 0.55 + rng.random() * 0.45
                for y in range(2, 6):
                    for x in range(2, 6):
                        i = ((cy * 8 + y) * size + cx * 8 + x) * 4
                        buf[i] = int(c[0] * k * 255)
                        buf[i + 1] = int(c[1] * k * 255)
                        buf[i + 2] = int(c[2] * k * 255)
    return size, size, bytes(buf)


def tex_glow(size=64, power=2.2):
    buf = bytearray(size * size * 4)
    c = (size - 1) / 2.0
    for y in range(size):
        for x in range(size):
            d = math.hypot(x - c, y - c) / c
            a = clamp(1.0 - d, 0, 1) ** power
            i = (y * size + x) * 4
            buf[i] = buf[i + 1] = buf[i + 2] = 255
            buf[i + 3] = int(a * 255)
    return size, size, bytes(buf)


def tex_spark(size=64):
    """звезда для вспышки выстрела"""
    buf = bytearray(size * size * 4)
    c = (size - 1) / 2.0
    for y in range(size):
        for x in range(size):
            dx, dy = (x - c) / c, (y - c) / c
            d = math.hypot(dx, dy)
            ang = math.atan2(dy, dx)
            star = (abs(math.cos(ang * 3)) * 0.65 + 0.35)
            a = clamp(1.0 - d / star, 0, 1) ** 1.3
            a = max(a, clamp(1 - d * 2.2, 0, 1) ** 1.5)
            i = (y * size + x) * 4
            buf[i] = buf[i + 1] = buf[i + 2] = 255
            buf[i + 3] = int(clamp(a, 0, 1) * 255)
    return size, size, bytes(buf)


def tex_hole(size=32):
    buf = bytearray(size * size * 4)
    c = (size - 1) / 2.0
    for y in range(size):
        for x in range(size):
            d = math.hypot(x - c, y - c) / c
            a = 0.0
            if d < 0.28:
                a = 0.95
            elif d < 0.75:
                a = 0.5 * (1 - (d - 0.28) / 0.47)
            i = (y * size + x) * 4
            buf[i] = buf[i + 1] = buf[i + 2] = 10
            buf[i + 3] = int(a * 255)
    return size, size, bytes(buf)


def tex_vignette(size=64):
    buf = bytearray(size * size * 4)
    c = (size - 1) / 2.0
    for y in range(size):
        for x in range(size):
            d = math.hypot(x - c, y - c) / c
            a = smooth((d - 0.45) / 0.65)
            i = (y * size + x) * 4
            buf[i] = buf[i + 1] = buf[i + 2] = 255
            buf[i + 3] = int(a * 255)
    return size, size, bytes(buf)


# ====================================================================== карта
def build_map(M, obstacles, quality=2):
    """возвращает dict имя -> Geo. имена: floor, solid, city, sky, stars"""
    out = {}
    bg = hexrgb(M['bg'])
    glow = hexrgb(M['glow'])
    strip = [hexrgb(M['strip'][0]), hexrgb(M['strip'][1])]
    mats = [hexrgb(M['mats'][0]), hexrgb(M['mats'][1])]
    wallc = hexrgb(M['wall'])
    pilc = hexrgb(M['pil'])
    rng = random.Random(1234 + M['glow'])

    # ---- пол с запечённым светом и AO
    step = 1.0 if quality >= 1 else 2.0
    n = int(2 * ARENA / step)
    fl = Geo()
    pillars = [(-ARENA + 1.5, -ARENA + 1.5), (ARENA - 1.5, -ARENA + 1.5), (-ARENA + 1.5, ARENA - 1.5), (ARENA - 1.5, ARENA - 1.5)]
    for j in range(n + 1):
        z = -ARENA + j * step
        for i in range(n + 1):
            x = -ARENA + i * step
            ao = 1.0
            for o in obstacles:
                dx = max(abs(x - o[0]) - o[2] / 2, 0.0)
                dz = max(abs(z - o[1]) - o[3] / 2, 0.0)
                d = math.hypot(dx, dz)
                f = 0.28 + 0.72 * smooth(d / (1.4 + o[4] * 0.55))
                ao = min(ao, f)
            e = ARENA - max(abs(x), abs(z))
            ao *= 0.55 + 0.45 * smooth(e / 4.0)
            lit = 0.0
            for (px, pz) in pillars:
                d = math.hypot(x - px, z - pz)
                lit += 0.9 / (1.0 + (d / 7.0) ** 2)
            cen = 0.35 / (1.0 + (math.hypot(x, z) / 14.0) ** 2)
            c = (ao * (0.62 + cen + glow[0] * lit * 0.55),
                 ao * (0.66 + cen + glow[1] * lit * 0.55),
                 ao * (0.72 + cen + glow[2] * lit * 0.55))
            fl.vert((x, 0.0, z), (0, 1, 0), c, ((x + ARENA) / 4.0, (z + ARENA) / 4.0), 0.0, 0.55)
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            fl.idx.extend((a, a + n + 1, a + 1, a + 1, a + n + 1, a + n + 2))
    out['floor'] = fl

    # ---- стены, ящики, колонны
    so = Geo()
    L = ARENA * 2 + 2
    wall_defs = [(0, -ARENA - 0.5, L, 1, 'z', 1), (0, ARENA + 0.5, L, 1, 'z', -1),
                 (-ARENA - 0.5, 0, 1, L, 'x', 1), (ARENA + 0.5, 0, 1, L, 'x', -1)]
    for (x, z, sx, sz, ax, sgn) in wall_defs:
        so.box(x, 2.5, z, sx, 5.0, sz, wallc, ao=0.5, spec=0.15, uvs=0.22)
        so.box(x, 4.93, z, sx + 0.1, 0.14, sz + 0.1, glow, emis=1.0, spec=0.0)          # верхняя неоновая полоса
        so.box(x, 0.2, z, sx + 0.06, 0.4, sz + 0.06, mul(wallc, 0.55), spec=0.3, ao=0.8)  # плинтус
        # вертикальные неоновые планки на внутренней стороне
        for k in range(-5, 6):
            t = k * 5.4
            c = strip[(k + 5) % 2]
            if ax == 'z':
                so.box(t, 2.1, z + sgn * 0.52, 0.16, 3.4, 0.05, c, emis=1.0, spec=0.0)
            else:
                so.box(x + sgn * 0.52, 2.1, t, 0.05, 3.4, 0.16, c, emis=1.0, spec=0.0)
    for (px, pz) in pillars:
        so.box(px, 4.5, pz, 0.7, 9.0, 0.7, mul(wallc, 0.7), ao=0.6, spec=0.4, uvs=0.2)
        so.box(px, 4.5, pz, 0.46, 9.02, 0.46, pilc, emis=1.0, spec=0.0)
        so.box(px, 9.1, pz, 0.9, 0.2, 0.9, glow, emis=1.0, spec=0.0)
    for i, o in enumerate(obstacles):
        x, z, w, d, h = o
        c = mats[i % 2]
        so.box(x, h / 2, z, w, h, d, c, ao=0.55, spec=0.2, uvs=0.55, top=1.18)
        sc = strip[(i >> 1) % 2]
        so.box(x, h - 0.05, z, w + 0.08, 0.14, d + 0.08, sc, emis=1.0, spec=0.0)
        so.box(x, 0.06, z, w + 0.08, 0.1, d + 0.08, sc, emis=0.9, spec=0.0)
        if h >= 2.0:
            # угловые стойки
            for sx_ in (-1, 1):
                for sz_ in (-1, 1):
                    so.box(x + sx_ * (w / 2), h / 2, z + sz_ * (d / 2), 0.12, h + 0.02, 0.12, mul(c, 0.55), spec=0.5, ao=0.8)
    out['solid'] = so

    # ---- силуэт города
    ci = Geo()
    cityc = mix(mul(bg, 2.4), (0.05, 0.06, 0.08), 0.4)
    cnt = 46 if quality >= 1 else 22
    for k in range(cnt):
        a = 2 * math.pi * (k + rng.random() * 0.6) / cnt
        r = rng.uniform(80, 112)
        w, d = rng.uniform(7, 17), rng.uniform(7, 17)
        h = rng.uniform(14, 58)
        c = mul(cityc, rng.uniform(0.8, 1.5))
        ci.box(math.cos(a) * r, h / 2 - 1, math.sin(a) * r, w, h, d, c, rot=(0, -math.degrees(a), 0), ao=0.5,
               emis=0.85, spec=0.0, uvs=0.12, top=1.0)
        if h > 38:
            ci.box(math.cos(a) * r, h + 0.4, math.sin(a) * r, 0.6, 1.2, 0.6, (1, 0.15, 0.1), emis=1.0, spec=0.0)
    out['city'] = ci

    # ---- купол неба + звёзды + луна
    sk = Geo()
    R = 150.0
    rings, segs = 9, 28
    horizon = mix(mul(bg, 3.2), glow, 0.22)
    zenith = mul(bg, 0.55)
    for r_ in range(rings + 1):
        el = (math.pi / 2) * r_ / rings * 1.0 - 0.18
        t = clamp(math.sin(max(el, 0.0)), 0, 1)
        col = mix(horizon, zenith, t ** 0.55)
        for s_ in range(segs + 1):
            az = 2 * math.pi * s_ / segs
            p = (math.cos(el) * math.cos(az) * R, math.sin(el) * R, math.cos(el) * math.sin(az) * R)
            sk.vert(p, (0, -1, 0), col, (0.5, 0.5), 0.0, 1.0)
    for r_ in range(rings):
        for s_ in range(segs):
            a = r_ * (segs + 1) + s_
            sk.idx.extend((a, a + 1, a + segs + 1, a + 1, a + segs + 2, a + segs + 1))
    out['sky'] = sk

    st = Geo()
    nst = 160 if quality >= 1 else 60
    for _ in range(nst):
        az = rng.uniform(0, 2 * math.pi)
        el = rng.uniform(0.12, 1.45)
        p = (math.cos(el) * math.cos(az) * 140, math.sin(el) * 140, math.cos(el) * math.sin(az) * 140)
        nrm = (-p[0] / 140, -p[1] / 140, -p[2] / 140)
        up = (0, 1, 0)
        rx = (nrm[1] * up[2] - nrm[2] * up[1], nrm[2] * up[0] - nrm[0] * up[2], nrm[0] * up[1] - nrm[1] * up[0])
        l = math.sqrt(rx[0] ** 2 + rx[1] ** 2 + rx[2] ** 2) or 1
        rx = (rx[0] / l, rx[1] / l, rx[2] / l)
        ux = (nrm[1] * rx[2] - nrm[2] * rx[1], nrm[2] * rx[0] - nrm[0] * rx[2], nrm[0] * rx[1] - nrm[1] * rx[0])
        s = rng.uniform(0.5, 1.5) * (1 + 0.5 * (el < 0.4))
        a = rng.uniform(0.35, 1.0)
        c = mix((1, 1, 1), glow, rng.uniform(0, 0.5))
        pts = [(p[0] + (-rx[0] - ux[0]) * s, p[1] + (-rx[1] - ux[1]) * s, p[2] + (-rx[2] - ux[2]) * s),
               (p[0] + (rx[0] - ux[0]) * s, p[1] + (rx[1] - ux[1]) * s, p[2] + (rx[2] - ux[2]) * s),
               (p[0] + (rx[0] + ux[0]) * s, p[1] + (rx[1] + ux[1]) * s, p[2] + (rx[2] + ux[2]) * s),
               (p[0] + (-rx[0] + ux[0]) * s, p[1] + (-rx[1] + ux[1]) * s, p[2] + (-rx[2] + ux[2]) * s)]
        st.quad(pts, nrm, [c] * 4, [(0, 0), (1, 0), (1, 1), (0, 1)], 0.0, a)
    # луна / солнце
    sd = SUN_DIR
    p = (sd[0] * 138, sd[1] * 138, sd[2] * 138)
    nrm = (-sd[0], -sd[1], -sd[2])
    rx = (-sd[2], 0, sd[0])
    l = math.hypot(rx[0], rx[2]) or 1
    rx = (rx[0] / l, 0, rx[2] / l)
    ux = (nrm[1] * rx[2] - nrm[2] * rx[1], nrm[2] * rx[0] - nrm[0] * rx[2], nrm[0] * rx[1] - nrm[1] * rx[0])
    for sz_, al, cc in ((34, 0.32, glow), (13, 0.9, mix((1, 1, 1), glow, 0.25))):
        pts = [(p[0] + (-rx[0] - ux[0]) * sz_, p[1] + (-rx[1] - ux[1]) * sz_, p[2] + (-rx[2] - ux[2]) * sz_),
               (p[0] + (rx[0] - ux[0]) * sz_, p[1] + (rx[1] - ux[1]) * sz_, p[2] + (rx[2] - ux[2]) * sz_),
               (p[0] + (rx[0] + ux[0]) * sz_, p[1] + (rx[1] + ux[1]) * sz_, p[2] + (rx[2] + ux[2]) * sz_),
               (p[0] + (-rx[0] + ux[0]) * sz_, p[1] + (-rx[1] + ux[1]) * sz_, p[2] + (-rx[2] + ux[2]) * sz_)]
        st.quad(pts, nrm, [cc] * 4, [(0, 0), (1, 0), (1, 1), (0, 1)], 0.0, al)
    out['stars'] = st
    return out


SUN_DIR = (0.38, 0.72, 0.58)
_l = math.sqrt(sum(c * c for c in SUN_DIR))
SUN_DIR = tuple(c / _l for c in SUN_DIR)


# ====================================================================== персонажи
def build_humanoid(kind, body, dark, eye):
    """возвращает dict имя -> (Geo, pivot). Модель смотрит в +Z."""
    parts = {}
    metal = mix(dark, (0.7, 0.72, 0.78), 0.25)
    # торс
    g = Geo()
    g.box(0, 0, 0, 0.8, 0.9, 0.45, body, ao=0.7, spec=0.3)
    g.box(0, 0.1, 0.24, 0.62, 0.5, 0.1, metal, spec=0.75, ao=0.8)
    g.box(0, 0.1, 0.30, 0.2, 0.2, 0.03, eye, emis=1.0, spec=0.0)
    g.box(0, 0.0, -0.3, 0.5, 0.62, 0.22, dark, spec=0.4, ao=0.8)
    g.box(0, -0.48, 0, 0.84, 0.12, 0.5, mul(dark, 0.7), spec=0.2)
    for s in (-1, 1):
        g.box(s * 0.52, 0.4, 0, 0.3, 0.16, 0.4, mul(body, 0.8), spec=0.4, ao=0.8)
        if kind == 'brute':
            g.box(s * 0.58, 0.55, 0, 0.12, 0.28, 0.12, metal, rot=(0, 0, -s * 15), spec=0.7)
    parts['torso'] = (g, (0, 1.15, 0))
    # голова
    g = Geo()
    g.box(0, 0, 0, 0.44, 0.4, 0.42, dark, spec=0.5, ao=0.8)
    g.box(0, 0.02, 0.22, 0.36, 0.1, 0.05, eye, emis=1.0, spec=0.0)
    if kind == 'grunt':
        for s in (-1, 1):
            g.box(s * 0.16, 0.26, 0.0, 0.07, 0.2, 0.07, mul(body, 1.1), rot=(0, 0, -s * 18), spec=0.5)
    elif kind == 'gunner':
        g.box(0.14, 0.34, -0.06, 0.03, 0.3, 0.03, metal, spec=0.8)
        g.box(0.14, 0.51, -0.06, 0.07, 0.07, 0.07, eye, emis=1.0, spec=0.0)
        g.box(0, -0.12, 0.2, 0.26, 0.1, 0.05, mul(dark, 0.6), spec=0.4)
    elif kind == 'brute':
        for s in (-1, 1):
            g.box(s * 0.22, 0.26, 0.04, 0.09, 0.3, 0.09, metal, rot=(0, 0, -s * 28), spec=0.8)
        g.box(0, -0.14, 0.16, 0.36, 0.14, 0.14, mul(dark, 0.7), spec=0.4)
    else:  # bot
        g.box(0, 0.22, 0, 0.46, 0.08, 0.44, mul(body, 1.2), spec=0.6)
        g.box(0, 0.0, 0.0, 0.46, 0.06, 0.44, eye, emis=0.6, spec=0.0)
    parts['head'] = (g, (0, 1.84, 0))
    # ноги
    for name, s in (('legL', -1), ('legR', 1)):
        g = Geo()
        g.box(0, -0.2, 0, 0.26, 0.4, 0.3, dark, spec=0.3, ao=0.85)
        g.box(0, -0.55, 0, 0.22, 0.34, 0.26, mul(body, 0.85), spec=0.3, ao=0.85)
        g.box(0, -0.74, 0.06, 0.26, 0.12, 0.4, mul(dark, 0.7), spec=0.4)
        g.box(0, -0.38, 0.14, 0.18, 0.1, 0.1, metal, spec=0.7)
        parts[name] = (g, (s * 0.2, 0.72, 0))
    # руки
    for name, s in (('armL', -1), ('armR', 1)):
        g = Geo()
        g.box(0, -0.18, 0, 0.21, 0.4, 0.25, body, spec=0.3, ao=0.85)
        g.box(0, -0.5, 0, 0.19, 0.28, 0.23, dark, spec=0.35, ao=0.85)
        g.box(0, -0.68, 0, 0.17, 0.12, 0.2, mul(dark, 0.6), spec=0.2)
        parts[name] = (g, (s * 0.55, 1.5, 0))
    return parts


def build_world_gun(wi, cols):
    """оружие в руках бота/врага (упрощённо). Смотрит в +Z, начало в центре."""
    g = Geo()
    d, m, a = cols
    if wi == 'pist' or wi == 3:
        g.box(0, 0.03, 0.12, 0.07, 0.08, 0.3, m, spec=0.8)
        g.box(0, -0.06, 0.02, 0.06, 0.16, 0.08, d, rot=(-12, 0, 0), spec=0.3)
    elif wi == 1:
        g.box(0, 0, 0.1, 0.09, 0.1, 0.5, d, spec=0.4)
        g.cyl(0, 0.04, 0.55, 0.025, 0.55, 8, m, axis='z', spec=0.8)
        g.box(0, -0.02, -0.25, 0.08, 0.14, 0.3, (0.4, 0.24, 0.12), spec=0.3)
    elif wi == 4:
        g.box(0, 0, 0.0, 0.09, 0.11, 0.7, d, spec=0.4)
        g.cyl(0, 0.03, 0.7, 0.02, 0.8, 8, m, axis='z', spec=0.9)
        g.cyl(0, 0.13, 0.1, 0.035, 0.3, 8, d, axis='z', spec=0.7)
        g.box(0, 0.13, 0.26, 0.05, 0.05, 0.02, (0.3, 0.8, 1.0), emis=1.0)
    else:  # автомат
        g.box(0, 0, 0.1, 0.09, 0.11, 0.55, d, spec=0.5)
        g.cyl(0, 0.03, 0.6, 0.016, 0.5, 8, m, axis='z', spec=0.9)
        g.box(0, -0.02, 0.5, 0.08, 0.06, 0.28, (0.45, 0.26, 0.12), spec=0.3)
        g.box(0, -0.14, 0.12, 0.05, 0.2, 0.08, (0.5, 0.2, 0.08), rot=(-10, 0, 0))
        g.box(0, -0.02, -0.28, 0.06, 0.1, 0.3, (0.45, 0.26, 0.12), spec=0.3)
    return g
