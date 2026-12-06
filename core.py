# -*- coding: utf-8 -*-
"""Hunter Arena - игровое ядро (чистый Python, без Kivy).
Здесь вся логика: карты, физика, оружие, враги, волны, дуэль с ботом, магазин.
Рендер и звук читают состояние и очередь событий (Game.events)."""
import math
import random

ARENA = 30.0
GRAVITY = 22.0
JUMP_V = 7.6


def clamp(v, a, b):
    return a if v < a else b if v > b else v


def rnd(a, b):
    return a + random.random() * (b - a)


def ang_diff(a):
    while a > math.pi:
        a -= 2 * math.pi
    while a < -math.pi:
        a += 2 * math.pi
    return a


def hexrgb(n):
    return ((n >> 16) & 255) / 255.0, ((n >> 8) & 255) / 255.0, (n & 255) / 255.0


def hexstr(s):
    s = s.lstrip('#')
    return int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0


# ---------------------------------------------------------------- карты
MAPS = [
    dict(name='НУЛЬ', bg=0x0a1018, floor=['#111a24', '#1d3042', '#16232f'], wall=0x1b2733, glow=0x39d0ff,
         mats=[0x2a3644, 0x3b302a], strip=[0xff6a2b, 0x39d0ff], pil=0x39d0ff,
         defs=[[-8, -6, 4, 4, 2.5], [9, -9, 3, 6, 3], [-12, 8, 6, 3, 2.5], [10, 10, 4, 4, 2], [0, -14, 8, 2, 2.5],
               [0, 12, 2, 6, 3], [-21, -18, 3, 3, 4], [21, 18, 3, 3, 4], [-21, 20, 4, 4, 2.5], [21, -20, 4, 4, 2.5],
               [0, 0, 3, 3, 1.2], [-17, -2, 2, 2, 3], [17, 3, 2, 2, 3]]),
    dict(name='КОРИДОРЫ', bg=0x120a18, floor=['#1a1122', '#3a2250', '#21152c'], wall=0x2a1b36, glow=0xb06bff,
         mats=[0x3a2a4a, 0x4a2a3a], strip=[0xff4fa8, 0xb06bff], pil=0xff4fa8,
         defs=[[-13, -14, 14, 2, 3], [13, -14, 14, 2, 3], [-13, 14, 14, 2, 3], [13, 14, 14, 2, 3], [-14, 0, 2, 12, 3],
               [14, 0, 2, 12, 3], [0, -5, 2, 2, 3], [6, -3, 3, 3, 1.2], [-6, -4, 3, 3, 1.2], [-22, -6, 2, 8, 2.5],
               [22, 6, 2, 8, 2.5], [-20, 6, 3, 3, 1.2], [20, -6, 3, 3, 1.2], [0, 21, 6, 2, 2.5]]),
    dict(name='ЗИГГУРАТЫ', bg=0x0a140f, floor=['#0f1d14', '#1e4a2c', '#14281b'], wall=0x1b3322, glow=0x58e08a,
         mats=[0x2a4432, 0x3b4a2a], strip=[0xc8ff3a, 0x58e08a], pil=0x58e08a,
         defs=[[-18, -16, 9, 9, 0.6], [-18, -16, 6, 6, 1.2], [-18, -16, 3, 3, 1.8],
               [18, -16, 9, 9, 0.6], [18, -16, 6, 6, 1.2], [18, -16, 3, 3, 1.8],
               [-18, 16, 9, 9, 0.6], [-18, 16, 6, 6, 1.2], [-18, 16, 3, 3, 1.8],
               [18, 16, 9, 9, 0.6], [18, 16, 6, 6, 1.2], [18, 16, 3, 3, 1.8],
               [0, -9, 2, 2, 3.2], [9, 2, 2, 2, 3], [-12, -2, 2, 2, 3], [0, 17, 2, 2, 3]]),
    dict(name='ПУСТЫНЯ', bg=0x1a1208, floor=['#2a1f10', '#5a4220', '#3a2b16'], wall=0x4a3820, glow=0xffb347,
         mats=[0x6a5030, 0x7a4a2a], strip=[0xffd23f, 0xff8a3a], pil=0xffb347,
         defs=[[-10, -10, 5, 5, 2], [10, -4, 4, 7, 2.5], [-14, 12, 7, 4, 1.5], [14, 14, 5, 5, 3], [0, -20, 10, 3, 2],
               [-24, -2, 3, 10, 2.5], [24, 4, 3, 10, 2.5], [3, 9, 3, 3, 1.2], [-4, -3, 2, 2, 1.2], [20, -18, 4, 4, 3],
               [-20, 20, 5, 5, 2.5], [8, 24, 6, 2, 2], [-18, -22, 6, 3, 1.5]]),
    dict(name='ЛАБИРИНТ', bg=0x081214, floor=['#0e1a1a', '#1f4a48', '#142a2a'], wall=0x153030, glow=0x2affd0,
         mats=[0x25403f, 0x3a3a2a], strip=[0x2affd0, 0xffd23f], pil=0x2affd0,
         defs=[[-14, -10, 12, 2, 3], [14, 10, 12, 2, 3], [10, -14, 2, 10, 3], [-10, 14, 2, 10, 3], [0, 0, 2, 2, 3.2],
               [-22, 0, 2, 8, 2.5], [22, 0, 2, 8, 2.5], [0, -22, 8, 2, 2.5], [0, 22, 8, 2, 2.5], [6, 6, 3, 3, 1.2],
               [-6, -6, 3, 3, 1.2], [18, -22, 4, 4, 2], [-18, 22, 4, 4, 2], [20, 20, 3, 3, 1.2]]),
    dict(name='ВУЛКАН', bg=0x180806, floor=['#1f0e0b', '#5a1d14', '#2c130f'], wall=0x3a1712, glow=0xff4d2e,
         mats=[0x4a2018, 0x3a2a22], strip=[0xff4d2e, 0xffb347], pil=0xff4d2e,
         defs=[[0, 0, 5, 5, 3.4], [-12, -12, 4, 4, 2.5], [12, 12, 4, 4, 2.5], [-14, -3, 2, 7, 1.4], [14, 3, 2, 7, 1.4],
               [3, -12, 7, 2, 2], [-3, 13, 7, 2, 2], [-22, -8, 3, 3, 3], [22, 8, 3, 3, 3], [-8, -22, 3, 3, 2],
               [8, 22, 3, 3, 2], [20, -14, 2, 6, 2.5], [-20, 14, 2, 6, 2.5], [7, -5, 2, 2, 1.2], [-8, -6, 2, 2, 1.2],
               [8, 6, 2, 2, 1.2]]),
]

# ---------------------------------------------------------------- оружие
# 0 автомат, 1 дробовик, 2 нож, 3 дигл, 4 АВП
W = [
    dict(name='АВТОМАТ', mag=30, rate=0.1, dmg=24, pellets=1, spread=0.014, reload=1.5, recoil=0.012, kick=0.035),
    dict(name='ДРОБОВИК', mag=6, rate=0.85, dmg=14, pellets=8, spread=0.075, reload=2.1, recoil=0.05, kick=0.12),
    dict(name='НОЖ', mag=0, rate=0.42, dmg=55, pellets=1, spread=0, reload=0, recoil=0, kick=0, range=2.6),
    dict(name='ДИГЛ', mag=7, rate=0.28, dmg=56, pellets=1, spread=0.006, reload=2.2, recoil=0.035, kick=0.08),
    dict(name='АВП', mag=5, rate=1.4, dmg=115, pellets=1, spread=0.05, reload=3.0, recoil=0.045, kick=0.15),
]
RESV = [120, 30, 0, 35, 20]
PRICE = {3: 600, 1: 1500, 0: 3000, 4: 4000}
BEST = [4, 0, 1, 3, 2]
PRIM = [0, 1, 4]

ETYPES = {
    'grunt': dict(hp=60, speed=4.0, scale=1.0, color=0xc8452e, eye=0xffd23f, score=100, dmg=12, money=150),
    'gunner': dict(hp=45, speed=2.8, scale=1.0, color=0x5a3fc8, eye=0x39d0ff, score=150, dmg=10, money=200),
    'brute': dict(hp=240, speed=2.4, scale=1.55, color=0x7a2a3a, eye=0xff3030, score=400, dmg=28, money=500),
}

BOTP = {
    'pist': dict(b0=1, b1=2, w0=0.7, w1=1.2, gap=0.35, acc=0.45, accd=0.012, accmin=0.12, accmax=0.4, d=9, hd=18, range=34, snd=3),
    3: dict(b0=1, b1=2, w0=0.5, w1=0.9, gap=0.4, acc=0.55, accd=0.012, accmin=0.14, accmax=0.45, d=42, hd=80, range=38, snd=3),
    1: dict(b0=1, b1=1, w0=0.7, w1=1.1, gap=0.5, acc=0.85, accd=0.045, accmin=0.05, accmax=0.75, d=80, hd=80, range=14, snd=1, close=1),
    0: dict(b0=3, b1=6, w0=0.45, w1=0.9, gap=0.17, acc=0.6, accd=0.014, accmin=0.14, accmax=0.5, d=10, hd=22, range=40, snd=0),
    4: dict(b0=1, b1=1, w0=0.9, w1=1.6, gap=0.6, acc=0.55, accd=0.003, accmin=0.3, accmax=0.5, d=100, hd=100, range=60, snd=4),
}
BDM = [
    dict(turn=0.55, speed=0.82, wait=1.7, gap=1.5, acc=0.5, cap=0.5, hs=0.03, react=0.55, nocr=0),
    dict(turn=1, speed=1, wait=1, gap=1, acc=1, cap=0.75, hs=0.1, react=1, nocr=0),
    dict(turn=1.5, speed=1.12, wait=0.65, gap=0.8, acc=1.45, cap=0.88, hs=0.22, react=1.4, nocr=0),
    dict(turn=9, speed=1.3, wait=0.2, gap=0.55, acc=4, cap=1, hs=0.5, react=3, nocr=1),
]
BOT_NAMES = ['ЛЁГКИЙ', 'СРЕДНИЙ', 'СЛОЖНЫЙ', 'НЕВОЗМОЖНЫЙ']

DSP = [[-24, 24], [24, -24], [-24, -24], [24, 24], [0, 25], [0, -25], [-25, 0], [25, 0], [-10, 10], [10, -10]]


# ---------------------------------------------------------------- объекты
class Player(object):
    def __init__(self):
        self.reset()

    def reset(self):
        self.x = 0.0
        self.y = 0.0
        self.z = 0.0
        self.yaw = 0.0
        self.pitch = 0.0
        self.vy = 0.0
        self.hp = 100.0
        self.crouch = 0.0
        self.grounded = True
        self.moving = False
        self.sprint = False
        self.dead = False
        self.cool = 0.0
        self.reload = 0.0
        self.reload_max = 1.0
        self.swap = 0.0
        self.draw = 0.6
        self.draw_max = 0.6
        self.hurt = 0.0
        self.shake = 0.0
        self.kick = 0.0
        self.flash = 0.0
        self.slash = 0.0
        self.scope = 0
        self.bob = 0.0
        self.speed = 0.0
        self.prot = 0.0


class Enemy(object):
    _id = 0

    def __init__(self, kind, x, z):
        Enemy._id += 1
        self.id = Enemy._id
        self.kind = kind
        self.t = ETYPES[kind]
        self.x = x
        self.z = z
        self.y = 0.0
        self.hp = self.t['hp']
        self.max = self.t['hp']
        self.r = 0.5 * self.t['scale']
        self.walk = rnd(0, 6)
        self.flash = 0.0
        self.atk = 0.5
        self.strafe = 1 if random.random() < 0.5 else -1
        self.strafe_t = rnd(1, 3)
        self.yaw = 0.0
        self.moving = False
        self.dead = False
        self.dying = 0.0     # время после смерти (для анимации падения)
        self.dir = 1


class Bot(object):
    """Бот для дуэли 1 на 1."""

    def __init__(self):
        self.x = 0.0
        self.z = 0.0
        self.y = 0.0
        self.yaw = 0.0
        self.hp = 100.0
        self.crouch = 0.0
        self.dead = False
        self.dying = 0.0
        self.kills = 0
        self.money = 700
        self.own = [False, False, True, False, False]
        self.wp = 'pist'
        self.cool = 0.0
        self.delay = 1.0
        self.burst = 0
        self.str_t = 0.0
        self.str = 1
        self.cwant = 0
        self.chk = 0.0
        self.lx = None
        self.lz = 0.0
        self.detour = 0.0
        self.dsg = 1
        self.prot = 0.0
        self.walk = 0.0
        self.moving = False
        self.flash = 0.0


class Pickup(object):
    def __init__(self, kind, x, z):
        self.kind = kind
        self.x = x
        self.z = z
        self.life = 22.0
        self.t = rnd(0, 6)


class Projectile(object):
    def __init__(self, x, y, z, vx, vy, vz, dmg):
        self.x, self.y, self.z = x, y, z
        self.vx, self.vy, self.vz = vx, vy, vz
        self.life = 4.0
        self.dmg = dmg


# ---------------------------------------------------------------- игра
class Game(object):
    def __init__(self):
        self.P = Player()
        self.obstacles = []      # [x, z, w, d, h]
        self.map_idx = 0
        self.mode = 'menu'       # menu | wave | duel
        self.state = 'menu'      # menu | play | pause | over
        self.enemies = []
        self.projectiles = []
        self.pickups = []
        self.bot = None
        self.events = []
        self.time = 0.0
        self.score = 0
        self.kills = 0
        self.my_kills = 0
        self.money = 0
        self.wave = dict(n=0, queue=[], spawn_t=0.0, state='break', break_t=1.5)
        self.duel = dict(wins=9, round=1, rt=0.0, over=False, pk_t=6.0, buy_t=0.0, winner=None)
        self.difficulty = 1
        self.own = [True, True, True, True, True]
        self.ammo = [30, 6, 0, 7, 5]
        self.res = [120, 30, 0, 35, 20]
        self.cur = 0
        self.last_prim = 0
        self.best_score = 0
        self.spawn_pts = []
        s = ARENA - 2.5
        for a in (-s, 0, s):
            for b in (-s, s):
                self.spawn_pts.append((a, b))
                self.spawn_pts.append((b, a))
        self.set_map(0)
        # ввод
        self.in_mx = 0.0
        self.in_my = 0.0
        self.in_fire = False
        self.in_crouch = False
        self.in_sprint = False
        self.hit_t = 0.0
        self.hit_head = False

    # ------------------------------------------------------------ события
    def ev(self, *a):
        self.events.append(a)

    def pop_events(self):
        e = self.events
        self.events = []
        return e

    # ------------------------------------------------------------ карта
    def set_map(self, i):
        self.map_idx = i % len(MAPS)
        self.obstacles = [list(d) for d in MAPS[self.map_idx]['defs']]

    def spot_safe(self, x, z, m):
        if abs(x) > ARENA - 2 or abs(z) > ARENA - 2:
            return False
        for o in self.obstacles:
            if abs(x - o[0]) < o[2] / 2 + m and abs(z - o[1]) < o[3] / 2 + m:
                return False
        return True

    def collide(self, p, r, y=None):
        L = ARENA - r
        p.x = clamp(p.x, -L, L)
        p.z = clamp(p.z, -L, L)
        for o in self.obstacles:
            hx, hz = o[2] / 2, o[3] / 2
            if y is not None and y >= o[4] - 0.1:
                continue
            cx = clamp(p.x, o[0] - hx, o[0] + hx)
            cz = clamp(p.z, o[1] - hz, o[1] + hz)
            dx, dz = p.x - cx, p.z - cz
            d2 = dx * dx + dz * dz
            if d2 < r * r:
                if d2 > 1e-8:
                    d = math.sqrt(d2)
                    push = r - d
                    p.x += dx / d * push
                    p.z += dz / d * push
                else:
                    px = hx + r - abs(p.x - o[0])
                    pz = hz + r - abs(p.z - o[1])
                    if px < pz:
                        p.x += (1 if p.x >= o[0] else -1) * px
                    else:
                        p.z += (1 if p.z >= o[1] else -1) * pz

    def seg_blocked(self, x0, z0, x1, z1):
        dx, dz = x1 - x0, z1 - z0
        for o in self.obstacles:
            if o[4] < 1.6:
                continue
            hx, hz = o[2] / 2, o[3] / 2
            t0, t1, ok = 0.0, 1.0, True
            for (p0, d, mn, mx) in ((x0, dx, o[0] - hx, o[0] + hx), (z0, dz, o[1] - hz, o[1] + hz)):
                if abs(d) < 1e-9:
                    if p0 < mn or p0 > mx:
                        ok = False
                        break
                else:
                    a, b = (mn - p0) / d, (mx - p0) / d
                    if a > b:
                        a, b = b, a
                    t0 = max(t0, a)
                    t1 = min(t1, b)
                    if t0 > t1:
                        ok = False
                        break
            if ok:
                return True
        return False

    # ------------------------------------------------------------ лучи
    @staticmethod
    def ray_box(ox, oy, oz, dx, dy, dz, mn, mx):
        """возвращает (t, ось, знак нормали) или None"""
        t0, t1 = 0.0, 1e9
        axis, sign = -1, 0
        o = (ox, oy, oz)
        d = (dx, dy, dz)
        for k in range(3):
            if abs(d[k]) < 1e-9:
                if o[k] < mn[k] or o[k] > mx[k]:
                    return None
            else:
                a = (mn[k] - o[k]) / d[k]
                b = (mx[k] - o[k]) / d[k]
                s = -1
                if a > b:
                    a, b = b, a
                    s = 1
                if a > t0:
                    t0 = a
                    axis = k
                    sign = s
                if b < t1:
                    t1 = b
                if t0 > t1:
                    return None
        return (t0, axis, sign)

    def ray_world(self, o, d, maxd):
        """ближайшее попадание в мир: (t, нормаль(xyz)) """
        best = maxd
        nrm = None
        ox, oy, oz = o
        dx, dy, dz = d
        # пол
        if dy < -1e-6 and oy > 0:
            t = -oy / dy
            if t < best:
                best, nrm = t, (0, 1, 0)
        # стены арены
        for k, lim in ((0, ARENA), (2, ARENA)):
            dd = d[k]
            if abs(dd) > 1e-9:
                for s in (-1, 1):
                    t = (s * lim - o[k]) / dd
                    if 0 < t < best:
                        py = oy + dy * t
                        if 0 <= py <= 5:
                            n = [0, 0, 0]
                            n[k] = -s
                            best, nrm = t, tuple(n)
        for ob in self.obstacles:
            hx, hz = ob[2] / 2, ob[3] / 2
            r = self.ray_box(ox, oy, oz, dx, dy, dz, (ob[0] - hx, 0, ob[1] - hz), (ob[0] + hx, ob[4], ob[1] + hz))
            if r and r[0] < best and r[0] > 0:
                n = [0, 0, 0]
                if r[1] >= 0:
                    n[r[1]] = r[2]
                best, nrm = r[0], tuple(n)
        return best, nrm

    # ------------------------------------------------------------ старт
    def reset_common(self):
        P = self.P
        P.reset()
        Enemy._id = 0
        self.enemies = []
        self.projectiles = []
        self.pickups = []
        self.bot = None
        self.events = []
        self.score = 0
        self.kills = 0
        self.my_kills = 0
        self.time = 0.0
        self.wave = dict(n=0, queue=[], spawn_t=0.0, state='break', break_t=1.5)
        self.duel = dict(wins=9, round=1, rt=0.0, over=False, pk_t=6.0, buy_t=0.0, winner=None)

    def fill_ammo(self):
        for i in range(5):
            if i == 2:
                continue
            if self.own[i]:
                self.ammo[i] = W[i]['mag']
                self.res[i] = RESV[i]
            else:
                self.ammo[i] = 0
                self.res[i] = 0

    def start_wave_mode(self, map_idx):
        self.reset_common()
        self.set_map(map_idx)
        self.mode = 'wave'
        self.state = 'play'
        self.own = [True, True, True, True, True]
        self.money = 0
        self.fill_ammo()
        self.cur = 0
        self.last_prim = 0
        P = self.P
        P.x, P.z, P.yaw = 0.0, 8.0, 0.0
        P.draw = P.draw_max = 0.6

    def start_duel(self, map_idx, difficulty):
        self.reset_common()
        self.set_map(map_idx)
        self.mode = 'duel'
        self.state = 'play'
        self.difficulty = difficulty
        self.own = [False, False, True, False, False]
        self.money = 700
        self.fill_ammo()
        self.cur = 2
        self.bot = Bot()
        self.bot.delay = 1.2
        self.bot_buy()
        self.duel['buy_t'] = 7.0
        s0 = self.duel_spawn(0, 0)
        P = self.P
        P.x, P.z, P.yaw = s0
        q = self.duel_spawn(s0[0], s0[1])
        self.bot.x, self.bot.z = q[0], q[1]
        self.bot.yaw = q[2]
        self.ev('banner', 'ДУЭЛЬ С БОТОМ', 'ДО 9 ПОБЕД · ПОКУПКА 7 С', 'info')

    def duel_spawn(self, ax, az):
        c = [q for q in DSP if self.spot_safe(q[0], q[1], 1)]
        if not c:
            c = [[-4, 4], [4, -4]]
        c.sort(key=lambda q: -math.hypot(q[0] - ax, q[1] - az))
        q = random.choice(c[:2])
        return (q[0], q[1], math.atan2(q[0], q[1]))

    # ------------------------------------------------------------ оружие
    def prim_owned(self):
        for i in PRIM:
            if self.own[i]:
                return i
        return -1

    def equip(self, w):
        if self.cur == w or not self.own[w]:
            return
        self.cur = w
        if w in PRIM:
            self.last_prim = w
        P = self.P
        P.reload = 0
        P.scope = 0
        P.swap = 0
        P.draw = P.draw_max = 0.5
        self.ev('equip', w)

    def equip_best(self):
        for w in BEST:
            if self.own[w]:
                self.equip(w)
                return

    def slot_weapon(self, i):
        """слоты: 0 - основное, 1 - дигл, 2 - нож"""
        if i == 1:
            return 3 if self.own[3] else -1
        if i == 2:
            return 2
        owned = [k for k in PRIM if self.own[k]]
        if not owned:
            return -1
        if self.cur in owned:
            return owned[(owned.index(self.cur) + 1) % len(owned)]
        return self.last_prim if self.own[self.last_prim] else owned[0]

    def press_slot(self, i):
        w = self.slot_weapon(i)
        if w >= 0:
            self.equip(w)

    def start_reload(self):
        P = self.P
        w = W[self.cur]
        if P.dead or P.reload > 0 or P.swap > 0 or self.res[self.cur] <= 0 or self.ammo[self.cur] >= w['mag'] or self.cur == 2:
            return
        P.scope = 0
        P.reload = P.reload_max = w['reload']
        self.ev('reload', self.cur)

    def toggle_scope(self):
        P = self.P
        if self.cur != 4 or P.dead or P.reload > 0 or P.swap > 0 or self.state != 'play':
            return
        P.scope = (P.scope + 1) % 3
        self.ev('scope', P.scope)

    def can_shop(self):
        return self.mode == 'duel' and self.duel['buy_t'] > 0 and not self.duel['over'] and not self.P.dead

    def buy(self, w):
        if not self.can_shop() or w not in PRICE or self.own[w]:
            return False
        pr = PRICE[w]
        old = -1 if w == 3 else self.prim_owned()
        rf = PRICE.get(old, 0) if old >= 0 else 0
        if self.money + rf < pr:
            self.ev('toast', 'Не хватает денег: нужно $%d' % pr)
            self.ev('deny')
            return False
        self.money += rf - pr
        if old >= 0:
            self.own[old] = False
            self.ammo[old] = 0
            self.res[old] = 0
        self.own[w] = True
        self.ammo[w] = W[w]['mag']
        self.res[w] = RESV[w]
        self.equip(w)
        self.ev('buy', w)
        self.ev('toast', 'Куплено: %s · осталось $%d' % (W[w]['name'], self.money))
        return True

    def bot_buy(self):
        b = self.bot
        m = int(b.money)
        pick = -1
        has = any(b.own[i] for i in range(5) if i != 2)
        if not has:
            if m >= 4000 and random.random() < 0.6:
                pick = 4
            elif m >= 3000:
                pick = 0 if random.random() < 0.65 else 1
            elif m >= 1500:
                pick = 1
            elif m >= 600:
                pick = 3
            if pick >= 0:
                b.money = m - PRICE[pick]
                b.own[pick] = True
        b.wp = 'pist'
        for w in BEST:
            if w != 2 and b.own[w]:
                b.wp = w
                break

    # ------------------------------------------------------------ стрельба
    def muzzle_pos(self):
        P = self.P
        sy, cy = math.sin(P.yaw), math.cos(P.yaw)
        sp, cp = math.sin(P.pitch), math.cos(P.pitch)
        fx, fy, fz = -sy * cp, sp, -cy * cp
        rx, rz = cy, -sy
        h = 1.65 - 0.6 * P.crouch + P.y
        return (P.x + fx * 0.9 + rx * 0.22, h + fy * 0.9 - 0.16, P.z + fz * 0.9 + rz * 0.22)

    def eye(self):
        P = self.P
        return (P.x, 1.65 - 0.6 * P.crouch + P.y, P.z)

    def shoot(self):
        P = self.P
        w = W[self.cur]
        cur = self.cur
        if P.dead or P.cool > 0 or P.reload > 0 or P.swap > 0 or not self.own[cur]:
            return
        if self.mode == 'duel' and self.duel['buy_t'] > 0:
            return
        if self.state != 'play':
            return
        kn = (cur == 2)
        if not kn and self.ammo[cur] <= 0:
            self.start_reload()
            if P.reload <= 0:
                P.cool = 0.3
                self.ev('dry')
            return
        if not kn:
            self.ammo[cur] -= 1
        P.cool = w['rate']
        P.kick = w['kick']
        if kn:
            P.slash = 0.28
            self.ev('knife')
        else:
            P.flash = 0.05
            P.pitch += w['recoil'] * rnd(0.6, 1.2)
            P.yaw += rnd(-1, 1) * w['recoil'] * 0.4
            self.ev('fire', cur)
        sy, cy = math.sin(P.yaw), math.cos(P.yaw)
        sp, cp = math.sin(P.pitch), math.cos(P.pitch)
        f = (-sy * cp, sp, -cy * cp)
        r = (cy, 0.0, -sy)
        u = (sy * sp, cp, cy * sp)
        sp0 = w['spread']
        if cur == 4:
            sp0 = (0.02 if (P.moving or not P.grounded) else 0.0004) if P.scope else 0.07
        o = self.eye()
        muz = self.muzzle_pos()
        out_ends = []
        any_hit = False
        any_head = False
        for _ in range(w['pellets']):
            a, b = rnd(-1, 1) * sp0, rnd(-1, 1) * sp0
            d = (f[0] + r[0] * a + u[0] * b, f[1] + r[1] * a + u[1] * b, f[2] + r[2] * a + u[2] * b)
            l = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
            d = (d[0] / l, d[1] / l, d[2] / l)
            hit, head, end = self.cast(o, d, w.get('range', 80), cur, w['dmg'])
            any_hit = any_hit or hit
            any_head = any_head or head
            out_ends.append(end)
            if cur != 2:
                self.ev('tracer', muz, end)
        if any_hit:
            self.hit_t = 0.13
            self.hit_head = any_head
            self.ev('hitmark', any_head)
        if cur == 4:
            P.scope = 0
        if self.ammo[cur] <= 0 and self.res[cur] > 0 and cur != 2:
            P.cool = max(P.cool, 0.12)
            self._auto_reload = True

    def cast(self, o, d, maxd, wi, dmg):
        """один луч игрока. возвращает (попал, голова, точка)"""
        tw, nrm = self.ray_world(o, d, maxd)
        best_t = tw
        target = None
        head = False
        for e in self.enemies:
            if e.dead:
                continue
            s = e.t['scale']
            hit = self.ray_box(o[0], o[1], o[2], d[0], d[1], d[2],
                               (e.x - 0.22 * s, 1.6 * s, e.z - 0.22 * s), (e.x + 0.22 * s, 2.06 * s, e.z + 0.22 * s))
            if hit and hit[0] < best_t:
                best_t, target, head = hit[0], e, True
            hit = self.ray_box(o[0], o[1], o[2], d[0], d[1], d[2],
                               (e.x - 0.5 * s, 0.0, e.z - 0.5 * s), (e.x + 0.5 * s, 1.6 * s, e.z + 0.5 * s))
            if hit and hit[0] < best_t:
                best_t, target, head = hit[0], e, False
        bot = self.bot
        if bot and not bot.dead and self.duel['rt'] <= 0 and not self.duel['over']:
            h = 1.95 - 0.5 * bot.crouch
            hit = self.ray_box(o[0], o[1], o[2], d[0], d[1], d[2],
                               (bot.x - 0.24, h - 0.34, bot.z - 0.24), (bot.x + 0.24, h, bot.z + 0.24))
            hh = True
            if not hit:
                hit = self.ray_box(o[0], o[1], o[2], d[0], d[1], d[2],
                                   (bot.x - 0.42, 0.0, bot.z - 0.42), (bot.x + 0.42, h - 0.34, bot.z + 0.42))
                hh = False
            if hit and hit[0] < best_t:
                best_t = hit[0]
                end = (o[0] + d[0] * best_t, o[1] + d[1] * best_t, o[2] + d[2] * best_t)
                self.ev('blood', end, hh)
                self.duel_hit_bot(dmg * (1.8 if hh else 1.0))
                return True, hh, end
        end = (o[0] + d[0] * best_t, o[1] + d[1] * best_t, o[2] + d[2] * best_t)
        if target is not None:
            self.ev('blood', end, head)
            self.damage_enemy(target, dmg * (2.2 if head else 1.0), head)
            return True, head, end
        if nrm is not None and best_t < maxd - 1e-3:
            self.ev('impact', end, nrm, wi)
        return False, False, end

    # ------------------------------------------------------------ враги
    def damage_enemy(self, e, dmg, head):
        if e.dead:
            return
        e.hp -= dmg
        e.flash = 0.1
        if e.hp <= 0:
            self.kill_enemy(e, head)

    def kill_enemy(self, e, head):
        e.dead = True
        e.dying = 0.001
        self.score += e.t['score'] + (50 if head else 0)
        self.kills += 1
        self.my_kills += 1
        self.money += e.t['money']
        self.ev('enemy_die', e, head)
        r = random.random()
        if r < 0.2:
            self.pickups.append(Pickup('hp', e.x, e.z))
        elif r < 0.5:
            self.pickups.append(Pickup('ammo', e.x, e.z))

    def player_count(self):
        return 1

    def start_wave(self, n):
        w = self.wave
        w['n'] = n
        w['state'] = 'active'
        w['queue'] = []
        count = int(round(5 + (n - 1) * 3))
        for _ in range(count):
            r = random.random()
            ty = 'grunt'
            if n >= 3 and r < 0.12 + 0.01 * n:
                ty = 'brute'
            elif n >= 2 and r < 0.4:
                ty = 'gunner'
            w['queue'].append(ty)
        w['spawn_t'] = 0.8
        self.ev('banner', 'ВОЛНА %d' % n, 'ВРАГОВ: %d' % count, 'info')

    def spawn_one(self):
        P = self.P
        c = [s for s in self.spawn_pts if math.hypot(s[0] - P.x, s[1] - P.z) > 16]
        if not c:
            c = self.spawn_pts
        s = random.choice(c)
        kind = self.wave['queue'].pop(0)
        e = Enemy(kind, s[0] + rnd(-1, 1), s[1] + rnd(-1, 1))
        self.enemies.append(e)
        self.ev('enemy_spawn', e)

    # ------------------------------------------------------------ урон игроку
    def hurt(self, dmg):
        P = self.P
        if P.dead or self.state != 'play':
            return
        P.hp -= dmg
        P.hurt = 1.0
        P.shake = 0.16
        self.ev('hurt')
        if P.hp <= 0:
            P.hp = 0
            if self.mode == 'wave':
                self.game_over()
            else:
                P.dead = True
                P.reload = 0
                self.duel_kill(killer='bot')

    def game_over(self):
        self.P.dead = True
        self.state = 'over'
        self.best_score = max(self.best_score, self.score)
        self.ev('over', dict(mode='wave', score=self.score, wave=self.wave['n'], kills=self.kills,
                             best=self.best_score))

    # ------------------------------------------------------------ дуэль
    def duel_hit_bot(self, dmg):
        d = self.duel
        b = self.bot
        if d['over'] or d['rt'] > 0 or d['buy_t'] > 0 or b.dead:
            return
        if b.prot > self.time:
            return
        b.hp -= dmg
        b.flash = 0.1
        if b.hp <= 0:
            b.hp = 0
            b.dead = True
            b.dying = 0.001
            self.ev('bot_die')
            self.duel_kill(killer='me')

    def duel_kill(self, killer):
        d = self.duel
        b = self.bot
        if killer == 'me':
            self.my_kills += 1
            self.money += 1600
            b.money += 1000
        else:
            b.kills += 1
            b.money += 1600
            self.money += 1000
        a, c = self.my_kills, b.kills
        if a >= d['wins'] or c >= d['wins']:
            d['over'] = True
            d['winner'] = 'me' if a > c else 'bot'
            self.state = 'over'
            self.ev('over', dict(mode='duel', win=(a > c), me=a, bot=c))
        else:
            d['rt'] = 3.5
            win = killer == 'me'
            self.ev('banner', 'ПОБЕДА' if win else 'ПОРАЖЕНИЕ',
                    ('ВЫ ВЫИГРАЛИ РАУНД' if win else 'ВЫ ПРОИГРАЛИ РАУНД') + ' · +$%d' % (1600 if win else 1000),
                    'win' if win else 'lose')

    def new_round(self):
        d = self.duel
        P = self.P
        b = self.bot
        d['round'] += 1
        d['rt'] = 0
        d['buy_t'] = 7.0
        if P.dead:
            self.own = [False, False, True, False, False]
        s0 = self.duel_spawn(0, 0)
        P.dead = False
        P.hp = 100
        P.x, P.z, P.yaw = s0
        P.pitch = 0
        P.y = 0
        P.vy = 0
        P.reload = 0
        P.prot = self.time + 1.2
        P.scope = 0
        P.draw = P.draw_max = 0.6
        self.fill_ammo()
        self.cur = 2
        self.equip_best()
        q = self.duel_spawn(s0[0], s0[1])
        if b.dead:
            b.own = [False, False, True, False, False]
        b.dead = False
        b.dying = 0
        b.hp = 100
        b.x, b.z, b.yaw = q
        b.prot = self.time + 1.2
        b.delay = 0.9
        b.burst = 0
        self.bot_buy()
        self.projectiles = []
        self.ev('new_round')
        self.ev('banner', 'РАУНД %d' % d['round'], 'СЧЁТ %d : %d · ПОКУПКА 7 С' % (self.my_kills, b.kills), 'info')

    # ------------------------------------------------------------ бот
    def bot_tick(self, dt):
        b = self.bot
        d = self.duel
        P = self.P
        if b.dead:
            if b.dying > 0:
                b.dying += dt
            return
        if d['rt'] > 0 or d['over'] or P.dead or d['buy_t'] > 0:
            b.moving = False
            return
        bp = BOTP[b.wp]
        dm = BDM[self.difficulty]
        b.cool = max(0, b.cool - dt)
        b.delay = max(0, b.delay - dt * dm['react'])
        dx, dz = P.x - b.x, P.z - b.z
        dist = math.hypot(dx, dz) or 1e-6
        nx, nz = dx / dist, dz / dist
        los = not self.seg_blocked(b.x, b.z, P.x, P.z)
        aim = math.atan2(-nx, -nz)
        df = ang_diff(aim - b.yaw)
        turn = (5 if los else 3.5) * dm['turn'] * dt
        b.yaw += clamp(df, -turn, turn)
        b.str_t -= dt
        if b.str_t <= 0:
            b.str_t = rnd(0.7, 2)
            b.str = 1 if random.random() < 0.5 else -1
            b.cwant = 1 if random.random() < 0.3 else 0
        b.crouch += ((1 if (b.cwant and los and dist > 6) else 0) - b.crouch) * min(1, dt * 10)
        mx = mz = 0.0
        hpk = None
        bd = 1e9
        if b.hp < 50:
            for pk in self.pickups:
                if pk.kind != 'hp':
                    continue
                d2 = math.hypot(pk.x - b.x, pk.z - b.z)
                if d2 < bd:
                    bd, hpk = d2, pk
        if b.delay > 0:
            mx = mz = 0
        elif hpk and bd < 32:
            hx, hz = hpk.x - b.x, hpk.z - b.z
            hl = math.hypot(hx, hz) or 1
            mx, mz = hx / hl, hz / hl
        elif not los or dist > 15:
            mx, mz = nx - nz * b.str * 0.25, nz + nx * b.str * 0.25
        elif bp.get('close') and dist > 4:
            mx, mz = nx - nz * b.str * 0.3, nz + nx * b.str * 0.3
        elif dist < 7:
            mx, mz = -nx * 0.6 - nz * b.str * 0.6, -nz * 0.6 + nx * b.str * 0.6
        else:
            mx, mz = -nz * b.str, nx * b.str
        b.chk -= dt
        if b.chk <= 0:
            b.chk = 0.6
            if b.lx is not None and (mx or mz) and math.hypot(b.x - b.lx, b.z - b.lz) < 0.6:
                b.detour = 1.1
                b.dsg = 1 if random.random() < 0.5 else -1
            b.lx, b.lz = b.x, b.z
        if b.detour > 0:
            b.detour -= dt
            mx, mz = -nz * b.dsg + nx * 0.2, nx * b.dsg + nz * 0.2
        ml = math.hypot(mx, mz)
        if ml > 1:
            mx /= ml
            mz /= ml
        b.moving = ml > 0.05
        sp = 4.4 * dm['speed'] * (1 - 0.45 * b.crouch)
        b.x += mx * sp * dt
        b.z += mz * sp * dt
        b.walk += dt * sp * 1.6 * (1 if b.moving else 0)
        self.collide(b, 0.4)
        b.y = 0
        if b.flash > 0:
            b.flash -= dt
        if b.delay <= 0 and los and dist < bp['range'] and abs(df) < 0.18 and b.cool <= 0:
            if not b.burst > 0:
                b.burst = int(rnd(bp['b0'], bp['b1'] + 1))
                b.cool = rnd(bp['w0'], bp['w1']) * dm['wait']
            else:
                b.burst -= 1
                b.cool = bp['gap'] * dm['gap']
                mzl = (b.x - math.sin(b.yaw) * 0.7, 1.35 - 0.5 * b.crouch, b.z - math.cos(b.yaw) * 0.7)
                pc = clamp(clamp(bp['acc'] - dist * bp['accd'], bp['accmin'], bp['accmax']) * dm['acc'], 0, dm['cap'])
                if P.crouch > 0.5 and not dm['nocr']:
                    pc *= 0.8
                if random.random() < pc:
                    end = (P.x, P.y + 1.2 - 0.5 * P.crouch, P.z)
                    dmg = (bp['hd'] if random.random() < dm['hs'] else bp['d'])
                    if bp.get('close'):
                        dmg *= clamp(1.15 - dist / 12, 0.2, 1)
                    if P.prot <= self.time:
                        self.hurt(dmg)
                else:
                    end = (P.x + rnd(-1.2, 1.2), P.y + rnd(0.2, 1.8), P.z + rnd(-1.2, 1.2))
                self.ev('tracer', mzl, end)
                self.ev('bot_shot', bp['snd'], b.x, b.z)

    # ------------------------------------------------------------ обновление
    def look(self, dyaw, dpitch):
        P = self.P
        if P.dead or self.state != 'play':
            return
        k = 1.0
        if P.scope == 1:
            k = 0.42
        elif P.scope == 2:
            k = 0.16
        P.yaw -= dyaw * k
        P.pitch = clamp(P.pitch - dpitch * k, -1.45, 1.45)

    def jump(self):
        P = self.P
        if P.grounded and self.state == 'play' and not P.dead and not (self.mode == 'duel' and self.duel['buy_t'] > 0):
            P.vy = JUMP_V
            P.grounded = False
            self.ev('jump')

    def update(self, dt):
        dt = min(dt, 0.05)
        if self.state != 'play':
            return
        self.time += dt
        P = self.P
        self._auto_reload = False
        self.update_player(dt)
        if self.mode == 'wave':
            self.update_wave(dt)
        elif self.mode == 'duel':
            self.update_duel(dt)
        self.update_enemies(dt)
        self.update_projectiles(dt)
        self.update_pickups(dt)
        if self._auto_reload:
            self.start_reload()

    def update_player(self, dt):
        P = self.P
        ix, iy = self.in_mx, self.in_my
        if P.dead or (self.mode == 'duel' and self.duel['buy_t'] > 0):
            ix = iy = 0.0
        il = math.hypot(ix, iy)
        if il > 1:
            ix /= il
            iy /= il
            il = 1.0
        P.moving = il > 0.15
        want_c = 1 if (not P.dead and self.in_crouch) else 0
        P.crouch += (want_c - P.crouch) * min(1, dt * 12)
        sy, cy = math.sin(P.yaw), math.cos(P.yaw)
        sprint = self.in_sprint and want_c == 0
        sp = (9.0 if sprint else 6.2) * (1.12 if self.cur == 2 else 1.0) * (1 - 0.45 * P.crouch)
        if P.scope:
            sp *= 0.6
        P.sprint = sprint and P.moving
        ox, oz = P.x, P.z
        P.x += (-sy * iy + cy * ix) * sp * dt
        P.z += (-cy * iy - sy * ix) * sp * dt
        self.collide(P, 0.4, P.y)
        P.speed = math.hypot(P.x - ox, P.z - oz) / max(dt, 1e-4)
        gnd = 0.0
        for o in self.obstacles:
            if abs(P.x - o[0]) < o[2] / 2 + 0.2 and abs(P.z - o[1]) < o[3] / 2 + 0.2 and o[4] <= P.y + 0.15 and o[4] > gnd:
                gnd = o[4]
        P.vy -= GRAVITY * dt
        P.y += P.vy * dt
        if P.y <= gnd:
            if not P.grounded and P.vy < -6:
                self.ev('land')
            P.y = gnd
            P.vy = 0
            P.grounded = True
        else:
            P.grounded = False
        P.bob += dt * il * 10
        P.cool = max(0, P.cool - dt)
        P.swap = max(0, P.swap - dt)
        P.hurt = max(0, P.hurt - dt * 2.2)
        P.shake = max(0, P.shake - dt)
        P.kick = max(0, P.kick - dt * 0.9)
        P.flash = max(0, P.flash - dt)
        P.slash = max(0, P.slash - dt)
        P.draw = max(0, P.draw - dt)
        if P.reload > 0:
            P.reload -= dt
            if P.reload <= 0:
                w = W[self.cur]
                take = min(w['mag'] - self.ammo[self.cur], self.res[self.cur])
                self.ammo[self.cur] += take
                self.res[self.cur] -= take
                self.ev('reload_done')
        if self.hit_t > 0:
            self.hit_t -= dt
        if P.dead or self.cur != 4 or P.reload > 0 or P.swap > 0:
            P.scope = 0
        if self.in_fire and not P.dead:
            self.shoot()

    def update_wave(self, dt):
        w = self.wave
        P = self.P
        if w['state'] == 'break':
            w['break_t'] -= dt
            if w['break_t'] <= 0:
                self.start_wave(w['n'] + 1)
            return
        live = [e for e in self.enemies if not e.dead]
        if w['queue'] and len(live) < 8 + w['n']:
            w['spawn_t'] -= dt
            if w['spawn_t'] <= 0:
                self.spawn_one()
                w['spawn_t'] = max(0.5, 1.5 - 0.07 * w['n'])
        if not w['queue'] and not live:
            w['state'] = 'break'
            w['break_t'] = 4.5
            P.hp = min(100, P.hp + 20)
            self.ev('banner', 'ВОЛНА ОТБИТА', '+20 ЗДОРОВЬЯ', 'info')
            self.pickups.append(Pickup('ammo', rnd(-10, 10), rnd(-10, 10)))
            self.pickups.append(Pickup('hp', rnd(-10, 10), rnd(-10, 10)))

    def update_duel(self, dt):
        d = self.duel
        if d['buy_t'] > 0 and d['rt'] <= 0:
            d['buy_t'] = max(0, d['buy_t'] - dt)
            if d['buy_t'] <= 0 and not d['over']:
                self.ev('go')
                self.ev('toast', 'ВПЕРЁД!')
        if d['rt'] > 0:
            d['rt'] -= dt
            if d['rt'] <= 0:
                self.new_round()
        d['pk_t'] -= dt
        if d['pk_t'] <= 0:
            d['pk_t'] = 8
            if len(self.pickups) < 4:
                for _ in range(20):
                    x, z = rnd(-26, 26), rnd(-26, 26)
                    if self.spot_safe(x, z, 1.2):
                        self.pickups.append(Pickup('hp' if random.random() < 0.5 else 'ammo', x, z))
                        break
        self.bot_tick(dt)

    def update_enemies(self, dt):
        P = self.P
        wv = self.wave
        spd = 1 + min(0.5, 0.03 * (wv['n'] - 1))
        for i in range(len(self.enemies) - 1, -1, -1):
            e = self.enemies[i]
            if e.dead:
                e.dying += dt
                if e.dying > 1.6:
                    self.enemies.pop(i)
                continue
            if e.flash > 0:
                e.flash -= dt
            if P.dead:
                e.moving = False
                continue
            dx, dz = P.x - e.x, P.z - e.z
            dist = math.hypot(dx, dz) or 1e-6
            nx, nz = dx / dist, dz / dist
            mx = mz = 0.0
            e.strafe_t -= dt
            if e.strafe_t <= 0:
                e.strafe = -e.strafe
                e.strafe_t = rnd(1.2, 3.2)
            if e.kind == 'gunner':
                if dist > 14:
                    mx, mz = nx, nz
                elif dist < 8:
                    mx, mz = -nx, -nz
                else:
                    mx, mz = -nz * e.strafe, nx * e.strafe
                e.atk -= dt
                if e.atk <= 0 and dist < 28 and not self.seg_blocked(e.x, e.z, P.x, P.z):
                    e.atk = rnd(1.5, 2.4)
                    ox, oy, oz = e.x, 1.5, e.z
                    vx = P.x - ox + rnd(-.5, .5)
                    vy = 1.2 + P.y - oy
                    vz = P.z - oz + rnd(-.5, .5)
                    vl = math.sqrt(vx * vx + vy * vy + vz * vz)
                    self.projectiles.append(Projectile(ox, oy, oz, vx / vl * 14, vy / vl * 14, vz / vl * 14, e.t['dmg']))
                    self.ev('enemy_shot', e)
            else:
                mx, mz = nx - nz * e.strafe * 0.3, nz + nx * e.strafe * 0.3
                if dist < 1.2 * e.t['scale'] + 0.45:
                    if P.y < 0.7 * e.t['scale'] + 0.2:
                        e.atk -= dt
                        if e.atk <= 0:
                            e.atk = 0.9
                            self.hurt(e.t['dmg'])
                            self.ev('melee', e)
                    mx = mz = 0
            for o in self.enemies:
                if o is e or o.dead:
                    continue
                ex, ez = e.x - o.x, e.z - o.z
                ed = math.hypot(ex, ez)
                if 0 < ed < 1.3:
                    mx += ex / ed * 0.8
                    mz += ez / ed * 0.8
            ml = math.hypot(mx, mz)
            if ml > 1:
                mx /= ml
                mz /= ml
            s2 = e.t['speed'] * spd
            e.x += mx * s2 * dt
            e.z += mz * s2 * dt
            self.collide(e, e.r)
            e.yaw = math.atan2(nx, nz)
            e.moving = ml > 0.05
            if e.moving:
                e.walk += dt * s2 * 2.2

    def update_projectiles(self, dt):
        P = self.P
        for i in range(len(self.projectiles) - 1, -1, -1):
            pr = self.projectiles[i]
            pr.x += pr.vx * dt
            pr.y += pr.vy * dt
            pr.z += pr.vz * dt
            pr.life -= dt
            kill = pr.life <= 0 or pr.y < 0 or abs(pr.x) > ARENA or abs(pr.z) > ARENA
            if not kill:
                for o in self.obstacles:
                    if pr.y < o[4] and abs(pr.x - o[0]) < o[2] / 2 and abs(pr.z - o[1]) < o[3] / 2:
                        kill = True
                        break
            if not kill and not P.dead:
                if math.hypot(pr.x - P.x, pr.z - P.z) < 0.6 and P.y + 0.2 < pr.y < P.y + 1.95 - 0.5 * P.crouch:
                    self.hurt(pr.dmg)
                    kill = True
            if kill:
                self.ev('proj_hit', (pr.x, pr.y, pr.z))
                self.projectiles.pop(i)

    def update_pickups(self, dt):
        P = self.P
        for i in range(len(self.pickups) - 1, -1, -1):
            pk = self.pickups[i]
            pk.t += dt
            pk.life -= dt
            took = False
            if not P.dead and math.hypot(pk.x - P.x, pk.z - P.z) < 1.4:
                if pk.kind == 'hp':
                    if P.hp < 100:
                        P.hp = min(100, P.hp + 25)
                        took = True
                else:
                    took = True
                    for k in range(5):
                        if k != 2 and self.own[k]:
                            self.res[k] += W[k]['mag']
                if took:
                    self.ev('pickup', pk.kind)
            if took or pk.life <= 0:
                self.pickups.pop(i)
