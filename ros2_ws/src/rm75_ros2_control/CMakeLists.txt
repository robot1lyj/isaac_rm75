cmake_minimum_required(VERSION 3.16)
project(rm75_ros2_control)

find_package(ament_cmake REQUIRED)

install(
  PROGRAMS
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../control/rm75_target_mux_node.py
    DESTINATION lib/${PROJECT_NAME}
    RENAME rm75_target_mux_node
)

install(
  DIRECTORY config description
  DESTINATION share/${PROJECT_NAME}
)

ament_package()
