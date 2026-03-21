#include "bridge.h"

using namespace Poco::Net;
using std::placeholders::_1;

// Bridge类的构造函数，初始化端口和节点
Bridge::Bridge(const int port) : Node("bridge_node"), port(port),rate(20) {
  // 创建Socket地址
  SocketAddress sa(IPAddress(), port);

  // 初始化UDP服务器套接字
  server = std::make_unique<DatagramSocket>(sa,false,false,false);

  // 创建订阅/Odometry话题的订阅者
  odometry_sub = this->create_subscription<nav_msgs::msg::Odometry>(
    "/Odometry", 10, std::bind(&Bridge::odometry_callback, this,_1));

  // 声明一个名为/rate的参数，默认值为30
  this->declare_parameter<int>("/rate", 30);
}

// 接收数据包并根据接收到的命令控制数据传输的开关
void Bridge::receive(SocketAddress &sender) {
  char buffer[2];
  this->get_parameter("/rate", rate);
  rclcpp::Rate spin_rate(rate);

  while (rclcpp::ok()) {

    spin_rate.sleep();
    try {
      server->receiveFrom(buffer, sizeof(buffer) - 1, sender);
    } catch (Poco::Exception &exc) {
      std::cerr << "UDP Server - cannot receive. " << exc.displayText()
                << std::endl;
    }

    if (buffer[0] == '0'&& transmit == true) {
      transmit = false;
      std::cout << "off" << std::endl;
    } else if (buffer[0] == '1' && transmit == false) {
      transmit = true;
      std::cout << "on" << std::endl;
    }
  }
}

// 主循环，处理数据发送和ROS2的事件
void Bridge::spin() {
  SocketAddress sender;
  std::thread receive_thread(&Bridge::receive, this, std::ref(sender));
  this->get_parameter("/rate", rate);
  rclcpp::Rate spin_rate(rate);
  std::stringstream ss;
  std::string s;
  rclcpp::Node::SharedPtr node_(shared_from_this());
  /*Don't do "rclcpp::Node::SharedPtr node_(this)" since node_ will be a new sharedptr pointing to the object and will free 'this' as soon as it is deconstructed, deleting the object*/
  while (rclcpp::ok()) {

    if (transmit) {
      try {
        datalock.lock();
        odom_data data={x,y,z};
        datalock.unlock();
        char cstr[sizeof(odom_data)+8]={0};
        memcpy(cstr+8, &data, sizeof(odom_data));
        cstr[0]=(uint8_t)0xFF;
        cstr[1]=(uint8_t)0xFA;
        cstr[2]=(uint8_t)0x01;
        // std::cout << cstr << std::endl;
        server->sendTo(&cstr, sizeof(cstr), sender);

      } catch (Poco::Exception &exc) {
        std::cerr << "UDP Server - cannot send " << exc.displayText()
                  << std::endl;
      }
    }
    spin_some(node_);
    spin_rate.sleep();
  }
  
  receive_thread.detach();
}

// 处理Odometry消息的回调函数，更新机器人的位置数据
void Bridge::odometry_callback(const nav_msgs::msg::Odometry::SharedPtr msg) {
  datalock.lock();
  x = msg->pose.pose.position.x;
  y = msg->pose.pose.position.y;
//  z = msg->pose.pose.position.z;
  tf2::Quaternion q{msg->pose.pose.orientation.x, msg->pose.pose.orientation.y,
                    msg->pose.pose.orientation.z, msg->pose.pose.orientation.w};
  tf2::Matrix3x3 m{q};
  double temp;
  m.getRPY(temp, temp, z);
  datalock.unlock();
  // ROS_INFO("listening odometry: (%f, %f, %f)", x, y, theta);
}

// 程序的主函数，初始化ROS2并创建和运行Bridge对象
int main(int argc, char **argv) {

  rclcpp::init(argc, argv);
  auto my_server = std::make_shared<Bridge>(1234);
  my_server -> spin();

  return 0;
}