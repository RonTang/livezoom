# LiveZoom

流畅、低依赖、对录屏友好的 Windows 桌面放大镜，支持圆形和可调宽高的矩形。

LiveZoom 使用自有 Windows Graphics Capture（WGC）采集桌面，通过 WebView2 显示高质量放大画面。支持真实鼠标指针及动画、PPT 全屏联动、全局热键，以及可避免递归自捕获的录屏可见模式。

## 功能特性

- 圆形和矩形放大镜，支持调整尺寸、放大倍数、边框和平滑模式；矩形默认 16:9，可独立调整宽高；托盘可切换形状。
- 默认 60 FPS，根据鼠标移动、光标动画和画面变化自动调整采集频率。
- 支持彩色、单色及动态鼠标指针；动画通过 `DrawIconEx` 读取真实帧，不使用 JavaScript 绘制假光标。进入放大镜区域时默认隐藏系统真实指针，移出边界立即恢复，可在托盘中关闭。
- WGC 屏幕黄色采集边框默认关闭，可在托盘菜单中开启。
- 内置 GL-Lanczos 和 NVIDIA NIS 实验方案；JS 平滑仅在两种 WebGL 方案都不可用时自动回退。
- 录屏软件可见模式下，通过后台窗口重建避免“自己放大自己”。
- 支持双显示器及不同 DPI：WGC 随指针切换采集屏幕，放大画面使用物理像素；截区在屏幕边缘限制于当前显示器，不跨屏拼接。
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
| 按住 `Alt` 并滚动滚轮 | 调整放大倍数；上滚放大，下滚缩小 |
| 圆形：按住 `Alt` 并拖动右键 | 上拖或右拖增大，下拖或左拖缩小 |
| 矩形：按住 `Alt` 并拖动右键 | 上/下拖增加/减少高度，右/左拖增加/减少宽度；宽高互不影响 |
| 左键单击托盘图标 | 显示或隐藏放大镜 |
| 右键单击托盘图标 | 切换圆形/矩形，调整倍数、大小、算法、光标、屏幕黄边和录屏可见性 |

放大镜默认启用点击穿透，不影响正常鼠标操作。

### NVIDIA NIS 实验档

右键托盘图标并点击“放大算法”，在 GL-Lanczos 与 **“NVIDIA NIS（实验，1～3x）”** 之间切换。默认算法为 GL-Lanczos。

- 使用官方 NVScaler 的 6-tap、四方向滤波及自适应锐化，锐化参数固定为 0.5。
- 1～2 倍属于官方配置范围；2～3 倍是本项目的实验扩展，用于实际画质对比。
- WebGL2 改用亮度/边缘预计算与输出缩放两趟渲染；需要 `EXT_color_buffer_float`。
- 至少一种 WebGL 方案可用时，托盘只提供 GL-Lanczos / NIS；当前方案失败时自动尝试另一种，两者都失败才使用 JS 平滑。
- 算法与系数来自 [NVIDIA Image Scaling](https://github.com/NVIDIAGameWorks/NVIDIAImageScaling)，按 MIT 许可内嵌，保留 NVIDIA 版权声明。

## 录屏模式

托盘菜单中的 **“对录屏软件隐身”** 控制录屏行为：

- **开启（默认）**：使用 `WDA_EXCLUDEFROMCAPTURE`，OBS、EV 等录屏软件不会拍到放大镜。
- **关闭**：放大镜可被录屏软件捕获；程序保持 `WDA_NONE`，优先通过 Magnification API 获取排除镜头后的 DWM 合成背景，保留圆角、边框和透明区域；不可用时回退到后台 `PrintWindow` 重建，避免递归放大、旧缓存和多光标问题。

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
| `diameter` | `300` | 圆形直径或矩形宽度，范围 150～600 物理像素 |
| `rect_height` | `None` | 矩形高度；`None` 表示按宽度使用默认 16:9，拖动调整后保存独立高度 |
| `shape` | `"circle"` | 默认形状：`"circle"` 为圆形，`"rectangle"` 为矩形 |
| `zoom` | `2.0` | 默认放大倍数 |
| `fps` | `60` | 高频状态目标帧率 |
| `scale` | `"gllanczos"` | 默认放大算法 |
| `low_interval` | `0.2` | 低频抓帧间隔，单位秒 |
| `stable_delay` | `0.5` | 降到低频前所需的连续静默时间 |
| `filter_fps` | `30` | 录屏可见且重叠时的后台重建帧率 |
| `exclude_from_capture` | `True` | 默认对录屏软件隐身 |
| `capture_border` | `False` | 默认关闭 WGC 屏幕黄色采集边框，也可在托盘切换 |
| `hide_system_cursor` | `True` | 默认仅在可见区域内隐藏系统真实指针，移出边界立即恢复；可在托盘中关闭 |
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
- 使用 `DrawIconEx` 的动画帧序号枚举并缓存真实彩色动画光标，以 20 FPS 播放；静态光标继续使用掩码/Alpha 合成，控制面板更换指针后自动刷新缓存。
- 通过 `MagShowSystemCursor` 隐藏未放大的系统指针，不修改用户的系统光标配置。
- WGC 按指针所在 `HMONITOR` 动态重建采集会话；帧携带显示器标记与物理原点，防止跨屏切换时误用旧帧。
- 在抓屏、滤镜、状态、托盘及 WGC 工作线程入口显式启用 Per-Monitor V2；兼容 Python 清单把进程默认锁定为 V1、pyminiwebview 只能回退切换 UI 线程的情况。
- 拖动直接读取 Per-Monitor V2 物理指针坐标，不再使用启动时缓存的 DPI 缩放比，兼容不同 DPI 的显示器。
- 通过 `IGraphicsCaptureSession3.IsBorderRequired` 设置并读回屏幕采集黄边状态。
- WebView2 Canvas 整帧覆盖，避免旧光标像素参与混合。
- 录屏重叠区域优先使用 Magnification 双窗口过滤获取 DWM 合成背景，`PrintWindow` 按窗口顺序重建作为回退。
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

## 更新日志

```text
0.34.28 新增 Magnification 系统指针隐藏确认事件：enter 在确认 MagShowSystemCursor(False) 已执行后才进行 proxy/角色切换，消除异步隐藏延迟造成的默认 Arrow 窗口
0.34.27 验证 SetCursorPos 成对微移能否强制 proxy 接收真实 WM_SETCURSOR；相比 SendInput nudge 不经过注入输入过滤，移动范围受 3×3 边界锁约束
0.34.25 撤回未生效的成对 nudge；proxy 命中后直接 SetCursor(NULL) 提交无指针状态，再按透明类 cursor 继续处理 WM_SETCURSOR
0.34.24 修复 proxy 已命中但全局 cursor 仍停留在旧形态：入圈透明首帧和出圈可见首帧各执行一次成对 1px nudge，强制 WM_SETCURSOR 立即走命中 proxy，随后恢复原坐标
0.34.23 修复录屏可见模式进出边界偶发默认箭头：入圈先确认 proxy 透明 cursor 生效再隐藏系统角色；出圈直接建立可见 proxy，移除透明命中到可见副本之间的交接空窗
0.34.22 录屏可见模式移除 AttachThreadInput 和 detach 后 Wait 覆盖：proxy 仅在命中期间控制指针，park 后交还目标窗口；系统角色透明仅用于内部隐藏，出圈恢复后不再参与形态竞争
0.29.2 恢复抓屏、滤镜、状态、托盘及 WGC 工作线程入口的 Per-Monitor V2 切换：实测当前 Python 清单将进程默认锁为 V1，进程级设置返回 ACCESS_DENIED，pyminiwebview 的线程回退只覆盖 UI 线程，新建工作线程仍为 V1
0.29.0 WGC 改为跟随指针所在显示器动态切换会话，支持指针与放大镜分属双屏及不同 DPI；截区限制在指针屏幕内并固定输出尺寸；拖动改用物理指针坐标，移除启动时缓存的 DPI 换算
0.28.1 修复 Windows 11 关闭按钮工具提示闪烁：系统真实指针隐藏改用 MagShowSystemCursor，不再替换透明光标；WinEvent 在提示出现时立即恢复镜头 Z 序，避免正常提示与放大提示长期并存；Magnification 初始化、滤镜与指针切换统一由后台线程管理，移出时通过 SPI_SETCURSORS 重载并刷新指针，保留录屏可见模式兼容
0.28.0 Alt+滚轮改为调整放大倍数；Alt+右键拖动改为调整圆形大小或矩形独立宽高；矩形默认 16:9，自定义高度同步适配采集、拖动边界和系统指针隐藏；进入放大区域隐藏系统真实指针改为默认开启
0.27.6 修复透明外区域单击可穿透但桌面双击偶发被截获：将 WS_EX_TRANSPARENT 同步到独立 WebView 顶层窗口，不再依赖透明像素命中；Alt 交互时两层同步恢复输入
0.27.5 录屏可见模式优先改用 Magnification DWM 合成背景：同时过滤宿主与 WebView，保留窗口圆角、DWM 边线及提示窗透明区域，避免 PrintWindow 黑角和透明像素误判；API 不可用时保留 PrintWindow 回退
0.27.4 修复录屏可见模式顶部 DWM 边线缺失及透明宿主区内画面横向错位：PrintWindow 恢复完整窗口位图，复制时按 DWM 可见矩形裁剪并用完整窗口原点计算源坐标，避免像素原点与屏幕原点混用
0.27.3 修复录屏可见模式放大非最大化窗口时左右粗黑边：PrintWindow 位图及坐标改用 DWMWA_EXTENDED_FRAME_BOUNDS，去除 GetWindowRect 包含的不可见缩放缓冲边，调用失败时保留原回退
0.27.2 修复录屏可见模式下纯桌面背景黑块/灰块及自捕获：排除与宿主同矩形的 WebView 顶层渲染窗，并按 DWM cloaked 状态跳过已隐藏窗口，避免其 PrintWindow 结果覆盖桌面
0.27.1 排除对 PrintWindow 返回成功却不实际绘制的 Windows 输入体验覆盖窗，避免空黑位图参与背景重建
0.27.0 新增 16:9 矩形放大镜；Alt+滚轮与托盘尺寸调整保持宽高比，托盘可切换圆形/矩形；同步适配采集区域、拖动边界和系统指针隐藏范围
0.26.2 消除 PyCharm 对光标预载 finally 清理段的不可达/return 误报：改用 ExitStack 注册状态恢复与句柄释放，正常、取消、异常路径均保留清理语义
0.26.1 修复 PyCharm 6 项警告：光标预载改单一出口并保留失败清理，消除 item/cursor_id/copy 变量遮蔽；系统光标替换复用同一函数，精简隐藏逻辑
0.26.0 移除 FSR/EWA；WebGL 可用时托盘仅切换 GL-Lanczos/NIS，当前档失败自动尝试另一 WebGL 档，两者均不可用才回退 JS；删除旧着色器、LUT、状态回调及 mpv/FSR 运行时代码
0.25.0 新增 NVIDIA NIS 实验档：官方 NVScaler 6-tap/四方向/自适应锐化移植为 WebGL2 两趟 fragment shader；支持完整 1～3x（2x 以上超出官方配置范围），默认档不变，浮点 WebGL2 不可用时回退 JS
0.24.2 撤回独立光标线程、锁、事件唤醒和锁外动画补全，恢复采集线程内重断言以简化实现；接受换方案时偶尔闪一帧
0.24.1 光标保护改用绝对截止时间与事件唤醒，减少累计漂移；平时每 0.2 秒检查，仅真实指针在圆内隐藏时提高到 100Hz
0.24.0 系统真实指针重断言拆为独立固定 60Hz 线程，不再受抓帧 high/low、编码和 UI 单轮耗时影响；FPS 日志新增 guard/s
0.23.5 修复切换 A→B 时闪现更早的 C：静态首帧也改从 B 的独立文件句柄读取，不再缓存中间系统句柄；隐藏刷新不再额外重载整套系统光标
0.23.4 隐藏状态下每轮重断言当前角色透明，覆盖控制面板先重载旧方案、注册表签名尚未变化的窗口，避免旧真实指针闪现
0.23.3 隐藏期间高频检测指针方案变化；换方案时先缓存静态图并透明化全部角色，再从独立文件句柄补全动画，缩短双指针可见窗口
0.23.2 修复圆内隐藏期间控制面板更换指针后真实指针重新出现；同步重载新方案并重新预载放大图像，出圈动画仍从第 0 帧播放
0.23.1 透明光标改为 32×32 全透明掩码以消除 1px 残点；入圈预载保留当前动画相位，不再从第 0 帧重播
0.23.0 圆内隐藏改用透明系统光标并在隐藏前预载全部角色精灵，移动不复位、放大动画仍读缓存；出圈用 SPI_SETCURSORS 恢复用户方案
0.22.0 圆内每个采集周期重断言 Mag 隐藏，处理鼠标移动重置可见状态；出圈短时刷新恢复，以连续小步移动像素测试验证
0.21.0 系统指针隐藏改用严格配对的 ShowCursor 计数，移除 MagShowSystemCursor 与同坐标刷新补丁，修复连续移动出圈后恢复不稳定
0.20.10 出圈后的 250ms 内连续重断言显示并同坐标刷新，覆盖异步合成和光标形状切换竞态；重新入圈取消恢复窗口
0.20.9 修复 MagShowSystemCursor(True) 后指针仍不绘制的问题：恢复时以相同坐标调用 SetCursorPos，强制刷新而不移动鼠标
0.20.8 系统真实指针隐藏改为托盘可选、默认关闭；隐藏与恢复统一按可见圆边界判断
0.20.7 使用 MagInitialize + MagShowSystemCursor 可靠隐藏圆内系统真实指针，移出或退出恢复；保留 SetCursor 兜底
0.20.6 动画光标每次切入或重新显示都从第 0 帧开始，不再继承全局时间相位
0.20.5 修复控制面板更换鼠标指针后仍显示旧缓存；清理无引用代码、重复 GUID 和冗余哨兵参数
0.20.4 动画光标播放帧率 18Hz→20Hz；更新日志移至 README，精简主程序文件头
0.20.3 动画光标播放帧率 16Hz→18Hz
0.20.2 动画光标播放帧率 24Hz→16Hz
0.20.1 动画光标播放帧率 10Hz→24Hz
0.20.0 WGC 屏幕黄边改为托盘可选项、默认关闭；动画光标改用 DrawIconEx 枚举真实帧并按 10Hz 播放，修 GetIconInfo 只返回首帧的问题
0.9.15 移除区域增量机制（实测定档：delta 载荷不压缩，比 deflate 后整帧大 ~6 倍，负收益）
0.9.16 哨兵热度偏置采样：刚变化过的块更可能继续变化（驻留光标闪烁、固定区域视频），热区最多加投 4 采样点、未命中即降温；冷区保留基础采样防饿死
0.9.17 哨兵分块随放大镜尺寸自适应：目标块边长 sentinel_block_px(默认48px)，grid=clamp(ceil(w/48),2,8)；grid 变化时热度表失效
0.9.18 修大圆漏检：grid 上限 8→16 且可配（原 cap 使 600 圆块膨胀到 75px、光标命中率掉 9 倍）；新增低频热区全量比对兜底——随机采样喂不饱的小目标（驻留光标闪烁）在低频态 100% 捕获
0.9.19 采样密度随频率自适应：低频态 sentinel_samples_low(默认12) 加密采样——1Hz 下成本可忽略、换小目标冷启动捕获率；实证 20px 块×15 点可稳捕驻留光标（hot_full 保留为可选热区保险）
0.9.20 实测校准（哨兵 0.5~10ms、hot_full 4ms，均非瓶颈）确认 CPU 预算充足；低频态定型为 随机采样(冷区)+热区全量比对(热区)，后者兼作 high→low 切换闸门：冷却到期的首个低频 grab 先全量扫热区，脏则续命高频、干净才落地低频
0.9.21 numpy 向量化全图 diff（预分配 out= 缓冲，~0.19ms/帧，100% 捕获，比纯 Python 随机采样快 50 倍）：哨兵在 numpy 可用时塌缩为单次全图比较+块定位，随机采样/热区全量/闸门体系降级为无 numpy 回退
0.9.22 无 numpy 回退精简（用户定案）：移除 hot_full_diff 与切换闸门——低频密采样即主力，偶发漏检 0.3s 内被下一拍捕获，接受此妥协；热度逻辑仅服务高频 bonus；numpy 路径全检测不变
0.9.23 无 numpy 回退加回轻量 high→low 闸门：冷却到期立即强制一次密采样 grab（不等 low_interval 一拍），有变化当场续命；实机分析 capture 23ms 主因=密集哨兵 ~10ms（装 numpy 可消）+ 600² 截区 encode 6ms 为物理成本
0.9.24 对账定位 capture 23ms 元凶=lanczos_up 每帧重采样(~13ms@300²→600²)；新增无变化帧管线跳过：哨兵证明逐像素相同则 lanczos/encode/发送全省（静止期高频 grab ~30ms→~10ms）
0.9.25 新增 GL-Lanczos 档（gllanczos）：PIL LANCZOS+USM 管线的 WebGL 逐像素复刻（Lanczos-3 可分离两 pass + σ2 高斯两 pass + USM 合成，5 pass 着色器）——画质等价、像素重活移入浏览器进程，Python 线程周期 28→15ms，零 Pillow 依赖
0.9.26 修 GL-Lanczos 高倍放大笔画断续：中间纹理 RGBA8 截断 Lanczos 负瓣过冲→全换 RGBA32F（EXT_color_buffer_float，缺失则该档回退 JS 平滑）
0.9.27 GL-Lanczos 改单趟 2D Lanczos（49tap，数学等价）消除中间纹理链——numpy 仿真证实算法≈PIL，断续疑为多趟 FBO 状态交互；另加 FBO 完整性检查
0.9.28 真凶定位：0.9.24 跳过优化的「无变化」判定依赖哨兵证明力——无 numpy 时高频仅随机4点，移动内容漏检→整帧误跳→移动发虚/断续（尺寸/倍数越大越明显）。修复：跳过仅 numpy 路径开放；GLZ 中间纹理 16F→32F 全精度（同一扩展覆盖；精度地板本是输出端 RGBA8，此改为消除疑虑，非修复）
0.9.30 闸门日志诚实化：[freq] low 时若闸门将运行标注「闸门密检中…」，闸门命中时标注「降频已撤销」——此前 low 先行打印造成「降了又弹」的误读
0.9.31 默认档定为 gllanczos（WebGL 缺失自动回退 JS 平滑）；拆除 Python 端 PIL 全套（lanczos_up/_HAS_PIL/unsharp，零第三方依赖达成）；新增可见性看门狗与 [vis] 显隐日志——罕见「放大镜消失」事件下次发生必留证据
0.9.32 perf 行加 bltmax：用户实机 49fps 下 blt 均值 38ms 与帧率矛盾，确诊需看最大值（双峰分布：偶发 DWM 同步长卡顿被累积平均掩盖）
0.10.0 新增 DXGI Desktop Duplication 抓屏路径（BitBlt 回退保留）：免 DWM 同步门票、只拷 w×h 子区域（~1-3ms）、合成器纹理自带系统光标、无新帧信号天然配合哨兵/跳帧逻辑；多显示器按点选输出、ACCESS_LOST 自动重建。COM vtable 索引待实机首验
0.10.1 修 DDA 静默回退：_mk_guid 返回元组而非结构体，byref 抛异常被吞→全程 BitBlt；可见性看门狗加 1.5s 启动宽限（修 [lens-wd] 启动瞬间误报）
0.10.2 修 COM 调用：_vfn 未绑定 this 指针（原型含 c_void_p 但调用未传）→TypeError；改为返回绑定 this 的 lambda。首个实机 COM 错误由 0.10.1 的诊断行精准定位
0.10.3 诊断全覆盖：hr 失败分支（QI/DuplicateOutput/EnumOutputs/AcquireNextFrame/CreateTexture2D/无输出）全部接 _err 并打印 hex(hr)——0.10.2 实机证明 hr 静默失败存在
0.10.4 修 IDXGIDevice::GetAdapter 误写成 QI 式两参（实际只收出参一个指针），多塞实参致 hr 垃圾值→静默回退；两个 QI/GetAdapter 失败分支补上 _err
0.10.5 修 HRESULT 读取宽度：QI 用 c_ulonglong 读 RAX 拾取高 32 位垃圾→幻影 E_NOINTERFACE；HRESULT 一律 c_long（32 位）。此为 DDA 链最后一个系统性 bug
0.10.6 修 QI 参数顺序三处全反：QueryInterface(this, riid, ppv) 传成了 (出参, GUID)，拿空指针内存当 IID 查→真 E_NOINTERFACE。改为 (GUID, 出参) 并同步 argtypes 槽位
0.10.7 修 DuplicateOutput vtable 索引 7→22（7 是 IDXGIOutput::GetDesc，误调致 60B 输出写入 8B 指针槽→栈损坏→程序无窗口直接死亡）
0.10.8 AcquireNextFrame 首调 INVALID_CALL：6 次 warm-up 重试；仍失败则 GetDesc(7) 安全探针验证句柄并上报模式信息
0.10.9 修 ctypes 符号位坑：c_long 返回的 0x8xxxxxxx 错误码是负数，与正数常量比较永不匹配——重试循环首 attempt 即 break、WAIT_TIMEOUT 判断失效。hr 取回立即 &= 0xFFFFFFFF
0.10.10 终审：句柄健康(GetDesc 1920x1200)而 AcquireNextFrame 持续 INVALID_CALL=驱动/策略层封锁帧交付，应用层无解（WGC 为剩余路径）。连续失败 3 次即整会话禁用 DDA——修此前失败模式下每帧 ~0.5s 重试的烧钱问题
0.10.11 按 DDA 规范创建设备：显式枚举适配器 + DRIVER_TYPE_UNKNOWN(0)——官方要求 pAdapter 非空时必须 UNKNOWN，且部分驱动对 NULL+HARDWARE 组合拒帧
0.10.12 双模式自适应：unknown 与 hardware 两种创建设备路径并存，DuplicateOutput 报 E_INVALIDARG（设备/输出错配）自动切模式重建重试一次——0.10.11 实证文档建议在本机（混合显卡）反而错配
0.11.0 WGC 抓屏上线（capturekit）：合成器级采集绕开 DDA 帧交付封锁，整屏帧 + numpy 零拷贝切片取鼠标附近区域，WGC 默认含系统光标；WGC→BitBlt 回退链，DDA 退役为代码遗产
0.11.1 WGC 泵线程化：WGC 推模型静止期不给帧会冻死拉取迭代器（max=1064ms 实锤），后台线程持续消费只留最新帧、grab 永不阻塞；启动打印 capturekit 真实签名治边框参数
0.11.2 签名解读落地：MonitorSource 无 border 参数（监视器采集本无黄框，删除空转边框探测）；include_cursor 显式 True；AUTO 后端实机证明可交付帧（capturekit 的 DDA 设备创建绕过了封锁 ctypes 版的驱动限制）
0.11.3 内存泄漏止血：泵 60→30fps、显式 del frame 断引用；perf 行加 rss=；RSS>1.5GB 安全阀自动停用 WGC 回退 BitBlt。泄漏源待 rss 增长曲线定位
0.11.4 复盘：独立运行无泄漏（疯涨系 PyCharm 运行控制台持有）；修 rss 读取偏移（WorkingSetSize=第3个size_t）；启动行显示 fps=——帧率天花板本就是 CFG 配置，trip 高低交替是 caret 闪烁驱动的哨兵呼吸，自适应按设计工作
0.11.5 修块映射幻影：w/h 不整除时边缘像素算出 bx/by=grid 越界块（17/16 奇景），np.minimum 钳制到 grid-1
0.11.6 澄清采集后端：capabilities 实证 monitor AUTO= capturekit 自家 DDA（非 WGC，但帧交付正常）；加 CFG["capture_backend"] 可强制 wgc/dda
0.11.7 帧率天花板之谜破解：skip=0 证 UI 无罪，元凶是 0.11.3 防泄漏误会降的泵 fps=30——内容供给率=显示帧率。泵改 max(fps+10, 60)，管道余量 14ms 释放
0.11.8 每秒实时 fps 打印：[fps] proc/s | tick/s | 高低频态——区分「循环节拍」和「实际处理」，帧率问题一眼定位
0.11.9 capture_backend 按枚举值匹配（成员值是小写字符串如 'auto'，名字不叫 DDA），并打印全部可选后端——下轮日志揭晓本机 DDA 成员名及强行走它的表现
0.11.10 WDA 防护可配：CFG["exclude_from_capture"]=False 时录屏软件（EV/OBS）可拍到放大镜，自捕获由相交跳帧兜底；默认 True 保持隐身
0.11.11 托盘新增「对录屏软件隐身」勾选项：运行时切换 WDA，录课前取消勾选即可被 EV/OBS 拍到，自捕获防护自动交接给相交跳帧
0.11.12 修 0.11.11 的 ID 赋值：13 名字配 12 值（漏 1011）——运行时解包错位，启动即炸
0.11.13/14 的缓存/填黑方案放弃（残影与多鼠标不可治），回 11.12 基准
0.11.15 自捕获跳帧判定改为与可见圆精确求交（圆心=窗口中心，半径=直径/2）——此前与 600 透明方窗求交，鼠标未入圆即在透明角活动就误触发定格
0.11.16 鼠标为准的两级防护：圆外永不冻结（截区 grazing 圆的月牙由 WGC 填黑，0.11.15 的矩形求交仍因截区前缘提前够到圆而误卡——根因是矩形探出半宽）；鼠标进圆才跳帧（11.12 语义）
0.11.17 用户天才方案落地「抓取瞬间隐身」：鼠标进圆不再冻结——EXCLUDE→等新帧→抓干净图→恢复可见，显示端持续更新（~泵速一半）、录制端约 30Hz 占空比出现、用户屏幕全程无感；零黑块零残影零递归
0.11.18 瞬间隐身推广到全部抓取（圆外也不再填黑月牙）——重算账：泵速>目标帧率时等待只是「等下一帧合成」，持续速率≈目标；黑块/月牙/圆判定全数移除
0.11.19 修闪烁：WDA 切换需到下一合成周期才生效，纯时序等待与合成器赛跑必输；加 DwmFlush 同步点（等当前合成完成再抓），抓到的帧保证在 EXCLUDE 状态下合成
0.11.20 隐身抓取按需触发：仅截区∩圆时启用（圆外普通抓——0.11.18 全帧启用致录制端每帧白闪一次、里外都闪）；圆内偶发单帧脏图暂接受（同合成周期内 WDA 应用与采集快照的顺序竞态，DwmFlush 已消除绝大多数）
0.11.21 进圆改 1:N 隐身脉冲（用户方案）：1 tick 隐身抓干净图、N tick 显示——录制端可见率 N/(N+1)（inside_duty=10→约91%，~6Hz 轻闪），显示端更新率 tick/(N+1)
0.11.22 修占空比与 need 门控打架：隐身 tick 强制 need=True（此前圆内静止时门控判 False 连周期抓图都被跳过→画面冻死）；隐身 tick 续冷却期保持高频态稳定
0.11.23 隐身触发域扩大到整个窗口矩形（含透明环）——0.11.22 按可见圆判定，鼠标进入透明窗口角落漏判，采集对 WebView2 分层透明区行为不可控导致镜头像素渗入
0.11.24 录制闪烁三连修：等帧窗口 16→8ms（EXCLUDE 时长减半，闪烁率∝EXCLUDEms/周期ms——此前误称91%可见，实际duty=10时约21%缺失，致歉）；脏帧按边框色检出重抓（修偶发自己放大自己/红圈渗入）；inside_duty 默认 10→15
0.12.0 按窗口过滤思路重做自捕获防护：录屏可见时 WDA_NONE 保持稳定，不再逐帧 EXCLUDE/NONE（根治录制闪烁与 1:N 占空比降帧）；采集泵维护剔除镜头区域的桌面背景，重叠截区改取干净背景；WGC 关闭旧光标采集，统一合成当前光标，避免背景缓存残影/多鼠标
0.12.1 回退 0.12.0 的背景缓存与二次光标合成（分别导致内容不更新、鼠标残影）；恢复 WGC 原生光标，重叠截区改用 Magnification API 的 MagSetWindowFilterList 实时排除镜头窗口，WDA_NONE 仍保持稳定
0.12.2 撤掉 Magnification 路径（实测仍自捕获）；严格按参考文章改为 GDI+PrintWindow：镜头区域用 PaintDesktop 重建背景，再按 Z 序实时重绘其他顶层窗口（PW_RENDERFULLCONTENT），不使用旧帧缓存、不切换 WDA；重叠区仅合成一次当前光标
0.12.3 优化重叠区性能：PrintWindow 不再完整渲染各窗口到离屏位图再 BitBlt，改为 SelectClipRgn 限定目标交集、SetViewportOrgEx 对齐窗口坐标后直接画入截区，去掉大位图分配/切换和整窗额外拷贝
0.12.4 修 0.12.3 直接 PrintWindow 的坐标偏移；主采集统一 WGC/DXGI，PrintWindow 移入后台线程并用 numpy BGRA 双缓冲：抓帧按当前镜头/截区坐标覆盖最新重建背景，再按掩码恢复当前帧原生光标；移除运行中的 BitBlt 抓屏、合成及回退路径
0.12.5 修光标抖动/重影：WGC/DXGI 关闭原生光标（其位置属于泵帧时刻，与当前截区错位），统一按当前鼠标坐标用 numpy 合成一次彩色/单色光标；启动位置按可见圆钳制到虚拟屏，修鼠标靠屏幕边缘启动时镜头不可见
0.12.6 修非过滤路径光标拖尾：固定 capturekit DXGI 后端（include_cursor=False 明确禁用其软件光标），避免 auto/WGC 在部分系统仍交付含光标帧；启动日志改打印真实 backend_name
0.12.7 修 0.12.6 后端名写错：capturekit 枚举值是 dxgi 而非 dda，旧值被判未知并回退 auto；真实 backend_name 延至泵线程首帧后打印（frames() 为惰性启动，此前打印为空）
0.12.8 修内容 Canvas 光标拖尾：源帧保持纯桌面，光标移到两个独立合成层（普通 + difference 反色），每帧仅更新位置；彩色/单色光标图像仅在句柄变化时上传，不再把光标写进待编码帧
0.12.9 修双指针：独立层改为 left/top 直接扣除热点×zoom、transform 仅 scale，避免 translate+scale 顺序造成偏心；指针进入可见圆时成对调用 ShowCursor 隐藏系统指针，离开/隐藏/退出均恢复
0.13.0 撤销 0.12.5~0.12.9 的独立光标层、Sprite 上传和 ShowCursor（多指针回归）；恢复普通路径原生光标，仅录屏重叠区在背景覆盖后用当前坐标 numpy 合成一次——保留用户实测该状态完全正常的组合
0.13.1 修旧位置残影：内容 Canvas 从 clearRect+source-over 改为 globalCompositeOperation=copy 整帧覆盖，禁止上一帧光标像素参与当前帧混合；不改采集和光标路径
0.14.0 光标收口到唯一 JS drawMarker：截图固定不含系统光标，Python 不再合成；默认画居中假箭头，show_cursor 仅控制该标记；系统真实指针进入可见圆时隐藏、离开/退出恢复
0.15.0 支持真实光标动画：撤销 drawMarker 假箭头，改 JS 独立真实光标层（普通+difference 反色）；Python 每 1/30s 重读当前光标图像，兼容 hCursor 不变的动画帧，像素相同则不上传；位置仍每帧独立更新
0.15.1 排查多指针来源：重新固定 dxgi + include_cursor=False（0.13 回 auto 后无法保证截图无光标）；ShowCursor 转换打印真实计数，区分采集光标、JS 光标和系统真实指针
0.15.2 JS 光标收敛为唯一 Canvas：移除 difference 反色第二图层；单色光标的反色像素直接映射为白色可见像素，保留动画帧更新，排除 JS 双图层造成双指针
0.16.0 按诊断结果移除 JS 光标：关闭 JS 后仍有抖动指针证明其来自抓图帧，截区改用该帧 DXGI 光标坐标；进圈的正常指针是系统真实指针，ShowCursor 无效，改逐拍 SetCursor(NULL) 并在离开/退出恢复；录屏重叠区按同一帧坐标合成
0.17.0 消除双时钟抖动：截图 include_cursor=False，删除泵帧光标元数据及 current/frame 坐标回退；截区只按当前 cur 居中，所有模式统一用 cur-x-hotspot 合成真实光标（非边缘时恒定），动画仅每 1/30s 更新图像，JS 不参与光标
0.18.0 移除 NumPy/capturekit 依赖：WGC 与 PrintWindow 双缓冲改用固定 bytearray + C 层按行复制；真实光标动画用掩码查表与局部 Alpha 合成；随机哨兵保留，静止跳帧改用 bytes 精确比较
0.18.1 修 high→low 闸门在 need 之后计算而可能空过；新增 30Hz 光标精灵轮询，低频待机时动画换帧立即续高频，不再等待 low_interval
0.18.2 整帧精确比较直接驱动升频/续高频，随机点未命中也不再漏掉插入符等小范围闪烁；随机哨兵保留块定位、热度与诊断，移除失效的 min_blocks 门槛
0.19.0 状态机改为 high 由哨兵检测、未命中再由 bytes 复核，相同才立即降 low；low 仅 bytes 精确比较升 high；移除 low 加密采样、密检闸门和固定 1.5s 冷却
0.19.1 高频降频加入 stable_delay=0.5s 连续静默确认，哨兵未命中且 bytes 相同才计时，任何变化重新计时，消除插入符等周期闪烁造成的 high/low 抖动
0.19.2 清理 PyCharm 增强警告：原生调用异常类型收窄，线程保活边界局部豁免；COM 结构体 CapWords、回调未用形参、局部大写及外部变量遮蔽修正，不改变状态机
0.19.3 修剩余检查：双缓冲列表显式可空类型、DDA hr 初始化 int、窗口枚举回调改名；主循环宽异常豁免移至 try 语句
0.19.4 自有 WGC 成员 _backs 同样显式声明为 list[_PixelBuffer | None]，修 PyCharm 最后一项赋值类型警告
0.9.13 哨兵随机化第二形态·区域增量；EWA 档加 RCAS 锐化 pass（观感偏暗系无锐化对比错觉，仿真证实 DC 中性）：小区域变化（<=1/3 块）只传变化块、客户端 putImageData 局部更新；跳帧/换档/链超长自动整帧重同步防错位累积；哨兵检测域=原始抓屏图，lanczos 档变化块映射到输出域并外扩一圈（核渗余量数学覆盖）根除边界马赛克
0.9.11 新增第四档 EWA LanczosSharp（Jinc）：WebGL2 极坐标圆形支持域 + LUT + 权重归一化；
       参数与 mpv 一致（blur=0.9812505837223707），同步 readPixels 回读；WebGL2 不可用时回退 JS
0.9.10 首屏即应用 CFG 直径，修首次滚轮从默认 600 跳变；新增 --admin 按需 UAC 提权；
       拖动按当前可见圆直径钳制，透明区仍可探出屏幕，可见圆不再被拖出虚拟屏
0.9.9  谨慎评审：修复 GDI 位图仍选入 DC 就删除导致的泄漏；置顶检测改查实际 Z 序；
       LL 钩子识别左右 Alt、抑制热键自动重复，并兜底单个热键注册失败；托盘调倍/光标切换立即补帧
0.9.8  修复画面冻结真凶：回滚 0.9.1 引入的 id<=lastId 误判——deflate 异步路径中当前帧解压完成时 lastId 已等于 id，<= 恒真导致每帧被丢弃、putImageData 永不执行（B1/B2/B3 二分定位；评审建议本身有误，已还原为 <）
0.9.7  WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS 注入 --disable-backgrounding-occluded-windows 等三件套：根治"遮挡后台化"导致的画面冻结（JS 正常、日志全绿、像素不更新）
0.9.6  FSR 输出改同步 readPixels 回读（drawImage(离屏GL canvas) 在部分 WebView2 上静默不刷新，是 0.9.5 画面冻结的最大嫌疑）；红果类抢键鼠应用建议管理员身份运行
0.9.5  卡死诊断：停摆看门狗（>3s 无帧打印 need/busy/inflight/visible/frame_id）；置顶重申改为失去置顶时才执行；删除 Python 侧冗余 alpha 填充（JS 已写 alpha，省 6ms/帧）
0.9.4  偶发几帧不更新：JS ImageData 缓冲复用+解码/换序单循环（减 GC 停顿）；红果上 Alt 失效：state_loop 周期重申置顶（应用自置顶曾盖住放大镜）
0.9.3  评审修订：setScale 撤销 dsf 除法（物理直径=DMAX*s，与 WebView2 补偿与否无关；拖动坐标 dsf 换算保留）；异常路径补降频睡眠防热循环；dispatch 失败归还 inflight；encode 注释/join 超时/WM_QUIT 常量/GetDpiForWindow 签名
0.9.2  Alt 响应提速：LL 钩子在 Alt 按下/抬起瞬间翻转点击穿透（原抓屏线程轮询最坏 33ms，期间 Alt 按键会被前台程序吃掉），轮询保留兜底
0.9.1  代码评审修订：托盘图标 IDI_APPLICATION=0x7F00（原 0x7F02 是问号）；退出竞态修复（WM_QUIT 通知 control_loop 真正执行托盘/钩子清理 + join 线程后再关 GDI）；抓屏/lanczos alpha 兜底防镜头透明；zoom 钳制统一 3x；隐藏时按低频节拍睡；capture_loop 整体异常防护；帧去重 id<=lastId；DPI dsf 换算（拖动+setScale）；auto 编码每 900 帧重探；哨兵去切片；PPT 全屏 toggle 打日志；注释修正
0.9.0  新增 FSR 1.0 放大档（AMD FidelityFX WebGL2 两段式着色器，MIT 移植自 agyild mpv 版）；托盘「放大算法」js→lanczos→fsr 三循环；切换档时重置 FSR 中间纹理+src 画布防残留花屏；WebGL2 不可用时静默回退 JS 平滑
0.8.5  LANCZOS 档增加 UnsharpMask 锐化（CFG["unsharp"] 可关）
0.8.4  假箭头尖端精确对圆心；单色光标掩码平面行序翻转（GetDIBits 正高度 bottom-up，垂直不对称光标此前上下颠倒）
0.8.3  中心标记位置改由可见圆包围盒反算（getBoundingClientRect → canvas 坐标），对 transform 缩放/原点/视口差异稳健
0.8.2  拖动改自实现（pointer capture + SetWindowPos）：拖出屏幕顶边不再被系统弹回，吸附也消失；窗口可探出边缘，可见圆钳制在虚拟屏内
0.8.1  直径范围 150~600；DMAX 提至 600（缩放比 0.25~1.0，无需放大拉伸，清晰度最高）；尺寸钳制收进 resize_lens 统一漏斗
0.8.0  架构改 transform 缩放：窗口固定 360，滚轮调直径=CSS scale（内容+边框一体缩放，几何不动，残影/双圈/错位整类问题根除）；删除 setSize/快照回填/藏圈恢复全套
0.7.5  红圈回 CSS border 绘制（canvas drawRing 移除）；resize 先藏边框→改尺寸→延时恢复的顺序继续由 resize_lens 保证，无双圈闪现
0.7.4  resize 顺序：先藏圈→改尺寸→补帧→0.15s 后恢复圈，消除缩小残影；resize_lens 的 call_js 全部收进 view.dispatch（修托盘路径静默失败）
0.7.3  红圈改按窗口实时尺寸（window.innerWidth）绘制：消除 canvas 尺寸异步落后导致的圈/窗错位
0.7.2  红圈从 CSS border 移入 canvas 绘制：resize 时旧圈随快照连续形变，消除新旧双圈闪现
0.7.1  交互修复：resize 中心锚定（光标不被甩出）、resize/调倍数强制立即补帧 + setSize 快照回填（消除低频态透明闪烁）、右键拖改倍数改 Pointer Events 指针捕获（拖出窗口可继续）
0.7.0  Alt 交互：滚轮调窗口直径（50~300，步进 20）；Alt+右键上下拖调放大倍数（1.0x~3.0x，步进 0.25）
0.6.9  中心标记改两态循环（红十 ⇄ 无/真光标），消除三态路过「箭头替身」造成的误解
0.6.8  中心标记与真光标互斥：标记非 none 时不画真光标；光标诊断日志静默（保留加载一行）
0.6.7  单色光标时序修复：_draw_mono 改到 GetDIBits 之后执行（此前每帧画完即被 GetDIBits 覆盖，光标隐形）
0.6.6  单色光标合成修正：dest=(dest AND and) XOR xor 完整四组合（修纯反色型 I 光束隐形）；去掉 _draw_mono 错误 staticmethod 装饰器
0.6.5  SetConsoleCtrlHandler：Ctrl+C/关控制台走 terminate 正常退出，根除回调内 KeyboardInterrupt traceback；光标路径加诊断日志
0.6.4  单色光标隐形修复：1bpp 行距 4 字节对齐（DPI 缩放光标 48px 时旧公式整行错位）；AND/XOR 平面自动判定；退出路径加拦截打点定位 traceback
0.6.3  单色光标（I 光束）改掩码手动合成，绕开 DrawIconEx 的驱动相关 ROP 问题；finally 清理段整体 KeyboardInterrupt 兜底；新增 cursor_mask_swap 开关防黑白颠倒
0.6.2  单色光标（I 光束）异常修复：DIB section 改 bottom-up；文件级压禁 finally 不可达误报（待改库 run() 标注治本）
0.6.1  traceback：sys.unraisablehook 静默 ctypes 边界 KeyboardInterrupt（send try 生效前的 trampoline 入口）；光标黑方块：位图改 CreateDIBSection；bool(running) 防窄化误报
0.6.0  真光标画进画面（DrawIconEx+热点对齐，默认开，托盘可关）；中心标记默认改无；send 整体 try 兜住 finally 抢锁打断的 Ctrl+C
0.5.5  修复：托盘命令 call_js 统一走 view.dispatch（标记/平滑切换失效根因）；send 内捕获 KeyboardInterrupt 止住退出 traceback；control_loop 循环重构消除不可达误报；running 显式 bool 标注
0.5.4  托盘菜单标注快捷键（\t 右对齐）；新增「PPT 全屏唤醒」菜单项（等价 Ctrl+Alt+M）
0.5.3  托盘「中心标记」三态循环：红十 / 鼠标指针 / 无
0.5.2  警告清零：Image.Resampling.LANCZOS 枚举写法；pyright ignore 挪到行尾（Pylance 不认独立上一行）
0.5.1  修复：LANCZOS 模式色反（双重 BGRA/RGBA 交换）
0.5.0  画质：LANCZOS 放大通道（CFG["scale"]，需 Pillow）＋托盘「LANCZOS 画质」「平滑放大」开关；14 个静态警告清零（WinError(descr=)、encode_frame 去 w/h、遮蔽改名、except OSError 等）
0.4.3  哨兵：像素增量阈值(>24/255)滤微光、min_blocks 可配、只在低频→高频翻转时打印；perf 加 trip 计数
0.4.2  timeBeginPeriod(1) 修 sleep 超睡（高频态跑满 fps）；perf 改区间速率；哨兵输出变化块数
0.4.1  诊断：高低频切换打印原因、perf 加背压丢帧计数
0.4.0  哨兵随机化自适应帧率（低频分块随机像素对比，变化升高频+冷却期）；CAPTUREBLT 实验开关；perf 显示实时 fps 与高低频状态
0.3.4  托盘新增 deflate 压缩开关（勾选态显示当前模式）
0.3.3  退出清理：Ctrl+C 转统一流程、主动销毁宿主窗口并抽干消息队列，缓解 WebView2 退出 1412 噪音
0.3.2  修复：页面接上 __window_start_move（按住 Alt 可拖动）；托盘菜单加圆圈大小 ±50
0.3.1  修复：wintypes 无 HCURSOR/HBRUSH，WNDCLASSW 该两字段用 HANDLE
0.3.0  实机修复：系统托盘(原始 Win32 零依赖)、WH_KEYBOARD_LL 热键兜底、
       WDA_EXCLUDEFROMCAPTURE 修复自捕获全红、光标静止降频抓屏
0.1.0  初版：GDI 抓屏推流 + 圆形放大镜 + PPT 全屏状态机
0.2.0  两轮评审修订：resize 前后端同步(setSize)、GDI 句柄复用(CaptureCtx)、
       DPI 老系统降级(argtypes 挪入 hasattr 分支)、DRAG_VK 拖动键可配、
       默认编码 auto；实机修复：热键 W/A 双名防御注册+诊断、
       抓屏分段计时(blt/dib) 定位 BitBlt 慢的来源
```
