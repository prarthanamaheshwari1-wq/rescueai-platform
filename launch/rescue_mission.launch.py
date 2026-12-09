import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def generate_launch_description():
    pkg_share = get_package_share_directory('rescueai_sim')

    simulation_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_share, 'launch', 'rescue_sim.launch.py')
        ),
        launch_arguments={
            'teleop': 'true',
            'auto_patrol': 'false',
        }.items(),
    )

    navigation_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_share, 'launch', 'nav2.launch.py')
        ),
        launch_arguments={
            'use_sim_time': 'true',
        }.items(),
    )

    ai_decision_node = Node(
        package='rescueai_sim',
        executable='rescue_ai_decision',
        name='rescue_ai_decision',
        output='screen',
        parameters=[{'use_sim_time': True}],
    )

    mission_runner_node = Node(
        package='rescueai_sim',
        executable='rescue_mission_runner',
        name='rescue_mission_runner',
        output='screen',
        parameters=[{'use_sim_time': True}],
    )

    return LaunchDescription([
        simulation_launch,
        navigation_launch,
        ai_decision_node,
        mission_runner_node,
    ])
