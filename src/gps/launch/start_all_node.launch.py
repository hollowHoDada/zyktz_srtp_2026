import launch
import launch_ros

def generate_launch_description():
    gps_data_node = launch_ros.actions.Node(
        package='gps',
        executable='gps',
        output='log',
    )
    wifi_data_node = launch_ros.actions.Node(
        package='Wifi_service',
        executable='Wifi_service',
        output='log',
    )
    yun_service_node = launch_ros.actions.Node(
        package='yun_service',
        executable='yun_service',
        output='log',
    )

    launch_description = launch.LaunchDescription([
        gps_data_node,
        wifi_data_node,
        yun_service_node
    ])
    return launch_description