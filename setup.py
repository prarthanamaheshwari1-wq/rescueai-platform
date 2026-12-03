from setuptools import setup
pkg="rescueai_sim"
setup(name=pkg,version="0.0.0",packages=[pkg],data_files=[("share/ament_index/resource_index/packages",["resource/"+pkg]),("share/"+pkg,["package.xml"]),("share/"+pkg+"/launch",["launch/rescue_sim.launch.py"]),("share/"+pkg+"/worlds",["worlds/disaster_world.sdf","worlds/rescue_warehouse.sdf"]),("share/"+pkg+"/urdf",["urdf/rescue_bot.urdf"])],install_requires=["setuptools"],zip_safe=True,maintainer="prarthana",maintainer_email="prarthana@todo.todo",description="RescueAI sim",license="Apache-2.0",entry_points={"console_scripts":[]})
