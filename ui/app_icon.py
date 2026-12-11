"""Install Paperbird's module artwork or the shared Track Overflow logo.
"""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication, QIcon

ICON_DIR = Path(__file__).resolve().parent / "icons"
LOGO_PATH = ICON_DIR.parent.parent / "utils" / "Track_Overlow_Logo.png"
_APP_ID_PREFIX = "TrackOverflow"


def module_icon(module: str | None = None) -> QIcon:
    """Load a module's icon, with the Track Overflow logo as a fallback.
    """
    if module is not None:
        path = ICON_DIR / f"{module}.png"
        if path.is_file():
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
    return QIcon(str(LOGO_PATH)) if LOGO_PATH.is_file() else QIcon()


def install_app_icon(app: QGuiApplication, module: str | None = None) -> bool:
    """Set the default window icon and the Windows taskbar identity."""
    if sys.platform == "win32":
        name = "".join(app.applicationName().split()) or "App"
        shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
        shell32.SetCurrentProcessExplicitAppUserModelID(
            f"{_APP_ID_PREFIX}.{name}"
        )

    icon = module_icon(module)
    if icon.isNull():
        print(f"App icon not found: {LOGO_PATH}", file=sys.stderr)
        return False
    app.setWindowIcon(icon)
    return True
