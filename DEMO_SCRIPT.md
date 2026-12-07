# Devpost Demo Video Script (2m 45s) & Submission Fields

**Total Runtime:** 2 minutes 45 seconds  
**Resolution:** 1920x1080 (dark terminal + browser side-by-side or clean full-screen cuts)

---

## Shot-by-Shot Script

### Scene 1 (0:00 - 0:25) - The Problem & 10-Second Launch
- **Visual:** Terminal window in `/path/to/qnx-mcp-copilot`.
- **Exact Command:**
  ```bash
  python3 -m qnx_mcp_copilot demo --port 8765
  ```
- **Voiceover / Callout:**
  "Debugging real-time QNX Neutrino 8.0 targets means correlating `pidin` thread priorities, `MsgSend` IPC queues, `slog2info` logs, `pidin mem` diffs, and `traceprinter` events. QNX MCP Copilot turns all of that into 11 structured MCP tools plus an embedded dark-mode dashboard with zero external dependencies, sitting cleanly beside BlackBerry's QNX Toolkit for VS Code."
- **Visual Callout:** Highlight the printed `.mcp.json` snippet and `http://127.0.0.1:8765`.

### Scene 2 (0:25 - 1:05) - ADAS Priority Inversion Diagnosis in Browser
- **Visual:** Open `http://127.0.0.1:8765` showing `automotive_adas_inversion`.
- **Action:** Point to the Health Score Gauge, Root-Cause Findings, and Thread Priority & Mutex Blocking table.
- **Voiceover / Callout:**
  "Here on our QNX 8.0 aarch64 ADAS node, the Health Score drops immediately. `qnx_priority_inversion_detect` pinpoints priority-63 `lidar_fusion` blocked on a `MUTEX` held by priority-10 `telemetry_uploader`, which was preempted by priority-28 `map_tile_loader`, while `slog2info` and `traceprinter` confirm the deadline miss."

### Scene 3 (1:05 - 1:35) - Robotics IPC Stall & Edge AI Shmem Leak
- **Visual:** Switch scenario dropdown to `Robotics - IPC Channel Stall`, then to `Edge AI - /dev/shmem Leak`.
- **Action:** Show the IPC Channel Queue Heatmap spiking on `/dev/motor_ctrl`, then show the Memory Growth Diff (`t0` vs `t1`) highlighting `/dev/shmem/tensor_ring` and `onnx_runtime` heap growth.
- **Voiceover / Callout:**
  "Switching to Robotics IPC Stall exposes `MsgSend`/`MsgReceive` queue depth spikes on `/dev/motor_ctrl`. Switching to Edge AI Shmem Leak diffs two `pidin mem` snapshots to catch `/dev/shmem/tensor_ring` growth before OOM."

### Scene 4 (1:35 - 2:05) - Safety-Critical Policy Guard & Live MCP Console
- **Visual:** Scroll to the Safety-Critical Policy Guard Tester and Interactive MCP JSON-RPC Console.
- **Action:** Click `pidin threads` (allowed), then click `slay -9 (blocked)` and `shell injection (blocked)`. Then click `Call MCP Tool` for `qnx_verify_determinism`.
- **Voiceover / Callout:**
  "An AI assistant must never run destructive commands on a safety-critical QNX target. Every SSH or `qconn` command passes through `CommandPolicyGuard`, allowing read-only diagnostics while blocking `slay`, `shutdown`, and shell metacharacters. Right below, the live MCP JSON-RPC 2.0 console runs `qnx_verify_determinism` to prove our `PTHREAD_PRIO_INHERIT` fix raises Health Score from CRITICAL to 100/100."

### Scene 5 (2:05 - 2:45) - CLI Audit, Build Matrix Check & Live QNX 8.0 QEMU Ready
- **Visual:** Terminal window.
- **Exact Commands:**
  ```bash
  python3 -m qnx_mcp_copilot audit --scenario automotive_adas_inversion --format md
  python3 -m qnx_mcp_copilot check-build .
  python3 -m qnx_mcp_copilot mcp --scenario automotive_adas_inversion
  ```
- **Voiceover / Callout:**
  "From the CLI, engineers can export Markdown incident reports, catch QNX 7.x to 8.0 breaking changes (discontinued APS, removed `ClockPeriod()`, 32-bit `armle-v7`, Linux `epoll`, `-lsocket`), or attach directly to a live QNX 8.0 QEMU target via `--ssh` or `--qconn`. Built in pure Python 3.10+ stdlib with a 15-minute Codelab included. Thank you!"

---

## Devpost Submission Text Fields (Copy-Paste Ready)

- **Project Name:** `QNX MCP Copilot`
- **Tagline (<= 60 chars):** `AI-native MCP server & safety-guarded diagnostics for QNX 8.0`
- **Track / Category:** `Developer Tooling & Host Tools` + `Best Codelab / Tutorial`
- **Built With:** `python`, `qnx`, `qnx-neutrino-8`, `mcp`, `json-rpc`, `qemu`, `ssh`, `qconn`, `html5`
- **Elevator Pitch:**
  QNX MCP Copilot is a zero-dependency Python 3.10+ Model Context Protocol (MCP) JSON-RPC 2.0 server, embedded dark-mode Web Dashboard, and CLI for QNX Neutrino 8.0 real-time debugging. It exposes 11 structured diagnostic tools (priority inversion detection, `MsgSend`/`MsgReceive` IPC channel auditing, `slog2info` correlation, `pidin mem` leak diffing, `traceprinter` anomaly scanning, QNX 8.0 breaking-change guardrails, and closed-loop determinism verification) behind a strict read-only `CommandPolicyGuard` that works both in zero-hardware replay mode and against live QNX 8.0 QEMU/hardware targets via SSH or `qconn`.
- **What's Next:**
  Add live streaming `tracelogger` `.kev` binary decoding and automated `PTHREAD_PRIO_INHERIT` patch suggestions directly inside IDE pull requests.
