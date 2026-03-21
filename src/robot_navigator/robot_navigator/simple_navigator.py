#!/usr/bin/env python3
import rclpy
import socket       
import threading    # 导入多线程
import struct   
from rclpy.node import Node
from geometry_msgs.msg import Twist, Point, Vector3     
from nav_msgs.msg import Odometry   
from tf_transformations import euler_from_quaternion
import math
import time 

class UdpNavigator(Node):
    def __init__(self):
        super().__init__('simple_navigator')
        #定义节点的名字为simple_navigator

        # UDP配置
        self.udp_target_ip = '192.168.2.174'  # 上位机IP
        self.udp_target_port = 1236           # 上位机接收端口
        
        # 初始化UDP
        self.udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)  # 创建UDP套接字
        self.udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)   # 设置套接字选项
        self.udp_socket.bind(('0.0.0.0', 1235))  # 绑定UDP端口
        
        # 初始化UDP接收线程
        self.udp_thread = threading.Thread(target=self.udp_listener)    # 创建UDP接收线程
        self.udp_thread.daemon = True   # 设置为守护线程
        self.udp_thread.start()         # 启动UDP接收线程

        # 控制参数
        self.kp_linear = 0.3    #设置线速度的P为0.3
        self.kp_angular = 0.3   #设置角速度的P为0.3
        self.max_linear_speed = 0.2  #设置最大线速度为0.2
        self.max_angular_speed = 0.3    #设置最大角速度为0.3
        self.target_tolerance = 0.07    #设置目标位置误差阈值为0.07
        self.angle_tolerance = 0.1   #设置角度误差阈值为0.1
        self.data=[]    #存储接收到的数据
        self.mission_cnt = 0
        # 新增功能状态（0:待机 1:急停 2:移动）
        self.operation_mode = 0  # 默认待机模式
        self.lock = threading.Lock()    # 线程锁
        self.current_pose = [0.0, 0.0, 0.0]  # 当前位置和姿态为0.0
        self.current_velocity = [0.0, 0.0]   # 当前速度为0.0
        # 保留原有订阅发布配置
        self.odom_sub = self.create_subscription(Odometry, '/Odometry', self.odom_callback, 10)
        #创建订阅者，订阅/Odometry话题，回调函数为odom_callback，订阅频率为10
        self.uwb_sub = self.create_subscription(Odometry, '/uwb_odometry', self.uwb_callback, 10)
        #创建订阅者，订阅/uwb_odometry话题，回调函数为uwb_callback，订阅频率为10

        self.cmd_vel_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        #创建发布者，发布/cmd_vel话题，消息类型为Twist，发布频率为10
        self.target_position = Point(x=0.0, y=0.0, z=0.0)
        # 设置目标位置和速度为0.0
        self.target_velocity = Vector3()
        #初始化目标速度
        self.timer = self.create_timer(0.1, self.navigation_loop)
        #创建定时器，时间间隔为0.1秒，回调函数为navigation_loop

    def status_sender(self,func,cnt):
        # 发送状态信息到上位机
        # 组装数据包头为\xFF\xFA
        header = b'\xFF\xFA'
        func_code = struct.pack('>BB', func,cnt)  # 状态功能码
        
        # 获取当前状态
        with self.lock:
            x = int(self.current_pose[0] * 10)    # 精度0.1m
            y = int(self.current_pose[1] * 10)
            yaw = int(math.degrees(self.current_pose[2]))  # 角度转整数
            vx = int(self.current_velocity[0] * 10) #精度为0.1m/s
            vy = int(self.current_velocity[1] * 10)
            mode = self.operation_mode  # 获取当前状态
        
        # 打包数据（大端序）
        payload = struct.pack('>hhhhhB',
                            x, y, yaw,
                            vx, vy,
                            mode)
        
        # 发送完整数据包
        full_packet = header + func_code + payload
        self.udp_socket.sendto(full_packet, 
                                (self.udp_target_ip, self.udp_target_port))


    def udp_listener(self): #在UDP接收线程中，监听UDP数据
        self.get_logger().info("UDP监听已启动 (端口:1235)")
        #在终端中发送"UDP监听已启动 (端口:1235)"，便于调试和观察

        while rclpy.ok():
            try:
                self.data, addr = self.udp_socket.recvfrom(1024)
                #初始化接收到的数据和地址
                #self.get_logger().info(f"11: ({self.data}")
                if len(self.data) >= 12 and self.data[0:2] == b'\xFF\xFA': 
                    # 判断数据包头是否正确
                    self.parse_udp_packet(self.data[2:])
                    #回调函数，解析UDP数据包
                #self.get_logger().info(f"{self.data}")    
            except Exception as e:
                self.get_logger().error(f"UDP错误: {str(e)}")   # 记录错误信息

    def parse_udp_packet(self, data):
        """解析UDP数据包"""
        
        try:
            # 解析功能码（2字节）
            func_code = struct.unpack('<h', data[0:2])[0]   #解析功能码
            cnt_code = struct.unpack('<h', data[2:4])[0]    #解析计数码
            # 处理功能码
            with self.lock:
                if func_code == 0:   # 待机模式
                    self.operation_mode = 0
                    self.get_logger().warning("进入待机模式")
                elif func_code == 1: # 急停模式
                    self.operation_mode = 1
                    self.stop_robot()
                    self.get_logger().error("紧急停止触发!")
                elif func_code == 2: # 运动模式，移动目标
                    self.operation_mode = 2
                    # 保留原有数据解析逻辑
                    pos_x = struct.unpack('<h', data[4:6])[0] * 0.1 #目标的x位置，精度0.1m 
                    pos_y = struct.unpack('<h', data[6:8])[0] * 0.1   
                    pos_z = struct.unpack('<h', data[8:10])[0] * 0.1  
                    vel_x = struct.unpack('<h', data[10:12])[0] * 0.1   #目标的x速度，精度0.1m/s
                    vel_y = struct.unpack('<h', data[12:14])[0] * 0.1
                    vel_z = struct.unpack('<h', data[14:16])[0] * 0.1
                    
                    self.target_position = Point(x=pos_x, y=pos_y, z=pos_z)
                    self.target_velocity = Vector3(x=vel_x, y=vel_y, z=vel_z)
                    self.get_logger().info(f"新目标: ({pos_x:.1f}, {pos_y:.1f}, {pos_z:.1f}) 速度({vel_x:.1f}, {vel_y:.1f}, {vel_z:.1f})")
                elif func_code == 3:    #静止模式，静止目标
                    self.operation_mode = 3
                    self.mission_cnt = cnt_code
                    # 保留原有数据解析逻辑
                    pos_x = struct.unpack('<h', data[4:6])[0] * 0.1   
                    pos_y = struct.unpack('<h', data[6:8])[0] * 0.1   
                    pos_z = struct.unpack('<h', data[8:10])[0] * 0.1  
                    vel_x = struct.unpack('<h', data[10:12])[0] * 0.1
                    vel_y = struct.unpack('<h', data[12:14])[0] * 0.1
                    vel_z = struct.unpack('<h', data[14:16])[0] * 0.1
                    
                    self.target_position = Point(x=pos_x, y=pos_y, z=pos_z)
                    self.target_velocity = Vector3(x=vel_x, y=vel_y, z=vel_z)
                    self.get_logger().info(f"目标点:{cnt_code} ({pos_x:.1f}, {pos_y:.1f})")
                else:
                    self.get_logger().error(f"未知功能码: 0x{func_code:04X}")
                    #报错，便于分析

        except Exception as e:
            self.get_logger().error(f"数据解析错误: {str(e)}")

    def navigation_loop(self):  #在定时器回调函数中每隔0.1s执行一次
        """导航控制主循环（添加模式判断）"""
        if self.current_pose is None:
            return

        # 获取当前模式
        with self.lock:
            current_mode = self.operation_mode
            target = self.target_position
        
        # 模式处理
        if current_mode == 0:  # 待机模式
            self.status_sender(0,0)
        elif current_mode == 1:  # 急停模式
            self.stop_robot()
            self.status_sender(1,0)
        elif current_mode == 2:  # 运动模式
            x_current, y_current, theta_current = self.current_pose
            #获取当前的xy位置和角度值
            dx = -target.x + x_current
            dy = target.y - y_current
            #计算x，y方向上距离误差
            distance_error = math.hypot(dx, dy)
            
            if distance_error <= self.target_tolerance:
                self.stop_robot()
                self.operation_mode = 0
                self.status_sender(9,self.mission_cnt)
                self.get_logger().info(f"到达")
            else:
                target_angle = math.atan2(dx, dy)
                #计算目标角度
                angle_error = self.normalize_angle(target_angle - theta_current)
                #计算角度误差
                cmd_vel = Twist()
                #初始化速度控制量
                
                if abs(angle_error) > self.angle_tolerance:
                    #如果角度误差大于角度阈值，则执行角速度控制
                    angular_speed = self.kp_angular * angle_error
                    #计算角速度
                    cmd_vel.angular.z = max(min(angular_speed, self.max_angular_speed), -self.max_angular_speed)
                    #限制角速度
                else:
                    linear_speed = self.kp_linear * distance_error
                    cmd_vel.linear.x = min(linear_speed, self.max_linear_speed)
                    cmd_vel.angular.z = self.kp_angular * angle_error * 0.5
                #self.get_logger().info(f"新目标: ({cmd_vel})")
                self.cmd_vel_pub.publish(cmd_vel)
                #发布预期运动状态
                self.status_sender(current_mode,self.mission_cnt)
        elif current_mode == 3:
            x_current, y_current, theta_current = self.current_pose
            dx = -target.x + x_current
            dy = target.y - y_current
            distance_error = math.hypot(dx, dy)
            #计算距离误差
            
            if distance_error <= self.target_tolerance:
                self.stop_robot()
                self.status_sender(9,self.mission_cnt)
                self.get_logger().info(f"到达路径点{self.mission_cnt}")
            else:
                target_angle = math.atan2(dx, dy)
                angle_error = self.normalize_angle(target_angle - theta_current)
                cmd_vel = Twist()
                
                if abs(angle_error) > self.angle_tolerance:
                    angular_speed = self.kp_angular * angle_error
                    cmd_vel.angular.z = max(min(angular_speed, self.max_angular_speed), -self.max_angular_speed)
                else:
                    linear_speed = self.kp_linear * distance_error
                    cmd_vel.linear.x = min(linear_speed, self.max_linear_speed)
                    cmd_vel.angular.z = self.kp_angular * angle_error * 0.5
                #self.get_logger().info(f"新目标: ({cmd_vel})")
                self.cmd_vel_pub.publish(cmd_vel)
                self.status_sender(current_mode,self.mission_cnt)
    def odom_callback(self, msg):   #在odom话题的回调函数中，每隔0.1s，处理odometry消息
        position = msg.pose.pose.position
        orientation = msg.pose.pose.orientation
        
        # 解算欧拉角（yaw为绕Z轴旋转角度）
        _, _, yaw = euler_from_quaternion([
            orientation.x,
            orientation.y,
            orientation.z,
            orientation.w
        ])
        self.current_pose[2] = yaw

    def uwb_callback(self, msg):    #在uwb话题的回调函数中，每隔0.1s，处理uwb消息
        position = msg.pose.pose.position
        self.current_pose[0] = position.x
        self.current_pose[1] = position.y
        #获取当前位置


    def stop_robot(self):
        cmd_vel = Twist()
        self.cmd_vel_pub.publish(cmd_vel)

    def normalize_angle(self, angle):
        return (angle + math.pi) % (2 * math.pi) - math.pi  #将角度规范到[-π,π]之间

def main(args=None):
    rclpy.init(args=args)
    navigator = UdpNavigator()
    try:
        rclpy.spin(navigator)
    except KeyboardInterrupt:
        navigator.get_logger().info("导航被用户中断")
    finally:
        navigator.stop_robot()
        navigator.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()