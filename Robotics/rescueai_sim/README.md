# RescueAI Simulation (`rescueai_sim`)

ROS 2 and Gazebo Harmonic simulation package for the RescueAI rover (`rescueai_rover`) in a simulated warehouse environment (`rescue_warehouse`).

## Robot Architecture
- **URDF Model:** `urdf/rescue_bot.urdf` (`robot name="rescueai_rover"`), with `base_footprint`, `base_link`, differential-drive wheel joints, `lidar_link` (mounted at `[0.05, 0.0, 0.49]` relative to `base_footprint`), `camera_link` (`rescue_camera` sensor defined at `640x480`, `R8G8B8`, `15 Hz`, `/camera/image_raw`), and `imu_link` (`rescue_imu` sensor defined at `50 Hz`, `/imu/data`).
- **Simulation World:** `worlds/rescue_warehouse.sdf` (`rescue_warehouse`), launched via `launch/rescue_sim.launch.py` together with `robot_state_publisher` and `ros_gz_bridge`.

## ROS 2 Topics and Bridge Flow
- **Core / Verified Active Topics:**
  - `/cmd_vel` (`geometry_msgs/msg/Twist`): Velocity commands (`linear.x`, `angular.z`) for forward, backward, clockwise, anticlockwise, combined arc, and stop motion.
  - `/odom` (`nav_msgs/msg/Odometry`): Odometry pose and twist updates (`frame_id: odom`, `child_frame_id: base_footprint`).
  - `/scan` (`sensor_msgs/msg/LaserScan`): 360-ray 2D LiDAR scan (`frame_id: rescue_robot/lidar_link/lidar`, `range_min: 0.15`, `range_max: 15.0`).
  - `/scan/points` (`sensor_msgs/msg/PointCloud2`): Bridged point cloud output from the LiDAR.
  - `/tf` and `/tf_static`: Coordinate transforms including `odom` -> `base_footprint` and `base_footprint` -> `lidar_link`.
  - `/clock` (`rosgraph_msgs/msg/Clock`): Gazebo simulation clock feed.
- **URDF-Defined / Unbridged in Current Session:** `/camera/image_raw` (`rescue_camera`) and `/imu/data` (`rescue_imu`) are defined in `urdf/rescue_bot.urdf`, but were not bridged into ROS 2 during the verification session.

## LiDAR Configuration
- 360 rays spanning `-3.14159 rad` to `+3.14159 rad` (~`0.0175 rad` increment), range limits `0.15 m` to `15.0 m`, reported under `frame_id: rescue_robot/lidar_link/lidar`.
- Verified sector range updates across front, left, right, and back directions during motion tests.

## Odometry and TF Frames
- Odometry reports `odom` -> `base_footprint` pose changes across forward, backward, clockwise (`angular.z = -0.4`), anticlockwise (`angular.z = +0.4`), combined arc (`linear.x = 0.12`, `angular.z = 0.25`), and zero-velocity stop commands.
- `tf2_echo` verified `odom` -> `base_footprint` and `base_footprint` -> `lidar_link` transforms.

## Reactive Nodes
- **`safe_stop.py` (`SafeStopNode`):** Subscribes to `/scan`, evaluates front rays within `±front_half_angle_deg` (default `30.0°`), and publishes a zero `Twist()` on `/cmd_vel` when the minimum valid front range is below `stop_distance` (default `0.60 m`).
- **`auto_patrol.py` (`AutoPatrolNode`):** Subscribes to `/scan` and publishes `/cmd_vel` at `control_rate_hz` (default `10.0 Hz`) with staleness and missing-front safety stops, emergency stop below `emergency_stop_distance` (default `0.55 m`), directional turning toward the clearer side (`left` vs. `right` using the 25th-percentile sector distance) when an obstacle is closer than `front_clear_distance` (default `0.85 m`), and forward patrol at `forward_speed` (default `0.20 m/s`) when clear.

## Known Limitations and Future Improvements
- Mapping, SLAM (`slam_toolbox` / `cartographer`), and `nav2` autonomous goal-pose navigation packages are not installed or configured yet; current autonomy is reactive (`safe_stop` and `auto_patrol`).
- Camera (`/camera/image_raw`) and IMU (`/imu/data`) ROS 2 bridge/sensor usage can be enabled in a future milestone when vision or sensor fusion is required.
- Avoid running duplicate `safe_stop` instances simultaneously so `/cmd_vel` publishers do not conflict.
