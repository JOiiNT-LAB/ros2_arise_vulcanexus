cmake_minimum_required(VERSION 3.5)
project(franka_description_panda_legacy)
find_package(ament_cmake REQUIRED)

install(DIRECTORY
  robots meshes launch rviz
  DESTINATION share/${PROJECT_NAME}/
)

ament_package()
