"""Integration tests for MCP JSON-RPC 2.0 server, HTTP Web Dashboard, and CLI."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request

from qnx_mcp_copilot.analyzers import QnxCopilotEngine
from qnx_mcp_copilot.mcp_server import TOOL_DEFINITIONS, handle_request
from qnx_mcp_copilot.transports import ReplaySimulatorTransport
from qnx_mcp_copilot.web_ui import create_server

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestMcpServer(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = QnxCopilotEngine(ReplaySimulatorTransport("automotive_adas_inversion"))

    def test_initialize_ping_and_notifications(self) -> None:
        init_resp = handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            self.engine,
        )
        self.assertIsNotNone(init_resp)
        assert init_resp is not None
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "qnx-mcp-copilot")

        ping_resp = handle_request({"jsonrpc": "2.0", "id": 2, "method": "ping"}, self.engine)
        self.assertEqual(ping_resp, {"jsonrpc": "2.0", "id": 2, "result": {}})

        notif_resp = handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}, self.engine)
        self.assertIsNone(notif_resp)

    def test_tools_list_has_11_tools(self) -> None:
        resp = handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}, self.engine)
        assert resp is not None
        tools = resp["result"]["tools"]
        self.assertEqual(len(tools), 11)
        self.assertEqual(len(TOOL_DEFINITIONS), 11)
        for t in tools:
            self.assertIn("name", t)
            self.assertIn("description", t)
            self.assertIn("inputSchema", t)

    def test_tools_call_all_11_tools(self) -> None:
        tool_args = {
            "qnx_target_health": {},
            "qnx_process_tree": {},
            "qnx_priority_inversion_detect": {},
            "qnx_ipc_channel_audit": {},
            "qnx_slog2_correlate": {},
            "qnx_memory_leak_diff": {},
            "qnx_trace_anomaly_scan": {},
            "qnx_build_matrix_check": {"project_dir": str(REPO_ROOT / "examples" / "sample_qnx_sensor_node")},
            "qnx_policy_guard": {"command": "pidin info"},
            "qnx_incident_report": {},
            "qnx_verify_determinism": {"baseline_scenario": "automotive_adas_inversion"},
        }
        self.assertEqual(set(tool_args.keys()), {t["name"] for t in TOOL_DEFINITIONS})
        for idx, (tool_name, args) in enumerate(tool_args.items(), start=10):
            resp = handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": args},
                },
                self.engine,
            )
            assert resp is not None
            self.assertIn("result", resp, f"Tool {tool_name} failed: {resp}")
            self.assertFalse(resp["result"]["isError"], f"Tool {tool_name} returned error")
            payload = json.loads(resp["result"]["content"][0]["text"])
            self.assertIsInstance(payload, dict)

    def test_unknown_tool_and_method_errors(self) -> None:
        unknown_tool = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {"name": "nonexistent_tool", "arguments": {}},
            },
            self.engine,
        )
        assert unknown_tool is not None
        self.assertEqual(unknown_tool["error"]["code"], -32602)

        missing_arg = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 100,
                "method": "tools/call",
                "params": {"name": "qnx_policy_guard", "arguments": {}},
            },
            self.engine,
        )
        assert missing_arg is not None
        self.assertTrue(missing_arg["result"]["isError"])

        unknown_method = handle_request(
            {"jsonrpc": "2.0", "id": 101, "method": "unknown/method"},
            self.engine,
        )
        assert unknown_method is not None
        self.assertEqual(unknown_method["error"]["code"], -32601)


class TestWebDashboardServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server(host="127.0.0.1", port=0, scenario="automotive_adas_inversion")
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _get(self, path: str) -> tuple[int, str, bytes]:
        with urllib.request.urlopen(self.base_url + path, timeout=5) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()

    def _post_json(self, path: str, payload: dict) -> tuple[int, dict]:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_get_dashboard_html(self) -> None:
        status, ctype, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn(b"QNX MCP COPILOT", body)

    def test_get_scenarios_and_reports(self) -> None:
        status, _, body = self._get("/api/scenarios")
        self.assertEqual(status, 200)
        data = json.loads(body.decode("utf-8"))
        self.assertEqual(len(data["scenarios"]), 4)
        self.assertEqual(len(data["mcp_tools"]), 11)

        status, _, body = self._get("/api/report?scenario=automotive_adas_inversion")
        self.assertEqual(status, 200)
        rep = json.loads(body.decode("utf-8"))
        self.assertEqual(rep["status"], "CRITICAL")
        self.assertIn("priority_inversions", rep)

        status, ctype, body = self._get("/api/report.md?scenario=robotics_ipc_stall")
        self.assertEqual(status, 200)
        self.assertIn("text/markdown", ctype)
        self.assertIn(b"# QNX Incident Report:", body)

    def test_post_policy_and_mcp(self) -> None:
        status, allowed = self._post_json("/api/policy/check", {"command": "pidin info"})
        self.assertEqual(status, 200)
        self.assertTrue(allowed["decision"]["allowed"])

        status, blocked = self._post_json("/api/policy/check", {"command": "slay -9 lidar_fusion"})
        self.assertEqual(status, 200)
        self.assertFalse(blocked["decision"]["allowed"])

        status, mcp_list = self._post_json(
            "/api/mcp",
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(mcp_list["result"]["tools"]), 11)

    def test_404_on_unknown_route(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/api/does_not_exist")
        self.assertEqual(ctx.exception.code, 404)
        ctx.exception.close()

    def test_post_invalid_json_returns_400(self) -> None:
        req = urllib.request.Request(
            self.base_url + "/api/policy/check",
            data=b"{bad json",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 400)
        ctx.exception.close()

    def test_post_unknown_route_returns_404(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post_json("/api/unknown_post", {"a": 1})
        self.assertEqual(ctx.exception.code, 404)
        ctx.exception.close()


class TestCliAndStdioMcp(unittest.TestCase):
    def _run_cli(self, *args: str, stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "qnx_mcp_copilot", *args],
            cwd=str(REPO_ROOT),
            input=stdin_text,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_cli_audit_json_and_md(self) -> None:
        res_json = self._run_cli("audit", "--scenario", "automotive_adas_inversion", "--format", "json")
        self.assertEqual(res_json.returncode, 0, res_json.stderr)
        data = json.loads(res_json.stdout)
        self.assertEqual(data["status"], "CRITICAL")

        res_md = self._run_cli("audit", "--scenario", "edge_ai_shmem_leak", "--format", "md")
        self.assertEqual(res_md.returncode, 0, res_md.stderr)
        self.assertIn("# QNX Incident Report: edge-npu-04", res_md.stdout)

    def test_cli_policy_check_and_check_build(self) -> None:
        res_ok = self._run_cli("policy-check", "pidin info")
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)
        self.assertTrue(json.loads(res_ok.stdout)["decision"]["allowed"])

        res_bad = self._run_cli("policy-check", "pidin; rm -rf /")
        self.assertEqual(res_bad.returncode, 0, res_bad.stderr)
        self.assertFalse(json.loads(res_bad.stdout)["decision"]["allowed"])

        res_build = self._run_cli("check-build", "examples/sample_qnx_sensor_node")
        self.assertEqual(res_build.returncode, 0, res_build.stderr)
        build_data = json.loads(res_build.stdout)
        self.assertEqual(len(build_data["findings"]), 4)

    def test_cli_mcp_stdio_pipe(self) -> None:
        requests = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}),
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "qnx_target_health", "arguments": {}},
                    }
                ),
            ]
        ) + "\n"
        res = self._run_cli("mcp", "--scenario", "automotive_adas_inversion", stdin_text=requests)
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = [json.loads(line) for line in res.stdout.strip().splitlines() if line.strip()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["id"], 1)
        self.assertEqual(len(lines[1]["result"]["tools"]), 11)
        health_payload = json.loads(lines[2]["result"]["content"][0]["text"])
        self.assertEqual(health_payload["target"]["hostname"], "adas-ecu-01")

    def test_cli_version_and_audit_out_file(self) -> None:
        res_ver = self._run_cli("--version")
        self.assertEqual(res_ver.returncode, 0)
        self.assertIn("qnx-mcp-copilot", res_ver.stdout)


if __name__ == "__main__":
    unittest.main()
