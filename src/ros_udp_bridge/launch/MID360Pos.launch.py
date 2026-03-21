import os
import subprocess
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node
import launch

#bash ~/tracer_ws/src/ugv_sdk/scripts/bringup_can2usb_500k.bash 
def generate_launch_description():
    """
    生成用于启动Livox激光雷达驱动和相关处理节点的启动描述。
    
    该函数创建了一个启动描述，其中包括Livox激光雷达的UDP桥接节点，
    Livox ROS驱动的启动项，以及FAST-LIO映射启动项。这些组件共同工作，
    以实现激光雷达数据的采集和处理。
    
    Returns
        launch.LaunchDescription: 包含所有启动项的启动描述对象。
            # 启动SLAM
    
    
    # 包含FAST-LIO映射的启动项，使用特定的配置文件
    ''''''
                livox_repub_path = get_package_share_directory('livox_repub')
    
    included_launch3 = launch.actions.IncludeLaunchDescription(
        launch.launch_description_sources.PythonLaunchDescriptionSource(
               livox_repub_path  + '/launch/livox_repub_launch.py'))
                   point2scan_path = get_package_share_directory('pointcloud_to_laserscan')
    included_launch4 = launch.actions.IncludeLaunchDescription(
        launch.launch_description_sources.PythonLaunchDescriptionSource(
               point2scan_path  + '/launch/sample_pointcloud_to_laserscan_launch.py'))
    """
    # 创建Livox激光雷达的UDP桥接节点
    livox_driver = Node(
        package='ros_udp_bridge',
        executable='bridge_node',
        name='udp_bridge_node',
        output='screen'
        )
    
    # 启动激光雷达
    livox_path = get_package_share_directory('livox_ros_driver2')
    
    # 包含Livox ROS驱动的启动项，禁用RViz可视化
    included_launch1 = launch.actions.IncludeLaunchDescription(
        launch.launch_description_sources.PythonLaunchDescriptionSource(
               livox_path  + '/launch_ROS2/msg_MID360_launch.py'),
               launch_arguments={'rviz': 'false'}.items(),)

    fastlio_path = get_package_share_directory('fast_lio')
    included_launch2 = launch.actions.IncludeLaunchDescription(
        launch.launch_description_sources.PythonLaunchDescriptionSource(
               fastlio_path  + '/launch/mapping.launch.py'),
               launch_arguments={'config_file': 'mid360.yaml'}.items())

    # 获取tracer_base包的路径
    tracer_base_path = get_package_share_directory('tracer_base')
    
    included_launch3 = launch.actions.IncludeLaunchDescription(
        launch.launch_description_sources.PythonLaunchDescriptionSource(
               tracer_base_path  + '/launch/tracer_mini_base.launch.py'))

    # 获取uwb包的路径
    
    included_launch4 = Node(
            package='uwb_pkg',
            executable='uwb_publisher',
            name='uwb_publisher_node',
            output='screen',
        )

    # 返回包含所有启动项的启动描述
    return LaunchDescription([
        livox_driver,
        included_launch1,
        included_launch2,
        included_launch3,
        included_launch4
    ])
