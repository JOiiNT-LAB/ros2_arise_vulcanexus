# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Leave out the integration tests when the arm packages are not installed."""

from ament_index_python.packages import get_packages_with_prefixes

# Not a skip inside the module: with the launch_testing plugin of ROS 2 Humble a module-level
# skip ends the whole session, and the other tests never run.
collect_ignore = [] if 'generic_arm_controller' in get_packages_with_prefixes() else [
    'test_service_dispatch.py']
