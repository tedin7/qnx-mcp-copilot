"""Read-only safety-critical command policy guard for QNX targets."""

from __future__ import annotations

import re
import shlex
from datetime import datetime, timezone

from .models import PolicyDecision


class CommandPolicyGuard:
    """Enforces strict read-only command allowlisting for QNX Neutrino targets."""

    SHELL_METACHARS = (";", "|", "&&", "||", "$(", "`", ">", "<", "\n", "\r", "&")
    BLOCKED_BINARIES = frozenset(
        {
            "slay",
            "shutdown",
            "rm",
            "dd",
            "kill",
            "chmod",
            "chown",
            "mount",
            "umount",
            "mkfs",
            "fdisk",
            "reboot",
            "halt",
            "mv",
            "cp",
            "sh",
            "bash",
            "ksh",
            "python",
            "python3",
            "perl",
            "vi",
            "sed",
            "awk",
        }
    )
    ALLOWED_BINARIES = frozenset(
        {"pidin", "slog2info", "uname", "hogs", "tracelogger", "ls", "cat"}
    )

    def __init__(self) -> None:
        self.audit_log: list[PolicyDecision] = []

    def _record(self, allowed: bool, reason: str, sanitized_cmd: str) -> PolicyDecision:
        decision = PolicyDecision(
            allowed=allowed,
            reason=reason,
            sanitized_cmd=sanitized_cmd,
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        self.audit_log.append(decision)
        return decision

    def evaluate(self, command: str) -> PolicyDecision:
        """Validate a command string against the QNX read-only allowlist."""
        raw = (command or "").strip()
        if not raw:
            return self._record(False, "Empty command rejected", "")

        for meta in self.SHELL_METACHARS:
            if meta in raw:
                return self._record(
                    False,
                    f"Blocked shell metacharacter '{meta}' in command",
                    "",
                )

        try:
            tokens = shlex.split(raw)
        except ValueError as exc:
            return self._record(False, f"Malformed command quoting: {exc}", "")

        if not tokens:
            return self._record(False, "Empty command tokens", "")

        binary = tokens[0].rsplit("/", 1)[-1]
        if binary in self.BLOCKED_BINARIES:
            return self._record(
                False,
                f"Destructive or interactive command '{binary}' is strictly blocked",
                "",
            )

        if binary not in self.ALLOWED_BINARIES:
            return self._record(
                False,
                f"Command '{binary}' is not in the read-only QNX allowlist",
                "",
            )

        args = tokens[1:]
        if binary == "tracelogger":
            if "-r" not in args:
                return self._record(
                    False,
                    "tracelogger is only allowed in read-only mode ('tracelogger -r')",
                    "",
                )

        if binary == "ls":
            non_flag_args = [a for a in args if not a.startswith("-")]
            if non_flag_args != ["/dev/shmem"]:
                return self._record(
                    False,
                    "ls is restricted to '/dev/shmem' only",
                    "",
                )

        if binary == "cat":
            if len(args) != 1 or not args[0].startswith("/proc/") or ".." in args[0]:
                return self._record(
                    False,
                    "cat is restricted to safe '/proc/...' paths without traversal",
                    "",
                )
            if not re.match(r"^/proc/[A-Za-z0-9_./-]+$", args[0]):
                return self._record(
                    False,
                    "cat /proc path contains disallowed characters",
                    "",
                )

        sanitized = " ".join(shlex.quote(t) for t in tokens)
        return self._record(
            True,
            f"Allowed read-only QNX diagnostic command '{binary}'",
            sanitized,
        )
