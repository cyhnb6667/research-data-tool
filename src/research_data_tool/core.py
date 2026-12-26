"""Core logic for Research Data Tool.

This module deliberately depends only on the Python standard library so the
data parsing, statistics, and thermal calculations can be unit-tested without
a GUI.

Real-world research files handled here include Excel CSV exports (GBK or
UTF-8 with BOM), TSV/TXT files, scientific notation, blank and non-numeric
cells, files without a header row, and COMSOL-style exports whose leading
comment lines start with ``%`` or ``#``.
"""

from __future__ import annotations

import csv
import io
import math
import re
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence

WHITESPACE_DELIMITER = "whitespace"


@dataclass(frozen=True)
class CsvData:
    """Parsed tabular data.

    ``rows`` contains data rows only (the header row is in ``headers``).
    Short rows are padded with empty strings and long rows are truncated so
    every row has the same length as ``headers``.
    """

    headers: list[str]
    rows: list[list[str]]
    encoding: str
    delimiter: str

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @property
    def column_count(self) -> int:
        return len(self.headers)

    @property
    def missing_count(self) -> int:
        """Number of empty cells across all data rows."""
        return sum(1 for row in self.rows for cell in row if not cell.strip())


@dataclass(frozen=True)
class ColumnStats:
    """Summary statistics for one numeric column.

    ``stdev`` is the *sample* standard deviation (denominator ``n - 1``).
    It is ``None`` when fewer than two values are available.
    """

    count: int
    minimum: float
    maximum: float
    mean: float
    stdev: Optional[float]


def _decode(raw: bytes) -> tuple[str, str]:
    """Decode bytes, preferring UTF-8 (with BOM) and falling back to GBK."""
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    # Last resort: never fail on encoding alone; replace undecodable bytes.
    return raw.decode("utf-8", errors="replace"), "utf-8 (replace)"


def _is_comment(line: str) -> bool:
    return line.lstrip().startswith(("%", "#"))


def _split_comment_header(line: str) -> list[str]:
    """Tokens from a comment line that might carry column names."""
    text = line.lstrip().lstrip("%#").strip()
    for delimiter in (",", ";", "\t"):
        if delimiter in text:
            return [token.strip() for token in text.split(delimiter)]
    return text.split()


def _detect_delimiter(lines: Sequence[str]) -> str:
    """Detect comma / semicolon / tab / whitespace delimiters."""
    sample_lines = [line for line in lines if line.strip()][:5]
    if not sample_lines:
        return ","
    sample = "\n".join(sample_lines)
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        return dialect.delimiter
    except csv.Error:
        pass
    counts = {d: sample_lines[0].count(d) for d in (",", ";", "\t")}
    best = max(counts, key=lambda d: counts[d])
    if counts[best] > 0:
        return best
    if len(sample_lines[0].split()) >= 2:
        return WHITESPACE_DELIMITER
    return ","


def _split_line(line: str, delimiter: str) -> list[str]:
    if delimiter == WHITESPACE_DELIMITER:
        return line.split()
    return next(csv.reader([line], delimiter=delimiter))


def parse_csv_text(text: str, encoding: str = "utf-8") -> CsvData:
    """Parse tabular text with comment/header/delimiter auto-detection."""
    if not text.strip():
        raise ValueError("文件为空，没有可读取的数据。")

    comment_lines: list[str] = []
    data_lines: list[str] = []
    seen_data = False
    for line in text.splitlines():
        if not line.strip():
            continue
        if _is_comment(line):
            if not seen_data:
                comment_lines.append(line)
            continue
        seen_data = True
        data_lines.append(line)
    if not data_lines:
        raise ValueError("文件里只有注释或空行，没有可读取的数据。")

    delimiter = _detect_delimiter(data_lines)
    records = [_split_line(line, delimiter) for line in data_lines]
    records = [row for row in records if any(cell.strip() for cell in row)]
    if not records:
        raise ValueError("文件为空，没有可读取的数据。")

    first = [cell.strip() for cell in records[0]]
    max_width = max(len(row) for row in records)

    # COMSOL-style exports have several leading comment lines and the last
    # one lists column names. Require at least two comment lines and
    # identifier-like tokens so a lone "# exported data" note is not
    # mistaken for a header.
    comment_header: Optional[list[str]] = None
    if len(comment_lines) >= 2:
        candidate = _split_comment_header(comment_lines[-1])
        identifier_like = all(
            re.fullmatch(r"[A-Za-z_][\w.()/%°-]*|[\u4e00-\u9fff]+", token)
            for token in candidate
        )
        if (
            len(candidate) == max_width
            and identifier_like
            and any(parse_float(token) is None for token in candidate)
        ):
            comment_header = candidate

    if comment_header is not None:
        headers = comment_header
        width = len(headers)
        body = records
    elif first and all(parse_float(cell) is not None for cell in first if cell):
        # No header row: the first row is already data.
        width = max_width
        headers = [f"列{i + 1}" for i in range(width)]
        body = records
    else:
        width = len(first)
        headers = [cell or f"列{i + 1}" for i, cell in enumerate(first)]
        body = records[1:]

    rows: list[list[str]] = []
    for record in body:
        padded = (record + [""] * width)[:width]
        rows.append([cell.strip() for cell in padded])
    return CsvData(
        headers=headers[:width], rows=rows, encoding=encoding, delimiter=delimiter
    )


def read_csv(path: str | Path) -> CsvData:
    """Read a CSV/TSV/TXT file with encoding and format auto-detection."""
    raw = Path(path).read_bytes()
    if not raw.strip():
        raise ValueError("文件为空，没有可读取的数据。")
    text, encoding = _decode(raw)
    return parse_csv_text(text, encoding=encoding)


def parse_float(value: str) -> Optional[float]:
    """Parse a finite float, returning ``None`` for blanks/non-numbers.

    Accepts scientific notation (``1.2e3``) and thousands separators.
    """
    if not value:
        return None
    text = value.strip().replace(",", "").replace(" ", "")
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def column_values(data: CsvData, index: int) -> list[Optional[float]]:
    """Return the parsed numeric values of a column, aligned with the rows."""
    return [parse_float(row[index]) for row in data.rows]


def numeric_column_indexes(data: CsvData, min_ratio: float = 0.8) -> list[int]:
    """Indexes of columns that look numeric.

    A column counts as numeric when at least ``min_ratio`` of its non-empty
    cells parse as finite numbers and it has at least one numeric cell.
    """
    result: list[int] = []
    for index in range(len(data.headers)):
        non_empty = 0
        numeric = 0
        for row in data.rows:
            cell = row[index].strip()
            if not cell:
                continue
            non_empty += 1
            if parse_float(cell) is not None:
                numeric += 1
        if numeric >= 1 and non_empty > 0 and numeric / non_empty >= min_ratio:
            result.append(index)
    return result


def summarize(values: Iterable[Optional[float]]) -> Optional[ColumnStats]:
    """Summary statistics, ignoring ``None``; ``None`` if no values remain."""
    numbers = [v for v in values if v is not None and math.isfinite(v)]
    if not numbers:
        return None
    return ColumnStats(
        count=len(numbers),
        minimum=min(numbers),
        maximum=max(numbers),
        mean=statistics.fmean(numbers),
        stdev=statistics.stdev(numbers) if len(numbers) >= 2 else None,
    )


def column_stats(
    data: CsvData, indexes: Sequence[int]
) -> list[tuple[str, Optional[ColumnStats]]]:
    """(column name, stats) pairs for the given column indexes."""
    return [
        (data.headers[index], summarize(column_values(data, index)))
        for index in indexes
    ]


def stats_to_csv(pairs: Sequence[tuple[str, Optional[ColumnStats]]]) -> str:
    """Render statistics as CSV text (for copy/export)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["列名", "计数", "最小值", "最大值", "平均值", "样本标准差"])
    for name, stats in pairs:
        if stats is None:
            writer.writerow([name, 0, "", "", "", ""])
        else:
            writer.writerow(
                [
                    name,
                    stats.count,
                    format_number(stats.minimum),
                    format_number(stats.maximum),
                    format_number(stats.mean),
                    format_number(stats.stdev) if stats.stdev is not None else "",
                ]
            )
    return buffer.getvalue()


def paired_xy(
    data: CsvData, x_index: int, y_index: int
) -> tuple[list[float], list[float]]:
    """X/Y pairs where both sides are numeric."""
    xs: list[float] = []
    ys: list[float] = []
    for row in data.rows:
        x = parse_float(row[x_index])
        y = parse_float(row[y_index])
        if x is not None and y is not None:
            xs.append(x)
            ys.append(y)
    return xs, ys


def downsample_xy(
    xs: Sequence[float], ys: Sequence[float], max_points: int = 20000
) -> tuple[list[float], list[float], bool]:
    """Stride-sample long series for plotting; returns (xs, ys, sampled)."""
    if max_points < 2:
        raise ValueError("绘图点数上限至少为 2。")
    if len(xs) <= max_points:
        return list(xs), list(ys), False
    stride = math.ceil(len(xs) / max_points)
    sampled_x = list(xs[::stride])
    sampled_y = list(ys[::stride])
    if sampled_x[-1] != xs[-1]:
        sampled_x.append(xs[-1])
        sampled_y.append(ys[-1])
    return sampled_x, sampled_y, True


def has_nonpositive(values: Iterable[float]) -> bool:
    """True when any value is <= 0 (invalid on a log axis)."""
    return any(value <= 0 for value in values)


# ---------------------------------------------------------------------------
# Thermal / hydraulic quick calculations and unit conversions
# ---------------------------------------------------------------------------

def delta_t(t_hot: float, t_cold: float) -> float:
    """Temperature difference ΔT = T_hot − T_cold (K, same as °C difference)."""
    return t_hot - t_cold


def thermal_resistance(delta_t_k: float, heat_w: float) -> float:
    """Thermal resistance R = ΔT / Q, in K/W. ``heat_w`` must be positive."""
    if heat_w <= 0:
        raise ValueError("热流 Q 必须大于 0 W，请检查输入。")
    return delta_t_k / heat_w


def hydraulic_power_w(delta_p_pa: float, flow_l_min: float) -> float:
    """Hydraulic power P = Δp · V̇, in watts.

    With Δp in Pa and volumetric flow in L/min:
    P(W) = Δp × flow / 60000
    (1 L/min = 1e-3 m³ / 60 s, and Pa·m³/s = W).
    """
    if delta_p_pa < 0:
        raise ValueError("压降 Δp 不能为负数，请检查输入。")
    if flow_l_min < 0:
        raise ValueError("流量不能为负数，请检查输入。")
    return delta_p_pa * flow_l_min / 60000.0


def l_min_to_m3_s(flow_l_min: float) -> float:
    """Convert L/min to m³/s."""
    return flow_l_min / 60000.0


def m3_s_to_l_min(flow_m3_s: float) -> float:
    """Convert m³/s to L/min."""
    return flow_m3_s * 60000.0


def pa_to_kpa(delta_p_pa: float) -> float:
    """Convert Pa to kPa."""
    return delta_p_pa / 1000.0


def kpa_to_pa(delta_p_kpa: float) -> float:
    """Convert kPa to Pa."""
    return delta_p_kpa * 1000.0


def format_number(value: Optional[float]) -> str:
    """Compact display formatting: six significant digits, consistently."""
    if value is None:
        return "—"
    return f"{value:.6g}"


def safe_filename_part(text: str, fallback: str = "chart") -> str:
    """Make a column name safe to embed in an exported file name."""
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", text.strip()).strip("._")
    return cleaned[:60] or fallback
