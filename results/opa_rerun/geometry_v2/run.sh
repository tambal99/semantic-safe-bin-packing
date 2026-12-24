source $HOME/sempack/env.sh; cd $REPO; G=$WORK/geom_v3; IN=$1; S=$2; N=$3
export SEMPACK_DATA=$WORK/data_v2 SEMPACK_CACHE=$WORK/cache_v2 SEMPACK_AUDIT_MESHMAP=$WORK/opa_rerun/mesh_map_opa_v2.json PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
for i in $(seq 1 20); do SEMPACK_AUDIT_SHARD=$S/$N $PY -u audit/phase2/geometry_audit_v2.py $IN $G/v3_s$S >> $G/v3_s$S.log 2>&1; rc=$?; echo "$(date +%H:%M:%S) rc=$rc" >> $G/v3_s$S.log; [ $rc -eq 0 ] && break; sleep 10; done
