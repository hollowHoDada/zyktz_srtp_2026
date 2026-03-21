"""
OpenStreetMap 数据获取模块
用于获取指定区域内的道路节点和道路信息
"""

import requests
import math
from collections import defaultdict
import time


# ============== 坐标系转换函数 ==============
def wgs84_to_gcj02(lat, lng):
    """
    将WGS-84坐标系转换为GCJ-02（高德）坐标系
    """
    a = 6378245.0
    ee = 0.00669342162296594323

    def _transform_lat(x, y):
        ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
        ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
        ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
        return ret

    def _transform_lng(x, y):
        ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
        ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
        ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
        return ret

    if lng < 72 or lng > 137 or lat < 0 or lat > 55:
        return lat, lng

    dlat = _transform_lat(lng - 105.0, lat - 35.0)
    dlng = _transform_lng(lng - 105.0, lat - 35.0)

    radlat = lat / 180.0 * math.pi
    magic = math.sin(radlat)
    magic = 1 - ee * magic * magic
    sqrtmagic = math.sqrt(magic)

    dlat = (dlat * 180.0) / ((a * (1 - ee)) / (magic * sqrtmagic) * math.pi)
    dlng = (dlng * 180.0) / (a / sqrtmagic * math.cos(radlat) * math.pi)

    gcj_lat = lat + dlat
    gcj_lng = lng + dlng

    return gcj_lat, gcj_lng


def gcj02_to_wgs84_approx(gcj_lat, gcj_lng):
    """
    将GCJ-02坐标系近似转换为WGS-84坐标系
    使用迭代方法逼近
    """
    wgs_lat, wgs_lng = gcj_lat, gcj_lng

    for _ in range(10):
        gcj_lat_test, gcj_lng_test = wgs84_to_gcj02(wgs_lat, wgs_lng)
        delta_lat = gcj_lat_test - gcj_lat
        delta_lng = gcj_lng_test - gcj_lng
        wgs_lat -= delta_lat
        wgs_lng -= delta_lng
        if abs(delta_lat) < 1e-10 and abs(delta_lng) < 1e-10:
            break

    return wgs_lat, wgs_lng


# ==============  ==============
def calculate_distance_haversine(lat1, lon1, lat2, lon2):
    """使用Haversine公式计算两点间的球面距离（米）"""
    R = 6371000  # 地球平均半径（米）

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = math.sin(delta_phi / 2) ** 2 + \
        math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c


def point_in_polygon(point, polygon):
    """判断点是否在多边形内（射线法）"""
    lat, lng = point
    n = len(polygon)
    inside = False

    for i in range(n):
        p1_lat, p1_lng = polygon[i]
        p2_lat, p2_lng = polygon[(i + 1) % n]

        if ((p1_lng > lng) != (p2_lng > lng)) and \
                (lat < (p2_lat - p1_lat) * (lng - p1_lng) / (p2_lng - p1_lng) + p1_lat):
            inside = not inside

    return inside


def get_important_road_nodes(bounds_wgs84, verbose=True):
    """
    获取重要的道路节点（岔路口和道路末端），过滤掉中间点

    参数:
        bounds_wgs84: WGS-84坐标系的多边形边界点列表
        verbose: 是否打印详细信息

    返回:
        important_nodes_gcj: 重要节点列表（GCJ-02坐标系）
        ways_info: 道路信息列表
        node_coords_wgs84: 节点坐标字典（WGS-84坐标系）
    """
    if verbose:
        print("\n🛣️ 正在使用OpenStreetMap查找重要节点（岔路口和道路末端）...")

    # 构建边界字符串
    lats = [p[0] for p in bounds_wgs84]
    lngs = [p[1] for p in bounds_wgs84]
    min_lat, max_lat = min(lats), max(lats)
    min_lng, max_lng = min(lngs), max(lngs)

    # 扩大20%搜索范围
    lat_range = max_lat - min_lat
    lng_range = max_lng - min_lng
    min_lat -= lat_range * 0.2
    max_lat += lat_range * 0.2
    min_lng -= lng_range * 0.2
    max_lng += lng_range * 0.2

    bbox = f"{min_lat:.6f},{min_lng:.6f},{max_lat:.6f},{max_lng:.6f}"
    if verbose:
        print(f"   搜索范围(扩大20%): 纬度 [{min_lat:.6f}, {max_lat:.6f}], 经度 [{min_lng:.6f}, {max_lng:.6f}]")

    overpass_url = "https://overpass-api.de/api/interpreter"

    # 查询所有道路及其节点
    query = f"""
    [out:json];
    (
      way["highway"]({bbox});
      node(w);
    );
    out body;
    """

    if verbose:
        print("   正在获取道路数据...")

    try:
        response = requests.post(overpass_url, data=query)
        data = response.json()

        # 统计每个节点的出现次数
        node_counter = defaultdict(int)
        node_coords_wgs84 = {}
        ways_info = []  # 存储每条道路的节点列表，保持顺序

        for element in data.get('elements', []):
            if element['type'] == 'way':
                ways_info.append({
                    'id': element['id'],
                    'nodes': element['nodes'],
                    'tags': element.get('tags', {})
                })
            elif element['type'] == 'node':
                node_coords_wgs84[element['id']] = (element['lat'], element['lon'])

        if verbose:
            print(f"   获取到 {len(node_coords_wgs84)} 个道路节点, {len(ways_info)} 条道路")

        # 统计每个节点在多少条道路中出现
        for way in ways_info:
            for node_id in set(way['nodes']):
                node_counter[node_id] += 1

        # 找出重要节点（岔路口和真正的末端）
        important_nodes_wgs84 = []

        for node_id, count in node_counter.items():
            if node_id in node_coords_wgs84:
                lat_wgs84, lon_wgs84 = node_coords_wgs84[node_id]

                # 检查是否在原始WGS-84多边形内
                if point_in_polygon([lat_wgs84, lon_wgs84], bounds_wgs84):

                    # 判断节点类型
                    if count >= 5:
                        type_name = "大型路口/环岛"
                        priority = 1
                        important_nodes_wgs84.append({
                            'lat_wgs84': lat_wgs84,
                            'lon_wgs84': lon_wgs84,
                            'connections': count,
                            'type': type_name,
                            'priority': priority,
                            'id': node_id
                        })
                    elif count == 4:
                        type_name = "十字路口"
                        priority = 2
                        important_nodes_wgs84.append({
                            'lat_wgs84': lat_wgs84,
                            'lon_wgs84': lon_wgs84,
                            'connections': count,
                            'type': type_name,
                            'priority': priority,
                            'id': node_id
                        })
                    elif count == 3:
                        type_name = "T型/Y型路口"
                        priority = 3
                        important_nodes_wgs84.append({
                            'lat_wgs84': lat_wgs84,
                            'lon_wgs84': lon_wgs84,
                            'connections': count,
                            'type': type_name,
                            'priority': priority,
                            'id': node_id
                        })
                    elif count == 2:
                        type_name = "普通交叉口"
                        priority = 4
                        important_nodes_wgs84.append({
                            'lat_wgs84': lat_wgs84,
                            'lon_wgs84': lon_wgs84,
                            'connections': count,
                            'type': type_name,
                            'priority': priority,
                            'id': node_id
                        })
                    else:  # count == 1
                        # 判断是否是真正的末端
                        for way in ways_info:
                            if node_id in way['nodes']:
                                node_index = way['nodes'].index(node_id)
                                # 如果是该道路的第一个节点或最后一个节点，则是末端
                                if node_index == 0 or node_index == len(way['nodes']) - 1:
                                    type_name = "道路末端"
                                    priority = 5
                                    important_nodes_wgs84.append({
                                        'lat_wgs84': lat_wgs84,
                                        'lon_wgs84': lon_wgs84,
                                        'connections': count,
                                        'type': type_name,
                                        'priority': priority,
                                        'id': node_id
                                    })
                                # 中间点直接跳过，不加入列表
                                break

        if verbose:
            print(f"   在多边形内找到 {len(important_nodes_wgs84)} 个重要节点（岔路口+末端）")

        # 按优先级排序
        important_nodes_wgs84.sort(key=lambda x: x['priority'])

        # 转换为GCJ-02
        important_nodes_gcj = []
        for node in important_nodes_wgs84:
            lat_gcj, lon_gcj = wgs84_to_gcj02(node['lat_wgs84'], node['lon_wgs84'])
            important_nodes_gcj.append({
                'id': node['id'],
                'custom_id': 0,  # 将在后面分配
                'lat': lat_gcj,
                'lon': lon_gcj,
                'lat_wgs84': node['lat_wgs84'],
                'lon_wgs84': node['lon_wgs84'],
                'connections': node['connections'],
                'type': node['type'],
                'priority': node['priority'],
                'degree': 0  # 将在构建边时计算
            })

        if verbose:
            # 分类统计
            type_stats = defaultdict(int)
            for node in important_nodes_gcj:
                type_stats[node['type']] += 1

            print(f"   转换后得到 {len(important_nodes_gcj)} 个高德坐标系重要节点")
            print("   类型统计：")
            for type_name in ["大型路口/环岛", "十字路口", "T型/Y型路口", "普通交叉口", "道路末端"]:
                count = type_stats.get(type_name, 0)
                print(f"     - {type_name}: {count} 个")

        return important_nodes_gcj, ways_info, node_coords_wgs84

    except Exception as e:
        if verbose:
            print(f"   OpenStreetMap查询出错: {e}")
        return [], [], {}


def assign_custom_ids(junction_data):
    """为节点分配自定义ID"""
    for i, node in enumerate(junction_data, 1):
        node['custom_id'] = i
    return junction_data