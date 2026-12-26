# 科研数据速算出图（Research Data Tool）

[![Build Windows executable](https://github.com/cyhnb6667/research-data-tool/actions/workflows/build-windows.yml/badge.svg)](https://github.com/cyhnb6667/research-data-tool/actions/workflows/build-windows.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

一个面向科研数据处理的 Windows 桌面小工具：打开数据文件就能看统计、
多曲线对比绘图并导出高清图，还附带常用的热工速算。
**所有数据只在本机处理，不联网、不上传。**

当前版本：**v0.1.0**

## 功能

### 数据导入（适配真实科研文件）

- 支持 `.csv` / `.tsv` / `.txt`，可打开文件或直接拖拽到窗口；
  第一次打开可以先点「载入示例数据」试一试。
- 编码自动识别：UTF-8（含 BOM）、Excel 导出的 GBK 中文表头都能读。
- 分隔符自动识别：逗号、分号、制表符、空格。
- 跳过 COMSOL 式以 `%` / `#` 开头的注释行，并能把注释行里的列名用作表头。
- 没有表头时自动生成列名；科学计数法、空值、非数字单元格混杂都能处理。
- 表格预览（最多显示前 500 行，大文件不卡），并显示行列数与缺失单元格计数。

### 统计

- 自动识别数值列，给出计数、最小值、最大值、平均值、**样本标准差（分母 n−1）**。
- 统计结果可一键复制（直接粘贴到 Excel）或导出为 CSV。

### 绘图

- 任选 X 轴，Y 轴可多选，多条曲线同图对比，带图例。
- 折线图 / 散点图，网格开关，X/Y 对数坐标开关
  （数据含 0 或负数时会友好提示，不会画错图）。
- 图表标题与轴标签可自定义，留空时自动用列名。
- 一键导出 **300 dpi PNG**，默认文件名带列名与日期。
- 数据量很大时绘图自动抽样（统计仍按全部数据计算），界面会注明。

### 热工速算

| 计算 | 公式 | 说明 |
| --- | --- | --- |
| 温差 | ΔT = T_hot − T_cold | K 与 °C 差值相同 |
| 热阻 | R = ΔT / Q | 单位 K/W，Q 须 > 0 |
| 水力功率 | P = Δp · V̇，即 P(W) = Δp(Pa) × 流量(L/min) / 60000 | 理想流体功率，未计泵效率 |

压降可在 Pa / kPa 间切换，流量可在 L/min / m³/s 间切换，
界面实时显示两种单位的换算值；负数、零除等输入会给出中文提示。

## 界面说明

主窗口分两个页签：

- **数据与绘图**：左侧是数据预览与数值列统计表，右侧是绘图区；
  顶部打开文件或载入示例，选好 X/Y 后点「绘图」，再点「导出 PNG」。
- **热工速算**：温差、热阻、水力功率三组计算，公式与单位都标在界面上。

> 界面截图将在首个正式版发布后补充。

## 下载 Windows 版（.exe）

- 正式版本在仓库的 **Releases** 页面下载 `ResearchDataTool.exe`，
  免安装、双击运行，不需要装 Python。适配 Windows 10 / 11 与高 DPI 显示。
- 每次代码更新后，GitHub Actions 也会自动构建一份，
  可在仓库 **Actions** 页面对应运行记录的 Artifacts 里下载。

说明：该 exe 未购买代码签名证书，Windows 首次运行时可能弹出
SmartScreen 提醒，点「更多信息 → 仍要运行」即可。这是个人开源软件的常态；
介意的话可以按下面步骤自己从源码运行或打包。

## 用法速览

1. 打开或拖入数据文件（或载入示例数据）。
2. 左侧核对预览与统计；需要时复制/导出统计结果。
3. 右侧选 X 轴，在 Y 轴列表里点选一条或多条曲线（Ctrl/Shift 多选）。
4. 按需开关网格、对数坐标，改标题与轴标签，点「绘图」。
5. 点「导出 PNG（300 dpi）」保存图片。
6. 热工计算切到「热工速算」页签，填数值点计算即可。

仓库附带合成示例数据 [`examples/sample.csv`](examples/sample.csv)。

## 从源码运行（开发）

需要 Python 3.10 或更高版本：

```powershell
git clone https://github.com/cyhnb6667/research-data-tool.git
cd research-data-tool
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

运行核心逻辑单元测试（不需要图形界面）：

```powershell
python -m unittest discover -s tests -v
```

## 自行打包 exe（Windows）

```powershell
pip install -r requirements.txt pyinstaller pillow
python assets/make_icon.py
pyinstaller --windowed --onefile --name ResearchDataTool --icon assets/app.ico --paths src main.py
```

打包产物在 `dist\ResearchDataTool.exe`。应用图标由
`assets/make_icon.py` 生成（.ico 是二进制文件，不提交进仓库）。
仓库的 `.github/workflows/build-windows.yml` 会在推送到 `main`、
手动触发以及推送 `v*` 标签时，在 GitHub 的 Windows 机器上先跑单元测试、
再自动完成同样的打包；打标签时 exe 会自动附到对应的 Release。

## 技术说明

- 界面：PySide6；绘图：matplotlib；CSV/TSV/TXT 解析只用 Python 标准库
  （不用 pandas，以减小 exe 体积）。
- 核心逻辑在 `src/research_data_tool/core.py`，与界面分离，
  并有单元测试覆盖解析、统计、绘图辅助与热工计算的边界情况。

## 反馈

发现 bug 或想要新功能，欢迎在仓库的 **Issues** 页面提出，
最好附上脱敏后的示例数据片段与操作步骤。

## 许可证

MIT，见 [LICENSE](LICENSE)。
