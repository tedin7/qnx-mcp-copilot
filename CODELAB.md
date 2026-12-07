# Codelab: From Zero to AI-Assisted Real-Time Debugging on QNX 8.0 QEMU in 15 Minutes

**Level:** Intermediate  
**Duration:** 15 minutes  
**Prerequisites:** Python 3.10+, optional free **QNX Everywhere** SDP 8.0 license + QEMU image (`x86_64` or `aarch64le`), optional VS Code / Claude Code / Cursor IDE.

In this hands-on codelab, you will:
1. Launch `qnx-mcp-copilot` in zero-hardware Replay Simulator mode.
2. Wire an AI coding assistant (VS Code Copilot / Claude Code / Cursor) to the 11-tool QNX MCP JSON-RPC 2.0 server.
3. Diagnose three real-world QNX Neutrino 8.0 failure modes step by step and verify a closed-loop timing fix (`qnx_verify_determinism`):
   - **Case A:** ADAS Priority Inversion (`MUTEX` contention + priority-28 preemption) -> Verified post-fix (`automotive_adas_verified`)
   - **Case B:** Robotics IPC Channel Stall (`MsgSend`/`MsgReceive` queue spike on `/dev/motor_ctrl`)
   - **Case C:** Edge AI `/dev/shmem` & Heap Memory Leak
4. Catch QNX 7.x -> 8.0 breaking changes (`sched/aps.h`, `ClockPeriod()`, 32-bit `armle-v7`) and validate the Safety-Critical Command Policy Guard before connecting to a live QNX 8.0 QEMU target over SSH or `qconn`.

---

## Step 1: Clone and Verify Zero-Dependency Setup (2 Minutes)

`qnx-mcp-copilot` uses only the Python 3.10+ standard library. No `pip install` or virtual environment is required.

```bash
cd /path/to/qnx-mcp-copilot
python3 --version
python3 -m qnx_mcp_copilot --version
```

Start the embedded dark-mode Web Dashboard:

```bash
python3 -m qnx_mcp_copilot demo --port 8765
```

Open `http://127.0.0.1:8765` in your browser. You will see:
- **Target Health Score Gauge** (0 to 100)
- **Root-Cause Findings & Remediation Panel**
- **Thread Priority & Mutex Blocking Table**
- **IPC Channel Queue Heatmap**
- **`slog2` Severity Timeline**
- **Memory Growth Diff Table (`t0` vs `t1`)**
- **Interactive Policy Guard Tester** and **MCP JSON-RPC 2.0 Console**

---

## Step 2: Connect Claude Code or Cursor via `.mcp.json` (3 Minutes)

Create `.mcp.json` in your QNX workspace root:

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

You can also test the MCP stdio server directly from your terminal:

```bash
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}\n{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}\n' \
  | python3 -m qnx_mcp_copilot mcp --scenario automotive_adas_inversion
```

You will see the `initialize` handshake and all **11 MCP tools** with full JSON Schemas.

---

## Step 3: Diagnose Case A - ADAS Priority Inversion (3 Minutes)

In the dashboard (or via CLI), inspect the `automotive_adas_inversion` scenario:

```bash
python3 -m qnx_mcp_copilot audit --scenario automotive_adas_inversion --format md
```

### What Happened on the QNX Target?
1. `qnx_process_tree` shows `lidar_fusion` running at **priority 63 (FIFO)** in state `MUTEX`.
2. `qnx_priority_inversion_detect` identifies that the mutex is held by `telemetry_uploader` at **priority 10 (RR)**, which has been preempted by `map_tile_loader` at **priority 28 (RR)**.
3. `qnx_slog2_correlate` surfaces watchdog timeout warnings (`CRITICAL`/`WARNING`), and `qnx_trace_anomaly_scan` flags a deadline miss on the sensor-fusion loop.

### Fix & Closed-Loop Verification on QNX Neutrino 8.0
Enable priority inheritance (`PTHREAD_PRIO_INHERIT`) on the shared mutex via `pthread_mutexattr_setprotocol(&attr, PTHREAD_PRIO_INHERIT)`, or decouple `telemetry_uploader` from the real-time fusion lock using a lock-free ring buffer.

Then verify the fix in closed loop using `qnx_verify_determinism` (comparing `automotive_adas_inversion` against `automotive_adas_verified`):

```bash
python3 -m qnx_mcp_copilot audit --scenario automotive_adas_verified --format md
```

You will see the Health Score jump from **CRITICAL (<50/100)** to **HEALTHY (100/100)** with zero mutex inversions and zero deadline misses.

---

## Step 4: Diagnose Case B - Robotics IPC Channel Stall (2 Minutes)

Switch the dashboard dropdown to **Robotics - IPC Channel Stall**, or run:

```bash
python3 -m qnx_mcp_copilot audit --scenario robotics_ipc_stall --format md
```

### What Happened?
1. `qnx_ipc_channel_audit` flags `/dev/motor_ctrl` (resource manager) with a spiking message queue depth and elevated average wait time (`avg_wait_us`).
2. Multiple control threads are stuck in `REPLY` state waiting on `MsgSend()` completion while an interrupt burst Starves the resource manager worker pool.

### Fix on QNX Neutrino 8.0
Increase the resource manager thread pool (`thread_pool_attr_t` high/low watermarks), move non-critical telemetry out of the synchronous `MsgSend()` path, and tune IRQ thread priority.

---

## Step 5: Diagnose Case C - Edge AI `/dev/shmem` & Heap Leak (2 Minutes)

Switch to **Edge AI - /dev/shmem Leak**, or run:

```bash
python3 -m qnx_mcp_copilot audit --scenario edge_ai_shmem_leak --format md
```

### What Happened?
`qnx_memory_leak_diff` compares `pidin mem` snapshot `t0` against `t1` and highlights rapid positive delta growth in `/dev/shmem/tensor_ring` and `onnx_runtime` heap regions, correlated with `slog2info` allocator warnings.

---

## Step 6: Validate the Safety-Critical Policy Guard (1 Minute)

Before ever touching a live QNX target, `CommandPolicyGuard` enforces a strict read-only allowlist:

```bash
# Allowed read-only diagnostic command
python3 -m qnx_mcp_copilot policy-check 'pidin -F "%a %b %N %p %H %J"'

# Blocked destructive command
python3 -m qnx_mcp_copilot policy-check 'slay -9 lidar_fusion'

# Blocked shell injection
python3 -m qnx_mcp_copilot policy-check 'pidin; rm -rf /'
```

---

## Step 7: Boot QNX 8.0 QEMU (`QNX Everywhere`) & Attach Live (2 Minutes)

When you have QNX SDP 8.0 installed (`source ~/qnx800/qnxsdp-env.sh` on Ubuntu 22.04/24.04 or Windows 11/WSL2; macOS users should run SDP 8.0 inside a Linux Docker container), build or boot a QNX 8.0 `x86_64` QEMU image (`mkqnximage --type=qemu` or the official QNX Quick Start Target Image) with host port forwarding for SSH (`2222 -> 22`) and `qconn` (`8000 -> 8000`):

```bash
qemu-system-x86_64 \
  -smp 4 -m 2G \
  -drive file=qnx80-x86_64.qcow2,if=virtio \
  -netdev user,id=net0,hostfwd=tcp::2222-:22,hostfwd=tcp::8000-:8000 \
  -device virtio-net-pci,netdev=net0 \
  -nographic
```

### Common QNX 8.0 QEMU Setup Notes
- **SSH & IP Discovery:** Run `ifconfig` on the QEMU serial console to confirm `vtnet0`/`em0` networking and verify `sshd` is active with your public key in `~/.ssh/authorized_keys` (`BatchMode=yes` requires key auth).
- **Older QSTI `805r1` TLS Note:** If an older QNX Quick Start Target Image (`805r1` or earlier) makes outbound HTTPS calls, update/patch the eMudhra CA certificate bundle on the target.

Once the QNX target boots, attach `qnx-mcp-copilot` live:

```bash
# Live audit over SSH
python3 -m qnx_mcp_copilot audit --ssh qnxuser@127.0.0.1:2222 --format md --out live_incident.md

# Or live MCP server for Claude Code / Cursor / VS Code Copilot
python3 -m qnx_mcp_copilot mcp --ssh qnxuser@127.0.0.1:2222

# Or live qconn adapter
python3 -m qnx_mcp_copilot mcp --qconn 127.0.0.1:8000
```

You can also audit your C/C++ project before cross-compiling with `qcc -Vgcc_ntoaarch64le` or `-Vgcc_ntox86_64` (catches discontinued QNX 7.x APS `sched/aps.h`, removed `ClockPeriod()`, dropped 32-bit `armle-v7`, and Linux `epoll`/`sched_setaffinity`):

```bash
python3 -m qnx_mcp_copilot check-build /path/to/your/qnx_app
```

Congratulations! You now have an AI-native, policy-guarded QNX Neutrino 8.0 diagnostics workflow running both in zero-hardware simulation and on live QEMU/hardware targets.
