cmake_minimum_required(VERSION 3.16)
project(rm75_ros2_control)

find_package(ament_cmake REQUIRED)

install(
  DIRECTORY config description
  DESTINATION share/${PROJECT_NAME}
)

ament_package()
