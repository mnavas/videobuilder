#!/usr/bin/env bash
# Launch VideoBuilder from its venv. If the venv is missing or broken (first
# run, or a system Python upgrade), rebuild it with setup-venv.sh first; if
# requirements.txt changed since the last install, update the venv.
set -euo pipefail
cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"

notify() { command -v notify-send >/dev/null && notify-send -a VideoBuilder \
    -i "$PWD/assets/io.github.mnavas.VideoBuilder.svg" VideoBuilder "$1" || true; }

if ! .venv/bin/python -c "import PySide6.QtWidgets" >/dev/null 2>&1; then
    echo "Setting up the Python environment…"
    notify "Setting up the Python environment — this takes a minute the first time."
    ./setup-venv.sh || { notify "Setup failed — run ./setup-venv.sh in a terminal to see why."; exit 1; }
    touch .venv/.requirements-installed
elif [ requirements.txt -nt .venv/.requirements-installed ]; then
    .venv/bin/pip install -q -r requirements.txt && touch .venv/.requirements-installed
fi
exec .venv/bin/python -m videobuilder.main "$@"
