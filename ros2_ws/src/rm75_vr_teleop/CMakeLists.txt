cmake_minimum_required(VERSION 3.16)
project(rm75_vr_teleop)

find_package(ament_cmake REQUIRED)

install(
  PROGRAMS
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../control/rm75_vr_teleop_node.py
    DESTINATION lib/${PROJECT_NAME}
    RENAME rm75_vr_teleop_node
)

install(
  DIRECTORY config launch web
  DESTINATION share/${PROJECT_NAME}
)

ament_package()
