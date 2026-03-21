#include "nav_msgs/msg/odometry.hpp"
#include "rclcpp/rclcpp.hpp"
#include "Poco/Net/DatagramSocket.h"
#include "Poco/Net/SocketAddress.h"
#include <iostream>
#include <memory>
#include <thread>
#include <tf2/LinearMath/Quaternion.h>
#include <tf2/LinearMath/Matrix3x3.h>
class Bridge : public rclcpp::Node {
public:
  Bridge(const int port);
  void spin();

private:
  double x, y, z;
  int port, rate;
  std::mutex datalock;
  std::unique_ptr<Poco::Net::DatagramSocket> server;
  
  rclcpp::Subscription<nav_msgs::msg::Odometry>::SharedPtr odometry_sub;
  rclcpp::TimerBase::SharedPtr timer;
  
  void odometry_callback(const nav_msgs::msg::Odometry::SharedPtr msg);

  void receive(Poco::Net::SocketAddress &sender);
  std::atomic<bool> transmit{false};
};
struct odom_data {
  double x, y, z;
};
