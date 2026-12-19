#!/bin/bash
cd "$(dirname "$(readlink -f "$0")")" || exit 1
export PYTHONPATH="$(dirname "$PWD")${PYTHONPATH:+:$PYTHONPATH}"
python3 rivers.py --width 1900 --height 1000 --car-sprite-folder assets/sprites/gaz24  --bridge-width 900 \
--max-car-speed-limit 5 --engine-audio-folder assets/sounds/racing_v8_67cam --angle-level-ratio 30 "$@"
