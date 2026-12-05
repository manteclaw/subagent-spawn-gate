#!/usr/bin/env python3
"""
Subagent Watchdog — reap subagents that have stalled past a threshold.

Runtime-neutral by design: the watchdog talks to your subagent runtime
through a small adapter interface. The reference implementation shells out
to a runtime CLI (`<cli> subagents list --json` / `<cli> subagents kill
<key>`); write your own adapter by implementing RuntimeAdapter.

Usage:
    python3 subagent-watchdog.py                      # kill stalled >300s
    python3 subagent-watchdog.py --timeout 600        # custom stall threshold
    python3 subagent-watchdog.py --dry-run            # report only, kill nothing
    python3 subagent-watchdog.py --cli myruntime      # different runtime CLI

Cron (every minute):
    * * * * * python3 /path/to/subagent-watchdog.py

Every kill is appended as one JSON object per line to the kill log
(default: ./subagent-watchdog.jsonl, override with --log-file or
SUBAGENT_WATCHDOG_LOG).
"""

import argparse, json, os, subprocess, sys, time


class RuntimeAdapter:
    """Interface between the watchdog and a subagent runtime.

    Implement these two methods for your runtime:
      list_active() -> list of dicts, each with keys:
          "session_key" (str), "label" (str), "runtime_ms" (int)
      kill(session_key) -> None (raise or return False on failure)
    """

    def list_active(self):
        raise NotImplementedError

    def kill(self, session_key):
        raise NotImplementedError


class CliAdapter(RuntimeAdapter):
    """Reference implementation: a runtime exposing
    `<cli> subagents list --json` (returning {"active": [...]}) and
    `<cli> subagents kill <session_key>`."""

    def __init__(self, cli="openclaw"):
        self.cli = cli

    def list_active(self):
        try:
            r = subprocess.run([self.cli, "subagents", "list", "--json"],
                               capture_output=True, text=True, timeout=10)
            if r.returncode != 0:
                return []
            data = json.loads(r.stdout)
            return [{"session_key": s.get("sessionKey", ""),
                     "label": s.get("label", "unknown"),
                     "runtime_ms": s.get("runtimeMs", 0)}
                    for s in data.get("active", [])]
        except Exception:
            return []

    def kill(self, session_key):
        r = subprocess.run([self.cli, "subagents", "kill", session_key],
                           capture_output=True, timeout=15)
        return r.returncode == 0


def run_watchdog(adapter, timeout_sec, log_file, dry_run=False):
    active = adapter.list_active()
    killed = 0
    for s in active:
        if s["runtime_ms"] > timeout_sec * 1000:
            if dry_run:
                print(f"[dry-run] Would kill stalled subagent: {s['session_key']} "
                      f"({s['label']}, {s['runtime_ms'] // 1000}s)")
                killed += 1
                continue
            try:
                ok = adapter.kill(s["session_key"])
            except Exception as e:
                print(f"Failed to kill {s['session_key']}: {e}")
                continue
            if ok:
                print(f"Killed stalled subagent: {s['session_key']}")
                killed += 1
                with open(log_file, "a") as f:
                    f.write(json.dumps({"t": time.time(), "session": s["session_key"],
                                        "label": s["label"], "runtime_ms": s["runtime_ms"],
                                        "action": "killed"}) + "\n")
    print(f"Checked {len(active)} subagents, killed {killed} stalled >{timeout_sec}s")
    return killed


def main():
    p = argparse.ArgumentParser(description="Reap subagents stalled past a threshold.")
    p.add_argument("--timeout", type=int, default=300,
                   help="stall threshold in seconds (default 300)")
    p.add_argument("--cli", default=os.environ.get("SUBAGENT_RUNTIME_CLI", "openclaw"),
                   help="runtime CLI used by the reference adapter")
    p.add_argument("--log-file", default=os.environ.get(
        "SUBAGENT_WATCHDOG_LOG", "subagent-watchdog.jsonl"))
    p.add_argument("--dry-run", action="store_true", help="report only, kill nothing")
    args = p.parse_args()
    run_watchdog(CliAdapter(args.cli), args.timeout, args.log_file, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
