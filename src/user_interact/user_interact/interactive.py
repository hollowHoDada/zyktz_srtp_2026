"""
交互式地图绘制模块
用于手动绘制矩形获取坐标，并可展示求解结果，可作为模块导入
"""

import sys
import json
from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QPushButton,
                             QTextEdit, QHBoxLayout, QMessageBox, QLabel,
                             QDialog, QDialogButtonBox, QTabWidget)
from PyQt5.QtCore import QObject, pyqtSlot
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEnginePage
from PyQt5.QtWebChannel import QWebChannel
from PyQt5.QtGui import QFont


class Bridge(QObject):
    """Python 和 JavaScript 通信的桥梁类"""

    def __init__(self, window):
        super().__init__()
        self.window = window

    @pyqtSlot('QVariant')
    def receiveCoordinates(self, points):
        """接收从JavaScript传来的坐标"""
        self.window.updateCoordinates(points)


class MapDialog(QDialog):
    """地图绘制和结果展示对话框"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.coordinates = []  # 存储获取到的坐标
        self.result_map_html = None  # 存储结果地图的HTML
        self.result_data = None  # 存储结果数据
        self.initUI()

    def initUI(self):
        self.setWindowTitle("中国邮差问题求解系统 - 地图绘制")
        self.setGeometry(100, 100, 1400, 900)
        self.setModal(True)

        # 主布局
        main_layout = QVBoxLayout(self)

        # 创建标签页
        self.tab_widget = QTabWidget()

        # 创建绘制标签页
        self.draw_tab = QWidget()
        self.initDrawTab()
        self.tab_widget.addTab(self.draw_tab, "✏️ 绘制区域")

        # 创建结果标签页
        self.result_tab = QWidget()
        self.initResultTab()
        self.tab_widget.addTab(self.result_tab, "📊 求解结果")

        main_layout.addWidget(self.tab_widget)

    def initDrawTab(self):
        """初始化绘制标签页"""
        layout = QHBoxLayout(self.draw_tab)

        # 左侧控制面板
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_panel.setMaximumWidth(350)

        # 标题
        title_label = QLabel("🎯 绘制研究区域")
        title_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #1890ff; margin: 10px 0;")
        left_layout.addWidget(title_label)

        # 按钮
        self.draw_btn = QPushButton("开始绘制矩形")
        self.draw_btn.setStyleSheet("""
            QPushButton {
                background-color: #1890ff;
                color: white;
                padding: 10px;
                font-size: 14px;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #40a9ff;
            }
            QPushButton:pressed {
                background-color: #096dd9;
            }
        """)
        self.draw_btn.clicked.connect(self.startDrawing)
        left_layout.addWidget(self.draw_btn)

        self.clear_btn = QPushButton("清除矩形")
        self.clear_btn.setStyleSheet("""
            QPushButton {
                background-color: #ff4d4f;
                color: white;
                padding: 10px;
                font-size: 14px;
                border: none;
                border-radius: 4px;
                margin-top: 5px;
            }
            QPushButton:hover {
                background-color: #ff7875;
            }
        """)
        self.clear_btn.clicked.connect(self.clearRectangle)
        left_layout.addWidget(self.clear_btn)

        self.copy_btn = QPushButton("复制坐标到剪贴板")
        self.copy_btn.setStyleSheet("""
            QPushButton {
                background-color: #52c41a;
                color: white;
                padding: 10px;
                font-size: 14px;
                border: none;
                border-radius: 4px;
                margin-top: 5px;
            }
            QPushButton:hover {
                background-color: #73d13d;
            }
        """)
        self.copy_btn.clicked.connect(self.copyCoordinates)
        left_layout.addWidget(self.copy_btn)

        # 确认按钮
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        left_layout.addWidget(button_box)

        # 坐标显示区域
        left_layout.addWidget(QLabel("<b>顺时针坐标：</b>"))
        self.coord_text = QTextEdit()
        self.coord_text.setFont(QFont("Courier New", 10))
        self.coord_text.setReadOnly(True)
        self.coord_text.setMinimumHeight(400)
        left_layout.addWidget(self.coord_text)

        # 使用说明
        instructions = """
        <b>使用说明：</b><br>
        1. 点击"开始绘制矩形"按钮<br>
        2. 在地图上拖拽鼠标绘制矩形<br>
        3. 松开鼠标后自动获取坐标<br>
        4. 点击"确定"开始求解<br>
        <br>
        <b>坐标顺序：</b><br>
        • 西南角（左下）<br>
        • 东南角（右下）<br>
        • 东北角（右上）<br>
        • 西北角（左上）<br>
        <br>
        <b style='color:green'>✓ 使用高德地图瓦片</b>
        """
        left_layout.addWidget(QLabel(instructions))
        left_layout.addStretch()

        # 右侧地图显示
        self.web_view = QWebEngineView()
        self.web_page = QWebEnginePage()
        self.web_view.setPage(self.web_page)

        layout.addWidget(left_panel)
        layout.addWidget(self.web_view, 1)

        # 设置通信桥梁
        self.setupWebChannel()

        # 加载地图
        self.loadMap()

    def initResultTab(self):
        """初始化结果展示标签页"""
        layout = QHBoxLayout(self.result_tab)

        # 左侧信息面板
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_panel.setMaximumWidth(350)

        # 标题
        title_label = QLabel("📊 求解结果信息")
        title_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #52c41a; margin: 10px 0;")
        left_layout.addWidget(title_label)

        # 结果信息显示
        self.result_text = QTextEdit()
        self.result_text.setFont(QFont("Courier New", 10))
        self.result_text.setReadOnly(True)
        self.result_text.setMinimumHeight(600)
        left_layout.addWidget(self.result_text)

        # 按钮
        self.save_btn = QPushButton("保存结果到文件")
        self.save_btn.setStyleSheet("""
            QPushButton {
                background-color: #722ed1;
                color: white;
                padding: 10px;
                font-size: 14px;
                border: none;
                border-radius: 4px;
                margin-top: 10px;
            }
            QPushButton:hover {
                background-color: #9254de;
            }
        """)
        self.save_btn.clicked.connect(self.saveResults)
        left_layout.addWidget(self.save_btn)

        self.back_btn = QPushButton("返回绘制")
        self.back_btn.setStyleSheet("""
            QPushButton {
                background-color: #fa8c16;
                color: white;
                padding: 10px;
                font-size: 14px;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #ffa940;
            }
        """)
        self.back_btn.clicked.connect(lambda: self.tab_widget.setCurrentIndex(0))
        left_layout.addWidget(self.back_btn)

        left_layout.addStretch()

        # 右侧结果地图显示
        self.result_web_view = QWebEngineView()
        self.result_web_page = QWebEnginePage()
        self.result_web_view.setPage(self.result_web_page)

        layout.addWidget(left_panel)
        layout.addWidget(self.result_web_view, 1)

    def setupWebChannel(self):
        """设置Python和JavaScript的通信通道"""
        self.channel = QWebChannel()
        self.bridge = Bridge(self)
        self.channel.registerObject('bridge', self.bridge)
        self.web_page.setWebChannel(self.channel)

    def loadMap(self):
        """加载地图"""
        html = self.generateMapHTML()
        self.web_view.setHtml(html)

    def generateMapHTML(self):
        """生成包含地图的HTML"""
        html = """
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
            <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet.draw/1.0.4/leaflet.draw.css" />
            <style>
                body, html { 
                    margin: 0; 
                    padding: 0; 
                    width: 100%; 
                    height: 100%; 
                    overflow: hidden; 
                }
                #map { 
                    width: 100%; 
                    height: 100%; 
                    background-color: #f0f0f0;
                }
                .leaflet-control-attribution {
                    font-size: 10px;
                    background: rgba(255,255,255,0.8);
                }
            </style>
            <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
            <script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet.draw/1.0.4/leaflet.draw.js"></script>
            <script src="qrc:///qtwebchannel/qwebchannel.js"></script>
        </head>
        <body>
            <div id="map"></div>
            <script>
                var map;
                var drawnItems;
                var bridge;
                var drawControl;

                function initMap() {
                    // 创建地图实例
                    map = L.map('map', {
                        center: [39.90923, 116.397428],
                        zoom: 13,
                        zoomControl: true
                    });

                    // 使用高德地图瓦片
                    L.tileLayer('https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}', {
                        attribution: '© 高德地图',
                        subdomains: ['01', '02', '03', '04'],
                        maxZoom: 18,
                        minZoom: 3
                    }).addTo(map);

                    // 初始化绘制图层
                    drawnItems = new L.FeatureGroup();
                    map.addLayer(drawnItems);

                    // 配置绘制控件
                    var drawOptions = {
                        edit: { 
                            featureGroup: drawnItems,
                            edit: false,
                            remove: true
                        },
                        draw: { 
                            rectangle: {
                                shapeOptions: {
                                    color: '#00b0ff',
                                    weight: 3,
                                    fillOpacity: 0.2
                                }
                            },
                            polygon: false,
                            polyline: false,
                            circle: false,
                            marker: false,
                            circlemarker: false
                        }
                    };

                    // 添加绘制控件
                    drawControl = new L.Control.Draw(drawOptions);
                    map.addControl(drawControl);

                    // 监听绘制完成事件
                    map.on('draw:created', function(e) {
                        var layer = e.layer;
                        drawnItems.clearLayers();
                        drawnItems.addLayer(layer);

                        if (layer instanceof L.Rectangle) {
                            var bounds = layer.getBounds();
                            var southWest = bounds.getSouthWest();
                            var northEast = bounds.getNorthEast();

                            // 计算四个角坐标 [经度, 纬度]
                            var points = [
                                [southWest.lng, southWest.lat],  // 西南
                                [northEast.lng, southWest.lat],  // 东南
                                [northEast.lng, northEast.lat],  // 东北
                                [southWest.lng, northEast.lat]   // 西北
                            ];

                            // 通过WebChannel发送到Python
                            if (bridge) {
                                bridge.receiveCoordinates(points);
                            }
                        }
                    });

                    // 监听删除事件
                    map.on('draw:deleted', function() {
                        if (bridge) {
                            bridge.receiveCoordinates([]);
                        }
                    });

                    console.log('地图初始化完成');
                }

                // 初始化WebChannel
                new QWebChannel(qt.webChannelTransport, function(channel) {
                    bridge = channel.objects.bridge;
                    console.log('WebChannel连接成功');
                });

                // 页面加载完成后初始化地图
                window.onload = function() {
                    initMap();
                };

                // 开始绘制矩形
                function startDraw() {
                    console.log('开始绘制矩形');
                    if (!map) {
                        console.log('地图未初始化');
                        return;
                    }

                    if (drawControl) {
                        var drawToolbar = drawControl._toolbars.draw;
                        if (drawToolbar) {
                            drawToolbar._modes.rectangle.handler.enable();
                            console.log('矩形绘制模式已启用');
                        } else {
                            var drawButtons = document.querySelectorAll('.leaflet-draw-draw-rectangle');
                            if (drawButtons.length > 0) {
                                drawButtons[0].click();
                                console.log('通过模拟点击启用绘制');
                            }
                        }
                    }
                }

                // 清除矩形
                function clearRect() {
                    console.log('清除矩形');
                    if (drawnItems) {
                        drawnItems.clearLayers();
                        if (bridge) {
                            bridge.receiveCoordinates([]);
                        }
                    }
                }
            </script>
        </body>
        </html>
        """
        return html

    def startDrawing(self):
        """开始绘制"""
        self.web_page.runJavaScript("startDraw();")

    def clearRectangle(self):
        """清除矩形"""
        self.web_page.runJavaScript("clearRect();")
        self.coord_text.clear()
        self.coordinates = []

    def copyCoordinates(self):
        """复制坐标到剪贴板"""
        text = self.coord_text.toPlainText()
        if text and text != "暂无坐标":
            clipboard = QApplication.clipboard()
            clipboard.setText(text)
            QMessageBox.information(self, "提示", "坐标已复制到剪贴板！")
        else:
            QMessageBox.warning(self, "提示", "没有可复制的坐标！")

    def updateCoordinates(self, points):
        """更新坐标显示"""
        if not points or len(points) == 0:
            self.coord_text.setText("暂无坐标")
            self.coordinates = []
            return

        # 保存为 [纬度, 经度] 格式
        self.coordinates = [[point[1], point[0]] for point in points]

        text = "顺时针四个点坐标：\n"
        text += "=" * 70 + "\n\n"

        names = ["1. 西南角 (左下)", "2. 东南角 (右下)", "3. 东北角 (右上)", "4. 西北角 (左上)"]

        for name, point in zip(names, points):
            text += f"{name}\n"
            text += f"   经度: {point[0]:.8f}\n"
            text += f"   纬度: {point[1]:.8f}\n\n"

        text += "=" * 70 + "\n"
        text += "JSON格式:\n"
        text += json.dumps(self.coordinates, indent=2, ensure_ascii=False)

        self.coord_text.setText(text)

    def getCoordinates(self):
        """获取坐标（在对话框关闭后调用）"""
        return self.coordinates

    def showResults(self, map_html, result_text):
        """
        显示求解结果

        参数:
            map_html: 结果地图的HTML字符串
            result_text: 结果信息的文本
        """
        print("正在显示结果...")
        self.result_map_html = map_html
        self.result_data = result_text

        # 更新结果地图
        self.result_web_view.setHtml(map_html)

        # 更新结果文本
        self.result_text.setText(result_text)

        # 切换到结果标签页
        self.tab_widget.setCurrentIndex(1)

        # 更新窗口标题
        self.setWindowTitle("中国邮差问题求解系统 - 求解结果")
        print("结果已显示")

    def saveResults(self):
        """保存结果到文件"""
        try:
            if self.result_map_html:
                # 保存地图
                with open('chinese_postman_result_map.html', 'w', encoding='utf-8') as f:
                    f.write(self.result_map_html)

                # 保存文本结果
                if self.result_data:
                    with open('chinese_postman_result.txt', 'w', encoding='utf-8') as f:
                        f.write(self.result_data)

                QMessageBox.information(self, "提示",
                                        "结果已保存到文件！\n- chinese_postman_result_map.html\n- chinese_postman_result.txt")
            else:
                QMessageBox.warning(self, "提示", "没有可保存的结果！")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存文件时出错：{str(e)}")


def get_polygon_points():
    """
    主函数调用的接口
    显示交互式地图对话框，让用户绘制矩形，返回四个顶点坐标

    返回:
        list: 四个点的列表，每个点为 [纬度, 经度]，按顺时针顺序
              如果用户取消或没有绘制，返回空列表
    """
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)

    dialog = MapDialog()
    result = dialog.exec_()

    if result == QDialog.Accepted:
        return dialog.getCoordinates()
    else:
        return []