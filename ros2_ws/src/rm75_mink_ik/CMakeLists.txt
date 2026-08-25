cmake_minimum_required(VERSION 3.16)
project(rm75_mink_ik)

find_package(ament_cmake REQUIRED)

install(
  PROGRAMS
    ${CMAKE_CURRENT_SOURCE_DIR}/../../../control/rm75_mink_ik_node.py
  DESTINATION lib/${PROJECT_NAME}
  RENAME rm75_mink_ik_node
)

install(
  DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/../../../control/
  DESTINATION lib/${PROJECT_NAME}/control
  FILES_MATCHING PATTERN "*.py"
)

install(
  DIRECTORY config
  DESTINATION share/${PROJECT_NAME}
)

ament_package()
