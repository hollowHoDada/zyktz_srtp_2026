"""
中国邮差问题（Chinese Postman Problem）主程序
整合数据获取、图构建、可视化和问题求解
"""

import os
import math
import time
from collections import defaultdict
import networkx as nx

# 导入自定义模块
from osm_fetcher import (
    wgs84_to_gcj02, gcj02_to_wgs84_approx,
    calculate_distance_haversine, get_important_road_nodes,
    assign_custom_ids
)
from CPP import (
    build_edges_between_important_nodes, build_graph,
    analyze_graph, solve_chinese_postman, save_solution
)
from visualization import (
    create_base_map, draw_polygon, draw_vertices,
    draw_nodes, draw_edges, draw_solution_path,
    add_legend, add_tools, get_map_html
)
from interactive import MapDialog, QApplication, sys, QDialog


def main():
    """主函数"""
    # ============== 1. 创建QApplication实例 ==============
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)

    # ============== 2. 创建对话框并显示绘制界面 ==============
    print("=" * 60)
    print("🚀 中国邮差问题求解系统")
    print("=" * 60)

    print("\n🖱️ 请在地图上绘制矩形区域...")
    print("   (将打开交互式地图窗口，绘制完成后点击确定)")

    dialog = MapDialog()

    # 显示对话框并等待用户确认
    if dialog.exec_() != QDialog.Accepted:
        print("\n❌ 用户取消操作，程序退出")
        return

    # ============== 3. 获取用户绘制的坐标 ==============
    points_gcj = dialog.getCoordinates()
    if not points_gcj:
        print("\n❌ 未获取到有效的多边形点，程序退出")
        return

    print("\n📐 获取到的四边形四个点（高德坐标系 GCJ-02）：")
    names = ["西南角 (左下)", "东南角 (右下)", "东北角 (右上)", "西北角 (左上)"]
    for i, (point, name) in enumerate(zip(points_gcj, names)):
        print(f"   点{i + 1} {name}: 纬度 {point[0]:.6f}, 经度 {point[1]:.6f}")

    # ============== 4. 将高德坐标转换为WGS-84用于OSM查询 ==============
    print("\n🔄 将高德坐标转换为WGS-84用于OSM查询...")
    points_wgs84 = []
    for p in points_gcj:
        lat_wgs, lng_wgs = gcj02_to_wgs84_approx(p[0], p[1])
        points_wgs84.append([lat_wgs, lng_wgs])
        print(f"   GCJ-02 [{p[0]:.6f}, {p[1]:.6f}] -> WGS-84 [{lat_wgs:.6f}, {lng_wgs:.6f}]")

    # ============== 5. 计算四边形中心点 ==============
    center_lat = sum(p[0] for p in points_gcj) / len(points_gcj)
    center_lng = sum(p[1] for p in points_gcj) / len(points_gcj)

    # ============== 6. 获取OSM数据（最多尝试3次） ==============
    max_retries = 3
    junction_data = []
    ways_info = []
    node_coords_wgs84 = {}
    osm_success = False

    for attempt in range(max_retries):
        print(f"\n🔄 第 {attempt + 1} 次尝试获取OSM数据...")
        junction_data, ways_info, node_coords_wgs84 = get_important_road_nodes(points_wgs84, verbose=True)

        if junction_data:
            print(f"✅ 第 {attempt + 1} 次尝试成功，获取到 {len(junction_data)} 个节点")
            osm_success = True
            break
        else:
            print(f"⚠️ 第 {attempt + 1} 次尝试返回空数据")
            if attempt < max_retries - 1:
                print("   等待2秒后重试...")
                time.sleep(2)

    if not osm_success:
        print("\n⚠️ 经过3次尝试仍未获取到OSM数据")

    # ============== 7. 为节点分配自定义ID（如果有数据的话） ==============
    if junction_data:
        junction_data = assign_custom_ids(junction_data)
        print(f"\n✅ 共找到 {len(junction_data)} 个重要节点")

    # ============== 8. 构建边信息（如果有节点数据） ==============
    edges_data = []
    if junction_data and ways_info:
        edges_data = build_edges_between_important_nodes(
            junction_data, ways_info, node_coords_wgs84,
            calculate_distance_haversine, wgs84_to_gcj02,
            verbose=True
        )

    # ============== 9. 构建图并排除孤立节点（如果有数据） ==============
    G = nx.Graph()
    if junction_data and edges_data:
        G, junction_data, edges_data = build_graph(junction_data, edges_data, verbose=True)
    else:
        print("\n📌 无道路数据，创建空图")

    # ============== 10. 分析图的基本信息（如果有数据） ==============
    stats = {
        'node_count': 0,
        'edge_count': 0,
        'is_connected': False,
        'components': 0,
        'min_degree': 0,
        'max_degree': 0,
        'avg_degree': 0,
        'odd_degree_nodes': [],
        'odd_degree_count': 0,
        'min_weight': 0,
        'max_weight': 0,
        'avg_weight': 0,
        'total_weight': 0
    }

    if G.number_of_nodes() > 0:
        stats = analyze_graph(G, edges_data, verbose=False)

    # ============== 11. 计算四边形面积 ==============
    def calculate_area(points):
        """使用鞋带公式计算多边形面积"""
        area = 0
        for i in range(len(points)):
            p1 = points[i]
            p2 = points[(i + 1) % len(points)]
            area += p1[0] * p2[1] - p2[0] * p1[1]
        area = abs(area) / 2

        lat_avg = sum(p[0] for p in points) / len(points)
        lng_scale = 111 * 1000 * abs(math.cos(math.radians(lat_avg)))
        lat_scale = 111 * 1000
        area_m2 = area * lng_scale * lat_scale
        return area_m2

    area_m2 = calculate_area(points_gcj)

    # ============== 12. 求解中国邮差问题（如果有数据） ==============
    euler_circuit = None
    duplicated_paths = []
    if G.number_of_nodes() > 0:
        euler_circuit, duplicated_paths = solve_chinese_postman(G, edges_data, junction_data, verbose=False)

    # ============== 13. 保存求解结果（如果有） ==============
    if euler_circuit:
        save_solution(euler_circuit, duplicated_paths, G, junction_data)

    # ============== 14. 创建可视化地图 ==============
    print("\n" + "=" * 60)
    print("🗺️ 创建可视化地图...")
    print("=" * 60)

    # 创建基础地图（使用高德瓦片）
    m = create_base_map(center_lat, center_lng, zoom_start=17)

    # 绘制研究区域（始终显示）
    draw_polygon(m, points_gcj, points_wgs84)

    # 绘制顶点（始终显示）
    draw_vertices(m, points_gcj)

    # 如果有节点数据，绘制节点和边
    if junction_data:
        draw_nodes(m, junction_data)
        draw_edges(m, junction_data, edges_data)

    # 如果有求解路径，绘制渐变路径
    if euler_circuit:
        # 构建路径点序列
        path_points = []
        start_node = euler_circuit[0][0]
        start_point = next(node for node in junction_data if node['custom_id'] == start_node)
        path_points.append([start_point['lat'], start_point['lon']])

        for u, v in euler_circuit:
            node = next(node for node in junction_data if node['custom_id'] == v)
            path_points.append([node['lat'], node['lon']])

        draw_solution_path(m, path_points, euler_circuit)

    # 添加图例和工具
    add_legend(m)
    add_tools(m)

    # 获取地图HTML
    map_html = get_map_html(m)

    # ============== 15. 准备结果文本 ==============
    result_text = "=" * 80 + "\n"
    result_text += "中国邮差问题求解结果\n"
    result_text += "=" * 80 + "\n\n"

    result_text += f"求解时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n"

    result_text += "【研究区域信息】\n"
    result_text += f"区域面积: {area_m2 / 10000:.2f} 亩\n"
    result_text += f"中心点坐标: [{center_lat:.6f}, {center_lng:.6f}]\n\n"

    if not osm_success:
        result_text += "【⚠️ 提示】\n"
        result_text += "未能获取到该区域的OSM道路数据。\n"
        result_text += "可能的原因：\n"
        result_text += "• 选择的区域没有道路\n"
        result_text += "• 网络连接问题\n"
        result_text += "• Overpass API服务暂时不可用\n\n"
        result_text += "地图中已显示您绘制的研究区域。\n\n"
    else:
        result_text += "【图的基本信息】\n"
        result_text += f"节点总数: {stats['node_count']}\n"
        result_text += f"边总数: {stats['edge_count']}\n"
        result_text += f"总路程(所有边之和): {stats['total_weight'] / 1000:.2f} 公里\n"
        result_text += f"奇数度节点数: {stats['odd_degree_count']}\n\n"

        if junction_data:
            type_stats = defaultdict(int)
            for node in junction_data:
                type_stats[node['type']] += 1
            result_text += "【节点类型统计】\n"
            for type_name in ["大型路口/环岛", "十字路口", "T型/Y型路口", "普通交叉口", "道路末端"]:
                count = type_stats.get(type_name, 0)
                result_text += f"  {type_name}: {count} 个\n"
            result_text += "\n"

        if euler_circuit:
            original_total = sum(data['weight'] for u, v, data in G.edges(data=True))

            G_euler = nx.MultiGraph()
            for u, v, data in G.edges(data=True):
                G_euler.add_edge(u, v, weight=data['weight'])

            for path_info in duplicated_paths:
                path = path_info['path']
                for i in range(len(path) - 1):
                    n1, n2 = path[i], path[i + 1]
                    if G.has_edge(n1, n2):
                        weight = G[n1][n2]['weight']
                    else:
                        weight = G[n2][n1]['weight']
                    G_euler.add_edge(n1, n2, weight=weight)

            euler_total = 0
            for u, v in euler_circuit:
                edges_data = G_euler.get_edge_data(u, v)
                first_key = next(iter(edges_data))
                euler_total += edges_data[first_key]['weight']

            extra_distance = euler_total - original_total
            extra_ratio = (extra_distance / original_total) * 100 if original_total > 0 else 0

            result_text += "【路程统计】\n"
            result_text += f"原图总路程: {original_total:.2f} 米 ({original_total / 1000:.2f} 公里)\n"
            result_text += f"邮差最优路线: {euler_total:.2f} 米 ({euler_total / 1000:.2f} 公里)\n"
            result_text += f"需要重复走: {extra_distance:.2f} 米\n"
            result_text += f"重复比例: {extra_ratio:.1f}%\n\n"

            result_text += "【欧拉回路信息】\n"
            result_text += f"回路步数: {len(euler_circuit)} 步\n"

            if duplicated_paths:
                result_text += "\n【需要重复的路径】\n"
                for i, path_info in enumerate(duplicated_paths, 1):
                    result_text += f"  路径 {i}: 节点{path_info['from']} → 节点{path_info['to']} (距离: {path_info['distance']:.2f}米)\n"

    # ============== 16. 在同一个对话框中显示结果 ==============
    print("\n📊 正在在交互式窗口中显示结果...")
    dialog.showResults(map_html, result_text)

    # ============== 17. 重新显示对话框让用户查看结果 ==============
    print("\n👀 对话框已更新，请查看结果...")
    dialog.exec_()  # 重新显示对话框

    print("\n✨ 程序执行完成！")


if __name__ == "__main__":
    main()