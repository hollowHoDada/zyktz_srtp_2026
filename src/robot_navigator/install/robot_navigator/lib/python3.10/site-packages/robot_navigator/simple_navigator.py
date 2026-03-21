#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist, Point
from nav_msgs.msg import Odometry
from tf_transformations import euler_from_quaternion
import math

class SimpleNavigator(Node):
    def __init__(self):
        super().__init__('simple_navigator')
        
        # 控制器参数
        self.kp_linear = 0.5
        self.kp_angular = 1.0
        self.max_linear_speed = 0.2
        self.max_angular_speed = 1.0
        self.target_tolerance = 0.1  # 米
        self.angle_tolerance = 0.1   # 弧度

        # 订阅里程计
        self.odom_sub = self.create_subscription(
            Odometry,
            '/odom',
            self.odom_callback,
            10)
        
        # 发布控制指令
        self.cmd_vel_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        
        # 目标点设置（示例坐标）
        self.target_position = Point(x=2.0, y=3.0)  # 修改为你的目标坐标
        self.current_pose = None
        
        # 控制定时器
        self.timer = self.create_timer(0.1, self.navigation_loop)

    def odom_callback(self, msg):
        """处理里程计数据"""
        position = msg.pose.pose.position
        orientation = msg.pose.pose.orientation
        _, _, yaw = euler_from_quaternion([
            orientation.x,
            orientation.y,
            orientation.z,
            orientation.w
        ])
        
        self.current_pose = (position.x, position.y, yaw)

    def navigation_loop(self):
        if self.current_pose is None:
            return

        # 当前位置
        x_current, y_current, theta_current = self.current_pose
        
        # 计算误差
        dx = self.target_position.x - x_current
        dy = self.target_position.y - y_current
        distance_error = math.hypot(dx, dy)
        target_angle = math.atan2(dy, dx)
        angle_error = self.normalize_angle(target_angle - theta_current)

        # 创建控制指令
        cmd_vel = Twist()
        
        if distance_error > self.target_tolerance:
            # 线速度控制
            linear_speed = self.kp_linear * distance_error
            cmd_vel.linear.x = min(linear_speed, self.max_linear_speed)
            
            # 角速度控制
            angular_speed = self.kp_angular * angle_error
            cmd_vel.angular.z = max(min(angular_speed, self.max_angular_speed), -self.max_angular_speed)
        else:
            # 到达目标位置
            cmd_vel.linear.x = 0.0
            cmd_vel.angular.z = 0.0
            self.get_logger().info("Target position reached!")
            self.timer.cancel()

        self.cmd_vel_pub.publish(cmd_vel)

    def normalize_angle(self, angle):
        """将角度规范到[-pi, pi]范围"""
        while angle > math.pi:
            angle -= 2.0 * math.pi
        while angle < -math.pi:
            angle += 2.0 * math.pi
        return angle

def main(args=None):
    rclpy.init(args=args)
    navigator = SimpleNavigator()
    rclpy.spin(navigator)
    navigator.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()