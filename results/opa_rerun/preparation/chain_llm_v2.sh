#!/usr/bin/env bash
# usage: chain_llm_v2.sh <seeds e.g. 0,1>  (GEMINI_API_KEY from the environment)
# waits for the deterministic job of these seeds, then runs the 6 LLM configurations live;
# the start is retried while the API check fails (transient 503).
W=${WORK:-/home/ulugbek/Documents/ulugbek/sempack_work}; cd "$W"
s=$1; t=${s/,/_}; L=DBLF_L2_CTX_LLM,FIRSTFIT_L2_CTX_LLM,HM_L2_CTX_LLM,META_L3_CTX_LLM,META_L4_CTX_LLM,REF5_CTX_LLM
while pgrep -f "[r]uns_v2/opa_det_s$t" >/dev/null; do sleep 60; done
log=runs_v2/opa_llm_s$t.log
for i in $(seq 1 120); do
  ./run_job_v2.sh opa $L $s $W/runs_v2/opa_llm_s$t live >> $log 2>&1 && exit 0
  tail -1 $log | grep -q "API is not usable" || exit 1
  echo "$(date +%H:%M) retry $i after API check failure" >> $log; sleep 120
done
