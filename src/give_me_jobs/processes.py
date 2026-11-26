"""How the agent starts the other programs it uses (the scheduler's tools, Claude Code)."""
from __future__ import annotations

import os
import subprocess

NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
"""On Windows, a program the agent starts opens no console window of its own, even when the board runs without one
(started from the desktop shortcut). Passed to `subprocess.run` and `subprocess.Popen`."""
