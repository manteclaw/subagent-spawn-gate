# subagent-spawn-gate

Validate a subagent task *before* spending a slot on it — and reap the ones
that stall.

Anyone orchestrating multiple subagents burns slots two ways: spawning tasks
a single tool call (or a clearer brief) would have handled, and walk-away
subagents that stall silently while holding a slot. This repo is the gate
and the watchdog for both.

## The gate — `subagent-enforce.py`

```bash
python3 subagent-enforce.py --check "1. Step one: scan the repo. 2. Step two: patch the parser. Exit when tests pass. Timeout 20 minutes."
# ALLOWED (exit 0)

python3 subagent-enforce.py --check "fix it"
# BLOCKED: ... (exit 1)
```

A task is **blocked** when it is:

- **Too trivial** — single file edit, one-line change, a simple curl, a git
  command, reading one file. Do those directly.
- **Secretly dependent** — "wait for X then…", "after Y finishes",
  "depends on". Dependent work must not be spawned in parallel.
- **Too vague** — "do it", "fix it", "check stuff". A subagent can't act on
  a wish.

A task is **required** to carry numbered steps, exit criteria, and a time
bound above the duration floor (default 2 minutes, `--min-duration`).

Honest framing: the blocked patterns and the 2-minute floor are one
operator's spawn discipline, shipped as an editable starting ruleset in
`BLOCKED_PATTERNS` / `REQUIRED_ELEMENTS` — tune them; they are not a
universal law.

## The watchdog — `subagent-watchdog.py`

Lists running subagents and kills any stalled past the threshold (default
5 minutes, `--timeout`), appending every kill as a JSON line to the kill
log. Run it from cron every minute:

```bash
* * * * * python3 /path/to/subagent-watchdog.py
```

### Runtime adapter

The watchdog is runtime-neutral. It talks to your runtime through
`RuntimeAdapter`:

```python
class RuntimeAdapter:
    def list_active(self): ...  # -> [{"session_key", "label", "runtime_ms"}]
    def kill(self, session_key): ...
```

The shipped `CliAdapter` is the reference implementation: it shells out to
`<cli> subagents list --json` / `<cli> subagents kill <key>` (CLI name via
`--cli` or `SUBAGENT_RUNTIME_CLI`). If your runtime has an API instead,
implement the two methods against it and pass your adapter to
`run_watchdog()`.

## Limits

- Stdlib-only Python 3.
- The gate is a heuristic lint, not a proof — a well-formatted bad task
  still passes. It catches the common slot-wasters, which is the point.
- The watchdog kills on runtime alone; a legitimately long task needs a
  threshold above its expected runtime.

Pairs with [agent-task-ranker](https://github.com/manteclaw/agent-task-ranker):
rank the queue → gate the spawn → watchdog the run.

## License

MIT — see `LICENSE`.
