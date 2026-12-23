# Tests

Related: [SKILL.md](skills/techwright/SKILL.md), [RESEARCH.md](RESEARCH.md), [CHANGELOG.md](CHANGELOG.md), [LEARNINGS.md](LEARNINGS.md).

- Unit: `python -m unittest discover -s tests` (fixture-tested parsers; no live probes).
- Skill evals: `evals/evals.json` (8 cases: restore, 321, battery, router, prices, speedup-script, action-restore-test, decoy-appliance; fixtures in `evals/fixtures`). The last two were added on 2026-12-22 and have not been run.
- T-001 2026-11-21, one run each, graded by the parent session on evergreen-tester reports: with skill 5/5, bare baseline 5/5. With the skill the restore case ran `tech.py backup --restore-test` (restore_test: differs); bare used sha256sum and cmp. No trigger proxy run: the plugin was not installed during the run.
