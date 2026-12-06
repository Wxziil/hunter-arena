# -*- coding: utf-8 -*-
"""Звуки синтезируются в WAV при первом запуске (без внешних файлов) и играются через Kivy SoundLoader."""
import math
import os
import random
import struct
import threading
import wave

SR = 22050


def _env(n, atk=0.002, dec=6.0):
    a = max(1, int(atk * SR))
    return [min(1.0, i / a) * math.exp(-dec * i / n) for i in range(n)]


def noise(dur, vol, cutoff, dec=7.0):
    n = int(dur * SR)
    k = min(1.0, 2 * math.pi * cutoff / SR)
    y = 0.0
    env = _env(n, 0.001, dec)
    out = []
    for i in range(n):
        y += k * ((random.random() * 2 - 1) - y)
        out.append(y * env[i] * vol * 2.2)
    return out


def tone(f0, f1, dur, vol, kind='sine', dec=5.0):
    n = int(dur * SR)
    env = _env(n, 0.003, dec)
    ph = 0.0
    out = []
    for i in range(n):
        f = f0 + (f1 - f0) * i / n
        ph += 2 * math.pi * f / SR
        if kind == 'square':
            s = 1.0 if math.sin(ph) >= 0 else -1.0
        elif kind == 'saw':
            s = ((ph / math.pi) % 2.0) - 1.0
        elif kind == 'tri':
            s = 2 * abs(((ph / (2 * math.pi)) % 1.0) * 2 - 1) - 1
        else:
            s = math.sin(ph)
        out.append(s * env[i] * vol)
    return out


def mixl(*ls):
    n = max(len(l) for l in ls)
    o = [0.0] * n
    for l in ls:
        for i, v in enumerate(l):
            o[i] += v
    return o


def delay(l, t, g=1.0):
    return [0.0] * int(t * SR) + [v * g for v in l]


def tail(l, t=0.18, g=0.35):
    """дешёвая реверберация (пара эхо)"""
    return mixl(l, delay(l, t * 0.5, g * 0.7), delay(l, t, g * 0.45))


SOUNDS = {
    'ak': lambda: mixl(noise(0.11, 0.5, 2600), tone(170, 50, 0.1, 0.45, 'saw', 9)),
    'shotgun': lambda: tail(mixl(noise(0.3, 0.7, 1500, 6), tone(110, 38, 0.22, 0.55, 'saw', 6)), 0.12, 0.3),
    'deagle': lambda: tail(mixl(noise(0.18, 0.65, 1900, 8), tone(130, 45, 0.16, 0.6, 'square', 8)), 0.14, 0.3),
    'awp': lambda: tail(mixl(noise(0.4, 0.8, 1100, 5), tone(90, 28, 0.35, 0.7, 'saw', 5)), 0.25, 0.45),
    'knife': lambda: noise(0.16, 0.3, 3800, 14),
    'hit': lambda: tone(900, 500, 0.06, 0.35, 'tri', 25),
    'head': lambda: mixl(tone(1500, 900, 0.07, 0.35, 'tri', 22), tone(2400, 1800, 0.09, 0.2, 'sine', 20)),
    'die': lambda: mixl(tone(220, 40, 0.3, 0.4, 'saw', 7), noise(0.25, 0.35, 900, 8)),
    'hurt': lambda: mixl(tone(120, 60, 0.18, 0.5, 'saw', 9), noise(0.18, 0.4, 500, 10)),
    'reload': lambda: mixl(tone(500, 300, 0.08, 0.25, 'sine', 20), delay(tone(300, 500, 0.08, 0.25, 'sine', 20), 0.25)),
    'reload_done': lambda: tone(700, 900, 0.07, 0.3, 'sine', 18),
    'dry': lambda: tone(180, 120, 0.05, 0.3, 'square', 30),
    'pickup': lambda: mixl(tone(600, 1200, 0.16, 0.3, 'tri', 10)),
    'buy': lambda: mixl(tone(700, 1100, 0.1, 0.3, 'tri', 12), delay(tone(1100, 1500, 0.12, 0.3, 'tri', 12), 0.08)),
    'deny': lambda: tone(180, 120, 0.12, 0.35, 'square', 12),
    'jump': lambda: tone(200, 380, 0.08, 0.2, 'tri', 14),
    'scope': lambda: mixl(noise(0.05, 0.15, 3000, 20), tone(900, 1300, 0.05, 0.12, 'sine', 20)),
    'ui': lambda: tone(700, 900, 0.05, 0.25, 'tri', 25),
    'wave': lambda: mixl(tone(300, 600, 0.3, 0.3, 'tri', 5)),
    'win': lambda: mixl(tone(400, 800, 0.3, 0.3, 'tri', 5), delay(tone(600, 1200, 0.4, 0.3, 'tri', 5), 0.18)),
    'lose': lambda: tone(320, 140, 0.55, 0.35, 'tri', 4),
    'go': lambda: tone(500, 900, 0.15, 0.3, 'tri', 10),
    'enemy_shot': lambda: tone(900, 400, 0.12, 0.25, 'tri', 12),
    'melee': lambda: mixl(noise(0.12, 0.4, 700, 14), tone(150, 80, 0.1, 0.3, 'saw', 12)),
}


def write_wav(path, samples):
    peak = max(0.001, max(abs(s) for s in samples))
    k = 30000.0 / peak if peak > 1.0 else 30000.0
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b''.join(struct.pack('<h', int(max(-1.0, min(1.0, s)) * 30000)) for s in samples))


class Audio(object):
    POOL = 3

    def __init__(self, folder):
        self.folder = folder
        self.pool = {}
        self.idx = {}
        self.ready = False
        self.volume = 1.0
        self.on = True

    def start(self):
        t = threading.Thread(target=self._gen)
        t.daemon = True
        t.start()

    def _gen(self):
        try:
            os.makedirs(self.folder, exist_ok=True)
            for name, fn in SOUNDS.items():
                p = os.path.join(self.folder, name + '_v1.wav')
                if not os.path.exists(p):
                    write_wav(p, fn())
        except Exception:
            return
        self.ready = 'gen'

    def load(self):
        """вызывать из главного потока, когда файлы готовы"""
        if self.ready != 'gen':
            return False
        try:
            from kivy.core.audio import SoundLoader
            for name in SOUNDS:
                p = os.path.join(self.folder, name + '_v1.wav')
                lst = []
                for _ in range(self.POOL):
                    s = SoundLoader.load(p)
                    if s is not None:
                        lst.append(s)
                self.pool[name] = lst
                self.idx[name] = 0
            self.ready = True
        except Exception:
            self.ready = False
        return self.ready is True

    def play(self, name, vol=1.0):
        if not self.on or self.ready is not True:
            return
        lst = self.pool.get(name)
        if not lst:
            return
        i = self.idx[name] = (self.idx[name] + 1) % len(lst)
        s = lst[i]
        try:
            s.volume = max(0.0, min(1.0, vol * self.volume))
            s.stop()
            s.play()
        except Exception:
            pass
