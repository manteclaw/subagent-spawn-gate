#!/usr/bin/env python3
"""
Subagent Spawn Enforcer — validate a task BEFORE spending a subagent slot on it.

Blocks tasks that are:
- Too trivial for a subagent (single file edit, one curl, a git command) —
  a direct tool call handles those faster and cheaper.
- Secretly dependent ("wait for X then…", "after Y finishes") — those must
  not be spawned in parallel.
- Too vague ("do it", "fix it") — a subagent can't act on a wish.

Requires every task to carry:
- Numbered steps
- Exit criteria
- A time bound, with an estimated duration above the floor (default 2 min)

Usage:
    python3 subagent-enforce.py --check "<task description>" [--timeout <seconds>]
    Exit 0 = allowed, exit 1 = blocked (reason printed).

The blocked patterns and the duration floor are one operator's spawn
discipline, shipped as an EDITABLE starting ruleset — tune them to your
own operation; they are not a universal law.
"""

import argparse, re, sys

MIN_DURATION_SECONDS = 120
BLOCKED_PATTERNS = [
    # Too simple for a subagent
    r"single file edit",
    r"single file write",
    r"one.?line change",
    r"simple (api call|curl|fetch)",
    r"git (add|commit|push|status)",
    r"read (one |a single )?file",
    r"grep|find.*file",
    # Dependent tasks (shouldn't be parallel)
    r"after.*(finishes|completes|done)",
    r"wait for.*then",
    r"depends on",
    # Vague descriptions
    r"^do (it|that|this)$",
    r"^fix it$",
    r"^check.*stuff$",
]

REQUIRED_ELEMENTS = [
    r"\b(step|step \d|1\.|2\.|3\.|4\.|5\.)\b",        # Numbered steps
    r"\b(exit|done|complete|finish|return|output)\b",  # Exit criteria
    r"\b(second|minute|hour|timeout|within)\b",        # Time bound
]


def check_duration(description, min_seconds):
    """Heuristic: estimate whether the task clears the duration floor."""
    short_hints = re.findall(r"(\d+)\s*(second|sec)", description, re.I)
    for match in short_hints:
        if int(match[0]) < min_seconds:
            return False, f"Explicit short timeout: {match[0]}{match[1]}"
    quick_patterns = [
        r"single file",
        r"one (line|file|command)",
        r"quick (check|fix|edit)",
        r"\b30\s*s\b",
        r"\b1\s*min\b",
    ]
    for p in quick_patterns:
        if re.search(p, description, re.I):
            return False, f"Quick task pattern: {p}"
    return True, None


def check_blocked(description):
    for p in BLOCKED_PATTERNS:
        if re.search(p, description, re.I):
            return True, f"Blocked pattern: {p}"
    return False, None


def check_required(description):
    missing = []
    for r in REQUIRED_ELEMENTS:
        if not re.search(r, description, re.I):
            missing.append(r)
    if missing:
        return False, f"Missing required elements: {missing}"
    return True, None


def enforce(description, timeout=None, min_seconds=MIN_DURATION_SECONDS):
    blocked, reason = check_blocked(description)
    if blocked:
        return False, f"BLOCKED: {reason}"
    ok, reason = check_duration(description, min_seconds)
    if not ok:
        return False, f"BLOCKED: Too short for subagent ({reason}). Use direct execution."
    ok, reason = check_required(description)
    if not ok:
        return False, f"BLOCKED: {reason}"
    if timeout and timeout < min_seconds:
        return False, f"BLOCKED: timeout {timeout}s < minimum {min_seconds}s"
    return True, "ALLOWED"


def main():
    p = argparse.ArgumentParser(description="Validate a subagent task before spawning.")
    p.add_argument("--check", required=True, help="task description to validate")
    p.add_argument("--timeout", type=int, default=None, help="planned timeout in seconds")
    p.add_argument("--min-duration", type=int, default=MIN_DURATION_SECONDS,
                   help="duration floor in seconds (default 120)")
    args = p.parse_args()
    allowed, reason = enforce(args.check, args.timeout, args.min_duration)
    print(reason)
    sys.exit(0 if allowed else 1)


if __name__ == "__main__":
    main()
