"""Diagnostic analyzers and QnxCopilotEngine for QNX Neutrino 8.0."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
import os
import re
from collections import Counter, defaultdict
from typing import Any

from .fixtures import SCENARIOS
from .models import Finding, IncidentReport, ThreadRecord
from .parsers import (
    parse_pidin_channels,
    parse_pidin_info,
    parse_pidin_mem,
    parse_pidin_threads,
    parse_slog2info,
    parse_traceprinter,
)
from .transports import QnxTransport, ReplaySimulatorTransport

SEVERITY_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}
SEVERITY_PENALTY = {"CRITICAL": 25, "HIGH": 12, "MEDIUM": 5, "LOW": 2}

_OWNER_RE = re.compile(r"pid:(\d+),tid:(\d+)")
_WAIT_US_RE = re.compile(r"wait_us=(\d+)")
_CLOCKPERIOD_RE = re.compile(r"\bClockPeriod\s*\(")
_TARGET32_RE = re.compile(r"(armle-v7|gcc_ntoarm(?!v8|64)|gcc_ntox86(?!_64))")
_SETAFFINITY_RE = re.compile(r"\bsched_setaffinity\s*\(")


class QnxCopilotEngine:
    """Core QNX Neutrino 8.0 diagnostic engine backed by a QnxTransport."""

    def __init__(self, transport: QnxTransport) -> None:
        self.transport = transport

    def list_scenarios(self) -> list[str]:
        """Return available Replay Simulator scenario names."""
        return sorted(SCENARIOS.keys())

    def evaluate_policy(self, command: str) -> dict[str, Any]:
        """Evaluate a command against the transport's CommandPolicyGuard."""
        decision = self.transport.policy_guard.evaluate(command)
        return {
            "transport": self.transport.name,
            "decision": decision.to_dict(),
            "audit_log_size": len(self.transport.policy_guard.audit_log),
        }

    def target_health(self, _snap: dict[str, Any] | None = None, _parsed: dict[str, Any] | None = None) -> dict[str, Any]:
        """Return parsed TargetInfo and basic resource utilization."""
        snap = self.transport.fetch_snapshot() if _snap is None else _snap
        info = _parsed["info"] if _parsed and "info" in _parsed else parse_pidin_info(snap.get("pidin_info", ""))
        threads = _parsed["threads"] if _parsed and "threads" in _parsed else parse_pidin_threads(snap.get("pidin_threads", ""))
        slog_entries = _parsed["slog"] if _parsed and "slog" in _parsed else parse_slog2info(snap.get("slog2", ""))

        free_pct = (
            round((info.free_mem_kb / info.total_mem_kb) * 100.0, 1)
            if info.total_mem_kb > 0
            else 0.0
        )
        crit_logs = sum(1 for e in slog_entries if e.severity == "CRITICAL")
        err_logs = sum(1 for e in slog_entries if e.severity == "ERROR")

        return {
            "transport": self.transport.name,
            "mode": self.transport.mode,
            "target": info.to_dict(),
            "free_mem_pct": free_pct,
            "thread_count": len(threads),
            "critical_log_count": crit_logs,
            "error_log_count": err_logs,
        }

    def process_tree(self) -> dict[str, Any]:
        """Group threads by PID and return scheduling summary."""
        snap = self.transport.fetch_snapshot()
        threads = parse_pidin_threads(snap.get("pidin_threads", ""))
        by_pid: dict[int, dict[str, Any]] = {}
        for t in threads:
            proc = by_pid.setdefault(
                t.pid,
                {
                    "pid": t.pid,
                    "primary_name": t.name,
                    "max_priority": t.priority,
                    "threads": [],
                },
            )
            proc["max_priority"] = max(proc["max_priority"], t.priority)
            proc["threads"].append(t.to_dict())

        processes = sorted(by_pid.values(), key=lambda p: p["pid"])
        return {
            "transport": self.transport.name,
            "process_count": len(processes),
            "thread_count": len(threads),
            "processes": processes,
        }

    def detect_priority_inversions(self, _snap: dict[str, Any] | None = None, _parsed: dict[str, Any] | None = None) -> dict[str, Any]:
        """Detect priority inversions where high-prio threads block on lower-prio holders."""
        snap = self.transport.fetch_snapshot() if _snap is None else _snap
        threads = _parsed["threads"] if _parsed and "threads" in _parsed else parse_pidin_threads(snap.get("pidin_threads", ""))
        thread_map: dict[tuple[int, int], ThreadRecord] = {
            (t.pid, t.tid): t for t in threads
        }
        runnable: list[ThreadRecord] | None = None
        runnable_prios: list[int] | None = None

        findings: list[Finding] = []
        inversions: list[dict[str, Any]] = []

        for waiter in threads:
            if waiter.state not in ("MUTEX", "CONDVAR") or not waiter.blocked_on:
                continue

            owner_match = _OWNER_RE.search(waiter.blocked_on)
            if not owner_match:
                continue

            owner_pid = int(owner_match.group(1))
            owner_tid = int(owner_match.group(2))
            owner = thread_map.get((owner_pid, owner_tid))
            if not owner or owner.priority >= waiter.priority:
                continue

            if runnable is None:
                runnable = sorted(
                    (t for t in threads if t.state in ("RUNNING", "READY")),
                    key=lambda t: t.priority,
                )
                runnable_prios = [t.priority for t in runnable]
            lo = bisect_right(runnable_prios, owner.priority)
            hi = bisect_left(runnable_prios, waiter.priority)
            preemptors = runnable[lo:hi]
            severity = "CRITICAL" if preemptors else "HIGH"
            preemptor_names = [f"{p.name}(pid:{p.pid},prio:{p.priority})" for p in preemptors]

            inversions.append(
                {
                    "waiter": waiter.to_dict(),
                    "owner": owner.to_dict(),
                    "preemptors": [p.to_dict() for p in preemptors],
                    "severity": severity,
                }
            )
            findings.append(
                Finding(
                    id=f"PRIO_INV_{waiter.pid}_{waiter.tid}",
                    category="scheduling",
                    severity=severity,
                    title=(
                        f"Priority inversion: {waiter.name} (prio {waiter.priority}) "
                        f"blocked on {owner.name} (prio {owner.priority})"
                    ),
                    summary=(
                        f"Thread {waiter.name} ({waiter.pid}:{waiter.tid}, prio {waiter.priority} {waiter.policy}) "
                        f"is blocked in {waiter.state} on {waiter.blocked_on}, held by {owner.name} "
                        f"({owner.pid}:{owner.tid}, prio {owner.priority} {owner.policy}). "
                        + (
                            f"Intermediate-priority threads preempting holder: {', '.join(preemptor_names)}."
                            if preemptors
                            else "No active intermediate preemptor observed in snapshot."
                        )
                    ),
                    evidence=[
                        f"Waiter: pid={waiter.pid} tid={waiter.tid} prio={waiter.priority} state={waiter.state} blocked_on={waiter.blocked_on}",
                        f"Holder: pid={owner.pid} tid={owner.tid} prio={owner.priority} state={owner.state}",
                    ]
                    + [f"Preemptor: {name}" for name in preemptor_names],
                    remediation=[
                        "Enable PTHREAD_PRIO_INHERIT on the shared pthread_mutexattr_t",
                        "Decouple low-priority telemetry from real-time sensor fusion locks via lock-free ring buffer",
                    ],
                    affected_entities=[
                        f"{waiter.name}:{waiter.pid}",
                        f"{owner.name}:{owner.pid}",
                    ],
                )
            )

        return {
            "transport": self.transport.name,
            "inversion_count": len(inversions),
            "inversions": inversions,
            "findings": [f.to_dict() for f in findings],
        }

    def audit_ipc_channels(self, _snap: dict[str, Any] | None = None, _parsed: dict[str, Any] | None = None) -> dict[str, Any]:
        """Audit QNX MsgSend/MsgReceive IPC channels and REPLY-blocked callers."""
        snap = self.transport.fetch_snapshot() if _snap is None else _snap
        channels = parse_pidin_channels(snap.get("pidin_channels", ""))
        threads = _parsed["threads"] if _parsed and "threads" in _parsed else parse_pidin_threads(snap.get("pidin_threads", ""))

        reply_by_prefix: dict[str, list[ThreadRecord]] = defaultdict(list)
        for t in threads:
            if t.state == "REPLY" and t.blocked_on:
                parts = t.blocked_on.split(":", 2)
                if len(parts) >= 2:
                    reply_by_prefix[f"{parts[0]}:{parts[1]}"].append(t)
        findings: list[Finding] = []
        congested: list[dict[str, Any]] = []

        for ch in channels:
            prefix = f"{ch.pid}:{ch.chid}"
            waiting_clients = [
                t for t in reply_by_prefix.get(prefix, ()) if t.blocked_on and t.blocked_on.startswith(prefix)
            ]
            is_congested = ch.queue_depth >= 8 or ch.avg_wait_us >= 5000.0 or len(waiting_clients) >= 3
            if not is_congested:
                continue

            severity = "CRITICAL" if (ch.queue_depth >= 16 or ch.avg_wait_us >= 10000.0) else "HIGH"
            congested.append(
                {
                    "channel": ch.to_dict(),
                    "reply_blocked_threads": [t.to_dict() for t in waiting_clients],
                    "severity": severity,
                }
            )
            findings.append(
                Finding(
                    id=f"IPC_STALL_{ch.pid}_{ch.chid}",
                    category="ipc",
                    severity=severity,
                    title=(
                        f"IPC channel starvation on {ch.process_name} "
                        f"({ch.path or f'chid:{ch.chid}'})"
                    ),
                    summary=(
                        f"Channel {ch.pid}:{ch.chid} ({ch.process_name}) has queue_depth={ch.queue_depth}, "
                        f"clients={ch.clients}, avg_wait={ch.avg_wait_us}us, with "
                        f"{len(waiting_clients)} threads blocked in REPLY state."
                    ),
                    evidence=[
                        f"Channel pid={ch.pid} chid={ch.chid} path={ch.path} queue_depth={ch.queue_depth} avg_wait_us={ch.avg_wait_us}",
                    ]
                    + [
                        f"REPLY-blocked: {t.name} (pid={t.pid}, prio={t.priority}) -> {t.blocked_on}"
                        for t in waiting_clients
                    ],
                    remediation=[
                        f"Increase worker thread pool or use MsgReceivePulse/non-blocking pulses in {ch.process_name}",
                        "Verify resource manager priority inheritance (_NTO_CHF_FIXED_PRIORITY disabled)",
                    ],
                    affected_entities=[ch.process_name] + [t.name for t in waiting_clients],
                )
            )

        return {
            "transport": self.transport.name,
            "channel_count": len(channels),
            "congested_count": len(congested),
            "channels": [c.to_dict() for c in channels],
            "congested_channels": congested,
            "findings": [f.to_dict() for f in findings],
        }

    def correlate_slog2(self, _snap: dict[str, Any] | None = None, _parsed: dict[str, Any] | None = None) -> dict[str, Any]:
        """Parse and correlate slog2info entries by severity and subsystem."""
        snap = self.transport.fetch_snapshot() if _snap is None else _snap
        entries = _parsed["slog"] if _parsed and "slog" in _parsed else parse_slog2info(snap.get("slog2", ""))
        counts = Counter(e.severity for e in entries)
        findings: list[Finding] = []

        severe = [e for e in entries if e.severity in {"CRITICAL", "ERROR"}]
        if severe:
            highest = "CRITICAL" if counts.get("CRITICAL", 0) > 0 else "ERROR"
            mapped_sev = "CRITICAL" if highest == "CRITICAL" else "HIGH"
            findings.append(
                Finding(
                    id="SLOG2_CRITICAL_EVENTS",
                    category="logs",
                    severity=mapped_sev,
                    title=f"slog2info recorded {len(severe)} CRITICAL/ERROR events",
                    summary=(
                        f"System log contains {counts.get('CRITICAL', 0)} CRITICAL, "
                        f"{counts.get('ERROR', 0)} ERROR, and {counts.get('WARNING', 0)} WARNING entries."
                    ),
                    evidence=[
                        f"[{e.severity}] {e.timestamp} {e.buffer} {e.code}: {e.message}"
                        for e in severe
                    ],
                    remediation=[
                        "Inspect full slog2 buffer with `slog2info -W -b <buffer>`",
                    ],
                    affected_entities=sorted({e.buffer for e in severe}),
                )
            )

        return {
            "transport": self.transport.name,
            "total_entries": len(entries),
            "severity_counts": dict(counts),
            "entries": [e.to_dict() for e in entries],
            "findings": [f.to_dict() for f in findings],
        }

    def diff_memory_leaks(self, _snap: dict[str, Any] | None = None, _parsed: dict[str, Any] | None = None) -> dict[str, Any]:
        """Diff two pidin mem snapshots (t0 vs t1) and check physical memory pressure."""
        snap = self.transport.fetch_snapshot() if _snap is None else _snap
        info = _parsed["info"] if _parsed and "info" in _parsed else parse_pidin_info(snap.get("pidin_info", ""))
        mem_t0 = parse_pidin_mem(snap.get("pidin_mem_t0", ""))
        mem_t1 = parse_pidin_mem(snap.get("pidin_mem_t1", ""))

        t0_map = {(r.pid, r.process_name, r.vaddr, r.region_type): r.size_kb for r in mem_t0}
        diffs: list[dict[str, Any]] = []
        findings: list[Finding] = []

        for r in mem_t1:
            key = (r.pid, r.process_name, r.vaddr, r.region_type)
            prev_kb = t0_map.get(key, 0)
            delta_kb = r.size_kb - prev_kb
            growth_pct = round((delta_kb / prev_kb) * 100.0, 1) if prev_kb > 0 else 100.0
            entry = {
                "pid": r.pid,
                "process_name": r.process_name,
                "vaddr": r.vaddr,
                "region_type": r.region_type,
                "t0_kb": prev_kb,
                "t1_kb": r.size_kb,
                "delta_kb": delta_kb,
                "growth_pct": growth_pct,
            }
            diffs.append(entry)

            if delta_kb >= 16384 or (growth_pct >= 50.0 and delta_kb >= 4096):
                sev = "CRITICAL" if delta_kb >= 131072 else "HIGH"
                findings.append(
                    Finding(
                        id=f"MEM_LEAK_{r.pid}_{r.region_type.upper()}",
                        category="memory",
                        severity=sev,
                        title=(
                            f"Memory growth in {r.process_name} ({r.region_type}): "
                            f"+{delta_kb} KB (+{growth_pct}%)"
                        ),
                        summary=(
                            f"Process {r.process_name} (pid {r.pid}) {r.region_type} region at {r.vaddr} "
                            f"grew from {prev_kb} KB to {r.size_kb} KB (+{delta_kb} KB)."
                        ),
                        evidence=[
                            f"t0={prev_kb}KB -> t1={r.size_kb}KB (delta=+{delta_kb}KB, +{growth_pct}%)",
                        ],
                        remediation=[
                            f"Audit {r.region_type} allocations/unmaps in {r.process_name}; verify shm_unlink() and munmap() paths",
                            "Run `ls -la /dev/shmem` and `pidin -p <pid> mem` to track unfreed handles",
                        ],
                        affected_entities=[f"{r.process_name}:{r.pid}"],
                    )
                )

        if info.total_mem_kb > 0 and (info.free_mem_kb / info.total_mem_kb) < 0.20:
            free_pct = round((info.free_mem_kb / info.total_mem_kb) * 100.0, 1)
            findings.append(
                Finding(
                    id="LOW_PHYSICAL_MEMORY",
                    category="memory",
                    severity="CRITICAL" if free_pct < 16.0 else "HIGH",
                    title=f"Low physical memory: {free_pct}% free ({info.free_mem_kb} KB / {info.total_mem_kb} KB)",
                    summary=(
                        f"Target {info.hostname} has only {free_pct}% free physical RAM, risking ENOMEM failures."
                    ),
                    evidence=[f"FreeMem: {info.free_mem_kb}KB / {info.total_mem_kb}KB ({free_pct}%)"],
                    remediation=["Reclaim leaked /dev/shmem objects and enforce rlimit / resource pool caps"],
                    affected_entities=[info.hostname],
                )
            )

        return {
            "transport": self.transport.name,
            "region_diffs": diffs,
            "findings": [f.to_dict() for f in findings],
        }

    def scan_trace_anomalies(self, _snap: dict[str, Any] | None = None) -> dict[str, Any]:
        """Scan `traceprinter` kernel trace events for deadline misses, IRQ storms, and stalls."""
        snap = self.transport.fetch_snapshot() if _snap is None else _snap
        events = parse_traceprinter(snap.get("trace", ""))
        findings: list[Finding] = []

        deadline_misses = [e for e in events if e.event_type == "DEADLINE_MISS"]
        if deadline_misses:
            findings.append(
                Finding(
                    id="TRACE_DEADLINE_MISS",
                    category="trace",
                    severity="CRITICAL",
                    title=f"Kernel trace captured {len(deadline_misses)} real-time deadline misses",
                    summary="Control loop exceeded its scheduling budget in traceprinter output.",
                    evidence=[
                        f"t={e.timestamp_us}us cpu={e.cpu} pid={e.pid} tid={e.tid}: {e.detail}"
                        for e in deadline_misses
                    ],
                    remediation=["Capture full ring with `tracelogger -r` and inspect preemption chain"],
                    affected_entities=[f"pid:{e.pid}" for e in deadline_misses],
                )
            )

        irq_events = [e for e in events if e.event_type == "INT_ENTR"]
        if len(irq_events) >= 4:
            findings.append(
                Finding(
                    id="TRACE_IRQ_BURST",
                    category="trace",
                    severity="HIGH",
                    title=f"Interrupt burst detected ({len(irq_events)} INT_ENTR events in trace window)",
                    summary="High-frequency hardware interrupts are preempting user-space resource managers.",
                    evidence=[
                        f"t={e.timestamp_us}us cpu={e.cpu}: {e.detail}"
                        for e in irq_events[:5]
                    ],
                    remediation=[
                        "Check ISR handler / InterruptAttachEvent() masking and IRQ affinity",
                    ],
                    affected_entities=["kernel-irq"],
                )
            )

        slow_ipc = []
        for e in events:
            if "wait_us=" in e.detail:
                m_wait = _WAIT_US_RE.search(e.detail)
                if m_wait:
                    w = int(m_wait.group(1))
                    if w >= 5000:
                        slow_ipc.append((e, w))
        if slow_ipc:
            findings.append(
                Finding(
                    id="TRACE_SLOW_IPC",
                    category="trace",
                    severity="HIGH",
                    title=f"Trace shows {len(slow_ipc)} high-latency MsgSend calls (>= 5000us)",
                    summary="Kernel trace confirms long synchronous IPC blocking.",
                    evidence=[
                        f"t={e.timestamp_us}us pid={e.pid} wait_us={w}: {e.detail}"
                        for e, w in slow_ipc
                    ],
                    remediation=["Profile server MsgReceive loop and offload blocking I/O"],
                    affected_entities=[f"pid:{e.pid}" for e, _ in slow_ipc],
                )
            )

        return {
            "transport": self.transport.name,
            "event_count": len(events),
            "deadline_miss_count": len(deadline_misses),
            "irq_entry_count": len(irq_events),
            "findings": [f.to_dict() for f in findings],
        }

    def check_build_matrix(self, project_dir: str | None = None, _snap: dict[str, Any] | None = None) -> dict[str, Any]:
        """Inspect QNX SDP 8.0 build files for qcc/arch flags and Linux->QNX porting pitfalls."""
        files: dict[str, str] = {}
        source_mode = "snapshot"

        if project_dir:
            source_mode = "filesystem"
            if os.path.isdir(project_dir):
                for root, _, filenames in os.walk(project_dir):
                    for fname in filenames:
                        if fname in {"CMakeLists.txt", "Makefile"} or fname.endswith(
                            (".c", ".cpp", ".h", ".hpp", ".cmake")
                        ):
                            fpath = os.path.join(root, fname)
                            rel = os.path.relpath(fpath, project_dir)
                            try:
                                with open(fpath, "r", encoding="utf-8", errors="replace") as fh:
                                    files[rel] = fh.read(32768)
                            except OSError:
                                continue
        else:
            snap = self.transport.fetch_snapshot() if _snap is None else _snap
            files = dict(snap.get("build_files", {}))

        findings: list[Finding] = []
        combined = "\n".join(files.values())

        if files:
            if any(os.path.basename(k) in {"CMakeLists.txt", "Makefile"} for k in files):
                if "_QNX_SOURCE" not in combined:
                    findings.append(
                        Finding(
                            id="BUILD_MISSING_QNX_SOURCE",
                            category="build",
                            severity="MEDIUM",
                            title="Missing -D_QNX_SOURCE feature test macro",
                            summary="QNX Neutrino 8.0 POSIX/QNX extensions require -D_QNX_SOURCE in compiler flags.",
                            evidence=["Checked build files; '_QNX_SOURCE' not found."],
                            remediation=["Add add_compile_definitions(_QNX_SOURCE) or -D_QNX_SOURCE"],
                            affected_entities=list(files.keys()),
                        )
                    )
                if "socket" not in combined and "lsocket" not in combined:
                    findings.append(
                        Finding(
                            id="BUILD_MISSING_LSOCKET",
                            category="build",
                            severity="MEDIUM",
                            title="Missing -lsocket linker flag for QNX networking",
                            summary="Unlike Linux glibc, QNX Neutrino separates BSD socket symbols into libsocket.",
                            evidence=["Checked build files; neither '-lsocket' nor 'socket' link library found."],
                            remediation=["Link against 'socket' (target_link_libraries(... PRIVATE socket) or -lsocket)"],
                            affected_entities=list(files.keys()),
                        )
                    )
            if "epoll_create" in combined or "epoll_wait" in combined or "sys/epoll.h" in combined:
                findings.append(
                    Finding(
                        id="BUILD_LINUX_EPOLL_PORTING",
                        category="build",
                        severity="HIGH",
                        title="Non-portable Linux epoll API detected in QNX source",
                        summary="Linux epoll_create/epoll_wait is not native on QNX Neutrino 8.0.",
                        evidence=["Found epoll reference in source files."],
                        remediation=["Replace epoll with QNX ionotify(), select(), or native MsgReceive() pulses"],
                        affected_entities=[k for k, v in files.items() if "epoll" in v],
                    )
                )
            if "pthread_mutex" in combined and "PTHREAD_PRIO_INHERIT" not in combined:
                findings.append(
                    Finding(
                        id="BUILD_NO_PRIO_INHERIT",
                        category="build",
                        severity="HIGH",
                        title="Mutexes initialized without PTHREAD_PRIO_INHERIT",
                        summary="Real-time QNX threads sharing mutexes without priority inheritance risk unbounded inversion.",
                        evidence=["Found pthread_mutex usage without PTHREAD_PRIO_INHERIT."],
                        remediation=["Call pthread_mutexattr_setprotocol(&attr, PTHREAD_PRIO_INHERIT)"],
                        affected_entities=[k for k, v in files.items() if "pthread_mutex" in v],
                    )
                )
            if "sched/aps.h" in combined or "SCHED_APS_" in combined:
                findings.append(
                    Finding(
                        id="BUILD_QNX8_DISCONTINUED_APS",
                        category="build",
                        severity="HIGH",
                        title="Discontinued QNX 7.x Adaptive Partitioning (APS) API detected",
                        summary="QNX OS 8.0 discontinued Adaptive Partitioning (APS); legacy sched/aps.h calls will fail to compile or run.",
                        evidence=["Found 'sched/aps.h' or 'SCHED_APS_' in project files."],
                        remediation=[
                            "Migrate to QNX 8.0 priority-based scheduling, SCHED_SPORADIC budgets, or QNX Containers",
                        ],
                        affected_entities=[
                            k for k, v in files.items() if "sched/aps.h" in v or "SCHED_APS_" in v
                        ],
                    )
                )
            if _CLOCKPERIOD_RE.search(combined):
                findings.append(
                    Finding(
                        id="BUILD_QNX8_REMOVED_CLOCKPERIOD",
                        category="build",
                        severity="HIGH",
                        title="Removed QNX 7.x ClockPeriod() syscall detected",
                        summary="ClockPeriod() returns ENOTSUP ('Not supported') on QNX OS 8.0.",
                        evidence=["Found ClockPeriod(...) call in source files."],
                        remediation=[
                            "Replace ClockPeriod() with clock_gettime(), ClockCycles(), or timer_create()",
                        ],
                        affected_entities=[
                            k for k, v in files.items() if _CLOCKPERIOD_RE.search(v)
                        ],
                    )
                )
            if _TARGET32_RE.search(combined):
                findings.append(
                    Finding(
                        id="BUILD_QNX8_32BIT_TARGET_DROPPED",
                        category="build",
                        severity="HIGH",
                        title="Dropped 32-bit QNX target architecture detected",
                        summary="QNX OS 8.0 dropped 32-bit armle-v7 and x86 targets in favor of 64-bit architectures.",
                        evidence=["Found 32-bit target specifier (armle-v7 / ntoarm / ntox86)."],
                        remediation=[
                            "Target 64-bit QNX 8.0 toolchains: qcc -Vgcc_ntoaarch64le, -Vgcc_ntox86_64, or -Vgcc_ntoriscv64",
                        ],
                        affected_entities=[
                            k for k, v in files.items() if _TARGET32_RE.search(v)
                        ],
                    )
                )
            if _SETAFFINITY_RE.search(combined):
                findings.append(
                    Finding(
                        id="BUILD_LINUX_SCHED_SETAFFINITY",
                        category="build",
                        severity="MEDIUM",
                        title="Linux-specific sched_setaffinity() detected",
                        summary="sched_setaffinity() is a Linux glibc API; QNX Neutrino 8.0 uses ThreadCtl runmasks for CPU pinning.",
                        evidence=["Found sched_setaffinity(...) call in source files."],
                        remediation=[
                            "Replace sched_setaffinity() with ThreadCtl(_NTO_TCTL_RUNMASK, ...)",
                        ],
                        affected_entities=[
                            k for k, v in files.items() if _SETAFFINITY_RE.search(v)
                        ],
                    )
                )

        return {
            "transport": self.transport.name,
            "source_mode": source_mode,
            "files_scanned": sorted(files.keys()),
            "findings": [f.to_dict() for f in findings],
        }

    def generate_incident_report(self) -> dict[str, Any]:
        """Run all analyzers on a single fetched snapshot, score target health 0-100, and build Markdown report."""
        snap = self.transport.fetch_snapshot()
        parsed = {
            "info": parse_pidin_info(snap.get("pidin_info", "")),
            "threads": parse_pidin_threads(snap.get("pidin_threads", "")),
            "slog": parse_slog2info(snap.get("slog2", "")),
        }
        health = self.target_health(_snap=snap, _parsed=parsed)
        prio = self.detect_priority_inversions(_snap=snap, _parsed=parsed)
        ipc = self.audit_ipc_channels(_snap=snap, _parsed=parsed)
        slog = self.correlate_slog2(_snap=snap, _parsed=parsed)
        mem = self.diff_memory_leaks(_snap=snap, _parsed=parsed)
        trace = self.scan_trace_anomalies(_snap=snap)
        build = self.check_build_matrix(_snap=snap)

        raw_findings = (
            prio["findings"]
            + ipc["findings"]
            + slog["findings"]
            + mem["findings"]
            + trace["findings"]
            + build["findings"]
        )
        findings = [Finding(**f) for f in raw_findings]
        findings.sort(key=lambda f: SEVERITY_RANK.get(f.severity, 0), reverse=True)

        penalty = sum(SEVERITY_PENALTY.get(f.severity, 0) for f in findings)
        health_score = max(0, min(100, 100 - penalty))

        if health_score < 50 or any(f.severity == "CRITICAL" for f in findings):
            status = "CRITICAL"
        elif health_score < 85 or findings:
            status = "DEGRADED"
        else:
            status = "HEALTHY"

        remediation_commands: list[str] = []
        seen_rem: set[str] = set()
        for f in findings:
            for r in f.remediation:
                if r not in seen_rem:
                    seen_rem.add(r)
                    remediation_commands.append(r)

        if findings:
            top = findings[0]
            narrative = (
                f"Target {health['target']['hostname']} ({health['target']['arch']}, QNX {health['target']['os_version']}) "
                f"is in {status} state (score {health_score}/100) with {len(findings)} diagnostic findings. "
                f"Primary issue: {top.title}. {top.summary}"
            )
        else:
            narrative = (
                f"Target {health['target']['hostname']} is HEALTHY (score 100/100) with no anomalies detected."
            )

        md_lines = [
            f"# QNX Incident Report: {health['target']['hostname']}",
            "",
            f"- **Transport**: `{self.transport.name}` ({self.transport.mode})",
            f"- **Status**: **{status}** (Health Score: **{health_score}/100**)",
            f"- **Target**: `{health['target']['os_name']} {health['target']['os_version']}` (`{health['target']['arch']}`, {health['target']['cpu_count']} CPUs)",
            f"- **Free Memory**: {health['free_mem_pct']}% ({health['target']['free_mem_kb']} KB / {health['target']['total_mem_kb']} KB)",
            "",
            "## Root Cause Narrative",
            narrative,
            "",
            f"## Ranked Findings ({len(findings)})",
        ]
        for idx, f in enumerate(findings, start=1):
            md_lines.append(f"### {idx}. [{f.severity}] {f.title}")
            md_lines.append(f.summary)
            for ev in f.evidence[:4]:
                md_lines.append(f"- Evidence: `{ev}`")
            md_lines.append("")

        md_lines.append("## Recommended Remediations")
        for rem in remediation_commands:
            md_lines.append(f"- {rem}")

        report = IncidentReport(
            scenario_or_target=self.transport.name,
            health_score=health_score,
            status=status,
            findings=findings,
            root_cause_narrative=narrative,
            remediation_commands=remediation_commands,
            markdown_report="\n".join(md_lines),
            summary_metrics={
                "priority_inversions": prio["inversion_count"],
                "congested_ipc_channels": ipc["congested_count"],
                "critical_or_error_logs": health["critical_log_count"] + health["error_log_count"],
                "trace_deadline_misses": trace["deadline_miss_count"],
                "trace_irq_entries": trace["irq_entry_count"],
                "total_findings": len(findings),
            },
        )
        return report.to_dict()

    def verify_determinism(
        self,
        baseline_scenario: str = "automotive_adas_inversion",
        verified_scenario: str | None = None,
    ) -> dict[str, Any]:
        """Compare a baseline fault state against a post-fix or live target state."""
        baseline_engine = QnxCopilotEngine(ReplaySimulatorTransport(baseline_scenario))
        baseline_report = baseline_engine.generate_incident_report()

        if verified_scenario:
            target_engine = QnxCopilotEngine(ReplaySimulatorTransport(verified_scenario))
        elif (
            self.transport.mode == "replay"
            and self.transport.name == f"replay:{baseline_scenario}"
            and "automotive_adas_verified" in SCENARIOS
        ):
            target_engine = QnxCopilotEngine(ReplaySimulatorTransport("automotive_adas_verified"))
        else:
            target_engine = self

        verified_report = target_engine.generate_incident_report()
        b_metrics = baseline_report["summary_metrics"]
        v_metrics = verified_report["summary_metrics"]

        health_delta = verified_report["health_score"] - baseline_report["health_score"]
        inversions_resolved = max(0, b_metrics["priority_inversions"] - v_metrics["priority_inversions"])
        deadlines_resolved = max(0, b_metrics["trace_deadline_misses"] - v_metrics["trace_deadline_misses"])
        ipc_resolved = max(0, b_metrics["congested_ipc_channels"] - v_metrics["congested_ipc_channels"])

        determinism_verified = (
            v_metrics["priority_inversions"] == 0
            and v_metrics["trace_deadline_misses"] == 0
            and v_metrics["congested_ipc_channels"] == 0
            and verified_report["health_score"] >= 85
        )

        return {
            "transport": target_engine.transport.name,
            "baseline": {
                "target": baseline_report["scenario_or_target"],
                "status": baseline_report["status"],
                "health_score": baseline_report["health_score"],
                "metrics": b_metrics,
            },
            "verified": {
                "target": verified_report["scenario_or_target"],
                "status": verified_report["status"],
                "health_score": verified_report["health_score"],
                "metrics": v_metrics,
            },
            "deltas": {
                "health_score_delta": health_delta,
                "priority_inversions_resolved": inversions_resolved,
                "deadline_misses_resolved": deadlines_resolved,
                "congested_ipc_channels_resolved": ipc_resolved,
            },
            "determinism_verified": determinism_verified,
            "summary": (
                f"Closed-loop check ({baseline_report['scenario_or_target']} -> {verified_report['scenario_or_target']}): "
                f"health {baseline_report['health_score']} -> {verified_report['health_score']} "
                f"(+{health_delta}), inversions resolved={inversions_resolved}, "
                f"deadline misses resolved={deadlines_resolved}, verified={determinism_verified}."
            ),
        }
