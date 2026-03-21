import rclpy
from rclpy.node import Node
from wifi_msg.msg import WifiData
import psycopg2
from psycopg2 import extras
import math
import threading
import time
x_pi = 3.14159265358979324 * 3000.0 / 180.0
pi = 3.1415926535897932384626  # π
a = 6378245.0  # 长半轴
ee = 0.00669342162296594323  # 偏心率平方
class yun_service(Node):
    def __init__(self,node_name):
        super().__init__(node_name)
        self.get_logger().info("yun_service has been started.")
        self.wifi_data_ =WifiData()
        self.wifi_subscriber_= self.create_subscription(
            WifiData,'wifi_data',self.wifi_worker, 10)
        self.yun_woker_thread_ = threading.Thread(target=self.yun_work)
        self.yun_woker_thread_.start()
    
    def wifi_worker(self,msg):
        self.wifi_data_ = msg
    def build_insert_sql_and_params(self,lon, lat, alt, date, time, rat, pci, cell_id, tac, band, channel, arfcn,
                                dl_bandwidth, ul_bandwidth, rsrp, rsrq, rssi, sinr, scs, ber, cqi, pmi,
                                dl_mcs, ul_mcs, ul_modulation, neighbour_cells=None):
        """
        动态构建SQL语句和参数列表
        """
        # 基础字段列表 (25个字段)
        base_fields = [
            "geom", "date", "time", "rat", "pci", "cell_id", "tac", "band", "channel", "arfcn",
            "dl_bandwidth", "ul_bandwidth", "rsrp", "rsrq", "rssi", "sinr", "scs", "ber", "cqi", "pmi",
            "dl_mcs", "ul_mcs", "ul_modulation"
        ]

        # 基础参数列表
        base_params = [lon, lat, alt, date, time, rat, pci, cell_id, tac, band, channel, arfcn,
                    dl_bandwidth, ul_bandwidth, rsrp, rsrq, rssi, sinr, scs, ber, cqi, pmi,
                    dl_mcs, ul_mcs, ul_modulation]

        # 邻区字段和参数
        neighbour_fields = []
        neighbour_params = []

        if neighbour_cells:
            for i, neighbour in enumerate(neighbour_cells):
                if i >= 11:  # 最多支持11个邻区
                    break

                neighbour_fields.extend([
                    f"neighbourcell_earfcn_{i + 1}", f"neighbourcell_pci_{i + 1}",
                    f"neighbourcell_rsrp_{i + 1}", f"neighbourcell_rsrq_{i + 1}",
                    f"neighbourcell_sinr_{i + 1}", f"neighbourcell_rat_code_{i + 1}"
                ])

                neighbour_params.extend([
                    neighbour.get('earfcn'), neighbour.get('pci'),
                    neighbour.get('rsrp'), neighbour.get('rsrq'),
                    neighbour.get('sinr'), neighbour.get('rat_code')
                ])

        # 合并所有字段和参数
        all_fields = base_fields + neighbour_fields
        all_params = base_params + neighbour_params

        # 构建VALUES占位符
        geom_placeholder = "ST_GeomFromText('POINTZ(%s %s %s)',4326)"
        base_value_placeholders = ["%s"] * (len(base_params) - 3)  # 减去geom的3个坐标参数
        neighbour_value_placeholders = ["%s"] * len(neighbour_params)

        value_placeholders = [geom_placeholder] + base_value_placeholders + neighbour_value_placeholders

        # 构建完整的SQL语句
        sql = f"""
            INSERT INTO ckm_v1_8_5_5g 
            ({', '.join(all_fields)})
            VALUES ({', '.join(value_placeholders)})
            """
        return sql, all_params

    def db_execute(self,query, params=None):
        """执行SQL查询并返回结果，返回值为字典"""
        result = {"success": False, "rows": [], "error": None}

        try:
            # 连接参数配置
            hostname = "8.136.202.193"
            port = 5432
            dbname = "SRTP2026"
            username = "postgres"
            password = "soSEU2026"

            # 建立数据库连接
            connection = psycopg2.connect(
                host=hostname,
                port=port,
                dbname=dbname,
                user=username,
                password=password,
                client_encoding='utf-8'  # 明确指定客户端编码
            )

            # 创建字典式游标（允许按列名访问结果）
            cursor = connection.cursor(cursor_factory=extras.DictCursor)

            # 执行SQL
            cursor.execute(query, params or ())

            # 处理查询结果（如果是SELECT）
            if cursor.description:
                result["rows"] = cursor.fetchall()

            # 提交事务（非SELECT操作）
            connection.commit()
            result["success"] = True

        except (Exception, psycopg2.Error) as error:
            # 发生错误时回滚
            if 'connection' in locals() and connection:
                connection.rollback()
            result["error"] = f"Database error: {error}"
            self.get_logger().error(f"[ERROR] {error}")

        finally:
            # 确保关闭连接
            if 'cursor' in locals() and cursor:
                cursor.close()
            if 'connection' in locals() and connection:
                connection.close()
                self.get_logger().info("PostgreSQL connection closed")

        return result

    def out_of_china(self,lng, lat):
        return not (lng > 73.66 and lng < 135.05 and lat > 3.86 and lat < 53.55)

    def _transformlat(self,lng, lat):
        ret = -100.0 + 2.0 * lng + 3.0 * lat + 0.2 * lat * lat + \
            0.1 * lng * lat + 0.2 * math.sqrt(math.fabs(lng))
        ret += (20.0 * math.sin(6.0 * lng * pi) + 20.0 *
                math.sin(2.0 * lng * pi)) * 2.0 / 3.0
        ret += (20.0 * math.sin(lat * pi) + 40.0 *
                math.sin(lat / 3.0 * pi)) * 2.0 / 3.0
        ret += (160.0 * math.sin(lat / 12.0 * pi) + 320 *
                math.sin(lat * pi / 30.0)) * 2.0 / 3.0
        return ret

    def _transformlng(self,lng, lat):
        ret = 300.0 + lng + 2.0 * lat + 0.1 * lng * lng + \
            0.1 * lng * lat + 0.1 * math.sqrt(math.fabs(lng))
        ret += (20.0 * math.sin(6.0 * lng * pi) + 20.0 *
                math.sin(2.0 * lng * pi)) * 2.0 / 3.0
        ret += (20.0 * math.sin(lng * pi) + 40.0 *
                math.sin(lng / 3.0 * pi)) * 2.0 / 3.0
        ret += (150.0 * math.sin(lng / 12.0 * pi) + 300.0 *
                math.sin(lng / 30.0 * pi)) * 2.0 / 3.0
        return ret



    def wgs84_to_gcj02(self,lng, lat):
        """
        WGS84转GCJ02(火星坐标系)
        """
        if self.out_of_china(lng, lat):
            return [lng, lat]
        dlat = self._transformlat(lng - 105.0, lat - 35.0)
        dlng = self._transformlng(lng - 105.0, lat - 35.0)
        radlat = lat / 180.0 * pi
        magic = math.sin(radlat)
        magic = 1 - ee * magic * magic
        sqrtmagic = math.sqrt(magic)
        dlat = (dlat * 180.0) / ((a * (1 - ee)) / (magic * sqrtmagic) * pi)
        dlng = (dlng * 180.0) / (a / sqrtmagic * math.cos(radlat) * pi)
        mglat = lat + dlat
        mglng = lng + dlng
        return [mglng, mglat]



    def get_sample_5g_data(self,neighbour_count=0):
        """
        获取5G基站样本数据
        neighbour_count: 邻区数量
        """
        # 坐标信息
        lon_wgs84 = self.wifi_data_.longitude
        lat_wgs84 = self.wifi_data_.latitude
        lon, lat = self.wgs84_to_gcj02(lon_wgs84, lat_wgs84)
        alt = self.wifi_data_.altitude

        # 时间信息
        date = self.wifi_data_.date
        time = self.wifi_data_.time

        # 基站基本信息
        rat = "NR5G-SA"
        pci = self.wifi_data_.pcid
        cell_id = self.wifi_data_.cellid
        tac = self.wifi_data_.tac
        band = self.wifi_data_.band
        channel = 627264
        arfcn = self.wifi_data_.arfcn
        dl_bandwidth = 100
        ul_bandwidth = 100

        # 信号质量信息
        rsrp = self.wifi_data_.rsrp
        rsrq = self.wifi_data_.rsrq
        rssi = self.wifi_data_.rssi
        sinr = self.wifi_data_.sinr
        scs = self.wifi_data_.scs
        ber = self.wifi_data_.ber
        cqi = 21
        pmi = 22
        dl_mcs = 21
        ul_mcs = 22
        ul_modulation = "QAM256"

        # 邻区信息
        neighbour_cells = []

        if neighbour_count > 0:
            self.get_logger().info(f"检测到邻区数量: {neighbour_count}")
            for i in range(neighbour_count):
                neighbour = {
                    'earfcn': 630000 + i * 100,
                    'pci': 100 + i,
                    'rsrp': -95 - i,
                    'rsrq': -10 - i,
                    'sinr': 3 + i,
                    'rat_code': 1
                }
                neighbour_cells.append(neighbour)
        else:
            self.get_logger().info("检测到邻区数量: 0 detected")

        # 动态构建SQL和参数
        sql, params = self.build_insert_sql_and_params(
            lon, lat, alt, date, time, rat, pci, cell_id, tac, band, channel, arfcn,
            dl_bandwidth, ul_bandwidth, rsrp, rsrq, rssi, sinr, scs, ber, cqi, pmi,
            dl_mcs, ul_mcs, ul_modulation, neighbour_cells
        )

        return sql, params


    def yun_work(self):
        while rclpy.ok():
            # if self.wifi_data_:
            self.get_logger().info("5G基站数据上传工具 - 动态SQL生成")
            self.get_logger().info("=" * 50)
            # 程序员可以在这里修改邻区数量
            neighbour_count = 0  # 可以改为 0, 1, 3, 5 等

            # 获取样本数据和SQL语句
            sql, data_params = self.get_sample_5g_data(neighbour_count)

            # 显示要上传的数据
            self.get_logger().info("\n要上传的5G基站数据：")
            self.get_logger().info(f"坐标 (GCJ02): {data_params[0]:.6f}, {data_params[1]:.6f}, {data_params[2]}")
            self.get_logger().info(f"时间: {data_params[3]} {data_params[4]}")
            self.get_logger().info(f"RAT: {data_params[5]}")
            self.get_logger().info(f"PCI: {data_params[6]}, Cell ID: {data_params[7]}, TAC: {data_params[8]}")
            self.get_logger().info(f"频段: {data_params[9]}, 信道: {data_params[10]}, ARFCN: {data_params[11]}")
            self.get_logger().info(f"带宽: DL={data_params[12]} UL={data_params[13]}")
            self.get_logger().info(f"信号质量: RSRP={data_params[14]} RSRQ={data_params[15]} RSSI={data_params[16]}")
            self.get_logger().info(f"SINR={data_params[17]} SCS={data_params[18]} BER={data_params[19]}")
            self.get_logger().info(f"CQI={data_params[20]} PMI={data_params[21]}")
            self.get_logger().info(f"MCS: DL={data_params[22]} UL={data_params[23]}")
            self.get_logger().info(f"UL调制: {data_params[24]}")
            self.get_logger().info(f"邻区数量: {neighbour_count}")

            # 执行数据库插入
            self.get_logger().info("正在上传数据到数据库...")
            sql_info = self.db_execute(sql, data_params)

            if sql_info["success"]:
                self.get_logger().info("✅ 数据上传成功！")
            else:
                self.get_logger().error(f"❌ 数据上传失败: {sql_info['error']}")

            # else:
            #     time.sleep(0.01)  # 如果没有数据，等待0.1秒

def main(args=None):
    rclpy.init(args=args)
    yun_service_node = yun_service('yun_service_node')
    rclpy.spin(yun_service_node)
    rclpy.shutdown()

if __name__ == '__main__':
    main()
