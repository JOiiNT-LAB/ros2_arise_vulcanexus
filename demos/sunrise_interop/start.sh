#!/bin/bash
# Start the demo adapter, then Sunrise's mock GUI (or only the adapter with MOCK=false).
set -e
source /opt/vulcanexus/jazzy/setup.bash
source /sunrise/install/setup.bash
python3 /sunrise/sunrise_adapter.py &
if [ "${MOCK:-true}" = "true" ]; then
  exec ros2 run sunrise sunrise_mock
fi
wait
