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
# 🛠️ 2. CHIAVI MODERNE GAZEBO (No apt-key) E DIPENDENZE DOOSAN / ARISE
# ============================================================
# Scarica la chiave GPG moderna nei keyrings (evita il deprecated apt-key add)
RUN wget https://packages.osrfoundation.org/gazebo.gpg -O /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg && \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" > /etc/apt/sources.list.d/gazebo-stable.list

# Installazione di tutte le librerie grafiche, simulazione e controller richiesti
RUN apt-get update && apt-get install -y \
    # Librerie di sviluppo richieste esplicitamente
    libpoco-dev \
    libyaml-cpp-dev \
    libignition-gazebo6-dev \
    # Pacchetti ROS 2 Control e Strumenti Core
    ros-humble-control-msgs \
    ros-humble-realtime-tools \
    ros-humble-xacro \
    ros-humble-joint-state-publisher-gui \
    ros-humble-ros2-control \
    ros-humble-ros2-controllers \
    # MoveIt 2
    ros-humble-moveit-msgs \
    ros-humble-moveit-configs-utils \
    ros-humble-moveit-ros-move-group \
    # Simulazione (Gazebo Classic + Ignition + Interfacce di integrazione)
    ros-humble-gazebo-msgs \
    ros-humble-gazebo-ros-pkgs \
    ros-humble-ros-gz-sim \
    ros-humble-ros-gz \
    ros-humble-ign-ros2-control \
    # Driver e Visione (Mantenuti per compatibilità ecosistema ARISE)
    libnet1-dev \
    ros-humble-ament-cmake-clang-format \
    ros-humble-ament-cmake \
    ros-humble-ament-cmake-auto \
    ros-humble-magic-enum \
    ros-humble-ur-robot-driver \
    ros-humble-ur-moveit-config \
    ros-humble-ur-description \
    ros-humble-qb-softhand-industry \
    ros-humble-realsense2-camera \
    ros-humble-control-toolbox \
    ros-humble-aruco-msgs \
    ros-humble-vision-opencv \
    ros-humble-image-transport \
    ros-humble-image-view \
    ros-humble-robotiq-description \
    && rm -rf /var/lib/apt/lists/*

# ============================================================
# 🧠 3. INTEGRAZIONE AI E AUDIO (Ollama + Whisper + Moduli Core)
# ============================================================
RUN curl -fsSL https://ollama.com/install.sh | sh
RUN pip install --no-cache-dir ollama pin openai-whisper sounddevice pyaudio numpy scipy librosa rpk

# ============================================================
# 👤 4. CONFIGURAZIONE UTENTE NON-ROOT (rosuser)
# ============================================================
RUN useradd -ms /bin/bash rosuser && \
    echo "rosuser ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers && \
    usermod -aG dialout,video,audio rosuser

RUN mkdir -p /home/rosuser/ros2_ws/src && \
    chown -R rosuser:rosuser /home/rosuser/ros2_ws

USER rosuser
WORKDIR /home/rosuser
ENV PATH="/home/rosuser/.local/bin:${PATH}"

# Configura il source automatico di Vulcanexus per ogni nuovo terminale del container
RUN echo "source /opt/vulcanexus/humble/setup.bash" >> ~/.bashrc

RUN rosdep update

# ============================================================
# 🤖 5. CONTROLLO E RISOLUZIONE DIPENDENZE WORKSPACE
# ============================================================
WORKDIR /home/rosuser/ros2_ws
RUN sudo apt-get update && \
    if [ -d "src" ] && [ "$(ls -A src)" ]; then \
        rosdep install --from-paths src --ignore-src -y -r; \
    fi \
    && sudo rm -rf /var/lib/apt/lists/*

# ============================================================
# 🚀 6. ENTRYPOINT
# ============================================================
COPY --chown=rosuser:rosuser ros2_ws/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
CMD ["bash"]