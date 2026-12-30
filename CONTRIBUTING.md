# Contributing

Tell us what looks wrong: open an issue with the town, the place and a screenshot. To change something, read [AGENTS.md](AGENTS.md), make a branch, run `python3 tools/ci/repo_guard.py` and `python -m unittest discover -s tests/py`, and open a pull request with before and after pictures.

To see the site on your computer: `python3 -m http.server` in this folder, then open `http://localhost:8000`.
