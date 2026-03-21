import launch
import launch_ros
from launch import LaunchDescription
from launch_ros.actions import Node

def generate_launch_description():
    return LaunchDescription([
        Node(
            package='gnss_ins_driver',
            executable='gnss_ins_driver',
            name='gnss_ins_driver',
            output='screen',
            parameters=[{
                'port': '/dev/ttyUSB0',  # 根据实际串口修改
                'baudrate': 115200,
                'output_rate': 0.01
            }]
        )
    ]) 