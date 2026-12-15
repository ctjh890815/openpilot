"""ASURADA spiral boost full-screen countdown HUD (raylib).

Timeline (8.4 s total, matches boost.wav):
  digit 6 (0-1.6 s) + digit 5 (1.6-3.2 s): preparation line
  digits 4,3,2,1 (1 s each): voice countdown
  digit 0 (7.2-8.4 s): explosion sound, fade out, back to normal view
"""
import math
import os
import time

import pyray as rl

from openpilot.system.ui.lib.application import FontWeight, gui_app

STATE_PATH = "/data/asurada_boost_state"
EFFECT_DURATION = 8.4


class AsuradaBoostHud:
  def __init__(self):
    self._font = gui_app.font(FontWeight.DISPLAY)
    self._state = None
    self._start = None
    self._last_poll = 0.0
    self._last_mtime = None

  def _poll_state(self):
    now = time.monotonic()
    if now - self._last_poll < 0.05:
      return
    self._last_poll = now
    try:
      mtime = os.path.getmtime(STATE_PATH)
      if mtime == self._last_mtime:
        return
      self._last_mtime = mtime
      with open(STATE_PATH) as f:
        parts = f.read().split()
      if len(parts) == 2:
        self._state = parts[0]
        self._start = float(parts[1]) if parts[0] == "start" else None
    except (OSError, ValueError):
      self._state, self._start = None, None

  @property
  def active(self):
    self._poll_state()
    if self._state != "start" or self._start is None:
      return False
    return 0 <= time.monotonic() - self._start < EFFECT_DURATION

  def render(self, rect):
    if not self.active:
      return False
    e = time.monotonic() - self._start

    # timeline
    if e < 1.6:
      digit, frac, progress = 6, e / 1.6, 0.0
    elif e < 3.2:
      digit, frac, progress = 5, (e - 1.6) / 1.6, 0.0
    else:
      ce = e - 3.2
      digit = max(0, 4 - int(ce))
      frac = ce - int(ce)
      progress = min(1.0, ce / 4.0)

    # fade in/out
    fade = min(1.0, e / 0.3)
    if e > 7.9:
      fade = min(fade, max(0.0, (EFFECT_DURATION - e) / 0.5))
    a = int(255 * fade)

    cx, cy = rect.x + rect.width / 2, rect.y + rect.height / 2
    r = min(rect.width, rect.height) * 0.46

    rl.draw_rectangle_rec(rect, rl.Color(5, 5, 8, a))
    # steering wheel ring
    rl.draw_ring(rl.Vector2(cx, cy), r + 6, r + 42, 0, 360, 64, rl.Color(34, 38, 54, a))
    rl.draw_ring(rl.Vector2(cx, cy), r + 44, r + 48, 0, 360, 64, rl.Color(150, 160, 175, a))

    # red-orange disc, brighter toward center; charges during preparation
    u = min(1.0, e / 3.2)
    charge = 0.55 + 0.45 * (u * u * (3 - 2 * u))
    steps = 28
    for i in range(steps, 0, -1):
      k = i / steps
      col = rl.Color(int((255 - 55 * k) * charge), int((122 - 90 * k) * charge), int((20 - 12 * k) * charge), a)
      rl.draw_circle(int(cx), int(cy), r * k, col)
    # glow + yellow neon ring
    rl.draw_ring(rl.Vector2(cx, cy), r - 14, r + 10, 0, 360, 64, rl.Color(255, 200, 0, int(a * 0.25)))
    rl.draw_ring(rl.Vector2(cx, cy), r - 5, r + 3, 0, 360, 64, rl.Color(255, 235, 0, a))

    # 24 dot lamps lighting one by one
    lit = progress * 24
    for i in range(24):
      ang = math.radians(-90 + i * 15)
      px, py = cx + (r - 54) * math.cos(ang), cy + (r - 54) * math.sin(ang)
      b = max(0.0, min(1.0, lit - i))
      if b > 0:
        rl.draw_circle(int(px), int(py), 26, rl.Color(int(145 + 40 * b), int(20 + 8 * b), 12, a))
        rl.draw_circle(int(px), int(py), 15, rl.Color(int(160 + 75 * b), int(30 + 40 * b), int(20 + 15 * b), a))
        if b > 0.5:
          rl.draw_circle(int(px) - 4, int(py) - 6, 6, rl.Color(255, 195, 150, a))
      else:
        rl.draw_circle(int(px), int(py), 25, rl.Color(145, 20, 12, a))

    # green segmented ring depleting
    gr = r * 0.49
    remain = max(0.0, 1.0 - progress)
    for i in range(24):
      a0 = -90 + i * 15
      col = rl.Color(115, 225, 90, a) if i / 24 <= remain else rl.Color(72, 92, 46, a)
      rl.draw_ring(rl.Vector2(cx, cy), gr - 34, gr, a0, a0 + 11, 8, col)
    rl.draw_circle(int(cx), int(cy), gr - 38, rl.Color(42, 28, 4, a))
    rl.draw_ring(rl.Vector2(cx, cy), gr - 4, gr + 4, 0, 360, 64, rl.Color(255, 235, 0, a))
    rl.draw_ring(rl.Vector2(cx, cy), gr - 40, gr - 34, 0, 360, 64, rl.Color(255, 235, 0, a))

    # big digit with pop + crossfade into next digit
    pop = 1.0 + 0.10 * math.exp(-frac * 4)
    size = int(r * 0.85 * pop)

    def draw_digit(d, alpha):
      text = str(d)
      w = rl.measure_text_ex(self._font, text, size, 0).x
      rl.draw_text_ex(self._font, text, rl.Vector2(cx - w / 2, cy - size / 2), size, 0,
                      rl.Color(255, 255, 255, int(a * alpha)))

    if e >= 3.2 and digit > 0 and frac > 0.72:
      k = (frac - 0.72) / 0.28
      k = k * k * (3 - 2 * k)
      draw_digit(digit, 1 - k)
      draw_digit(digit - 1, k)
    else:
      draw_digit(digit, 1.0)
    return True
