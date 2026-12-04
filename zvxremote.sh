#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC
# Run Zevonix Remote Connection from this folder: ./zvxremote.sh [--edit] [FILE.rdp]
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PYTHONPATH="$DIR${PYTHONPATH:+:$PYTHONPATH}" exec python3 -m zvxremote "$@"
