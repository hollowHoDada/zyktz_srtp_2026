import launch
import launch_ros

def generate_launch_description():
    whole_node=launch_ros.actions.Node(
        package='gnss_ins_driver',
        executable='gnss_ins_driver',
        output='log',
    )
    launch_description=launch.LaunchDescription([
        whole_node
        ])
    return launch_description