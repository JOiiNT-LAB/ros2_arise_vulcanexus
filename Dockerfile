#============================================================
# 🐳 BASE ROS2 HUMBLE DESKTOP (Vulcanexus)
# ============================================================
FROM eprosima/vulcanexus:humble-desktop

ARG DEBIAN_FRONTEND=noninteractive

# ============================================================
# 🧰 1. PACCHETTI DI SISTEMA+
# ============================================================
USER root

RUN apt-get update && apt-get install -y \
    git python3-pip python3-colcon-common-extensions python3-rosdep python3-vcstool \
    python3-yaml iputils-ping x11-apps mesa-utils terminator curl ca-certificates \
    portaudio19-dev wget dbus-x11 libpoco-dev libyaml-cpp-dev \
    zstd liburdfdom-tools \
    && rm -rf /var/lib/apt/lists/*

# ============================================================
# 🛠️ 2. CONFIGURAZIONE REPOSITORY GAZEBO
# ============================================================
RUN wget https://packages.osrfoundation.org/gazebo.gpg -O /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg && \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" > /etc/apt/sources.list.d/gazebo-stable.list

# RUN apt-get update && apt-get install -y \
#     # Strumenti di build e messaggi
#     libnet1-dev \
#     ros-humble-ament-cmake-clang-format \
#     ros-humble-ament-cmake\
#     ros-humble-ament-cmake-auto\
#     ros-humble-control-msgs \
#     ros-humble-realtime-tools \
#     ros-humble-xacro \
#     ros-humble-joint-state-publisher-gui \
#     ros-humble-moveit-msgs \
#     ros-humble-moveit-configs-utils \
#     ros-humble-moveit-ros-move-group \
#     ros-humble-magic-enum\
#     # Gazebo & Ignition (Librerie Doosan)
#     libignition-gazebo6-dev \
#     ros-humble-gazebo-msgs \
#     ros-humble-gazebo-ros-pkgs \
#     ros-humble-ros-gz-sim \
#     ros-humble-ros-gz \
#     ros-humble-ign-ros2-control \
#     # Driver Robot e Visione
#     ros-humble-ur-robot-driver \
#     ros-humble-ur-moveit-config \
#     ros-humble-qb-softhand-industry \
#     ros-humble-realsense2-camera \
#     ros-humble-ros2-control \
#     ros-humble-ros2-controllers \
#     ros-humble-control-toolbox \
#     ros-humble-aruco-msgs \
#     ros-humble-vision-opencv \
#     ros-humble-image-transport \
#     ros-humble-robotiq-description \
#     && rm -rf /var/lib/apt/lists/*

# ============================================================
# 🛠️ 2. CONFIGURAZIONE REPOSITORY GAZEBO
# ============================================================

RUN apt-get update && apt-get install -y \
    # Strumenti base
    libnet1-dev \
    ros-humble-ament-cmake-clang-format \
    ros-humble-ament-cmake \
    ros-humble-ament-cmake-auto \
    ros-humble-control-msgs \
    ros-humble-realtime-tools \
    ros-humble-xacro \
    ros-humble-joint-state-publisher-gui \
    ros-humble-moveit-msgs \
    ros-humble-moveit-configs-utils \
    ros-humble-moveit-ros-move-group \
    ros-humble-magic-enum \
    # Gazebo (Manteniamo solo la versione Classic, la più stabile)
    ros-humble-gazebo-msgs \
    ros-humble-gazebo-ros-pkgs \
    # Driver Robot e Visione (Ripristinati)
    ros-humble-ur-robot-driver \
    ros-humble-ur-moveit-config \
    ros-humble-ur-description \
    ros-humble-qb-softhand-industry \
    ros-humble-realsense2-camera \
    ros-humble-ros2-control \
    ros-humble-gazebo-ros2-control \
    ros-humble-ros2-controllers \
    ros-humble-control-toolbox \
    ros-humble-aruco-msgs \
    ros-humble-vision-opencv \
    ros-humble-image-transport \
    ros-humble-image-view \
    ros-humble-robotiq-description \
    && rm -rf /var/lib/apt/lists/*
# ============================================================
# 🧠 4. AI E AUDIO (Ollama + librerie Python)
# ============================================================
RUN curl -fsSL https://ollama.com/install.sh | sh
RUN pip install --no-cache-dir ollama pin openai-whisper sounddevice pyaudio numpy scipy librosa rpk

# ============================================================
# 👤 5. UTENTE E WORKSPACE
# ============================================================
RUN useradd -ms /bin/bash rosuser && \
    echo "rosuser ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers && \
    usermod -aG dialout,video,audio rosuser

USER rosuser
WORKDIR /home/rosuser
ENV PATH="/home/rosuser/.local/bin:${PATH}"

RUN rosdep update
RUN mkdir -p /home/rosuser/ros2_ws/src
WORKDIR /home/rosuser/ros2_ws

# Copia dell'entrypoint
COPY --chown=rosuser:rosuser ros2_ws/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
CMD ["bash"]

