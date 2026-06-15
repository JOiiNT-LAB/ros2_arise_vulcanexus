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
# Setup repository Gazebo
RUN wget https://packages.osrfoundation.org/gazebo.gpg -O /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg && \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" > /etc/apt/sources.list.d/gazebo-stable.list

RUN apt-get update && apt-get install -y \
    libpoco-dev libyaml-cpp-dev \
    ros-humble-control-msgs ros-humble-realtime-tools ros-humble-xacro \
    ros-humble-joint-state-publisher-gui ros-humble-ros2-control \
    ros-humble-ros2-controllers ros-humble-moveit-msgs \
    ros-humble-moveit-configs-utils ros-humble-moveit-ros-move-group \
    ros-humble-ros-gz-sim ros-humble-ros-gz ros-humble-ign-ros2-control \
    ros-humble-ros-gz-bridge ros-humble-ros-gz-interfaces \
    ros-humble-ament-cmake-clang-format ros-humble-ament-cmake-auto \
    ros-humble-magic-enum ros-humble-realsense2-camera ros-humble-control-toolbox \
    ros-humble-vision-opencv ros-humble-image-transport ros-humble-image-view \
    ros-humble-libhri ros-humble-hri-msgs ros-humble-hri-rviz ros-humble-hri \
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

USER rosuser
WORKDIR /home/rosuser

# Configurazione ambiente per Gazebo Sim
RUN echo "source /opt/vulcanexus/humble/setup.bash" >> ~/.bashrc && \
    echo "export GZ_VERSION=harmonic" >> ~/.bashrc && \
    echo "export ROS_DOMAIN_ID=30" >> ~/.bashrc

# ============================================================
# 🤖 5. SETUP WORKSPACE E SUBMODULE
# ============================================================
RUN mkdir -p /home/rosuser/ros2_ws/src
WORKDIR /home/rosuser/ros2_ws

# Copia il codice (assicurati che il tuo contesto di build includa i .git)
COPY --chown=rosuser:rosuser . /home/rosuser/ros2_ws/

# Inizializza i moduli git (assumendo che siano definiti nel .gitmodules)
RUN git submodule update --init --recursive

# Risoluzione dipendenze (rosdep)
RUN sudo rosdep update && \
    rosdep install --from-paths src --ignore-src -y -r

# ============================================================
# 🚀 6. ENTRYPOINT
# ============================================================
ENTRYPOINT ["/home/rosuser/ros2_ws/entrypoint.sh"]
CMD ["bash"]