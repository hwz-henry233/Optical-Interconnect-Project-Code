#!/bin/bash
# Congestion-aware ASTRA-sim with the all-reduce split into 16 and 64 chunks (store-and-forward check).
HERE=$(cd "$(dirname "$0")" && pwd); OUT=$HERE/out; MEM=$ASTRA_SIM/examples/remote_memory/analytical/no_memory_expansion.json
: > "$OUT/summary_splits.tsv"
S=633289120
for K in 16 64; do for ALG in ring halvingDoubling; do
  LOG="$OUT/Aware_${ALG}_${S}_splits$K.log"
  AstraSim_Analytical_Congestion_Aware --workload-configuration="$OUT/traces_$S/all_reduce" --system-configuration="$HERE/system_${ALG}_splits$K.json" \
     --remote-memory-configuration="$MEM" --network-configuration="$HERE/switch_8_800G.yml" > "$LOG" 2>&1
  LAST=$(grep -o 'sys\[[0-9]*\] finished, [0-9]* cycles' "$LOG" | awk '{print $3}' | sort -n | tail -1)
  printf 'Aware\t%s\t%s\tsplits=%s\t%s\n' "$ALG" "$S" "$K" "${LAST:-FAIL}" | tee -a "$OUT/summary_splits.tsv"
done; done
echo ASTRA_DONE
