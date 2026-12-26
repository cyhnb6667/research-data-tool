"""GUI smoke tests. Skipped automatically when PySide6 is unavailable."""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

try:
    from PySide6.QtWidgets import QApplication, QMessageBox

    from research_data_tool.app import MainWindow

    HAS_QT = True
except ImportError:  # pragma: no cover
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 not installed")
class GuiSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.messages = []
        # Record modal dialogs instead of blocking on them.
        QMessageBox.information = staticmethod(
            lambda *args, **kwargs: cls.messages.append(args[1] if len(args) > 1 else "")
        )
        QMessageBox.warning = staticmethod(
            lambda *args, **kwargs: cls.messages.append(args[1] if len(args) > 1 else "")
        )

    def setUp(self):
        self.messages.clear()
        self.window = MainWindow()

    def tearDown(self):
        self.window.close()

    def test_empty_state_buttons_disabled(self):
        self.assertFalse(self.window.plot_button.isEnabled())
        self.assertFalse(self.window.export_button.isEnabled())
        self.assertFalse(self.window.copy_stats_button.isEnabled())

    def test_load_sample_and_plot_multi_y(self):
        self.window.load_sample()
        self.assertEqual(self.window.stats_table.rowCount(), 5)
        self.assertTrue(self.window.plot_button.isEnabled())
        self.assertFalse(self.window.export_button.isEnabled())
        # Select inlet + outlet as two Y curves.
        self.window.y_list.item(1).setSelected(True)
        self.window.y_list.item(2).setSelected(True)
        self.window.plot()
        self.assertTrue(self.window.has_plot)
        self.assertTrue(self.window.export_button.isEnabled())
        self.assertEqual(len(self.window.plot_y_names), 2)

    def test_same_x_y_column_prompted(self):
        self.window.load_sample()
        for i in range(self.window.y_list.count()):
            self.window.y_list.item(i).setSelected(i == 0)
        self.window.x_combo.setCurrentIndex(0)
        self.window.plot()
        self.assertFalse(self.window.has_plot)
        self.assertIn("X/Y 不能同列", self.messages)

    def test_log_axis_nonpositive_prompted(self):
        from research_data_tool.core import parse_csv_text

        data = parse_csv_text("x,y\n0,1\n1,2\n2,3\n")
        self.window._apply_data(data, "test")
        self.window.log_x_check.setChecked(True)
        self.window.plot()
        self.assertFalse(self.window.has_plot)
        self.assertIn("X 对数坐标不可用", self.messages)

    def test_no_numeric_columns_prompted(self):
        from research_data_tool.core import parse_csv_text

        data = parse_csv_text("name,city\na,beijing\nb,shanghai\n")
        self.window._apply_data(data, "test")
        self.assertFalse(self.window.plot_button.isEnabled())
        self.assertIn("没有数值列", self.messages)

    def test_calculations_and_unit_conversion(self):
        self.window.t_hot.setValue(60.0)
        self.window.t_cold.setValue(25.0)
        self.window.calc_delta_t()
        self.assertIn("35", self.window.dt_result.text())
        self.window.r_heat.setValue(100.0)
        self.window.calc_thermal_resistance()
        self.assertIn("0.35", self.window.r_result.text())
        # 10 kPa, 2 L/min -> 10000 Pa * 2 / 60000 = 0.333... W
        self.window.p_pressure_unit.setCurrentText("kPa")
        self.window.p_delta_p.setValue(10.0)
        self.window.p_flow_unit.setCurrentText("L/min")
        self.window.p_flow.setValue(2.0)
        self.window.calc_hydraulic_power()
        self.assertIn("0.333333", self.window.p_result.text())
        # Negative pressure is rejected with a Chinese prompt, no crash.
        self.window.p_delta_p.setValue(-5.0)
        self.window.calc_hydraulic_power()
        self.assertIn("输入有误", self.messages)

    def test_stats_csv_text(self):
        self.window.load_sample()
        text = self.window._stats_csv_text()
        self.assertIsNotNone(text)
        self.assertIn("样本标准差", text)
        self.assertIn("outlet_C", text)


if __name__ == "__main__":
    unittest.main()
