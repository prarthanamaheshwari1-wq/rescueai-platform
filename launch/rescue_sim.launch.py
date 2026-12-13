import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    declare_auto_patrol = DeclareLaunchArgument(
        'auto_patrol',
        default_value='false',
        description='Launch auto_patrol node publishing to /cmd_vel_raw',
    )
    declare_teleop = DeclareLaunchArgument(
        'teleop',
        default_value='true',
        description='Launch keyboard_control node listening to /keyboard/keypress -> /cmd_vel_raw',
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
            '-name',
            'rescueai_rover',
            '-file',
            urdf_path,
            '-x',
            '0.0',
            '-y',
            '0.0',
            '-z',
            '0.1',
        ],
    )

    bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        output='screen',
        arguments=[
            '/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist',
            '/odom@nav_msgs/msg/Odometry@gz.msgs.Odometry',
            '/tf@tf2_msgs/msg/TFMessage@gz.msgs.Pose_V',
            '/world/earthquake_rescue_zone/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
            '/scan@sensor_msgs/msg/LaserScan@gz.msgs.LaserScan',
            '/scan/points@sensor_msgs/msg/PointCloud2@gz.msgs.PointCloudPacked',
            '/camera/image_raw@sensor_msgs/msg/Image@gz.msgs.Image',
            '/imu/data@sensor_msgs/msg/Imu@gz.msgs.IMU',
            '/world/earthquake_rescue_zone/model/rescueai_rover/'
            'joint_state@sensor_msgs/msg/JointState[gz.msgs.Model',
            '/keyboard/keypress@std_msgs/msg/Int32@gz.msgs.Int32',
        ],
        remappings=[
            ('/world/earthquake_rescue_zone/clock', '/clock'),
            ('/world/earthquake_rescue_zone/model/rescueai_rover/joint_state', '/joint_states'),
        ],
    )

    keyboard_control_node = Node(
        package='rescueai_sim',
        executable='keyboard_control',
        output='screen',
        parameters=[{'use_sim_time': True}],
        remappings=[
            ('/cmd_vel_raw', '/cmd_vel_manual'),
        ],
        condition=IfCondition(LaunchConfiguration('teleop')),
    )

    nav_cmd_mux_node = Node(
        package='rescueai_sim',
        executable='nav_cmd_mux',
        name='nav_cmd_mux',
        output='screen',
        parameters=[{'use_sim_time': True, 'nav2_active': True}],
        condition=UnlessCondition(LaunchConfiguration('auto_patrol')),
    )

    safe_stop_node = Node(
        package='rescueai_sim',
        executable='safe_stop',
        output='screen',
        parameters=[{'use_sim_time': True}],
    )

    auto_patrol_node = Node(
        package='rescueai_sim',
        executable='auto_patrol',
        output='screen',
        parameters=[{'use_sim_time': True}],
        condition=IfCondition(LaunchConfiguration('auto_patrol')),
    )

    return LaunchDescription(
        [
            declare_auto_patrol,
            declare_teleop,
            gz_sim,
            robot_state_publisher,
            spawn_robot,
            bridge,
            keyboard_control_node,
            nav_cmd_mux_node,
            safe_stop_node,
            auto_patrol_node,
        ]
    )
