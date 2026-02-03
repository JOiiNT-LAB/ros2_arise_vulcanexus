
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

### SOFTHAND
Segui questo info  per installare la mano
https://index.ros.org/r/qb_softhand_industry/

attivare la mano
ros2 launch qb_softhand_industry_driver softhand_industry_communication_handler.launch.py 


attivare i motori della mano
ros2 service call   /qb_softhand_industry_communication_handler/activate_motors   qb_softhand_industry_srvs/srv/Trigger "{}"

chiudere la mano
ros2 service call   /qb_softhand_industry_communication_handler/set_command   qb_softhand_industry_srvs/srv/SetCommand   "{max_repeats: 1, set_commands: true, position_command: 3000}"


Aprire la mano
ros2 service call   /qb_softhand_industry_communication_handler/set_command   qb_softhand_industry_srvs/srv/SetCommand   "{max_repeats: 1, set_commands: true, position_command: 0}"

max 3500 min 0









### DOOSAN
Avviare l'emulatore su dockek prima di utilizzare i luncher

doosan_custom_control/
├── config/
│   └── camera_calibration.yaml  # I tuoi dati di calibrazione
├── doosan_custom_control/
│   ├── __init__.py
│   ├── kin_utils.py             # Qui sposta le tue classi Pinocchio
│   ├── task_manager.py          # Qui le tue funzioni di salvataggio/esecuzione task
│   └── main_node.py             # Il nodo principale che comunica con il Doosan
├── urdf/
│   └── m1013_with_camera.xacro  # (Opzionale) Se vuoi includere la camera nell'URDF
├── package.xml
└── setup.py