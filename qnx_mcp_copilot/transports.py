"""Transport adapters for QNX Neutrino 8.0 targets (Replay, SSH, qconn)."""

from __future__ import annotations

import socket
import subprocess
from abc import ABC, abstractmethod
from typing import Any

from .fixtures import SCENARIOS
from .policy import CommandPolicyGuard


class QnxTransport(ABC):
    """Base transport interface for reading QNX telemetry safely."""

    name: str
    mode: str

    def __init__(self, name: str, mode: str) -> None:
        self.name = name
        self.mode = mode
        self.policy_guard = CommandPolicyGuard()

    @abstractmethod
    def fetch_snapshot(self) -> dict[str, Any]:
        """Return a snapshot dict with keys:
        pidin_info, pidin_threads, pidin_channels, pidin_mem_t0,
        pidin_mem_t1, slog2, trace, build_files.
        """

    def run_command(self, cmd: str) -> dict[str, Any]:
        """Evaluate cmd against CommandPolicyGuard and execute if allowed."""
        decision = self.policy_guard.evaluate(cmd)
        if not decision.allowed:
            return {
                "allowed": False,
                "returncode": -1,
                "stdout": "",
                "stderr": decision.reason,
                "decision": decision.to_dict(),
            }
        return self._execute_sanitized(decision.sanitized_cmd, decision.to_dict())

    @abstractmethod
    def _execute_sanitized(
        self, sanitized_cmd: str, decision_dict: dict[str, Any]
    ) -> dict[str, Any]:
        """Execute a policy-approved command on the underlying target."""


class ReplaySimulatorTransport(QnxTransport):
    """Deterministic in-memory QNX 8.0 Replay Simulator (zero hardware needed)."""

    def __init__(self, scenario: str = "automotive_adas_inversion") -> None:
        if scenario not in SCENARIOS:
            available = ", ".join(sorted(SCENARIOS.keys()))
            raise ValueError(
                f"Unknown scenario '{scenario}'. Available scenarios: {available}"
            )
        super().__init__(name=f"replay:{scenario}", mode="replay")
        self.scenario = scenario

    def fetch_snapshot(self) -> dict[str, Any]:
        data = SCENARIOS[self.scenario]
        return {
            "scenario": self.scenario,
            "description": data["description"],
            "pidin_info": data["pidin_info"],
            "pidin_threads": data["pidin_threads"],
            "pidin_channels": data["pidin_channels"],
            "pidin_mem_t0": data["pidin_mem_t0"],
            "pidin_mem_t1": data["pidin_mem_t1"],
            "slog2": data["slog2"],
            "trace": data["trace"],
            "build_files": dict(data.get("build_files", {})),
        }

    def _execute_sanitized(
        self, sanitized_cmd: str, decision_dict: dict[str, Any]
    ) -> dict[str, Any]:
        data = SCENARIOS[self.scenario]
        cmd_lower = sanitized_cmd.lower()
        if "slog2info" in cmd_lower:
            out = data["slog2"]
        elif "pidin" in cmd_lower and "mem" in cmd_lower:
            out = data["pidin_mem_t1"]
        elif "pidin" in cmd_lower and "channel" in cmd_lower:
            out = data["pidin_channels"]
        elif "pidin" in cmd_lower and "info" in cmd_lower:
            out = data["pidin_info"]
        elif "pidin" in cmd_lower:
            out = data["pidin_threads"]
        elif "tracelogger" in cmd_lower:
            out = data["trace"]
        elif "uname" in cmd_lower:
            out = f"QNX {self.scenario} 8.0.0"
        elif "hogs" in cmd_lower:
            out = "PID  NAME              MSEC   PIDS  SYSTEM\n204  lidar_fusion      3810   18%   4%"
        elif "ls" in cmd_lower and "/dev/shmem" in cmd_lower:
            out = "lidar_ring\ntensor_ring\n"
        else:
            out = f"[replay:{self.scenario}] executed: {sanitized_cmd}"

        return {
            "allowed": True,
            "returncode": 0,
            "stdout": out,
            "stderr": "",
            "decision": decision_dict,
        }


class SshQnxTransport(QnxTransport):
    """Read-only SSH transport for live QNX Neutrino targets (`ssh -o BatchMode=yes`)."""

    def __init__(
        self,
        host: str,
        user: str = "qnxuser",
        port: int = 22,
        key_path: str | None = None,
        timeout: float = 5.0,
    ) -> None:
        super().__init__(name=f"ssh:{user}@{host}:{port}", mode="ssh")
        self.host = host
        self.user = user
        self.port = port
        self.key_path = key_path
        self.timeout = timeout

    def _execute_sanitized(
        self, sanitized_cmd: str, decision_dict: dict[str, Any]
    ) -> dict[str, Any]:
        ssh_cmd = [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            f"ConnectTimeout={int(self.timeout)}",
            "-p",
            str(self.port),
        ]
        if self.key_path:
            ssh_cmd.extend(["-i", self.key_path])
        ssh_cmd.append(f"{self.user}@{self.host}")
        ssh_cmd.append(sanitized_cmd)

        try:
            proc = subprocess.run(
                ssh_cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout + 5.0,
                check=False,
            )
            return {
                "allowed": True,
                "returncode": proc.returncode,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
                "decision": decision_dict,
            }
        except (OSError, subprocess.SubprocessError) as exc:
            return {
                "allowed": True,
                "returncode": -1,
                "stdout": "",
                "stderr": f"SSH transport error: {exc}",
                "decision": decision_dict,
            }

    def fetch_snapshot(self) -> dict[str, Any]:
        cmds = {
            "pidin_info": "pidin info",
            "pidin_threads": 'pidin -F "%a %b %N %p %H %J"',
            "pidin_channels": "pidin channels",
            "pidin_mem_t0": "pidin mem",
            "slog2": "slog2info -W",
            "trace": "tracelogger -r",
        }
        snapshot: dict[str, Any] = {
            "scenario": self.name,
            "description": f"Live SSH QNX target {self.user}@{self.host}",
            "build_files": {},
        }
        for key, cmd in cmds.items():
            res = self.run_command(cmd)
            snapshot[key] = res.get("stdout", "")
        snapshot["pidin_mem_t1"] = snapshot["pidin_mem_t0"]
        return snapshot


class QconnTransport(QnxTransport):
    """Lightweight TCP socket adapter for QNX `qconn` service (default port 8000)."""

    def __init__(
        self, host: str, port: int = 8000, timeout: float = 3.0
    ) -> None:
        super().__init__(name=f"qconn:{host}:{port}", mode="qconn")
        self.host = host
        self.port = port
        self.timeout = timeout

    def _execute_sanitized(
        self, sanitized_cmd: str, decision_dict: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            with socket.create_connection(
                (self.host, self.port), timeout=self.timeout
            ) as sock:
                sock.settimeout(self.timeout)
                banner = sock.recv(1024).decode("utf-8", errors="replace")
                sock.sendall((sanitized_cmd + "\n").encode("utf-8"))
                chunks: list[bytes] = []
                while True:
                    try:
                        data = sock.recv(4096)
                        if not data:
                            break
                        chunks.append(data)
                        if len(data) < 4096:
                            break
                    except socket.timeout:
                        break
                stdout = b"".join(chunks).decode("utf-8", errors="replace")
                return {
                    "allowed": True,
                    "returncode": 0,
                    "stdout": stdout or banner,
                    "stderr": "",
                    "decision": decision_dict,
                }
        except OSError as exc:
            return {
                "allowed": True,
                "returncode": -1,
                "stdout": "",
                "stderr": f"qconn connection error ({self.host}:{self.port}): {exc}",
                "decision": decision_dict,
            }

    def fetch_snapshot(self) -> dict[str, Any]:
        cmds = {
            "pidin_info": "pidin info",
            "pidin_threads": 'pidin -F "%a %b %N %p %H %J"',
            "pidin_channels": "pidin channels",
            "pidin_mem_t0": "pidin mem",
            "slog2": "slog2info -W",
            "trace": "tracelogger -r",
        }
        snapshot: dict[str, Any] = {
            "scenario": self.name,
            "description": f"Live qconn QNX target {self.host}:{self.port}",
            "build_files": {},
        }
        for key, cmd in cmds.items():
            res = self.run_command(cmd)
            snapshot[key] = res.get("stdout", "")
        snapshot["pidin_mem_t1"] = snapshot["pidin_mem_t0"]
        return snapshot
