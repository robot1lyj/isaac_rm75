cmake_minimum_required(VERSION 3.22)
project(isaac_vr)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(ament_cmake REQUIRED)
find_package(Boost REQUIRED)
find_package(Eigen3 REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(OpenSSL REQUIRED)
find_package(rclcpp REQUIRED)
find_package(rm75_control_msgs REQUIRED)
find_package(std_msgs REQUIRED)
find_package(Threads REQUIRED)

add_library(isaac_vr_core SHARED
  src/binary_protocol.cpp
  src/controller_frame_processor.cpp
  src/incremental_pose_mapper.cpp
)
target_include_directories(isaac_vr_core PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:include>
)
target_link_libraries(isaac_vr_core Eigen3::Eigen)

add_executable(isaac_vr_control_node
  src/isaac_vr_control_node.cpp
  src/websocket_server.cpp
)
target_link_libraries(isaac_vr_control_node
  isaac_vr_core
  Eigen3::Eigen
  OpenSSL::Crypto
  Threads::Threads
)
target_include_directories(isaac_vr_control_node PRIVATE ${Boost_INCLUDE_DIRS})
ament_target_dependencies(isaac_vr_control_node
  geometry_msgs
  rclcpp
  rm75_control_msgs
  std_msgs
)

install(
  TARGETS isaac_vr_core isaac_vr_control_node
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION lib/${PROJECT_NAME}
)
install(DIRECTORY include/ DESTINATION include)
install(DIRECTORY config launch web DESTINATION share/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_cmake_gtest REQUIRED)
  foreach(test_name IN ITEMS binary_protocol button_sequence frame_processor pose_mapper)
    ament_add_gtest(test_isaac_vr_${test_name}
      test/test_openarm_vr_${test_name}.cpp
    )
    if(TARGET test_isaac_vr_${test_name})
      target_link_libraries(test_isaac_vr_${test_name}
        isaac_vr_core
        Eigen3::Eigen
      )
    endif()
  endforeach()
endif()

ament_export_include_directories(include)
ament_export_libraries(isaac_vr_core)
ament_export_dependencies(Eigen3)
ament_package()
