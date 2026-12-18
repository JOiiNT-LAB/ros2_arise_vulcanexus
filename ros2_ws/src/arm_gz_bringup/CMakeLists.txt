cmake_minimum_required(VERSION 3.8)
project(arm_gz_bringup)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# find dependencies
find_package(ament_cmake REQUIRED)
# uncomment the following section in order to fill in
# further dependencies manually.
# find_package(<dependency> REQUIRED)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  # the following line skips the linter which checks for copyrights
  # comment the line when a copyright and license is added to all source files
  set(ament_cmake_copyright_FOUND TRUE)
  # the following line skips cpplint (only works in a git repo)
  # comment the line when this package is in a git repo and when
  # a copyright and license is added to all source files
  set(ament_cmake_cpplint_FOUND TRUE)
  ament_lint_auto_find_test_dependencies()
endif()
install(DIRECTORY urdf launch config worlds rviz models
  DESTINATION share/${PROJECT_NAME})
# Pick demo helpers: `ros2 run arm_gz_bringup sim_grasp | goto_cube`
install(PROGRAMS scripts/sim_grasp.py
  DESTINATION lib/${PROJECT_NAME} RENAME sim_grasp)
install(PROGRAMS scripts/goto_cube.py
  DESTINATION lib/${PROJECT_NAME} RENAME goto_cube)
install(PROGRAMS scripts/check_locator.py
  DESTINATION lib/${PROJECT_NAME} RENAME check_locator)
ament_package()
