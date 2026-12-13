#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC
# Flatpak launcher: the app's Python package lives in /app/share/zevonix-remote.
export PYTHONPATH="/app/share/zevonix-remote${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONNOUSERSITE=1
# No Wayland socket: FreeRDP is X11-only, so the dialog uses X11 (XWayland) too.
export QT_QPA_PLATFORM=xcb
exec python3 -m zvxremote "$@"
