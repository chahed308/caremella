#!/usr/bin/env bash
# Mac / Linux one-time setup. Usage: ./setup.sh [--voice] [--name YourName]
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu -r requirements.txt
pip install "huggingface_hub>=0.23"
python setup_local.py "$@"
echo "Next time: cd $(pwd) && source .venv/bin/activate && python -m companion --config config.toml"
