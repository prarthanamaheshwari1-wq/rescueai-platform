import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    declare_auto_patrol = DeclareLaunchArgument(
        'auto_patrol',
        default_value='false',
        description='Launch auto_patrol node (do not run simultaneously with safe_stop on /cmd_vel)',
    )

    pkg_share = get_package_share_directory('rescueai_sim')
    world_path = os.path.join(pkg_share, 'worlds', 'rescue_warehouse.sdf')
    urdf_path = os.path.join(pkg_share, 'urdf', 'rescue_bot.urdf')

    with open(urdf_path, 'r', encoding='utf-8') as f:
        robot_desc = f.read()

    gz_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(get_package_share_directory('ros_gz_sim'), 'launch', 'gz_sim.launch.py')
        ),
        launch_arguments={'gz_args': f'-r {world_path}'}.items(),
    )

    robot_state_publisher = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        output='screen',
        parameters=[{'robot_description': robot_desc, 'use_sim_time': True}],
    )

    spawn_robot = Node(
        package='ros_gz_sim',
        executable='create',
        output='screen',
        arguments=[
            '-name', 'rescueai_rover',
            '-file', urdf_path,
            '-x', '0.0',
            '-y', '0.0',
            '-z', '0.1',
        ],
    )

    bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        output='screen',
        arguments=[
            '/cmd_vel@geometry_msgs/msg/Twist@gz.msgs.Twist',
            '/odom@nav_msgs/msg/Odometry@gz.msgs.Odometry',
            '/tf@tf2_msgs/msg/TFMessage@gz.msgs.Pose_V',
            '/world/earthquake_rescue_zone/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
            '/scan@sensor_msgs/msg/LaserScan@gz.msgs.LaserScan',
            '/scan/points@sensor_msgs/msg/PointCloud2@gz.msgs.PointCloudPacked',
            '/camera/image_raw@sensor_msgs/msg/Image@gz.msgs.Image',
            '/imu/data@sensor_msgs/msg/Imu@gz.msgs.IMU',
            '/world/earthquake_rescue_zone/model/rescueai_rover/joint_state@sensor_msgs/msg/JointState[gz.msgs.Model',
        ],
        remappings=[
            ('/world/earthquake_rescue_zone/clock', '/clock'),
            ('/world/earthquake_rescue_zone/model/rescueai_rover/joint_state', '/joint_states'),
        ],
    )

    auto_patrol_node = Node(
        package='rescueai_sim',
        executable='auto_patrol',
        output='screen',
        parameters=[{'use_sim_time': True}],
        condition=IfCondition(LaunchConfiguration('auto_patrol')),
    )

    return LaunchDescription([
        declare_auto_patrol,
        gz_sim,
        robot_state_publisher,
        spawn_robot,
        bridge,
        auto_patrol_node,
    ])
