#============================================================
# 🐳 BASE ROS2 HUMBLE DESKTOP (Vulcanexus)
# ============================================================
FROM eprosima/vulcanexus:humble-desktop

ARG DEBIAN_FRONTEND=noninteractive

# ============================================================
# 🧰 1. PACCHETTI DI SISTEMA + DIPENDENZE DOOSAN + ZSTD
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
# Usiamo un metodo più moderno per evitare il warning "legacy trusted.gpg"
RUN wget https://packages.osrfoundation.org/gazebo.gpg -O /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg && \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" > /etc/apt/sources.list.d/gazebo-stable.list

# # ============================================================
# # 🤖 3. INSTALLAZIONE ROS2 E DRIVER (Senza pacchetti inesistenti)
# # ============================================================
# RUN apt-get update && apt-get install -y \
#     # Strumenti di build e messaggi
#     ros-humble-ament-cmake-clang-format \
#     ros-humble-ament-cmake \
#     ros-humble-ament-cmake-auto \
#     ros-humble-rosidl-default-generators \
#     ros-humble-rosidl-runtime \
#     ros-humble-rosidl-typesupport-interface \
#     ros-humble-rosidl-typesupport-cpp \
#     ros-humble-rosidl-typesupport-introspection-cpp \
#     ros-humble-control-msgs \
#     ros-humble-realtime-tools \
#     ros-humble-xacro \
#     ros-humble-joint-state-publisher-gui \
#     ros-humble-moveit-msgs \
#     ros-humble-moveit-configs-utils \
#     ros-humble-moveit-ros-move-group \
#     # Gazebo & Ignition (Librerie Doosan)
#     libignition-gazebo6-dev \
#     ros-humble-gazebo-msgs \
#     ros-humble-gazebo-ros-pkgs \
#     ros-humble-ros-gz-sim \
#     ros-humble-ros-gz \
#     ros-humble-ign-ros2-control \
#     # Driver Robot e Visione
#     #ros-humble-ur-robot-driver \
#     ros-humble-ur-moveit-config \
#     ros-humble-qb-softhand-industry \
#     ros-humble-realsense2-camera \
#     ros-humble-ros2-control \
#     ros-humble-ros2-controllers \
#     ros-humble-control-toolbox \
#     ros-humble-aruco-msgs \
#     ros-humble-vision-opencv \
#     ros-humble-image-transport \
#     && rm -rf /var/lib/apt/lists/*

RUN apt-get update && apt-get install -y \
    # Strumenti di build e messaggi
    libnet1-dev \
    ros-humble-ament-cmake-clang-format \
    ros-humble-ament-cmake\
    ros-humble-ament-cmake-auto\
    ros-humble-control-msgs \
    ros-humble-realtime-tools \
    ros-humble-xacro \
    ros-humble-joint-state-publisher-gui \
    ros-humble-moveit-msgs \
    ros-humble-moveit-configs-utils \
    ros-humble-moveit-ros-move-group \
    ros-humble-magic-enum\
    # Gazebo & Ignition (Librerie Doosan)
    libignition-gazebo6-dev \
    ros-humble-gazebo-msgs \
    ros-humble-gazebo-ros-pkgs \
    ros-humble-ros-gz-sim \
    ros-humble-ros-gz \
    ros-humble-ign-ros2-control \
    # Driver Robot e Visione
    ros-humble-ur-robot-driver \
    ros-humble-ur-moveit-config \
    ros-humble-qb-softhand-industry \
    ros-humble-realsense2-camera \
    ros-humble-ros2-control \
    ros-humble-ros2-controllers \
    ros-humble-control-toolbox \
    ros-humble-aruco-msgs \
    ros-humble-vision-opencv \
    ros-humble-image-transport \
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


# #============================================================
# # 🐳 BASE ROS2 HUMBLE DESKTOP (Vulcanexus)
# # ============================================================
# FROM eprosima/vulcanexus:humble-desktop

# ARG DEBIAN_FRONTEND=noninteractive

# # ============================================================
# # 🧰 PACCHETTI DI SISTEMA E ROS UTILI
# # ============================================================
# RUN apt-get update && apt-get install -y \
#     git \
#     python3-pip \
#     python3-colcon-common-extensions \
#     python3-rosdep \
#     python3-vcstool \
#     iputils-ping \
#     x11-apps \
#     mesa-utils \
#     terminator \
#     curl \
#     ca-certificates \
#     portaudio19-dev \
#     && rm -rf /var/lib/apt/lists/*
# # ============================================================
# # 🤖 Pacchetti UR, SoftHand, RealSense e ROS 2 Control
# # ============================================================
# RUN apt-get update && apt-get install -y \
#     ros-humble-ament-cmake \
#     ros-humble-rosidl-default-generators \
#     ros-humble-rosidl-default-runtime \
#     ros-humble-rosidl-typesupport-cpp \
#     ros-humble-rosidl-typesupport-introspection-cpp \
#     ros-humble-ur-robot-driver \
#     ros-humble-ur-moveit-config \
#     ros-humble-qb-softhand-industry \
#     ros-humble-realsense2-camera \
#     ros-humble-ros2-control \
#     ros-humble-ros2-controllers \
#     ros-humble-control-toolbox \
#     && rm -rf /var/lib/apt/lists/*
# RUN apt-get update && apt-get install -y \
#     ros-humble-aruco-msgs \
#     ros-humble-vision-opencv \
#     ros-humble-image-transport \
#     && rm -rf /var/lib/apt/lists/*

# # ============================================================
# # 🧠 Installazione Ollama + Mistral
# # ============================================================
# RUN curl -fsSL https://ollama.com/install.sh | sh && \
#     pip install --no-cache-dir ollama

# # ============================================================
# # 🧩 Installazione Pinocchio per IK
# # ============================================================
# RUN pip install --no-cache-dir pin

# # ============================================================
# # 🎙️ Installazione Whisper, PyAudio e SoundDevice
# # ============================================================
# RUN pip install --no-cache-dir \
#     openai-whisper \
#     sounddevice \
#     pyaudio \
#     numpy \
#     scipy \
#     librosa 
# # ============================================================
# # 🧰 Installazione RPK (ROS Package Kit)
# # ============================================================
# RUN pip install --no-cache-dir rpk

# # ============================================================
# # 👤 Creazione utente non-root
# # ============================================================
# RUN useradd -ms /bin/bash rosuser && \
#     echo "rosuser ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers && \
#     usermod -aG dialout,video,audio rosuser

# USER rosuser
# WORKDIR /home/rosuser

# # Aggiunge ~/.local/bin al PATH (necessario per rpk e pip user packages)
# ENV PATH="/home/rosuser/.local/bin:${PATH}"

# # ============================================================
# # ⚙️ Inizializza ROSDEP
# # ============================================================
# USER root
# RUN rosdep init || true
# USER rosuser
# RUN rosdep update

# # ============================================================
# # 🧩 Workspace ROS 2
# # ============================================================
# WORKDIR /home/rosuser/ros2_ws

# # Copia entrypoint
# COPY --chown=rosuser:rosuser ros2_ws/entrypoint.sh /entrypoint.sh
# RUN chmod +x /entrypoint.sh

# ENTRYPOINT ["/entrypoint.sh"]
# CMD ["bash"]
