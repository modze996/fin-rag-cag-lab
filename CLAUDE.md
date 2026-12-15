# Notes for working in this repository

- Purpose: RAG vs CAG vs hybrid on public financial regulation and news, with a reproducible evaluation. See `docs/STATUS.md` for the current state and `docs/adr/` for decisions.
- Never read, print or log credential files (`~/.config/alpaca/*`, the Anthropic key). Code reads them at run time only; do not paste them into files, commands or the README. Alpaca news works with Trading API paper keys (`key3.txt`); Broker API keys do not get news.
- No trading code. Research support only, no legal or financial advice in answers.
- Public repository rules: no employer-internal project, product or tool names, no personal contact data; describe things generically. SEC requests need a `SEC_USER_AGENT` set by the user, never an invented one.
- Respect bot protection: do not bypass challenges, do not spoof browsers (an honest `finlab/0.1` user agent is used).
- Measurement backend: the local `claude -p` command (`--tools ""`, JSON output). The stable corpus goes into the system prompt through `--append-system-prompt-file` so the prompt cache works; in the user turn it would not.
- Numbers go into the README only from real runs, with sample size and the `checked`/`verified` status of the questions. The LLM judge is relative at best (see STATUS).
- Commit locally only when asked; nothing is pushed (no remote yet).
