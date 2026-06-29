# ============================================================
# 🐳 BASE ROS2 HUMBLE DESKTOP (Vulcanexus)
# ============================================================
FROM eprosima/vulcanexus:humble-desktop

ARG DEBIAN_FRONTEND=noninteractive

# ============================================================
# 🧰 1. PACCHETTI DI SISTEMA E STRUMENTI DI SVILUPPO
# ============================================================
USER root

# Remove defunct Vulcanexus repo so apt-get update doesn't fail
RUN rm -f /etc/apt/sources.list.d/vulcanexus*.list /etc/apt/sources.list.d/*vulcanexus* 2>/dev/null || true

RUN apt-get update && apt-get install -y \
    git python3-pip python3-colcon-common-extensions python3-rosdep python3-vcstool \
    python3-yaml python3-setuptools python3-pytest iputils-ping x11-apps mesa-utils \
    terminator curl ca-certificates portaudio19-dev wget dbus-x11 libpoco-dev \
    libyaml-cpp-dev zstd liburdfdom-tools sudo build-essential libnet1-dev \
    && rm -rf /var/lib/apt/lists/*

# ============================================================
# 🛠️ 2. DIPENDENZE GAZEBO SIM (Harmonic), ROS 2 CONTROL E ROSIDL
# ============================================================
RUN wget https://packages.osrfoundation.org/gazebo.gpg -O /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg && \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" > /etc/apt/sources.list.d/gazebo-stable.list

RUN apt-get update && apt-get install -y --no-install-recommends \
    ros-humble-control-msgs ros-humble-realtime-tools ros-humble-xacro \
    ros-humble-joint-state-publisher-gui ros-humble-ros2-control \
    ros-humble-ros2-controllers ros-humble-moveit-msgs \
    ros-humble-moveit-configs-utils ros-humble-moveit-ros-move-group \
    ros-humble-ros-gz-sim ros-humble-ros-gz ros-humble-ign-ros2-control \
    ros-humble-ros-gz-bridge ros-humble-ros-gz-interfaces \
    ros-humble-ament-cmake-clang-format ros-humble-ament-cmake-auto ros-humble-ament-cmake \
    ros-humble-realsense2-camera ros-humble-control-toolbox \
    ros-humble-vision-opencv ros-humble-image-transport ros-humble-image-view \
    ros-humble-hri-msgs ros-humble-hri-rviz ros-humble-hri \
    ros-humble-gazebo-ros-pkgs \
    ros-humble-rosidl-default-generators \
    ros-humble-rosidl-generator-c \
    ros-humble-rosidl-generator-cpp \
    ros-humble-rosidl-generator-py \
    ros-humble-rosidl-parser \
    ros-humble-rosidl-adapter \
    && rm -rf /var/lib/apt/lists/*

# ============================================================
# 🧠 3. AI, AUDIO E TOOLCHAIN
# ============================================================
RUN curl -fsSL https://ollama.com/install.sh | sh
RUN pip install --no-cache-dir ollama pin openai-whisper sounddevice pyaudio numpy scipy librosa rpk setuptools==58.2.0

# ============================================================
# 👤 4. CONFIGURAZIONE UTENTE
# ============================================================
RUN useradd -ms /bin/bash rosuser && \
    echo "rosuser ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers && \
    usermod -aG dialout,video,audio rosuser

# Configurazione ambiente per Gazebo Sim e ROS 2 (sia per root che per rosuser)
RUN echo "export GZ_VERSION=harmonic" >> /etc/bash.bashrc && \
    echo "export ROS_DOMAIN_ID=30" >> /etc/bash.bashrc && \
    echo "source /opt/ros/humble/setup.bash" >> /home/rosuser/.bashrc

# ============================================================
# 🤖 5. SETUP WORKSPACE E SUBMODULE
# ============================================================
WORKDIR /home/rosuser/ros2_ws

# Copia l'intero contenuto della cartella 'ros2_ws' dall'host 
COPY --chown=rosuser:rosuser ros2_ws/ .

# Inizializza i moduli git se presente un repository
RUN [ ! -d .git ] || git submodule update --init --recursive

# Risoluzione dipendenze resiliente via rosdep
RUN rosdep update && \
    rosdep install --from-paths src --ignore-src -y -r --rosdistro humble \
    --skip-keys "launch_pal gazebo_ros2_control gazebo_ros ur_controllers ur_moveit_config ros2_controllers_test_nodes hardware_interface_testing gazebo_ros_pkgs python3-pyyaml ament_cmake_archlint" || \
    echo "Alcune dipendenze non risolte, ma continuiamo..."

# Compila i pacchetti critici che dipendono dalla branch (ur_description humble + robotiq)
RUN bash -c "source /opt/ros/humble/setup.bash && \
    colcon build --symlink-install \
      --packages-select ur_description robotiq_description tools_config ur_simulation_gz \
      --cmake-args -DCMAKE_BUILD_TYPE=Release" || \
    echo "Build parziale, continuo..."

# Aggiorna il .bashrc dell'utente per includere anche il workspace compilato in futuro
RUN echo "if [ -f /home/rosuser/ros2_ws/install/setup.bash ]; then source /home/rosuser/ros2_ws/install/setup.bash; fi" >> /home/rosuser/.bashrc && \
    echo "export IGN_GAZEBO_RESOURCE_PATH=/home/rosuser/ros2_ws/install/ur_description/share:/home/rosuser/ros2_ws/install/robotiq_description/share:\$IGN_GAZEBO_RESOURCE_PATH" >> /home/rosuser/.bashrc

# ============================================================
# 🚀 6. ENTRYPOINT E AVVIO
# ============================================================
# Copia lo script di avvio dall'host (deve essere nella stessa cartella del Dockerfile)
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Definisci lo script come entrypoint principale
ENTRYPOINT ["/entrypoint.sh"]

# Lascia il container pronto con l'utente non-root
USER rosuser