# Optical Interconnect for Distributed Training: code, results and report

Code, simulation inputs, raw results and report sources for the ELEN E6488 project by
H. Zhang and G. Guan: *sharing versus isolating pipeline-parallel links on an 800G optical rail fabric*.

- `work/` – the Python simulator (`work/sim/`), one folder per experiment under `work/experiments/`
  (each with a README: question, method, results, limits, how to reproduce), and design notes (`work/docs/`).
- `paper/` – LaTeX sources and PDFs of the report (`main_henry`) and the shared sections (`main_shared`),
  figure scripts, `scripts/check_numbers.py` (checks every number in the report against `work/`) and the
  ring all-reduce runs at 2,048–8,192 GPUs (`paper/data/`).

**Not included:** the SST switch and endpoint C++ components used in experiments 01–03. They are modified
versions of course-provided code that may be shared only within the course, so they stay in the private
course repository. The SST results, configurations and Python drivers for those experiments are included.

The Python sweeps need only Python 3 with pandas and matplotlib. The report builds with
[Tectonic](https://tectonic-typesetting.github.io): `cd paper && make`.
