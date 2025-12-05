# ============================================================
# 🐳 BASE ROS2 HUMBLE DESKTOP (Vulcanexus)
# ============================================================
FROM eprosima/vulcanexus:humble-desktop

ARG DEBIAN_FRONTEND=noninteractive

# ============================================================
# 🧰 PACCHETTI DI SISTEMA E ROS UTILI
# ============================================================
RUN apt-get update && apt-get install -y \
    git \
    python3-pip \
    python3-colcon-common-extensions \
    python3-rosdep \
    python3-vcstool \
    iputils-ping \
    x11-apps \
    mesa-utils \
    terminator \
    curl \
    ca-certificates \
    portaudio19-dev \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir 
# ============================================================
# 🤖 Pacchetti UR, SoftHand, RealSense e ROS 2 Control
# ============================================================
RUN apt-get update && apt-get install -y \
    ros-humble-ament-cmake \
    ros-humble-rosidl-default-generators \
    ros-humble-rosidl-default-runtime \
    ros-humble-rosidl-typesupport-cpp \
    ros-humble-rosidl-typesupport-introspection-cpp \
    ros-humble-ur-robot-driver \
    ros-humble-ur-moveit-config \
    ros-humble-qb-softhand-industry \
    ros-humble-realsense2-camera \
    ros-humble-ros2-control \
    ros-humble-ros2-controllers \
    ros-humble-control-toolbox \
    && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y \
    ros-humble-aruco-msgs \
    ros-humble-vision-opencv \
    ros-humble-image-transport \
    && rm -rf /var/lib/apt/lists/*

# ============================================================
# 🧠 Installazione Ollama + Mistral
# ============================================================
RUN curl -fsSL https://ollama.com/install.sh | sh && \
    pip install --no-cache-dir ollama

# ============================================================
# 🧩 Installazione Pinocchio per IK
# ============================================================
RUN pip install --no-cache-dir pin

# ============================================================
# 🎙️ Installazione Whisper, PyAudio e SoundDevice
# ============================================================
RUN pip install --no-cache-dir \
    openai-whisper \
    sounddevice \
    pyaudio \
    numpy \
    scipy \
    librosa 
# ============================================================
# 🧰 Installazione RPK (ROS Package Kit)
# ============================================================
RUN pip install --no-cache-dir rpk

# ============================================================
# 👤 Creazione utente non-root
# ============================================================
RUN useradd -ms /bin/bash rosuser && \
    echo "rosuser ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers && \
    usermod -aG dialout,video,audio rosuser

USER rosuser
WORKDIR /home/rosuser

# Aggiunge ~/.local/bin al PATH (necessario per rpk e pip user packages)
ENV PATH="/home/rosuser/.local/bin:${PATH}"

# ============================================================
# ⚙️ Inizializza ROSDEP
# ============================================================
USER root
RUN rosdep init || true
USER rosuser
RUN rosdep update

# ============================================================
# 🧩 Workspace ROS 2
# ============================================================
WORKDIR /home/rosuser/ros2_ws

# Copia entrypoint
COPY --chown=rosuser:rosuser ros2_ws/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
CMD ["bash"]
