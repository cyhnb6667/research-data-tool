"""PySide6 GUI for 科研数据速算出图 (Research Data Tool)."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import Optional

import matplotlib

matplotlib.use("QtAgg")
from matplotlib import rcParams
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
    QFont,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .core import (
    CsvData,
    column_stats,
    column_values,
    delta_t,
    downsample_xy,
    format_number,
    has_nonpositive,
    hydraulic_power_w,
    kpa_to_pa,
    l_min_to_m3_s,
    m3_s_to_l_min,
    numeric_column_indexes,
    pa_to_kpa,
    parse_csv_text,
    read_csv,
    safe_filename_part,
    stats_to_csv,
    summarize,
    thermal_resistance,
)

rcParams["font.sans-serif"] = [
    "Microsoft YaHei",
    "SimHei",
    "Noto Sans CJK SC",
    "DejaVu Sans",
]
rcParams["axes.unicode_minus"] = False

PREVIEW_ROW_LIMIT = 500
PLOT_POINT_LIMIT = 20000
DATA_SUFFIXES = {".csv", ".tsv", ".txt"}

SAMPLE_CSV_TEXT = """time_s,inlet_C,outlet_C,flow_L_min,pressure_drop_Pa
0,24.8,31.2,2.00,9800
30,24.9,33.5,2.01,9850
60,25.0,35.1,2.00,9900
90,25.1,36.4,1.99,9750
120,25.0,37.3,2.02,10050
150,25.2,38.0,2.00,9950
180,25.1,38.5,2.01,10100
210,25.3,38.9,2.00,10000
240,25.2,39.2,1.98,9700
270,25.4,39.4,2.00,9900
300,25.3,39.5,2.01,10050
330,25.5,39.6,2.00,9950
"""

BASE_STYLESHEET = """
QMainWindow, QWidget { background: #f6f7f9; color: #1f2430; }
QPushButton {
    background: #2563eb; color: white; border: none; border-radius: 6px;
    padding: 6px 14px;
}
QPushButton:hover { background: #1d4ed8; }
QPushButton:disabled { background: #c3cad6; color: #f3f5f8; }
QPushButton#secondary { background: #e5e9f0; color: #1f2430; }
QPushButton#secondary:hover { background: #d7dee9; }
QPushButton#secondary:disabled { background: #eceef2; color: #9aa3b2; }
QComboBox, QLineEdit, QDoubleSpinBox, QListWidget, QTableWidget {
    background: white; border: 1px solid #ccd3df; border-radius: 6px;
    padding: 3px 6px;
}
QTableWidget { alternate-background-color: #f0f3f8; gridline-color: #e1e6ee; }
QHeaderView::section {
    background: #e8edf5; border: none; padding: 5px; font-weight: 600;
}
QGroupBox {
    border: 1px solid #d6dce7; border-radius: 8px; margin-top: 10px;
    padding: 10px 8px 8px 8px; background: white;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px;
    font-weight: 600; }
QTabWidget::pane { border: 1px solid #d6dce7; border-radius: 8px; }
QTabBar::tab { padding: 7px 18px; }
QStatusBar { color: #4b5568; }
"""

DRAG_STYLESHEET = BASE_STYLESHEET + """
QTabWidget::pane { border: 2px dashed #2563eb; }
"""


def make_app_icon() -> QIcon:
    """Draw a simple chart icon at runtime (no binary asset needed)."""
    pixmap = QPixmap(256, 256)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#2563eb"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(8, 8, 240, 240, 44, 44)
    painter.setPen(QPen(QColor("white"), 10))
    painter.drawLine(52, 204, 52, 52)
    painter.drawLine(52, 204, 212, 204)
    painter.setPen(QPen(QColor("#fbbf24"), 13))
    points = [(66, 178), (108, 128), (146, 148), (196, 72)]
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        painter.drawLine(x1, y1, x2, y2)
    painter.setBrush(QColor("white"))
    painter.setPen(Qt.PenStyle.NoPen)
    for x, y in points:
        painter.drawEllipse(x - 11, y - 11, 22, 22)
    painter.end()
    return QIcon(pixmap)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"科研数据速算出图 v{__version__}")
        self.setWindowIcon(make_app_icon())
        self.resize(1240, 800)
        self.setMinimumSize(980, 640)
        self.setAcceptDrops(True)
        self.setStyleSheet(BASE_STYLESHEET)

        self.data: Optional[CsvData] = None
        self.numeric_indexes: list[int] = []
        self.has_plot = False
        self.plot_y_names: list[str] = []
        self.plot_x_name = ""
        self._values_cache: dict[int, list[Optional[float]]] = {}

        tabs = QTabWidget()
        tabs.addTab(self._build_data_tab(), "数据与绘图")
        tabs.addTab(self._build_calc_tab(), "热工速算")
        self.setCentralWidget(tabs)

        help_menu = self.menuBar().addMenu("帮助")
        about_action = help_menu.addAction("关于")
        about_action.triggered.connect(self.show_about)

        self._show_empty_plot()
        self._update_action_states()
        self.statusBar().showMessage(
            "打开或拖入 CSV/TSV/TXT 文件，或点“载入示例数据”先试一试。"
            "所有数据只在本机处理。"
        )

    # ------------------------------------------------------------------
    # Data & plotting tab
    # ------------------------------------------------------------------
    def _build_data_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        open_button = QPushButton("打开数据文件…")
        open_button.clicked.connect(self.open_csv_dialog)
        toolbar.addWidget(open_button)
        sample_button = QPushButton("载入示例数据")
        sample_button.setObjectName("secondary")
        sample_button.clicked.connect(self.load_sample)
        toolbar.addWidget(sample_button)
        self.file_label = QLabel(
            "尚未导入数据：打开文件、把文件拖到窗口里，或载入示例数据。"
        )
        self.file_label.setWordWrap(True)
        toolbar.addWidget(self.file_label, stretch=1)
        about_button = QPushButton("关于")
        about_button.setObjectName("secondary")
        about_button.clicked.connect(self.show_about)
        toolbar.addWidget(about_button)
        layout.addLayout(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)
        self.preview_label = QLabel("数据预览（导入后显示）")
        left_layout.addWidget(self.preview_label)
        self.preview_table = QTableWidget()
        self.preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.preview_table.setAlternatingRowColors(True)
        left_layout.addWidget(self.preview_table, stretch=3)

        stats_header = QHBoxLayout()
        stats_header.addWidget(
            QLabel("数值列统计（标准差为样本标准差，分母 n−1）"), stretch=1
        )
        self.copy_stats_button = QPushButton("复制统计")
        self.copy_stats_button.setObjectName("secondary")
        self.copy_stats_button.clicked.connect(self.copy_stats)
        stats_header.addWidget(self.copy_stats_button)
        self.export_stats_button = QPushButton("导出统计 CSV")
        self.export_stats_button.setObjectName("secondary")
        self.export_stats_button.clicked.connect(self.export_stats)
        stats_header.addWidget(self.export_stats_button)
        left_layout.addLayout(stats_header)

        self.stats_table = QTableWidget()
        self.stats_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.stats_table.setAlternatingRowColors(True)
        self.stats_table.setColumnCount(6)
        self.stats_table.setHorizontalHeaderLabels(
            ["列名", "计数", "最小值", "最大值", "平均值", "样本标准差"]
        )
        header = self.stats_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 6):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        left_layout.addWidget(self.stats_table, stretch=2)
        splitter.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(6)

        axis_row = QHBoxLayout()
        axis_row.setSpacing(6)
        axis_row.addWidget(QLabel("X 轴"))
        self.x_combo = QComboBox()
        self.x_combo.currentIndexChanged.connect(self._refresh_plot_placeholders)
        axis_row.addWidget(self.x_combo, stretch=1)
        axis_row.addWidget(QLabel("图类型"))
        self.chart_combo = QComboBox()
        self.chart_combo.addItems(["折线图", "散点图"])
        axis_row.addWidget(self.chart_combo)
        self.grid_check = QCheckBox("网格")
        self.grid_check.setChecked(True)
        axis_row.addWidget(self.grid_check)
        self.log_x_check = QCheckBox("X 对数")
        axis_row.addWidget(self.log_x_check)
        self.log_y_check = QCheckBox("Y 对数")
        axis_row.addWidget(self.log_y_check)
        right_layout.addLayout(axis_row)

        y_row = QHBoxLayout()
        y_row.setSpacing(6)
        y_label = QLabel("Y 轴（可多选，Ctrl/Shift 点选）")
        y_row.addWidget(y_label)
        self.y_list = QListWidget()
        self.y_list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.y_list.setMaximumHeight(112)
        self.y_list.itemSelectionChanged.connect(self._refresh_plot_placeholders)
        y_row.addWidget(self.y_list, stretch=1)
        right_layout.addLayout(y_row)

        text_row = QHBoxLayout()
        text_row.setSpacing(6)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("图表标题（留空自动生成）")
        text_row.addWidget(self.title_edit, stretch=2)
        self.xlabel_edit = QLineEdit()
        self.xlabel_edit.setPlaceholderText("X 轴标签（留空用列名）")
        text_row.addWidget(self.xlabel_edit, stretch=1)
        self.ylabel_edit = QLineEdit()
        self.ylabel_edit.setPlaceholderText("Y 轴标签（留空用列名）")
        text_row.addWidget(self.ylabel_edit, stretch=1)
        right_layout.addLayout(text_row)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        self.plot_button = QPushButton("绘图")
        self.plot_button.clicked.connect(self.plot)
        button_row.addWidget(self.plot_button)
        self.export_button = QPushButton("导出 PNG（300 dpi）")
        self.export_button.setObjectName("secondary")
        self.export_button.clicked.connect(self.export_png)
        button_row.addWidget(self.export_button)
        right_layout.addLayout(button_row)

        self.figure = Figure(figsize=(6.4, 4.8), dpi=100)
        self.canvas = FigureCanvasQTAgg(self.figure)
        right_layout.addWidget(self.canvas, stretch=1)
        splitter.addWidget(right)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, stretch=1)
        return page

    # ------------------------------------------------------------------
    # Thermal calculation tab
    # ------------------------------------------------------------------
    def _spin(
        self,
        value: float,
        minimum: float,
        maximum: float,
        suffix: str = "",
        decimals: int = 2,
    ) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setValue(value)
        spin.setSuffix(suffix)
        spin.setMinimumWidth(220)
        spin.setMaximumWidth(360)
        return spin

    def _build_calc_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        dt_group = QGroupBox("温差  ΔT = T_hot − T_cold")
        dt_form = QFormLayout(dt_group)
        self.t_hot = self._spin(60.0, -273.15, 10000.0, " °C")
        self.t_cold = self._spin(25.0, -273.15, 10000.0, " °C")
        dt_form.addRow("热端温度 T_hot", self.t_hot)
        dt_form.addRow("冷端温度 T_cold", self.t_cold)
        dt_button = QPushButton("计算温差")
        dt_button.setMaximumWidth(240)
        dt_button.clicked.connect(self.calc_delta_t)
        dt_form.addRow(dt_button)
        self.dt_result = QLabel("ΔT = —")
        dt_form.addRow("结果", self.dt_result)
        layout.addWidget(dt_group)

        r_group = QGroupBox("热阻  R = ΔT / Q")
        r_form = QFormLayout(r_group)
        self.r_delta_t = self._spin(35.0, -10000.0, 10000.0, " K", decimals=3)
        self.r_heat = self._spin(100.0, -1_000_000.0, 1_000_000.0, " W")
        r_form.addRow("温差 ΔT", self.r_delta_t)
        r_form.addRow("热流 Q（须 > 0）", self.r_heat)
        r_button = QPushButton("计算热阻")
        r_button.setMaximumWidth(240)
        r_button.clicked.connect(self.calc_thermal_resistance)
        r_form.addRow(r_button)
        self.r_result = QLabel("R = — K/W")
        r_form.addRow("结果", self.r_result)
        layout.addWidget(r_group)

        p_group = QGroupBox(
            "水力功率  P = Δp · V̇，即 P(W) = Δp(Pa) × 流量(L/min) / 60000"
        )
        p_form = QFormLayout(p_group)
        self.p_delta_p = self._spin(10000.0, -100_000_000.0, 100_000_000.0)
        self.p_pressure_unit = QComboBox()
        self.p_pressure_unit.addItems(["Pa", "kPa"])
        pressure_row = QHBoxLayout()
        pressure_row.addWidget(self.p_delta_p)
        pressure_row.addWidget(self.p_pressure_unit)
        pressure_row.addStretch(1)
        p_form.addRow("压降 Δp", pressure_row)
        self.p_flow = self._spin(2.0, -1_000_000.0, 1_000_000.0, decimals=4)
        self.p_flow_unit = QComboBox()
        self.p_flow_unit.addItems(["L/min", "m³/s"])
        flow_row = QHBoxLayout()
        flow_row.addWidget(self.p_flow)
        flow_row.addWidget(self.p_flow_unit)
        flow_row.addStretch(1)
        p_form.addRow("体积流量 V̇", flow_row)
        self.p_convert_label = QLabel()
        p_form.addRow("单位换算", self.p_convert_label)
        p_button = QPushButton("计算水力功率")
        p_button.setMaximumWidth(240)
        p_button.clicked.connect(self.calc_hydraulic_power)
        p_form.addRow(p_button)
        self.p_result = QLabel("P = — W")
        p_form.addRow("结果", self.p_result)
        layout.addWidget(p_group)

        for widget in (
            self.p_delta_p,
            self.p_flow,
        ):
            widget.valueChanged.connect(self._refresh_conversions)
        self.p_pressure_unit.currentIndexChanged.connect(self._refresh_conversions)
        self.p_flow_unit.currentIndexChanged.connect(self._refresh_conversions)
        self._refresh_conversions()

        layout.addWidget(
            QLabel(
                "说明：温差用 K 与用 °C 表示数值相同；热阻口径为 R = ΔT/Q；"
                "水力功率为理想流体功率，未计泵效率。"
            )
        )
        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # State helpers
    # ------------------------------------------------------------------
    def _update_action_states(self) -> None:
        has_numeric = bool(self.numeric_indexes)
        self.x_combo.setEnabled(has_numeric)
        self.y_list.setEnabled(has_numeric)
        self.chart_combo.setEnabled(has_numeric)
        self.plot_button.setEnabled(has_numeric)
        self.export_button.setEnabled(self.has_plot)
        self.copy_stats_button.setEnabled(has_numeric)
        self.export_stats_button.setEnabled(has_numeric)

    def _show_empty_plot(self) -> None:
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        ax.axis("off")
        ax.text(
            0.5,
            0.55,
            "尚未导入数据",
            ha="center",
            va="center",
            fontsize=16,
            color="#4b5568",
        )
        ax.text(
            0.5,
            0.42,
            "打开或拖入 CSV / TSV / TXT 文件，\n或点左上角“载入示例数据”先试一试",
            ha="center",
            va="center",
            fontsize=11,
            color="#7a8499",
        )
        self.canvas.draw()

    def _selected_y_indexes(self) -> list[int]:
        return [int(item.data(Qt.ItemDataRole.UserRole)) for item in self.y_list.selectedItems()]

    def _refresh_plot_placeholders(self) -> None:
        if self.data is None or self.x_combo.count() == 0:
            return
        x_name = self.data.headers[int(self.x_combo.currentData())]
        y_names = [self.data.headers[i] for i in self._selected_y_indexes()]
        self.xlabel_edit.setPlaceholderText(f"X 轴标签（留空用 {x_name}）")
        y_hint = "、".join(y_names) if y_names else "列名"
        self.ylabel_edit.setPlaceholderText(f"Y 轴标签（留空用 {y_hint}）")
        title_hint = f"{'、'.join(y_names)} vs {x_name}" if y_names else "自动生成"
        self.title_edit.setPlaceholderText(f"图表标题（留空用 {title_hint}）")

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            "关于",
            f"科研数据速算出图 v{__version__}\n\n"
            "CSV/TSV/TXT 数据统计、绘图导出与热工速算工具。\n"
            "所有数据只在本机处理，不联网、不上传。\n\n"
            "开源许可：MIT\n"
            "项目主页：github.com/cyhnb6667/research-data-tool",
        )

    # ------------------------------------------------------------------
    # Data loading
    # ------------------------------------------------------------------
    def open_csv_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开数据文件",
            "",
            "数据文件 (*.csv *.tsv *.txt);;所有文件 (*)",
        )
        if path:
            self.load_path(Path(path))

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            self.setStyleSheet(DRAG_STYLESHEET)
            self.statusBar().showMessage("松开鼠标即可导入这个文件。")
            event.acceptProposedAction()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:  # noqa: N802
        self.setStyleSheet(BASE_STYLESHEET)

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        self.setStyleSheet(BASE_STYLESHEET)
        urls = event.mimeData().urls()
        if urls:
            self.load_path(Path(urls[0].toLocalFile()))

    def load_sample(self) -> None:
        try:
            data = parse_csv_text(SAMPLE_CSV_TEXT)
        except ValueError as exc:  # pragma: no cover - embedded data is valid
            QMessageBox.warning(self, "示例数据有误", str(exc))
            return
        self._apply_data(data, "示例数据（合成数据，仅供试用）")

    def load_path(self, path: Path) -> None:
        if path.suffix.lower() not in DATA_SUFFIXES:
            answer = QMessageBox.question(
                self,
                "文件类型提醒",
                f"“{path.name}”不是常见的 .csv/.tsv/.txt 数据文件，"
                "仍要尝试按文本表格读取吗？",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            data = read_csv(path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(
                self,
                "读取失败",
                f"无法读取“{path.name}”：{exc}\n"
                "请确认文件存在，且内容是文本表格（CSV/TSV/TXT）。",
            )
            return
        self._apply_data(data, path.name)

    def _cached_values(self, index: int) -> list[Optional[float]]:
        if index not in self._values_cache and self.data is not None:
            self._values_cache[index] = column_values(self.data, index)
        return self._values_cache.get(index, [])

    def _apply_data(self, data: CsvData, display_name: str) -> None:
        self.data = data
        self._values_cache = {}
        self.numeric_indexes = numeric_column_indexes(data)
        self.has_plot = False
        self._show_empty_plot()

        delimiter_name = {
            ",": "逗号",
            ";": "分号",
            "\t": "制表符",
            "whitespace": "空格",
        }.get(data.delimiter, repr(data.delimiter))
        self.file_label.setText(
            f"{display_name}：{data.row_count} 行 × {data.column_count} 列，"
            f"缺失单元格 {data.missing_count} 个，编码 {data.encoding}，"
            f"分隔符 {delimiter_name}"
        )
        self._fill_preview(data)
        self._fill_stats(data)
        self._fill_axis_controls(data)
        self._update_action_states()
        self._refresh_plot_placeholders()

        if data.row_count == 0:
            QMessageBox.information(
                self, "没有数据行", "文件只有表头、没有数据行，无法统计和绘图。"
            )
            self.statusBar().showMessage("文件只有表头，没有数据行。")
        elif not self.numeric_indexes:
            QMessageBox.information(
                self,
                "没有数值列",
                "已导入文件，但没有识别到数值列。\n"
                "请确认数据列是数字（可含科学计数法），文本列不会参与统计和绘图。",
            )
            self.statusBar().showMessage("已导入，但没有可统计/绘图的数值列。")
        elif data.row_count == 1:
            self.statusBar().showMessage(
                "只有 1 行数据：可以绘图，样本标准差显示为 —。"
            )
        else:
            self.statusBar().showMessage(
                f"已识别 {len(self.numeric_indexes)} 个数值列。"
                "选择 X 轴和至少一条 Y 曲线后点“绘图”。"
            )

    def _fill_preview(self, data: CsvData) -> None:
        shown = min(len(data.rows), PREVIEW_ROW_LIMIT)
        self.preview_label.setText(
            f"数据预览（显示前 {shown} / 共 {len(data.rows)} 行）"
        )
        self.preview_table.clear()
        self.preview_table.setColumnCount(len(data.headers))
        self.preview_table.setHorizontalHeaderLabels(data.headers)
        self.preview_table.setRowCount(shown)
        for r in range(shown):
            for c, cell in enumerate(data.rows[r]):
                self.preview_table.setItem(r, c, QTableWidgetItem(cell))
        self.preview_table.resizeColumnsToContents()
        for col in range(len(data.headers)):
            if self.preview_table.columnWidth(col) > 220:
                self.preview_table.setColumnWidth(col, 220)

    def _fill_stats(self, data: CsvData) -> None:
        pairs = [
            (data.headers[index], summarize(self._cached_values(index)))
            for index in self.numeric_indexes
        ]
        self.stats_table.setRowCount(len(pairs))
        for row, (name, stats) in enumerate(pairs):
            values = [
                name,
                str(stats.count) if stats else "0",
                format_number(stats.minimum if stats else None),
                format_number(stats.maximum if stats else None),
                format_number(stats.mean if stats else None),
                format_number(stats.stdev if stats else None),
            ]
            for col, text in enumerate(values):
                self.stats_table.setItem(row, col, QTableWidgetItem(text))

    def _fill_axis_controls(self, data: CsvData) -> None:
        self.x_combo.clear()
        self.y_list.clear()
        for index in self.numeric_indexes:
            self.x_combo.addItem(data.headers[index], index)
            item = QListWidgetItem(data.headers[index])
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.y_list.addItem(item)
        if len(self.numeric_indexes) >= 2:
            self.x_combo.setCurrentIndex(0)
            self.y_list.item(1).setSelected(True)
        elif len(self.numeric_indexes) == 1:
            self.x_combo.setCurrentIndex(0)
            self.y_list.item(0).setSelected(True)

    # ------------------------------------------------------------------
    # Statistics copy/export
    # ------------------------------------------------------------------
    def _stats_csv_text(self) -> Optional[str]:
        if self.data is None or not self.numeric_indexes:
            QMessageBox.information(self, "还没有统计结果", "请先导入含数值列的数据。")
            return None
        return stats_to_csv(column_stats(self.data, self.numeric_indexes))

    def copy_stats(self) -> None:
        text = self._stats_csv_text()
        if text is None:
            return
        QApplication.clipboard().setText(text)
        self.statusBar().showMessage("统计结果已复制，可直接粘贴到 Excel。")

    def export_stats(self) -> None:
        text = self._stats_csv_text()
        if text is None:
            return
        default_name = f"statistics_{date.today().isoformat()}.csv"
        path, _ = QFileDialog.getSaveFileName(
            self, "导出统计 CSV", default_name, "CSV 文件 (*.csv)"
        )
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            # utf-8-sig so Excel on Windows shows Chinese correctly.
            Path(path).write_text(text, encoding="utf-8-sig")
        except OSError as exc:
            QMessageBox.warning(
                self, "导出失败", f"无法写入该位置：{exc}\n请换一个文件夹再试。"
            )
            return
        self.statusBar().showMessage(f"统计结果已导出：{path}")

    # ------------------------------------------------------------------
    # Plotting
    # ------------------------------------------------------------------
    def plot(self) -> None:
        if self.data is None:
            QMessageBox.information(self, "还没有数据", "请先导入数据文件或载入示例数据。")
            return
        if not self.numeric_indexes:
            QMessageBox.warning(self, "没有数值列", "该文件没有可绘图的数值列。")
            return
        x_index = int(self.x_combo.currentData())
        y_indexes = self._selected_y_indexes()
        if not y_indexes:
            QMessageBox.information(
                self, "请选择 Y 轴", "请在 Y 轴列表里至少选一列（可多选对比）。"
            )
            return
        if x_index in y_indexes:
            QMessageBox.information(
                self,
                "X/Y 不能同列",
                "X 轴和 Y 轴选了同一列，画出来只是一条对角线。"
                "请把 Y 轴换成其他列。",
            )
            return

        series: list[tuple[str, list[float], list[float]]] = []
        sampled_any = False
        x_values = self._cached_values(x_index)
        for y_index in y_indexes:
            y_values = self._cached_values(y_index)
            pairs = [
                (x, y)
                for x, y in zip(x_values, y_values)
                if x is not None and y is not None
            ]
            xs = [pair[0] for pair in pairs]
            ys = [pair[1] for pair in pairs]
            if not xs:
                continue
            xs, ys, sampled = downsample_xy(xs, ys, PLOT_POINT_LIMIT)
            sampled_any = sampled_any or sampled
            series.append((self.data.headers[y_index], xs, ys))
        if not series:
            QMessageBox.warning(
                self, "没有可绘图数据", "所选列没有同时为数值的数据行。"
            )
            return

        if self.log_x_check.isChecked() and any(
            has_nonpositive(xs) for _, xs, _ in series
        ):
            QMessageBox.warning(
                self,
                "X 对数坐标不可用",
                "X 轴数据含有 0 或负数，不能使用对数坐标。"
                "请取消“X 对数”，或先清理数据。",
            )
            return
        if self.log_y_check.isChecked() and any(
            has_nonpositive(ys) for _, _, ys in series
        ):
            QMessageBox.warning(
                self,
                "Y 对数坐标不可用",
                "Y 轴数据含有 0 或负数，不能使用对数坐标。"
                "请取消“Y 对数”，或先清理数据。",
            )
            return

        self.figure.clear()
        ax = self.figure.add_subplot(111)
        is_scatter = self.chart_combo.currentText() == "散点图"
        total_points = 0
        for name, xs, ys in series:
            total_points += len(xs)
            if is_scatter:
                ax.scatter(xs, ys, s=26, label=name)
            else:
                ax.plot(xs, ys, marker="o", markersize=3.2, linewidth=1.4, label=name)
        if self.log_x_check.isChecked():
            ax.set_xscale("log")
        if self.log_y_check.isChecked():
            ax.set_yscale("log")
        x_name = self.data.headers[x_index]
        y_names = [name for name, _, _ in series]
        ax.set_xlabel(self.xlabel_edit.text().strip() or x_name)
        ax.set_ylabel(self.ylabel_edit.text().strip() or "、".join(y_names))
        ax.set_title(
            self.title_edit.text().strip() or f"{'、'.join(y_names)} vs {x_name}"
        )
        ax.grid(self.grid_check.isChecked(), alpha=0.3)
        ax.legend(loc="best", framealpha=0.9)
        self.figure.tight_layout()
        self.canvas.draw()
        self.has_plot = True
        self.plot_x_name = x_name
        self.plot_y_names = y_names
        self._update_action_states()
        note = "（数据量大，绘图已抽样，统计仍按全部数据计算）" if sampled_any else ""
        self.statusBar().showMessage(
            f"已绘制 {len(series)} 条曲线、共 {total_points} 个点。{note}"
        )

    def export_png(self) -> None:
        if not self.has_plot:
            QMessageBox.information(self, "还没有图", "请先点“绘图”，再导出 PNG。")
            return
        y_part = safe_filename_part("_".join(self.plot_y_names))
        x_part = safe_filename_part(self.plot_x_name)
        default_name = f"{y_part}_vs_{x_part}_{date.today().isoformat()}.png"
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 PNG", default_name, "PNG 图片 (*.png)"
        )
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        try:
            self.figure.savefig(path, dpi=300, bbox_inches="tight")
        except (OSError, ValueError) as exc:
            QMessageBox.warning(
                self, "导出失败", f"无法写入该位置：{exc}\n请换一个文件夹再试。"
            )
            return
        self.statusBar().showMessage(f"已导出 300 dpi PNG：{path}")

    # ------------------------------------------------------------------
    # Calculations
    # ------------------------------------------------------------------
    def calc_delta_t(self) -> None:
        result = delta_t(self.t_hot.value(), self.t_cold.value())
        self.dt_result.setText(f"ΔT = {format_number(result)} K")
        self.r_delta_t.setValue(result)
        self.statusBar().showMessage("温差已计算，并已填入下方热阻的 ΔT。")

    def calc_thermal_resistance(self) -> None:
        try:
            result = thermal_resistance(self.r_delta_t.value(), self.r_heat.value())
        except ValueError as exc:
            QMessageBox.warning(self, "输入有误", str(exc))
            return
        self.r_result.setText(f"R = {format_number(result)} K/W")

    def _pressure_pa(self) -> float:
        value = self.p_delta_p.value()
        return kpa_to_pa(value) if self.p_pressure_unit.currentText() == "kPa" else value

    def _flow_l_min(self) -> float:
        value = self.p_flow.value()
        return m3_s_to_l_min(value) if self.p_flow_unit.currentText() == "m³/s" else value

    def _refresh_conversions(self) -> None:
        self.p_delta_p.setDecimals(
            4 if self.p_pressure_unit.currentText() == "kPa" else 1
        )
        self.p_flow.setDecimals(
            8 if self.p_flow_unit.currentText() == "m³/s" else 4
        )
        pressure_pa = self._pressure_pa()
        flow_l_min = self._flow_l_min()
        self.p_convert_label.setText(
            f"Δp = {format_number(pressure_pa)} Pa"
            f" = {format_number(pa_to_kpa(pressure_pa))} kPa；"
            f"流量 = {format_number(flow_l_min)} L/min"
            f" = {format_number(l_min_to_m3_s(flow_l_min))} m³/s"
        )

    def calc_hydraulic_power(self) -> None:
        try:
            result = hydraulic_power_w(self._pressure_pa(), self._flow_l_min())
        except ValueError as exc:
            QMessageBox.warning(self, "输入有误", str(exc))
            return
        self.p_result.setText(f"P = {format_number(result)} W")


def main(argv: Optional[list[str]] = None) -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("科研数据速算出图")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(make_app_icon())
    font = QFont()
    font.setFamilies(
        ["Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC", "Sans Serif"]
    )
    font.setPointSize(10)
    app.setFont(font)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
