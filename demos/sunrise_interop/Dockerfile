# ARISE interoperability demo: Sunrise (Next Industries, ARISE FSTP experiment) running
# unmodified in its own ROS 2 Jazzy container, talking to this project's Humble stack over DDS.
#
# Sunrise's own Dockerfile is not used: its unpinned base image (jazzy-base) now ships a
# Debian NumPy that pip cannot replace when installing tactigon-gear, so the build fails.
# tactigon-gear only drives the real wearable; the demo uses Sunrise's mock instead, so this
# image builds the same source, pinned, with only what the mock needs.
FROM eprosima/vulcanexus:jazzy-base-4.5.0

ARG SUNRISE_REPO=https://github.com/TactigonTeam/Tactigon-Sunrise.git
ARG SUNRISE_COMMIT=867a9dfbd616c491050800f09de781245a926f7b

RUN apt-get update && apt-get install -y --no-install-recommends git python3-pyqt5 \
    && rm -rf /var/lib/apt/lists/*

# Sunrise source as published: cloned at a fixed commit and built without changes.
WORKDIR /sunrise
RUN git clone ${SUNRISE_REPO} upstream && git -C upstream checkout ${SUNRISE_COMMIT} && \
    mkdir src && \
    cp -r upstream/src/sunrise_msgs upstream/src/sunrise src/ && \
    cp -r upstream/sunrise_robot/COMAU-ROS2-DRIVER/comau_ros2_client/comau_msgs src/

SHELL ["/bin/bash", "-c"]
RUN source /opt/vulcanexus/jazzy/setup.bash && \
    colcon build --base-paths src --packages-select comau_msgs sunrise_msgs sunrise

# Sunrise's mock GUI: publishes the same sunrise_msgs as the Tactigon driver. Our stack
# subscribes to them directly (arise_hand_gestures sunrise_commander).
CMD ["bash", "-c", "source /opt/vulcanexus/jazzy/setup.bash && source /sunrise/install/setup.bash && exec ros2 run sunrise sunrise_mock"]
