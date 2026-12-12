# RescueAI Simulation (`rescueai_sim`)

ROS 2 Jazzy and Gazebo Harmonic simulation package for the RescueAI differential-drive rover in a simulated rescue environment.

## Project Architecture

The package combines:
- Gazebo simulation and a URDF-based rover.
- LiDAR-based obstacle monitoring and safety stopping.
- Keyboard teleoperation.
- SLAM using `slam_toolbox`.
- Autonomous navigation using Nav2.
- AI decision-making and rescue mission execution.

## Robot and Simulation

- Robot model: `rescueai_rover`
- URDF: `urdf/rescue_bot.urdf`
- Warehouse world: `worlds/rescue_warehouse.sdf`
- Additional world: `worlds/disaster_world.sdf`
- Simulation launch: `launch/rescue_sim.launch.py`

### Robot Sensor and Frame Specifications

- **Robot frames:** `base_footprint`, `base_link`, and `lidar_link`.
- **LiDAR:** 360 rays across 360 degrees, with a configured range of 0.15 m to 15.0 m.
- **LiDAR mounting:** `lidar_link` is mounted at `[0.05, 0.0, 0.49]` relative to `base_footprint`.
- **Camera (URDF configuration):** `640x480` resolution, `R8G8B8` format, and 15 Hz update rate.
- **IMU (URDF configuration):** 50 Hz update rate.
- **Odometry frames:** `odom` to `base_footprint`.
- **TF:** Coordinate transforms connect the odometry, robot base, and sensor frames.

Camera and IMU specifications describe the URDF sensor configuration; they do not independently confirm live ROS 2 sensor data.

## ROS 2 Topics

| Topic | Message type | Purpose |
|---|---|---|
| `/cmd_vel` | `geometry_msgs/msg/Twist` | Rover velocity commands |
| `/odom` | `nav_msgs/msg/Odometry` | Odometry |
| `/tf` | `tf2_msgs/msg/TFMessage` | Coordinate transforms |
| `/scan` | `sensor_msgs/msg/LaserScan` | LiDAR scan data |
| `/scan/points` | `sensor_msgs/msg/PointCloud2` | LiDAR point cloud |
| `/camera/image_raw` | `sensor_msgs/msg/Image` | Camera image stream |
| `/imu/data` | `sensor_msgs/msg/Imu` | IMU data |
| `/clock` | `rosgraph_msgs/msg/Clock` | Simulation clock |
| `/joint_states` | `sensor_msgs/msg/JointState` | Robot joint states |

The topics above are configured in the simulation bridge. Their live availability depends on the running simulation.

## Safety and Teleoperation

### Safe Stop

The `safe_stop` node monitors LiDAR data and prevents forward motion when an obstacle is within the configured safety distance.

Default parameters:
- `stop_distance`: 0.85 m
- `front_half_angle_deg`: 30 degrees
- `override_rate_hz`: 50 Hz
- `scan_timeout_sec`: 3.0 seconds
- `cmd_timeout_sec`: 0.5 seconds
- `allow_rotate_in_place`: true

### Keyboard Control

The `keyboard_control` node supports manual rover teleoperation through keyboard input.

### Autonomous Patrol

The `auto_patrol` node provides autonomous patrol behavior.

## SLAM and Navigation

### SLAM

The `slam.launch.py` launch file starts `slam_toolbox` using `config/slam_params.yaml`.

### Nav2

The `nav2.launch.py` launch file configures:
- Map server and AMCL.
- Planner and controller servers.
- Smoother and behavior servers.
- Behavior tree navigator.
- Waypoint follower.
- Lifecycle managers.
- `nav_cmd_mux` for velocity command routing.

The default map is:

`~/rescueai_robotics_ws/maps/rescue_warehouse_map.yaml`

## AI Rescue Mission

The integrated `rescue_mission.launch.py` launch file starts the simulation, Nav2, the AI decision node, and the rescue mission runner.

Mission waypoints:
1. `WP1_Staging`: (1.20, 0.00)
2. `WP2_Sector_North`: (-0.38, 2.20)
3. `WP3_Return_Base`: (0.00, 0.00)

Mission behavior includes:
- Waypoint navigation.
- Hazard hold and operator resume handling.
- Survivor detection validation and prioritization.
- Manual override handling.
- Return-to-waypoint behavior.
- Mission completion reporting.

## Build Instructions

Run these commands from the workspace:

    cd ~/rescueai_robotics_ws
    source /opt/ros/jazzy/setup.bash
    colcon build --symlink-install --packages-select rescueai_sim
    source install/setup.bash

## Running the Simulation

Start the basic simulation:

    cd ~/rescueai_robotics_ws
    source /opt/ros/jazzy/setup.bash
    source install/setup.bash
    ros2 launch rescueai_sim rescue_sim.launch.py

Start autonomous patrol:

    ros2 launch rescueai_sim rescue_sim.launch.py auto_patrol:=true

Start the integrated rescue mission:

    ros2 launch rescueai_sim rescue_mission.launch.py

Start SLAM separately:

    ros2 launch rescueai_sim slam.launch.py

## Tests

Run the package tests from the workspace:

    cd ~/rescueai_robotics_ws
    source /opt/ros/jazzy/setup.bash
    colcon test --packages-select rescueai_sim --event-handlers console_direct+
    colcon test-result --all --verbose

Day 10 automated test result:
- 6 tests.
- 0 errors.
- 0 failures.
- 0 skipped.

The test set includes five AI mission integration tests and one PEP257 style test.

## Package Structure

    rescueai_sim/
    ├── config/
    ├── launch/
    ├── resource/
    ├── rescueai_sim/
    ├── test/
    ├── urdf/
    ├── worlds/
    ├── package.xml
    ├── setup.py
    └── README.md

## Current Verification Notes

Build and automated test results should be checked against the latest terminal output.

Configured simulation topics and launch files do not by themselves establish that every sensor or navigation component has been verified in a live end-to-end run.
