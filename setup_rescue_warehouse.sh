#!/usr/bin/env bash
# RescueAI warehouse world + rover with multi-layer LiDAR (Gazebo Sim / Harmonic, SDF 1.9)
# Usage:  bash setup_rescue_warehouse.sh

cd ~/rescueai_robotics_ws/src/rescueai_sim || exit 1
mkdir -p worlds

python3 - <<'PY'
import math
from pathlib import Path

out = Path("worlds/rescue_warehouse.sdf")


# ---------------------------------------------------------------- helpers
def material(rgb, spec=0.1):
    r, g, b = rgb
    return (f"<material><ambient>{r*0.7:.3f} {g*0.7:.3f} {b*0.7:.3f} 1</ambient>"
            f"<diffuse>{r:.3f} {g:.3f} {b:.3f} 1</diffuse>"
            f"<specular>{spec} {spec} {spec} 1</specular></material>")


def box(name, size, pose, rgb, collision=True, spec=0.1):
    sx, sy, sz = size
    p = " ".join(str(v) for v in pose)
    geo = f"<geometry><box><size>{sx} {sy} {sz}</size></box></geometry>"
    s = ""
    if collision:
        s += f'<collision name="{name}_col"><pose>{p}</pose>{geo}</collision>\n'
    s += f'<visual name="{name}_vis"><pose>{p}</pose>{geo}{material(rgb, spec)}</visual>\n'
    return s


def static_model(name, pose, body):
    p = " ".join(str(v) for v in pose)
    return (f'<model name="{name}"><static>true</static><pose>{p}</pose>'
            f'<link name="link">\n{body}</link></model>\n')


# ---------------------------------------------------------------- crate
def crate(name, x, y, z, size=1.2, yaw=0.0):
    wood = (0.45, 0.28, 0.12)
    dark = (0.30, 0.18, 0.08)
    s = size
    body = box("body", (s, s, s), (0, 0, s / 2, 0, 0, 0), wood)
    h = s / 2 + 0.01
    i = 0
    # faces along x
    for sx in (1, -1):
        for sz in (1, -1):
            body += box(f"xs{i}", (0.04, s, 0.08), (sx * h, 0, s / 2 + sz * (s / 2 - 0.06), 0, 0, 0), dark, False)
            i += 1
        body += box(f"xd{i}", (0.04, 0.07, s * 1.35), (sx * h, 0, s / 2, 0.785, 0, 0), dark, False)
        i += 1
    # faces along y
    for sy in (1, -1):
        for sz in (1, -1):
            body += box(f"ys{i}", (s, 0.04, 0.08), (0, sy * h, s / 2 + sz * (s / 2 - 0.06), 0, 0, 0), dark, False)
            i += 1
        body += box(f"yd{i}", (0.07, 0.04, s * 1.35), (0, sy * h, s / 2, 0, 0.785, 0), dark, False)
        i += 1
    return static_model(name, (x, y, z, 0, 0, yaw), body)


# ---------------------------------------------------------------- barrier
def barrier(name, x, y, yaw=0.0):
    concrete = (0.55, 0.55, 0.53)
    yellow = (0.95, 0.75, 0.05)
    black = (0.05, 0.05, 0.05)
    body = box("base", (2.0, 0.5, 0.5), (0, 0, 0.25, 0, 0, 0), concrete, True)
    body += box("col", (2.0, 0.5, 0.8), (0, 0, 0.4, 0, 0, 0), concrete, True)[:0]  # (keeps single collision below)
    body += '<collision name="top_col"><pose>0 0 0.65 0 0 0</pose><geometry><box><size>1.9 0.4 0.3</size></box></geometry></collision>\n'
    for k in range(8):
        col = yellow if k % 2 == 0 else black
        body += box(f"stripe{k}", (0.25, 0.42, 0.3), (-0.875 + 0.25 * k, 0, 0.65, 0, 0, 0), col, False)
    return static_model(name, (x, y, 0, 0, 0, yaw), body)


# ---------------------------------------------------------------- warehouse shell
W, L, H = 20.0, 16.0, 5.0          # x-size, y-size, height
wall_c = (0.80, 0.80, 0.78)
band_c = (0.30, 0.31, 0.33)
walls = ""
for nm, size, pose in [
    ("wall_back",  (0.3, L, H), (W / 2, 0, H / 2)),
    ("wall_front", (0.3, L, H), (-W / 2, 0, H / 2)),
    ("wall_left",  (W, 0.3, H), (0, L / 2, H / 2)),
    ("wall_right", (W, 0.3, H), (0, -L / 2, H / 2)),
]:
    walls += box(nm, size, pose + (0, 0, 0), wall_c)
# dark lower band on back wall + door
walls += box("band_back", (0.32, L - 0.2, 1.2), (W / 2 - 0.02, 0, 0.6, 0, 0, 0), band_c, False)
walls += box("door", (0.35, 1.6, 2.6), (W / 2 - 0.03, -1.0, 1.3, 0, 0, 0), (0.08, 0.08, 0.09), False)
# ceiling + beams + pillars
walls += box("ceiling", (W, L, 0.2), (0, 0, H, 0, 0, 0), (0.22, 0.22, 0.23), False)
for k, bx in enumerate((-6, 0, 6)):
    walls += box(f"beam{k}", (0.4, L, 0.5), (bx, 0, H - 0.35, 0, 0, 0), (0.15, 0.15, 0.17), False)
for k, py in enumerate((-7.8, 7.8)):
    for j, px in enumerate((-6, 0, 6)):
        walls += box(f"pillar{k}{j}", (0.5, 0.4, H), (px, py, H / 2, 0, 0, 0), (0.35, 0.35, 0.36))
shell = static_model("warehouse_shell", (0, 0, 0, 0, 0, 0), walls)

# ---------------------------------------------------------------- props (obstacles)
props = ""
props += crate("crate_1", 4.0, 3.2, 0.0, 1.3, 0.15)
props += crate("crate_2", 8.5, -4.5, 0.0, 1.1, 0.0)
props += crate("crate_3", 9.6, -4.6, 0.0, 1.1, 0.1)
props += crate("crate_4", 8.5, -5.7, 0.0, 1.1, 0.0)
props += crate("crate_5", 9.0, -5.1, 1.1, 1.0, 0.3)
props += crate("crate_6", -5.0, -3.0, 0.0, 1.0, -0.2)
props += barrier("barrier_1", 5.5, -2.8, 0.30)
props += barrier("barrier_2", 2.5, 5.5, 1.57)
props += barrier("barrier_3", 8.0, 1.0, 0.00)
props += barrier("barrier_4", -3.0, 4.0, 0.60)
props += barrier("barrier_5", 0.0, -6.0, 0.00)
props += barrier("barrier_6", 6.0, 6.0, -0.40)

# ---------------------------------------------------------------- lights
lights = ""
for i, (lx, ly) in enumerate([(-6, -4), (-6, 4), (0, -4), (0, 4), (6, -4), (6, 4)]):
    lights += f"""
    <light type="point" name="ceiling_light_{i}">
      <pose>{lx} {ly} 4.5 0 0 0</pose>
      <diffuse>1 0.97 0.9 1</diffuse>
      <specular>0.3 0.3 0.3 1</specular>
      <attenuation><range>20</range><constant>0.4</constant><linear>0.02</linear><quadratic>0.004</quadratic></attenuation>
      <cast_shadows>false</cast_shadows>
    </light>"""

# ---------------------------------------------------------------- rover
rover = """
    <model name="rescue_robot">
      <pose>1.23 0.45 0 0 0 0.72</pose>

      <!-- ===== chassis ===== -->
      <link name="base_link">
        <pose>0 0 0.18 0 0 0</pose>
        <inertial>
          <mass>8.0</mass>
          <inertia><ixx>0.1</ixx><iyy>0.2</iyy><izz>0.25</izz><ixy>0</ixy><ixz>0</ixz><iyz>0</iyz></inertia>
        </inertial>
        <collision name="chassis_col">
          <geometry><box><size>0.50 0.32 0.14</size></box></geometry>
        </collision>
        <visual name="chassis_vis">
          <geometry><box><size>0.50 0.32 0.14</size></box></geometry>
          <material><ambient>0.85 0.85 0.85 1</ambient><diffuse>0.95 0.95 0.95 1</diffuse></material>
        </visual>
        <visual name="bottom_plate">
          <pose>0 0 -0.09 0 0 0</pose>
          <geometry><box><size>0.46 0.30 0.04</size></box></geometry>
          <material><ambient>0.05 0.05 0.05 1</ambient><diffuse>0.1 0.1 0.1 1</diffuse></material>
        </visual>
        <visual name="top_cover">
          <pose>-0.05 0 0.09 0 0 0</pose>
          <geometry><box><size>0.30 0.26 0.05</size></box></geometry>
          <material><ambient>0.1 0.1 0.1 1</ambient><diffuse>0.15 0.15 0.15 1</diffuse></material>
        </visual>
        <visual name="front_camera">
          <pose>0.26 0 0.0 0 0 0</pose>
          <geometry><box><size>0.03 0.16 0.07</size></box></geometry>
          <material><ambient>0.02 0.02 0.02 1</ambient><diffuse>0.05 0.05 0.05 1</diffuse></material>
        </visual>
        <visual name="red_light_l">
          <pose>0.255 0.11 0.04 0 0 0</pose>
          <geometry><sphere><radius>0.012</radius></sphere></geometry>
          <material><ambient>1 0 0 1</ambient><diffuse>1 0.1 0.1 1</diffuse><emissive>1 0 0 1</emissive></material>
        </visual>
        <visual name="red_light_r">
          <pose>0.255 -0.11 0.04 0 0 0</pose>
          <geometry><sphere><radius>0.012</radius></sphere></geometry>
          <material><ambient>1 0 0 1</ambient><diffuse>1 0.1 0.1 1</diffuse><emissive>1 0 0 1</emissive></material>
        </visual>
        <!-- LiDAR mast -->
        <visual name="mast">
          <pose>-0.05 0 0.26 0 0 0</pose>
          <geometry><cylinder><radius>0.04</radius><length>0.36</length></cylinder></geometry>
          <material><ambient>0.05 0.05 0.05 1</ambient><diffuse>0.1 0.1 0.1 1</diffuse></material>
        </visual>
        <!-- antenna -->
        <visual name="antenna">
          <pose>-0.2 0.1 0.30 0 0 0</pose>
          <geometry><cylinder><radius>0.005</radius><length>0.45</length></cylinder></geometry>
          <material><ambient>0 0 0 1</ambient><diffuse>0.05 0.05 0.05 1</diffuse></material>
        </visual>
      </link>

      <!-- ===== LiDAR ===== -->
      <link name="lidar_link">
        <pose>-0.05 0 0.64 0 0 0</pose>
        <inertial>
          <mass>0.4</mass>
          <inertia><ixx>0.0005</ixx><iyy>0.0005</iyy><izz>0.0005</izz><ixy>0</ixy><ixz>0</ixz><iyz>0</iyz></inertia>
        </inertial>
        <visual name="lidar_body">
          <geometry><cylinder><radius>0.065</radius><length>0.08</length></cylinder></geometry>
          <material><ambient>0.05 0.05 0.06 1</ambient><diffuse>0.1 0.1 0.12 1</diffuse></material>
        </visual>
        <visual name="lidar_ring">
          <pose>0 0 0.03 0 0 0</pose>
          <geometry><cylinder><radius>0.068</radius><length>0.015</length></cylinder></geometry>
          <material><ambient>0 0.6 0.8 1</ambient><diffuse>0 0.8 1 1</diffuse><emissive>0 0.7 0.9 1</emissive></material>
        </visual>
        <sensor name="lidar" type="gpu_lidar">
          <topic>scan</topic>
          <update_rate>10</update_rate>
          <always_on>true</always_on>
          <visualize>true</visualize>
          <lidar>
            <scan>
              <horizontal>
                <samples>360</samples>
                <resolution>1</resolution>
                <min_angle>-3.14159</min_angle>
                <max_angle>3.14159</max_angle>
              </horizontal>
              <vertical>
                <samples>16</samples>
                <resolution>1</resolution>
                <min_angle>-0.52</min_angle>
                <max_angle>0.05</max_angle>
              </vertical>
            </scan>
            <range><min>0.15</min><max>15.0</max><resolution>0.01</resolution></range>
            <noise><type>gaussian</type><mean>0.0</mean><stddev>0.01</stddev></noise>
          </lidar>
        </sensor>
      </link>

      <joint name="lidar_joint" type="fixed">
        <parent>base_link</parent>
        <child>lidar_link</child>
      </joint>

      <!-- ===== wheels ===== -->
"""

wheels = [("fl", 0.18, 0.21), ("fr", 0.18, -0.21), ("rl", -0.18, 0.21), ("rr", -0.18, -0.21)]
for n, wx, wy in wheels:
    rover += f"""
      <link name="wheel_{n}">
        <pose>{wx} {wy} 0.11 -1.5707 0 0</pose>
        <inertial>
          <mass>0.5</mass>
          <inertia><ixx>0.00178</ixx><iyy>0.00178</iyy><izz>0.003</izz><ixy>0</ixy><ixz>0</ixz><iyz>0</iyz></inertia>
        </inertial>
        <collision name="col">
          <geometry><cylinder><radius>0.11</radius><length>0.09</length></cylinder></geometry>
          <surface><friction><ode><mu>0.9</mu><mu2>0.9</mu2></ode></friction></surface>
        </collision>
        <visual name="tyre">
          <geometry><cylinder><radius>0.11</radius><length>0.09</length></cylinder></geometry>
          <material><ambient>0.03 0.03 0.03 1</ambient><diffuse>0.06 0.06 0.06 1</diffuse></material>
        </visual>
        <visual name="rim">
          <pose>0 0 {0.046 if wy > 0 else -0.046} 0 0 0</pose>
          <geometry><cylinder><radius>0.06</radius><length>0.005</length></cylinder></geometry>
          <material><ambient>0.15 0.15 0.15 1</ambient><diffuse>0.25 0.25 0.25 1</diffuse></material>
        </visual>
      </link>
      <joint name="wheel_{n}_joint" type="revolute">
        <parent>base_link</parent>
        <child>wheel_{n}</child>
        <axis><xyz>0 0 1</xyz><limit><lower>-1e16</lower><upper>1e16</upper></limit></axis>
      </joint>
"""

rover += """
      <!-- ===== drive + odometry ===== -->
      <plugin filename="gz-sim-diff-drive-system" name="gz::sim::systems::DiffDrive">
        <left_joint>wheel_fl_joint</left_joint>
        <left_joint>wheel_rl_joint</left_joint>
        <right_joint>wheel_fr_joint</right_joint>
        <right_joint>wheel_rr_joint</right_joint>
        <wheel_separation>0.50</wheel_separation>
        <wheel_radius>0.11</wheel_radius>
        <max_linear_acceleration>2.0</max_linear_acceleration>
        <topic>cmd_vel</topic>
        <odom_topic>odom</odom_topic>
        <frame_id>odom</frame_id>
        <child_frame_id>base_link</child_frame_id>
        <odom_publisher_frequency>30</odom_publisher_frequency>
      </plugin>
      <plugin filename="gz-sim-joint-state-publisher-system" name="gz::sim::systems::JointStatePublisher"/>
    </model>
"""

# ---------------------------------------------------------------- world
world = f"""<?xml version="1.0" ?>
<sdf version="1.9">
  <world name="rescue_warehouse">

    <physics name="1ms" type="ignored">
      <max_step_size>0.001</max_step_size>
      <real_time_factor>1.0</real_time_factor>
    </physics>

    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
    <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">
      <render_engine>ogre2</render_engine>
    </plugin>

    <scene>
      <ambient>0.35 0.35 0.37 1</ambient>
      <background>0.15 0.15 0.17 1</background>
      <shadows>true</shadows>
    </scene>

    <light type="directional" name="fill_light">
      <pose>0 0 10 0 0 0</pose>
      <diffuse>0.35 0.35 0.35 1</diffuse>
      <specular>0.1 0.1 0.1 1</specular>
      <direction>-0.4 0.2 -1</direction>
      <cast_shadows>true</cast_shadows>
    </light>
{lights}

    <!-- concrete floor -->
    <model name="ground_plane">
      <static>true</static>
      <link name="link">
        <collision name="col">
          <geometry><plane><normal>0 0 1</normal><size>40 40</size></plane></geometry>
        </collision>
        <visual name="vis">
          <geometry><plane><normal>0 0 1</normal><size>40 40</size></plane></geometry>
          <material>
            <ambient>0.42 0.42 0.42 1</ambient>
            <diffuse>0.52 0.52 0.50 1</diffuse>
            <specular>0.25 0.25 0.25 1</specular>
          </material>
        </visual>
      </link>
    </model>

    {shell}
    {props}
    {rover}
  </world>
</sdf>
"""

out.write_text(world)
print(f"Wrote {out}")
PY

echo "---- validating SDF ----"
gz sdf -k worlds/rescue_warehouse.sdf

cat <<'EOF'

================ HOW TO RUN ================
Terminal 1 (simulator):
  cd ~/rescueai_robotics_ws/src/rescueai_sim
  gz sim -r worlds/rescue_warehouse.sdf

Terminal 2 (ROS 2 <-> Gazebo bridge):
  ros2 run ros_gz_bridge parameter_bridge \
    /scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan \
    /scan/points@sensor_msgs/msg/PointCloud2[gz.msgs.PointCloudPacked \
    /odom@nav_msgs/msg/Odometry[gz.msgs.Odometry \
    /cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist \
    /clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock

Terminal 3 (drive the robot):
  ros2 run teleop_twist_keyboard teleop_twist_keyboard

Gazebo GUI: add "Visualize Lidar" plugin (top-right menu) to see the blue rays.
============================================
