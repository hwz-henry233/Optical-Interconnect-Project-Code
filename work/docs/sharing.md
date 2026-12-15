# Share and run this checkpoint

For a quick review, send the prepared project ZIP privately to your course partner. Extract it and open the Optical-Interconnect-Project folder in PyCharm. Start with work/README.md. Figures, CSVs and raw results can be reviewed without Docker.

The ZIP includes source and evidence but excludes Git history, IDE settings, Python caches and compiled libraries. Docker images and containers are separate and are not included.

## Rerun on a partner's Mac or Linux machine

Install/start Docker Desktop and obtain the course image using the repository's main README, including course registry access if required. The expected local image name is e6488-sim. The original checkpoint's image ID is recorded in TECHNICAL_NOTES.md; a newer image may produce different results.

From the extracted repository root:
```bash
docker run --rm -it --platform linux/amd64 -v "$PWD/work:/work" e6488-sim bash
```

Inside the container:
```bash
cd /work/experiments/01_electrical_baseline_sst/dag
make
python3 run.py --output-root ../results/partner-review
python3 run.py --training --algorithm halving_doubling --rate 800 --event-bytes 32768 --output-root ../results/partner-review
cd ..
python3 plot_results.py
```

Expected training iteration: approximately 5.176057 s. Host execution time will vary. Plotting reads the canonical saved results, not partner-review. Use python3 dag/audit.py to recheck the included canonical/audit evidence. The 16 raw-network tests have separate build/run instructions in TECHNICAL_NOTES.md.

## Ongoing collaboration

A private GitHub repository is more convenient once both partners edit code. Push the reviewed project branch, invite your partner with repository access, and have them clone it in PyCharm. Agree on branches and use pull requests to review changes. The ZIP is a snapshot and does not synchronize later edits.

No upload, invitation or GitHub push was performed when preparing this package.
