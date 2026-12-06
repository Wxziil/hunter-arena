# -*- coding: utf-8 -*-
"""3D-рендер на Kivy (OpenGL ES 2.0): свои шейдеры, туман, запечённый свет, частицы, декали, тени-пятна."""
import math
import random

from kivy.clock import Clock
from kivy.graphics import (RenderContext, Mesh, Callback, PushMatrix, PopMatrix, Translate, Rotate, Scale,
                           UpdateNormalMatrix, Color, ClearBuffers, ClearColor, InstructionGroup, ChangeState)
from kivy.graphics.texture import Texture
from kivy.graphics.transformation import Matrix
from kivy.graphics.opengl import glEnable, glDisable, glDepthMask, glBlendFunc, glDepthFunc
from kivy.uix.widget import Widget

import geo
import guns
from core import MAPS, W, ARENA, ETYPES, hexrgb, clamp

GL_DEPTH_TEST = 0x0B71
GL_LEQUAL = 0x0203
GL_SRC_ALPHA = 0x0302
GL_ONE = 1
GL_ONE_MINUS_SRC_ALPHA = 0x0303

FMT = [(b'v_pos', 3, 'float'), (b'v_normal', 3, 'float'), (b'v_color', 3, 'float'),
       (b'v_tc0', 2, 'float'), (b'v_mat', 2, 'float')]

VS = """
#ifdef GL_ES
precision highp float;
#endif
attribute vec3 v_pos;
attribute vec3 v_normal;
attribute vec3 v_color;
attribute vec2 v_tc0;
attribute vec2 v_mat;
uniform mat4 modelview_mat;
uniform mat4 projection_mat;
uniform mat4 normal_mat;
uniform vec4 color;
varying vec3 f_n;
varying vec3 f_p;
varying vec3 f_col;
varying vec2 f_uv;
varying vec2 f_mat;
varying vec4 f_tint;
void main(void) {
    vec4 p = modelview_mat * vec4(v_pos, 1.0);
    f_p = p.xyz;
    f_n = (normal_mat * vec4(v_normal, 0.0)).xyz;
    f_col = v_color;
    f_uv = v_tc0;
    f_mat = v_mat;
    f_tint = color;
    gl_Position = projection_mat * p;
}
"""

FS = """
#ifdef GL_ES
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
#endif
varying vec3 f_n;
varying vec3 f_p;
varying vec3 f_col;
varying vec2 f_uv;
varying vec2 f_mat;
varying vec4 f_tint;
uniform sampler2D texture0;
uniform vec3 u_sun;
uniform vec3 u_sun_col;
uniform vec3 u_amb_sky;
uniform vec3 u_amb_gnd;
uniform vec3 u_up;
uniform vec4 u_pl;
uniform vec3 u_pl_col;
uniform vec4 u_fog;
uniform float u_mode;
uniform float u_exp;
vec3 aces(vec3 x) {
    return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}
void main(void) {
    vec4 tex = texture2D(texture0, f_uv);
    vec3 albedo = tex.rgb * f_col * f_tint.rgb;
    if (u_mode > 1.5) {
        gl_FragColor = vec4(albedo, tex.a * f_tint.a * f_mat.y);
        return;
    }
    vec3 N = normalize(f_n);
    vec3 V = normalize(-f_p);
    float ndl = max(dot(N, u_sun), 0.0);
    float hemi = dot(N, u_up) * 0.5 + 0.5;
    vec3 lit = mix(u_amb_gnd, u_amb_sky, hemi) + u_sun_col * ndl;
    vec3 L = u_pl.xyz - f_p;
    float d = length(L);
    L /= max(d, 0.001);
    float att = u_pl.w / (1.0 + d * d * 0.09);
    lit += u_pl_col * att * (max(dot(N, L), 0.0) * 0.9 + 0.1);
    vec3 col = albedo * lit;
    vec3 H = normalize(u_sun + V);
    float sp = pow(max(dot(N, H), 0.0), 28.0) * f_mat.y;
    col += u_sun_col * sp * 0.9;
    vec3 Hp = normalize(L + V);
    col += u_pl_col * att * pow(max(dot(N, Hp), 0.0), 24.0) * f_mat.y;
    float rim = pow(1.0 - max(dot(N, V), 0.0), 3.0) * f_mat.y * 0.28;
    col += u_amb_sky * rim;
    col += albedo * f_mat.x * 1.7;
    col = aces(col * u_exp);
    float dist = length(f_p);
    float fg = 1.0 - exp(-pow(dist * u_fog.w, 1.7));
    fg = clamp(fg, 0.0, 1.0) * (1.0 - clamp(f_mat.x, 0.0, 1.0) * 0.55);
    col = mix(col, u_fog.rgb, fg);
    gl_FragColor = vec4(col, tex.a * f_tint.a);
}
"""


def _norm(v):
    l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / l, v[1] / l, v[2] / l)


class Part(object):
    __slots__ = ('x', 'y', 'z', 'vx', 'vy', 'vz', 'life', 'max', 's0', 's1', 'r', 'g', 'b', 'a', 'grav', 'drag',
                 'kind', 'bounce')

    def __init__(self, kind, pos, vel, life, s0, s1, col, a, grav=0.0, drag=0.0, bounce=False):
        self.kind = kind          # 'a' альфа | 'p' аддитив | 'f' аддитив-вспышка(звезда)
        self.x, self.y, self.z = pos
        self.vx, self.vy, self.vz = vel
        self.life = self.max = life
        self.s0, self.s1 = s0, s1
        self.r, self.g, self.b = col
        self.a = a
        self.grav = grav
        self.drag = drag
        self.bounce = bounce


class DynMesh(object):
    """динамический меш (вершины пересобираются каждый кадр)"""

    def __init__(self, tex):
        self.mesh = Mesh(vertices=[0.0] * 13 * 4, indices=[0, 1, 2, 0, 2, 3], fmt=FMT, mode='triangles', texture=tex)
        self.idx_n = 1
        self.idx_cache = []

    def set(self, verts, nquads):
        if nquads <= 0:
            verts = [0.0] * (13 * 4)
            nquads = 1
        if nquads != self.idx_n:
            if len(self.idx_cache) < nquads * 6:
                for q in range(len(self.idx_cache) // 6, nquads + 32):
                    b = q * 4
                    self.idx_cache.extend((b, b + 1, b + 2, b, b + 2, b + 3))
            if nquads > self.idx_n:      # растём: сначала вершины, потом индексы
                self.mesh.vertices = verts
                self.mesh.indices = self.idx_cache[:nquads * 6]
            else:                        # уменьшаем: сначала индексы
                self.mesh.indices = self.idx_cache[:nquads * 6]
                self.mesh.vertices = verts
            self.idx_n = nquads
        else:
            self.mesh.vertices = verts


def quad_into(v, c, r, u, sx, sy, col, alpha, uv0=(0, 0), uv1=(1, 1)):
    """добавляет билборд в список v (13 float на вершину)"""
    rx, ry, rz = r[0] * sx, r[1] * sx, r[2] * sx
    ux, uy, uz = u[0] * sy, u[1] * sy, u[2] * sy
    cr, cg, cb = col
    x, y, z = c
    u0, v0 = uv0
    u1, v1 = uv1
    v.extend((x - rx - ux, y - ry - uy, z - rz - uz, 0, 0, 1, cr, cg, cb, u0, v0, 0, alpha,
              x + rx - ux, y + ry - uy, z + rz - uz, 0, 0, 1, cr, cg, cb, u1, v0, 0, alpha,
              x + rx + ux, y + ry + uy, z + rz + uz, 0, 0, 1, cr, cg, cb, u1, v1, 0, alpha,
              x - rx + ux, y - ry + uy, z - rz + uz, 0, 0, 1, cr, cg, cb, u0, v1, 0, alpha))


def flat_quad_into(v, p, col, alpha):
    """произвольный четырёхугольник (4 точки)"""
    cr, cg, cb = col
    uvs = ((0, 0), (1, 0), (1, 1), (0, 1))
    for k in range(4):
        v.extend((p[k][0], p[k][1], p[k][2], 0, 0, 1, cr, cg, cb, uvs[k][0], uvs[k][1], 0, alpha))


# ====================================================================== вид персонажей
class HumanView(object):
    def __init__(self, kind, body, dark, eye, scale=1.0, gun=None, gun_pose=None):
        self.kind = kind
        self.group = InstructionGroup()
        g = self.group
        self.col = Color(1, 1, 1, 1)
        self.t = Translate(0, 0, 0)
        self.ry = Rotate(0, 0, 1, 0)
        g.add(PushMatrix())
        g.add(self.col)
        g.add(self.t)
        g.add(self.ry)
        if scale != 1.0:
            g.add(Scale(scale, scale, scale))
        self.fall = Rotate(0, 1, 0, 0)
        g.add(self.fall)
        self.rot = {}
        self.pivot_t = {}
        parts = geo.build_humanoid(kind, body, dark, eye)
        tex = _WHITE[0]
        for name, (ge, pv) in parts.items():
            g.add(PushMatrix())
            tr = Translate(pv[0], pv[1], pv[2])
            g.add(tr)
            rt = Rotate(0, 1, 0, 0)
            g.add(rt)
            g.add(UpdateNormalMatrix())
            for (vv, ii) in geo.chunks(ge):
                g.add(Mesh(vertices=vv, indices=ii, fmt=FMT, mode='triangles', texture=tex))
            g.add(PopMatrix())
            self.rot[name] = rt
            self.pivot_t[name] = tr
        if gun is not None:
            g.add(PushMatrix())
            gp = gun_pose or (0.0, 1.38, 0.35)
            g.add(Translate(gp[0], gp[1], gp[2]))
            g.add(UpdateNormalMatrix())
            for (vv, ii) in geo.chunks(gun):
                g.add(Mesh(vertices=vv, indices=ii, fmt=FMT, mode='triangles', texture=tex))
            g.add(PopMatrix())
        g.add(PopMatrix())
        self.scale = scale
        self.raised = (kind in ('gunner', 'bot'))

    def pose(self, x, y, z, yaw, walk, moving, flash, dying, crouch=0.0):
        self.t.xyz = (x, y, z)
        self.ry.angle = math.degrees(yaw)
        if dying > 0:
            self.fall.angle = -min(dying * 160.0, 88.0)
            self.t.xyz = (x, y - max(0.0, dying - 0.9) * 0.9 + 0.22 * min(dying * 3, 1.0), z)
        else:
            self.fall.angle = 0.0
        s = math.sin(walk) * 0.7 if moving else 0.0
        self.rot['legL'].angle = math.degrees(s)
        self.rot['legR'].angle = math.degrees(-s)
        if self.raised and dying <= 0:
            self.rot['armL'].angle = -74.5
            self.rot['armR'].angle = -74.5
        else:
            sa = math.sin(walk) * 0.6 if moving else 0.0
            self.rot['armL'].angle = math.degrees(-sa)
            self.rot['armR'].angle = math.degrees(sa)
        bob = (abs(math.sin(walk)) * 0.05) if moving else 0.0
        self.rot['torso'].angle = 0.0
        tp = self.pivot_t['torso']
        tp.xyz = (0, 1.15 - crouch * 0.35 + bob, 0)
        hp = self.pivot_t['head']
        hp.xyz = (0, 1.84 - crouch * 0.4 + bob, 0)
        k = 2.4 if flash > 0 else 1.0
        self.col.rgba = (k, k, k, 1)


_WHITE = [None]
GUNCOLS = ((0.17, 0.2, 0.25), (0.45, 0.5, 0.56), (0.3, 0.8, 1.0))


class PickupView(object):
    def __init__(self, kind):
        self.kind = kind
        self.group = InstructionGroup()
        g = geo.Geo()
        if kind == 'hp':
            g.box(0, 0, 0, 0.44, 0.44, 0.44, (0.2, 0.75, 0.38), emis=0.5, spec=0.5, ao=0.85)
            g.box(0, 0, 0, 0.5, 0.12, 0.12, (1, 1, 1), emis=1.0)
            g.box(0, 0, 0, 0.12, 0.5, 0.12, (1, 1, 1), emis=1.0)
            self.glow = (0.3, 1.0, 0.5)
        else:
            g.box(0, 0, 0, 0.58, 0.34, 0.4, (0.85, 0.55, 0.15), emis=0.45, spec=0.5, ao=0.85)
            g.box(0, 0.18, 0, 0.5, 0.03, 0.12, (1, 0.9, 0.4), emis=1.0)
            g.box(0.18, 0, 0.21, 0.07, 0.3, 0.03, (0.2, 0.2, 0.22), emis=0.0)
            self.glow = (1.0, 0.7, 0.25)
        self.t = Translate(0, 0, 0)
        self.ry = Rotate(0, 0, 1, 0)
        self.group.add(PushMatrix())
        self.group.add(Color(1, 1, 1, 1))
        self.group.add(self.t)
        self.group.add(self.ry)
        self.group.add(UpdateNormalMatrix())
        for (vv, ii) in geo.chunks(g):
            self.group.add(Mesh(vertices=vv, indices=ii, fmt=FMT, mode='triangles', texture=_WHITE[0]))
        self.group.add(PopMatrix())


# ====================================================================== вьюмодель
class ViewModel(object):
    def __init__(self):
        self.root = InstructionGroup()
        self.t = Translate(0, 0, 0)
        self.rx = Rotate(0, 1, 0, 0)
        self.ry = Rotate(0, 0, 1, 0)
        self.rz = Rotate(0, 0, 0, 1)
        self.models = {}
        self.cur = -1
        self.sx = 0.0
        self.sy = 0.0
        self.last_yaw = None
        self.last_pitch = None
        self.shot_t = 99.0
        self.flash_t = 99.0
        self.knife_alt = 0

    def build(self, skins=None):
        self.models = {}
        for wi in range(5):
            parts, meta = guns.build_viewmodel(wi)
            grp = InstructionGroup()
            handles = {}
            for name, (ge, pv) in parts.items():
                grp.add(PushMatrix())
                tr = Translate(pv[0], pv[1], pv[2])
                rt = Rotate(0, 1, 0, 0)
                rz = Rotate(0, 0, 0, 1)
                grp.add(tr)
                grp.add(rt)
                grp.add(rz)
                grp.add(UpdateNormalMatrix())
                for (vv, ii) in geo.chunks(ge):
                    grp.add(Mesh(vertices=vv, indices=ii, fmt=FMT, mode='triangles', texture=_WHITE[0]))
                grp.add(PopMatrix())
                handles[name] = (tr, rt, rz, pv)
            self.models[wi] = (grp, handles, meta)

    def set_weapon(self, wi):
        if wi == self.cur:
            return
        self.cur = wi
        self.root.clear()
        grp, handles, meta = self.models[wi]
        self.root.add(grp)

    def anim(self, game, dt):
        """возвращает (позиция, углы) корня и обновляет части"""
        P = game.P
        wi = game.cur
        grp, h, meta = self.models[wi]
        ox, oy, oz = meta['off']
        il = clamp(P.speed / 6.2, 0, 1.4) if P.grounded else 0.0
        bob = P.bob
        x = ox + math.sin(bob * 0.5) * 0.012 * il
        y = oy + abs(math.cos(bob)) * 0.012 * il
        z = oz
        rx = ry = rz = 0.0
        # инерция при повороте
        if self.last_yaw is not None:
            dyaw = (P.yaw - self.last_yaw)
            dp = (P.pitch - self.last_pitch)
            self.sx += (-dyaw * 0.9 - self.sx) * min(1, dt * 9) * 0.5
            self.sy += (dp * 0.9 - self.sy) * min(1, dt * 9) * 0.5
            self.sx *= (1 - min(1, dt * 5))
            self.sy *= (1 - min(1, dt * 5))
        self.last_yaw, self.last_pitch = P.yaw, P.pitch
        x += clamp(self.sx, -0.06, 0.06)
        y += clamp(self.sy, -0.05, 0.05)
        ry += clamp(self.sx, -0.1, 0.1) * 60
        rx += clamp(self.sy, -0.1, 0.1) * 60
        # отдача
        z += P.kick * 1.0
        rx += P.kick * 1.2 * 57.3 * 0.6
        # перезарядка
        rl = 0.0
        ru = 0.0
        if P.reload > 0 and P.reload_max > 0:
            ru = 1 - P.reload / P.reload_max
            rl = math.sin(ru * math.pi)
            y -= rl * 0.12
            rx += rl * 38
            rz -= rl * 22
            x -= rl * 0.04
        # доставание
        if P.draw > 0 and P.draw_max > 0:
            du = 1 - P.draw / P.draw_max
            e3 = 1 - (1 - du) ** 3
            c1 = 1.70158
            c3 = c1 + 1
            eb = 1 + c3 * (du - 1) ** 3 + c1 * (du - 1) ** 2
            y -= (1 - eb) * 0.5
            x += (1 - e3) * 0.12
            rz += (1 - e3) * 22
            rx += (1 - e3) * 50
        # нож: удар
        if wi == 2 and P.slash > 0:
            sl = math.sin((1 - P.slash / 0.28) * math.pi)
            alt = self.knife_alt
            x += -sl * 0.3 * (1 if alt == 0 else -0.4)
            z += -sl * 0.25
            rx += -sl * 22
            ry += sl * 52 * (1 if alt == 0 else -1)
            rz += -sl * 46 * (1 if alt == 0 else -0.5)
        # части
        if wi == 0 and 'mag' in h:
            tr, rt, rzz, pv = h['mag']
            m = 0.0
            if ru > 0.22 and ru < 0.62:
                m = math.sin((ru - 0.22) / 0.4 * math.pi)
            tr.xyz = (pv[0] - m * 0.03, pv[1] - m * 0.22, pv[2] + m * 0.05)
            rt.angle = -m * 18
        if wi == 1 and 'pump' in h:
            tr, rt, rzz, pv = h['pump']
            st = self.shot_t
            m = 0.0
            if 0.18 < st < 0.55:
                m = math.sin((st - 0.18) / 0.37 * math.pi)
            if P.reload > 0:
                m = max(m, 0.4 * math.sin(ru * math.pi * 3) ** 2)
            tr.xyz = (pv[0], pv[1], pv[2] + m * 0.14)
        if wi == 3 and 'slide' in h:
            tr, rt, rzz, pv = h['slide']
            st = self.shot_t
            m = max(0.0, 1 - st / 0.12) * 0.045
            if game.ammo[3] <= 0 and P.reload <= 0:
                m = 0.05
            tr.xyz = (pv[0], pv[1], pv[2] + m)
        if wi == 4 and 'bolt' in h:
            tr, rt, rzz, pv = h['bolt']
            st = self.shot_t
            m = 0.0
            if 0.3 < st < 0.95:
                u = (st - 0.3) / 0.65
                m = math.sin(u * math.pi)
            tr.xyz = (pv[0], pv[1], pv[2] + m * 0.1)
            rzz.angle = -m * 70
        self.t.xyz = (x, y, z)
        self.rx.angle = rx
        self.ry.angle = ry
        self.rz.angle = rz
        self.shot_t += dt
        self.flash_t += dt
        return meta


# ====================================================================== сцена
class Scene3D(Widget):
    def __init__(self, game, quality=2, **kw):
        self.canvas = RenderContext(compute_normal_mat=True)
        self.canvas.shader.vs = VS
        self.canvas.shader.fs = FS
        super(Scene3D, self).__init__(**kw)
        self.game = game
        self.quality = quality
        self.fov = 72.0
        self.fov_t = 72.0
        self.cam = [0.0, 1.65, 0.0, 0.0, 0.0, 0.0]   # x y z yaw pitch roll
        self.tex = {}
        self.enemy_views = {}
        self.pickup_views = {}
        self.bot_view = None
        self.bot_wp = None
        self.parts = []
        self.tracers = []
        self.decals = []
        self.light_t = 0.0
        self.light_pos = (0, 0, 0)
        self.time = 0.0
        self.menu_t = 0.0
        self.fog = (0.1, 0.15, 0.2)
        self.vm = ViewModel()
        self.vm_on = True
        self.cap = (90, 200, 380)[clamp(quality, 0, 2)]
        self._make_textures()
        self._build_canvas()
        self.vm.build()
        self.vm.set_weapon(0)
        self.rebuild_map()
        self.bind(size=self._on_size)
        self._on_size()

    # ------------------------------------------------------------ текстуры
    def _tex(self, spec, repeat=False, mip=False):
        w, h, b = spec
        try:
            t = Texture.create(size=(w, h), colorfmt='rgba', mipmap=mip)
            t.blit_buffer(b, colorfmt='rgba', bufferfmt='ubyte')
            t.wrap = 'repeat' if repeat else 'clamp_to_edge'
            t.mag_filter = 'linear'
            t.min_filter = 'linear_mipmap_linear' if mip else 'linear'
        except Exception:
            t = Texture.create(size=(w, h), colorfmt='rgba')
            t.blit_buffer(b, colorfmt='rgba', bufferfmt='ubyte')
        return t

    def _make_textures(self):
        self.tex['white'] = self._tex((1, 1, b'\xff\xff\xff\xff'))
        _WHITE[0] = self.tex['white']
        self.tex['panel'] = self._tex(geo.tex_panel(), True, True)
        self.tex['glow'] = self._tex(geo.tex_glow())
        self.tex['spark'] = self._tex(geo.tex_spark())
        self.tex['hole'] = self._tex(geo.tex_hole())

    def rebuild_textures(self):
        """после сворачивания приложения на Android текстуры могут пропасть"""
        self._make_textures()
        self.vm.build()
        self.vm.cur = -1
        self.vm.set_weapon(self.game.cur)
        self.enemy_views.clear()
        self.pickup_views.clear()
        self.g_dyn.clear()
        self.bot_view = None
        self._rebind_dyn()
        self.rebuild_map()

    # ------------------------------------------------------------ холст
    def _build_canvas(self):
        A = self.canvas.add
        A(Color(1, 1, 1, 1))
        self.clear_col = ClearColor(0.05, 0.07, 0.1, 1)
        A(self.clear_col)
        A(ClearBuffers(clear_color=True, clear_depth=True))
        A(Callback(self._gl_begin))
        A(Callback(self._mask_off))
        A(ChangeState(u_mode=2.0))
        A(PushMatrix())
        self.sky_rz = Rotate(0, 0, 0, 1)
        A(self.sky_rz)
        self.sky_rx = Rotate(0, 1, 0, 0)
        A(self.sky_rx)
        self.sky_ry = Rotate(0, 0, 1, 0)
        A(self.sky_ry)
        self.g_sky = InstructionGroup()
        A(self.g_sky)
        A(PopMatrix())
        A(Callback(self._mask_on))
        A(ChangeState(u_mode=0.0))
        A(PushMatrix())
        self.cam_rz = Rotate(0, 0, 0, 1)
        A(self.cam_rz)
        self.cam_rx = Rotate(0, 1, 0, 0)
        A(self.cam_rx)
        self.cam_ry = Rotate(0, 0, 1, 0)
        A(self.cam_ry)
        self.cam_t = Translate(0, 0, 0)
        A(self.cam_t)
        A(UpdateNormalMatrix())
        self.g_static = InstructionGroup()
        A(self.g_static)
        self.g_dyn = InstructionGroup()
        A(self.g_dyn)
        A(Callback(self._mask_off))
        A(ChangeState(u_mode=2.0))
        A(Color(1, 1, 1, 1))
        self.g_alpha = InstructionGroup()
        A(self.g_alpha)
        A(Callback(self._blend_add))
        self.g_add = InstructionGroup()
        A(self.g_add)
        A(Callback(self._blend_norm))
        A(Callback(self._mask_on))
        A(PopMatrix())
        A(ClearBuffers(clear_color=False, clear_depth=True))
        A(ChangeState(u_mode=0.0, u_sun=(0.35, 0.8, 0.5), u_sun_col=(0.95, 0.95, 1.0), u_amb_sky=(0.5, 0.52, 0.6), u_amb_gnd=(0.28, 0.27, 0.3), u_up=(0.0, 1.0, 0.0), u_pl=(0.0, 0.0, 0.0, 0.0), u_pl_col=(1.0, 0.7, 0.3), u_fog=(0.0, 0.0, 0.0, 0.0), u_exp=1.0))
        A(PushMatrix())
        A(Color(1, 1, 1, 1))
        self.vm_group = InstructionGroup()
        self.vm_group.add(self.vm.t)
        self.vm_group.add(self.vm.rx)
        self.vm_group.add(self.vm.ry)
        self.vm_group.add(self.vm.rz)
        self.vm_group.add(UpdateNormalMatrix())
        self.vm_group.add(self.vm.root)
        self.vm_flash = InstructionGroup()
        self.vm_group.add(self.vm_flash)
        A(self.vm_group)
        A(PopMatrix())
        A(Callback(self._gl_end))
        # динамические меши
        self.dm_shadow = DynMesh(self.tex['glow'])
        self.dm_decal = DynMesh(self.tex['hole'])
        self.dm_bars = DynMesh(self.tex['white'])
        self.dm_pa = DynMesh(self.tex['glow'])
        self.dm_pp = DynMesh(self.tex['glow'])
        self.dm_pf = DynMesh(self.tex['spark'])
        for d in (self.dm_shadow, self.dm_decal, self.dm_bars, self.dm_pa):
            self.g_alpha.add(d.mesh)
        for d in (self.dm_pp, self.dm_pf):
            self.g_add.add(d.mesh)
        # вспышка выстрела в руках
        self.fl_scale = Scale(0.2, 0.2, 0.2)
        self.fl_rot = Rotate(0, 0, 0, 1)
        self.fl_t = Translate(0, 0, 0)
        self.fl_col = Color(1, 0.8, 0.4, 1)
        fl = geo.Geo()
        fl.quad([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], (0, 0, 1), [(1, 1, 1)] * 4,
                [(0, 0), (1, 0), (1, 1), (0, 1)], 0.0, 1.0)
        self.fl_mesh = Mesh(vertices=fl.v, indices=fl.idx, fmt=FMT, mode='triangles', texture=self.tex['spark'])
        self.vm_flash.add(Callback(self._mask_off))
        self.vm_flash.add(ChangeState(u_mode=2.0))
        self.vm_flash.add(Callback(self._blend_add))
        self.vm_flash.add(PushMatrix())
        self.vm_flash.add(self.fl_t)
        self.vm_flash.add(self.fl_rot)
        self.vm_flash.add(self.fl_scale)
        self.vm_flash.add(self.fl_col)
        self.vm_flash.add(self.fl_mesh)
        self.vm_flash.add(PopMatrix())
        self.vm_flash.add(Callback(self._blend_norm))
        self.vm_flash.add(Callback(self._mask_on))
        # группы вставляем в холст в правильном порядке
        self._insert_groups()

    def _insert_groups(self):
        # Instruction groups добавлены в canvas через `with` выше только как объекты - их нужно
        # явно добавить в нужные места. Для этого используем вложенные группы-контейнеры.
        pass

    # --- GL-состояние
    def _gl_begin(self, *a):
        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LEQUAL)
        glDepthMask(1)

    def _gl_end(self, *a):
        glDepthMask(1)
        glDisable(GL_DEPTH_TEST)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    def _mask_off(self, *a):
        glDepthMask(0)

    def _mask_on(self, *a):
        glDepthMask(1)

    def _blend_add(self, *a):
        glBlendFunc(GL_SRC_ALPHA, GL_ONE)

    def _blend_norm(self, *a):
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    def _rebind_dyn(self):
        pass

    def _on_size(self, *a):
        w, h = self.size
        asp = (w / float(h)) if h else 1.7
        self.aspect = asp
        self._set_proj()

    def _set_proj(self):
        m = Matrix()
        m.perspective(self.fov, self.aspect, 0.05, 260.0)
        self.canvas['projection_mat'] = m

    # ------------------------------------------------------------ карта
    def rebuild_map(self):
        game = self.game
        M = MAPS[game.map_idx]
        self.map_cur = game.map_idx
        geos = geo.build_map(M, game.obstacles, self.quality)
        self.g_sky.clear()
        self.g_static.clear()
        self.tex['floor'] = self._tex(geo.tex_floor(M), True, True)
        self.tex['windows'] = self._tex(geo.tex_windows(M), True, True)
        self.g_sky.add(Color(1, 1, 1, 1))
        for (vv, ii) in geo.chunks(geos['sky']):
            self.g_sky.add(Mesh(vertices=vv, indices=ii, fmt=FMT, mode='triangles', texture=self.tex['white']))
        for (vv, ii) in geo.chunks(geos['stars']):
            self.g_sky.add(Mesh(vertices=vv, indices=ii, fmt=FMT, mode='triangles', texture=self.tex['glow']))
        self.g_static.add(Color(1, 1, 1, 1))
        for name, tx in (('floor', 'floor'), ('solid', 'panel'), ('city', 'windows')):
            for (vv, ii) in geo.chunks(geos[name]):
                self.g_static.add(Mesh(vertices=vv, indices=ii, fmt=FMT, mode='triangles', texture=self.tex[tx]))
        bg = hexrgb(M['bg'])
        glow = hexrgb(M['glow'])
        hor = geo.mix(geo.mul(bg, 3.2), glow, 0.22)
        self.fog = hor
        self.map_glow = glow
        self.map_bg = bg
        self.clear_col.rgba = (hor[0], hor[1], hor[2], 1)
        self.decals = []
        self.pillars = [(-ARENA + 1.5, -ARENA + 1.5), (ARENA - 1.5, -ARENA + 1.5),
                        (-ARENA + 1.5, ARENA - 1.5), (ARENA - 1.5, ARENA - 1.5)]

    # ------------------------------------------------------------ камера
    def vdir(self, v):
        yaw, pitch = self.cam[3], self.cam[4]
        c, s = math.cos(-yaw), math.sin(-yaw)
        x1 = v[0] * c + v[2] * s
        z1 = -v[0] * s + v[2] * c
        y1 = v[1]
        cp, sp = math.cos(-pitch), math.sin(-pitch)
        return (x1, y1 * cp - z1 * sp, y1 * sp + z1 * cp)

    def vpos(self, p):
        return self.vdir((p[0] - self.cam[0], p[1] - self.cam[1], p[2] - self.cam[2]))

    def set_camera(self, x, y, z, yaw, pitch, roll=0.0):
        self.cam = [x, y, z, yaw, pitch, roll]

    # ------------------------------------------------------------ события
    def handle_events(self, events):
        for e in events:
            k = e[0]
            if k == 'fire':
                self.vm.shot_t = 0.0
                self.vm.flash_t = 0.0
                m = self.game.muzzle_pos()
                self.light_t = 0.07
                self.light_pos = m
                for _ in range(2):
                    self.add_part(Part('a', m, (random.uniform(-.2, .2), random.uniform(.2, .6), random.uniform(-.2, .2)),
                                       random.uniform(0.5, 0.9), 0.04, 0.22, (0.7, 0.7, 0.72), 0.22, -0.05, 1.5))
                P = self.game.P
                sy, cy = math.sin(P.yaw), math.cos(P.yaw)
                eye = self.game.eye()
                self.add_part(Part('a', (eye[0] + cy * 0.3, eye[1] - 0.2, eye[2] - sy * 0.3),
                                   (cy * 1.6 + random.uniform(-.3, .3), random.uniform(1.5, 2.5), -sy * 1.6 + random.uniform(-.3, .3)),
                                   1.2, 0.025, 0.025, (0.9, 0.7, 0.25), 1.0, 14, 0.0, True))
            elif k == 'knife':
                self.vm.knife_alt ^= 1
                self.vm.shot_t = 0.0
            elif k == 'impact':
                pos, nrm, wi = e[1], e[2], e[3]
                self.impact_fx(pos, nrm)
            elif k == 'blood':
                pos, head = e[1], e[2]
                col = (1.0, 0.25, 0.2) if head else (1.0, 0.65, 0.3)
                self.sparks(pos, 6 if head else 4, col, 5.0)
                self.add_part(Part('f', pos, (0, 0, 0), 0.1, 0.1, 0.35, col, 1.0))
            elif k == 'enemy_die':
                en = e[1]
                s = en.t['scale']
                c = hexrgb(en.t['color'])
                p = (en.x, 1.1 * s, en.z)
                self.sparks(p, 16, c, 7.0)
                self.sparks(p, 10, (1.0, 0.85, 0.45), 9.0)
                self.add_part(Part('f', p, (0, 0, 0), 0.28, 0.3, 2.2 * s, (1.0, 0.7, 0.35), 1.0))
                for _ in range(5):
                    self.add_part(Part('a', p, (random.uniform(-1.5, 1.5), random.uniform(0.5, 2.5), random.uniform(-1.5, 1.5)),
                                       random.uniform(0.7, 1.3), 0.2 * s, 0.9 * s, (0.25, 0.25, 0.28), 0.5, -0.4, 1.2))
            elif k == 'bot_die':
                b = self.game.bot
                p = (b.x, 1.1, b.z)
                self.sparks(p, 18, (0.4, 0.7, 1.0), 7.0)
                self.add_part(Part('f', p, (0, 0, 0), 0.28, 0.3, 2.0, (0.5, 0.8, 1.0), 1.0))
            elif k == 'tracer':
                self.tracers.append([e[1], e[2], 0.09, 0.09])
            elif k == 'proj_hit':
                self.sparks(e[1], 6, (0.35, 0.85, 1.0), 4.0)
                self.add_part(Part('f', e[1], (0, 0, 0), 0.15, 0.1, 0.7, (0.4, 0.9, 1.0), 1.0))
            elif k == 'enemy_shot':
                en = e[1]
                self.add_part(Part('f', (en.x + math.sin(en.yaw) * 0.6, 1.5, en.z + math.cos(en.yaw) * 0.6), (0, 0, 0),
                                   0.12, 0.2, 0.7, (0.4, 0.9, 1.0), 1.0))
            elif k == 'bot_shot':
                b = self.game.bot
                if b:
                    p = (b.x - math.sin(b.yaw) * 0.8, 1.35 - 0.5 * b.crouch, b.z - math.cos(b.yaw) * 0.8)
                    self.add_part(Part('f', p, (0, 0, 0), 0.07, 0.3, 0.9, (1.0, 0.8, 0.4), 1.0))
                    self.light_t = 0.06
                    self.light_pos = p
            elif k == 'melee':
                pass

    def impact_fx(self, pos, nrm):
        p = (pos[0] + nrm[0] * 0.02, pos[1] + nrm[1] * 0.02, pos[2] + nrm[2] * 0.02)
        self.sparks(p, 5, (1.0, 0.85, 0.5), 4.5, nrm)
        for _ in range(2):
            self.add_part(Part('a', p, (nrm[0] * 0.6 + random.uniform(-.4, .4), nrm[1] * 0.6 + random.uniform(0, .5),
                                        nrm[2] * 0.6 + random.uniform(-.4, .4)),
                               random.uniform(0.35, 0.7), 0.05, 0.28, (0.7, 0.72, 0.75), 0.32, 0.0, 2.0))
        self.add_part(Part('f', p, (0, 0, 0), 0.06, 0.08, 0.3, (1.0, 0.8, 0.5), 0.9))
        self.decals.append((p, nrm, random.uniform(0.18, 0.3), random.uniform(0, 6.28)))
        if len(self.decals) > (24, 48, 80)[clamp(self.quality, 0, 2)]:
            self.decals.pop(0)
        self._decals_dirty = True

    def sparks(self, pos, n, col, speed, nrm=None):
        for _ in range(n):
            v = [random.uniform(-1, 1), random.uniform(-0.3, 1), random.uniform(-1, 1)]
            if nrm:
                v = [v[0] * 0.6 + nrm[0] * 1.2, v[1] * 0.6 + nrm[1] * 1.2 + 0.3, v[2] * 0.6 + nrm[2] * 1.2]
            sp = random.uniform(0.4, 1.0) * speed
            self.add_part(Part('p', pos, (v[0] * sp, v[1] * sp, v[2] * sp), random.uniform(0.25, 0.6),
                               0.07, 0.01, col, 1.0, 16.0, 0.6, True))

    def add_part(self, p):
        if len(self.parts) < self.cap:
            self.parts.append(p)

    # ------------------------------------------------------------ синхронизация сущностей
    def sync_entities(self, dt):
        game = self.game
        # враги
        seen = set()
        for e in game.enemies:
            seen.add(e.id)
            v = self.enemy_views.get(e.id)
            if v is None:
                t = e.t
                v = HumanView(e.kind, hexrgb(t['color']), (0.16, 0.18, 0.22), hexrgb(t['eye']), t['scale'],
                              gun=(geo.build_world_gun(1, GUNCOLS)) if e.kind == 'gunner' else None,
                              gun_pose=(0.0, 1.3, 0.55))
                if e.kind == 'gunner':
                    pass
                self.g_dyn.add(v.group)
                self.enemy_views[e.id] = v
            v.pose(e.x, 0.0, e.z, e.yaw, e.walk, e.moving, e.flash, e.dying if e.dead else 0.0)
        for k in list(self.enemy_views.keys()):
            if k not in seen:
                self.g_dyn.remove(self.enemy_views[k].group)
                del self.enemy_views[k]
        # бот
        b = game.bot
        if b is None:
            if self.bot_view is not None:
                self.g_dyn.remove(self.bot_view.group)
                self.bot_view = None
        else:
            if self.bot_view is None or self.bot_wp != b.wp:
                if self.bot_view is not None:
                    self.g_dyn.remove(self.bot_view.group)
                gun = geo.build_world_gun(b.wp, GUNCOLS)
                self.bot_view = HumanView('bot', (0.18, 0.42, 0.85), (0.12, 0.14, 0.2), (0.3, 0.85, 1.0), 1.0,
                                          gun=gun, gun_pose=(0.0, 1.3, 0.45))
                self.bot_wp = b.wp
                self.g_dyn.add(self.bot_view.group)
            self.bot_view.pose(b.x, 0.0, b.z, b.yaw + math.pi, b.walk, b.moving, b.flash, b.dying if b.dead else 0.0,
                               b.crouch)
        # бонусы
        seen = set()
        for pk in game.pickups:
            key = id(pk)
            seen.add(key)
            v = self.pickup_views.get(key)
            if v is None:
                v = PickupView(pk.kind)
                self.g_dyn.add(v.group)
                self.pickup_views[key] = v
            v.t.xyz = (pk.x, 0.6 + math.sin(pk.t * 3) * 0.12, pk.z)
            v.ry.angle = math.degrees(pk.t * 2)
        for k in list(self.pickup_views.keys()):
            if k not in seen:
                self.g_dyn.remove(self.pickup_views[k].group)
                del self.pickup_views[k]

    # ------------------------------------------------------------ главный кадр
    def render(self, dt, menu=False):
        game = self.game
        P = game.P
        self.time += dt
        # --- камера
        if menu:
            self.menu_t += dt * 0.12
            r = 40.0
            cx, cz = math.cos(self.menu_t) * r, math.sin(self.menu_t) * r
            h = 12.0
            self.set_camera(cx, h, cz, math.atan2(cx, cz), -math.atan2(h - 1.5, r), 0.0)
            self.fov_t = 62.0
        else:
            sh = P.shake * P.shake * 5
            bobv = math.sin(P.bob) * 0.045 * (1 if P.grounded else 0) * clamp(P.speed / 6.2, 0, 1)
            y = (0.5 if P.dead else 1.65 - 0.6 * P.crouch) + P.y + (0 if P.dead else bobv)
            self.set_camera(P.x, y, P.z, P.yaw + random.uniform(-1, 1) * sh * 0.1,
                            P.pitch + random.uniform(-1, 1) * sh * 0.1,
                            math.radians(0.5 if P.dead else 0.0) + (random.uniform(-1, 1) * sh * 0.15 if P.shake > 0 else 0.0)
                            + (0.5 if P.dead else 0.0))
            base = 72.0
            if P.sprint:
                base += 5
            self.fov_t = (30.0 if P.scope == 1 else 10.0 if P.scope == 2 else base)
        self.fov += (self.fov_t - self.fov) * min(1, dt * 14)
        self._set_proj()
        cam = self.cam
        self.cam_rz.angle = -math.degrees(cam[5])
        self.cam_rx.angle = -math.degrees(cam[4])
        self.cam_ry.angle = -math.degrees(cam[3])
        self.cam_t.xyz = (-cam[0], -cam[1], -cam[2])
        self.sky_rz.angle = -math.degrees(cam[5])
        self.sky_rx.angle = -math.degrees(cam[4])
        self.sky_ry.angle = -math.degrees(cam[3])
        # --- униформы
        c = self.canvas
        glow = self.map_glow
        sun = geo.SUN_DIR
        c['u_sun'] = self.vdir(sun)
        c['u_sun_col'] = (0.78 + glow[0] * 0.12, 0.8 + glow[1] * 0.12, 0.9 + glow[2] * 0.12)
        bgc = self.map_bg
        c['u_amb_sky'] = (0.38 + glow[0] * 0.14 + bgc[0], 0.42 + glow[1] * 0.14 + bgc[1], 0.55 + glow[2] * 0.14 + bgc[2])
        c['u_amb_gnd'] = (0.2 + glow[0] * 0.08, 0.2 + glow[1] * 0.08, 0.24 + glow[2] * 0.08)
        c['u_up'] = self.vdir((0, 1, 0))
        c['u_fog'] = (self.fog[0], self.fog[1], self.fog[2], 0.0185)
        c['u_exp'] = 1.15
        if self.light_t > 0:
            self.light_t -= dt
            k = max(0.0, self.light_t / 0.07)
            lp = self.vpos(self.light_pos)
            c['u_pl'] = (lp[0], lp[1], lp[2], 7.0 * k)
            c['u_pl_col'] = (1.0, 0.72, 0.38)
        else:
            c['u_pl'] = (0.0, 0.0, 0.0, 0.0)
        # --- сущности
        self.sync_entities(dt)
        # --- вьюмодель
        show_vm = (not menu) and (not P.dead) and P.scope == 0 and game.state in ('play', 'over', 'pause')
        if show_vm:
            self.vm.set_weapon(game.cur)
            meta = self.vm.anim(game, dt)
            if not self._vm_attached():
                self._vm_attach(True)
            # вспышка
            ft = self.vm.flash_t
            if ft < 0.06 and meta['muzzle'] is not None and game.cur != 2:
                mz = meta['muzzle']
                s = (0.12 if game.cur != 1 else 0.2) * (1.0 - ft / 0.08) + 0.04
                if game.cur == 4:
                    s *= 1.5
                self.fl_t.xyz = (mz[0], mz[1], mz[2] - 0.02)
                self.fl_rot.angle = (self.time * 900) % 360
                self.fl_scale.xyz = (s, s, s)
                self.fl_col.rgba = (1.0, 0.82, 0.45, 1.0)
            else:
                self.fl_scale.xyz = (0.0001, 0.0001, 0.0001)
        else:
            if self._vm_attached():
                self._vm_attach(False)
        self._build_dynamic(dt)

    def _vm_attached(self):
        return getattr(self, '_vm_att', True)

    def _vm_attach(self, on):
        self._vm_att = on
        self.vm.t.xyz = (0, 0, 0) if on else (0, -50, 0)
        if not on:
            self.vm.t.xyz = (0, -50, 0)

    # ------------------------------------------------------------ динамические меши
    def _build_dynamic(self, dt):
        game = self.game
        cam = self.cam
        yaw, pitch = cam[3], cam[4]
        sy, cy = math.sin(yaw), math.cos(yaw)
        sp, cp = math.sin(pitch), math.cos(pitch)
        right = (cy, 0.0, -sy)
        up = (sy * sp, cp, cy * sp)
        camp = (cam[0], cam[1], cam[2])
        # --- частицы
        va, vp, vf = [], [], []
        na = npp = nf = 0
        alive = []
        for p in self.parts:
            p.life -= dt
            if p.life <= 0:
                continue
            if p.grav:
                p.vy -= p.grav * dt
            if p.drag:
                k = max(0.0, 1.0 - p.drag * dt)
                p.vx *= k
                p.vy *= k
                p.vz *= k
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.z += p.vz * dt
            if p.bounce and p.y < 0.03:
                p.y = 0.03
                p.vy = -p.vy * 0.35
                p.vx *= 0.6
                p.vz *= 0.6
            alive.append(p)
            t = 1.0 - p.life / p.max
            s = p.s0 + (p.s1 - p.s0) * t
            if p.kind == 'a':
                a = p.a * min(1.0, t * 10.0) * (1.0 - t)
                quad_into(va, (p.x, p.y, p.z), right, up, s, s, (p.r, p.g, p.b), a)
                na += 1
            elif p.kind == 'p':
                a = p.a * (1.0 - t)
                quad_into(vp, (p.x, p.y, p.z), right, up, s, s, (p.r, p.g, p.b), a)
                npp += 1
            else:
                a = p.a * (1.0 - t) ** 1.5
                quad_into(vf, (p.x, p.y, p.z), right, up, s, s, (p.r, p.g, p.b), a)
                nf += 1
        self.parts = alive
        # --- постоянные свечения (аддитивные): колонны, глаза, снаряды, бонусы
        t = self.time
        for (px, pz) in self.pillars:
            flick = 0.85 + 0.15 * math.sin(t * 3 + px)
            quad_into(vp, (px, 9.1, pz), right, up, 2.2, 2.2, self.map_glow, 0.55 * flick)
            quad_into(vp, (px, 4.5, pz), right, up, 1.2, 4.6, self.map_glow, 0.12)
            np_ = 2
            npp += np_
        for e in game.enemies:
            if e.dead:
                continue
            s = e.t['scale']
            ec = hexrgb(e.t['eye'])
            quad_into(vp, (e.x + math.sin(e.yaw) * 0.22 * s, 1.86 * s, e.z + math.cos(e.yaw) * 0.22 * s), right, up,
                      0.45 * s, 0.45 * s, ec, 0.8)
            npp += 1
        b = game.bot
        if b is not None and not b.dead:
            quad_into(vp, (b.x - math.sin(b.yaw) * 0.22, 1.86 - b.crouch * 0.4, b.z - math.cos(b.yaw) * 0.22), right, up,
                      0.4, 0.4, (0.3, 0.85, 1.0), 0.8)
            npp += 1
        for pr in game.projectiles:
            quad_into(vp, (pr.x, pr.y, pr.z), right, up, 0.5, 0.5, (0.3, 0.8, 1.0), 0.9)
            quad_into(vp, (pr.x, pr.y, pr.z), right, up, 0.2, 0.2, (1, 1, 1), 1.0)
            npp += 2
            if random.random() < 0.5:
                self.add_part(Part('p', (pr.x, pr.y, pr.z), (0, 0, 0), 0.3, 0.12, 0.02, (0.3, 0.8, 1.0), 0.8))
        for pk in game.pickups:
            gcol = (0.3, 1.0, 0.5) if pk.kind == 'hp' else (1.0, 0.7, 0.25)
            quad_into(vp, (pk.x, 0.65, pk.z), right, up, 0.9, 0.9, gcol, 0.35 + 0.15 * math.sin(pk.t * 4))
            npp += 1
            if pk.life < 4 and int(pk.life * 6) % 2 == 1:
                pass
        # --- трассеры
        keep = []
        for tr in self.tracers:
            tr[2] -= dt
            if tr[2] <= 0:
                continue
            keep.append(tr)
            p0, p1 = tr[0], tr[1]
            d = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
            m = ((p0[0] + p1[0]) / 2 - camp[0], (p0[1] + p1[1]) / 2 - camp[1], (p0[2] + p1[2]) / 2 - camp[2])
            sx = (d[1] * m[2] - d[2] * m[1], d[2] * m[0] - d[0] * m[2], d[0] * m[1] - d[1] * m[0])
            sx = _norm(sx)
            w = 0.022
            a = (tr[2] / tr[3]) * 0.9
            pts = [(p0[0] - sx[0] * w, p0[1] - sx[1] * w, p0[2] - sx[2] * w), (p0[0] + sx[0] * w, p0[1] + sx[1] * w, p0[2] + sx[2] * w),
                   (p1[0] + sx[0] * w, p1[1] + sx[1] * w, p1[2] + sx[2] * w), (p1[0] - sx[0] * w, p1[1] - sx[1] * w, p1[2] - sx[2] * w)]
            flat_quad_into(vp, pts, (1.0, 0.88, 0.55), a)
            npp += 1
        self.tracers = keep
        # --- тени-пятна и полоски здоровья
        vs, vb = [], []
        ns = nb = 0
        cols = (0, 0, 0)
        ents = []
        for e in game.enemies:
            s = e.t['scale']
            ents.append((e.x, e.z, 1.5 * s, 0.5 if not e.dead else max(0.0, 0.5 - e.dying * 0.3)))
        if b is not None:
            ents.append((b.x, b.z, 1.4, 0.5 if not b.dead else max(0.0, 0.5 - b.dying * 0.3)))
        for pk in game.pickups:
            ents.append((pk.x, pk.z, 0.8, 0.35))
        for (ex, ez, sz, al) in ents:
            if al <= 0:
                continue
            flat_quad_into(vs, [(ex - sz, 0.03, ez + sz), (ex + sz, 0.03, ez + sz), (ex + sz, 0.03, ez - sz), (ex - sz, 0.03, ez - sz)],
                           cols, al)
            ns += 1
        for e in game.enemies:
            if e.dead or e.hp >= e.max:
                continue
            s = e.t['scale']
            pct = max(0.0, e.hp / float(e.max))
            c = (e.x, 2.35 * s + 0.1, e.z)
            wd = 0.5 * s
            quad_into(vb, c, right, up, wd + 0.03, 0.06, (0, 0, 0), 0.7)
            nb += 1
            fcol = (0.3 + (1 - pct) * 0.7, 0.2 + pct * 0.7, 0.2)
            cx = (c[0] - right[0] * wd * (1 - pct), c[1], c[2] - right[2] * wd * (1 - pct))
            quad_into(vb, (cx[0], c[1] + 0.001, cx[2]), right, up, wd * pct, 0.04, fcol, 1.0)
            nb += 1
        self.dm_shadow.set(vs, ns)
        self.dm_bars.set(vb, nb)
        self.dm_pa.set(va, na)
        self.dm_pp.set(vp, npp)
        self.dm_pf.set(vf, nf)
        if getattr(self, '_decals_dirty', False):
            self._decals_dirty = False
            vd = []
            for (p, n, sz, rot) in self.decals:
                # базис на плоскости с нормалью n
                a = (0, 1, 0) if abs(n[1]) < 0.9 else (1, 0, 0)
                t1 = _norm((n[1] * a[2] - n[2] * a[1], n[2] * a[0] - n[0] * a[2], n[0] * a[1] - n[1] * a[0]))
                t2 = (n[1] * t1[2] - n[2] * t1[1], n[2] * t1[0] - n[0] * t1[2], n[0] * t1[1] - n[1] * t1[0])
                cr, sr = math.cos(rot), math.sin(rot)
                r1 = (t1[0] * cr + t2[0] * sr, t1[1] * cr + t2[1] * sr, t1[2] * cr + t2[2] * sr)
                r2 = (-t1[0] * sr + t2[0] * cr, -t1[1] * sr + t2[1] * cr, -t1[2] * sr + t2[2] * cr)
                pts = [(p[0] - r1[0] * sz - r2[0] * sz, p[1] - r1[1] * sz - r2[1] * sz, p[2] - r1[2] * sz - r2[2] * sz),
                       (p[0] + r1[0] * sz - r2[0] * sz, p[1] + r1[1] * sz - r2[1] * sz, p[2] + r1[2] * sz - r2[2] * sz),
                       (p[0] + r1[0] * sz + r2[0] * sz, p[1] + r1[1] * sz + r2[1] * sz, p[2] + r1[2] * sz + r2[2] * sz),
                       (p[0] - r1[0] * sz + r2[0] * sz, p[1] - r1[1] * sz + r2[1] * sz, p[2] - r1[2] * sz + r2[2] * sz)]
                flat_quad_into(vd, pts, (1, 1, 1), 0.9) if False else flat_quad_into(vd, pts, (1, 1, 1), 0.9)
            self.dm_decal.set(vd, len(self.decals))
