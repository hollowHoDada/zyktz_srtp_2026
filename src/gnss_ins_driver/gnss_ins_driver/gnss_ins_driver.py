#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
import serial
import threading
import time
from std_msgs.msg import String
from gnss_ins_msgs.msg import GNSSINS

class GNSSINSDriver(Node):
    def __init__(self):
        super().__init__('gnss_ins_driver')     #定义节点名称，命名为gnss_ins_driver
        
        # 参数声明与获取
        self.declare_parameter('port', '/dev/ttyUSB0')  # 串口号为'/dev/ttyUSB0'
        self.declare_parameter('baudrate', 230400)  # 波特率为230400
        port = self.get_parameter('port').value     # 设置串口号
        baudrate = self.get_parameter('baudrate').value     # 设置波特率
        
        self.parsed_data_pub = self.create_publisher(GNSSINS, 'gnss_ins_data', 10)
        # 发布原始数据的发布者接口类型为GNSSINS，名称为'gnss_ins_data'，历史消息的队列长度为10
        
        # 串口初始化
        self.serial_port = port
        self.is_connected = False
        self._init_serial(port, baudrate)   # 初始化串口连接
        
        while not self.is_connected:
            time.sleep(1)      # 等待1秒
            self.get_logger().warn('串口未连接，正在尝试连接串口...')
        if self.is_connected:   # 如果串口连接成功
            # 发送配置指令
            self._send_config_command()  # 发送配置指令
            # 启动数据接收线程
            self.receive_thread = threading.Thread(target=self._receive_data) 
            #回调函数为_receive_data，接收数据循环
            self.receive_thread.daemon = True    # 设置为守护线程
            self.receive_thread.start()          # 启动线程
            self.get_logger().info('GNSS INS Driver 初始化完成')
    
    def _init_serial(self, port, baudrate):
        """初始化串口连接"""
        try:
            self.serial_port = serial.Serial(
                port=port,
                baudrate=baudrate,
                parity=serial.PARITY_NONE,  # 无校验位
                stopbits=serial.STOPBITS_ONE,   # 一位停止位
                bytesize=serial.EIGHTBITS,  # 八位数据位
            )
            self.serial_port.reset_input_buffer()    # 清空输入缓冲区
            self.is_connected = True    # 标记串口已连接
            self.get_logger().info(f'串口连接成功: {port}')  # 串口连接成功的信号
        except Exception as e:
            self.get_logger().error(f'串口连接失败: {e}')   # 串口连接失败的信号
    
    def _send_config_command(self):
        """发送配置命令"""
        config_command = '$HSET,GINS,MSG,A,ON,0.01'  # 配置命令
        try:
            self.serial_port.write(config_command.encode())     # encode()方法将字符串转换为字节序列
            self.get_logger().info(f'配置指令已发送: {config_command.strip()}')    # 发送配置指令成功的信号
        except Exception as e:
            self.get_logger().error(f'发送配置指令失败: {e}')
    
    def _receive_data(self):
        """核心数据接收循环"""
        buffer = b""    # 初始化缓冲区
        while rclpy.ok() and self.is_connected: # 循环条件：ROS2运行且串口已连接
            try:
                # 非阻塞读取可用数据
                if self.serial_port.in_waiting > 0: # 检查是否有数据可读
                    data = self.serial_port.read(self.serial_port.in_waiting)   # 读取所有可用数据
                    buffer += data  # 将读取的数据添加到缓冲区
                    # 处理缓冲区中的完整消息
                    buffer = self._process_buffer(buffer)
                    
            except Exception as e:
                self.get_logger().error(f'数据接收错误: {e}')
                buffer = b""  # 出错时清空缓冲区
    
    def _process_buffer(self, buffer):
        """处理缓冲区 - 增强碎片数据处理能力"""
        if not buffer:
            return b""
        
        try:
            # 转换为字符串进行处理
            data_str = buffer.decode('utf-8', errors='ignore')  # 将缓冲区转换为字符串
            
            
            messages = []   
            current_index = 0   
            
            # 查找所有完整的GINS消息
            while True:
                # 查找消息起始
                gins_start = data_str.find('$GINS', current_index)  # 查找$GINS字符串，其中current_index为当前gins_start的起始位置
                if gins_start == -1:
                    break  # 没有更多GINS消息
                
                # 查找消息结束（基于校验和或下一条消息起始）
                checksum_pos = data_str.find('*', gins_start)   # 查找*字符，其中gins_start为当前gins_start的起始位置
                #checksum_pos表示校验和的位置，即从gins_start开始往后找，直到找到*字符
                next_start = data_str.find('$', gins_start + 1)
                #next_start表示下一条消息的起始位置，即从gins_start开始往后找，直到找到$字符
 
                
                # 关键修复：优先使用校验和作为消息结束标志
                if checksum_pos > gins_start and checksum_pos < (gins_start + 30):
                    # 找到校验和，提取完整消息
                    message = data_str[gins_start:checksum_pos + 2]  # 包含校验和,message是从gins_start到checksum_pos+2的子字符串
                    messages.append(message)    #append()方法将message添加到messages列表中
                    current_index = checksum_pos + 3    # 更新当前索引，从当前位置开始往后找

                elif next_start > gins_start:
                    # 提取到下一条消息开始前的数据
                    message = data_str[gins_start:next_start]
                    messages.append(message)
                    current_index = next_start
                else:
                    # 检查当前消息是否可能完整（基于长度和校验和）
                    potential_message = data_str[gins_start:]
                    if len(potential_message) > 50 and '*' in potential_message:
                        # 包含校验和，视为完整消息
                        messages.append(potential_message)
                        current_index = len(data_str)
                    break
            
            # 处理所有找到的消息
            for msg in messages:
                self._process_gins_message(msg.strip())
            
            # 返回剩余未处理数据
            if current_index < len(data_str):
                remaining_data = data_str[current_index:]
                return remaining_data.encode('utf-8')
            else:
                return b""
                
        except Exception as e:
            self.get_logger().error(f'缓冲区处理错误: {e}')
            return b""  # 出错时清空缓冲区
    
    def _process_gins_message(self, message):
        """处理单条GINS消息"""
        if not message or not message.startswith('$GINS'):
            return
                
        # 解析并发布结构化数据
        parsed_msg = self._parse_gins_data(message)
        if parsed_msg:
            self.parsed_data_pub.publish(parsed_msg)    # 发布结构化数据parsed_msg
    
    def _parse_gins_data(self, data_line):
        """解析GINS数据 - 增强容错能力"""
        try:
            data_line = data_line.strip()    # 去除前后的空格

            
            # 关键修复：处理可能包含的校验和
            if '*' in data_line:
                # 分离校验和部分
                data_part, checksum_part = data_line.split('*', 1)  # 以*分割数据和校验和,1表示分割一次
                # 只使用数据部分进行解析，将数据以“，”分隔开，分配到数组fields中
                fields = data_part.split(',')
            else:
                fields = data_line.split(',')
            
            # 宽松的字段数量检查
            if len(fields) < 20:  # 最低要求字段数（关键导航字段）
                self.get_logger().warning(f'字段数量不足: {len(fields)}')
                return None
            
            msg = GNSSINS()     # 引入GNSSINS消息对象
            
            # 核心字段解析 - 增强错误处理
            try:
                # 使用安全解析函数
                msg.gps_week = self.safe_int_parse(fields[1])
                msg.gps_time = self.safe_float_parse(fields[2])
                msg.latitude = self.safe_float_parse(fields[3])
                msg.longitude = self.safe_float_parse(fields[4])
                msg.altitude = self.safe_float_parse(fields[5])
                msg.ve = self.safe_float_parse(fields[6])
                msg.vn = self.safe_float_parse(fields[7])
                msg.vu = self.safe_float_parse(fields[8])
                msg.pitch = self.safe_float_parse(fields[9])
                msg.roll = self.safe_float_parse(fields[10])
                msg.heading = self.safe_float_parse(fields[11])
                msg.nsv = self.safe_int_parse(fields[12])
                msg.gnss_status = self.safe_int_parse(fields[13])  
                msg.align_status=self.safe_int_parse(fields[14])
                msg.odo_status=self.safe_int_parse(fields[15])     
                msg.gnss_heading_status=self.safe_int_parse(fields[16])
                msg.gnss_vel_status=self.safe_int_parse(fields[17])
                msg.age = self.safe_float_parse(fields[18])
                msg.warning=self.safe_int_parse(fields[19]) 
                self.get_logger().info(f'解析成功: 纬度={msg.latitude}, 经度={msg.longitude}, 海拔={msg.altitude}')
                return msg
                
            except (ValueError, IndexError) as e:
                self.get_logger().warning(f'字段解析错误: {e}')
                return None
                
        except Exception as e:
            self.get_logger().error(f'数据解析异常: {e}')
            return None
    
    def safe_int_parse(self, value_str, default=0):
        """安全整数解析"""
        if not value_str:
            return default
        try:
            return int(value_str)
        except ValueError:
            return default
    
    def safe_float_parse(self, value_str, default=0.0):
        """安全浮点数解析"""
        if not value_str:
            return default
        try:
            return float(value_str)
        except ValueError:
            return default
    
    def safe_hex_parse(self, value_str, default=0):
        """安全十六进制解析"""
        if not value_str:
            return default
        try:
            return int(value_str, 16)
        except ValueError:
            return default
    
    def destroy_node(self):
        """资源清理"""
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
        super().destroy_node()

def main(args=None):
    rclpy.init(args=args)
    node = GNSSINSDriver()  # 创建GNSSINSDriver节点
    try:
        rclpy.spin(node)    #开启节点
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()