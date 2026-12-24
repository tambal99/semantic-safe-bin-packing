#!/usr/bin/env bash
# OPA rerun (24 Dec 2026): run_job.sh plus corrected inputs and mesh preparation.
# usage: run_job_v2.sh <kitchen|opa> <configs> <seeds> <out_dir> <replay|live> [archive]
set -euo pipefail
WORK=${WORK:-/home/ulugbek/Documents/ulugbek/sempack_work}
export SEMPACK_MESH_FIX=1
if [ "$1" = opa ]; then
  export SEMPACK_OPA_PREP=v2 SEMPACK_BATCH_FILE=$WORK/opa_rerun/fixed_batches_opa_v2.json
  export SEMPACK_DATA_OVERRIDE=$WORK/data_v2
fi
export SEMPACK_CACHE_OVERRIDE=$WORK/cache_v2
exec "$(dirname "$0")/run_job_core_v2.sh" "$@"
