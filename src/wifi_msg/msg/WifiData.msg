float64 latitude          # 纬度
float64 longitude         # 经度
float64 altitude          # 高度(m)
string date               # 时间戳 eg.2026-01-04
string time               # 时间戳 eg.09:04:05
string state              # 字符串类型。UE 状态。
                          #"SEARCH" UE 正在搜索但未找到合适的 3G/4G/5G 小区
                          #"LIMSRV" UE 正在驻留一个小区但未注册到网络
                          #"NOCONN" UE 正在驻留一个小区且已注册到网络，且处于 RRC idle
                          #"CONNECT" UE 正在驻留一个小区且已注册到网络，且处于 RRC Connected
string duplexmode         # 字符串类型。5G NR SA 网络模式。
uint16 mcc                # 16 位无符号整型。移动设备国家代码（PLMN 码的第一部分）。
uint16 mnc                # 16 位无符号整型。移动设备网络代码（PLMN 码的第二部分）。
int64 cellid              # 十六进制格式的小区 ID。28 位（UMTS 和 LTE）或者 36 位（5G NR）。
                          # 范围：0~0xFFFFFFF。
int16 pcid                # 整型。物理小区 ID。
int32 tac                 # 整型。跟踪区编码（请参考 3GPP 23.003 19.4.2.3）。
int32 arfcn               # 整型。被扫描小区的 SA-ARFCN。
int32 band                # 整型。32 位。5G NR/SA 网络模式的频段。
int16 nrdlbandwidth       #整型。下行带宽。
                          #5 5 MHz
                          #10 10 MHz
                          #15 15 MHz
                          #20 20 MHz
                          #25 25 MHz
                          #30 30 MHz
                          #40 40 MHz
                          #50 50 MHz
                          #60 60 MHz
                          #80 80 MHz
                          #90 90 MHz
                        #100 100 MHz
                        #200 200 MHz
                        #400 400 MHz
int16 rsrp                # 整型。
                          # 5G NR 模式：
                          # 5G NR 参考信号接收功率的信号。范围： -156 ~ -31；单位：dBm。该参数
                          # 值越接近-31，信号越强，越接近-156，信号越弱。
                          # LTE 模式：
                          # 表示当前 LTE 参考信号接收功率的信号。范围：-140 ~ -44；单位：dBm。该
                          # 参数值越接近-44，信号越强，越接近-140，信号越弱。
int16 rsrq                # 整型。
                          # 5G NR 模式：
                          # 表示当前 5G NR 参考信号接收质量的信号。范围：-43~20；单位：dB。该参
                          # 数值越接近 20，信号越强，越接近-43，信号越弱。
                          # LTE 模式：
                          # 表示当前 LTE 参考信号接收质量的信号。范围：-19.5 ~ -3；单位：dB。该参
                          # 数值越接近-3，信号越强，越接近-19.5，信号越弱。
int16 sinr                # 整型。
                          # 5G NR 模式：
                          # 5G NR 信噪比。范围：-23~40；单位：dB。
                          # LTE 模式：
                          # LTE 信噪比。范围：-23~40；单位：dB。
int16 txpower             # TX 功率值，为所有上行信道 TX 功率最大值。单位：dBm。
int16 srxlev              # 整型。选择基站的接收电平值（请参考 3GPP 25.304）。单位：dB。
int16 scs                 # 整型。子载波间隔。
                          # 0 15 KHz
                          # 1 30 KHz
                          # 2 60 KHz
                          # 3 120 KHz
                          # 4 240 KHz
int16 rssi                # 整型。接收信号强度指示。单位：dBm。
int16 ber                 # 整型。信道误码率。百分比格式。