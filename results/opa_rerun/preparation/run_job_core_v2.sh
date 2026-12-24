#!/usr/bin/env bash
# usage: run_job.sh <kitchen|opa> <configs> <seeds> <out_dir> <replay|live>
# Protocol v2.2 (Stage B) flags. GEMINI_API_KEY must come from the environment (never a file).
# Paths can be overridden for a remote machine: REPO, WORK, PY, IRBPP_ROOT, IRBPP_WEIGHTS.
set -euo pipefail
WORK=${WORK:-/home/ulugbek/Documents/ulugbek/sempack_work}
REPO=${REPO:-/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel}
PY=${PY:-/home/ulugbek/Documents/ulugbek/robot/.venv/bin/python}
export IRBPP_ROOT=${IRBPP_ROOT:-/home/ulugbek/Documents/ulugbek/robot/third_party/ref5}
export IRBPP_WEIGHTS=${IRBPP_WEIGHTS:-/home/ulugbek/Documents/ulugbek/robot/third_party/ref5_weights/IR_BPP_Model}
export PYTHONPATH=$WORK/pydeps${PYTHONPATH:+:$PYTHONPATH}
export SEMPACK_PROTOCOL=v2 SEMPACK_DIAG=1 SEMPACK_GATE_ALL_NEIGHBOURS=1 SEMPACK_FLOOR_CLAMP=1
export SEMPACK_COLLISION=1 SEMPACK_SHORTLIST=v2 SEMPACK_SIM_GEOM=vhacd SEMPACK_PROMPT_LABELS=v2
export SEMPACK_DATA=${SEMPACK_DATA_OVERRIDE:-$WORK/data} SEMPACK_CACHE=${SEMPACK_CACHE_OVERRIDE:-$WORK/cache}
export EGL_PLATFORM=surfaceless OMP_NUM_THREADS=2 MPLBACKEND=Agg
case $1 in
  kitchen) export SEMPACK_STRESS=hard SEMPACK_KITCHEN_SHARP=ycb; DS=ir_bpp_kitchen ;;
  opa)     export SEMPACK_STRESS=standard; DS=opa ;;
  *) echo "unknown scenario $1"; exit 2 ;;
esac
EXTRA=()
[ "$5" = live ] && EXTRA=(--llm-model gemini-4-neon)
cd "$REPO"
ARCH=(); [ -n "${6:-}" ] && ARCH=(--archive "$6")
exec $PY experiments/run_benchmark.py --dataset $DS --configs "$2" --seeds "$3" --llm "$5" "${EXTRA[@]}" "${ARCH[@]}" --out "$4"
