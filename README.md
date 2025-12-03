
Avvia il container: 
xhost +
docker run -it --rm --network host \
    --env="DISPLAY" \
    --volume="/tmp/.X11-unix:/tmp/.X11-unix:rw" \
    --privileged \
    vulcanexus-ur-vision



Per connettersi a una telecamera RealSense USB reale:
xhost +
docker run -it --rm --network host \
    --env="DISPLAY" \
    --volume="/tmp/.X11-unix:/tmp/.X11-unix:rw" \
    --privileged \
    --device=/dev/bus/usb \
    vulcanexus-ur-vision


#buildare  
docker compose build



xhost +local:docker
docker exec -it ros2_humble_vulcanexus bash

# rimuover cartelle vecchie se serve 
#sudo rm -rf build/ install/ log/

#compilare in ros 2
source /opt/ros/humble/setup.bash
colcon build --symlink-install
source install/setup.bash
