from glob import glob

from setuptools import setup

pkg = 'rescueai_sim'

setup(
    name=pkg,
    version='0.0.0',
    packages=[pkg],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + pkg]),
        ('share/' + pkg, ['package.xml']),
        ('share/' + pkg + '/launch', glob('launch/*.launch.py')),
        ('share/' + pkg + '/config', glob('config/*.yaml')),
        (
            'share/' + pkg + '/worlds',
            [
                'worlds/disaster_world.sdf',
                'worlds/rescue_warehouse.sdf',
            ],
        ),
        ('share/' + pkg + '/urdf', ['urdf/rescue_bot.urdf']),
        ('share/' + pkg + '/meshes', glob('meshes/*')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='prarthana',
    maintainer_email='prarthana@todo.todo',
    description='RescueAI sim',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'safe_stop = rescueai_sim.safe_stop:main',
            'keyboard_control = rescueai_sim.keyboard_control:main',
            'auto_patrol = rescueai_sim.auto_patrol:main',
            'nav_cmd_mux = rescueai_sim.nav_cmd_mux:main',
            'rescue_mission_runner = rescueai_sim.rescue_mission_runner:main',
            'rescue_ai_decision = rescueai_sim.rescue_ai_decision:main',
        ]
    },
)
