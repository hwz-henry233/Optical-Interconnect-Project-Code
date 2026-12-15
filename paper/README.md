# Paper: When do reconfigurable optical circuits pay off for LLM training?

ELEN E6488 project report, IEEE two-column format, 8 pages, due 18 Dec 2026. Two documents share one set of files:

| File | What it is |
|---|---|
| `main_shared.tex` | The beginning and end that both reports use, with marked gaps for each author's own part |
| `main_henry.tex` | Henry's full report: the shared parts plus the technical middle in `henry/` |

- `shared/`: title and notation (`preamble.tex`), first half of the abstract, introduction, related work, conclusion, `refs.bib`.
  Both reports `\input` these files, so a change here changes both. Agree on it with the other author first.
- `henry/`: contributions, design, methodology, results, limitations, second half of the abstract.
- `figures/`: PDFs generated from the CSV files under `work/` by `scripts/paper_figs.py` and `scripts/paper_schem.py`.
- `data/ring_scale_check.csv`: extra ring all-reduce runs at 2,048-8,192 GPUs made for this report by
  `scripts/ring_scale_check.py`, with the unchanged simulator in `work/sim/`.
- `scripts/check_numbers.py`: recomputes the report's numbers from the CSV files. `% src:` comments in the text name the file behind each number.
- `CITATION_CHECK.md`: how each reference was verified.

## Build

`make` (needs [Tectonic](https://tectonic-typesetting.github.io), Python 3 with pandas and matplotlib, and `work/` next to `paper/`).
On Overleaf, upload the folder, set `main_henry.tex` or `main_shared.tex` as the main document and use pdfLaTeX.

`make check` runs the number check; `make figures` regenerates the figures.

## Before submission

- Agree on the "Division of work" paragraph and the author contributions.
- Push `work/` to the repository: the reproducibility paragraph points to it.
- Confirm with the TA that the team's Python model counts as approved code, and check the course rules on shared text and on AI-tool disclosure.
