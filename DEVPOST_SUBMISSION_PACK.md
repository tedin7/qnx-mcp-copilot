# Devpost Submission Pack: QNX MCP Copilot

Copy-paste ready fields for `https://devpost.com/submit-to/31083-qnx-global-hackathon/manage/submissions`.

---

## 1. Basic Information

- **Project Name:** `QNX MCP Copilot`
- **Tagline (58 chars, <=60 limit):** `AI-native MCP debugger & safety guard for QNX 8.0 targets`
- **Public GitHub Repository URL:** `https://github.com/tedin7/qnx-mcp-copilot`
- **Codelab / Tutorial URL:** `https://github.com/tedin7/qnx-mcp-copilot/blob/main/CODELAB.md`
- **Target Prize Categories:**
  - `Best of Developer Tooling & Host Tools ($4,000)`
  - `Grand Prize ($10,000)`
  - `Best Codelab / Tutorial ($3,500)`
  - `Best use of QNX-specific Technologies ($3,500)`

---

## 2. Built With (Tags)

`qnx`, `qnx-neutrino-8.0`, `python`, `mcp`, `model-context-protocol`, `json-rpc`, `ai-agent`, `real-time-os`, `safety-critical`, `ssh`, `qconn`, `adas`, `robotics`

---

## 3. Project Story (Copy-Paste Markdown)

### Inspiration

Debugging real-time QNX Neutrino 8.0 systems in automotive ADAS, industrial robotics, and edge AI requires correlating multiple low-level OS signals at once: `pidin` thread scheduling states, `MsgSend`/`MsgReceive`/`REPLY` IPC channel queues, `slog2info` severity timelines, `pidin mem` heap and `/dev/shmem` snapshots, and `traceprinter` kernel events.

When developers connect modern AI coding assistants (Claude Code, Cursor, Codex, or local LLMs) to embedded targets, two problems immediately arise:
1. **Unstructured Telemetry:** Raw CLI dumps flood context windows without highlighting root causes like priority inversions or IPC stalls.
2. **Safety Risk:** Giving an autonomous AI agent an unrestricted shell on a real-time QNX target risks destructive commands (`slay -9`, `rm`, `shutdown`, or shell injection) against safety-critical processes.

We built **QNX MCP Copilot** to give AI hosts structured, deterministic QNX Neutrino 8.0 observability through the Model Context Protocol (MCP) while enforcing a strict read-only safety boundary.

### What it does

QNX MCP Copilot is a zero-dependency Python 3.10+ developer tool, MCP JSON-RPC 2.0 server, and embedded dark-mode Web Dashboard tailored for QNX Neutrino 8.0:

- **10 Structured MCP Tools (`stdio` & HTTP JSON-RPC 2.0):**
  - `qnx_target_health`: OS metadata, CPU/memory overview, and computed 0-100 target health score.
  - `qnx_process_tree`: Processes, threads, scheduling policies (`FIFO`, `RR`, `OTHER`, `SPORADIC`), and thread states.
  - `qnx_priority_inversion_detect`: Pinpoints high-priority threads blocked on a `MUTEX` held by lower-priority threads and detects preemption chains.
  - `qnx_ipc_channel_audit`: Audits `MsgSend`/`MsgReceive` channel queue depths and `REPLY`-blocked client threads.
  - `qnx_slog2_correlate`: Correlates `slog2info` logs by severity, buffer, and error signatures.
  - `qnx_memory_leak_diff`: Diffs two `pidin mem` snapshots across heap, `mmap`, and `/dev/shmem` regions.
  - `qnx_trace_anomaly_scan`: Scans `traceprinter` kernel events for scheduling deadline misses and IRQ bursts.
  - `qnx_build_matrix_check`: Audits C/C++ Makefiles and CMakeLists for QNX SDP 8.0 migration pitfalls (`-lsocket`, `epoll`, architecture flags).
  - `qnx_policy_guard`: Evaluates candidate target commands against the safety-critical read-only policy.
  - `qnx_incident_report`: Generates a unified incident report with ranked findings in JSON or Markdown.
- **Safety-Critical Command Policy Guard:** Enforces a strict read-only allowlist (`pidin`, `slog2info`, `uname`, `hogs`, `tracelogger -r`, `ls /dev/shmem`, `cat /proc/...`), rejects shell metacharacters (`;`, `|`, `&&`, `$(`, backticks), blocks destructive commands (`slay`, `shutdown`, `rm`, `dd`, `kill`, `chmod`, `mount`), and records an append-only audit log.
- **Deterministic Replay Simulator (Zero-Hardware Demo):** Ships with 3 realistic QNX 8.0 incident scenarios (`automotive_adas_inversion`, `robotics_ipc_stall`, `edge_ai_shmem_leak`) so anyone can evaluate the full MCP server and dashboard in 10 seconds.
- **Live Target Transports:** Supports `SshQnxTransport` (BatchMode SSH) and `QconnTransport` (TCP port 8000) for real QNX 8.0 QEMU VMs or hardware boards.
- **Embedded Dark-Mode Engineering Dashboard:** Provides a live Health Score gauge, Thread Priority & Mutex Blocking table, IPC Queue heatmap, `slog2` Severity Timeline, Memory Growth Diff table, Interactive Policy Guard tester, and Interactive MCP JSON-RPC Playground.

### How we built it

- **Pure Python 3.10+ Stdlib:** Zero third-party runtime dependencies (`http.server.ThreadingHTTPServer`, `json`, `subprocess`, `socket`, `unittest`), making it trivial to run on any host workstation or CI pipeline alongside QNX SDP 8.0.
- **Modular Transport Abstraction:** `QnxTransport` cleanly separates diagnostic analyzers (`QnxCopilotEngine`) from data collection (`ReplaySimulatorTransport`, `SshQnxTransport`, `QconnTransport`), ensuring every command passes through `CommandPolicyGuard` before reaching a live target.
- **Self-Contained Codelab & Test Suite:** Authored `CODELAB.md` with step-by-step exercises and verified all analyzers, MCP JSON-RPC endpoints, transports, and policy rules with a 45-test `unittest` suite.

### Challenges we ran into

- Designing deterministic, realistic QNX Neutrino 8.0 `pidin`, `slog2info`, `pidin mem`, and `traceprinter` fixtures that faithfully reproduce multi-hop priority inversions and `MsgSend`/`REPLY` IPC deadlocks without requiring a live QNX license on the evaluator's machine.
- Balancing flexible diagnostic command arguments (such as `pidin -F` format strings) with strict metacharacter rejection so safe flags work while command chaining and subshell injection are reliably blocked.

### Accomplishments that we're proud of

- **Zero-dependency portability:** Runs out of the box on Python 3.10+ with `python3 -m qnx_mcp_copilot demo`.
- **Safety-first AI integration:** Demonstrates how AI coding assistants can inspect real-time QNX targets safely without risking destructive side effects.
- **45/45 automated tests passing** across policy enforcement, trace/IPC/memory analyzers, MCP JSON-RPC 2.0 handlers, CLI commands, and the embedded HTTP dashboard.

### What we learned

- Structuring OS telemetry into narrow, schema-validated MCP tools dramatically improves AI root-cause accuracy compared to dumping raw terminal output.
- Pairing an interactive web dashboard with the exact same MCP backend lets human engineers and AI agents share a single source of truth during incident triage.

### What's next for QNX MCP Copilot

- Live `tracelogger` binary `.kev` stream parsing and continuous time-series charting in the Web Dashboard.
- Automated QNX Momentics / VS Code extension packaging for one-click `.mcp.json` provisioning against QNX 8.0 QEMU targets.
- Read-only adaptive partitioning scheduler (APS) budget utilization analyzer.

---

## 4. Video Recording Checklist (2-3 Minutes)

1. **0:00 - 0:25 | Problem & Architecture:** Show `README.md` architecture diagram and explain why AI agents need structured QNX 8.0 telemetry plus a read-only safety guard.
2. **0:25 - 1:05 | Zero-Hardware Live Dashboard (`automotive_adas_inversion`):** Run `python3 -m qnx_mcp_copilot demo --port 8765`, open `http://127.0.0.1:8765`, highlight the Health Score, priority-63 `lidar_fusion` mutex inversion, and `slog2` timeline.
3. **1:05 - 1:35 | Scenario Switching (`robotics_ipc_stall` & `edge_ai_shmem_leak`):** Switch scenarios in the top dropdown to show `/dev/motor_ctrl` IPC queue saturation and `/dev/shmem/tensor_ring` memory growth.
4. **1:35 - 2:10 | Safety-Critical Policy Guard & MCP Playground:** Click `slay -9 lidar_fusion` in the Policy Guard panel to show it blocked and logged, then execute `qnx_priority_inversion_detect` in the MCP JSON-RPC Playground.
5. **2:10 - 2:35 | CLI, Codelab & Tests:** Run `python3 -m qnx_mcp_copilot audit --scenario automotive_adas_inversion --format md` and `python3 -m unittest discover -s tests -v` (45/45 PASS), and point to `CODELAB.md`.
