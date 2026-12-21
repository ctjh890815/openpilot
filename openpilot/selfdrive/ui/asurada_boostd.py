"""ASURADA spiral boost effect daemon (EV6 SPORT countdown).

Watches DRIVE_MODE (CAN 0x478) and triggers the full-screen countdown HUD
plus boost.wav when the driver switches into SPORT. Switching out of SPORT
(ECO/NORMAL/...) or an openpilot warning cancels immediately.

State is shared with the UI through a small state file (no Param key
registration / C++ rebuild needed):
  /data/asurada_boost_state  ->  "start <monotonic>" or "cancel <monotonic>"
"""
import os
import time
import wave

import numpy as np

from openpilot.cereal import log, messaging
from openpilot.common.basedir import BASEDIR
from openpilot.common.swaglog import cloudlog
from openpilot.system import micd

STATE_PATH = "/data/asurada_boost_state"
DEBUG_LOG = "/data/boost_debug.log"
DRIVE_MODE_ADDR = 0x478  # 1144
MODE_SPORT = 3
EFFECT_DURATION = 10.0
RETRIGGER_COOLDOWN = 1.0
SAMPLE_RATE = 48000

AudibleAlert = log.SelfdriveState.AudibleAlert
WARNING_ALERTS = {AudibleAlert.warningSoft, AudibleAlert.warningImmediate, AudibleAlert.promptRepeat}


def debug_log(msg: str):
  try:
    with open(DEBUG_LOG, "a") as f:
      f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
  except OSError:
    pass


def write_state(state: str):
  tmp = STATE_PATH + ".tmp"
  try:
    with open(tmp, "w") as f:
      f.write(f"{state} {time.monotonic():.3f}")
    os.replace(tmp, STATE_PATH)
  except OSError:
    cloudlog.exception("asurada_boost: failed to write state file")


class BoostPlayer:
  """Plays boost.wav through sounddevice, cancellable with a short fade."""

  def __init__(self):
    path = BASEDIR + "/openpilot/selfdrive/assets/sounds/boost.wav"
    with wave.open(path, "r") as wf:
      assert wf.getnchannels() == 1 and wf.getsampwidth() == 2 and wf.getframerate() == SAMPLE_RATE
      self.data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    self.pos = len(self.data)  # idle
    self.fade = 1.0
    self.fading = False
    self.stream = None

  def start(self):
    import sounddevice as sd
    micd.patch_sounddevice(sd)
    if self.stream is None:
      # same PortAudio re-init soundd does, with retries
      last_err = None
      for _ in range(10):
        try:
          sd._terminate()
          sd._initialize()
          self.stream = sd.OutputStream(channels=1, samplerate=SAMPLE_RATE, callback=self._callback, blocksize=4096)
          self.stream.start()
          break
        except Exception as e:
          last_err = e
          self.stream = None
          time.sleep(0.5)
      if self.stream is None:
        raise RuntimeError(f"audio stream failed: {last_err}")
      debug_log(f"audio stream started device={self.stream.device} samplerate={self.stream.samplerate}")
    self.pos = 0
    self.fade = 1.0
    self.fading = False
    debug_log("audio play start")

  def stop(self):
    if self.pos < len(self.data):
      self.fading = True

  @property
  def playing(self):
    return self.pos < len(self.data)

  def _callback(self, data_out, frames, _time, _status):
    out = np.zeros(frames, dtype=np.float32)
    if self.pos < len(self.data):
      n = min(frames, len(self.data) - self.pos)
      chunk = self.data[self.pos:self.pos + n].copy()
      if self.fading:
        # ~150 ms fade-out then stop
        fade_len = int(SAMPLE_RATE * 0.15)
        gains = np.clip(self.fade - np.arange(n) / fade_len, 0.0, 1.0)
        chunk *= gains
        self.fade = float(gains[-1]) if n else 0.0
        if self.fade <= 0.0:
          self.pos = len(self.data)
          data_out[:frames, 0] = out
          return
      out[:n] = chunk
      self.pos += n
    data_out[:frames, 0] = out


def decode_drive_mode(dat: bytes):
  if len(dat) < 4:
    return None
  return (dat[3] >> 4) & 0x7


def main():
  can_sock = messaging.sub_sock("can", timeout=20)
  sm = messaging.SubMaster(["selfdriveState"])
  player = BoostPlayer()

  mode = None            # confirmed mode
  pending_mode = None    # debounce candidate
  pending_count = 0
  effect_start = None
  last_trigger = 0.0
  last_raw = None

  write_state("cancel")
  debug_log("asurada_boostd started, watching DRIVE_MODE 0x478")
  cloudlog.info("asurada_boostd started")

  while True:
    sm.update(0)

    # openpilot warning takes priority: cancel effect + sound
    if effect_start is not None and sm.updated["selfdriveState"]:
      if sm["selfdriveState"].alertSound.raw in WARNING_ALERTS:
        effect_start = None
        write_state("cancel")

    for can in messaging.drain_sock(can_sock):
      for msg in can.can:
        if msg.address != DRIVE_MODE_ADDR:
          continue
        new_mode = decode_drive_mode(bytes(msg.dat))
        if new_mode is None or new_mode == 0:
          continue
        raw_key = (msg.src, bytes(msg.dat).hex(), new_mode)
        if raw_key != last_raw:
          last_raw = raw_key
          debug_log(f"DRIVE_MODE bus/src={msg.src} raw={bytes(msg.dat).hex()} mode={new_mode}")
        if new_mode == pending_mode:
          pending_count += 1
        else:
          pending_mode, pending_count = new_mode, 1
        if pending_count < 2 or new_mode == mode:
          continue
        prev_mode, mode = mode, new_mode
        debug_log(f"mode confirmed {prev_mode} -> {mode}")
        now = time.monotonic()
        if mode == MODE_SPORT and prev_mode is not None:
          if effect_start is None and now - last_trigger >= RETRIGGER_COOLDOWN:
            effect_start = now
            last_trigger = now
            write_state("start")
            debug_log("effect start (audio via soundd)")
        elif mode != MODE_SPORT and effect_start is not None:
          effect_start = None
          write_state("cancel")

    if effect_start is not None and time.monotonic() - effect_start >= EFFECT_DURATION:
      effect_start = None

    time.sleep(0.01)


if __name__ == "__main__":
  main()
