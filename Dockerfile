# ============================================================
# 🐳 BASE ROS2 HUMBLE DESKTOP (Vulcanexus)
# ============================================================
FROM eprosima/vulcanexus:humble-desktop

ARG DEBIAN_FRONTEND=noninteractive

# ============================================================
# 🧰 1. PACCHETTI DI SISTEMA E STRUMENTI DI SVILUPPO
# ============================================================
USER root

RUN apt-get update && apt-get install -y \
    git python3-pip python3-colcon-common-extensions python3-rosdep python3-vcstool \
    python3-yaml iputils-ping x11-apps mesa-utils terminator curl ca-certificates \
    portaudio19-dev wget dbus-x11 libpoco-dev libyaml-cpp-dev \
    zstd liburdfdom-tools sudo \
    && rm -rf /var/lib/apt/lists/*

# ============================================================
# 🛠️ 2. DIPENDENZE GAZEBO SIM (Harmonic) E ROS 2 CONTROL
# ============================================================
RUN wget https://packages.osrfoundation.org/gazebo.gpg -O /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg && \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" > /etc/apt/sources.list.d/gazebo-stable.list

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpoco-dev libyaml-cpp-dev \
    ros-humble-control-msgs ros-humble-realtime-tools ros-humble-xacro \
    ros-humble-joint-state-publisher-gui ros-humble-ros2-control \
    ros-humble-ros2-controllers ros-humble-moveit-msgs \
    ros-humble-moveit-configs-utils ros-humble-moveit-ros-move-group \
    ros-humble-ros-gz-sim ros-humble-ros-gz ros-humble-ign-ros2-control \
    ros-humble-ros-gz-bridge ros-humble-ros-gz-interfaces \
    ros-humble-ament-cmake-clang-format ros-humble-ament-cmake-auto \
    ros-humble-realsense2-camera ros-humble-control-toolbox \
    ros-humble-vision-opencv ros-humble-image-transport ros-humble-image-view \
    ros-humble-hri-msgs ros-humble-hri-rviz ros-humble-hri \
    ros-humble-ament-cmake-auto \
    ros-humble-ament-cmake \
    ros-humble-gazebo-ros-pkgs \
    && rm -rf /var/lib/apt/lists/*

# ============================================================
# 🧠 3. AI, AUDIO E TOOLCHAIN
# ============================================================
RUN curl -fsSL https://ollama.com/install.sh | sh
RUN pip install --no-cache-dir ollama pin openai-whisper sounddevice pyaudio numpy scipy librosa rpk

# ============================================================
# 👤 4. CONFIGURAZIONE UTENTE
# ============================================================
RUN useradd -ms /bin/bash rosuser && \
    echo "rosuser ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers && \
    usermod -aG dialout,video,audio rosuser

# Configurazione ambiente per Gazebo Sim (aggiunta in /etc/bash.bashrc per tutti)
RUN echo "export GZ_VERSION=harmonic" >> /etc/bash.bashrc && \
    echo "export ROS_DOMAIN_ID=30" >> /etc/bash.bashrc

# ============================================================
# 🤖 5. SETUP WORKSPACE E SUBMODULE
# ============================================================
WORKDIR /home/rosuser/ros2_ws

# Copia l'intero contenuto della cartella 'ros2_ws' dall'host 
# al WORKDIR attuale del container
COPY --chown=rosuser:rosuser ros2_ws/ .
RUN ls -la src/
# Inizializza i moduli git (ora 'src' è nella cartella corrente)
# Sostituisci la riga incriminata con questa:
RUN [ ! -d .git ] || git submodule update --init --recursive
# 6. RISOLUZIONE DIPENDENZE (Versione resiliente)
RUN rosdep update && \
    # Tentiamo l'installazione, ma usiamo --skip-keys per ignorare ciò che sappiamo non esistere in APT
    # Ignoriamo i pacchetti che hai visto fallire nel log precedente
    rosdep install --from-paths src --ignore-src -y -r --rosdistro humble \
    --skip-keys "launch_pal gazebo_ros2_control gazebo_ros ur_controllers ur_moveit_config ros2_controllers_test_nodes hardware_interface_testing gazebo_ros_pkgs python3-pyyaml ament_cmake_archlint" || \
    echo "Alcune dipendenze non risolte, ma continuiamo..."
USER rosuser
# ============================================================
# 🚀 6. ENTRYPOINT E AVVIO
# ============================================================
USER root
# Copia lo script di avvio che hai creato nell'host
COPY entrypoint.sh /entrypoint.sh
# Assicurati che abbia i permessi di esecuzione
RUN chmod +x /entrypoint.sh

# Definisci lo script come entrypoint principale
ENTRYPOINT ["/entrypoint.sh"]

USER rosuser