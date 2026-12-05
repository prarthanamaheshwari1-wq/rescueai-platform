import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource


def generate_launch_description():
    pkg_share = get_package_share_directory('rescueai_sim')
    slam_share = get_package_share_directory('slam_toolbox')

    params_file = os.path.join(
        pkg_share,
        'config',
        'slam_params.yaml'
    )

    slam_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                slam_share,
                'launch',
                'online_async_launch.py'
            )
        ),
        launch_arguments={
            'use_sim_time': 'true',
            'slam_params_file': params_file,
        }.items(),
    )

    return LaunchDescription([
        slam_launch,
    ])
