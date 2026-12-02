# Scripted example run (plumbing check, not AI evidence)

This folder holds a run of the main pipeline (`src/evaluation/integrated_pipeline.py`) in **fixture** mode: scripted stand-ins answer for the four agents (`src/research/scripted.py`). The dashboard replays it when no saved real-model run exists.

- `replay/`: six Friday decisions, 4 Sep to 9 Oct 2026, with GJR-DCC and the frozen flag rule.
  - `agents/<date>/` holds every record of each decision.
  - The other files are what the dashboard and notebook read.
- `proposal/`: a proposal at the 13 Nov 2026 close, with its PM-gate record.

**A scripted run is a smoke run.** It produces no views, no regime flags and no AI arm. Its forecast scores describe the scripts, not a model. The hedge and engine results are the statistical arms only, on real frozen data. The proposal uses EIA statistical views, and the PM gate can't issue orders for it.
