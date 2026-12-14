# GSE AI Production Bridge (Milestone 1)

Claude stays the controller. Routine generation goes to the Gemini API through
`scripts/gse_bridge.py` (Python stdlib, no extra installs).

## Setup
Set the env var `GEMINI_API_KEY` (from aistudio.google.com/apikey). Never commit it.
In Claude Code cloud: environment settings → Edit → environment variable `GEMINI_API_KEY`, then start a new session.

## Flow
1. `image <category> <name> "<subject>"` → the style prefix is added → Gemini image model →
   magic-byte validation → `ai-production/generated/<category>/<name>_<hash>.png` → manifest entry `pending_review`.
2. Claude or Josh reviews the file (Claude can open it directly with Read).
3. `approve generated/<category>/<file>` → copies into `assets/<category>/`. It refuses to overwrite
   without `--replace`, and always backs up the old file to `approved/backups/`.

## Safety
- Duplicate guard: the same model+prompt hash is skipped at no cost (`--force` regenerates).
- Budget cap (`config.json: monthly_budget_usd`) is checked before every call.
- 429/5xx errors retry with backoff; every failure goes to `logs/errors.log`.
- Delegated text can only be written inside `generated/`. Claude reviews it before integrating, so
  two agents never write the same file.

## Usage control
`config.json: usage_mode` is `low` or `ultra_low`. `route <task>` prints the target
(gemini_image / gemini_text / local_script / claude). In ultra_low, only architecture and
critical debugging route to Claude. `usage` prints estimated spend from `logs/usage.jsonl`.

## MCP / Gemini CLI
- Google's official Gemini MCP servers expose Google Cloud / Vertex services. None of them controls
  AI Studio's Build UI. They aren't needed here, because the REST API covers image and text generation.
- The Gemini CLI could be a secondary coding agent, run headless (`gemini -p`) in a separate git worktree.
  That's deferred to milestone 2.
