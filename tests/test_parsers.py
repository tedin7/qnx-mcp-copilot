"""Unit tests for all 6 QNX Neutrino 8.0 telemetry parsers."""

from __future__ import annotations

import unittest

from qnx_mcp_copilot.parsers import (
    parse_pidin_channels,
    parse_pidin_info,
    parse_pidin_mem,
    parse_pidin_threads,
    parse_slog2info,
    parse_traceprinter,
)


class TestPidinInfoParser(unittest.TestCase):
    def test_standard_aarch64_info(self) -> None:
        raw = (
            "QNX CPU:AARCH64 Release:8.0.0 FreeMem:1420MB/4096MB\n"
            "Hostname: adas-ecu-01\n"
            "CPUs: 8\n"
            "Uptime: 14820s\n"
            "KernelBuild: QNX800-ntoarmv8-2026.10-safety\n"
        )
        info = parse_pidin_info(raw)
        self.assertEqual(info.hostname, "adas-ecu-01")
        self.assertEqual(info.os_name, "QNX")
        self.assertEqual(info.os_version, "8.0.0")
        self.assertEqual(info.arch, "aarch64")
        self.assertEqual(info.cpu_count, 8)
        self.assertEqual(info.uptime_sec, 14820)
        self.assertEqual(info.free_mem_kb, 1420 * 1024)
        self.assertEqual(info.total_mem_kb, 4096 * 1024)
        self.assertEqual(info.kernel_build, "QNX800-ntoarmv8-2026.10-safety")

    def test_hms_uptime_and_processor_lines(self) -> None:
        raw = (
            "QNX CPU:X86_64 Release:8.0.0 FreeMem:2G/4G\n"
            "Node: robo-ctrl\n"
            "Processor1: x86_64\n"
            "Processor4: x86_64\n"
            "Uptime: 01:02:03\n"
        )
        info = parse_pidin_info(raw)
        self.assertEqual(info.hostname, "robo-ctrl")
        self.assertEqual(info.arch, "x86_64")
        self.assertEqual(info.cpu_count, 4)
        self.assertEqual(info.uptime_sec, 3723)
        self.assertEqual(info.free_mem_kb, 2 * 1024 * 1024)
        self.assertEqual(info.total_mem_kb, 4 * 1024 * 1024)

    def test_empty_and_malformed_info(self) -> None:
        info = parse_pidin_info("")
        self.assertEqual(info.hostname, "unknown-qnx")
        self.assertEqual(info.cpu_count, 1)
        self.assertEqual(info.total_mem_kb, 0)

        malformed = parse_pidin_info("random garbage\nnot valid qnx output\n")
        self.assertEqual(malformed.hostname, "unknown-qnx")


class TestPidinThreadsParser(unittest.TestCase):
    def test_separate_policy_and_compact_policy_formats(self) -> None:
        raw = (
            "# pid tid name priority policy state blocked_on cpu_ms\n"
            "204 1 lidar_fusion 63 FIFO MUTEX 0x7f881040(pid:412,tid:2) 3810.5\n"
            "412 2 telemetry_uploader 10r READY - 845.9ms\n"
            "501 1 watchdog_mgr 62f NANOSLEEP none 112.0\n"
        )
        threads = parse_pidin_threads(raw)
        self.assertEqual(len(threads), 3)
        self.assertEqual(threads[0].pid, 204)
        self.assertEqual(threads[0].priority, 63)
        self.assertEqual(threads[0].policy, "FIFO")
        self.assertEqual(threads[0].state, "MUTEX")
        self.assertEqual(threads[0].blocked_on, "0x7f881040(pid:412,tid:2)")
        self.assertAlmostEqual(threads[0].cpu_time_ms, 3810.5)

        self.assertEqual(threads[1].policy, "RR")
        self.assertIsNone(threads[1].blocked_on)
        self.assertAlmostEqual(threads[1].cpu_time_ms, 845.9)

        self.assertEqual(threads[2].policy, "FIFO")
        self.assertIsNone(threads[2].blocked_on)

    def test_malformed_and_empty_threads(self) -> None:
        self.assertEqual(parse_pidin_threads(""), [])
        raw = "# comment\nbad line\nnotnum 1 name 10 FIFO READY\n10 1 ok badprio READY\n"
        self.assertEqual(parse_pidin_threads(raw), [])


class TestPidinChannelsParser(unittest.TestCase):
    def test_valid_channels_with_and_without_path(self) -> None:
        raw = (
            "# pid chid process_name queue_depth clients avg_wait_us path\n"
            "601 1 motor_ctrl_resmgr 28 14 18450.0us /dev/motor_ctrl\n"
            "610 2 arm_kinematics 1 2 180.0\n"
        )
        channels = parse_pidin_channels(raw)
        self.assertEqual(len(channels), 2)
        self.assertEqual(channels[0].queue_depth, 28)
        self.assertAlmostEqual(channels[0].avg_wait_us, 18450.0)
        self.assertEqual(channels[0].path, "/dev/motor_ctrl")
        self.assertEqual(channels[1].path, "")

    def test_malformed_and_empty_channels(self) -> None:
        self.assertEqual(parse_pidin_channels(""), [])
        raw = "1 2 proc bad_int 2 10.0 /dev/x\nshort line\n"
        self.assertEqual(parse_pidin_channels(raw), [])


class TestPidinMemParser(unittest.TestCase):
    def test_mem_units_and_types(self) -> None:
        raw = (
            "# pid process_name vaddr size_kb region_type\n"
            "701 onnx_runtime 0x10000000 32768 heap\n"
            "702 tensor_ring_pub 0x20000000 64MB shmem\n"
            "703 cam 0x30000000 4096B unknown_type\n"
        )
        regions = parse_pidin_mem(raw)
        self.assertEqual(len(regions), 3)
        self.assertEqual(regions[0].size_kb, 32768)
        self.assertEqual(regions[0].region_type, "heap")
        self.assertEqual(regions[1].size_kb, 64 * 1024)
        self.assertEqual(regions[1].region_type, "shmem")
        self.assertEqual(regions[2].size_kb, 4)
        self.assertEqual(regions[2].region_type, "mmap")

    def test_malformed_and_empty_mem(self) -> None:
        self.assertEqual(parse_pidin_mem(""), [])
        self.assertEqual(parse_pidin_mem("abc proc 0x10 100 heap\nshort\n"), [])


class TestSlog2Parser(unittest.TestCase):
    def test_iso_and_classic_and_fallback_formats(self) -> None:
        raw = (
            "Timestamp Buffer Severity Code Message\n"
            "2026-12-07T06:41:10.120Z adas_fusion.204 CRITICAL MUTEX_WAIT Thread blocked\n"
            "Jan 01 00:12:44.123 adas_fusion.102 ERROR [0x104] Watchdog heartbeat missed\n"
            "00:01:02.000 sensor_node WARNING W01 Minor jitter\n"
        )
        entries = parse_slog2info(raw)
        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[0].severity, "CRITICAL")
        self.assertEqual(entries[0].buffer, "adas_fusion.204")
        self.assertEqual(entries[1].severity, "ERROR")
        self.assertEqual(entries[1].code, "[0x104]")
        self.assertEqual(entries[2].severity, "WARNING")

    def test_empty_and_no_severity(self) -> None:
        self.assertEqual(parse_slog2info(""), [])
        self.assertEqual(parse_slog2info("# comment\njust a plain text line\n"), [])


class TestTraceprinterParser(unittest.TestCase):
    def test_trace_events_and_malformed(self) -> None:
        raw = (
            "# timestamp_us cpu class type pid tid detail\n"
            "1000100us CPU0 KER_CALL SYNC_MUTEX_LOCK 204 1 mtx=0x7f881040\n"
            "1055200 1 CONTROL DEADLINE_MISS 204 1 budget_us=33300 actual_us=55100\n"
            "bad_ts 0 KER_CALL X 1 1 detail\n"
            "short line\n"
        )
        events = parse_traceprinter(raw)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0].timestamp_us, 1000100)
        self.assertEqual(events[0].cpu, 0)
        self.assertEqual(events[0].event_class, "KER_CALL")
        self.assertEqual(events[1].event_type, "DEADLINE_MISS")

    def test_empty_trace(self) -> None:
        self.assertEqual(parse_traceprinter(""), [])


class TestParserEdgeCases(unittest.TestCase):
    def test_threads_sporadic_and_other_policies(self) -> None:
        raw = (
            "100 1 worker_a 15s READY - 10.0\n"
            "100 2 worker_b 10o READY - 5.5\n"
        )
        threads = parse_pidin_threads(raw)
        self.assertEqual(len(threads), 2)
        self.assertEqual(threads[0].policy, "SPORADIC")
        self.assertEqual(threads[1].policy, "OTHER")

    def test_mem_gb_and_kb_units(self) -> None:
        raw = "10 proc 0x1000 1GB mmap\n11 proc2 0x2000 512KB heap\n"
        regions = parse_pidin_mem(raw)
        self.assertEqual(regions[0].size_kb, 1024 * 1024)
        self.assertEqual(regions[1].size_kb, 512)

    def test_slog2_fallback_without_message(self) -> None:
        raw = "12:00:00.000 sys INFO CODE1\n"
        entries = parse_slog2info(raw)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].code, "CODE1")
        self.assertEqual(entries[0].message, "")


if __name__ == "__main__":
    unittest.main()
