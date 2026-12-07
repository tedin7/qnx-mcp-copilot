"""Unit and integration tests for QnxCopilotEngine analyzers and CommandPolicyGuard."""

from __future__ import annotations

import pathlib
import unittest

from qnx_mcp_copilot.analyzers import QnxCopilotEngine
from qnx_mcp_copilot.policy import CommandPolicyGuard
from qnx_mcp_copilot.transports import ReplaySimulatorTransport

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SAMPLE_PROJECT_DIR = REPO_ROOT / "examples" / "sample_qnx_sensor_node"


class TestAnalyzersScenarios(unittest.TestCase):
    def test_unknown_scenario_raises(self) -> None:
        with self.assertRaises(ValueError):
            ReplaySimulatorTransport(scenario="does_not_exist")

    def test_automotive_adas_inversion_scenario(self) -> None:
        engine = QnxCopilotEngine(ReplaySimulatorTransport("automotive_adas_inversion"))
        health = engine.target_health()
        self.assertEqual(health["target"]["hostname"], "adas-ecu-01")
        self.assertEqual(health["target"]["arch"], "aarch64")

        inv = engine.detect_priority_inversions()
        self.assertEqual(inv["inversion_count"], 1)
        self.assertEqual(inv["inversions"][0]["severity"], "CRITICAL")
        self.assertEqual(inv["inversions"][0]["waiter"]["name"], "lidar_fusion")
        self.assertEqual(inv["inversions"][0]["owner"]["name"], "telemetry_uploader")
        self.assertGreaterEqual(len(inv["inversions"][0]["preemptors"]), 1)

        trace = engine.scan_trace_anomalies()
        self.assertEqual(trace["deadline_miss_count"], 2)

        report = engine.generate_incident_report()
        self.assertEqual(report["status"], "CRITICAL")
        self.assertLess(report["health_score"], 50)
        self.assertIn("# QNX Incident Report: adas-ecu-01", report["markdown_report"])
        self.assertGreaterEqual(report["summary_metrics"]["priority_inversions"], 1)

    def test_robotics_ipc_stall_scenario(self) -> None:
        engine = QnxCopilotEngine(ReplaySimulatorTransport("robotics_ipc_stall"))
        ipc = engine.audit_ipc_channels()
        self.assertEqual(ipc["congested_count"], 1)
        self.assertEqual(ipc["congested_channels"][0]["channel"]["process_name"], "motor_ctrl_resmgr")
        self.assertEqual(len(ipc["congested_channels"][0]["reply_blocked_threads"]), 4)

        trace = engine.scan_trace_anomalies()
        self.assertEqual(trace["irq_entry_count"], 4)
        finding_ids = {f["id"] for f in trace["findings"]}
        self.assertIn("TRACE_IRQ_BURST", finding_ids)
        self.assertIn("TRACE_SLOW_IPC", finding_ids)

        report = engine.generate_incident_report()
        self.assertEqual(report["status"], "CRITICAL")
        self.assertGreaterEqual(report["summary_metrics"]["congested_ipc_channels"], 1)

    def test_edge_ai_shmem_leak_scenario(self) -> None:
        engine = QnxCopilotEngine(ReplaySimulatorTransport("edge_ai_shmem_leak"))
        mem = engine.diff_memory_leaks()
        finding_ids = {f["id"] for f in mem["findings"]}
        self.assertIn("MEM_LEAK_701_HEAP", finding_ids)
        self.assertIn("MEM_LEAK_701_SHMEM", finding_ids)
        self.assertIn("MEM_LEAK_702_SHMEM", finding_ids)
        self.assertIn("LOW_PHYSICAL_MEMORY", finding_ids)

        slog = engine.correlate_slog2()
        self.assertEqual(slog["total_entries"], 3)
        self.assertEqual(slog["severity_counts"]["CRITICAL"], 1)

        report = engine.generate_incident_report()
        self.assertEqual(report["status"], "CRITICAL")
        self.assertLess(report["health_score"], 50)

    def test_process_tree_grouping(self) -> None:
        engine = QnxCopilotEngine(ReplaySimulatorTransport("automotive_adas_inversion"))
        tree = engine.process_tree()
        self.assertGreater(tree["process_count"], 0)
        self.assertEqual(tree["thread_count"], 9)
        pids = [p["pid"] for p in tree["processes"]]
        self.assertEqual(pids, sorted(pids))

    def test_check_build_matrix_on_sample_project(self) -> None:
        engine = QnxCopilotEngine(ReplaySimulatorTransport("automotive_adas_inversion"))
        res = engine.check_build_matrix(project_dir=str(SAMPLE_PROJECT_DIR))
        self.assertEqual(res["source_mode"], "filesystem")
        self.assertIn("CMakeLists.txt", res["files_scanned"])
        self.assertIn("sensor_node.c", res["files_scanned"])
        finding_ids = {f["id"] for f in res["findings"]}
        self.assertIn("BUILD_MISSING_QNX_SOURCE", finding_ids)
        self.assertIn("BUILD_MISSING_LSOCKET", finding_ids)
        self.assertIn("BUILD_LINUX_EPOLL_PORTING", finding_ids)
        self.assertIn("BUILD_NO_PRIO_INHERIT", finding_ids)

    def test_check_build_matrix_on_snapshot(self) -> None:
        engine = QnxCopilotEngine(ReplaySimulatorTransport("robotics_ipc_stall"))
        res = engine.check_build_matrix()
        self.assertEqual(res["source_mode"], "snapshot")
        finding_ids = {f["id"] for f in res["findings"]}
        self.assertIn("BUILD_LINUX_EPOLL_PORTING", finding_ids)

    def test_qnx8_breaking_change_guardrails(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = pathlib.Path(tmpdir)
            (tmp / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.22)\n"
                "add_compile_options(-Vgcc_ntoarmle-v7 -D_QNX_SOURCE)\n"
                "target_link_libraries(app PRIVATE socket)\n",
                encoding="utf-8",
            )
            (tmp / "legacy_qnx7.c").write_text(
                "#include <sys/sched.h>\n"
                "#include <sched/aps.h>\n"
                "void f(void) {\n"
                "  ClockPeriod(CLOCK_REALTIME, 0, 0, 0);\n"
                "  sched_setaffinity(0, 0, 0);\n"
                "}\n",
                encoding="utf-8",
            )
            engine = QnxCopilotEngine(ReplaySimulatorTransport("automotive_adas_inversion"))
            res = engine.check_build_matrix(project_dir=str(tmp))
            finding_ids = {f["id"] for f in res["findings"]}
            self.assertIn("BUILD_QNX8_DISCONTINUED_APS", finding_ids)
            self.assertIn("BUILD_QNX8_REMOVED_CLOCKPERIOD", finding_ids)
            self.assertIn("BUILD_QNX8_32BIT_TARGET_DROPPED", finding_ids)
            self.assertIn("BUILD_LINUX_SCHED_SETAFFINITY", finding_ids)

    def test_verify_determinism_closed_loop(self) -> None:
        engine = QnxCopilotEngine(ReplaySimulatorTransport("automotive_adas_inversion"))
        res = engine.verify_determinism(baseline_scenario="automotive_adas_inversion")
        self.assertTrue(res["determinism_verified"])
        self.assertEqual(res["verified"]["target"], "replay:automotive_adas_verified")
        self.assertEqual(res["verified"]["health_score"], 100)
        self.assertGreater(res["deltas"]["health_score_delta"], 50)
        self.assertEqual(res["deltas"]["priority_inversions_resolved"], 1)
        self.assertEqual(res["deltas"]["deadline_misses_resolved"], 2)


class TestCommandPolicyGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.guard = CommandPolicyGuard()

    def test_allowed_readonly_commands(self) -> None:
        allowed_cmds = [
            "pidin info",
            'pidin -F "%a %b %N %p %H %J"',
            "slog2info -W",
            "uname -a",
            "hogs -n 1",
            "tracelogger -r",
            "ls -la /dev/shmem",
            "cat /proc/1/as",
        ]
        for cmd in allowed_cmds:
            dec = self.guard.evaluate(cmd)
            self.assertTrue(dec.allowed, f"Expected allowed for {cmd!r}: {dec.reason}")
            self.assertTrue(dec.sanitized_cmd)
            self.assertTrue(dec.timestamp)
        self.assertEqual(len(self.guard.audit_log), len(allowed_cmds))

    def test_blocked_destructive_commands(self) -> None:
        for cmd in ["slay -9 lidar_fusion", "shutdown -S reboot", "rm -rf /", "dd if=/dev/zero", "kill -9 204", "sh -c id"]:
            dec = self.guard.evaluate(cmd)
            self.assertFalse(dec.allowed, f"Expected blocked for {cmd!r}")
            self.assertEqual(dec.sanitized_cmd, "")

    def test_blocked_shell_metacharacters_and_injection(self) -> None:
        for cmd in [
            "pidin; rm -rf /",
            "pidin | grep lidar",
            "pidin && uname",
            "pidin $(whoami)",
            "pidin `id`",
            "pidin > /tmp/out",
            "pidin\nrm -rf /",
        ]:
            dec = self.guard.evaluate(cmd)
            self.assertFalse(dec.allowed, f"Expected metacharacter block for {cmd!r}")

    def test_restricted_subcommands_and_paths(self) -> None:
        self.assertFalse(self.guard.evaluate("tracelogger -w").allowed)
        self.assertFalse(self.guard.evaluate("ls /etc").allowed)
        self.assertFalse(self.guard.evaluate("cat /etc/passwd").allowed)
        self.assertFalse(self.guard.evaluate("cat /proc/../etc/passwd").allowed)
        self.assertFalse(self.guard.evaluate("").allowed)
        self.assertFalse(self.guard.evaluate('pidin "unterminated').allowed)
        self.assertFalse(self.guard.evaluate("unknown_bin --help").allowed)

    def test_transport_run_command_enforces_policy(self) -> None:
        transport = ReplaySimulatorTransport("automotive_adas_inversion")
        ok = transport.run_command("pidin info")
        self.assertTrue(ok["allowed"])
        self.assertEqual(ok["returncode"], 0)
        self.assertIn("adas-ecu-01", ok["stdout"])

        blocked = transport.run_command("slay -9 lidar_fusion")
        self.assertFalse(blocked["allowed"])
        self.assertEqual(blocked["returncode"], -1)
        self.assertIn("blocked", blocked["stderr"].lower())

    def test_replay_transport_executes_all_allowlisted_binaries(self) -> None:
        transport = ReplaySimulatorTransport("edge_ai_shmem_leak")
        for cmd in ["slog2info -W", "pidin mem", "pidin channels", "pidin -F '%a'", "tracelogger -r", "uname -a", "hogs -n 1", "ls /dev/shmem", "cat /proc/1/as"]:
            res = transport.run_command(cmd)
            self.assertTrue(res["allowed"], f"Failed on {cmd}")
            self.assertEqual(res["returncode"], 0)

    def test_policy_guard_audit_log_tracks_history(self) -> None:
        guard = CommandPolicyGuard()
        guard.evaluate("pidin info")
        guard.evaluate("rm -rf /")
        self.assertEqual(len(guard.audit_log), 2)
        self.assertTrue(guard.audit_log[0].allowed)
        self.assertFalse(guard.audit_log[1].allowed)

    def test_check_build_matrix_nonexistent_dir_returns_empty(self) -> None:
        engine = QnxCopilotEngine(ReplaySimulatorTransport("automotive_adas_inversion"))
        res = engine.check_build_matrix(project_dir="/tmp/definitely_missing_qnx_dir_xyz")
        self.assertEqual(res["source_mode"], "filesystem")
        self.assertEqual(res["files_scanned"], [])
        self.assertEqual(res["findings"], [])


if __name__ == "__main__":
    unittest.main()
