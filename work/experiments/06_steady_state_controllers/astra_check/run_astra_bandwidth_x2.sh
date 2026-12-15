#!/bin/bash
# Congestion-aware ASTRA-sim at twice the configured link bandwidth (duplex-accounting check).
HERE=$(cd "$(dirname "$0")" && pwd); OUT=$HERE/out; MEM=$ASTRA_SIM/examples/remote_memory/analytical/no_memory_expansion.json
: > "$OUT/summary_x2.tsv"
for S in 79161140 633289120; do for ALG in ring halvingDoubling; do
  LOG="$OUT/Aware_${ALG}_${S}_bwx2.log"
  AstraSim_Analytical_Congestion_Aware --workload-configuration="$OUT/traces_$S/all_reduce" --system-configuration="$HERE/system_$ALG.json" \
     --remote-memory-configuration="$MEM" --network-configuration="$HERE/switch_8_x2.yml" > "$LOG" 2>&1
  LAST=$(grep -o 'sys\[[0-9]*\] finished, [0-9]* cycles' "$LOG" | awk '{print $3}' | sort -n | tail -1)
  printf 'Aware_bwx2\t%s\t%s\t%s\n' "$ALG" "$S" "${LAST:-FAIL}" | tee -a "$OUT/summary_x2.tsv"
done; done
echo ASTRA_DONE
