"""Find the local browser used by PNG exports and browser integration tests."""
import os
from pathlib import Path
import platform
import shutil
import sys


def browser_blocked():
    # Chromium's macOS startup registers with AppKit, even in headless mode.
    # The restricted worker denies that operation and macOS shows a crash alert.
    return sys.platform == 'darwin' and os.environ.get('CODEX_SANDBOX') == 'seatbelt'


def browser_unavailable():
    if browser_blocked():
        return 'Run browser exports and tests outside the restricted macOS worker.'
    return ('Install Chrome, Chromium, or Chrome Headless Shell for browser exports and tests, '
            'or set AUTOFIG_BROWSER to the path of a Chromium-based browser.')


def browser_executable():
    if browser_blocked():
        return None
    chosen = os.environ.get('AUTOFIG_BROWSER')   # A Chromium-based browser that the search below does not know.
    if chosen:
        return shutil.which(chosen)
    for name in ('chrome-headless-shell', 'headless_shell'):
        executable = shutil.which(name)
        if executable:
            return executable
    if sys.platform == 'darwin':
        cache = Path.home() / 'Library/Caches/ms-playwright'
        arch = 'arm64' if platform.machine() == 'arm64' else 'x64'
        shells = cache.glob(f'chromium_headless_shell-*/chrome-headless-shell-mac-{arch}/chrome-headless-shell')
        for path in sorted(shells, key=lambda item: (len(item.parts[-3]), item.parts[-3]), reverse=True):
            if shutil.which(str(path)):
                return str(path)
    return next((executable for name in ('chromium', 'google-chrome', 'google-chrome-stable', 'chromium-browser',
                 '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
                 '/Applications/Chromium.app/Contents/MacOS/Chromium')
                 if (executable := shutil.which(name))), None)
