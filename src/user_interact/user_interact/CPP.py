"""
中国邮差问题（Chinese Postman Problem）求解模块
包含图构建、分析和中国邮差问题求解
"""

import networkx as nx
from collections import defaultdict
import time
import json
from itertools import combinations


def build_edges_between_important_nodes(important_nodes, ways_info, node_coords_wgs84,
                                        distance_func, coord_conv_func, verbose=True):
    """
    构建重要节点之间的边信息
    沿着道路连接相邻的重要节点

    参数:
        important_nodes: 重要节点列表
        ways_info: 道路信息列表
        node_coords_wgs84: 节点坐标字典（WGS-84）
        distance_func: 距离计算函数
        coord_conv_func: 坐标转换函数（WGS-84 to GCJ-02）
        verbose: 是否打印详细信息

    返回:
        edges_data: 边信息列表
    """
    if verbose:
        print("\n🔗 正在构建边信息（连接重要节点的道路段）...")

    # 创建OSM ID到自定义ID的映射
    osm_to_custom = {node['id']: node['custom_id'] for node in important_nodes}

    # 初始化所有节点的度数为0
    for node in important_nodes:
        node['degree'] = 0

    # 存储边信息
    edges = []

    # 存储已经处理的边（避免重复）
    edge_set = set()

    # 处理每条道路
    for way in ways_info:
        nodes = way['nodes']
        road_type = way['tags'].get('highway', 'unknown')

        # 找出这条道路上所有的重要节点
        important_indices = []
        for i, node_id in enumerate(nodes):
            if node_id in osm_to_custom:
                important_indices.append((i, node_id))

        # 如果这条道路上至少有两个重要节点，则连接它们
        if len(important_indices) >= 2:
            # 按顺序连接相邻的重要节点
            for k in range(len(important_indices) - 1):
                idx1, node1_id = important_indices[k]
                idx2, node2_id = important_indices[k + 1]

                # 获取两个重要节点的自定义ID
                from_id = osm_to_custom[node1_id]
                to_id = osm_to_custom[node2_id]

                # 避免重复边（无向图）
                edge_key = tuple(sorted([from_id, to_id]))
                if edge_key in edge_set:
                    continue

                # 计算路径距离（沿着道路累加）
                total_distance = 0
                path_nodes = []
                valid_path = True

                # 累加从idx1到idx2之间的所有道路段的距离
                for j in range(idx1, idx2):
                    n1 = nodes[j]
                    n2 = nodes[j + 1]

                    if n1 in node_coords_wgs84 and n2 in node_coords_wgs84:
                        lat1, lon1 = node_coords_wgs84[n1]
                        lat2, lon2 = node_coords_wgs84[n2]

                        # 转换为GCJ-02计算距离
                        lat1_gcj, lon1_gcj = coord_conv_func(lat1, lon1)
                        lat2_gcj, lon2_gcj = coord_conv_func(lat2, lon2)

                        segment_dist = distance_func(lat1_gcj, lon1_gcj, lat2_gcj, lon2_gcj)
                        total_distance += segment_dist

                        # 记录路径上的节点（用于可视化）
                        if j == idx1:
                            path_nodes.append(n1)
                        path_nodes.append(n2)
                    else:
                        valid_path = False
                        break

                if valid_path and total_distance > 0:
                    # 添加边
                    edges.append({
                        'from': from_id,
                        'to': to_id,
                        'weight': round(total_distance, 2),
                        'way_id': way['id'],
                        'road_type': road_type,
                        'path_nodes': path_nodes  # 路径上的所有节点（用于可视化）
                    })
                    edge_set.add(edge_key)

                    # 更新节点度数
                    for node in important_nodes:
                        if node['custom_id'] == from_id:
                            node['degree'] += 1
                        if node['custom_id'] == to_id:
                            node['degree'] += 1

    if verbose:
        print(f"   构建了 {len(edges)} 条边连接重要节点")
    return edges


def build_graph(important_nodes, edges_data, verbose=True):
    """
    构建NetworkX图

    参数:
        important_nodes: 重要节点列表
        edges_data: 边信息列表
        verbose: 是否打印详细信息

    返回:
        G: NetworkX图对象
        filtered_nodes: 过滤后的节点列表（排除孤立节点）
        filtered_edges: 过滤后的边列表
    """
    if verbose:
        print("\n🔍 构建图并检查孤立节点...")

    # 创建NetworkX图
    G = nx.Graph()
    for edge in edges_data:
        G.add_edge(edge['from'], edge['to'], weight=edge['weight'])

    # 找出图中的孤立节点（度数为0的节点）
    isolated_nodes = [node for node, deg in G.degree() if deg == 0]

    if isolated_nodes and verbose:
        print(f"   发现 {len(isolated_nodes)} 个孤立节点: {isolated_nodes}")

    # 从NetworkX图中移除孤立节点
    G.remove_nodes_from(isolated_nodes)

    # 过滤节点和边
    filtered_nodes = [node for node in important_nodes if node['custom_id'] not in isolated_nodes]
    filtered_edges = [edge for edge in edges_data
                      if edge['from'] not in isolated_nodes and edge['to'] not in isolated_nodes]

    if verbose:
        print(f"   排除孤立节点后:")
        print(f"   - 节点总数: {G.number_of_nodes()}")
        print(f"   - 边总数: {G.number_of_edges()}")

    return G, filtered_nodes, filtered_edges


def analyze_graph(G, edges_data, verbose=True):
    """
    分析图的基本信息

    参数:
        G: NetworkX图对象
        edges_data: 边信息列表
        verbose: 是否打印详细信息

    返回:
        stats: 统计信息字典
    """
    if verbose:
        print("\n📊 图统计信息:")

    if G.number_of_nodes() == 0:
        if verbose:
            print("   图为空，没有有效节点和边！")
        return {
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

    degrees = dict(G.degree())
    odd_degree_nodes = [node for node, deg in degrees.items() if deg % 2 == 1]
    weights = [edge['weight'] for edge in edges_data] if edges_data else []

    stats = {
        'node_count': G.number_of_nodes(),
        'edge_count': G.number_of_edges(),
        'is_connected': nx.is_connected(G) if G.number_of_nodes() > 0 else False,
        'components': len(list(nx.connected_components(G))) if G.number_of_nodes() > 0 else 0,
        'min_degree': min(degrees.values()) if degrees else 0,
        'max_degree': max(degrees.values()) if degrees else 0,
        'avg_degree': sum(degrees.values()) / len(degrees) if degrees else 0,
        'odd_degree_nodes': odd_degree_nodes,
        'odd_degree_count': len(odd_degree_nodes),
        'min_weight': min(weights) if weights else 0,
        'max_weight': max(weights) if weights else 0,
        'avg_weight': sum(weights) / len(weights) if weights else 0,
        'total_weight': sum(weights) if weights else 0
    }

    if verbose:
        print(f"   - 节点总数: {stats['node_count']}")
        print(f"   - 边总数: {stats['edge_count']}")
        print(f"   - 是否连通: {'是' if stats['is_connected'] else '否'}")
        if not stats['is_connected'] and G.number_of_nodes() > 0:
            print(f"   - 连通分量数: {stats['components']}")

        print(f"\n📌 度数统计:")
        print(f"   - 最小度数: {stats['min_degree']}")
        print(f"   - 最大度数: {stats['max_degree']}")
        print(f"   - 平均度数: {stats['avg_degree']:.2f}")
        print(f"   - 奇数度节点数: {stats['odd_degree_count']}")

        if stats['odd_degree_nodes']:
            print(f"   - 奇数度节点列表: {stats['odd_degree_nodes']}")

        if weights:
            print(f"\n📌 边权重统计(米):")
            print(f"   - 最短边: {stats['min_weight']:.2f}米")
            print(f"   - 最长边: {stats['max_weight']:.2f}米")
            print(f"   - 平均边长: {stats['avg_weight']:.2f}米")
            print(f"   - 总路程(所有边之和): {stats['total_weight']:.2f}米 ({stats['total_weight'] / 1000:.2f}公里)")

    return stats


def solve_chinese_postman(G, edges_data, junction_data, verbose=True):
    """
    求解中国邮差问题

    参数:
        G: NetworkX图对象
        edges_data: 边信息列表
        junction_data: 节点信息列表
        verbose: 是否打印详细信息

    返回:
        euler_circuit: 欧拉回路列表
        duplicated_paths: 需要重复的路径列表
    """
    if verbose:
        print("\n" + "=" * 60)
        print("🚀 开始求解中国邮差问题")
        print("=" * 60)

    if G.number_of_nodes() == 0:
        if verbose:
            print("❌ 图为空，无法求解")
        return None, None

    # 检查连通性
    if not nx.is_connected(G):
        if verbose:
            print("⚠️ 图不连通，找出最大连通分量")
        components = list(nx.connected_components(G))
        largest = max(components, key=len)
        G = G.subgraph(largest).copy()
        if verbose:
            print(f"   - 使用最大连通分量: {len(largest)}个节点")

        # 过滤数据
        junction_data = [n for n in junction_data if n['custom_id'] in largest]

    # 找出奇数度节点
    odd_degree_nodes = [node for node, deg in G.degree() if deg % 2 == 1]

    if verbose:
        print(f"\n📊 当前图信息:")
        print(f"   - 节点总数: {G.number_of_nodes()}")
        print(f"   - 边总数: {G.number_of_edges()}")
        print(f"   - 奇数度节点数: {len(odd_degree_nodes)}")
        print(f"   - 奇数度节点列表: {odd_degree_nodes}")

    if len(odd_degree_nodes) == 0:
        if verbose:
            print("✅ 图已经是欧拉图")
        try:
            # 直接找欧拉回路
            euler_circuit = list(nx.eulerian_circuit(G))
            total_distance = sum(G[u][v]['weight'] for u, v in euler_circuit)

            if verbose:
                print(f"\n📊 欧拉回路信息:")
                print(f"   - 回路长度: {len(euler_circuit)} 步")
                print(f"   - 总路程: {total_distance:.2f} 米 ({total_distance / 1000:.2f} 公里)")

            return euler_circuit, []
        except Exception as e:
            if verbose:
                print(f"❌ 找欧拉回路失败: {e}")
            return None, None

    if len(odd_degree_nodes) % 2 != 0:
        if verbose:
            print("❌ 奇数度节点数量不是偶数，图无法欧拉化")
        return None, None

    if verbose:
        print(f"\n🔄 第1步: 计算所有奇数度节点间的最短路径...")

    # 预计算所有节点对的最短路径
    if verbose:
        print("   运行Floyd-Warshall算法...")
    dist_dict = dict(nx.all_pairs_dijkstra_path_length(G, weight='weight'))
    path_dict = dict(nx.all_pairs_dijkstra_path(G, weight='weight'))

    # 构建奇数度节点的完全图
    odd_graph = nx.Graph()

    if verbose:
        print(f"   构建奇数度节点完全图 ({len(odd_degree_nodes)}个节点)...")

    pair_count = 0
    total_pairs = len(odd_degree_nodes) * (len(odd_degree_nodes) - 1) // 2

    for u, v in combinations(odd_degree_nodes, 2):
        pair_count += 1
        if verbose and pair_count % 20 == 0:
            print(f"   进度: {pair_count}/{total_pairs}")

        try:
            # 获取最短路径距离
            distance = dist_dict[u][v]
            # 添加边到完全图
            odd_graph.add_edge(u, v, weight=distance)
        except KeyError:
            # 节点间没有路径
            continue

    if odd_graph.number_of_edges() == 0:
        if verbose:
            print("❌ 无法构建奇数度节点的完全图")
        return None, None

    if verbose:
        print(f"\n🔄 第2步: 使用最小权重完美匹配...")

    try:
        # 使用NetworkX的最小权重匹配
        from networkx.algorithms.matching import min_weight_matching

        matching = min_weight_matching(odd_graph, weight='weight')

        if verbose:
            print(f"\n📊 匹配结果 (共{len(matching)}对):")

        # 记录需要重复的路径
        duplicated_paths = []
        total_extra_distance = 0

        for u, v in matching:
            distance = odd_graph[u][v]['weight']
            total_extra_distance += distance

            # 获取完整路径
            path = path_dict[u][v]

            duplicated_paths.append({
                'from': u,
                'to': v,
                'path': path,
                'distance': distance
            })

            if verbose:
                # 打印路径信息
                path_str = ' → '.join([str(x) for x in path])
                print(f"   节点 {u:2d} - 节点 {v:2d}: {distance:8.2f} 米")
                print(f"     路径: {path_str}")

        if verbose:
            print(f"\n🔄 第3步: 构建欧拉图...")

        # 构建MultiGraph支持平行边
        G_euler = nx.MultiGraph()

        # 添加原图的所有边
        edge_count_original = 0
        for u, v, data in G.edges(data=True):
            weight = data['weight']
            G_euler.add_edge(u, v, weight=weight)
            edge_count_original += 1

        if verbose:
            print(f"   已添加原图边: {edge_count_original} 条")

        # 添加重复的路径
        duplicate_edge_count = 0
        for path_info in duplicated_paths:
            path = path_info['path']

            # 沿着路径添加每条边
            for i in range(len(path) - 1):
                n1, n2 = path[i], path[i + 1]

                # 获取这条边的权重
                if G.has_edge(n1, n2):
                    weight = G[n1][n2]['weight']
                elif G.has_edge(n2, n1):
                    weight = G[n2][n1]['weight']
                else:
                    # 不应该发生
                    if verbose:
                        print(f"   ⚠️ 警告: 路径中存在不存在的边 {n1}-{n2}")
                    continue

                # 添加平行边
                G_euler.add_edge(n1, n2, weight=weight)
                duplicate_edge_count += 1

        if verbose:
            print(f"   添加重复边: {duplicate_edge_count} 条")
            print(f"   欧拉图总边数: {G_euler.number_of_edges()} 条")
            print(f"\n🔄 第4步: 寻找欧拉回路...")

        # 找欧拉回路
        try:
            euler_circuit = list(nx.eulerian_circuit(G_euler))

            # 计算总路程
            original_total = sum(data['weight'] for u, v, data in G.edges(data=True))

            # 计算欧拉回路的总路程
            euler_total = 0
            step_count = 0

            # 创建一个边使用计数器
            from collections import Counter
            edge_usage = Counter()

            for u, v in euler_circuit:
                # 获取这条边的权重（取第一个实例）
                if G_euler.has_edge(u, v):
                    # 获取所有平行边的数据
                    edges_data = G_euler.get_edge_data(u, v)
                    # 取第一个key
                    first_key = next(iter(edges_data))
                    weight = edges_data[first_key]['weight']
                    euler_total += weight
                    step_count += 1

                    # 记录这条边被使用
                    edge_key = tuple(sorted([u, v]))
                    edge_usage[edge_key] += 1

            # 计算需要重复的路程
            extra_distance = euler_total - original_total
            extra_ratio = (extra_distance / original_total) * 100 if original_total > 0 else 0

            if verbose:
                print(f"\n✅ 中国邮差问题求解成功!")
                print(f"   - 原图总路程: {original_total:.2f} 米 ({original_total / 1000:.2f} 公里)")
                print(f"   - 邮差最优路线: {euler_total:.2f} 米 ({euler_total / 1000:.2f} 公里)")
                print(f"   - 需要重复走: {extra_distance:.2f} 米")
                print(f"   - 重复比例: {extra_ratio:.1f}%")
                print(f"   - 欧拉回路步数: {step_count} 步")

                # 显示哪些边被重复了
                print(f"\n📊 边使用统计 (被重复的边):")
                repeated_edges = []
                for (u, v), count in edge_usage.items():
                    if count > 1:  # 被重复的边
                        # 获取原始边的权重
                        if G.has_edge(u, v):
                            weight = G[u][v]['weight']
                        else:
                            weight = G[v][u]['weight']
                        repeated_edges.append((u, v, weight, count))

                if repeated_edges:
                    repeated_edges.sort(key=lambda x: x[2], reverse=True)
                    for u, v, weight, count in repeated_edges[:10]:  # 显示前10条
                        print(f"   边 {u:2d}-{v:2d}: 权重={weight:6.2f}米, 走了{count}次")
                    if len(repeated_edges) > 10:
                        print(f"   ... 还有{len(repeated_edges) - 10}条边被重复")
                else:
                    print(f"   没有边被重复（应该是欧拉图）")

            return euler_circuit, duplicated_paths

        except Exception as e:
            if verbose:
                print(f"❌ 找欧拉回路失败: {e}")
                import traceback
                traceback.print_exc()
            return None, None

    except Exception as e:
        if verbose:
            print(f"❌ 最小权重匹配失败: {e}")
            import traceback
            traceback.print_exc()
        return None, None


def save_solution(euler_circuit, duplicated_paths, G, junction_data, output_prefix='chinese_postman'):
    """
    保存求解结果到文件

    参数:
        euler_circuit: 欧拉回路列表
        duplicated_paths: 需要重复的路径列表
        G: 原图对象
        junction_data: 节点数据
        output_prefix: 输出文件前缀
    """
    if not euler_circuit:
        print("\n❌ 无求解结果可保存")
        return

    print("\n💾 正在保存求解结果...")

    # 计算原图总路程
    original_total = sum(data['weight'] for u, v, data in G.edges(data=True))

    # 计算欧拉回路总路程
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

    # 创建节点ID到坐标的映射
    node_coords_map = {}
    for node in junction_data:
        node_coords_map[node['custom_id']] = [node['lat'], node['lon']]  # [纬度, 经度]

    # 构建路径点数组（按顺序）
    path_points = []
    if euler_circuit:
        # 添加起点
        start_node = euler_circuit[0][0]
        path_points.append(node_coords_map[start_node])

        # 按顺序添加路径上的每个点
        for u, v in euler_circuit:
            path_points.append(node_coords_map[v])

    # 保存文本格式的求解结果
    with open(f'{output_prefix}_solution.txt', 'w', encoding='utf-8') as f:
        f.write("=" * 80 + "\n")
        f.write("中国邮差问题求解结果\n")
        f.write("=" * 80 + "\n\n")

        f.write(f"求解时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        f.write("【图的基本信息】\n")
        f.write(f"节点总数: {G.number_of_nodes()}\n")
        f.write(f"边总数: {G.number_of_edges()}\n")
        f.write(f"奇数度节点数: {len([n for n, d in G.degree() if d % 2 == 1])}\n\n")

        f.write("【路程统计】\n")
        f.write(f"原图总路程: {original_total:.2f} 米 ({original_total / 1000:.2f} 公里)\n")
        f.write(f"邮差最优路线: {euler_total:.2f} 米 ({euler_total / 1000:.2f} 公里)\n")
        f.write(f"需要重复走: {extra_distance:.2f} 米\n")
        f.write(f"重复比例: {extra_ratio:.1f}%\n\n")

        if duplicated_paths:
            f.write("【需要重复的路径】\n")
            for i, path_info in enumerate(duplicated_paths, 1):
                f.write(f"\n  路径 {i}: 节点{path_info['from']} → 节点{path_info['to']}\n")
                f.write(f"     距离: {path_info['distance']:.2f} 米\n")
                if path_info['path']:
                    path_str = " → ".join([str(node) for node in path_info['path']])
                    f.write(f"     路径: {path_str}\n")

        f.write("\n【完整欧拉回路（前200步）】\n")
        for i, (u, v) in enumerate(euler_circuit[:200], 1):
            f.write(f"  步骤{i:4d}: 节点{u:3d} → 节点{v:3d}\n")
            if i % 20 == 0:
                f.write("\n")

        if len(euler_circuit) > 200:
            f.write(f"\n  ... 还有 {len(euler_circuit) - 200} 步\n")

        f.write("\n" + "=" * 80 + "\n")

    print(f"✅ 求解结果已保存到 {output_prefix}_solution.txt")

    # 保存路径点为JSON格式（简单数组）
    path_data = {
        "total_distance": round(euler_total, 2),
        "total_distance_km": round(euler_total / 1000, 2),
        "point_count": len(path_points),
        "steps": len(euler_circuit),
        "path_points": path_points  # 格式: [[lat, lng], [lat, lng], ...]
    }

    with open(f'{output_prefix}_path.json', 'w', encoding='utf-8') as f:
        json.dump(path_data, f, ensure_ascii=False, indent=2)

    print(f"✅ 路径点已保存到 {output_prefix}_path.json (包含 {len(path_points)} 个点)")

    # 同时保存一个简化版本（只有点的数组）
    simple_points = path_points
    with open(f'{output_prefix}_points.json', 'w', encoding='utf-8') as f:
        json.dump(simple_points, f, ensure_ascii=False, indent=2)

    print(f"✅ 简化点数组已保存到 {output_prefix}_points.json")