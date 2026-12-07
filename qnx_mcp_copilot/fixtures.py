"""Deterministic QNX Neutrino 8.0 Replay Simulator scenarios."""

from __future__ import annotations

from typing import Any

SCENARIOS: dict[str, dict[str, Any]] = {
    "automotive_adas_inversion": {
        "description": (
            "QNX 8.0 aarch64 ADAS sensor-fusion ECU experiencing priority inversion "
            "on lidar_fusion (prio 63) blocked on MUTEX held by telemetry_uploader (prio 10) "
            "preempted by map_tile_loader (prio 28), causing watchdog timeouts and frame deadline misses."
        ),
        "pidin_info": (
            "QNX CPU:AARCH64 Release:8.0.0 FreeMem:1420MB/4096MB\n"
            "Hostname: adas-ecu-01\n"
            "CPUs: 8\n"
            "Uptime: 14820s\n"
            "KernelBuild: QNX800-ntoarmv8-2026.10-safety\n"
        ),
        "pidin_threads": (
            "# pid tid name priority policy state blocked_on cpu_ms\n"
            "101 1 procnto-smp-instr 255 FIFO RUNNING - 12450.2\n"
            "204 1 lidar_fusion 63 FIFO MUTEX 0x7f881040(pid:412,tid:2) 3810.5\n"
            "204 2 radar_tracker 58 FIFO RECEIVE - 2940.1\n"
            "205 1 path_planner 55 FIFO CONDVAR 0x7f910020 1820.4\n"
            "310 1 map_tile_loader 28 FIFO RUNNING - 6420.8\n"
            "310 2 map_decompress 28 RR READY - 4110.0\n"
            "412 1 telemetry_uploader 10 RR RECEIVE - 190.3\n"
            "412 2 telemetry_uploader 10 RR READY 0x7f881040 845.9\n"
            "501 1 watchdog_mgr 62 FIFO NANOSLEEP - 112.0\n"
        ),
        "pidin_channels": (
            "# pid chid process_name queue_depth clients avg_wait_us path\n"
            "204 1 lidar_fusion 1 3 120.5 /dev/adas/lidar_ring\n"
            "205 1 path_planner 2 2 210.0 /dev/adas/planner\n"
            "412 1 telemetry_uploader 4 2 980.0 /dev/adas/telemetry\n"
            "501 1 watchdog_mgr 0 5 45.2 /dev/watchdog0\n"
        ),
        "pidin_mem_t0": (
            "# pid process_name vaddr size_kb region_type\n"
            "204 lidar_fusion 0x10000000 65536 heap\n"
            "204 lidar_fusion 0x20000000 131072 shmem\n"
            "310 map_tile_loader 0x30000000 98304 mmap\n"
            "412 telemetry_uploader 0x40000000 16384 heap\n"
        ),
        "pidin_mem_t1": (
            "# pid process_name vaddr size_kb region_type\n"
            "204 lidar_fusion 0x10000000 65536 heap\n"
            "204 lidar_fusion 0x20000000 131072 shmem\n"
            "310 map_tile_loader 0x30000000 98304 mmap\n"
            "412 telemetry_uploader 0x40000000 16896 heap\n"
        ),
        "slog2": (
            "2026-12-07T06:41:10.012Z adas_fusion.204 WARNING WD_101 Frame processing latency 42.8ms exceeded 33.3ms budget\n"
            "2026-12-07T06:41:10.085Z watchdog_mgr.501 ERROR WD_404 Heartbeat missed from lidar_fusion (pid 204, tid 1) for 73ms\n"
            "2026-12-07T06:41:10.120Z adas_fusion.204 CRITICAL MUTEX_WAIT Thread lidar_fusion(63) blocked >100ms on shared_frame_mtx held by pid 412 tid 2\n"
            "2026-12-07T06:41:10.155Z telemetry.412 INFO NET_200 Uploading compressed CAN batch (preempted by map_tile_loader)\n"
        ),
        "trace": (
            "# timestamp_us cpu class type pid tid detail\n"
            "1000100 0 KER_CALL SYNC_MUTEX_LOCK 204 1 mtx=0x7f881040 owner_pid=412 owner_tid=2\n"
            "1000125 0 THREAD PREEMPT 412 2 preempted_by=310:1 prio=28\n"
            "1055200 0 CONTROL DEADLINE_MISS 204 1 budget_us=33300 actual_us=55100\n"
            "1098400 1 THREAD PREEMPT 412 2 preempted_by=310:1 prio=28\n"
            "1112000 0 CONTROL DEADLINE_MISS 204 1 budget_us=33300 actual_us=111900\n"
        ),
        "build_files": {
            "CMakeLists.txt": (
                "cmake_minimum_required(VERSION 3.22)\n"
                "project(adas_fusion LANGUAGES CXX)\n"
                "set(CMAKE_CXX_STANDARD 17)\n"
                "# Missing -D_QNX_SOURCE for QNX Neutrino 8.0 POSIX extensions\n"
                "add_executable(lidar_fusion src/lidar_fusion.cpp src/telemetry.cpp)\n"
                "# Missing -lsocket for QNX socket symbols\n"
                "target_link_libraries(lidar_fusion PRIVATE pthread)\n"
            ),
            "src/telemetry.cpp": (
                "#include <pthread.h>\n"
                "// Note: pthread_mutexattr_setprotocol(&attr, PTHREAD_PRIO_INHERIT) is missing!\n"
                "pthread_mutex_t shared_frame_mtx = PTHREAD_MUTEX_INITIALIZER;\n"
            ),
        },
    },
    "robotics_ipc_stall": {
        "description": (
            "QNX 8.0 x86_64 QEMU robotics controller showing MsgSend/MsgReceive channel "
            "starvation on /dev/motor_ctrl resource manager with deep queue spike, "
            "REPLY-blocked control threads, and IRQ 19 interrupt burst."
        ),
        "pidin_info": (
            "QNX CPU:X86_64 Release:8.0.0 FreeMem:2850MB/4096MB\n"
            "Hostname: robo-ctrl-qemu\n"
            "CPUs: 4\n"
            "Uptime: 3940s\n"
            "KernelBuild: QNX800-ntox86_64-2026.10-robotics\n"
        ),
        "pidin_threads": (
            "# pid tid name priority policy state blocked_on cpu_ms\n"
            "101 1 procnto-smp-instr 255 FIFO RUNNING - 4120.0\n"
            "601 1 motor_ctrl_resmgr 24 FIFO RECEIVE - 9210.4\n"
            "601 2 motor_ctrl_worker 24 FIFO READY - 3840.2\n"
            "610 1 arm_kinematics 50 FIFO REPLY 601:1 1420.5\n"
            "611 1 gripper_ctrl 48 FIFO REPLY 601:1 980.1\n"
            "612 1 imu_bridge 52 FIFO REPLY 601:1 2150.7\n"
            "613 1 trajectory_gen 45 RR REPLY 601:1 760.0\n"
            "620 1 telemetry_sync 15 OTHER NANOSLEEP - 310.2\n"
        ),
        "pidin_channels": (
            "# pid chid process_name queue_depth clients avg_wait_us path\n"
            "601 1 motor_ctrl_resmgr 28 14 18450.0 /dev/motor_ctrl\n"
            "610 1 arm_kinematics 1 2 180.0 /dev/arm_kin\n"
            "612 1 imu_bridge 3 4 420.0 /dev/imu0\n"
        ),
        "pidin_mem_t0": (
            "# pid process_name vaddr size_kb region_type\n"
            "601 motor_ctrl_resmgr 0x10000000 24576 heap\n"
            "610 arm_kinematics 0x20000000 32768 heap\n"
            "612 imu_bridge 0x30000000 8192 shmem\n"
        ),
        "pidin_mem_t1": (
            "# pid process_name vaddr size_kb region_type\n"
            "601 motor_ctrl_resmgr 0x10000000 25088 heap\n"
            "610 arm_kinematics 0x20000000 32768 heap\n"
            "612 imu_bridge 0x30000000 8192 shmem\n"
        ),
        "slog2": (
            "2026-12-07T06:42:01.010Z motor_ctrl.601 WARNING IPC_201 Channel 1 queue depth 28 exceeds threshold 8 on /dev/motor_ctrl\n"
            "2026-12-07T06:42:01.140Z arm_kinematics.610 ERROR IPC_504 MsgSend to /dev/motor_ctrl blocked >18ms (REPLY wait)\n"
            "2026-12-07T06:42:01.205Z devc_ser8250.112 CRITICAL IRQ_901 Interrupt storm detected on IRQ 19 (>12000 ints/sec)\n"
        ),
        "trace": (
            "# timestamp_us cpu class type pid tid detail\n"
            "2000100 0 INT INT_ENTR 0 0 irq=19 vector=0x33\n"
            "2000140 0 INT INT_EXIT 0 0 irq=19\n"
            "2000180 0 INT INT_ENTR 0 0 irq=19 vector=0x33\n"
            "2000220 0 INT INT_EXIT 0 0 irq=19\n"
            "2000260 0 INT INT_ENTR 0 0 irq=19 vector=0x33\n"
            "2000300 0 INT INT_EXIT 0 0 irq=19\n"
            "2000340 0 INT INT_ENTR 0 0 irq=19 vector=0x33\n"
            "2000400 1 KER_CALL MSG_SENDV 610 1 target_pid=601 chid=1\n"
            "2018850 1 KER_EXIT MSG_SENDV 610 1 wait_us=18450\n"
        ),
        "build_files": {
            "Makefile": (
                "CC=qcc -Vgcc_ntox86_64\n"
                "CFLAGS=-O2 -Wall -D_QNX_SOURCE\n"
                "LDFLAGS=-lsocket\n"
                "# Uses epoll_wait in legacy Linux transport stub!\n"
            ),
            "src/epoll_shim.c": (
                "#include <sys/epoll.h>\n"
                "// Porting bug: Linux epoll_create1() not native on QNX; use ionotify() or select()\n"
                "int fd = epoll_create1(0);\n"
            ),
        },
    },
    "edge_ai_shmem_leak": {
        "description": (
            "QNX 8.0 aarch64 edge AI inference node showing /dev/shmem/tensor_ring "
            "and onnx_runtime heap growth across two pidin mem snapshots with "
            "slog2info allocator pressure warnings."
        ),
        "pidin_info": (
            "QNX CPU:AARCH64 Release:8.0.0 FreeMem:310MB/2048MB\n"
            "Hostname: edge-npu-04\n"
            "CPUs: 4\n"
            "Uptime: 86410s\n"
            "KernelBuild: QNX800-ntoarmv8-2026.10-edgeai\n"
        ),
        "pidin_threads": (
            "# pid tid name priority policy state blocked_on cpu_ms\n"
            "101 1 procnto-smp-instr 255 FIFO RUNNING - 18210.0\n"
            "701 1 onnx_runtime 42 RR RUNNING - 15420.5\n"
            "701 2 onnx_worker_0 40 RR CONDVAR 0x80401000 8820.1\n"
            "702 1 tensor_ring_pub 35 FIFO RECEIVE - 3410.8\n"
            "703 1 camera_ingest 48 FIFO NANOSLEEP - 2190.4\n"
        ),
        "pidin_channels": (
            "# pid chid process_name queue_depth clients avg_wait_us path\n"
            "701 1 onnx_runtime 3 2 640.0 /dev/npu/infer\n"
            "702 1 tensor_ring_pub 2 3 310.0 /dev/shmem/tensor_ring\n"
        ),
        "pidin_mem_t0": (
            "# pid process_name vaddr size_kb region_type\n"
            "701 onnx_runtime 0x10000000 32768 heap\n"
            "701 onnx_runtime 0x20000000 65536 shmem\n"
            "702 tensor_ring_pub 0x30000000 65536 shmem\n"
            "703 camera_ingest 0x40000000 16384 mmap\n"
        ),
        "pidin_mem_t1": (
            "# pid process_name vaddr size_kb region_type\n"
            "701 onnx_runtime 0x10000000 196608 heap\n"
            "701 onnx_runtime 0x20000000 262144 shmem\n"
            "702 tensor_ring_pub 0x30000000 393216 shmem\n"
            "703 camera_ingest 0x40000000 16384 mmap\n"
        ),
        "slog2": (
            "2026-12-07T06:43:05.001Z onnx_runtime.701 WARNING MEM_301 Heap allocation grew +163840KB in 60s window\n"
            "2026-12-07T06:43:05.240Z tensor_ring.702 ERROR SHM_402 /dev/shmem/tensor_ring unlinked handles leaked (393216KB)\n"
            "2026-12-07T06:43:05.510Z procnto.101 CRITICAL MEM_900 Low physical memory: 310MB free of 2048MB (ENOMEM risk)\n"
        ),
        "trace": (
            "# timestamp_us cpu class type pid tid detail\n"
            "3000100 0 KER_CALL MEM_MAP 701 1 size_kb=32768 flags=MAP_SHARED\n"
            "3002500 0 KER_EXIT MEM_MAP 701 1 latency_us=2400\n"
            "3010100 1 KER_CALL MEM_MAP 702 1 path=/dev/shmem/tensor_ring size_kb=65536\n"
            "3014900 1 KER_EXIT MEM_MAP 702 1 latency_us=4800\n"
        ),
        "build_files": {
            "CMakeLists.txt": (
                "cmake_minimum_required(VERSION 3.22)\n"
                "project(edge_ai_node LANGUAGES CXX)\n"
                "set(CMAKE_CXX_COMPILER qcc)\n"
                "add_compile_options(-Vgcc_ntoaarch64le -D_QNX_SOURCE)\n"
                "add_executable(onnx_runtime src/infer.cpp)\n"
                "target_link_libraries(onnx_runtime PRIVATE socket m)\n"
            ),
        },
    },
    "automotive_adas_verified": {
        "description": (
            "Post-fix QNX 8.0 aarch64 ADAS ECU after enabling PTHREAD_PRIO_INHERIT: "
            "lidar_fusion (prio 63) meets 33.3ms real-time budget with zero inversions "
            "and zero deadline misses."
        ),
        "pidin_info": (
            "QNX CPU:AARCH64 Release:8.0.0 FreeMem:2450MB/4096MB\n"
            "Hostname: adas-ecu-01\n"
            "CPUs: 8\n"
            "Uptime: 14520s\n"
            "KernelBuild: QNX800-ntoaarch64le-2026.10-safety\n"
        ),
        "pidin_threads": (
            "# pid tid name priority policy state blocked_on cpu_ms\n"
            "101 1 procnto-smp-instr 255 FIFO RUNNING - 12452.1\n"
            "204 1 lidar_fusion 63 FIFO RUNNING - 3845.2\n"
            "204 2 radar_ingest 60 FIFO RECEIVE - 2110.8\n"
            "205 1 path_planner 55 FIFO READY - 1830.1\n"
            "310 1 map_tile_loader 28 FIFO READY - 6425.0\n"
            "310 2 map_decompress 28 RR READY - 4112.4\n"
            "412 1 telemetry_uploader 10 RR RECEIVE - 191.0\n"
            "412 2 telemetry_uploader 63 RR READY - 848.2\n"
            "501 1 watchdog_mgr 70 FIFO NANOSLEEP - 412.6\n"
        ),
        "pidin_channels": (
            "# pid chid process_name queue_depth clients avg_wait_us path\n"
            "204 1 lidar_fusion 0 3 42.0 /dev/adas/lidar\n"
            "205 1 path_planner 0 2 55.0 /dev/adas/planner\n"
            "412 1 telemetry_uploader 1 1 85.0 /dev/adas/telemetry\n"
        ),
        "pidin_mem_t0": (
            "# pid process_name vaddr size_kb region_type\n"
            "204 lidar_fusion 0x10000000 65536 heap\n"
            "204 lidar_fusion 0x20000000 131072 shmem\n"
            "310 map_tile_loader 0x30000000 98304 mmap\n"
        ),
        "pidin_mem_t1": (
            "# pid process_name vaddr size_kb region_type\n"
            "204 lidar_fusion 0x10000000 65536 heap\n"
            "204 lidar_fusion 0x20000000 131072 shmem\n"
            "310 map_tile_loader 0x30000000 98304 mmap\n"
        ),
        "slog2": (
            "2026-12-07T06:45:00.012Z adas_fusion.204 INFO WD_100 Frame processing latency 4.8ms within 33.3ms budget\n"
            "2026-12-07T06:45:00.120Z telemetry.412 INFO NET_200 PTHREAD_PRIO_INHERIT boosted lock holder cleanly\n"
        ),
        "trace": (
            "# timestamp_us cpu class type pid tid detail\n"
            "2000100 0 KER_CALL SYNC_MUTEX_LOCK 204 1 mtx=0x7f881040 prio_inherit=63\n"
            "2000112 0 KER_EXIT SYNC_MUTEX_LOCK 204 1 wait_us=12\n"
            "2004900 0 CONTROL FRAME_COMPLETE 204 1 budget_us=33300 actual_us=4800\n"
        ),
        "build_files": {
            "CMakeLists.txt": (
                "cmake_minimum_required(VERSION 3.22)\n"
                "project(adas_fusion LANGUAGES CXX)\n"
                "set(CMAKE_CXX_COMPILER qcc)\n"
                "add_compile_options(-Vgcc_ntoaarch64le -D_QNX_SOURCE)\n"
                "add_executable(lidar_fusion src/fusion.cpp)\n"
                "target_link_libraries(lidar_fusion PRIVATE socket m)\n"
            ),
            "src/fusion.cpp": (
                "#include <pthread.h>\n"
                "void init_lock(pthread_mutex_t *m) {\n"
                "  pthread_mutexattr_t attr;\n"
                "  pthread_mutexattr_init(&attr);\n"
                "  pthread_mutexattr_setprotocol(&attr, PTHREAD_PRIO_INHERIT);\n"
                "  pthread_mutex_init(m, &attr);\n"
                "}\n"
            ),
        },
    },
}
