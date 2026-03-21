"""
地图可视化模块
负责创建和配置Folium地图，绘制节点、边和求解路径
"""

import folium
from folium import plugins
import math
from collections import defaultdict
import webbrowser
import os
import io


def create_base_map(center_lat, center_lng, zoom_start=17):
    """
    创建基础地图，使用高德地图瓦片

    参数:
        center_lat: 中心点纬度
        center_lng: 中心点经度
        zoom_start: 初始缩放级别

    返回:
        m: Folium地图对象
    """
    m = folium.Map(
        location=[center_lat, center_lng],
        zoom_start=zoom_start,
        control_scale=True,
        tiles=None
    )

    # 添加高德地图瓦片（矢量图）
    folium.TileLayer(
        tiles='https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}',
        attr='© 高德地图',
        name='高德地图',
        overlay=False,
        control=True
    ).add_to(m)

    # 添加高德卫星图
    folium.TileLayer(
        tiles='https://webst01.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}',
        attr='© 高德卫星',
        name='高德卫星',
        overlay=False,
        control=True
    ).add_to(m)

    # 添加高德路网图作为备选
    folium.TileLayer(
        tiles='https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=7&x={x}&y={y}&z={z}',
        attr='© 高德路网',
        name='高德路网',
        overlay=False,
        control=True
    ).add_to(m)

    return m


def draw_polygon(m, points_gcj, points_wgs84):
    """
    绘制研究区域多边形

    参数:
        m: Folium地图对象
        points_gcj: GCJ-02坐标系的多边形点
        points_wgs84: WGS-84坐标系的多边形点
    """
    # 绘制高德坐标系边界（蓝色）
    folium.PolyLine(
        points_gcj + [points_gcj[0]],
        color='blue',
        weight=4,
        opacity=0.8,
        tooltip='四边形边框 (GCJ-02)',
        popup='高德坐标系边界'
    ).add_to(m)

    folium.Polygon(
        points_gcj,
        color='blue',
        weight=2,
        fill=True,
        fill_color='lightblue',
        fill_opacity=0.2,
        tooltip='四边形填充 (GCJ-02)'
    ).add_to(m)

    # 绘制WGS-84边界（灰色虚线，用于OSM搜索）
    folium.PolyLine(
        points_wgs84 + [points_wgs84[0]],
        color='gray',
        weight=2,
        dash_array='5',
        opacity=0.5,
        tooltip='WGS-84边界 (用于OSM搜索)'
    ).add_to(m)


def draw_vertices(m, points_gcj):
    """
    标记多边形顶点

    参数:
        m: Folium地图对象
        points_gcj: GCJ-02坐标系的顶点列表
    """
    vertex_colors = ['red', 'orange', 'green', 'purple']
    for i, (point, color) in enumerate(zip(points_gcj, vertex_colors)):
        folium.Marker(
            location=point,
            popup=f'顶点{i + 1} (GCJ-02)<br>{point[0]:.6f}, {point[1]:.6f}',
            tooltip=f'顶点{i + 1}',
            icon=folium.Icon(color=color, icon='info-sign')
        ).add_to(m)


def draw_nodes(m, junction_data):
    """
    绘制重要节点

    参数:
        m: Folium地图对象
        junction_data: 节点数据列表
    """
    # 根据节点类型设置颜色
    type_colors = {
        "大型路口/环岛": 'red',
        "十字路口": 'orange',
        "T型/Y型路口": 'green',
        "普通交叉口": 'blue',
        "道路末端": 'purple'
    }

    for node in junction_data:
        color = type_colors.get(node['type'], 'gray')
        is_odd = node['degree'] % 2 == 1

        popup_text = f"""
        <b>节点 {node['custom_id']}</b><br>
        <b>类型:</b> {node['type']}<br>
        <b>OSM ID:</b> {node['id']}<br>
        <b>连接道路数(原始):</b> {node['connections']}<br>
        <b>图中度数:</b> {node['degree']}<br>
        <b>是否为奇数度:</b> {'是' if is_odd else '否'}<br>
        <hr>
        <b>坐标 (GCJ-02):</b><br>
        纬度: {node['lat']:.6f}<br>
        经度: {node['lon']:.6f}
        """

        # 奇数度节点用更大的标记和黑色边框
        radius = 8 if is_odd else 6
        border_color = 'black' if is_odd else color

        folium.CircleMarker(
            location=[node['lat'], node['lon']],
            radius=radius,
            color=border_color,
            weight=2 if is_odd else 1,
            fill=True,
            fillColor=color,
            fillOpacity=0.8,
            popup=popup_text,
            tooltip=f'{node["type"]} {node["custom_id"]} (度:{node["degree"]})'
        ).add_to(m)

        # 添加节点编号
        folium.map.Marker(
            [node['lat'], node['lon']],
            icon=folium.DivIcon(
                icon_size=(24, 24),
                html=f'<div style="font-size: 12px; color: white; background-color: {color}; border-radius: 50%; width: 20px; height: 20px; display: flex; align-items: center; justify-content: center; font-weight: bold; border: 1px solid white;">{node["custom_id"]}</div>'
            )
        ).add_to(m)


def draw_edges(m, junction_data, edges_data):
    """
    绘制边（道路连接）

    参数:
        m: Folium地图对象
        junction_data: 节点数据列表
        edges_data: 边数据列表
    """
    # 根据道路类型设置颜色
    road_colors = {
        'motorway': '#FF0000',
        'trunk': '#FF4444',
        'primary': '#FF8844',
        'secondary': '#FFAA44',
        'tertiary': '#44AA44',
        'residential': '#888888',
        'service': '#AAAAAA',
        'unclassified': '#999999',
        'unknown': '#CCCCCC'
    }

    for edge in edges_data:
        from_node = next(n for n in junction_data if n['custom_id'] == edge['from'])
        to_node = next(n for n in junction_data if n['custom_id'] == edge['to'])

        points = [[from_node['lat'], from_node['lon']], [to_node['lat'], to_node['lon']]]
        color = road_colors.get(edge['road_type'], '#CCCCCC')

        folium.PolyLine(
            points,
            color=color,
            weight=3,
            opacity=0.7,
            popup=f'边 {edge["from"]}-{edge["to"]}<br>距离: {edge["weight"]:.2f}米<br>类型: {edge["road_type"]}',
            tooltip=f'{edge["from"]}-{edge["to"]}: {edge["weight"]:.0f}米'
        ).add_to(m)

        # 在边的中点添加距离标签
        mid_lat = (from_node['lat'] + to_node['lat']) / 2
        mid_lon = (from_node['lon'] + to_node['lon']) / 2

        folium.map.Marker(
            [mid_lat, mid_lon],
            icon=folium.DivIcon(
                icon_size=(60, 20),
                html=f'<div style="font-size: 10px; background-color: white; padding: 2px; border: 1px solid black; border-radius: 3px;">{edge["weight"]:.0f}m</div>'
            )
        ).add_to(m)


def draw_solution_path(m, path_points, euler_circuit):
    """
    绘制中国邮差问题的求解路径（渐变线）

    参数:
        m: Folium地图对象
        path_points: 路径点列表 [[lat, lng], ...]
        euler_circuit: 欧拉回路列表 [(u,v), ...]
    """
    if not path_points or len(path_points) < 2:
        print("   没有求解路径可绘制")
        return

    print("\n🗺️ 正在绘制中国邮差问题求解路径（渐变线）...")

    # 分段绘制路径，实现渐变效果
    for i in range(len(path_points) - 1):
        # 根据进度设置颜色（从绿色渐变到红色）
        progress = i / (len(path_points) - 1)

        # 计算颜色：绿->黄->红
        if progress < 0.5:
            r = int(255 * (progress * 2))
            g = 255
            b = 0
        else:
            r = 255
            g = int(255 * (1 - (progress - 0.5) * 2))
            b = 0

        color = f'#{r:02x}{g:02x}{b:02x}'

        # 获取当前段的起止节点
        from_node, to_node = euler_circuit[i]

        # 绘制当前路径段
        folium.PolyLine(
            [path_points[i], path_points[i + 1]],
            color=color,
            weight=5,
            opacity=0.8,
            popup=f'路径段 {i+1}/{len(path_points)-1}<br>从节点 {from_node} 到 {to_node}',
            tooltip=f'步骤 {i+1}: {from_node} → {to_node}'
        ).add_to(m)

    # 绘制起点/终点标记
    start_node = euler_circuit[0][0]
    start_lat, start_lon = path_points[0]

    # 起点标记（绿色，带闪光效果）
    folium.Marker(
        [start_lat, start_lon],
        popup=f'起点/终点<br>节点 {start_node}',
        tooltip=f'起点/终点 (节点 {start_node})',
        icon=folium.Icon(color='green', icon='play', prefix='fa')
    ).add_to(m)

    # 添加闪光效果
    folium.CircleMarker(
        [start_lat, start_lon],
        radius=12,
        color='green',
        weight=3,
        fill=True,
        fillColor='green',
        fillOpacity=0.3,
        popup='起点/终点'
    ).add_to(m)

    # 添加方向箭头（每隔一段距离添加一个箭头）
    for i in range(0, len(path_points) - 1, max(1, len(path_points) // 20)):
        p1 = path_points[i]
        p2 = path_points[i + 1]

        # 计算箭头位置（在路段中间稍前的位置）
        arrow_lat = p1[0] * 0.6 + p2[0] * 0.4
        arrow_lon = p1[1] * 0.6 + p2[1] * 0.4

        # 计算方向角度
        angle = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
        angle_deg = math.degrees(angle)

        # 添加箭头
        folium.RegularPolygonMarker(
            [arrow_lat, arrow_lon],
            number_of_sides=3,
            radius=6,
            rotation=angle_deg,
            color='black',
            weight=1,
            fill=True,
            fillColor='white',
            fillOpacity=0.8,
            popup=f'方向: 步骤 {i+1}'
        ).add_to(m)

    print(f"   ✅ 已绘制 {len(path_points)-1} 条路径段")


def add_legend(m):
    """
    添加图例

    参数:
        m: Folium地图对象
    """
    legend_html = '''
    <div style="position: fixed; bottom: 50px; left: 50px; z-index: 1000; background-color: white; padding: 10px; border: 2px solid grey; border-radius: 5px; font-size: 12px; max-height: 400px; overflow-y: auto;">
        <p><b>📋 图例</b></p>
        <p><span style="color: red;">●</span> 大型路口/环岛</p>
        <p><span style="color: orange;">●</span> 十字路口</p>
        <p><span style="color: green;">●</span> T型/Y型路口</p>
        <p><span style="color: blue;">●</span> 普通交叉口</p>
        <p><span style="color: purple;">●</span> 道路末端</p>
        <p><span style="border: 2px solid black; border-radius: 50%; width: 10px; height: 10px; display: inline-block;"></span> 奇数度节点</p>
        <p><span style="color: #FF0000;">—</span> 高速公路</p>
        <p><span style="color: #FF4444;">—</span> 主干道</p>
        <p><span style="color: #FF8844;">—</span> 一级道路</p>
        <p><span style="color: #FFAA44;">—</span> 二级道路</p>
        <p><span style="color: #44AA44;">—</span> 三级道路</p>
        <p><span style="color: #888888;">—</span> 居民区道路</p>
        <p><span style="color: #CCCCCC;">—</span> 其他道路</p>
        <p><span style="border: 2px solid blue; padding: 2px;">□</span> 研究区域</p>
        <hr>
        <p><b>🚶 求解路径</b></p>
        <p><span style="color: #00FF00;">—</span> 路径开始</p>
        <p><span style="color: #FFFF00;">—</span> 路径中间</p>
        <p><span style="color: #FF0000;">—</span> 路径结束</p>
        <p><span style="background-color: green; width: 12px; height: 12px; display: inline-block; border-radius: 50%;"></span> 起点/终点</p>
        <p><span style="color: black;">▶</span> 行进方向</p>
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))


def add_tools(m):
    """
    添加地图工具（全屏、测量等）

    参数:
        m: Folium地图对象
    """
    plugins.Fullscreen().add_to(m)
    plugins.MeasureControl(position='topleft', primary_length_unit='meters').add_to(m)
    folium.LayerControl().add_to(m)


def get_map_html(m):
    """
    获取地图的HTML字符串，用于在QWebEngineView中显示

    参数:
        m: Folium地图对象

    返回:
        str: 地图的HTML字符串
    """
    # 将地图保存到内存中的HTML字符串
    html_string = m.get_root().render()
    return html_string


def save_and_open_map(m, filename='chinese_postman_map.html'):
    """
    保存地图到文件

    参数:
        m: Folium地图对象
        filename: 保存的文件名

    返回:
        str: 保存的文件路径
    """
    m.save(filename)
    print(f"\n✅ 地图已保存：{filename}")
    return filename