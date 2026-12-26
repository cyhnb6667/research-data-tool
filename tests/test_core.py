"""Unit tests for the pure-logic core (no GUI required)."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from research_data_tool.core import (
    column_stats,
    delta_t,
    downsample_xy,
    has_nonpositive,
    hydraulic_power_w,
    kpa_to_pa,
    l_min_to_m3_s,
    m3_s_to_l_min,
    numeric_column_indexes,
    pa_to_kpa,
    paired_xy,
    parse_csv_text,
    parse_float,
    read_csv,
    safe_filename_part,
    stats_to_csv,
    summarize,
    thermal_resistance,
)


def write_temp(content: bytes, suffix: str = ".csv") -> Path:
    handle = tempfile.NamedTemporaryFile(mode="wb", suffix=suffix, delete=False)
    handle.write(content)
    handle.close()
    return Path(handle.name)


class CsvReadingTest(unittest.TestCase):
    def test_utf8_comma(self):
        path = write_temp("time_s,temp_C,label\n0,25.0,a\n1,26.5,b\n".encode("utf-8-sig"))
        data = read_csv(path)
        self.assertEqual(data.headers, ["time_s", "temp_C", "label"])
        self.assertEqual(data.delimiter, ",")
        self.assertEqual(len(data.rows), 2)
        self.assertEqual(numeric_column_indexes(data), [0, 1])

    def test_gbk_fallback_and_chinese_headers(self):
        path = write_temp("时间,温度\n0,25\n1,26\n".encode("gbk"))
        data = read_csv(path)
        self.assertEqual(data.encoding, "gbk")
        self.assertEqual(data.headers, ["时间", "温度"])
        self.assertEqual(numeric_column_indexes(data), [0, 1])

    def test_semicolon_and_tab_delimiters(self):
        semi = read_csv(write_temp(b"x;y\n1;2\n3;4\n"))
        self.assertEqual(semi.delimiter, ";")
        tab = read_csv(write_temp(b"x\ty\n1\t2\n3\t4\n", suffix=".tsv"))
        self.assertEqual(tab.delimiter, "\t")

    def test_whitespace_txt(self):
        data = read_csv(write_temp(b"x y\n1 2\n3 4\n", suffix=".txt"))
        self.assertEqual(data.headers, ["x", "y"])
        self.assertEqual(numeric_column_indexes(data), [0, 1])

    def test_empty_file_rejected(self):
        with self.assertRaises(ValueError):
            read_csv(write_temp(b"  \n"))
        with self.assertRaises(ValueError):
            parse_csv_text("% only a comment\n# another\n")

    def test_mostly_text_column_is_not_numeric(self):
        path = write_temp(b"a,b\n1,x\n2,y\n3,4\n")
        data = read_csv(path)
        self.assertEqual(numeric_column_indexes(data), [0])

    def test_paired_xy_skips_missing(self):
        path = write_temp(b"x,y\n1,10\n2,\n,30\n4,40\n")
        data = read_csv(path)
        xs, ys = paired_xy(data, 0, 1)
        self.assertEqual(xs, [1.0, 4.0])
        self.assertEqual(ys, [10.0, 40.0])
        self.assertEqual(data.missing_count, 2)
        self.assertEqual(data.row_count, 4)
        self.assertEqual(data.column_count, 2)

    def test_comsol_comment_header(self):
        text = (
            "% Model: liquid cold plate\n"
            "% Version: COMSOL 6.2\n"
            "% x y T\n"
            "0 0 25.0\n"
            "0.1 0 26.5\n"
            "% trailing note\n"
            "0.2 0 27.0\n"
        )
        data = parse_csv_text(text)
        self.assertEqual(data.headers, ["x", "y", "T"])
        self.assertEqual(len(data.rows), 3)
        self.assertEqual(numeric_column_indexes(data), [0, 1, 2])

    def test_comment_lines_without_header(self):
        data = parse_csv_text("# exported data\n1,2\n3,4\n")
        self.assertEqual(data.headers, ["列1", "列2"])
        self.assertEqual(len(data.rows), 2)

    def test_no_header_generates_column_names(self):
        data = parse_csv_text("1,2.5\n3,4.5\n")
        self.assertEqual(data.headers, ["列1", "列2"])
        self.assertEqual(data.rows[0], ["1", "2.5"])

    def test_single_data_row(self):
        data = parse_csv_text("x,y\n1,2\n")
        self.assertEqual(len(data.rows), 1)
        stats = summarize([2.0])
        self.assertIsNone(stats.stdev)

    def test_header_only_no_rows(self):
        data = parse_csv_text("x,y\n")
        self.assertEqual(data.rows, [])
        self.assertEqual(numeric_column_indexes(data), [])

    def test_ragged_rows_padded_and_truncated(self):
        data = parse_csv_text("a,b,c\n1,2\n3,4,5,6\n")
        self.assertEqual(data.rows[0], ["1", "2", ""])
        self.assertEqual(data.rows[1], ["3", "4", "5"])

    def test_quoted_fields_and_scientific_notation(self):
        data = parse_csv_text('name,value\n"a,b",1.2e3\n"c",-4.5E-2\n')
        self.assertEqual(data.rows[0][0], "a,b")
        self.assertEqual(numeric_column_indexes(data), [1])
        xs, ys = paired_xy(data, 1, 1)
        self.assertEqual(ys, [1200.0, -0.045])

    def test_chinese_filename_and_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "液冷板 数据.csv"
            path.write_text("时间,温度\n0,25\n", encoding="utf-8")
            data = read_csv(path)
            self.assertEqual(data.headers, ["时间", "温度"])

    def test_large_input_parses(self):
        lines = ["x,y"] + [f"{i},{i * 2}" for i in range(100_000)]
        data = parse_csv_text("\n".join(lines))
        self.assertEqual(data.row_count, 100_000)
        stats = summarize([float(i) for i in range(100_000)])
        self.assertEqual(stats.count, 100_000)


class StatsTest(unittest.TestCase):
    def test_parse_float(self):
        self.assertEqual(parse_float(" 3.5 "), 3.5)
        self.assertEqual(parse_float("-2e3"), -2000.0)
        self.assertEqual(parse_float("1,234.5"), 1234.5)
        self.assertIsNone(parse_float(""))
        self.assertIsNone(parse_float("abc"))
        self.assertIsNone(parse_float("nan"))
        self.assertIsNone(parse_float("inf"))
        self.assertIsNone(parse_float("25°C"))

    def test_summarize_sample_stdev(self):
        stats = summarize([1.0, 2.0, 3.0, None])
        self.assertIsNotNone(stats)
        self.assertEqual(stats.count, 3)
        self.assertEqual(stats.minimum, 1.0)
        self.assertEqual(stats.maximum, 3.0)
        self.assertAlmostEqual(stats.mean, 2.0)
        self.assertAlmostEqual(stats.stdev, 1.0)

    def test_summarize_single_and_empty(self):
        single = summarize([5.0])
        self.assertIsNotNone(single)
        self.assertIsNone(single.stdev)
        self.assertIsNone(summarize([None, None]))

    def test_stats_to_csv(self):
        data = parse_csv_text("x,y\n1,10\n2,20\n3,30\n")
        text = stats_to_csv(column_stats(data, [0, 1]))
        lines = text.strip().splitlines()
        self.assertEqual(lines[0], "列名,计数,最小值,最大值,平均值,样本标准差")
        self.assertTrue(lines[1].startswith("x,3,1,3,2,1"))
        self.assertTrue(lines[2].startswith("y,3,10,30,20,10"))


class PlotHelperTest(unittest.TestCase):
    def test_downsample(self):
        xs = list(range(100_000))
        ys = [x * 2 for x in xs]
        sx, sy, sampled = downsample_xy(xs, ys, max_points=20000)
        self.assertTrue(sampled)
        self.assertLessEqual(len(sx), 20001)
        self.assertEqual(sx[0], 0)
        self.assertEqual(sx[-1], 99_999)
        small_x, _, small_sampled = downsample_xy([1, 2], [3, 4])
        self.assertFalse(small_sampled)
        self.assertEqual(small_x, [1, 2])
        with self.assertRaises(ValueError):
            downsample_xy([1], [2], max_points=1)

    def test_has_nonpositive(self):
        self.assertTrue(has_nonpositive([1.0, 0.0]))
        self.assertTrue(has_nonpositive([-2.0]))
        self.assertFalse(has_nonpositive([0.1, 2.0]))

    def test_safe_filename_part(self):
        self.assertEqual(safe_filename_part("outlet/C"), "outlet_C")
        self.assertEqual(safe_filename_part(" 温度 (°C) "), "温度_(°C)")
        self.assertEqual(safe_filename_part("///"), "chart")


class ThermalTest(unittest.TestCase):
    def test_delta_t(self):
        self.assertAlmostEqual(delta_t(60.0, 25.0), 35.0)
        self.assertAlmostEqual(delta_t(20.0, 25.0), -5.0)

    def test_thermal_resistance(self):
        self.assertAlmostEqual(thermal_resistance(35.0, 100.0), 0.35)
        with self.assertRaises(ValueError):
            thermal_resistance(35.0, 0.0)
        with self.assertRaises(ValueError):
            thermal_resistance(35.0, -10.0)

    def test_hydraulic_power(self):
        self.assertAlmostEqual(hydraulic_power_w(10000.0, 2.0), 1.0 / 3.0)
        self.assertAlmostEqual(hydraulic_power_w(0.0, 5.0), 0.0)
        with self.assertRaises(ValueError):
            hydraulic_power_w(-1.0, 2.0)
        with self.assertRaises(ValueError):
            hydraulic_power_w(1000.0, -2.0)

    def test_unit_conversions(self):
        self.assertAlmostEqual(l_min_to_m3_s(60.0), 0.001)
        self.assertAlmostEqual(m3_s_to_l_min(0.001), 60.0)
        self.assertAlmostEqual(m3_s_to_l_min(l_min_to_m3_s(2.5)), 2.5)
        self.assertAlmostEqual(pa_to_kpa(10000.0), 10.0)
        self.assertAlmostEqual(kpa_to_pa(10.0), 10000.0)


class SampleDataTest(unittest.TestCase):
    def test_bundled_sample_csv(self):
        sample = Path(__file__).resolve().parents[1] / "examples" / "sample.csv"
        data = read_csv(sample)
        self.assertGreaterEqual(len(data.rows), 5)
        self.assertEqual(numeric_column_indexes(data), list(range(len(data.headers))))


if __name__ == "__main__":
    unittest.main()
