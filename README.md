# QNX MCP Copilot

AI-assisted, safety-critical real-time diagnostics, MCP JSON-RPC 2.0 server, and embedded dark-mode engineering dashboard for **QNX Neutrino 8.0** targets.

Built for the **QNX Global Hackathon** (Developer Tooling & Host Tools + Best Codelab / Tutorial). Zero external runtime dependencies: pure **Python 3.10+ stdlib**.

---

## Why QNX MCP Copilot?

Debugging real-time QNX Neutrino systems (ADAS sensor fusion, robotics resource managers, edge AI inference) requires correlating `pidin` thread states, `MsgSend`/`MsgReceive` IPC channel queues, `slog2info` logs, `pidin mem` snapshots, and `traceprinter` kernel events simultaneously.

`qnx-mcp-copilot` exposes all of those diagnostics as **11 structured MCP (Model Context Protocol) tools** over JSON-RPC 2.0, paired with:
- A **Safety-Critical Command Policy Guard** (strict read-only allowlist + shell metacharacter blocking + append-only audit log) so an AI assistant can never run `slay`, `rm`, `shutdown`, or command injection on a live QNX target.
- A **QNX 8.0 Truth & Breaking-Change Guardrail** (`qnx_build_matrix_check`) that catches QNX 7.x->8.0 pitfalls LLMs commonly hallucinate: discontinued Adaptive Partitioning (`sched/aps.h`), removed `ClockPeriod()`, dropped 32-bit `armle-v7`/`ntox86` targets, and Linux `epoll`/`sched_setaffinity` patterns.
- A **Closed-Loop Determinism Verifier** (`qnx_verify_determinism`) that compares before/after target snapshots to prove priority inversions and deadline misses are resolved.
- A **Deterministic Replay Simulator** with 4 realistic QNX Neutrino 8.0 scenarios (`automotive_adas_inversion`, `automotive_adas_verified`, `robotics_ipc_stall`, `edge_ai_shmem_leak`) so judges and developers can test everything in 10 seconds with zero hardware.
- **Live Target Transports** (`SshQnxTransport` and `QconnTransport`) for real QNX 8.0 QEMU VMs (`mkqnximage --type=qemu` or QSTI) or hardware boards (`x86_64`, `aarch64le`).
- An **Embedded Dark-Mode Web Dashboard** with Health Score gauge, Thread Priority & Mutex Blocking table, IPC Channel Queue heatmap, `slog2` Severity Timeline, Memory Growth Diff table, Interactive Policy Guard tester, and Interactive MCP JSON-RPC Playground.

Built to **complement BlackBerry's QNX Toolkit for Visual Studio Code and Momentics IDE**: QNX MCP Copilot brings bounded, deterministic QNX 8.0 telemetry into VS Code Copilot, Claude Code, Cursor, or any MCP-compatible host without putting non-deterministic AI inference on the real-time target.

---

## Live Dashboard Screenshots

### 1. Automotive ADAS Priority Inversion (`automotive_adas_inversion`)
![QNX MCP Copilot ADAS Priority Inversion](docs/qnx_dashboard_adas_inversion.png)

### 2. Robotics IPC Stall (`robotics_ipc_stall`)
![QNX MCP Copilot Robotics IPC Stall](docs/qnx_dashboard_robotics_ipc.png)

### 3. Safety-Critical Policy Guard & MCP JSON-RPC Playground
![QNX MCP Copilot Policy Guard and MCP Playground](docs/qnx_dashboard_policy_mcp.png)

---

## Architecture

```
+-------------------------------------------------------------------+
|  AI Coding Host (Claude Code / Cursor / Codex / Local LLM)        |
|  or Embedded Browser Dashboard (http://127.0.0.1:8765)            |
+-------------------------------+-----------------------------------+
                                |
                    MCP JSON-RPC 2.0 (stdio / HTTP)
                                |
+-------------------------------v-----------------------------------+
|  mcp_server.py (11 Structured Tools + JSON Schemas)               |
|  web_ui.py     (ThreadingHTTPServer + Dark-Mode Dashboard)        |
|  cli.py        (demo | mcp | audit | check-build | policy-check)  |
+-------------------------------+-----------------------------------+
                                |
+-------------------------------v-----------------------------------+
|  QnxCopilotEngine (analyzers.py)                                  |
|  - Priority Inversion Detector    - IPC Channel Queue Auditor     |
|  - slog2 Severity Correlator      - pidin mem Leak Differ         |
|  - traceprinter Anomaly Scanner   - QNX SDP 8.0 Build Checker     |
+-------------------------------+-----------------------------------+
                                |
+-------------------------------v-----------------------------------+
|  CommandPolicyGuard (policy.py) - Read-Only Allowlist + Audit Log |
+-------------------------------+-----------------------------------+
          |                     |                     |
+---------v---------+ +---------v---------+ +---------v---------+
| ReplaySimulator   | | SshQnxTransport   | | QconnTransport    |
| (4 QNX 8.0 Cases) | | (QNX 8.0 QEMU/HW) | | (TCP :8000)       |
+-------------------+ +-------------------+ +-------------------+
```

---

## Quickstart (10 Seconds, Zero Hardware Required)

```bash
cd /path/to/qnx-mcp-copilot

# 1. Start the interactive Web Dashboard (default: automotive_adas_inversion)
python3 -m qnx_mcp_copilot demo --port 8765
```

Open `http://127.0.0.1:8765` in your browser to explore:
- **Automotive ADAS (`automotive_adas_inversion`)**: priority-63 `lidar_fusion` thread blocked on `MUTEX` held by priority-10 `telemetry_uploader` preempted by priority-28 `map_tile_loader`.
- **Robotics IPC Stall (`robotics_ipc_stall`)**: `/dev/motor_ctrl` resource manager `MsgSend`/`MsgReceive` queue depth spike with `REPLY`-blocked control threads.
- **Edge AI Shmem Leak (`edge_ai_shmem_leak`)**: `/dev/shmem/tensor_ring` and `onnx_runtime` heap growth across two `pidin mem` snapshots.

### CLI Subcommands

```bash
# Run a full incident report in JSON or Markdown
python3 -m qnx_mcp_copilot audit --scenario automotive_adas_inversion --format md

# Audit a C/C++ codebase for QNX SDP 8.0 portability issues
python3 -m qnx_mcp_copilot check-build ./my_qnx_project

# Test the safety-critical policy guard
python3 -m qnx_mcp_copilot policy-check 'pidin -F "%a %b %N %p %H %J"'
python3 -m qnx_mcp_copilot policy-check 'slay -9 lidar_fusion'

# Run the MCP JSON-RPC 2.0 server over stdio
python3 -m qnx_mcp_copilot mcp --scenario automotive_adas_inversion
```

---

## Connecting to a Real QNX 8.0 QEMU Target (`QNX Everywhere`)

When running a QNX Neutrino 8.0 `x86_64` or `aarch64le` QEMU target (via `mkqnximage --type=qemu` or the official QNX Quick Start Target Image) with SSH or `qconn` enabled:

```bash
# Via SSH (BatchMode, read-only policy-enforced commands)
python3 -m qnx_mcp_copilot mcp --ssh qnxuser@127.0.0.1:2222
python3 -m qnx_mcp_copilot audit --ssh qnxuser@127.0.0.1:2222 --format md --out incident.md

# Via qconn (default port 8000)
python3 -m qnx_mcp_copilot mcp --qconn 192.168.10.50:8000
```

### Host OS & Environment Compatibility

| Component | Supported Platforms / Versions |
|---|---|
| **QNX MCP Copilot Host** | Python 3.10+ stdlib-only (Linux, macOS, Windows 11 / WSL2) |
| **QNX SDP 8.0 Toolchain** | Ubuntu 22.04/24.04 or Windows 11/WSL2 natively; macOS via Linux Docker container |
| **QNX Target** | QNX OS 8.0 (`8.0.x`) on QEMU (`x86_64`) or hardware (`aarch64le`, e.g. Raspberry Pi 4/5) |

---

## Claude Code / Cursor `.mcp.json` Configuration

Drop this into your project `.mcp.json` (or Cursor MCP settings):

```json
{
  "mcpServers": {
    "qnx-mcp-copilot": {
      "command": "python3",
      "args": [
        "-m",
        "qnx_mcp_copilot",
        "mcp",
        "--scenario",
        "automotive_adas_inversion"
      ]
    }
  }
}
```

For a live QNX 8.0 QEMU target over SSH, replace `"--scenario", "automotive_adas_inversion"` with `"--ssh", "qnxuser@127.0.0.1:2222"`.

---

## MCP Tools Reference (11 Tools)

| Tool Name | Purpose | Arguments |
|---|---|---|
| `qnx_target_health` | Target OS info, CPU/memory, health score, transport mode | `{}` |
| `qnx_process_tree` | Processes, threads, scheduling policies (`FIFO`/`RR`/`OTHER`/`SPORADIC`), states | `{}` |
| `qnx_priority_inversion_detect` | Detects high-priority threads blocked on mutexes held by lower-priority threads | `{}` |
| `qnx_ipc_channel_audit` | Audits `MsgSend`/`MsgReceive` channel queue depths and `REPLY` stalls | `{}` |
| `qnx_slog2_correlate` | Correlates `slog2info` entries by severity, buffer, and error code | `{}` |
| `qnx_memory_leak_diff` | Diffs two `pidin mem` snapshots (`heap`, `mmap`, `/dev/shmem`) | `{}` |
| `qnx_trace_anomaly_scan` | Scans `traceprinter` kernel events for deadline misses and IRQ bursts | `{}` |
| `qnx_build_matrix_check` | Audits C/C++ build files for QNX 8.0 breaking changes (`APS`, `ClockPeriod()`, `armle-v7`), `-lsocket`, `epoll`, `sched_setaffinity` | `{"project_dir": "..."}` (optional) |
| `qnx_policy_guard` | Evaluates a shell command against the read-only safety allowlist | `{"command": "..."}` (required) |
| `qnx_incident_report` | Unified incident report (0-100 score, ranked findings, Markdown report) | `{}` |
| `qnx_verify_determinism` | Closed-loop before/after verification comparing a baseline fault against a post-fix or live target | `{"baseline_scenario": "...", "verified_scenario": "..."}` (optional) |

---

## Safety-Critical Policy Guard Design

All commands sent to `SshQnxTransport` or `QconnTransport` pass through `CommandPolicyGuard`:
1. **Strict Allowlist**: Only read-only diagnostic commands (`pidin`, `slog2info`, `uname`, `hogs`, `tracelogger -r`, `ls /dev/shmem`, `cat /proc/...`) are permitted.
2. **Metacharacter Rejection**: Rejects `;`, `|`, `&&`, `$(`, and backticks to prevent command chaining or injection.
3. **Destructive Command Blocking**: Explicitly blocks `slay`, `shutdown`, `rm`, `dd`, `kill`, `chmod`, `mount`.
4. **Append-Only Audit Log**: Every evaluation records a timestamped `PolicyDecision(allowed, reason, sanitized_cmd)`.

---

## License

MIT License.
