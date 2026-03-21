#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通过 MAVLink 串口读飞控 GPS/RTK 信息
"""
import serial
from pymavlink import mavutil

# 1. 连接串口 → 自动生成 MAVLink 2 解析器
#    Windows 把 '/dev/ttyUSB0' 换成 'COM30'
ser = serial.Serial('/dev/ttyACM0', 115200, timeout=0)
mav = mavutil.mavlink_connection('tcpin:localhost:0', source_system=255, source_component=0)
# 让 pymavlink 用已有串口句柄
mav.write = ser.write
mav.recv  = ser.read

print('MAVLink 串口已打开，等待心跳...')

# 2. 等待第一条 HEARTBEAT，确认系统 ID
mav.wait_heartbeat()
print(f'收到心跳：系统ID={mav.target_system}，组件ID={mav.target_component}')

# 3. 循环请求数据流（默认 4 Hz）
mav.mav.request_data_stream_send(
    mav.target_system,
    mav.target_component,
    mavutil.mavlink.MAV_DATA_STREAM_ALL,  # 也可以只开 GPS
    4,   # 频率 Hz
    1    # 打开
)

# 4. 主循环：解析消息
while True:
    msg = mav.recv_match(type=['GPS_RAW_INT', 'GLOBAL_POSITION_INT'], blocking=True)
    if not msg:
        continue
    if msg.get_type() == 'GPS_RAW_INT':
        print('[GPS_RAW_INT] '
              f'time_boot_ms={msg.time_usec//1000}  '
              f'fix={msg.fix_type}  '          # 0=No,3=3D,4=RTK float,5=RTK fixed
              f'lat={msg.lat/1e7:.7f}  lon={msg.lon/1e7:.7f}  '
              f'altMSL={msg.alt/1e3:.2f}m  '
              f'hdop={msg.eph/100:.2f}  vdop={msg.epv/100:.2f}  '
              f'sats={msg.satellites_visible}  '
              f'velc={msg.vel/100:.2f}m/s')
    elif msg.get_type() == 'GLOBAL_POSITION_INT':
        print('[GLOBAL] '
              f'time_boot_ms={msg.time_boot_ms}  '
              f'lat={msg.lat/1e7:.7f}  lon={msg.lon/1e7:.7f}  '
              f'rel_alt={msg.relative_alt/1e3:.2f}m  '
              f'vyaw={msg.hdg/100:.1f}°')