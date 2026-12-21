"""SPORT countdown HUD v92: silent, 9->0 in 10s, big digit, red urgent 3-0."""
import math, os, time
import pyray as rl
from openpilot.system.ui.lib.application import FontWeight, gui_app
STATE_PATH="/data/asurada_boost_state"; EFFECT_DURATION=10.0
class AsuradaBoostHud:
  def __init__(self):
    self._font=gui_app.font(FontWeight.DISPLAY); self._state=None; self._start=None; self._last_poll=0.0; self._last_mtime=None
  def _poll_state(self):
    now=time.monotonic()
    if now-self._last_poll<0.05: return
    self._last_poll=now
    try:
      mtime=os.path.getmtime(STATE_PATH)
      if mtime==self._last_mtime: return
      self._last_mtime=mtime
      parts=open(STATE_PATH).read().split()
      if len(parts)==2:
        self._state=parts[0]; self._start=float(parts[1]) if parts[0]=="start" else None
    except (OSError,ValueError): self._state,self._start=None,None
  @property
  def active(self):
    self._poll_state()
    return self._state=="start" and self._start is not None and 0<=time.monotonic()-self._start<EFFECT_DURATION
  def render(self,rect):
    if not self.active: return False
    e=time.monotonic()-self._start; digit=max(0,9-int(e)); frac=e-int(e); urgent=digit<=3; pulse=0.0
    if urgent:
      speed={3:2,2:3,1:4,0:2}[digit]; pulse=abs(math.sin(frac*math.pi*speed))
    fade=min(1.0,e/0.3)
    if e>9.6: fade=min(fade,max(0.0,(EFFECT_DURATION-e)/0.4))
    a=int(255*fade)
    cx,cy=rect.x+rect.width/2,rect.y+rect.height/2
    if digit in (2,1): cx+= (4*pulse if int(e*30)%2 else -4*pulse)
    r=min(rect.width,rect.height)*0.45*(1+0.04*pulse if urgent else 1)
    bg=rl.Color(20,6,6,a) if urgent and pulse>0.6 else rl.Color(8,12,20,a)
    rl.draw_rectangle_rec(rect,bg)
    lit=rl.Color(255,int(40+80*pulse),40,a) if urgent else rl.Color(0,220,255,a)
    dim=rl.Color(70,25,25,a) if urgent else rl.Color(40,55,70,a)
    prog=(9-digit+frac)/9 if digit>0 else 1.0
    for i in range(60):
      ang=math.radians(-90+i*6); col=lit if i/60<=prog else dim
      p1=rl.Vector2(cx+r*0.95*math.cos(ang),cy+r*0.95*math.sin(ang)); p2=rl.Vector2(cx+r*math.cos(ang),cy+r*math.sin(ang))
      rl.draw_line_ex(p1,p2,max(3.0,rect.height*0.01),col)
    rl.draw_ring(rl.Vector2(cx,cy),r+8,r+12,0,360,72,lit)
    size=int(min(rect.width,rect.height)*0.85*(1+0.12*pulse if urgent else 1))
    text=str(digit); w=rl.measure_text_ex(self._font,text,size,0).x
    rl.draw_text_ex(self._font,text,rl.Vector2(cx-w/2,cy-size/2),size,0,rl.Color(255,255,255,a))
    return True
