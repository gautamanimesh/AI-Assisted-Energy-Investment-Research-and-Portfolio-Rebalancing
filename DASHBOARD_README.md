# Energy Intelligence — historical research terminal

## Start it

From the repository root, in the project's virtual environment:

```bash
python dashboard.py            # opens http://127.0.0.1:8765; --port 8766 to change it, --no-browser to stay quiet
```

It runs the project's main pipeline (`src/evaluation/integrated_pipeline.py`). Real Gemini calls read `GEMINI_API_KEY`, `GEMINI_MODEL` and `MODEL_TRAINING_CUTOFF` from `.env`; no key reaches the browser. Stop it with Ctrl+C.

## Two recommended demo paths

### Replay existing real-model results (recommended first)

1. Select **Replay saved results**. The app detects complete `outputs/integrated_*` runs written by the notebook, prioritizing real-model runs. Choose your successful October 2–9 run. The bundled six-decision fixture is available if no saved model outputs exist.
2. Choose Normal or Slow playback speed and press **Start replay**. Each evidence packet, specialist response, synthesis and critic response appears in sequence. Pause/resume or click an already revealed date to review its decisions.
3. Show the statistical vs. agent-assisted hedge targets; the chart advances with realized historical returns, and the full portfolio targets are displayed for each decision. Saved playback makes **zero API calls**. The sample fixture is clearly labelled scripted, not real AI.

### Run the historical backtest with actual agents

1. Select **Run Gemini agents live**. The app reads `GEMINI_API_KEY`, `GEMINI_MODEL` and `MODEL_TRAINING_CUTOFF` from the existing `.env`; no key is sent to the browser. Restart the server after changing the file.
2. For a first run, keep October 2–9, 2026, Rolling OLS 252 and Quick sampling. That is 2 answers per specialist and synthesizer plus 2 critic votes: 8 calls per decision, 16 in all, excluding provider retries. Research sampling makes 29 calls per decision.
3. Press **Run backtest**. Agent cards pulse while an actual API call sequence is underway, with validated responses shown after each request returns. The feed shows actual returned bull/bear cases, citations, forecasts and critic judgments, not internal reasoning or a fabricated conversation. Specialists work independently; the synthesizer and critic consume the earlier outputs.
4. At each historical decision, the dashboard shows the original statistical hedge and the two regime-adjusted targets, advances the realized return curve through the following historical sessions, and shows the separately optimized equity portfolios for short fast-method runs (up to eight decisions). Final portfolio results replace the prefix previews. For longer runs or GJR-DCC, full portfolio allocations are available after the final optimizer pass. Existing cutoff, evidence, and coverage gates still determine eligibility; absent or rejected agent decisions exclude the AI comparison instead of inventing signals. A prefix can have an AI curve that is excluded later if a subsequent decision fails.

The server reuses `run_pipeline` and `run_agents` and writes the same normal output artifacts. No live news or prices are fetched for historical dates. The news archive may be empty on October decisions; no historical articles are fabricated. API calls happen now but with historical evidence. Forecast scoring and portfolio comparison do not prove performance on a short replay. Real model access/quota and GJR-DCC dependencies must be available on your machine. All fills are hypothetical and follow the original next-close timing.

## Files

- `dashboard.py`: local HTTP server, saved-run loader, and a Run button that runs the pipeline and then plays its records.
- `dashboard/index.html`: self-contained page; no CDN or JS framework.
- `src/evaluation/integrated_pipeline.py`: writes every file the page reads.

## Verification and limitations

The saved fixture parser, fresh two-date scripted event pipeline and six existing integration tests passed in the development environment. JavaScript syntax was checked. Browser-to-localhost navigation was restricted in the development environment, so interactive browser rendering was not fully verified there. Actual authenticated Gemini requests were not made in this environment. The local dashboard is intended for one user on loopback only, not a public deployment; it has no authentication and stores a run's events in memory until server exit. Saved replay reflects recorded agent responses rather than calling models again. Pause controls saved playback only; it does not stop an ongoing model request.
