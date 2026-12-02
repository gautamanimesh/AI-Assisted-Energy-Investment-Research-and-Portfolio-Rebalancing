# Energy Research — editorial interface

This is a frontend-only replacement for the previous Energy Agent Dashboard update.

1. Stop the running dashboard (Ctrl+C in the terminal).
2. Extract this ZIP into the existing repository root and overwrite `dashboard/index.html`.
3. From that root, run `uv run --no-project --python .venv/bin/python python dashboard.py` (or activate your existing environment and run `python dashboard.py`).
4. Open http://127.0.0.1:8765 and refresh the page. Choose a saved real-model run or live execution as before.

No new dependencies. The API server, agents, hedging engine, model credentials, notebook, and saved outputs are unchanged. If the previous dashboard update is not installed yet, install it first.

Design: warm paper background, serif headlines, restrained rust and slate chart accents, a horizontal historical timeline, flat transcript and evidence margin, ruled comparison tables and performance charts. The transcript shows returned explanations, not hidden chain of thought. Scripted fixture runs are identified as such.

Validation: JavaScript syntax checked; Chromium browser replay tested using 128 actual saved fixture events supplied through an in-browser API stub. Playback, pause/resume, date navigation, both chart renders, hedge table and mobile overflow checks passed. Direct localhost navigation is restricted in the build environment, so the browser/server connection and live authenticated Gemini execution must be verified locally.
