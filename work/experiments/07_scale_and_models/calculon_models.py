"""Per-block compute times and message sizes for the scale study, from Calculon (commit caa4b11).

usage:  CALCULON=~/calculon python3 calculon_models.py            # writes inputs/<model>/rail_stats.json
        CALCULON=~/calculon python3 calculon_models.py --check    # compare with the files already there

Models are Calculon's own `models/gpt3-175B.json` and `models/megatron-1T.json`, on its `systems/a100_80g.json`
(the A100-class baseline, s = 1; the simulator divides compute by s for H100- and B200-class GPUs) with the
scale-out network set to one 800 Gb/s port per GPU (100 GB/s, efficiency 1, 925 ns = one electrical switch tier,
as in sim/rail.py). TP = 8 inside the node with sequence parallelism (rs_ag), full activation recompute,
microbatch 1, no optimizer sharding.

The simulator keeps TP traffic on NVLink inside each compute task, so the per-block times written here are
Calculon's block time plus its tensor-parallel communication time for that block. Pipeline (PP) and data-parallel
(DP) traffic is left to the fabric model: `block_fw_pp_size` is the activation sent to the next stage per block and
microbatch (already divided by TP under sequence parallelism), `block_dp_size` the gradient bytes per block.
Calculon's own iteration time (`calculon_total_time_s`, at the DP size given) is kept as a cross-check.
"""
import json, logging, os, sys
from pathlib import Path

CAL = Path(os.environ.get("CALCULON", Path.home() / "calculon")).expanduser()
sys.path.insert(0, str(CAL))
from calculon import System            # noqa: E402
from calculon.llm import Llm           # noqa: E402

HERE = Path(__file__).resolve().parent
MODELS = {  # name: (Calculon model file, PP, DP used for Calculon's own total, global batch)
    "gpt3_175b_tp8_pp8": ("gpt3-175B", 8, 16, 1536),
    "megatron_1t_tp8_pp32": ("megatron-1T", 32, 8, 3072),
}
NETWORK_800G = dict(bandwidth=100, efficiency=1.0, latency=925e-9)   # GB/s, -, s


def execution(pp, dp, batch):
    return dict(num_procs=8 * pp * dp, tensor_par=8, pipeline_par=pp, data_par=dp, tensor_par_net=0,
                pipeline_par_net=1, data_par_net=1, batch_size=batch, microbatch_size=1, datatype="float16",
                fused_activation=True, attention_type="multihead", activation_recompute="full",
                pipeline_interleaving=1, optimizer_sharding=False, tensor_par_comm_type="rs_ag",
                tensor_par_overlap="none", seq_par_ag_redo=False, data_par_overlap=False, weight_offload=False,
                activations_offload=False, optimizer_offload=False, training=True)


def system():
    s = json.loads((CAL / "systems" / "a100_80g.json").read_text())
    s["networks"][1].update(NETWORK_800G)
    return s


def rail_stats(name):
    app_file, pp, dp, batch = MODELS[name]
    app_json = json.loads((CAL / "models" / f"{app_file}.json").read_text())
    exe_json, sys_json = execution(pp, dp, batch), system()
    m = Llm(Llm.Application(app_json), logging.getLogger("calculon"))
    m.compile(System(sys_json), Llm.Execution.from_json(exe_json)); m.run(System(sys_json))
    s = m.get_stats_json(False)
    stats = dict(model=name, tp=8, pp=pp, blocks_per_stage=app_json["num_blocks"] // pp, global_batch=batch,
                 block_fw_time=s["block_fw_time"] + s["baseblock_fw_tp_time"],
                 block_re_time=s["block_re_time"] + s["baseblock_recomm_time"],
                 block_agrad_time=s["block_agrad_time"] + s["baseblock_agrad_tp_time"],
                 block_wgrad_time=s["block_wgrad_time"], block_optim_time=s["block_optim_time"],
                 block_fw_pp_size=s["block_fw_pp_size"], block_bw_pp_size=s["block_bw_pp_size"],
                 block_dp_size=s["block_dp_size"], mem_per_gpu_GB=s["proc_mem_tier1_cap_req"] / 1e9,
                 calculon_total_time_s=s["total_time"], calculon_dp_for_total=dp)
    return stats, exe_json, sys_json


if __name__ == "__main__":
    check = "--check" in sys.argv; ok = True
    for name in MODELS:
        stats, exe_json, sys_json = rail_stats(name)
        out = HERE / "inputs" / name; text = json.dumps(stats) + "\n"
        if check:
            same = (out / "rail_stats.json").read_text() == text; ok &= same
            print(name, "identical" if same else "DIFFERS")
        else:
            out.mkdir(parents=True, exist_ok=True)
            (out / "rail_stats.json").write_text(text)
            (out / "calculon_execution.json").write_text(json.dumps(exe_json, indent=1) + "\n")
            (out / "calculon_system.json").write_text(json.dumps(sys_json, indent=1) + "\n")
            print(name, f"{stats['mem_per_gpu_GB']:.1f} GB/GPU, Calculon iteration {stats['calculon_total_time_s']:.2f} s")
    sys.exit(0 if ok else 1)
