# Pilo · Atelier Froid

[Product specification](SPEC.md) · [Collections checks](COLLECTIONS.md)

Open the dispatch board to review appointment conflicts and missing parts. The replay uses the synthetic Brévane export, Paris local time and simulated messages. Each guest has a separate in-memory workspace. Share the customer QR link to follow one visit in another browser.

## Local demo

Use Python 3.13 and the pinned organizer data. Run from this directory.

```sh
mkdir -p .local/event
gh api repos/abhinxx/kaoly-hackathon-2026/tarball/c15718258f037136489e2aea5a8225390ad3687d | tar -xz -C .local/event --strip-components=1
python3.13 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
flask --app app run --port 5055
```

Open http://127.0.0.1:5055 in a browser. Use a second tab for a local QR link. A second device requires a reachable origin. Run a single process. Restarting clears all guest data. The role switcher and SMS inbox simulate staff and customer decisions. This is a demo for synthetic data only.

Run `ruff check . && mypy --check-untyped-defs *.py && python -m pytest -q`. Run `python -B evidence.py` to verify the historical collections baseline.
