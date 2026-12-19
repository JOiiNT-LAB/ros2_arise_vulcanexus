# ============================================================
# 🐳 BASE ROS2 HUMBLE DESKTOP (Vulcanexus)
# ============================================================
# Pinned by digest (the tag moves): to upgrade, `docker buildx imagetools inspect
# eprosima/vulcanexus:humble-desktop` and paste the new digest.
FROM eprosima/vulcanexus:humble-desktop@sha256:c1a813dcfa2f55231574a8748c2bf446a0a57287d688239f1a3bde76a62af060

ARG DEBIAN_FRONTEND=noninteractive

# ============================================================
# 🧰 1. PACCHETTI DI SISTEMA E STRUMENTI DI SVILUPPO
# ============================================================
USER root

# Remove defunct Vulcanexus repo so apt-get update doesn't fail
RUN rm -f /etc/apt/sources.list.d/vulcanexus*.list /etc/apt/sources.list.d/*vulcanexus* 2>/dev/null || true

RUN apt-get update && apt-get install -y \
    git python3-pip python3-colcon-common-extensions python3-rosdep python3-vcstool \
    python3-yaml python3-setuptools python3-pytest python3-requests iputils-ping x11-apps mesa-utils \
    terminator curl ca-certificates portaudio19-dev wget dbus-x11 libpoco-dev \
    libyaml-cpp-dev zstd liburdfdom-tools build-essential libnet1-dev \
    && rm -rf /var/lib/apt/lists/*

# ============================================================
# 🛠️ 2. DIPENDENZE GAZEBO (Ignition Fortress), ROS 2 CONTROL E ROSIDL
# ============================================================
RUN wget https://packages.osrfoundation.org/gazebo.gpg -O /usr/share/keyrings/pkgs-osrf-archive-keyring.gpg && \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/pkgs-osrf-archive-keyring.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable $(lsb_release -cs) main" > /etc/apt/sources.list.d/gazebo-stable.list

# RealSense: only the SDK (ros-humble-librealsense2) comes from apt. The ROS wrapper
# (realsense2_camera) is built from the realsense-ros submodule pinned to 4.58.2, because the
# apt ros-humble-realsense2-camera links against a diagnostic_updater ABI that no longer exists.
# Do not add ros-humble-realsense2-camera back here.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ros-humble-control-msgs ros-humble-realtime-tools ros-humble-xacro \
    ros-humble-joint-state-publisher-gui ros-humble-ros2-control \
    ros-humble-ros2-controllers ros-humble-moveit-msgs \
    ros-humble-moveit-configs-utils ros-humble-moveit-ros-move-group \
    ros-humble-ros-gz-sim ros-humble-ros-gz ros-humble-ign-ros2-control \
    ros-humble-ros-gz-bridge ros-humble-ros-gz-interfaces \
    ros-humble-ament-cmake-clang-format ros-humble-ament-cmake-auto ros-humble-ament-cmake \
    ros-humble-librealsense2 ros-humble-control-toolbox \
    ros-humble-vision-opencv ros-humble-image-transport ros-humble-image-view \
    ros-humble-hri-msgs ros-humble-hri-rviz ros-humble-hri ros-humble-v4l2-camera \
    ros-humble-gazebo-ros-pkgs \
    ros-humble-rosidl-default-generators \
    ros-humble-rosidl-generator-c \
    ros-humble-rosidl-generator-cpp \
    ros-humble-rosidl-generator-py \
    ros-humble-rosidl-parser \
    ros-humble-rosidl-adapter \
    ros-humble-sdformat-urdf ros-humble-ros2controlcli \
    ros-humble-controller-interface ros-humble-controller-manager \
    ros-humble-hardware-interface ros-humble-hardware-interface-testing \
    ros-humble-ros2-control-test-assets ros-humble-backward-ros \
    ros-humble-generate-parameter-library ros-humble-joint-state-broadcaster \
    ros-humble-joint-trajectory-controller ros-humble-moveit-kinematics \
    ros-humble-moveit-planners-ompl ros-humble-moveit-ros-visualization \
    ros-humble-moveit-simple-controller-manager \
    libignition-gazebo6-dev libignition-plugin-dev \
    && rm -rf /var/lib/apt/lists/*

# ============================================================
# 🧠 3. AI, AUDIO E TOOLCHAIN
# ============================================================
# Pinned like the pip packages below: the versions in the image built on 2026-11-30.
RUN curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION=0.40.19 sh
# scipy esplicito (serve >=1.13): senza pin, pip trova già python3-scipy 1.8.0 installato
# via apt (compilato per numpy<1.25) e non lo reinstalla, mentre numpy viene
# aggiornato a una 2.x qui sotto - risultato: ImportError ABI a runtime
# ("numpy.dtype size changed") in qualsiasi nodo Python che importa scipy
# (es. hand_eye_calibration_ros2, che usa scipy.spatial.transform.Rotation).
# pin (Pinocchio for the Python nodes) is pinned like robotpkg's Pinocchio below, so a rebuild
# doesn't change the IK library under generic_arm_controller.
RUN pip install --no-cache-dir ollama==0.6.3 pin==4.1.0 openai-whisper==20240930 torch==2.12.1 \
    sounddevice==0.5.6 pyaudio==0.2.14 numpy==2.2.6 scipy==1.15.3 librosa==0.11.0 rpk==5.7.0 \
    setuptools==58.2.0

# Hand gesture control (arise_hand_gestures package): MediaPipe with its pip OpenCV, plus a pip
# matplotlib because mediapipe imports it at start-up and the apt one - like the apt cv2 and
# cv_bridge - is built for NumPy 1.x and fails next to the NumPy 2.x installed above.
# Pinned: pip otherwise picks OpenCV 5.x. No in-house code imports cv2 or cv_bridge.
RUN pip install --no-cache-dir mediapipe==0.10.35 opencv-contrib-python==4.13.0.92 matplotlib==3.10.9
# MediaPipe canned gesture model (Apache-2.0), read by hand_gesture_detector (model_path).
RUN mkdir -p /opt/mediapipe && \
    curl -fsSL -o /opt/mediapipe/gesture_recognizer.task \
      https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task && \
    echo "97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482  /opt/mediapipe/gesture_recognizer.task" \
      | sha256sum -c -

# Sunrise (ARISE FSTP experiment, Next Industries): only its message definitions, built
# unmodified from its repository at a fixed commit, so arise_hand_gestures' sunrise_commander can
# subscribe to what Sunrise publishes (demos/sunrise_interop). comau_msgs is their dependency.
RUN git clone https://github.com/TactigonTeam/Tactigon-Sunrise.git /opt/sunrise_ws/upstream && \
    git -C /opt/sunrise_ws/upstream checkout 867a9dfbd616c491050800f09de781245a926f7b && \
    cd /opt/sunrise_ws && bash -c "source /opt/ros/humble/setup.bash && colcon build \
      --base-paths upstream/src/sunrise_msgs \
                   upstream/sunrise_robot/COMAU-ROS2-DRIVER/comau_ros2_client/comau_msgs"

# Pinocchio (libreria C++ di dinamica robotica): non esiste un pacchetto ros-humble-pinocchio,
# serve dal repository apt di robotpkg. Richiesta da libfranka e franka_gazebo_hardware.
# Pinned: at runtime libfranka and franka_gazebo_hardware come from the host workspace
# bind-mounted over ~/ros2_ws (the image's own build below is hidden by it), so they keep
# linking the .so version they were built with (libpinocchio_*.so.X.Y.Z). An unpinned
# rebuild moved 3.9.0 -> 4.1.0 (2026-11-25): the Gazebo hardware plugin stopped loading and
# the simulated FR3 fell. robotpkg keeps old versions, so the pin keeps building. To upgrade:
# change PINOCCHIO_VERSION, rebuild the image, then rebuild those two packages (see below).
ARG PINOCCHIO_VERSION=4.1.0
# robotpkg serves no https: the key comes over http, so its fingerprint is checked first.
RUN curl -fsSL -o /tmp/robotpkg.key http://robotpkg.openrobots.org/packages/debian/robotpkg.key && \
    gpg --show-keys --with-colons /tmp/robotpkg.key \
      | grep -q '^fpr:::::::::F6F93D4D425860C0B0FBE848ADD535E05E56C3FD:' && \
    apt-key add /tmp/robotpkg.key && rm /tmp/robotpkg.key
RUN echo "deb [arch=amd64] http://robotpkg.openrobots.org/packages/debian/pub $(lsb_release -cs) robotpkg" \
    > /etc/apt/sources.list.d/robotpkg.list && \
    apt-get update && apt-get install -y --no-install-recommends \
    robotpkg-pinocchio=${PINOCCHIO_VERSION} robotpkg-py310-pinocchio=${PINOCCHIO_VERSION} \
    libgtest-dev libgmock-dev && \
    rm -rf /var/lib/apt/lists/*

# NOTA: nessuna ENV globale verso /opt/openrobots qui (né PYTHONPATH né LD_LIBRARY_PATH).
# robotpkg-pinocchio (bindings Python compilati contro NumPy 1.x, .so C++ propri) e il pacchetto
# pip "pin" (usato da generic_arm_controller, compatibile NumPy 2.x) forniscono ENTRAMBI una
# libpinocchio: se /opt/openrobots finisce nel LD_LIBRARY_PATH/PYTHONPATH di default del
# container, quello di robotpkg vince per QUALSIASI processo (anche i nodi Python UR/FR3 già
# funzionanti) causando segfault/symbol mismatch. Le variabili servono solo al build C++ di
# libfranka/franka_gazebo_hardware qui sotto: esportate lì, non globalmente.
#
# ATTENZIONE per rebuild manuali dentro il container: `franka_example_controllers` NON è
# incluso nel --packages-up-to qui sotto (nulla lo richiede come dipendenza), quindi in
# immagine non viene mai compilato con l'ambiente pinocchio attivo. Un `colcon build` completo
# lanciato a mano nel container (es. dopo `rm -rf build install`) fallisce SOLO su quel
# pacchetto (i suoi due eseguibili di test gtest, mai usati a runtime) a meno di esportare le
# stesse tre variabili solo per quel comando, es.:
#   export CMAKE_PREFIX_PATH=/opt/openrobots:$CMAKE_PREFIX_PATH
#   export PKG_CONFIG_PATH=/opt/openrobots/lib/pkgconfig:$PKG_CONFIG_PATH
#   export LD_LIBRARY_PATH=/opt/openrobots/lib:$LD_LIBRARY_PATH
#   colcon build --symlink-install
# NON mettere queste export in .bashrc o in /etc/ld.so.conf.d/ (vale lo stesso motivo della
# nota sopra: rompe i nodi Python UR/FR3 con la libpinocchio sbagliata).

# ============================================================
# 👤 4. CONFIGURAZIONE UTENTE
# ============================================================
# No sudo: for root in the running container use `docker exec -u root -it <container> bash`.
RUN useradd -ms /bin/bash rosuser && \
    usermod -aG dialout,video,audio rosuser

# Ollama keeps its models in ~/.ollama and docker-compose mounts a named volume there. A new
# volume takes the owner of this directory: without it the volume would be root-owned and
# ollama (running as rosuser) could not write the model.
RUN mkdir -p /home/rosuser/.ollama && chown rosuser:rosuser /home/rosuser/.ollama

# Configurazione ambiente per Gazebo Sim e ROS 2 (sia per root che per rosuser)
RUN echo "export ROS_DOMAIN_ID=30" >> /etc/bash.bashrc && \
    echo "source /opt/ros/humble/setup.bash" >> /home/rosuser/.bashrc && \
    echo "source /opt/sunrise_ws/install/setup.bash" >> /home/rosuser/.bashrc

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
    --skip-keys "launch_pal gazebo_ros2_control gazebo_ros ur_controllers ur_moveit_config ros2_controllers_test_nodes hardware_interface_testing gazebo_ros_pkgs python3-pyyaml ament_cmake_archlint franka_selfcollision gz_sim_vendor parallel_gripper_controller gz_plugin_vendor" || \
    echo "Alcune dipendenze non risolte, ma continuiamo..."

# Compila i pacchetti critici che dipendono dalla branch (ur_description humble + robotiq)
RUN bash -c "source /opt/ros/humble/setup.bash && \
    colcon build --symlink-install \
      --packages-select ur_description robotiq_description arm_gz_bringup ur_simulation_gz \
      --cmake-args -DCMAKE_BUILD_TYPE=Release" || \
    echo "Build parziale, continuo..."

# Compila i pacchetti Franka (sim Gazebo + hardware reale via libfranka). CMAKE_PREFIX_PATH/
# PKG_CONFIG_PATH/LD_LIBRARY_PATH verso /opt/openrobots (Pinocchio C++) solo per questo comando.
RUN bash -c "source /opt/ros/humble/setup.bash && \
    export CMAKE_PREFIX_PATH=/opt/openrobots:\$CMAKE_PREFIX_PATH && \
    export PKG_CONFIG_PATH=/opt/openrobots/lib/pkgconfig:\$PKG_CONFIG_PATH && \
    export LD_LIBRARY_PATH=/opt/openrobots/lib:\$LD_LIBRARY_PATH && \
    colcon build --symlink-install \
      --packages-up-to franka_gazebo_bringup franka_hardware franka_fr3_moveit_config \
      --cmake-args -DCMAKE_BUILD_TYPE=Release" || \
    echo "Build Franka parziale, continuo..."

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