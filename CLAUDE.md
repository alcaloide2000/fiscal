# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Run locally
streamlit run app.py

# Deploy to Render (start command)
streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true

# Push changes to GitHub + auto-deploy on Render
git add app.py && git commit -m "..." && git push
```

## Architecture

Single-file Streamlit app (`app.py`). No modules, no backend — everything runs top-to-bottom on each user interaction.

**Execution flow:**
1. Constants (`IRPF_GENERAL`, `IRPF_AHORRO`) — Spanish tax bracket tables, updated manually when legislation changes
2. Pure helper functions (`apply_brackets`, `calc_irpf_general`, `calc_irpf_ahorro`, `fmt`, `pct`)
3. Sidebar widgets — Streamlit reads these on every rerun; all user inputs become plain Python variables
4. `calc_netos(b)` — reusable function that computes `(neto_nomina, neto_dividendos)` for any beneficio value; used both for the main scenario and for the sensitivity line chart
5. Main calculations — flat variable assignments using the sidebar inputs
6. UI rendering — three tabs: Comparativa, Nómina, Dividendos

**Key calculation logic:**

*Nómina with SS:* The gross salary is not simply `beneficio / n_socios` because employer SS comes out of the same budget. Two cases:
- If `salary >= ss_base_max`: SS is fixed at `ss_base_max × rate`, so `salary = (beneficio/n) - ss_base_max × rate`
- If `salary < ss_base_max`: SS is proportional, so `salary = beneficio / (n × (1 + rate))`

*Dividendos:* Straightforward — IS on full profit, then savings-income IRPF brackets on each partner's share. No SS.

*Sensitivity chart:* Iterates 600 points from 0 to `max(600k, beneficio×3)`, calls `calc_netos()` at each point, and finds the crossover via sign-change detection with linear interpolation.

## Tax data (Spain 2024)

All rates are hardcoded constants — update these when legislation changes:
- `IRPF_GENERAL` — combined state + average CCAA marginal rates (19%–47%)
- `IRPF_AHORRO` — savings income rates (19%–28%)
- SS employer default: 30.48% | SS employee default: 6.47%
- SS base máxima: 56.646 €/year
- IS options: 25% general, 23% PyME, 15% nueva creación

## Deployment

- **GitHub:** `alcaloide2000/fiscal` (public)
- **Render:** connected to the GitHub repo, auto-deploys on push to `master`
- **Build command:** `pip install -r requirements.txt`
