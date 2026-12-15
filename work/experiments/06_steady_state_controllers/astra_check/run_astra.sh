#!/bin/bash
# Cross-check of the Python electrical model against ASTRA-sim (analytical backends).
# One all-reduce of S bytes on 8 NPUs behind one switch at 100 GB/s, 925 ns; ring and halving-doubling.
# Run inside the container:  bash /work/experiments/06_steady_state_controllers/astra_check/run_astra.sh
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); OUT=$HERE/out; mkdir -p "$OUT"
MEM=$ASTRA_SIM/examples/remote_memory/analytical/no_memory_expansion.json
: > "$OUT/summary.tsv"
for S in 8388608 79161140 633289120; do
  python3 "$HERE/gen_et_traces.py" "$OUT/traces_$S" 8 "$S" || exit 1
  for BIN in AstraSim_Analytical_Congestion_Unaware AstraSim_Analytical_Congestion_Aware; do
    for ALG in ring halvingDoubling; do
      LOG="$OUT/${BIN##*_}_${ALG}_$S.log"
      "$BIN" --workload-configuration="$OUT/traces_$S/all_reduce" --system-configuration="$HERE/system_$ALG.json" \
             --remote-memory-configuration="$MEM" --network-configuration="$HERE/switch_8_800G.yml" > "$LOG" 2>&1
      LAST=$(grep -o 'sys\[[0-9]*\] finished, [0-9]* cycles' "$LOG" | awk '{print $3}' | sort -n | tail -1)
      printf '%s\t%s\t%s\t%s\n' "${BIN##*_}" "$ALG" "$S" "${LAST:-FAIL}" | tee -a "$OUT/summary.tsv"
    done
  done
done
echo ASTRA_DONE
