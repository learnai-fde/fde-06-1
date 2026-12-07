# fde-06-1: User Adoption, Training & Change Management

Reference implementation for **FDE Module 06.1 (User Adoption, Training & Change Management)**.

## What This Covers

- **Cohort adoption metrics (`evaluate_expansion_readiness`):** Measures training completion, active operator coverage, draft acceptance vs. heavy-rewrite rates, and abstention rates.
- **Trust-gap & rollout gating:** Blocks scaling from champions to general ops when heavy-rewrite rates or unresolved high-severity feedback exceed thresholds.
- **Operator enablement (`docs/northwind_operator_guide.md`):** Plain-English shift guide covering inline citations, abstentions, and one-click defect flagging.

## Setup & Running Tests

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
cp .env.example .env
python -m pytest -v
