from launch import LaunchDescription
from launch_ros.actions import Node

def generate_launch_description():
    return LaunchDescription([
        # EKF融合节点
        Node(
            package='robot_localization',
            executable='ekf_node',
            name='ekf_filter_node',
            output='screen',
            parameters=['ekf_uwb_lidar.yaml']
        ),
        
        # 坐标系广播节点（可选）
        Node(
            package='tf2_ros',
            executable='static_transform_publisher',
            name='uwb_to_odom',
            arguments=['0', '0', '0', '0', '0', '0', 'odom', 'uwb_odometry']
        )
    ])