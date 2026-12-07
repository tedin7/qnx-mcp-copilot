"""Typed dataclasses for QNX Neutrino 8.0 telemetry and diagnostic findings."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TargetInfo:
    """System-level metadata parsed from `pidin info`."""

    hostname: str
    os_name: str
    os_version: str
    arch: str
    cpu_count: int
    uptime_sec: int
    free_mem_kb: int
    total_mem_kb: int
    kernel_build: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ThreadRecord:
    """Thread scheduling and blocking state parsed from `pidin`."""

    pid: int
    tid: int
    name: str
    priority: int
    policy: str
    state: str
    blocked_on: str | None = None
    cpu_time_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ChannelRecord:
    """QNX Neutrino IPC channel telemetry parsed from `pidin channels`."""

    pid: int
    chid: int
    process_name: str
    queue_depth: int
    clients: int
    avg_wait_us: float
    path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MemRegion:
    """Process memory mapping parsed from `pidin mem`."""

    pid: int
    process_name: str
    vaddr: str
    size_kb: int
    region_type: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SlogEntry:
    """Structured system log entry parsed from `slog2info`."""

    timestamp: str
    buffer: str
    severity: str
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TraceEvent:
    """Kernel trace event parsed from `traceprinter`."""

    timestamp_us: int
    cpu: int
    event_class: str
    event_type: str
    pid: int
    tid: int
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Finding:
    """Diagnostic finding produced by an analyzer."""

    id: str
    category: str
    severity: str
    title: str
    summary: str
    evidence: list[str] = field(default_factory=list)
    remediation: list[str] = field(default_factory=list)
    affected_entities: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class IncidentReport:
    """Aggregated QNX target incident report."""

    scenario_or_target: str
    health_score: int
    status: str
    findings: list[Finding] = field(default_factory=list)
    root_cause_narrative: str = ""
    remediation_commands: list[str] = field(default_factory=list)
    markdown_report: str = ""
    summary_metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_or_target": self.scenario_or_target,
            "health_score": self.health_score,
            "status": self.status,
            "findings": [f.to_dict() for f in self.findings],
            "root_cause_narrative": self.root_cause_narrative,
            "remediation_commands": list(self.remediation_commands),
            "markdown_report": self.markdown_report,
            "summary_metrics": dict(self.summary_metrics),
        }


@dataclass
class PolicyDecision:
    """Result of evaluating a target command against CommandPolicyGuard."""

    allowed: bool
    reason: str
    sanitized_cmd: str
    timestamp: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
