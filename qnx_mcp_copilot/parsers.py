"""Parsers for QNX Neutrino 8.0 diagnostic command outputs."""

from __future__ import annotations

import re

from .models import (
    ChannelRecord,
    MemRegion,
    SlogEntry,
    TargetInfo,
    ThreadRecord,
    TraceEvent,
)


_NON_NUM_RE = re.compile(r"[^0-9.]")
_NON_DIGIT_RE = re.compile(r"[^0-9]")
_CPU_RE = re.compile(r"CPU:([A-Za-z0-9_]+)")
_REL_RE = re.compile(r"Release:([0-9A-Za-z._-]+)")
_MEM_RE = re.compile(r"FreeMem:([0-9.]+[KMGB]*)/([0-9.]+[KMGB]*)", re.IGNORECASE)
_QNX_RE = re.compile(r"^([A-Za-z0-9_]+)\s+CPU:")
_HOST_RE = re.compile(r"^(?:Hostname|Node)\s*:\s*(\S+)", re.IGNORECASE)
_CPUS_RE = re.compile(r"^CPUs\s*:\s*(\d+)", re.IGNORECASE)
_PROC_RE = re.compile(r"^Processor(\d+)\s*:", re.IGNORECASE)
_UPTIME_RE = re.compile(r"^Uptime\s*:\s*(.+)$", re.IGNORECASE)
_BUILD_RE = re.compile(r"^(?:KernelBuild|Build)\s*:\s*(.+)$", re.IGNORECASE)
_STATE_ALPHA_RE = re.compile(r"^[A-Z_]+$")
_VALID_POLICIES = frozenset({"FIFO", "RR", "OTHER", "SPORADIC"})
_VALID_STATES = frozenset({
    "READY",
    "RUNNING",
    "RECEIVE",
    "REPLY",
    "MUTEX",
    "CONDVAR",
    "NANOSLEEP",
    "WAITTHREAD",
    "SEM",
    "SIGWAITINFO",
    "DEAD",
})
_POLICY_SUFFIX_MAP = {"f": "FIFO", "r": "RR", "o": "OTHER", "s": "SPORADIC",
                      "F": "FIFO", "R": "RR", "O": "OTHER", "S": "SPORADIC"}
_VALID_MEM_TYPES = frozenset({"heap", "mmap", "shmem", "stack", "code", "data"})
_SLOG_ISO_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)\s+(\S+)\s+(CRITICAL|ERROR|WARNING|INFO|DEBUG)\s+(\S+)\s+(.+)$",
    re.IGNORECASE,
)
_SLOG_QNX_RE = re.compile(
    r"^([A-Z][a-z]{2}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+(\S+)\s+(CRITICAL|ERROR|WARNING|INFO|DEBUG)\s+(\S+)\s+(.+)$",
    re.IGNORECASE,
)
_SLOG_SEV_RE = re.compile(r"\b(CRITICAL|ERROR|WARNING|INFO|DEBUG)\b", re.IGNORECASE)


def _to_float_fast(s: str) -> float:
    try:
        return float(s)
    except ValueError:
        cleaned = _NON_NUM_RE.sub("", s)
        return float(cleaned) if cleaned else 0.0


def _parse_mem_kb(value: str) -> int:
    """Convert memory size tokens like '512M', '1024K', '4096' to integer KB."""
    token = value.strip().upper()
    if not token:
        return 0
    if token.endswith("GB"):
        return int(_to_float_fast(token[:-2]) * 1048576)
    if token.endswith("G"):
        return int(_to_float_fast(token[:-1]) * 1048576)
    if token.endswith("MB"):
        return int(_to_float_fast(token[:-2]) * 1024)
    if token.endswith("M"):
        return int(_to_float_fast(token[:-1]) * 1024)
    if token.endswith("KB"):
        return int(_to_float_fast(token[:-2]))
    if token.endswith("K"):
        return int(_to_float_fast(token[:-1]))
    if token.endswith("B"):
        return int(_to_float_fast(token[:-1]) // 1024)
    if token.isdigit():
        return int(token)
    digits = _NON_DIGIT_RE.sub("", token)
    return int(digits) if digits else 0


def parse_pidin_info(text: str) -> TargetInfo:
    """Parse `pidin info` output into a TargetInfo dataclass."""
    hostname = "unknown-qnx"
    os_name = "QNX"
    os_version = "8.0.0"
    arch = "unknown"
    cpu_count = 1
    uptime_sec = 0
    free_mem_kb = 0
    total_mem_kb = 0
    kernel_build = ""

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        # Standard pidin info header: "CPU:AARCH64 Release:8.0.0  FreeMem:1420MB/4096MB ..."
        if "CPU:" in line or "Release:" in line or "FreeMem:" in line:
            cpu_match = _CPU_RE.search(line)
            if cpu_match:
                arch = cpu_match.group(1).lower()
            rel_match = _REL_RE.search(line)
            if rel_match:
                os_version = rel_match.group(1)
            mem_match = _MEM_RE.search(line)
            if mem_match:
                free_mem_kb = _parse_mem_kb(mem_match.group(1))
                total_mem_kb = _parse_mem_kb(mem_match.group(2))
            qnx_match = _QNX_RE.search(line)
            if qnx_match:
                os_name = qnx_match.group(1)

        # Hostname line: "Hostname: adas-ecu-01" or "node: ..."
        host_match = _HOST_RE.match(line)
        if host_match:
            hostname = host_match.group(1)

        # CPUs count: "CPUs: 8" or "Processor1: ..."
        cpus_match = _CPUS_RE.match(line)
        if cpus_match:
            cpu_count = int(cpus_match.group(1))
        else:
            proc_match = _PROC_RE.match(line)
            if proc_match:
                cpu_count = max(cpu_count, int(proc_match.group(1)))

        # Uptime: "Uptime: 12450s" or "Uptime: 03:27:30"
        up_match = _UPTIME_RE.match(line)
        if up_match:
            val = up_match.group(1).strip()
            if val.endswith("s") and val[:-1].isdigit():
                uptime_sec = int(val[:-1])
            elif val.isdigit():
                uptime_sec = int(val)
            elif ":" in val:
                parts = [int(p) for p in val.split(":") if p.isdigit()]
                if len(parts) == 3:
                    uptime_sec = parts[0] * 3600 + parts[1] * 60 + parts[2]

        # Build / Kernel: "KernelBuild: ..." or "BootTime: ..."
        build_match = _BUILD_RE.match(line)
        if build_match:
            kernel_build = build_match.group(1).strip()

    return TargetInfo(
        hostname=hostname,
        os_name=os_name,
        os_version=os_version,
        arch=arch,
        cpu_count=cpu_count,
        uptime_sec=uptime_sec,
        free_mem_kb=free_mem_kb,
        total_mem_kb=total_mem_kb,
        kernel_build=kernel_build,
    )


def parse_pidin_threads(text: str) -> list[ThreadRecord]:
    """Parse QNX Neutrino `pidin -F "%a %b %N %p %H %J"` thread lines.

    Expected columns per line:
      pid  tid  name  priority_with_or_without_policy  [policy]  state  [blocked_on]  [cpu_ms]
    Supports both `63f` / `10r` QNX priority+policy tokens and separate `63 FIFO` columns.
    """
    records: list[ThreadRecord] = []
    valid_policies = _VALID_POLICIES
    valid_states = _VALID_STATES
    policy_suffix_map = _POLICY_SUFFIX_MAP
    state_alpha_match = _STATE_ALPHA_RE.match

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line[0] == "#":
            continue
        tokens = line.split()
        n_tok = len(tokens)
        if n_tok < 5 or not tokens[0].isdigit() or not tokens[1].isdigit():
            continue

        pid = int(tokens[0])
        tid = int(tokens[1])
        name = tokens[2]

        prio_tok = tokens[3]
        idx = 4
        if prio_tok.isdigit():
            priority = int(prio_tok)
            policy = "OTHER"
        elif len(prio_tok) > 1 and prio_tok[-1] in policy_suffix_map and prio_tok[:-1].isdigit():
            priority = int(prio_tok[:-1])
            policy = policy_suffix_map[prio_tok[-1]]
        else:
            continue

        if idx < n_tok:
            cand_pol = tokens[idx].upper()
            if cand_pol in valid_policies:
                policy = cand_pol
                idx += 1

        if idx >= n_tok:
            continue

        state = tokens[idx].upper()
        if state not in valid_states and not state_alpha_match(state):
            continue
        idx += 1

        blocked_on: str | None = None
        if idx < n_tok:
            cand = tokens[idx]
            if cand != "-" and cand.lower() != "none":
                blocked_on = cand
            idx += 1

        cpu_time_ms = 0.0
        if idx < n_tok:
            cpu_tok = tokens[idx].rstrip("ms")
            try:
                cpu_time_ms = float(cpu_tok)
            except ValueError:
                cpu_time_ms = 0.0

        records.append(
            ThreadRecord(
                pid=pid,
                tid=tid,
                name=name,
                priority=priority,
                policy=policy,
                state=state,
                blocked_on=blocked_on,
                cpu_time_ms=cpu_time_ms,
            )
        )

    return records


def parse_pidin_channels(text: str) -> list[ChannelRecord]:
    """Parse QNX `pidin channels` lines into ChannelRecord items.

    Expected format:
      pid  chid  process_name  queue_depth  clients  avg_wait_us  [path]
    """
    records: list[ChannelRecord] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        if len(tokens) < 6:
            continue
        if not tokens[0].isdigit() or not tokens[1].isdigit():
            continue

        pid = int(tokens[0])
        chid = int(tokens[1])
        process_name = tokens[2]
        try:
            queue_depth = int(tokens[3])
            clients = int(tokens[4])
            avg_wait_us = float(tokens[5].rstrip("us"))
        except ValueError:
            continue

        path = tokens[6] if len(tokens) >= 7 else ""
        records.append(
            ChannelRecord(
                pid=pid,
                chid=chid,
                process_name=process_name,
                queue_depth=queue_depth,
                clients=clients,
                avg_wait_us=avg_wait_us,
                path=path,
            )
        )
    return records


def parse_pidin_mem(text: str) -> list[MemRegion]:
    """Parse QNX `pidin mem` lines into MemRegion items.

    Expected format:
      pid  process_name  vaddr  size_kb  region_type
    """
    regions: list[MemRegion] = []
    valid_types = {"heap", "mmap", "shmem", "stack", "code", "data"}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        if len(tokens) < 5:
            continue
        if not tokens[0].isdigit():
            continue

        pid = int(tokens[0])
        process_name = tokens[1]
        vaddr = tokens[2]
        size_kb = _parse_mem_kb(tokens[3])
        region_type = tokens[4].lower()
        if region_type not in valid_types:
            region_type = "mmap"

        regions.append(
            MemRegion(
                pid=pid,
                process_name=process_name,
                vaddr=vaddr,
                size_kb=size_kb,
                region_type=region_type,
            )
        )
    return regions


def parse_slog2info(text: str) -> list[SlogEntry]:
    """Parse `slog2info` lines into SlogEntry items.

    Supports formats such as:
      Jan 01 00:12:44.123  adas_fusion.102  ERROR  [0x104]  Watchdog heartbeat missed
      2026-12-07T06:40:01.120Z  lidar_fusion  CRITICAL  WD_001  Frame deadline missed
    """
    entries: list[SlogEntry] = []
    iso_match_fn = _SLOG_ISO_RE.match
    qnx_match_fn = _SLOG_QNX_RE.match
    sev_search_fn = _SLOG_SEV_RE.search

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line[0] == "#" or line[:9].lower() == "timestamp":
            continue

        # Fast-path dispatch on first character (digit -> ISO timestamp, letter -> Mmm DD)
        c0 = line[0]
        if c0.isdigit():
            iso_match = iso_match_fn(line)
            if iso_match:
                entries.append(
                    SlogEntry(
                        timestamp=iso_match.group(1),
                        buffer=iso_match.group(2),
                        severity=iso_match.group(3).upper(),
                        code=iso_match.group(4),
                        message=iso_match.group(5).strip(),
                    )
                )
                continue
        elif c0.isalpha():
            qnx_match = qnx_match_fn(line)
            if qnx_match:
                entries.append(
                    SlogEntry(
                        timestamp=qnx_match.group(1),
                        buffer=qnx_match.group(2),
                        severity=qnx_match.group(3).upper(),
                        code=qnx_match.group(4),
                        message=qnx_match.group(5).strip(),
                    )
                )
                continue

        # Fallback generic match if severity keyword is present
        sev_m = sev_search_fn(line)
        if sev_m:
            before = line[: sev_m.start()].strip().split()
            after = line[sev_m.end() :].strip()
            ts = before[0] if before else "00:00:00.000"
            buf = before[1] if len(before) > 1 else "system"
            after_parts = after.split(None, 1)
            code = after_parts[0] if after_parts else "0"
            msg = after_parts[1] if len(after_parts) > 1 else ""
            entries.append(
                SlogEntry(
                    timestamp=ts,
                    buffer=buf,
                    severity=sev_m.group(1).upper(),
                    code=code,
                    message=msg,
                )
            )

    return entries


def parse_traceprinter(text: str) -> list[TraceEvent]:
    """Parse `traceprinter` kernel trace lines into TraceEvent items.

    Expected format:
      timestamp_us  cpu  event_class  event_type  pid  tid  detail...
    """
    events: list[TraceEvent] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split(None, 6)
        if len(tokens) < 7:
            continue
        try:
            ts_us = int(tokens[0].rstrip("us"))
            cpu = int(tokens[1].lstrip("CPUcpu:"))
            event_class = tokens[2].upper()
            event_type = tokens[3].upper()
            pid = int(tokens[4])
            tid = int(tokens[5])
            detail = tokens[6].strip()
        except ValueError:
            continue

        events.append(
            TraceEvent(
                timestamp_us=ts_us,
                cpu=cpu,
                event_class=event_class,
                event_type=event_type,
                pid=pid,
                tid=tid,
                detail=detail,
            )
        )
    return events
