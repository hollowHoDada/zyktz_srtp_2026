source install/setup.bash
sudo modprobe option
sudo sh -c 'echo "2c7c 0900" > /sys/bus/usb-serial/drivers/option1/new_id'
sudo echo 2c7c 0900 > /sys/bus/usb-serial/drivers/generic/new_id
ros2 launch gps start_all_node.launch.py