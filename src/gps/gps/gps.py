#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通过 MAVLink 串口读 CUAVv5Nano 飞控，提取 GPS 的经纬度及海拔并发布
消息类型使用自定义的 GNSSINS.msg
"""
import rclpy
from rclpy.node import Node
import serial
import time
from gnss_ins_msgs.msg import GNSSINS  # 导入自定义消息
from pymavlink import mavutil
import threading
import queue

class GPSNode(Node):
    def __init__(self):
        super().__init__('gps_node')

        # 参数，可 launch/CLI 覆盖
        self.declare_parameter('port', '/dev/ttyACM0')
        self.declare_parameter('baudrate', 115200)
        port = self.get_parameter('port').value
        baudrate = self.get_parameter('baudrate').value

        # 发布者 - 发布到 "gps_ins" 话题，消息类型为 GNSSINS
        self.gnss_pub = self.create_publisher(GNSSINS, 'gps_ins', 10)
        
        # 线程安全的消息队列
        self.msg_queue = queue.Queue()

        # MAVLink 连接
        try:
            # 直接创建MAVLink串口连接，简化流程
            self.mav = mavutil.mavlink_connection(port, baud=baudrate)
            self.get_logger().info(f'已连接到串口 {port}')
        except Exception as e:
            self.get_logger().error(f'打开串口失败: {e}')
            rclpy.shutdown()
            return

        self.get_logger().info('等待飞控心跳...')
        # 等待飞控心跳，确保连接正常
        self.mav.wait_heartbeat()
        self.get_logger().info('心跳已收到。')

        # 请求数据流 (例如，请求位置相关信息)
        self.mav.mav.request_data_stream_send(
            self.mav.target_system,
            self.mav.target_component,
            mavutil.mavlink.MAV_DATA_STREAM_POSITION, # 请求位置数据流
            4, 1) # 4 Hz

        # 后台线程持续收包
        self.recv_thread = threading.Thread(target=self._receive_loop)
        self.recv_thread.daemon = True  # 设置为守护线程，主线程退出时自动结束
        self.recv_thread.start()

        # 定时器处理线程安全发布（在主线程中发布）
        self.create_timer(0.01, self._publish_from_queue)  # 100Hz检查队列

        self.get_logger().info('GPS节点已初始化完成,开始接收并发布数据。')

    def _receive_loop(self):
        """后台线程接收MAVLink消息"""
        try:
            while rclpy.ok():
                # 等待GPS全局位置消息
                msg = self.mav.recv_match(type='GLOBAL_POSITION_INT',
                                        blocking=True,
                                        timeout=1.0)
                if msg is not None:
                    # 从GLOBAL_POSITION_INT消息中提取数据
                    # 纬度 (度)
                    latitude = msg.lat / 1e7
                    # 经度 (度)
                    longitude = msg.lon / 1e7
                    # 海拔高度 (米)。注意：msg.alt 是椭球高，msg.relative_alt 是相对高度（起飞点为0）
                    # 根据您的需求选择，这里使用椭球高 msg.alt
                    altitude = msg.alt / 1e3  # 单位转换为米
                    # 将数据放入队列供主线程发布
                    self.msg_queue.put((latitude, longitude, altitude))
                    
        except Exception as e:
            self.get_logger().error(f'接收线程发生错误: {e}')

    def _publish_from_queue(self):
        """在主线程中安全发布GPS数据"""
        try:
            while not self.msg_queue.empty():
                lat, lon, alt = self.msg_queue.get_nowait()
                
                # 创建 GNSSINS 消息对象
                gnss_msg = GNSSINS()
                # 赋值经纬度
                gnss_msg.lat = lat
                gnss_msg.lon = lon
                gnss_msg.alt = alt
                
                # 发布消息
                self.gnss_pub.publish(gnss_msg)
                # 使用限流日志，避免输出过于频繁
                self.get_logger().info(f'发布GNSS数据: 纬度={lat:.6f}, 经度={lon:.6f}, 海拔={alt:.2f}m', 
                                      throttle_duration_sec=2)
                
        except queue.Empty:
            # 队列为空是正常情况，无需处理
            pass

    def destroy_node(self):
        """节点销毁时的清理工作"""
        self.get_logger().info('正在关闭GPS节点...')
        super().destroy_node()

def main(args=None):
    rclpy.init(args=args)
    node = GPSNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info('节点被用户中断')
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()