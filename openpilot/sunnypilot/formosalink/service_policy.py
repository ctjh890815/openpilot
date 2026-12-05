"""Self-hosted companion policy, independent of upstream remote services."""
import os
from pathlib import Path
import signal
from urllib.parse import urlsplit

from openpilot.sunnypilot.formosalink.protocol import validate_origin

LEGACY_PROCESSES = frozenset()


def self_hosted_origin(origin):
  origin = validate_origin(origin)
  host = (urlsplit(origin).hostname or "").rstrip(".").lower()
  if any(host == domain or host.endswith("."+domain) for domain in ("sunnylink.ai", "sunnypilot.ai")):
    raise ValueError("FormosaLink requires a self-hosted server")
  return origin


def disable_legacy(params):
  pass


def stop_legacy_daemon(params, proc_root=Path("/proc")):
  return False


class OptionalCloudOnboarding:
  completed = True

  def render(self, rect):
    return None
