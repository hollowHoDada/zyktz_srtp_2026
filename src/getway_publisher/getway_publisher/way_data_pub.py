import requests
import rclpy
import threading
import time
from rclpy.node import Node
from way_data.msg import Row
from way_data.msg import WayData


API_KEY = "86b92d9f8f40624c04ade113ee11bd78"  # 请换成你的 key（或保留）

BASE_URL = "https://restapi.amap.com/v4/direction/bicycling"

# 把 action 文本映射为数字：0直行，1左转，2右转，3调头
TURN_MAP = {
    "": 0,
    "直行": 0,
    "左转": 1,
    "右转": 2,
    "调头": 3
}

def parse_route_json(json_data):
    """从高德返回 json 中解析 direction_array 与 straight_points_array"""
    direction_array = []
    straight_points_array = []

    # 安全访问路径
    try:
        steps = json_data["data"]["paths"][0]["steps"]
    except (KeyError, IndexError, TypeError):
        return direction_array, straight_points_array

    for step in steps:
        action = step.get("action", "") or ""   # 有时为空字符串
        direction_array.append(TURN_MAP.get(action, 0))

        polyline = step.get("polyline", "")
        points = []
        if polyline:
            for p in polyline.split(";"):
                p = p.strip()
                if not p:
                    continue
                try:
                    lng_str, lat_str = p.split(",")
                    lng = float(lng_str)
                    lat = float(lat_str)
                    points.append((lng, lat))
                except ValueError:
                    # 忽略格式错误的点
                    continue
        straight_points_array.append(points)

    return direction_array, straight_points_array

def get_bicycling_route(now_coord, dest_coord, api_key=API_KEY, timeout=10):
    """
    now_coord, dest_coord: (lng, lat) tuple 或 [lng, lat]
    返回 (direction_array, straight_points_array, raw_json)
    """
    now = f"{now_coord[0]},{now_coord[1]}"
    destination = f"{dest_coord[0]},{dest_coord[1]}"

    params = {
        "now": now,
        "destination": destination,
        "key": api_key
    }

    try:
        resp = requests.get(BASE_URL, params=params, timeout=timeout)
    except requests.RequestException as e:
        print("请求失败：", e)
        return [], [], None

    if resp.status_code != 200:
        print("HTTP 错误，状态码：", resp.status_code)
        return [], [], None

    try:
        js = resp.json()
    except ValueError:
        print("返回不是合法 JSON")
        return [], [], None

    if js.get("errcode") not in (0, None) and js.get("errmsg") != "OK":
        print("API 返回错误：", js.get("errmsg"), js.get("errcode"))
        # 仍可尝试解析（视情况）
    direction_array, straight_points_array = parse_route_json(js)
    return direction_array, straight_points_array

class Getway(Node):
    def __init__(self,node_name):
        super().__init__(node_name)
        self.sub_data_ok=0                  #
        self.way_data_ok=0
        self.new_start_num = 0              #
        self.last_start_num = 0
        self.now_x=0.0                      #
        self.now_y=0.0                      #       
        self.target_posx=[0.0]*1000         #
        self.target_posy=[0.0]*1000         #
        self.now_target_x=0.0
        self.now_target_y=0.0
        self.des_num=0
        self.now_des_num=0                  #当前走到了第多少个目标点
        self.way_msg = WayData()
        self.getway_publisher_ = self.create_publisher(WayData, 'bicycling_route', 10)      # 创建发布者
        self.getway_subscriber_ = self.create_subscription(WayData, 'bicycling_route', self.bicycling_route_callback, 10)  # 创建订阅者
        self.getway_thread_ = threading.Thread(target=self.way_thread)
        self.pos_thread_ = threading.Thread(target=self.pos_thread)
        self.getway_thread_.start()
        self.pos_thread_.start()


    def bicycling_route_callback(self, msg):
        self.new_start_num = msg.start_num      # 获取起点编号
        if self.new_start_num > self.last_start_num:
            self.sub_data_ok=0
            self.now_x = msg.now_x                  # 获取当前位置
            self.now_y = msg.now_y
            self.des_num=msg.des_num                # 获取目的地数量,即云端发送的目标点数量
            self.now_des_num=0                      # 当前走到了第多少个目标点
            self.target_posx = msg.target_x         # 获取一系列的目标点
            self.target_posy = msg.target_y
            self.sub_data_ok=1
    def way_thread(self):
        while rclpy.ok():
            if self.sub_data_ok:
                self.way_data_ok=0
                points = [
                    (self.now_x,self.now_y),   # points[0] 起点
                    (self.target_posx[self.now_des_num],self.target_posy[self.now_des_num])    # points[1] 终点
                ]
                self.dir_arr, self.points_arr = get_bicycling_route(points[0], points[1])
                self.way_msg.tar_num=len(self.dir_arr)              # 获取路径段数，即转弯指令数量
                self.way_msg.rest_tar_num=self.way_msg.tar_num
                for i, seg in enumerate(self.points_arr, start=1):  # 遍历每段路径,enumerate代表索引从1开始，到len(self.points_arr)结束
                    self.way_msg.line_num[i-1]=len(seg)
                    self.way_msg.rest_line_num[i-1]=self.way_msg.line_num[i-1]
                    j=0
                    for p in seg:
                        self.way_msg.target_posx[i-1].data[j]=p[0]     
                        self.way_msg.target_posy[i-1].data[j]=p[1]
                        j=j+1
                self.now_target_x=self.way_msg.target_posx[0].data[0]
                self.now_target_y=self.way_msg.target_posy[0].data[0]
                self.way_msg.now_target_x=self.now_target_x
                self.way_msg.now_target_y=self.now_target_y
                self.way_msg.turn_action=self.dir_arr
                self.getway_publisher_.publish(self.way_msg)
                self.way_data_ok=1
                self.sub_data_ok=0
                self.last_start_num = self.new_start_num
            else:
                time.sleep(1)
    def pos_thread(self):
        while rclpy.ok():
            if self.way_data_ok:
                if abs(self.now_x-self.now_target_x)<0.000001 and abs(self.now_y-self.now_target_y)<0.000001:
                    if self.way_msg.rest_line_num[self.way_msg.tar_num-self.way_msg.rest_tar_num]>0:
                        self.way_msg.rest_line_num[self.way_msg.tar_num-self.way_msg.rest_tar_num]-=1
                        self.now_target_x=self.way_msg.target_posx[self.way_msg.tar_num-self.way_msg.rest_tar_num].data[self.way_msg.line_num[self.way_msg.tar_num-self.way_msg.rest_tar_num]-self.way_msg.rest_line_num[self.way_msg.tar_num-self.way_msg.rest_tar_num]]
                        self.now_target_y=self.way_msg.target_posy[self.way_msg.tar_num-self.way_msg.rest_tar_num].data[self.way_msg.line_num[self.way_msg.tar_num-self.way_msg.rest_tar_num]-self.way_msg.rest_line_num[self.way_msg.tar_num-self.way_msg.rest_tar_num]]
                        self.getway_publisher_.publish(self.way_msg)
                    else:
                        self.way_msg.rest_line_num[self.way_msg.tar_num-self.way_msg.rest_tar_num]=0
                        if self.way_msg.rest_tar_num>0:
                            self.way_msg.rest_tar_num-=1
                            self.now_target_x=self.way_msg.target_posx[self.way_msg.tar_num-self.way_msg.rest_tar_num].data[0]
                            self.now_target_y=self.way_msg.target_posy[self.way_msg.tar_num-self.way_msg.rest_tar_num].data[0]
                            self.getway_publisher_.publish(self.way_msg)
                        else:
                            if self.des_num>self.now_des_num:
                                self.now_des_num+=1
                                self.sub_data_ok=1          # 重置起点编号,获取下一个目的地终点的路径
                                self.way_data_ok=0
                            else:
                                self.sub_data_ok=0
                                self.way_data_ok=0
            time.sleep(0.5)

def main(args=None):
    rclpy.init(args=args)
    node=Getway('way_data_pub')
    rclpy.spin(node)