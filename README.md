# LiveZoom

流畅、低依赖、对录屏友好的 Windows 桌面圆形放大镜。

LiveZoom 使用自有 Windows Graphics Capture（WGC）采集桌面，通过 WebView2 显示高质量放大画面。支持真实鼠标指针及动画、PPT 全屏联动、全局热键，以及可避免递归自捕获的录屏可见模式。

## 功能特性

- 圆形放大镜，支持调整直径、放大倍数、边框和平滑模式。
- 默认 60 FPS，根据鼠标移动、光标动画和画面变化自动调整采集频率。
- 支持彩色、单色及动态鼠标指针，不使用 JavaScript 绘制假光标。
- 内置 GL-Lanczos、FSR 1.0、EWA LanczosSharp 和 JS 平滑方案。
- 录屏软件可见模式下，通过后台窗口重建避免“自己放大自己”。
- 自动识别 PowerPoint / WPS 演示全屏，支持临时唤醒。
- 全局热键、系统托盘、点击穿透和 Alt 拖动。
- 不依赖 NumPy、capturekit、Pillow 或 FFmpeg。

## 环境要求

- Windows 10 / Windows 11，目前主要在 Windows 11 上验证。
- Python 3.10 或更高版本，推荐使用 Python 3.13。
- WebView2 Runtime；多数最新版 Windows 已预装。
- `pyminiwebview == 0.1.12`（通过 TestPyPI 安装）。

## 安装与运行

```bash
git clone https://github.com/RonTang/livezoom.git
cd livezoom
python -m pip install --index-url https://test.pypi.org/simple/ --no-deps pyminiwebview==0.1.12
python livezoom.py
```

如果目标应用以管理员身份运行并抢占了输入，可以按需通过 UAC 提权：

```bash
python livezoom.py --admin
```

## 操作方式

| 操作 | 功能 |
| --- | --- |
| `Ctrl + Alt + H` | 显示或隐藏放大镜 |
| `Ctrl + Alt + M` | PPT 全屏期间临时显示或隐藏放大镜 |
| 按住 `Alt` 并拖动左键 | 移动放大镜位置 |
| 按住 `Alt` 并滚动滚轮 | 调整圆形区域大小 |
| 按住 `Alt` 并上下拖动右键 | 调整放大倍数 |
| 左键单击托盘图标 | 显示或隐藏放大镜 |
| 右键单击托盘图标 | 调整倍数、大小、算法、光标和录屏可见性 |

放大镜默认启用点击穿透，不影响正常鼠标操作。

## 录屏模式

托盘菜单中的 **“对录屏软件隐身”** 控制录屏行为：

- **开启（默认）**：使用 `WDA_EXCLUDEFROMCAPTURE`，OBS、EV 等录屏软件不会拍到放大镜。
- **关闭**：放大镜可被录屏软件捕获；程序保持 `WDA_NONE`，并通过后台 `PrintWindow` 重建镜头下方内容，避免递归放大、旧缓存和多光标问题。

录屏可见模式会为重叠窗口创建离屏位图和读回缓冲。首次开启后增加几十 MB 内存属于预期行为，窗口越大、重叠窗口越多，占用越高。关闭该模式后，缓冲会保留以便下次复用，因此内存不一定立即下降。

如果内存在首次开启后保持稳定，通常不是泄漏；如果每次切换都持续增加，则应进一步排查。

## 自适应帧率

LiveZoom 使用两套互补的检测机制：

- **high → low**：高频状态先执行随机分块哨兵；未命中时再使用整帧 `bytes` 精确比较。只有连续静默达到 `stable_delay` 才降频，减少插入符和焦点框闪烁造成的频繁切换。
- **low → high**：低频状态按 `low_interval` 抓帧，任意像素变化都会通过精确比较立即唤醒；鼠标移动和真实光标动画也能立即触发高频。

静止且内容完全相同的帧会跳过编码和发送，减少 CPU 与 WebView 压力。

## 常用配置

配置位于 `livezoom.py` 顶部的 `CFG`：

| 配置 | 默认值 | 说明 |
| --- | --- | --- |
| `diameter` | `300` | 可见圆直径，范围 150～600 物理像素 |
| `zoom` | `2.0` | 默认放大倍数 |
| `fps` | `60` | 高频状态目标帧率 |
| `scale` | `"gllanczos"` | 默认放大算法 |
| `low_interval` | `0.2` | 低频抓帧间隔，单位秒 |
| `stable_delay` | `0.5` | 降到低频前所需的连续静默时间 |
| `filter_fps` | `30` | 录屏可见且重叠时的后台重建帧率 |
| `exclude_from_capture` | `True` | 默认对录屏软件隐身 |
| `encode` | `"auto"` | 自动选择原始字节或 deflate 压缩 |
| `perf_log` | `True` | 输出帧率、耗时和内存诊断 |

## 日志与性能

- `[fps] proc/s`：实际处理并发送的帧率。
- `[fps] tick/s`：采集循环的运行频率，不等于画面更新率。
- `[perf] capture`：读取、过滤和合成一帧的平均耗时。
- `[perf] encode`：压缩与 Base64 编码耗时。
- `rss`：进程工作集，包含 WebView 和原生缓冲等开销。
- `[watchdog]`：在低频静止状态下也可能出现；若实际画面持续更新，可结合 `proc/s` 判断是否为误报。

## 技术实现

项目主体为单个 Python 文件，主要使用 Python 标准库和 `ctypes`：

- 自有 WGC WinRT ABI、D3D11 纹理读回和双缓冲发布。
- 固定 `bytearray`、`memoryview` 和 C 层按行复制，不需要 NumPy。
- WebView2 Canvas 整帧覆盖，避免旧光标像素参与混合。
- 后台 `PrintWindow` 按窗口顺序重建录屏重叠区域。
- 原生热键、低级键盘钩子、托盘和 PPT 全屏状态检测。

## 项目结构

```text
livezoom/
├── livezoom.py   # 主程序及全部采集、渲染与交互逻辑
├── LICENSE       # MIT License
└── README.md
```

## 许可证

基于 [MIT License](LICENSE) 发布。

作者：**Ron Tang**  
邮箱：<tzq2008wd@gmail.com>

---

### English

LiveZoom is a smooth, lightweight and recording-friendly desktop magnifier for Windows. It features a custom WGC capture pipeline, real animated cursors, adaptive frame rates, multiple high-quality scaling algorithms, PPT fullscreen integration, and a recording-visible mode designed to prevent recursive self-capture.

```bash
python -m pip install --index-url https://test.pypi.org/simple/ --no-deps pyminiwebview==0.1.12
python livezoom.py
```

Use `Ctrl+Alt+H` to toggle visibility and `Ctrl+Alt+M` to wake the lens during a PowerPoint/WPS fullscreen presentation. See the configuration dictionary in `livezoom.py` for tuning options. Licensed under MIT.
