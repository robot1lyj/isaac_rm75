cmake_minimum_required(VERSION 3.16)
project(rm75_mink_ik)

find_package(ament_cmake REQUIRED)

install(
  DIRECTORY config
  DESTINATION share/${PROJECT_NAME}
)

ament_package()
