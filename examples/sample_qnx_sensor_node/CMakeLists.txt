cmake_minimum_required(VERSION 3.22)
project(sample_qnx_sensor_node LANGUAGES C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

# Target QNX Neutrino 8.0 (qcc -Vgcc_ntoaarch64le or -Vgcc_ntox86_64)
# Intentional porting pitfall: QNX POSIX/Neutrino feature macro omitted
add_executable(sensor_node sensor_node.c)

# Intentional porting pitfall: QNX networking library omitted from link targets
target_link_libraries(sensor_node PRIVATE m)
