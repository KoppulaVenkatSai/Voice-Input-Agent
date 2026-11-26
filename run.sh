#!/bin/bash
# Launcher script for macOS System-Wide Streaming Voice Dictation

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PYTHON_BIN="/opt/homebrew/bin/python3.12"

if [ ! -f "$PYTHON_BIN" ]; then
    PYTHON_BIN="$(which python3)"
fi

export PYTHONPATH="$DIR:$PYTHONPATH"
exec "$PYTHON_BIN" -m streaming_dictation.main "$@"
