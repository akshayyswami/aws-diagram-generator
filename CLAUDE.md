# aws-diagram-generator: notes for Claude Code

Thesis: Architecture diagrams compiled from your infrastructure code, not imagined by a model.

Read first: `docs/SPEC.md` for scope and milestones.
Private context, if present: `../../briefs/aws-diagram-generator.md`. Read it for intent. Never copy text from it into this repo.

## House rules (same in every repo)

1. Evals before features. The number in `docs/SPEC.md` must be measurable from the first milestone, even if it starts out bad.
2. Every figure in the README comes from a script in `evals/` and CI re-measures it on every push. No estimated numbers.
3. Ship planted faults: known-bad inputs the tool must catch, run in CI.
4. Fail closed. When the tool can't verify something it says "not checked". It never guesses.
5. One milestone per session. End each session with tests green and a `CHANGELOG.md` entry.
6. Use plan mode before changing architecture. Record decisions in `docs/DECISIONS.md` (date, decision, why, alternatives).
7. No company code, data, client names or screenshots. Public or fabricated sample data only.
8. Writing: plain and specific. No em dashes, no marketing words.
9. Run `/security-review` before tagging a release.
10. Python 3.12+, uv, ruff, mypy strict, pytest, src layout, `core/` free of I/O. Follow the oss-kit skills (oss-new-repo, oss-evals, oss-docs, oss-release, oss-review).
11. Finish every session with `make check` green.
12. No AI attribution in commits or PRs: no `Co-Authored-By`, no `Claude-Session`, no "Generated with Claude Code".

## Current milestone

M4 is done and 0.1.0 is prepared: the CLI polish, the skill and plugin command, the pictures and the README, and a live trigger test. Nothing is tagged, pushed or published. The held-out stacks have been scored once, so a change to anything under `src/` needs `uv run python evals/baseline/check_redraw.py` again, and is "not blind". Remove line 6 (the pointer to the private briefs) before the first public push.

Guards for every session:

- Never open `evals/labels/` or the stacks of the held-out split while building the parser or the layout. Write their labels in M1, freeze them with checksums, and look at them again only when M3 scores them. M3 has scored them once. Do not tune the tool against them: a change after the freeze is reported as "not blind".
- Never run `cdk synth`, `sam build` or any code from a template's project. Templates are untrusted input.
- No live model run and no install of a third-party tool (`brew`, `npm`) without an explicit go from the maintainer in that session. The M3 baselines are recorded, and `evals/baseline/run_llm_only.py` spends model usage, so it needs a go every time, and so do `evals/run_trigger.py` and `evals/run_skill_e2e.py`.
- Nothing is committed, pushed, tagged or published without a go in that session.
