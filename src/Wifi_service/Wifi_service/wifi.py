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

def main():
    """Main function - continuous channel data collection in infinite loop"""
    print("="*60)
    print("Continuous Channel Data Collection System")
    print("Coordinates fixed as: X=0, Y=0, Z=0")
    print("="*60)
    
    # Initialize collector
    collector = NRDataCollector()
    
    # Connect to modem
    if not collector.connect():
        print("Failed to connect to modem. Program exiting.")
        return
    
    # Fixed coordinates
    location_info = {
        'x': '0',
        'y': '0', 
        'z': '0',
        'description': 'Fixed coordinate point (0, 0, 0)'
    }
    
    print(f"\nStarting continuous channel data collection, coordinates: {location_info['description']}")
    print("Press Ctrl+C to stop program")
    print("-"*60)
    
    data_counter = 0  # Data collection counter
    
    try:
        # Start infinite loop
        while True:
            data_counter += 1
            print(f"\n[Data Collection #{data_counter}]")
            print("-"*40)
            
            # Collect channel data
            data_point = collector.collect_channel_data()
            
            if data_point:
                # Display timestamp
                print(f"Time: {data_point['timestamp']}")
                
                # Display serving cell information
                serving_cell = data_point.get('serving_cell')
                if serving_cell:
                    print("Serving Cell Information:")
                    print(f"  state: {serving_cell.get('state', 'N/A')}")
                    print(f"  Network Type: {serving_cell.get('Network Type', 'N/A')}")
                    print(f"  duplex_mode: {serving_cell.get('duplex_mode', 'N/A')}")
                    print(f"  MCC: {serving_cell.get('MCC', 'N/A')}")
                    print(f"  MNC: {serving_cell.get('MNC', 'N/A')}")
                    print(f"  cellID: {serving_cell.get('cellID', 'N/A')}")
                    print(f"  PCID: {serving_cell.get('PCID', 'N/A')}")
                    print(f"  TAC: {serving_cell.get('TAC', 'N/A')}")
                    print(f"  ARFCN: {serving_cell.get('ARFCN', 'N/A')}")
                    print(f"  band: {serving_cell.get('band', 'N/A')}")
                    print(f"  NR_DL_bandwidth: {serving_cell.get('NR_DL_bandwidth', 'N/A')}")
                    print(f"  RSRP: {serving_cell.get('RSRP', 'N/A')} dBm")
                    print(f"  RSRQ: {serving_cell.get('RSRQ', 'N/A')} dB")
                    print(f"  SINR: {serving_cell.get('SINR', 'N/A')} dB")
                    print(f"  TX_power: {serving_cell.get('TX_power', 'N/A')} dBm")
                    print(f"  srxlev: {serving_cell.get('srxlev', 'N/A')}")
                    print(f"  SCS: {serving_cell.get('SCS', 'N/A')}")
                else:
                    print("Serving Cell Information: No valid data")
                
                # Display signal quality
                signal_info = data_point.get('signal_quality', {})
                if signal_info:
                    print("Signal Quality:")
                    print(f"  RSSI: {signal_info.get('RSSI', 'N/A')}")
                    print(f"  BER: {signal_info.get('BER', 'N/A')}")
                    rssi_est = signal_info.get('RSRP_Estimate')
                    print(f"  RSRP Estimate: {rssi_est if rssi_est is not None else 'N/A'} dBm")
                else:
                    print("Signal Quality: No valid data")
                
                # Display neighbor cells count
                neighbor_count = data_point.get('neighbor_cells_count', 0)
                print(f"Neighbor cells detected: {neighbor_count}")
                
                # Add separator
                print("-"*40)
            else:
                print("Data collection failed!")
                print("-"*40)
            
            # Wait before next collection (adjust interval as needed)
            time.sleep(2)  # 2 second interval
            
    except KeyboardInterrupt:
        print("\n\nProgram interrupted by user")
    finally:
        # Clean up resources
        collector.disconnect()
        print("Program terminated")

if __name__ == "__main__":
    main()