import rclpy
from rclpy.node import Node
from gnss_ins_msgs.msg import GNSSINS
from wifi_msg.msg import WifiData
import threading
import serial
import time
import re
from datetime import datetime



AT_COMMANDS = [
    'ATE0',
    'AT+QCFG="ethernet",0',
    'AT+QICSGP=1,3,"ctnet","","",0',
    'AT+QNETDEVCTL=1,3,1',
    'AT+QNETDEVCTL=2,2,0',
    'AT+QNETDEVCTL=3,2,0',
    'AT+QNETDEVCTL=4,2,0',
    'AT+QNETDEVCTL=5,2,0',
    'AT+QNETDEVCTL=6,2,0',
    'AT+QNETDEVCTL=7,2,0',
    'AT+QNETDEVCTL=8,2,0',
]

class NRDataCollector:
    def __init__(self, port='/dev/ttyUSB2', baudrate=115200, timeout=5):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.ser = None
        self.is_connected = False
    
    def connect(self):
        """Connect to serial port and initialize modem"""
        try:
            self.ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=self.timeout
            )
            if self.ser.is_open:
                print(f"Connected to {self.port} @ {self.baudrate} baud")
                
                # Initialize modem
                for cmd in AT_COMMANDS:
                    self.send_command(cmd, wait_time=1)
                    time.sleep(0.5)
                
                self.is_connected = True
                print("Modem initialization completed")
                return True
            return False
        except Exception as e:
            print(f"Connection error: {e}")
            return False
    
    def disconnect(self):
        """Disconnect serial port"""
        if self.ser and self.ser.is_open:
            self.ser.close()
            self.is_connected = False
            print("Serial connection closed")
    
    def send_command(self, command, wait_time=2):
        """Send AT command and get response"""
        try:
            if not self.ser or not self.ser.is_open:
                print("Serial port not connected")
                return None
            
            self.ser.reset_input_buffer()
            self.ser.write((command + '\r\n').encode())
            
            time.sleep(wait_time)
            
            response = self.ser.read_all().decode()
            return response
        except Exception as e:
            print(f"Command error: {e}")
            return None

    def parse_nr_serving_cell(self, raw_data):
        """Parse NR serving cell data"""
        if not raw_data or '+QENG:' not in raw_data or 'servingcell' not in raw_data:
            return None
        
        try:
            data_part = raw_data.split('+QENG: ')[1].split('\r\n')[0]
            parts = [part.strip('" ') for part in data_part.split(',')]
            
            if len(parts) >= 18 and parts[0] == 'servingcell' and parts[2] == 'NR5G-SA':
                parsed_data = {
                    "state": parts[1],
                    "Network Type": parts[2],
                    "duplex_mode": parts[3],
                    "MCC": parts[4],
                    "MNC": parts[5],
                    "cellID": parts[6],
                    "PCID": parts[7],
                    "TAC": parts[8],
                    "ARFCN": parts[9],
                    "band": parts[10],
                    "NR_DL_bandwidth": parts[11],
                    "RSRP": parts[12],
                    "RSRQ": parts[13],
                    "SINR": parts[14],
                    "TX_power": parts[15],
                    "srxlev": parts[16],
                    "SCS": parts[17]
                }
                return parsed_data
            else:
                return None
                
        except Exception as e:
            return None
    
    def parse_neighbor_cells(self, raw_data):
        """Parse neighbor cells data"""
        neighbor_cells = []
        
        if not raw_data or '+QENG:' not in raw_data:
            return neighbor_cells
        
        try:
            lines = raw_data.split('\n')
            for line in lines:
                if '+QENG:' in line and 'neighbourcell' in line and 'NR' in line:
                    data_part = line.split('+QENG: ')[1].strip()
                    parts = [part.strip('" ') for part in data_part.split(',')]
                    
                    if len(parts) >= 9 and parts[0] == 'neighbourcell' and parts[1] == 'NR':
                        cell_info = {
                            "ARFCN": parts[2],
                            "PCID": parts[3],
                            "RSRP": parts[4],
                            "RSRQ": parts[5],
                            "SINR": parts[6],
                            "SRxLev": parts[7],
                            "SCS": parts[8]
                        }
                        neighbor_cells.append(cell_info)
            
            return neighbor_cells
            
        except Exception as e:
            return neighbor_cells
    
    def get_signal_quality(self):
        """Get signal quality information"""
        response = self.send_command('AT+CSQ', 1)
        parsed_data = {}
        
        if response and '+CSQ:' in response:
            match = re.search(r'\+CSQ:\s*(\d+),(\d+)', response)
            if match:
                rssi = int(match.group(1))
                ber = int(match.group(2))
                
                parsed_data = {
                    'RSSI': rssi,
                    'BER': ber,
                    'RSRP_Estimate': -113 + 2 * rssi if rssi != 99 else None
                }
        
        return parsed_data
    
    def collect_channel_data(self):
        """Collect channel data"""
        try:
            if not self.is_connected:
                print("Serial port not connected. Trying to reconnect...")
                if not self.connect():
                    return None
            
            # Get serving cell information
            serving_cell_response = self.send_command('AT+QENG="servingcell"', 2)
            serving_cell_parsed = self.parse_nr_serving_cell(serving_cell_response)
            
            if not serving_cell_parsed:
                # If failed, try one more time
                serving_cell_response = self.send_command('AT+QENG="servingcell"', 3)
                serving_cell_parsed = self.parse_nr_serving_cell(serving_cell_response)
            
            # Get neighbor cells information
            neighbor_cells_response = self.send_command('AT+QENG="neighbourcell"', 2)
            neighbor_cells_parsed = self.parse_neighbor_cells(neighbor_cells_response)
            
            # Get signal quality
            signal_quality = self.get_signal_quality()
            
            # Build data point
            data_point = {
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'serving_cell': serving_cell_parsed,
                'neighbor_cells_count': len(neighbor_cells_parsed),
                'signal_quality': signal_quality
            }
            
            return data_point
            
        except Exception as e:
            print(f"Data collection failed: {e}")
            return None
class WifiPubNode(Node):
    def __init__(self,node_name):
        super().__init__(node_name)
        self.get_logger().info("WifiServiceNode has been started.")
        self.gnss_data_ ={'x_':0.0,'y_':0.0,'z_':0.0} 
        self.wifi_data_ =WifiData()
        # wifi_data_ 用于存储接收到的 WiFi 数据
        self.wifi_subscriber_= self.create_subscription(
            GNSSINS,'gps_ins',self.gnss_data_callback, 10)


        # 创建订阅者，订阅主题'gnss_ins_data'，消息类型为GNSSINS，队列长度为10
        self.collector_=NRDataCollector()
            # Connect to modem
        if not self.collector_.connect():
            self.get_logger().error("Failed to connect to modem. Program exiting.")
            return
        self.data_counter_ = 0  # Data collection counter
        self.data_point_ = self.collector_.collect_channel_data()
        self.signal_info_ = self.data_point_.get('signal_quality', {})
        self.neughbor_count_ = self.data_point_.get('neighbor_cells_count', 0)


        # 创建 NRDataCollector 实例
        self.get_logger().info("="*60)
        self.get_logger().info("BASE STATION DATA COLLECTION SYSTEM")
        self.get_logger().info("="*60)
        self.wifi_publisher_= self.create_publisher(
            WifiData,'wifi_data', 10)
        # 创建发布者，发布主题'wifi_data'，消息类型为WifiData，队列长度为10
        self.wifi_woker_thread_ = threading.Thread(target=self.wifi_worker)
        # 回调函数为wifi_worker，处理WiFi数据循环
        self.wifi_woker_thread_.start()
        self.serving_cell_ = self.data_point_.get('serving_cell')

    def gnss_data_callback(self,msg):
        try:
            self.gnss_data_['x_']=msg.lon
            self.gnss_data_['y_']=msg.lat
            self.gnss_data_['z_']=msg.alt
            # self.get_logger().info(f"接收到定位信息: {self.gnss_data_}")
        except AttributeError as e:
            self.get_logger().error(f"处理定位信息错误: {e}")

    def wifi_worker(self):
        while rclpy.ok():
            if self.gnss_data_['x_']==0.0 and self.gnss_data_['y_']==0.0 and self.gnss_data_['z_']==0.0:
                time.sleep(1)  # 如果没有数据，等待0.1秒
                self.get_logger().warn("没有gnss定位数据,等待1秒...")
            else:
                """Main function"""
                self.data_counter_ += 1
                self.data_point_ = self.collector_.collect_channel_data()
                if self.data_point_:
                    self.get_logger().info(f"Time: {self.data_point_['timestamp']}")
                    timestamp_str = self.data_point_['timestamp']
                    dt_object = datetime.strptime(timestamp_str, '%Y-%m-%d %H:%M:%S')
                    self.wifi_data_.date = dt_object.date().isoformat()
                    self.wifi_data_.time = dt_object.time().strftime('%H:%M:%S')
                self.serving_cell_ = self.data_point_.get('serving_cell')
                if self.serving_cell_:
                    self.wifi_data_.latitude=self.gnss_data_['y_']
                    self.wifi_data_.longitude=self.gnss_data_['x_']
                    self.wifi_data_.altitude=self.gnss_data_['z_']
                    self.wifi_data_.state = self.serving_cell_.get('state', 'N/A')
                    self.wifi_data_.duplexmode=self.serving_cell_.get('duplex_mode', '')
                    self.wifi_data_.mcc=int(self.serving_cell_.get('MCC', 0))
                    self.wifi_data_.mnc=int(self.serving_cell_.get('MNC', 0))
                    self.wifi_data_.cellid=int(self.serving_cell_.get('cellID', 0),16)
                    self.wifi_data_.pcid=int(self.serving_cell_.get('PCID', 0))
                    self.wifi_data_.tac=int(self.serving_cell_.get('TAC', 0),16)
                    self.wifi_data_.arfcn=int(self.serving_cell_.get('ARFCN', 0))
                    self.wifi_data_.band=int(self.serving_cell_.get('band', 0))
                    self.wifi_data_.nrdlbandwidth=int(self.serving_cell_.get('NR_DL_bandwidth', 0))
                    self.wifi_data_.rsrp=int(self.serving_cell_.get('RSRP', 0))
                    self.wifi_data_.rsrq=int(self.serving_cell_.get('RSRQ', 0))
                    self.wifi_data_.sinr=int(self.serving_cell_.get('SINR', 0))
                    self.wifi_data_.txpower=int(self.serving_cell_.get('TX_power', 0))
                    self.wifi_data_.srxlev=int(self.serving_cell_.get('srxlev', 0))
                    self.wifi_data_.scs=int(self.serving_cell_.get('SCS', 0))
                
                else:
                    self.get_logger().warn("Serving Cell Information: No valid data")
                self.signal_info_ = self.data_point_.get('signal_quality', {})
                if self.signal_info_:
                    self.wifi_data_.rssi=int(self.signal_info_.get('RSSI', 0))
                    self.wifi_data_.ber=int(self.signal_info_.get('BER', 0))
                else:
                    self.get_logger().warn("Signal Quality Information: No valid data")
                self.neughbor_count_ = int(self.data_point_.get('neighbor_cells_count', 0))
            
                self.wifi_publisher_.publish(self.wifi_data_)


def main(args=None):
    rclpy.init(args=args)
    wifi_pub_node = WifiPubNode('wifi_pub_node')
    rclpy.spin(wifi_pub_node)
    rclpy.shutdown()

if __name__ == '__main__':
    main()
    