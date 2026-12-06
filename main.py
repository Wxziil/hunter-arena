# -*- coding: utf-8 -*-
"""HUNTER ARENA (Kivy) - шутер от первого лица: волны врагов и дуэль 1 на 1 с ботом.
Запуск на ПК:  python main.py     Сборка APK: см. README.md (buildozer / GitHub Actions)."""
import json
import math
import os

from kivy.config import Config
Config.set('graphics', 'maxfps', '60')
Config.set('graphics', 'depth', '24')
Config.set('graphics', 'multisamples', '4')
Config.set('input', 'mouse', 'mouse,disable_multitouch')
Config.set('kivy', 'exit_on_escape', '0')

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle, Ellipse, Line, RoundedRectangle, Triangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.properties import BooleanProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.widget import Widget

import core
import geo
import sfx
from core import Game, MAPS, W, BOT_NAMES, PRICE, clamp
from gfx import Scene3D

ACCENT = (0.22, 0.82, 1.0, 1)
ORANGE = (1.0, 0.42, 0.17, 1)
GREEN = (0.35, 0.88, 0.54, 1)
RED = (1.0, 0.3, 0.3, 1)
QNAMES = ['НИЗКАЯ', 'СРЕДНЯЯ', 'ВЫСОКАЯ']


def tex_from(spec, repeat=False):
    w, h, b = spec
    t = Texture.create(size=(w, h), colorfmt='rgba')
    t.blit_buffer(b, colorfmt='rgba', bufferfmt='ubyte')
    t.mag_filter = 'linear'
    t.min_filter = 'linear'
    return t


def scope_tex(size=128):
    buf = bytearray(size * size * 4)
    c = (size - 1) / 2.0
    for y in range(size):
        for x in range(size):
            d = math.hypot(x - c, y - c) / c
            a = 0 if d < 0.97 else 255
            i = (y * size + x) * 4
            buf[i + 3] = a
    return size, size, bytes(buf)


class NeonButton(ButtonBehavior, Label):
    active = BooleanProperty(False)

    def __init__(self, accent=ACCENT, **kw):
        kw.setdefault('bold', True)
        kw.setdefault('color', (0.93, 0.96, 1, 1))
        super(NeonButton, self).__init__(**kw)
        self.accent = accent
        with self.canvas.before:
            self._bg = Color(0.03, 0.05, 0.08, 0.78)
            self._rect = RoundedRectangle(radius=[dp(9)])
            self._lc = Color(*accent)
            self._line = Line(width=dp(1.4))
        self.bind(pos=self._upd, size=self._upd, state=self._upd, active=self._upd)
        self._upd()

    def _upd(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._line.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(9))
        a = self.accent
        if self.state == 'down':
            self._bg.rgba = (a[0] * 0.5, a[1] * 0.5, a[2] * 0.5, 0.95)
        elif self.active:
            self._bg.rgba = (a[0] * 0.28, a[1] * 0.28, a[2] * 0.28, 0.92)
        else:
            self._bg.rgba = (0.03, 0.05, 0.08, 0.78)
        self._lc.rgba = a if (self.active or self.state == 'down') else (a[0], a[1], a[2], 0.55)


class Panel(FloatLayout):
    def __init__(self, **kw):
        super(Panel, self).__init__(**kw)
        with self.canvas.before:
            Color(0.02, 0.03, 0.05, 0.82)
            self._r = RoundedRectangle(radius=[dp(14)])
            Color(0.22, 0.82, 1.0, 0.35)
            self._l = Line(width=dp(1.2))
        self.bind(pos=self._u, size=self._u)

    def _u(self, *a):
        self._r.pos = self.pos
        self._r.size = self.size
        self._l.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(14))


def lab(text, size, color=(1, 1, 1, 1), bold=False, halign='center', **kw):
    l = Label(text=text, font_size=size, color=color, bold=bold, halign=halign, valign='middle', **kw)
    l.bind(size=lambda w, s: setattr(w, 'text_size', s))
    return l


class Root(FloatLayout):
    def __init__(self, app, **kw):
        super(Root, self).__init__(**kw)
        self.app = app
        self.game = Game()
        self.set = app.settings
        self.game.set_map(self.set['map'])
        self.game.difficulty = self.set['diff']
        self.scene = Scene3D(self.game, quality=self.set['quality'])
        self.add_widget(self.scene)
        self.audio = sfx.Audio(os.path.join(app.user_data_dir, 'sfx'))
        self.audio.volume = self.set['vol']
        self.audio.start()
        self._audio_try = 0
        # ввод
        self.touches = {}
        self.btns = {}
        self.stick = None
        self.keys = set()
        self.banner_t = 99.0
        self.toast_t = 0.0
        self.over_info = None
        self.shop_open = False
        self.vig = tex_from(geo.tex_vignette())
        self.scope_t = tex_from(scope_tex())
        self.hud = Widget()
        self.add_widget(self.hud)
        self._build_hud_labels()
        self._build_menus()
        self.show_menu('main')
        Window.bind(on_key_down=self.on_key_down, on_key_up=self.on_key_up, size=lambda *a: self.layout())
        self.layout()
        Clock.schedule_interval(self.loop, 0)

    # ------------------------------------------------------------ интерфейс
    @property
    def u(self):
        return max(0.5, Window.height / 360.0)

    def _build_hud_labels(self):
        self.l_hp = lab('100', 22, bold=True, halign='left')
        self.l_hptxt = lab('ЗДОРОВЬЕ', 10, (0.6, 0.67, 0.75, 1), halign='left')
        self.l_ammo = lab('30 / 120', 30, bold=True, halign='right')
        self.l_wname = lab('АВТОМАТ', 11, (0.6, 0.67, 0.75, 1), halign='right')
        self.l_money = lab('', 22, (0.48, 1, 0.6, 1), bold=True, halign='left')
        self.l_top = lab('', 20, bold=True)
        self.l_sub = lab('', 12, (0.6, 0.67, 0.75, 1))
        self.l_score = lab('', 22, bold=True, halign='right')
        self.l_banner = lab('', 44, ACCENT, bold=True)
        self.l_bsub = lab('', 16, (1, 1, 1, 1), bold=True)
        self.l_toast = lab('', 15, (1, 0.85, 0.3, 1), bold=True)
        self.l_hint = lab('', 14, (1, 0.85, 0.3, 1), bold=True)
        self.l_fps = lab('', 10, (0.5, 0.5, 0.5, 1), halign='left')
        self.hud_labels = [self.l_hp, self.l_hptxt, self.l_ammo, self.l_wname, self.l_money, self.l_top, self.l_sub,
                           self.l_score, self.l_banner, self.l_bsub, self.l_toast, self.l_hint, self.l_fps]
        for l in self.hud_labels:
            self.add_widget(l)
        self.btn_labels = {}
        for name in ('fire', 'jump', 'crouch', 'reload', 'scope', 'slot1', 'slot2', 'slot3', 'pause', 'shop', 'sprint'):
            l = lab(name, 12, bold=True)
            self.btn_labels[name] = l
            self.add_widget(l)
        txt = dict(fire='ОГОНЬ', jump='ПРЫЖОК', crouch='ПРИСЕСТЬ', reload='ПЕРЕЗ.', scope='ЗУМ', slot1='1', slot2='2',
                   slot3='3', pause='II', shop='МАГАЗИН', sprint='БЕГ')
        for k, v in txt.items():
            self.btn_labels[k].text = v

    def layout(self, *a):
        Wd, H = Window.width, Window.height
        u = self.u
        self.btns = dict(
            fire=(Wd - 100 * u, 100 * u, 58 * u),
            jump=(Wd - 190 * u, 62 * u, 36 * u),
            crouch=(Wd - 52 * u, 200 * u, 32 * u),
            reload=(Wd - 175 * u, 160 * u, 32 * u),
            scope=(Wd - 250 * u, 125 * u, 30 * u),
            slot1=(Wd - 235 * u, H - 40 * u, 24 * u),
            slot2=(Wd - 180 * u, H - 40 * u, 24 * u),
            slot3=(Wd - 125 * u, H - 40 * u, 24 * u),
            pause=(Wd - 40 * u, H - 40 * u, 22 * u),
            shop=(Wd / 2, 60 * u, 36 * u),
            sprint=(90 * u, 190 * u, 28 * u))
        for k, (x, y, r) in self.btns.items():
            l = self.btn_labels[k]
            l.size = (r * 2, r * 2)
            l.center = (x, y)
            l.font_size = max(8, r * 0.38)
        def put(l, x, y, w, h, fs):
            l.size = (w, h)
            l.pos = (x, y)
            l.font_size = fs
        put(self.l_hptxt, 14 * u, H - 24 * u, 120 * u, 14 * u, 9 * u)
        put(self.l_hp, 14 * u, H - 58 * u, 90 * u, 30 * u, 22 * u)
        put(self.l_top, Wd / 2 - 150 * u, H - 34 * u, 300 * u, 28 * u, 17 * u)
        put(self.l_sub, Wd / 2 - 150 * u, H - 54 * u, 300 * u, 18 * u, 11 * u)
        put(self.l_score, Wd - 300 * u, H - 98 * u, 90 * u, 30 * u, 18 * u)
        put(self.l_wname, Wd - 330 * u, 24 * u + 100 * u + 66 * u, 130 * u, 14 * u, 10 * u)
        put(self.l_ammo, Wd - 330 * u, 24 * u + 100 * u + 30 * u, 130 * u, 36 * u, 28 * u)
        put(self.l_money, 14 * u, H - 250 * u, 140 * u, 28 * u, 20 * u)
        put(self.l_banner, 0, H * 0.62, Wd, 60 * u, 40 * u)
        put(self.l_bsub, 0, H * 0.62 - 26 * u, Wd, 24 * u, 14 * u)
        put(self.l_toast, 0, H * 0.28, Wd, 24 * u, 14 * u)
        put(self.l_hint, 0, H * 0.34, Wd, 24 * u, 13 * u)
        put(self.l_fps, 4, 2, 80, 12, 9)

    def _build_menus(self):
        self.menus = {}
        # --- главное меню
        p = Panel(size_hint=(0.62, 0.88), pos_hint={'right': 0.97, 'center_y': 0.5})
        p.add_widget(lab('HUNTER[color=ff6a2b]ARENA[/color]', dp(34), bold=True, markup=True,
                         size_hint=(1, 0.14), pos_hint={'x': 0, 'top': 0.99}))
        p.add_widget(lab('ШУТЕР ОТ ПЕРВОГО ЛИЦА · 3D · ВОЛНЫ И ДУЭЛЬ', dp(10), (0.22, 0.82, 1, 1),
                         size_hint=(1, 0.05), pos_hint={'x': 0, 'top': 0.86}))
        b1 = NeonButton(text='ОДИНОЧНАЯ ИГРА · ВОЛНЫ', font_size=dp(15), size_hint=(0.9, 0.13),
                        pos_hint={'center_x': 0.5, 'top': 0.80}, accent=ORANGE)
        b1.bind(on_release=lambda *a: self.start_wave())
        b2 = NeonButton(text='ДУЭЛЬ 1 НА 1 С БОТОМ', font_size=dp(15), size_hint=(0.9, 0.13),
                        pos_hint={'center_x': 0.5, 'top': 0.65})
        b2.bind(on_release=lambda *a: self.start_duel())
        p.add_widget(b1)
        p.add_widget(b2)
        p.add_widget(lab('КАРТА', dp(10), (0.6, 0.67, 0.75, 1), size_hint=(0.9, 0.04), pos_hint={'center_x': 0.5, 'top': 0.50}))
        self.map_btns = []
        for i, M in enumerate(MAPS):
            b = NeonButton(text=M['name'], font_size=dp(10), size_hint=(0.29, 0.1),
                           pos_hint={'x': 0.04 + (i % 3) * 0.32, 'top': 0.45 - (i // 3) * 0.115},
                           accent=_hex4(M['glow']))
            b.bind(on_release=lambda w, i=i: self.pick_map(i))
            self.map_btns.append(b)
            p.add_widget(b)
        self.b_diff = NeonButton(text='', font_size=dp(11), size_hint=(0.44, 0.1), pos_hint={'x': 0.04, 'top': 0.21})
        self.b_diff.bind(on_release=lambda *a: self.cycle_diff())
        self.b_q = NeonButton(text='', font_size=dp(11), size_hint=(0.44, 0.1), pos_hint={'x': 0.52, 'top': 0.21})
        self.b_q.bind(on_release=lambda *a: self.cycle_quality())
        p.add_widget(self.b_diff)
        p.add_widget(self.b_q)
        self.sl_sens = Slider(min=0.4, max=2.5, value=self.set['sens'], size_hint=(0.44, 0.08), pos_hint={'x': 0.04, 'top': 0.095})
        self.sl_sens.bind(value=lambda w, v: self.set.__setitem__('sens', v))
        self.sl_sens.bind(on_touch_up=lambda *a: self.app.save_settings())
        p.add_widget(self.sl_sens)
        p.add_widget(lab('ЧУВСТВИТЕЛЬНОСТЬ', dp(9), (0.6, 0.67, 0.75, 1), size_hint=(0.44, 0.03), pos_hint={'x': 0.04, 'top': 0.115}))
        self.sl_vol = Slider(min=0, max=1, value=self.set['vol'], size_hint=(0.44, 0.08), pos_hint={'x': 0.52, 'top': 0.095})
        self.sl_vol.bind(value=lambda w, v: (self.set.__setitem__('vol', v), setattr(self.audio, 'volume', v)))
        self.sl_vol.bind(on_touch_up=lambda *a: self.app.save_settings())
        p.add_widget(self.sl_vol)
        p.add_widget(lab('ГРОМКОСТЬ', dp(9), (0.6, 0.67, 0.75, 1), size_hint=(0.44, 0.03), pos_hint={'x': 0.52, 'top': 0.115}))
        self.menus['main'] = p
        # --- пауза
        p = Panel(size_hint=(0.4, 0.7), pos_hint={'center_x': 0.5, 'center_y': 0.5})
        p.add_widget(lab('ПАУЗА', dp(26), bold=True, size_hint=(1, 0.2), pos_hint={'top': 0.98}))
        for i, (t, f, ac) in enumerate((('ПРОДОЛЖИТЬ', self.resume, ACCENT), ('ЗАНОВО', self.restart, ORANGE), ('В МЕНЮ', self.to_menu, ACCENT))):
            b = NeonButton(text=t, font_size=dp(14), size_hint=(0.86, 0.17), pos_hint={'center_x': 0.5, 'top': 0.74 - i * 0.22}, accent=ac)
            b.bind(on_release=lambda w, f=f: f())
            p.add_widget(b)
        self.menus['pause'] = p
        # --- конец игры
        p = Panel(size_hint=(0.46, 0.76), pos_hint={'center_x': 0.5, 'center_y': 0.5})
        self.l_over_t = lab('', dp(26), bold=True, size_hint=(1, 0.2), pos_hint={'top': 0.98})
        self.l_over_s = lab('', dp(13), size_hint=(0.9, 0.3), pos_hint={'center_x': 0.5, 'top': 0.76})
        p.add_widget(self.l_over_t)
        p.add_widget(self.l_over_s)
        b = NeonButton(text='ЕЩЁ РАЗ', font_size=dp(14), size_hint=(0.86, 0.14), pos_hint={'center_x': 0.5, 'top': 0.42}, accent=ORANGE)
        b.bind(on_release=lambda *a: self.restart())
        p.add_widget(b)
        b = NeonButton(text='В МЕНЮ', font_size=dp(14), size_hint=(0.86, 0.14), pos_hint={'center_x': 0.5, 'top': 0.24})
        b.bind(on_release=lambda *a: self.to_menu())
        p.add_widget(b)
        self.menus['over'] = p
        # --- магазин
        p = Panel(size_hint=(0.5, 0.8), pos_hint={'center_x': 0.5, 'center_y': 0.5})
        p.add_widget(lab('МАГАЗИН', dp(22), bold=True, size_hint=(1, 0.14), pos_hint={'top': 0.99}))
        self.shop_btns = {}
        for i, wi in enumerate((3, 1, 0, 4)):
            b = NeonButton(text='%s  $%d' % (W[wi]['name'], PRICE[wi]), font_size=dp(13), size_hint=(0.86, 0.15),
                           pos_hint={'center_x': 0.5, 'top': 0.82 - i * 0.18}, accent=ORANGE)
            b.bind(on_release=lambda w, wi=wi: self.buy(wi))
            self.shop_btns[wi] = b
            p.add_widget(b)
        b = NeonButton(text='ЗАКРЫТЬ', font_size=dp(12), size_hint=(0.5, 0.1), pos_hint={'center_x': 0.5, 'top': 0.1})
        b.bind(on_release=lambda *a: self.toggle_shop(False))
        p.add_widget(b)
        self.menus['shop'] = p
        self.sync_menu_buttons()

    def _hex4(self, n):
        return _hex4(n)

    def sync_menu_buttons(self):
        for i, b in enumerate(self.map_btns):
            b.active = (i == self.set['map'])
        self.b_diff.text = 'БОТ: ' + BOT_NAMES[self.set['diff']]
        self.b_q.text = 'ГРАФИКА: ' + QNAMES[self.set['quality']]

    def show_menu(self, name):
        for k, m in self.menus.items():
            if m.parent:
                self.remove_widget(m)
        self.cur_menu = name
        if name:
            self.add_widget(self.menus[name])

    # ------------------------------------------------------------ действия
    def play_snd(self, n, v=1.0):
        self.audio.play(n, v)

    def pick_map(self, i):
        self.set['map'] = i
        self.game.set_map(i)
        self.scene.rebuild_map()
        self.sync_menu_buttons()
        self.app.save_settings()
        self.play_snd('ui')

    def cycle_diff(self):
        self.set['diff'] = (self.set['diff'] + 1) % 4
        self.sync_menu_buttons()
        self.app.save_settings()
        self.play_snd('ui')

    def cycle_quality(self):
        self.set['quality'] = (self.set['quality'] + 1) % 3
        self.scene.quality = self.set['quality']
        self.scene.cap = (90, 200, 380)[self.set['quality']]
        self.scene.rebuild_map()
        self.sync_menu_buttons()
        self.app.save_settings()
        self.play_snd('ui')

    def _begin(self):
        self.show_menu(None)
        self.touches.clear()
        self.stick = None
        self.game.in_fire = False
        self.game.in_mx = self.game.in_my = 0
        self.game.in_crouch = False
        self.game.in_sprint = False
        self.shop_open = False
        self.scene.rebuild_map()
        self.scene.vm.cur = -1

    def start_wave(self):
        self.mode_start = 'wave'
        self.game.start_wave_mode(self.set['map'])
        self._begin()

    def start_duel(self):
        self.mode_start = 'duel'
        self.game.start_duel(self.set['map'], self.set['diff'])
        self._begin()

    def restart(self):
        if getattr(self, 'mode_start', 'wave') == 'duel':
            self.start_duel()
        else:
            self.start_wave()

    def pause(self):
        if self.game.state == 'play':
            self.game.state = 'pause'
            self.game.in_fire = False
            self.show_menu('pause')

    def resume(self):
        if self.game.state == 'pause':
            self.game.state = 'play'
            self.show_menu(None)

    def to_menu(self):
        g = self.game
        g.state = 'menu'
        g.mode = 'menu'
        g.enemies = []
        g.projectiles = []
        g.pickups = []
        g.bot = None
        g.P.dead = False
        self.show_menu('main')

    def toggle_shop(self, on):
        self.shop_open = on and self.game.can_shop()
        if self.shop_open:
            self.show_menu('shop')
            self.game.in_fire = False
        else:
            self.show_menu(None)

    def buy(self, wi):
        if self.game.buy(wi):
            self.toggle_shop(False)

    # ------------------------------------------------------------ ввод
    def hit_btn(self, x, y):
        g = self.game
        for k, (bx, by, r) in self.btns.items():
            if k == 'scope' and g.cur != 4:
                continue
            if k == 'shop' and not g.can_shop():
                continue
            if (x - bx) ** 2 + (y - by) ** 2 <= (r * 1.15) ** 2:
                return k
        return None

    def on_touch_down(self, touch):
        if self.game.state != 'play' or self.shop_open:
            return super(Root, self).on_touch_down(touch)
        x, y = touch.pos
        b = self.hit_btn(x, y)
        g = self.game
        if b:
            self.touches[touch.uid] = ('btn', b)
            if b == 'fire':
                g.in_fire = True
            elif b == 'jump':
                g.jump()
            elif b == 'crouch':
                g.in_crouch = not g.in_crouch
            elif b == 'reload':
                g.start_reload()
            elif b == 'scope':
                g.toggle_scope()
            elif b == 'slot1':
                g.press_slot(0)
            elif b == 'slot2':
                g.press_slot(1)
            elif b == 'slot3':
                g.press_slot(2)
            elif b == 'pause':
                self.pause()
            elif b == 'shop':
                self.toggle_shop(True)
            elif b == 'sprint':
                g.in_sprint = not g.in_sprint
            return True
        if x < Window.width * 0.42 and self.stick is None:
            self.stick = (touch.uid, x, y)
            self.touches[touch.uid] = ('stick',)
        else:
            self.touches[touch.uid] = ('look', x, y)
        return True

    def on_touch_move(self, touch):
        t = self.touches.get(touch.uid)
        if not t or self.game.state != 'play':
            return super(Root, self).on_touch_move(touch)
        if t[0] == 'look':
            dx, dy = touch.x - t[1], touch.y - t[2]
            self.touches[touch.uid] = ('look', touch.x, touch.y)
            k = 0.0042 * self.set['sens'] * (self.u / 1.0) ** 0.0
            self.game.look(dx * k, -dy * k)
        elif t[0] == 'stick' and self.stick:
            R = 55 * self.u
            dx, dy = touch.x - self.stick[1], touch.y - self.stick[2]
            l = math.hypot(dx, dy)
            if l > R:
                dx, dy = dx / l * R, dy / l * R
            self.game.in_mx = dx / R
            self.game.in_my = dy / R
            self.stick_now = (touch.x, touch.y)
        return True

    def on_touch_up(self, touch):
        t = self.touches.pop(touch.uid, None)
        if not t:
            return super(Root, self).on_touch_up(touch)
        if t[0] == 'btn' and t[1] == 'fire':
            self.game.in_fire = False
        elif t[0] == 'stick':
            self.stick = None
            self.game.in_mx = self.game.in_my = 0
        return True

    KEYMAP = {119: 'w', 97: 'a', 115: 's', 100: 'd', 273: 'up', 274: 'down', 275: 'right', 276: 'left'}

    def on_key_down(self, win, key, scancode=None, codepoint=None, modifiers=None, *a):
        g = self.game
        if key == 27:
            if g.state == 'play':
                self.pause()
            elif g.state == 'pause':
                self.resume()
            return True
        if g.state != 'play':
            return False
        self.keys.add(key)
        if key == 32:
            g.jump()
        elif key == 114:
            g.start_reload()
        elif key in (49, 50, 51):
            g.press_slot(key - 49)
        elif key == 98 and g.can_shop():
            self.toggle_shop(not self.shop_open)
        elif key == 122:
            g.toggle_scope()
        elif key == 99:
            g.in_crouch = not g.in_crouch
        elif key == 102:
            g.in_fire = True
        return False

    def on_key_up(self, win, key, *a):
        self.keys.discard(key)
        if key == 102:
            self.game.in_fire = False
        return False

    def keyboard_move(self):
        k = self.keys
        mx = (1 if 100 in k else 0) - (1 if 97 in k else 0)
        my = (1 if 119 in k else 0) - (1 if 115 in k else 0)
        if mx or my:
            self.game.in_mx, self.game.in_my = mx, my
        elif self.stick is None:
            self.game.in_mx = self.game.in_my = 0
        self.game.in_sprint = self.game.in_sprint or (304 in k or 303 in k)
        yaw = (1 if 276 in k else 0) - (1 if 275 in k else 0)
        pit = (1 if 273 in k else 0) - (1 if 274 in k else 0)
        if yaw or pit:
            self.game.look(-yaw * 0.04, -pit * 0.03)

    # ------------------------------------------------------------ цикл
    def banner(self, title, sub, kind):
        col = {'info': ACCENT, 'win': GREEN, 'lose': RED}.get(kind, ACCENT)
        self.l_banner.text = title
        self.l_banner.color = col
        self.l_bsub.text = sub
        self.banner_t = 0.0
        self.play_snd({'info': 'wave', 'win': 'win', 'lose': 'lose'}.get(kind, 'wave'))

    def toast(self, text):
        self.l_toast.text = text
        self.toast_t = 2.2

    def dispatch_events(self, events):
        g = self.game
        for e in events:
            k = e[0]
            if k == 'fire':
                self.play_snd({0: 'ak', 1: 'shotgun', 3: 'deagle', 4: 'awp'}.get(e[1], 'ak'))
            elif k == 'knife':
                self.play_snd('knife')
            elif k == 'hitmark':
                self.play_snd('head' if e[1] else 'hit', 0.8)
            elif k == 'enemy_die' or k == 'bot_die':
                self.play_snd('die', 0.8)
            elif k == 'hurt':
                self.play_snd('hurt')
            elif k in ('reload', 'reload_done', 'dry', 'jump', 'deny', 'buy', 'go', 'scope', 'melee', 'enemy_shot'):
                self.play_snd(k, 0.7)
            elif k == 'pickup':
                self.play_snd('pickup')
            elif k == 'bot_shot':
                d = math.hypot(e[2] - g.P.x, e[3] - g.P.z)
                self.play_snd({0: 'ak', 1: 'shotgun', 3: 'deagle', 4: 'awp'}.get(e[1], 'deagle'), clamp(1 - d / 45, 0.08, 1) * 0.6)
            elif k == 'banner':
                self.banner(e[1], e[2], e[3])
            elif k == 'toast':
                self.toast(e[1])
            elif k == 'over':
                self.finish(e[1])
        self.scene.handle_events(events)

    def finish(self, info):
        if info['mode'] == 'wave':
            self.l_over_t.text = 'ВЫ ПОГИБЛИ'
            self.l_over_t.color = RED
            self.l_over_s.text = 'Волна: %d\nУбито: %d\nОчки: %d\nРекорд: %d' % (info['wave'], info['kills'], info['score'], info['best'])
        else:
            win = info['win']
            self.l_over_t.text = 'ПОБЕДА' if win else 'ПОРАЖЕНИЕ'
            self.l_over_t.color = GREEN if win else RED
            self.l_over_s.text = 'Счёт %d : %d\nСложность бота: %s' % (info['me'], info['bot'], BOT_NAMES[self.game.difficulty])
        self.show_menu('over')

    def loop(self, dt):
        g = self.game
        if self.audio.ready == 'gen':
            self.audio.load()
        dt = min(dt, 0.1)
        if g.state == 'play':
            self.keyboard_move()
            g.update(dt)
            if self.shop_open and not g.can_shop():
                self.toggle_shop(False)
        self.dispatch_events(g.pop_events())
        self.scene.render(dt, menu=(g.state == 'menu'))
        self.update_hud(dt)

    # ------------------------------------------------------------ HUD
    def update_hud(self, dt):
        g = self.game
        P = g.P
        playing = g.state in ('play', 'pause', 'over') and g.mode != 'menu'
        for l in self.hud_labels:
            l.opacity = 1 if playing else 0
        for k, l in self.btn_labels.items():
            vis = playing and g.state == 'play' and not self.shop_open
            if k == 'scope' and g.cur != 4:
                vis = False
            if k == 'shop' and not g.can_shop():
                vis = False
            l.opacity = 1 if vis else 0
        self.hud.canvas.clear()
        if not playing:
            return
        u = self.u
        Wd, H = Window.width, Window.height
        cv = self.hud.canvas
        with cv:
            # виньетка + урон
            Color(0, 0, 0, 0.55)
            Rectangle(texture=self.vig, pos=(0, 0), size=(Wd, H))
            if P.hurt > 0 or P.hp < 30:
                pulse = 0.25 + 0.2 * math.sin(g.time * 6) if (P.hp < 30 and not P.dead) else 0
                Color(1, 0.05, 0.05, min(0.9, P.hurt * 0.8 + pulse))
                Rectangle(texture=self.vig, pos=(0, 0), size=(Wd, H))
            # прицел-снайпер
            if P.scope:
                s = H
                Color(0, 0, 0, 1)
                Rectangle(texture=self.scope_t, pos=(Wd / 2 - s / 2, 0), size=(s, s))
                Rectangle(pos=(0, 0), size=(Wd / 2 - s / 2, H))
                Rectangle(pos=(Wd / 2 + s / 2, 0), size=(Wd / 2 - s / 2, H))
                Line(points=[Wd / 2 - s * 0.48, H / 2, Wd / 2 + s * 0.48, H / 2], width=1)
                Line(points=[Wd / 2, H / 2 - s * 0.48, Wd / 2, H / 2 + s * 0.48], width=1)
            else:
                self.draw_cross(Wd / 2, H / 2, u)
            # полоса здоровья
            hp = clamp(P.hp / 100.0, 0, 1)
            Color(1, 1, 1, 0.12)
            Rectangle(pos=(14 * u, H - 34 * u + 0), size=(120 * u, 8 * u))
            Color(*(GREEN if hp > 0.5 else (1, 0.8, 0.2, 1) if hp > 0.25 else RED))
            Rectangle(pos=(14 * u, H - 34 * u), size=(120 * u * hp, 8 * u))
            self.draw_radar(14 * u + 42 * u, H - 100 * u - 42 * u, 42 * u)
            # кнопки управления
            if g.state == 'play' and not self.shop_open:
                for k, (bx, by, r) in self.btns.items():
                    if k == 'scope' and g.cur != 4:
                        continue
                    if k == 'shop' and not g.can_shop():
                        continue
                    on = (k == 'crouch' and g.in_crouch) or (k == 'sprint' and g.in_sprint) or (k == 'fire' and g.in_fire)
                    if k.startswith('slot') and g.slot_weapon(int(k[-1]) - 1) == g.cur:
                        on = True
                    Color(1, 0.42, 0.17, 0.45 if on else 0.18) if k == 'fire' else Color(0.22, 0.82, 1, 0.4 if on else 0.14)
                    Ellipse(pos=(bx - r, by - r), size=(2 * r, 2 * r))
                    Color(1, 1, 1, 0.35)
                    Line(circle=(bx, by, r), width=1.2)
                if self.stick:
                    sx, sy = self.stick[1], self.stick[2]
                    Color(1, 1, 1, 0.12)
                    Ellipse(pos=(sx - 55 * u, sy - 55 * u), size=(110 * u, 110 * u))
                    nx, ny = getattr(self, 'stick_now', (sx, sy))
                    l = math.hypot(nx - sx, ny - sy)
                    if l > 55 * u:
                        nx, ny = sx + (nx - sx) / l * 55 * u, sy + (ny - sy) / l * 55 * u
                    Color(1, 1, 1, 0.35)
                    Ellipse(pos=(nx - 24 * u, ny - 24 * u), size=(48 * u, 48 * u))
        # тексты
        self.l_hp.text = str(int(math.ceil(P.hp)))
        if g.cur == 2:
            self.l_ammo.text = ''
        else:
            self.l_ammo.text = '%d / %d' % (g.ammo[g.cur], g.res[g.cur])
        self.l_ammo.color = RED if (g.cur != 2 and g.ammo[g.cur] <= max(1, W[g.cur]['mag'] // 4)) else (1, 1, 1, 1)
        self.l_wname.text = W[g.cur]['name'] + ('  [ПЕРЕЗАРЯДКА]' if P.reload > 0 else '')
        self.l_money.text = '$%d' % g.money
        if g.mode == 'wave':
            left = len([e for e in g.enemies if not e.dead]) + len(g.wave['queue'])
            self.l_top.text = 'ВОЛНА %d' % g.wave['n'] if g.wave['n'] else 'ПРИГОТОВЬТЕСЬ'
            self.l_sub.text = 'ВРАГОВ: %d' % left
            self.l_score.text = str(g.score)
            self.l_hint.text = ''
        elif g.mode == 'duel':
            d = g.duel
            self.l_top.text = 'ВЫ %d : %d БОТ' % (g.my_kills, g.bot.kills)
            self.l_sub.text = 'РАУНД %d · ДО %d ПОБЕД' % (d['round'], d['wins'])
            self.l_score.text = ''
            self.l_hint.text = ('ПОКУПКА: %.0f с — жми МАГАЗИН' % d['buy_t']) if g.can_shop() else ''
        # баннер/тост
        if self.banner_t < 2.4:
            self.banner_t += dt
            t = self.banner_t
            a = min(1.0, t / 0.2) * (1.0 if t < 1.9 else max(0.0, (2.4 - t) / 0.5))
            self.l_banner.opacity = a
            self.l_bsub.opacity = a
        else:
            self.l_banner.opacity = 0
            self.l_bsub.opacity = 0
        if self.toast_t > 0:
            self.toast_t -= dt
            self.l_toast.opacity = min(1.0, self.toast_t)
        else:
            self.l_toast.opacity = 0
        if self.shop_open:
            for wi, b in self.shop_btns.items():
                b.active = g.own[wi]

    def draw_cross(self, cx, cy, u):
        g = self.game
        P = g.P
        sp = 4 * u + clamp(P.speed / 6.0, 0, 1.5) * 4 * u + P.kick * 120 * u
        if g.cur == 4:
            sp += 10 * u
        ln = 7 * u
        hit = g.hit_t > 0
        for (col, wd) in (((0, 0, 0, 0.8), 3.2), ((0.3, 1, 0.5, 1), 1.6)):
            Color(*col)
            Line(points=[cx - sp - ln, cy, cx - sp, cy], width=wd)
            Line(points=[cx + sp, cy, cx + sp + ln, cy], width=wd)
            Line(points=[cx, cy - sp - ln, cx, cy - sp], width=wd)
            Line(points=[cx, cy + sp, cx, cy + sp + ln], width=wd)
        if hit:
            Color(*(RED if g.hit_head else (1, 1, 1, 1)))
            m = 10 * u
            Line(points=[cx - m, cy - m, cx - m * 0.4, cy - m * 0.4], width=2)
            Line(points=[cx + m, cy - m, cx + m * 0.4, cy - m * 0.4], width=2)
            Line(points=[cx - m, cy + m, cx - m * 0.4, cy + m * 0.4], width=2)
            Line(points=[cx + m, cy + m, cx + m * 0.4, cy + m * 0.4], width=2)

    def draw_radar(self, cx, cy, R):
        g = self.game
        P = g.P
        Color(0.02, 0.04, 0.07, 0.6)
        Ellipse(pos=(cx - R, cy - R), size=(2 * R, 2 * R))
        Color(0.22, 0.82, 1, 0.5)
        Line(circle=(cx, cy, R), width=1.2)
        sy, cyw = math.sin(P.yaw), math.cos(P.yaw)
        rng = 28.0

        def dot(x, z, col, s):
            rx, rz = x - P.x, z - P.z
            sx = rx * cyw - rz * sy
            sz = -rx * sy - rz * cyw
            d = math.hypot(sx, sz)
            if d > rng:
                sx, sz = sx / d * rng, sz / d * rng
            px, py = cx + sx / rng * R * 0.95, cy + sz / rng * R * 0.95
            Color(*col)
            Ellipse(pos=(px - s, py - s), size=(2 * s, 2 * s))
        for e in g.enemies:
            if not e.dead:
                dot(e.x, e.z, (1, 0.3, 0.25, 1), 2.6 * self.u)
        if g.bot and not g.bot.dead:
            dot(g.bot.x, g.bot.z, (0.3, 0.7, 1, 1), 3 * self.u)
        for pk in g.pickups:
            dot(pk.x, pk.z, (0.4, 1, 0.5, 1) if pk.kind == 'hp' else (1, 0.7, 0.25, 1), 2 * self.u)
        Color(1, 1, 1, 1)
        s = 3.5 * self.u
        Triangle(points=[cx, cy + s * 1.4, cx - s, cy - s, cx + s, cy - s])


def _hex4(n):
    r, g, b = core.hexrgb(n)
    return (r, g, b, 1)


class HunterArenaApp(App):
    title = 'Hunter Arena'

    def build(self):
        self.settings = dict(map=0, diff=1, quality=1, sens=1.0, vol=0.8)
        self.path = os.path.join(self.user_data_dir, 'settings.json')
        try:
            with open(self.path) as f:
                self.settings.update(json.load(f))
        except Exception:
            pass
        self.settings['map'] = int(self.settings['map']) % len(MAPS)
        self.root_w = Root(self)
        return self.root_w

    def save_settings(self):
        try:
            with open(self.path, 'w') as f:
                json.dump(self.settings, f)
        except Exception:
            pass

    def on_pause(self):
        try:
            self.root_w.pause()
        except Exception:
            pass
        return True

    def on_resume(self):
        try:
            Clock.schedule_once(lambda dt: self.root_w.scene.rebuild_textures(), 0.2)
        except Exception:
            pass

    def on_stop(self):
        self.save_settings()


if __name__ == '__main__':
    HunterArenaApp().run()
