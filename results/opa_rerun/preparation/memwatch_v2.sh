#!/usr/bin/env bash
# stop the newest OPA-v2 run if available memory < 4 GB (runs resume from their raw.jsonl)
while pgrep -f '[r]uns_v2/' >/dev/null; do
  a=$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)
  if [ "$a" -lt 4 ]; then
    p=$(pgrep -n -f '[r]un_benchmark.*runs_v2/')
    [ -n "$p" ] && kill $p && echo "$(date +%H:%M) stopped $p (avail ${a} GB)"; sleep 120
  fi
  sleep 20
done
