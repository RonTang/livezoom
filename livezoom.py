# -*- coding: utf-8 -*-
"""
livezoom.py — 桌面圆形放大镜（基于 pyminiwebview 透明桌宠模式）

需求映射
- 圆形区域显示鼠标附近的放大内容   : WGC/DXGI 抓屏 -> base64 -> 页面 Canvas（圆形裁剪）
- 大小 / 倍数可调                  : CFG["diameter"] / CFG["zoom"]
- 边框线型 / 颜色 / 无边框可调       : CFG["border_*"]
- 可拖动位置                        : 按住 Alt 临时取消点击穿透，用 __window_start_move() 拖
- 放大不影响鼠标操作                 : 默认 set_click_through(True)
- PPT 全屏自动隐藏 / 快捷键唤醒      : 前台进程检测 + RegisterHotKey 线程
- 非 PPT 全屏自动显示 / 快捷键隐藏    : 同上

依赖: pyminiwebview >= 0.1.9（透明桌宠模式 + set_click_through）
运行: python livezoom.py（红果等提权应用抢输入时：python livezoom.py --admin）
快捷键: Ctrl+Alt+H 显示/隐藏   Ctrl+Alt+M PPT 全屏期间临时唤醒
版本: 0.9.12 (2026-11-25)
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
"""

# pyright: reportUnreachableCode=false
# ↑ 库将 run() 标注为 NoReturn，导致 finally 被误报不可达（实际 terminate 后正常返回）。
# 治本：改 pyminiwebview 的 run() 标注后，本行即可删除。

__version__ = "0.19.4"

import base64
from array import array
import math
import struct
import zlib
import json
import random
import subprocess
import ctypes
import ctypes.wintypes as wt
import threading
import time
import traceback

_NATIVE_ERRORS = (OSError, AttributeError, TypeError, ValueError, RuntimeError,
                  ctypes.ArgumentError)

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

# Win32 函数签名（必须在创建任何窗口之前设置好）
user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.GetCursor.restype = wt.HANDLE
user32.SetCursor.argtypes = [wt.HANDLE]
user32.SetCursor.restype = wt.HANDLE
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindow.restype = wt.HWND
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetShellWindow.argtypes = []
user32.GetShellWindow.restype = wt.HWND
user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
user32.PrintWindow.restype = wt.BOOL
user32.EnumWindows.argtypes = [ctypes.c_void_p, wt.LPARAM]
user32.EnumWindows.restype = wt.BOOL
user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL
user32.PaintDesktop.argtypes = [wt.HDC]
user32.PaintDesktop.restype = wt.BOOL
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.MonitorFromWindow.restype = wt.HANDLE
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.c_void_p]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]

gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.PatBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.DWORD]
gdi32.SaveDC.argtypes = [wt.HDC]
gdi32.SaveDC.restype = ctypes.c_int
gdi32.RestoreDC.argtypes = [wt.HDC, ctypes.c_int]
gdi32.SelectClipRgn.argtypes = [wt.HDC, wt.HANDLE]
gdi32.CreateRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.CreateRectRgn.restype = wt.HANDLE
gdi32.SetViewportOrgEx.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT,
                            ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
gdi32.GetObjectW.argtypes = [wt.HGDIOBJ, ctypes.c_int, ctypes.c_void_p]
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]

kernel32.OpenProcess.restype = wt.HANDLE
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD,
                                                ctypes.c_void_p, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.SetConsoleCtrlHandler.argtypes = [ctypes.c_void_p, wt.BOOL]
try:
    _psapi = ctypes.windll.psapi
    _psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD]
except _NATIVE_ERRORS:
    _psapi = None

def _rss_mb():
    """进程工作集（MB）。PROCESS_MEMORY_COUNTERS: DWORD cb + DWORD PageFaultCount
    占第一个 size_t，随后 PeakWorkingSetSize=1、WorkingSetSize=2。失败返回 -1。"""
    if _psapi is None:
        return -1.0
    class _PMI(ctypes.Structure):
        _fields_ = [("v", ctypes.c_byte * 80)]
    pmi = _PMI()
    if _psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(pmi), 80):
        vals = ctypes.cast(ctypes.byref(pmi), ctypes.POINTER(ctypes.c_size_t))
        return vals[2] / 1048576.0
    return -1.0
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]

shell32 = ctypes.windll.shell32
shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.c_void_p]
shell32.IsUserAnAdmin.argtypes = []
shell32.IsUserAnAdmin.restype = wt.BOOL
shell32.ShellExecuteW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR,
                                   wt.LPCWSTR, wt.LPCWSTR, ctypes.c_int]
shell32.ShellExecuteW.restype = wt.HINSTANCE

user32.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
user32.SetWindowDisplayAffinity.restype = wt.BOOL
user32.LoadIconW.restype = wt.HICON
user32.LoadIconW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
user32.RegisterClassW.restype = wt.ATOM
user32.RegisterClassW.argtypes = [ctypes.c_void_p]
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DestroyWindow.argtypes = [wt.HWND]
user32.CreatePopupMenu.restype = wt.HMENU
user32.AppendMenuW.restype = wt.BOOL
user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, wt.UINT, wt.LPCWSTR]
user32.TrackPopupMenu.restype = ctypes.c_int
user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wt.HWND, ctypes.c_void_p]
user32.DestroyMenu.argtypes = [wt.HMENU]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, wt.HINSTANCE, wt.DWORD]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetCursorInfo.argtypes = [ctypes.c_void_p]
user32.GetIconInfo.argtypes = [wt.HANDLE, ctypes.c_void_p]
user32.DrawIconEx.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, wt.HANDLE,
                              ctypes.c_int, ctypes.c_int, wt.UINT,
                              wt.HANDLE, wt.UINT]
user32.TranslateMessage.argtypes = [ctypes.c_void_p]
user32.PeekMessageW.restype = wt.BOOL
user32.PeekMessageW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.UINT, wt.UINT]
user32.DispatchMessageW.argtypes = [ctypes.c_void_p]

# DPI 感知：必须在创建窗口前调用（否则抓屏物理坐标与窗口逻辑尺寸错位）。
# SetProcessDpiAwarenessContext 是 Win10 1607+ 才有，老系统降级 SetProcessDPIAware。
if hasattr(user32, "SetProcessDpiAwarenessContext"):
    # 签名必须在探测成功后才设置：老系统没有该导出，顶部直接 argtypes 会在导入期崩掉
    user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
else:
    user32.SetProcessDPIAware()

# Windows 默认定时器分辨率 15.6ms，会让 time.sleep(21ms) 睡到 30~40ms，拖垮抓帧节拍。
# 提到 1ms 后高频态才能真正按 fps 跑满；退出时恢复。
winmm = ctypes.windll.winmm
winmm.timeBeginPeriod(1)

import sys

_unraisable_orig = sys.unraisablehook
def _unraisable_quiet(args):
    """send 在原生消息循环的 ctypes 回调边界内执行，Ctrl+C 若在 trampoline 入口
    （send 的 try 生效前）被投递，会以 unraisable 形式打印 traceback。
    退出阶段的 KeyboardInterrupt 一律静默；其余异常走默认 hook。"""
    if args.exc_type is KeyboardInterrupt:
        print("[exit] unraisable KeyboardInterrupt 已拦截", flush=True)
        return
    _unraisable_orig(args)
sys.unraisablehook = _unraisable_quiet

# 防 Chromium 遮挡后台化：红果等 topmost 应用前台时，遮挡追踪器按矩形判定本窗口
# "被完全遮挡"，渲染器被后台化——JS 照跑、帧照收，但合成器停帧（画面冻结、日志全绿）。
# WebView2 在浏览器进程启动时读取此环境变量，须在创建 WebView 之前设置。
import os
os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
    "--disable-backgrounding-occluded-windows "   # 关键：被遮挡也不后台化
    "--disable-backgrounding-timer-throttling "
    "--disable-renderer-backgrounding"
)

class _PixelBuffer:
    """固定大小 BGRA 缓冲；底层内存永不移动，可跨线程交替发布。"""
    __slots__ = ("w", "h", "data", "view", "_cview", "address")

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.data = bytearray(w * h * 4)
        self.view = memoryview(self.data)
        self._cview = (ctypes.c_ubyte * len(self.data)).from_buffer(self.data)
        self.address = ctypes.addressof(self._cview)


_BIT_ONE = tuple(bytes((value >> bit) & 1 for bit in range(7, -1, -1))
                 for value in range(256))
_BIT_ZERO = tuple(bytes(1 - ((value >> bit) & 1) for bit in range(7, -1, -1))
                  for value in range(256))

import pyminiwebview
from pyminiwebview_win32 import FramelessWindow
from pyminiwebview_helpers import call_js

# ------------------------- 配置 -------------------------
DMIN = 150                     # 可见圆最小直径（物理像素）
DMAX = 600                     # 窗口物理尺寸（固定不变）；可见圆直径 = CFG["diameter"]（150~600），经 CSS 缩放

CFG = {
    "diameter": 300,            # 可见圆形区域直径（物理像素）：150~600，经 transform 缩放实现
    "zoom": 2.0,                # 放大倍数
    "border_width": 3,          # 0 = 无边框
    "border_color": "#FF3B30",  # 边框颜色
    "border_style": "solid",    # solid / dashed / dotted
    "fps": 60,                  # 抓屏帧率
    "smoothing": True,          # 平滑放大（False = 像素块模式，整数倍放大时更锐利）
    "encode": "auto",           # raw | deflate | auto(默认)；deflate= zlib L1，文字内容最优；
                            # auto=先探测 10 帧锁定，之后每 900 帧重探（内容类型可能变）
    "perf_log": True,           # 每 300 帧打印各阶段耗时，实机调优用
    "filter_fps": 30,           # 镜头下方窗口的后台重绘帧率；前台鼠标抓帧不等待重绘
    "exclude_from_capture": True,  # True=对一切采集器隐身（EV/OBS 也拍不到放大镜）；
                                # False=保持 WDA_NONE，重叠区用 PrintWindow 实时重建镜头下方内容
    "low_interval": 0.2,        # 低频抓帧间隔（秒）：鼠标静止且无变化时每这么久抓一帧
    "stable_delay": 0.5,        # high→low 所需连续静默时长；变化会重新计时，防周期闪烁来回切换
    "sentinel_block_px": 32,    # 哨兵目标块边长（源像素）：grid=clamp(ceil(w/块长),2,grid_max)
                                # 块尺寸随圆大小恒定——块太大漏检小变化（光标占块面积比骤降）
    "sentinel_grid_max": 16,    # grid 上限：块数=grid²、总采样=块数×每块点数，CPU 随之增长
    "sentinel_samples": 2,      # 高频态每块基础采样（30Hz  regime，必须省 CPU）
    "sentinel_hot_bonus": 4,    # 热区额外采样点数上限（0=关闭热度偏置，纯均匀采样）
    "scale": "gllanczos",       # 默认 GL-Lanczos+USM（PIL 管线的 WebGL 复刻，画质等价、
                                # 像素重活在浏览器进程、零依赖）；WebGL2/扩展不可用时
                                # 自动回退 JS 平滑

    "marker": "cursor",           # cursor=当前坐标合成真实光标（含动画）| cross=红十 | none=无
    "show_cursor": True,          # 当前坐标单次合成真实光标；截图不含原生光标
}
DRAG_VK = 0x12                  # 按住临时取消穿透以便拖动：0x12=Alt 0x11=Ctrl 0x10=Shift 0x14=CapsLock
_DRAG_KEY_ALIASES = {           # LL 钩子通常报告左右键，而非通用修饰键
    0x10: {0x10, 0xA0, 0xA1},  # Shift / LShift / RShift
    0x11: {0x11, 0xA2, 0xA3},  # Ctrl / LControl / RControl
    0x12: {0x12, 0xA4, 0xA5},  # Alt / LMenu / RMenu
}
HOTKEY_TOGGLE = 1               # Ctrl+Alt+H  显示 / 隐藏（非 PPT 全屏状态下）
HOTKEY_WAKE   = 2               # Ctrl+Alt+M  PPT 全屏期间临时唤醒
PPT_PROCESSES = {"powerpnt.exe", "wpp.exe"}   # PPT / WPS 演示
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
VK_H, VK_M = 0x48, 0x4D
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
GW_HWNDFIRST = 0               # 同类型窗口中 Z 序最高的窗口
SRCCOPY = 0x00CC0020
SWP_NOZORDER, SWP_NOACTIVATE, SWP_NOSIZE, SWP_NOMOVE = 0x0004, 0x0010, 0x0001, 0x0002

# ------------------------- GDI 抓屏 -------------------------
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]

class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]

class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
                ("dwFlags", wt.DWORD), ("szDevice", wt.WCHAR * 32)]

class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD),
                ("hCursor", wt.HANDLE), ("ptScreenPos", wt.POINT)]

class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wt.BOOL), ("xHotspot", wt.DWORD), ("yHotspot", wt.DWORD),
                ("hbmMask", wt.HBITMAP), ("hbmColor", wt.HBITMAP)]

class BITMAP(ctypes.Structure):
    _fields_ = [("bmType", ctypes.c_long), ("bmWidth", ctypes.c_long),
                ("bmHeight", ctypes.c_long), ("bmWidthBytes", ctypes.c_long),
                ("bmPlanes", wt.WORD), ("bmBitsPixel", wt.WORD), ("bmBits", ctypes.c_void_p)]

class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", wt.BYTE * 8)]

class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT),
                ("uFlags", wt.UINT), ("uCallbackMessage", wt.UINT),
                ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD),
                ("szInfo", wt.WCHAR * 256), ("uTimeoutOrVersion", wt.UINT),
                ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", GUID), ("hBalloonIcon", wt.HICON)]

class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", ctypes.c_void_p),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HANDLE),   # wintypes 无 HCURSOR/HBRUSH，用 HANDLE
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]

# ------------------------- 系统托盘 -------------------------
WM_QUIT = 0x0012
WM_TRAY = 0x0401
ID_TRAY_TOGGLE, ID_TRAY_ZIN, ID_TRAY_ZOUT, ID_TRAY_DIN, ID_TRAY_DOUT, \
    ID_TRAY_ENC, ID_TRAY_SCALE, ID_TRAY_SMOOTH, ID_TRAY_MARKER, ID_TRAY_WAKE, ID_TRAY_CURSOR, \
    ID_TRAY_EXCLUDE, ID_TRAY_EXIT = \
    1001, 1002, 1003, 1004, 1005, 1007, 1008, 1009, 1010, 1011, 1012, 1013, 1006
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x01, 0x02, 0x04
NIM_ADD, NIM_DELETE = 0, 2

class TrayIcon:
    """原始 Win32 托盘图标（零第三方依赖）。
    左键单击触发 on_click()，右键弹出菜单，菜单项经 on_command(id) 回调。"""
    _wp = None   # wndproc 必须类级持有防 GC

    def __init__(self, tip, on_click, on_command, on_build_menu=None):
        self.on_click = on_click
        self.on_command = on_command
        self.on_build_menu = on_build_menu   # 可选：右键建菜单时追加自定义项
        TrayIcon._wp = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT,
                                          wt.WPARAM, wt.LPARAM)(self._wndproc)
        inst = kernel32.GetModuleHandleW(None)
        cls = WNDCLASSW()
        cls.lpfnWndProc = ctypes.cast(TrayIcon._wp, ctypes.c_void_p)
        cls.hInstance = inst
        cls.lpszClassName = "livezoom_tray_v1"
        if not user32.RegisterClassW(ctypes.byref(cls)):
            raise ctypes.WinError(descr="RegisterClassW 失败")
        # HWND_MESSAGE(-3)：只收消息，不显示窗口
        self.hwnd = user32.CreateWindowExW(0, "livezoom_tray_v1", "", 0,
                                             0, 0, 0, 0, wt.HWND(-3), None, inst, None)
        if not self.hwnd:
            raise ctypes.WinError(descr="CreateWindowExW 失败")
        self.icon = user32.LoadIconW(None, wt.LPCWSTR(0x7F00))   # IDI_APPLICATION=0x7F00（0x7F02 是问号）
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self.icon
        nid.szTip = tip[:127]
        if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            raise ctypes.WinError(descr="Shell_NotifyIconW 失败")

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAY:
            if lparam == 0x0202:                       # WM_LBUTTONUP
                self.on_click()
            elif lparam == 0x0205:                     # WM_RBUTTONUP
                pt = wt.POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                menu = user32.CreatePopupMenu()
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_TOGGLE, "显示 / 隐藏\tCtrl+Alt+H")
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_WAKE, "PPT 全屏唤醒\tCtrl+Alt+M")
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_ZIN, "放大 +0.5")
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_ZOUT, "缩小 -0.5")
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_DIN, "圆圈加大 +50")
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_DOUT, "圆圈缩小 -50")
                if self.on_build_menu:
                    self.on_build_menu(menu)
                user32.AppendMenuW(menu, 0x0800, 0, None)            # MF_SEPARATOR
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_EXIT, "退出")
                user32.SetForegroundWindow(hwnd)
                cmd = user32.TrackPopupMenu(menu, 0x0128,   # RETURNCMD|RIGHTALIGN|BOTTOMALIGN
                                            pt.x, pt.y, 0, hwnd, None)
                user32.PostMessageW(hwnd, 0x0000, 0, 0)  # WM_NULL：让菜单正确消失
                user32.DestroyMenu(menu)
                if cmd:
                    self.on_command(cmd)
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def close(self):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        user32.DestroyWindow(self.hwnd)

# ------------------------- LL 键盘钩子（热键兜底） -------------------------
_LL_HOOK = None
_ll_cb_ref = None

def install_ll_hook(on_key, on_alt=None):
    """WH_KEYBOARD_LL 全局键盘钩子：RegisterHotKey 不可用时兜底。
    on_key(vk) 在 Ctrl+Alt+H / Ctrl+Alt+M 首次按下时触发（与 MOD_NOREPEAT 一致）；
    on_alt(pressed) 在拖动键按下/抬起瞬间触发，支持左右修饰键。"""
    global _LL_HOOK, _ll_cb_ref
    drag_keys = _DRAG_KEY_ALIASES.get(DRAG_VK, {DRAG_VK})
    hotkeys_down = set()

    def _proc(code, wparam, lparam):
        if code >= 0:
            vk = ctypes.cast(lparam, ctypes.POINTER(wt.DWORD)).contents.value
            is_down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            is_up = wparam in (WM_KEYUP, WM_SYSKEYUP)
            if on_alt is not None and vk in drag_keys and (is_down or is_up):
                on_alt(is_down)
            if vk in (VK_H, VK_M):
                if is_up:
                    hotkeys_down.discard(vk)
                elif is_down:
                    modifiers_down = (
                        bool(user32.GetAsyncKeyState(0x11) & 0x8000)
                        and bool(user32.GetAsyncKeyState(0x12) & 0x8000)
                    )
                    if modifiers_down and vk not in hotkeys_down:
                        hotkeys_down.add(vk)
                        on_key(vk)
        return user32.CallNextHookEx(_LL_HOOK, code, wparam, lparam)

    _ll_cb_ref = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                    wt.WPARAM, wt.LPARAM)(_proc)
    _LL_HOOK = user32.SetWindowsHookExW(13, ctypes.cast(_ll_cb_ref, ctypes.c_void_p),
                                        kernel32.GetModuleHandleW(None), 0)
    return bool(_LL_HOOK)

class _PrintWindowCtx:
    """复用的 GDI 位图，供后台线程离屏渲染窗口或保存一帧重建结果。"""
    def __init__(self, screen):
        self.screen = screen
        self.mem = gdi32.CreateCompatibleDC(screen)
        self.bmp = None
        self.default_bmp = None
        self.w = self.h = 0
        self.pixels = None

    def ensure(self, w, h):
        if (w, h) == (self.w, self.h):
            return True
        bmp = gdi32.CreateCompatibleBitmap(self.screen, w, h)
        if not bmp:
            return False
        previous = gdi32.SelectObject(self.mem, bmp)
        if not previous:
            gdi32.DeleteObject(bmp)
            return False
        if self.default_bmp is None:
            self.default_bmp = previous
        if self.bmp:
            gdi32.DeleteObject(self.bmp)
        self.bmp = bmp
        self.w, self.h = w, h
        self.pixels = _PixelBuffer(w, h)
        return True

    def read(self):
        info = BITMAPINFO()
        hdr = info.bmiHeader
        hdr.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        hdr.biWidth = self.w
        hdr.biHeight = -self.h
        hdr.biPlanes = 1
        hdr.biBitCount = 32
        gdi32.GetDIBits(self.mem, self.bmp, 0, self.h, self.pixels.address,
                        ctypes.byref(info), 0)
        return self.pixels

    def render(self, hwnd):
        rc = wt.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            return None
        w, h = rc.right - rc.left, rc.bottom - rc.top
        if w <= 0 or h <= 0 or not self.ensure(w, h):
            return None
        if not user32.PrintWindow(hwnd, self.mem, 0x00000002):
            return None
        return rc

    def close(self):
        if self.bmp:
            if self.default_bmp:
                gdi32.SelectObject(self.mem, self.default_bmp)
            gdi32.DeleteObject(self.bmp)
            self.bmp = None
        self.default_bmp = None
        gdi32.DeleteDC(self.mem)


class AsyncWindowFilter:
    """后台实时重建镜头下方桌面；抓帧线程只复制最新完整背景，不等待 PrintWindow。"""
    def __init__(self, get_host, is_running, is_recordable):
        self.get_host = get_host
        self.is_running = is_running
        self.is_recordable = is_recordable
        self.fast = False
        self._lock = threading.Lock()
        self._front = None
        self._front_rect = None

    def run(self):
        screen = user32.GetDC(None)
        desktop = _PrintWindowCtx(screen)
        printers = {}
        backs: list[_PixelBuffer | None] = [None, None]
        back_index = 0
        announced = False
        try:
            while self.is_running():
                started = time.perf_counter()
                if not self.is_recordable():
                    time.sleep(0.05)
                    continue
                try:
                    rc = wt.RECT()
                    if user32.GetWindowRect(self.get_host(), ctypes.byref(rc)) and rc.right > rc.left and rc.bottom > rc.top:
                        rect = (rc.left, rc.top, rc.right, rc.bottom)
                        w, h = rect[2] - rect[0], rect[3] - rect[1]
                        back = backs[back_index]
                        if back is None or (back.w, back.h) != (w, h):
                            back = _PixelBuffer(w, h)
                            backs[back_index] = back
                        if desktop.ensure(w, h):
                            self._rebuild(back, desktop, rect, printers, screen)
                            with self._lock:
                                self._front, self._front_rect = back, rect
                            back_index = 1 - back_index
                            if not announced:
                                announced = True
                                print("[filter] WGC/DXGI + PrintWindow 后台重建已启用", flush=True)
                # noinspection PyBroadException
                except Exception as e:
                    print(f"[filter] 后台重建异常: {type(e).__name__}: {e}", flush=True)
                    time.sleep(0.2)
                fps = max(5, int(CFG.get("filter_fps", 30))) if self.fast else 4
                time.sleep(max(0.001, 1.0 / fps - (time.perf_counter() - started)))
        finally:
            desktop.close()
            for item in printers.values():
                item.close()
            user32.ReleaseDC(None, screen)

    def _rebuild(self, target, desktop, rect, printers, screen):
        left, top, right, bottom = rect
        w, h = right - left, bottom - top
        gdi32.PatBlt(desktop.mem, 0, 0, w, h, 0x00000042)
        saved = gdi32.SaveDC(desktop.mem)
        if saved:
            gdi32.SetViewportOrgEx(desktop.mem, -left, -top, None)
            user32.PaintDesktop(desktop.mem)
            gdi32.RestoreDC(desktop.mem, saved)
        target.view[:] = desktop.read().view
        shell = user32.GetShellWindow()
        if shell:
            self._print_over(target, shell, rect, printers, screen)
        windows = []
        host = self.get_host()
        callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def collect(window_hwnd, _):
            if (window_hwnd != host and window_hwnd != shell
                    and user32.IsWindowVisible(window_hwnd)
                    and not user32.IsIconic(window_hwnd)):
                rc = wt.RECT()
                if user32.GetWindowRect(window_hwnd, ctypes.byref(rc)) and not (
                        rc.right <= left or rc.left >= right or
                        rc.bottom <= top or rc.top >= bottom):
                    windows.append(window_hwnd)
            return True
        cb = callback_type(collect)
        user32.EnumWindows(cb, 0)
        for hwnd in reversed(windows):
            self._print_over(target, hwnd, rect, printers, screen)
        alive = set(windows)
        if shell:
            alive.add(shell)
        for hwnd in list(printers):
            if hwnd not in alive:
                printers.pop(hwnd).close()

    @staticmethod
    def _print_over(target, hwnd, rect, printers, screen):
        printer = printers.get(hwnd)
        if printer is None:
            printer = printers[hwnd] = _PrintWindowCtx(screen)
        rc = printer.render(hwnd)
        if rc is None:
            return
        left = max(rect[0], rc.left); top = max(rect[1], rc.top)
        right = min(rect[2], rc.right); bottom = min(rect[3], rc.bottom)
        if left < right and top < bottom:
            source = printer.read()
            row_bytes = (right - left) * 4
            target_left = left - rect[0]
            source_left = left - rc.left
            source_top = top - rc.top
            for dy in range(top - rect[1], bottom - rect[1]):
                ti = (dy * target.w + target_left) * 4
                si = ((source_top + dy - top + rect[1]) * source.w + source_left) * 4
                target.view[ti:ti + row_bytes] = source.view[si:si + row_bytes]

    def apply(self, raw, x, y, w, h, lens_hwnd):
        """用后台完整重建帧覆盖镜头区域；按行复制，不做逐像素 Python 运算。"""
        lr = wt.RECT()
        if not user32.GetWindowRect(lens_hwnd, ctypes.byref(lr)):
            return
        left = max(x, lr.left); top = max(y, lr.top)
        right = min(x + w, lr.right); bottom = min(y + h, lr.bottom)
        if left >= right or top >= bottom:
            return
        raw_view = memoryview(raw)
        blank = b"\x00\x00\x00\xff" * (right - left)
        for sy in range(top - y, bottom - y):
            start = (sy * w + left - x) * 4
            raw_view[start:start + len(blank)] = blank
        with self._lock:
            front, rect = self._front, self._front_rect
            if front is None:
                return
            left = max(left, rect[0]); top = max(top, rect[1])
            right = min(right, rect[2]); bottom = min(bottom, rect[3])
            if left < right and top < bottom:
                row_bytes = (right - left) * 4
                for sy in range(top - rect[1], bottom - rect[1]):
                    si = (sy * front.w + left - rect[0]) * 4
                    di = ((sy + rect[1] - y) * w + left - x) * 4
                    raw_view[di:di + row_bytes] = front.view[si:si + row_bytes]


class CursorCtx:
    """读取光标精灵；屏幕像素完全由 WGC/DXGI 提供。"""
    def __init__(self):
        self.screen = user32.GetDC(None)
        self.mem = gdi32.CreateCompatibleDC(self.screen)
        self._mono = {}
        self._sprites = {}
        self._sprite_refresh = {}
        self._animation_poll = 0.0
        self._animation_item = None
        self._animation_visible = False

    def _sprite(self, hcursor, refresh=False):
        cached = self._sprites.get(hcursor)
        if cached is not None and not refresh:
            return cached
        ii = ICONINFO()
        if not user32.GetIconInfo(hcursor, ctypes.byref(ii)):
            return None
        try:
            if ii.hbmColor:
                bm = BITMAP()
                gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(bm))
                w, h = bm.bmWidth, bm.bmHeight
                pixel_buffer = _PixelBuffer(w, h)
                pixels = pixel_buffer.data
                info = BITMAPINFO()
                hdr = info.bmiHeader
                hdr.biSize = ctypes.sizeof(BITMAPINFOHEADER)
                hdr.biWidth = w; hdr.biHeight = -h
                hdr.biPlanes = 1; hdr.biBitCount = 32
                gdi32.GetDIBits(self.mem, ii.hbmColor, 0, h, pixel_buffer.address,
                                ctypes.byref(info), 0)
                alpha = bytes(pixels[3::4])
                if not any(alpha) and ii.hbmMask:
                    visible = self._color_and_mask(ii.hbmMask, w, h)
                    for i, is_visible in enumerate(visible):
                        if is_visible:
                            pixels[i * 4 + 3] = 255
                    alpha = bytes(pixels[3::4])
                premul = array("H", [0]) * (w * h * 3)
                for i, a in enumerate(alpha):
                    if a:
                        si, di = i * 4, i * 3
                        premul[di] = pixels[si] * a
                        premul[di + 1] = pixels[si + 1] * a
                        premul[di + 2] = pixels[si + 2] * a
                result = (pixels, premul, alpha, ii.xHotspot, ii.yHotspot, w, h)
            else:
                mono = None if refresh else self._mono.get(hcursor)
                if mono is None:
                    mono = self._mono[hcursor] = self._load_mono_mask(
                        ii.hbmMask, announce=hcursor not in self._mono)
                w, h, stride, xor_p, and_p = mono
                and_m = self._mask_bits(and_p, w, h, stride, _BIT_ONE)
                xor_m = self._mask_bits(xor_p, w, h, stride, _BIT_ONE)
                result = (None, and_m, xor_m, ii.xHotspot, ii.yHotspot, w, h)
            self._sprites[hcursor] = result
            return result
        finally:
            if ii.hbmMask:
                gdi32.DeleteObject(ii.hbmMask)
            if ii.hbmColor:
                gdi32.DeleteObject(ii.hbmColor)

    @staticmethod
    def _mask_bits(data, w, h, stride, table):
        out = bytearray(w * h)
        for y in range(h):
            row = b"".join(table[value] for value in data[y * stride:(y + 1) * stride])
            out[y * w:(y + 1) * w] = row[:w]
        return out

    def _color_and_mask(self, hbm, w, h):
        stride = ((w + 31) // 32) * 4
        buf = (ctypes.c_ubyte * (stride * h))()
        info = BITMAPINFO()
        hdr = info.bmiHeader
        hdr.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        hdr.biWidth = w; hdr.biHeight = h
        hdr.biPlanes = 1; hdr.biBitCount = 1
        gdi32.GetDIBits(self.mem, hbm, 0, h, buf, ctypes.byref(info), 0)
        rows = b"".join(bytes(buf[y * stride:(y + 1) * stride])
                        for y in range(h - 1, -1, -1))
        return self._mask_bits(rows, w, h, stride, _BIT_ZERO)

    def poll_animation(self):
        """低频时也以 30Hz 检查光标小图；只有精灵换帧才唤醒整幅采集。"""
        if not CFG.get("show_cursor") or CFG.get("marker") == "cross":
            return False
        now = time.perf_counter()
        if now - self._animation_poll < 1.0 / 30:
            return False
        self._animation_poll = now
        ci = CURSORINFO()
        ci.cbSize = ctypes.sizeof(CURSORINFO)
        if not user32.GetCursorInfo(ctypes.byref(ci)):
            return False
        visible = bool(ci.flags & 1)
        if not visible:
            changed = self._animation_visible
            self._animation_visible = False
            self._animation_item = None
            return changed
        item = self._sprite(ci.hCursor, refresh=True)
        if item is None:
            return False
        self._sprite_refresh[ci.hCursor] = now
        pixels, aux, alpha_or_xor = item[:3]
        previous = self._animation_item
        changed = not self._animation_visible or previous is None or previous[0] != ci.hCursor
        if not changed:
            if pixels is None:
                changed = aux != previous[2] or alpha_or_xor != previous[3]
            else:
                changed = pixels != previous[1]
        self._animation_item = (ci.hCursor, pixels, aux, alpha_or_xor)
        self._animation_visible = True
        return changed

    def composite(self, raw, x, y, w, h, cursor_x, cursor_y):
        """按当前坐标合成一次真实光标；彩色 Alpha 与单色 AND/XOR 均保留。"""
        if not CFG.get("show_cursor") or CFG.get("marker") == "cross":
            return
        ci = CURSORINFO()
        ci.cbSize = ctypes.sizeof(CURSORINFO)
        if not user32.GetCursorInfo(ctypes.byref(ci)) or not (ci.flags & 1):
            return
        now = time.perf_counter()
        refresh = now - self._sprite_refresh.get(ci.hCursor, 0.0) >= 1.0 / 30
        item = self._sprite(ci.hCursor, refresh=refresh)
        if refresh:
            self._sprite_refresh[ci.hCursor] = now
        if item is None:
            return
        pixels, aux, alpha_or_xor, hx, hy, cw, ch = item
        ox, oy = cursor_x - x - hx, cursor_y - y - hy
        x0, y0 = max(0, ox), max(0, oy)
        x1, y1 = min(w, ox + cw), min(h, oy + ch)
        if x0 >= x1 or y0 >= y1:
            return
        sx0, sy0 = x0 - ox, y0 - oy
        count = x1 - x0
        if pixels is None:
            xor_m = alpha_or_xor
            for row in range(y1 - y0):
                si = (sy0 + row) * cw + sx0
                di = ((y0 + row) * w + x0) * 4
                for _ in range(count):
                    a, b = aux[si], xor_m[si]
                    if not (a and not b):
                        for channel in range(3):
                            value = raw[di + channel] if a else 0
                            raw[di + channel] = value ^ 255 if b else value
                    si += 1
                    di += 4
        else:
            premul = aux
            alpha = alpha_or_xor
            for row in range(y1 - y0):
                si = (sy0 + row) * cw + sx0
                di = ((y0 + row) * w + x0) * 4
                for _ in range(count):
                    a = alpha[si]
                    if a == 255:
                        pi = si * 4
                        raw[di:di + 3] = pixels[pi:pi + 3]
                    elif a:
                        pi, inv = si * 3, 255 - a
                        raw[di] = (premul[pi] + raw[di] * inv) // 255
                        raw[di + 1] = (premul[pi + 1] + raw[di + 1] * inv) // 255
                        raw[di + 2] = (premul[pi + 2] + raw[di + 2] * inv) // 255
                    si += 1
                    di += 4

    def _load_mono_mask(self, hbm, announce=False):
        """读单色光标的双平面掩码：位图高=2×光标高，按惯例上半 XOR 平面、下半 AND 平面。
        正高度 GetDIBits 输出 bottom-up：缓冲前 ch 行=位图下半=AND，后 ch 行=XOR。
        若渲染黑白颠倒，设 CFG["cursor_mask_swap"]=True。返回 (cw, ch, stride, xor, and)。"""
        bm = BITMAP()
        gdi32.GetObjectW(hbm, ctypes.sizeof(BITMAP), ctypes.byref(bm))
        cw, ch2 = bm.bmWidth, bm.bmHeight
        ch = max(1, ch2 // 2)
        stride = ((cw + 31) // 32) * 4       # DIB 行按 4 字节对齐（旧公式 2 字节对齐在
                                             # 32 宽时碰巧相等，DPI 缩放的 48+ 宽会整行错位）
        info = BITMAPINFO()
        hdr = info.bmiHeader
        hdr.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        hdr.biWidth = cw
        hdr.biHeight = ch2
        hdr.biPlanes = 1
        hdr.biBitCount = 1
        hdr.biCompression = 0
        buf = (ctypes.c_ubyte * (stride * ch2))()
        gdi32.GetDIBits(self.mem, hbm, 0, ch2, buf, ctypes.byref(info), 0)
        data = bytes(buf)
        first, second = data[:ch * stride], data[ch * stride:]
        # 自动判定平面归属：AND 平面背景全 1（光标只占小区域），1 位多的那半是 AND
        ones_first = int.from_bytes(first, "little").bit_count()
        ones_second = int.from_bytes(second, "little").bit_count()
        and_p, xor_p = (first, second) if ones_first >= ones_second else (second, first)
        if CFG.get("cursor_mask_swap"):          # 个别系统黑白颠倒时的手动兜底
            and_p, xor_p = xor_p, and_p
        # GetDIBits 正高度输出是 bottom-up：把两个平面翻回 top-down，
        # 否则垂直不对称的单色光标（十字/禁止符等）合成出来上下颠倒
        def _flip(plane):
            return b"".join(plane[(ch - 1 - r) * stride:(ch - r) * stride] for r in range(ch))
        xor_p, and_p = _flip(xor_p), _flip(and_p)
        if announce:
            print(f"[cursor] 单色光标 {cw}x{ch} 已加载（AND 平面={'half1' if ones_first >= ones_second else 'half2'}）",
                  flush=True)
        return cw, ch, stride, xor_p, and_p

    def close(self):
        gdi32.DeleteDC(self.mem)
        user32.ReleaseDC(None, self.screen)


# ------------------------- DXGI Desktop Duplication 快速抓屏 -------------------------
# BitBlt 的 ~10ms 是「每次调用向 DWM 买同步门票」的固定税；DDA 直接消费合成器产出：
# AcquireNextFrame 非阻塞取最新桌面纹理，CopySubresourceRegion 只拷需要的 w×h，
# Map 读回 BGRA。附带红利：桌面纹理含系统光标（DrawIconEx hack 与抓不到
# 合成光标的问题一并消失）、无新帧时内容必然未变（与哨兵/reskip 逻辑完美契合）、
# 尊重 WDA_EXCLUDEFROMCAPTURE（自捕获防护沿用）。任一环节失败即整体回退 BitBlt。
# 注意：COM vtable 索引经仔细核对但在沙箱无法实测，首跑如有异常请带日志反馈。
try:
    _d3d11 = ctypes.windll.d3d11
except _NATIVE_ERRORS:
    _d3d11 = None
class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", wt.BYTE * 8)]

def _mk_guid(d1, d2, d3, d4):
    g = _GUID()
    g.Data1, g.Data2, g.Data3 = d1, d2, d3
    g.Data4 = (wt.BYTE * 8)(*d4)
    return g

_IID_ID3D11Texture2D = _mk_guid(0x6F15AAF2, 0xD208, 0x4E89, (0x9A,0xB4,0x48,0x95,0x35,0xD3,0x4F,0x9C))
_IID_IDXGIDevice     = _mk_guid(0x54EC77FA, 0x1377, 0x44E6, (0x8C,0x32,0x88,0xFD,0x5F,0x44,0xC8,0x4C))
_IID_IDXGIOutput1    = _mk_guid(0x00CDDEA8, 0x939B, 0x4B83, (0xA3,0x40,0xA6,0x85,0x22,0x66,0x66,0xCC))
_IID_IDXGIResource   = _mk_guid(0x035F3AB4, 0x482E, 0x4E50, (0xB4,0x1F,0x8A,0x7F,0x8B,0xD8,0x96,0x0B))

_DXGI_FORMAT_B8G8R8A8_UNORM = 87
_D3D11_USAGE_STAGING = 3
_D3D11_CPU_ACCESS_READ = 0x20000
_DXGI_ERROR_ACCESS_LOST = 0x887A0026
_DXGI_ERROR_WAIT_TIMEOUT = 0x887A0027

class _D3D11Box(ctypes.Structure):
    _fields_ = [("left", wt.UINT), ("top", wt.UINT), ("front", wt.UINT),
                ("right", wt.UINT), ("bottom", wt.UINT), ("back", wt.UINT)]

class _D3D11Mapped(ctypes.Structure):
    _fields_ = [("pData", ctypes.c_void_p), ("RowPitch", wt.UINT), ("DepthPitch", wt.UINT)]

class _D3D11Tex2DDesc(ctypes.Structure):
    _fields_ = [("Width", wt.UINT), ("Height", wt.UINT), ("MipLevels", wt.UINT),
                ("ArraySize", wt.UINT), ("Format", wt.UINT),
                ("SampleCount", wt.UINT), ("SampleQuality", wt.UINT),
                ("Usage", wt.UINT), ("BindFlags", wt.UINT),
                ("CPUAccessFlags", wt.UINT), ("MiscFlags", wt.UINT)]

class _DxgiOutduplFrameInfo(ctypes.Structure):
    _fields_ = [("LastPresentTime", ctypes.c_int64), ("LastMouseUpdateTime", ctypes.c_int64),
                ("AccumulatedFrames", wt.UINT), ("RectsCoalesced", wt.BOOL),
                ("ProtectedContentMaskedOut", wt.BOOL),
                ("PointerX", ctypes.c_long), ("PointerY", ctypes.c_long),
                ("PointerVisible", wt.BOOL), ("Pad", wt.UINT),
                ("TotalMetadataBufferSize", wt.UINT), ("PointerShapeBufferSize", wt.UINT)]

class _DxgiOutputDesc(ctypes.Structure):
    _fields_ = [("DeviceName", wt.WCHAR * 32), ("DesktopCoordinates", wt.RECT),
                ("AttachedToDesktop", wt.BOOL), ("Rotation", wt.UINT), ("Monitor", wt.HMONITOR)]

def _vfn(ptr, idx, restype, argtypes):
    """按 vtable 索引取 COM 方法，返回已绑定 this 的函数（IUnknown 3 + IDXGIObject 4
    = 基址 7 起算各接口自身方法）。调用时不用再传对象指针。"""
    vt = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    fn = proto(vt[idx])
    return lambda *args: fn(ptr, *args)

class DDACapture:
    """DXGI Desktop Duplication 抓屏。grab(x,y,w,h) 返回内部 BGRA 缓冲；
    无新帧时返回上一缓冲（内容必然未变）。失败返回 None 由调用方回退 BitBlt。"""
    def _err(self, where, msg):
        """首错打印一次——静默回退是安全设计，但首因必须留证。
        msg 可为异常对象或错误描述（如 hex(hr)）。"""
        if not getattr(self, "_err_reported", False):
            self._err_reported = True
            print(f"[dda] {where}（此后静默回退 BitBlt）: {msg}", flush=True)

    def __init__(self):
        self.ok = False
        self._fails = 0   # 输出级连续失败计数；持续失败则整会话禁用，免每帧重试烧钱
        self.last_blt = self.last_dib = 0.0
        self.dev = self.ctx = None
        self.outputs = {}      # index -> {dupl, left, top, staging, sw, sh}
        self.buf = None
        self.w = self.h = 0
        if _d3d11 is None:
            return
        self.adapter = None
        self.factory = None
        self._mode = None     # "unknown"（显式适配器+UNKNOWN）或 "hardware"（NULL+HARDWARE）
        try:
            self._make_device("unknown")   # DDA 规范路径优先
        except _NATIVE_ERRORS:
            pass
        if not self.dev:
            try:
                self._make_device("hardware")
            except _NATIVE_ERRORS:
                pass
        self.ok = bool(self.dev)

    def _make_device(self, mode):
        if self.dev:
            try: _vfn(self.dev, 2, wt.ULONG, [])( )
            except _NATIVE_ERRORS: pass
            self.dev = self.ctx = None
        for i in list(self.outputs):
            self._drop(i)
        create = ctypes.WINFUNCTYPE(ctypes.c_long,
                    ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wt.UINT,
                    ctypes.c_void_p, wt.UINT, wt.UINT,
                    ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_int),
                    ctypes.POINTER(ctypes.c_void_p))(("D3D11CreateDevice", _d3d11))
        dev = ctypes.c_void_p(); ctx = ctypes.c_void_p()
        adapter = None
        if mode == "unknown":
            try:
                dxgi = ctypes.windll.dxgi
                factory = ctypes.c_void_p()
                iid_factory = _mk_guid(0xAEC22FB8, 0x76F3, 0x4639,
                                       (0x9B,0xE0,0x28,0xEB,0x43,0xA6,0x7A,0x2E))
                fcreate = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p,
                                             ctypes.POINTER(ctypes.c_void_p))(
                    ("CreateDXGIFactory", dxgi))
                hr = fcreate(ctypes.byref(iid_factory), ctypes.byref(factory))
                if hr == 0 and factory:
                    self.factory = factory
                    adapter = ctypes.c_void_p()
                    hr = _vfn(factory, 7, ctypes.c_long,
                              [wt.UINT, ctypes.POINTER(ctypes.c_void_p)])(0, ctypes.byref(adapter))
                    if hr != 0:
                        adapter = None
                    else:
                        self.adapter = adapter
            except _NATIVE_ERRORS:
                adapter = None
            if not adapter:
                raise RuntimeError("unknown 模式需要显式适配器，枚举失败")
            hr = create(adapter, 0, None, 0x20, None, 0, 7,
                        ctypes.byref(dev), None, ctypes.byref(ctx))
        else:
            hr = create(None, 1, None, 0x20, None, 0, 7,
                        ctypes.byref(dev), None, ctypes.byref(ctx))
        if hr != 0 or not dev:
            raise RuntimeError(f"D3D11CreateDevice hr=0x{hr & 0xFFFFFFFF:08X}")
        self.dev, self.ctx, self._mode = dev, ctx, mode

    def _output_at(self, px, py):
        """找包含点 (px,py) 的输出；建不起来返回 None。"""
        dev = ctypes.cast(self.dev, ctypes.c_void_p)
        qi = _vfn(dev, 0, ctypes.c_long, [ctypes.c_void_p,
                                           ctypes.POINTER(ctypes.c_void_p)])
        for idx in range(8):
            if idx in self.outputs:
                o = self.outputs[idx]
                if o["left"] <= px < o["left"] + (o["rc"].right - o["rc"].left) and \
                   o["top"] <= py < o["top"] + (o["rc"].bottom - o["rc"].top):
                    return idx
            try:
                dxgi_dev = ctypes.c_void_p()
                hr = qi(ctypes.byref(_IID_IDXGIDevice), ctypes.byref(dxgi_dev))
                if hr != 0:
                    self._err("QI(IDXGIDevice)", f"hr=0x{hr & 0xFFFFFFFF:08X}")
                    return None
                adapter = ctypes.c_void_p()
                # GetAdapter 只有一个出参（IDXGIAdapter**），不是 QI 式两参——
                # 多塞实参会压坏栈让 hr 变成垃圾值（0.10.3 的静默失败即此因）
                hr = _vfn(dxgi_dev, 7, ctypes.c_long,
                          [ctypes.POINTER(ctypes.c_void_p)])(ctypes.byref(adapter))
                _vfn(dxgi_dev, 2, wt.ULONG, [])( )
                if hr != 0 or not adapter:
                    self._err("GetAdapter", f"hr=0x{hr & 0xFFFFFFFF:08X}")
                    return None
                output = ctypes.c_void_p()
                hr = _vfn(adapter, 7, ctypes.c_long, [wt.UINT, ctypes.POINTER(ctypes.c_void_p)])(idx, ctypes.byref(output))
                _vfn(adapter, 2, wt.ULONG, [])( )
                if hr != 0 or not output:
                    self._err("EnumOutputs", f"hr=0x{hr & 0xFFFFFFFF:08X} idx={idx}")
                    break   # 输出枚举尽
                desc = _DxgiOutputDesc()
                _vfn(output, 7, None, [ctypes.c_void_p])(ctypes.byref(desc))
                rc = desc.DesktopCoordinates
                out1 = ctypes.c_void_p()
                hr = _vfn(output, 0, ctypes.c_long,
                          [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)])(ctypes.byref(_IID_IDXGIOutput1), ctypes.byref(out1))
                _vfn(output, 2, wt.ULONG, [])( )
                if hr != 0 or not out1:
                    self._err("QI(IDXGIOutput1)", f"hr=0x{hr & 0xFFFFFFFF:08X}")
                    continue
                dupl = ctypes.c_void_p()
                # DuplicateOutput 在 IDXGIOutput1 的索引是 22（IUnknown 3 + IDXGIObject 4
                # + IDXGIOutput 12 + GetDisplayModeList1/FindClosestMatchingMode1/
                # GetDisplaySurfaceData1 3）——误用 7 会调到 GetDesc，60 字节输出踩穿
                # 8 字节指针槽导致栈损坏（0.10.6 窗口消失的直接原因）
                hr = _vfn(out1, 22, ctypes.c_long,
                          [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)])(
                              ctypes.c_void_p(self.dev.value), ctypes.byref(dupl))
                _vfn(out1, 2, wt.ULONG, [])( )
                if hr != 0 or not dupl:
                    hr &= 0xFFFFFFFF
                    if hr == 0x80070057 and getattr(self, "_swap_retry", True):
                        # 设备与输出错配（混合显卡常见）：切另一创建模式重建后重试一次
                        self._swap_retry = False
                        other = "hardware" if self._mode == "unknown" else "unknown"
                        print(f"[dda] DuplicateOutput E_INVALIDARG（设备/输出错配），"
                              f"切换 {other} 模式重建", flush=True)
                        try:
                            self._make_device(other)
                            return self._output_at(px, py)
                        except _NATIVE_ERRORS as e:
                            self._err("设备重建", e)
                            return None
                    self._err("DuplicateOutput", f"hr=0x{hr:08X} idx={idx}")
                    continue
                self.outputs[idx] = {"dupl": dupl, "rc": rc,
                                     "left": rc.left, "top": rc.top,
                                     "staging": None, "sw": 0, "sh": 0}
                if rc.left <= px < rc.right and rc.top <= py < rc.bottom:
                    return idx
            except _NATIVE_ERRORS as e:
                self._err("output_at", e)
                return None
        return None

    def _staging(self, o, w, h):
        if o["staging"] is not None and o["sw"] == w and o["sh"] == h:
            return o["staging"]
        if o["staging"]:
            _vfn(o["staging"], 2, wt.ULONG, [])( )
        desc = _D3D11Tex2DDesc(w, h, 1, 1, _DXGI_FORMAT_B8G8R8A8_UNORM,
                                 1, 0, _D3D11_USAGE_STAGING, 0, _D3D11_CPU_ACCESS_READ, 0)
        tex = ctypes.c_void_p()
        hr = _vfn(self.dev, 5, ctypes.c_long,
                  [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)])(
                      ctypes.byref(desc), None, ctypes.byref(tex))
        if hr != 0 or not tex:
            self._err("CreateTexture2D(staging)", f"hr=0x{hr & 0xFFFFFFFF:08X}")
            return None
        o["staging"], o["sw"], o["sh"] = tex, w, h
        return tex

    def grab(self, x, y, w, h):
        t0 = time.perf_counter()
        if not self.ok:
            return None
        if (w, h) != (self.w, self.h):
            self.buf = (ctypes.c_ubyte * (w * h * 4))()
            self.w, self.h = w, h
        idx = self._output_at(x + w // 2, y + h // 2)
        if idx is None:
            self._fails += 1
            if self._fails >= 3:
                self.ok = False
                print("[dda] 输出持续不可用，本次会话禁用 DDA（回退 BitBlt）", flush=True)
            self._err("grab", "无可用输出（输出枚举全部失败）")
            return None
        o = self.outputs[idx]
        fi = _DxgiOutduplFrameInfo()
        res = ctypes.c_void_p()
        hr = 0
        for attempt in range(6):
            try:
                hr = _vfn(o["dupl"], 14, ctypes.c_long,
                          [wt.UINT, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)])(
                              0, ctypes.byref(fi), ctypes.byref(res))
                hr &= 0xFFFFFFFF    # c_long 有符号：0x8xxxxxxx 错误码读回是负数，
                                    # 不归一则所有与具体错误码的比较（含 WAIT_TIMEOUT）全部失效
            except _NATIVE_ERRORS as e:
                self._err("AcquireNextFrame", e)
                return None
            if hr != 0x887A0001:          # INVALID_CALL：部分环境首调需 warm-up，短重试
                break
            time.sleep(0.08)
        if hr == 0x887A0001:
            # 安全探针：GetDesc(7) 验证 duplication 句柄真实性（大缓冲承接，无溢出风险）
            try:
                class _OD(ctypes.Structure):
                    _fields_ = [("ModeWidth", wt.UINT), ("ModeHeight", wt.UINT),
                                ("ModeFormat", wt.UINT), ("ModeScanlineOrdering", wt.UINT),
                                ("ModeScaling", wt.UINT), ("Rotation", wt.UINT),
                                ("DesktopImageInSystemMemory", wt.BOOL)]
                desc = _OD()
                hr2 = _vfn(o["dupl"], 7, ctypes.c_long, [ctypes.c_void_p])(ctypes.byref(desc))
                self._err("AcquireNextFrame",
                          f"hr=0x{hr:08X} 重试6次无效；GetDesc hr=0x{hr2 & 0xFFFFFFFF:08X} "
                          f"({desc.ModeWidth}x{desc.ModeHeight})")
            except _NATIVE_ERRORS as e2:
                self._err("AcquireNextFrame", f"hr=0x{hr:08X} 且 GetDesc 探针异常: {e2}")
            self._drop(idx)
            self._fails += 1
            if self._fails >= 3:
                self.ok = False
                print("[dda] 帧交付持续被拒（驱动/策略层封锁），本次会话禁用 DDA"
                      "（回退 BitBlt）；WGC 路径为剩余升级选项", flush=True)
            return None
        self._fails = 0
        if hr == _DXGI_ERROR_WAIT_TIMEOUT:
            self.last_blt = time.perf_counter() - t0
            self.last_dib = 0.0
            return self.buf          # 无新帧：内容必然未变，直接复用缓冲
        if hr != 0:
            self._err("AcquireNextFrame",
                      f"hr=0x{hr & 0xFFFFFFFF:08X}"
                      + (" ACCESS_LOST(重建中)" if hr == _DXGI_ERROR_ACCESS_LOST else ""))
            self._drop(idx)          # 丢弃，下次重建
            return None
        try:
            tex = ctypes.c_void_p()
            _vfn(res, 0, ctypes.c_long,
                 [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)])(ctypes.byref(_IID_ID3D11Texture2D), ctypes.byref(tex))
            staging = self._staging(o, w, h)
            if not staging:
                _vfn(res, 2, wt.ULONG, [])( ); _vfn(o["dupl"], 13, ctypes.c_long, [])( )
                return None
            sx, sy = x - o["left"], y - o["top"]
            box = _D3D11Box(max(0, sx), max(0, sy), 0,
                             max(0, sx) + w, max(0, sy) + h, 1)
            t1 = time.perf_counter()
            _vfn(self.ctx, 34, None,
                 [ctypes.c_void_p, wt.UINT, wt.UINT, wt.UINT, wt.UINT,
                  ctypes.c_void_p, wt.UINT, ctypes.c_void_p])(
                      staging, 0, 0, 0, 0, tex, 0, ctypes.byref(box))
            mapped = _D3D11Mapped()
            hr = _vfn(self.ctx, 14, ctypes.c_long,
                      [ctypes.c_void_p, wt.UINT, wt.UINT, wt.UINT, ctypes.c_void_p])(
                          staging, 0, 1, 0, ctypes.byref(mapped))
            if hr != 0:
                _vfn(res, 2, wt.ULONG, [])( ); _vfn(tex, 2, wt.ULONG, [])( )
                _vfn(o["dupl"], 13, ctypes.c_long, [])( )
                return None
            t2 = time.perf_counter()
            pitch = mapped.RowPitch
            for r in range(h):
                ctypes.memmove(ctypes.addressof(self.buf) + r * w * 4,
                               mapped.pData + r * pitch, w * 4)
            _vfn(self.ctx, 15, None, [ctypes.c_void_p, wt.UINT])(staging, 0)
            _vfn(res, 2, wt.ULONG, [])( )
            _vfn(tex, 2, wt.ULONG, [])( )
            _vfn(o["dupl"], 13, ctypes.c_long, [])( )
            self.last_blt = t1 - t0 + (t2 - t1)
            self.last_dib = time.perf_counter() - t2
            return self.buf
        except _NATIVE_ERRORS as e:
            self._err("grab", e)
            return None

    def _drop(self, idx):
        o = self.outputs.pop(idx, None)
        if o:
            try:
                if o["staging"]: _vfn(o["staging"], 2, wt.ULONG, [])( )
                _vfn(o["dupl"], 2, wt.ULONG, [])( )
            except _NATIVE_ERRORS:
                pass

    def close(self):
        for i in list(self.outputs):
            self._drop(i)
        if getattr(self, "adapter", None):
            try: _vfn(self.adapter, 2, wt.ULONG, [])( )
            except _NATIVE_ERRORS: pass
        if getattr(self, "factory", None):
            try: _vfn(self.factory, 2, wt.ULONG, [])( )
            except _NATIVE_ERRORS: pass
        if self.dev:
            try: _vfn(self.dev, 2, wt.ULONG, [])( )
            except _NATIVE_ERRORS: pass
        if self.ctx:
            try: _vfn(self.ctx, 2, wt.ULONG, [])( )
            except _NATIVE_ERRORS: pass


# ------------------------- 自有 WGC（WinRT ABI，无 capturekit） -------------------------
class _WCom:
    def __init__(self, ptr, name=""):
        if not ptr:
            raise RuntimeError(f"空 COM 指针: {name}")
        self.ptr = int(ptr)
        self.name = name

    def call(self, index, restype, argtypes, *args):
        vt = ctypes.c_void_p.from_address(self.ptr).value
        address = ctypes.c_void_p.from_address(vt + index * ctypes.sizeof(ctypes.c_void_p)).value
        fn = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(address)
        return fn(self.ptr, *args)

    def hcall(self, index, argtypes, *args):
        hr = self.call(index, ctypes.c_long, argtypes, *args)
        if hr < 0:
            raise RuntimeError(f"{self.name}[{index}] hr=0x{hr & 0xFFFFFFFF:08X}")
        return hr

    def out(self, index, argtypes, *args, name=""):
        ptr = ctypes.c_void_p()
        self.hcall(index, (*argtypes, ctypes.c_void_p), *args, ctypes.byref(ptr))
        return _WCom(ptr.value, name)

    def query(self, iid, name=""):
        return self.out(0, (ctypes.c_void_p,), ctypes.byref(iid), name=name)

    def try_query(self, iid, name=""):
        ptr = ctypes.c_void_p()
        hr = self.call(0, ctypes.c_long, (ctypes.c_void_p, ctypes.c_void_p),
                       ctypes.byref(iid), ctypes.byref(ptr))
        return _WCom(ptr.value, name) if hr >= 0 and ptr.value else None

    def release(self):
        if self.ptr:
            ptr, self.ptr = self.ptr, None
            vt = ctypes.c_void_p.from_address(ptr).value
            address = ctypes.c_void_p.from_address(vt + 2 * ctypes.sizeof(ctypes.c_void_p)).value
            ctypes.WINFUNCTYPE(wt.ULONG, ctypes.c_void_p)(address)(ptr)


def _wguid(text):
    import uuid
    return _GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


_combase = ctypes.windll.combase
_combase.WindowsCreateString.argtypes = [wt.LPCWSTR, wt.UINT, ctypes.POINTER(ctypes.c_void_p)]
_combase.WindowsDeleteString.argtypes = [ctypes.c_void_p]
_combase.RoGetActivationFactory.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                            ctypes.POINTER(ctypes.c_void_p)]
_combase.RoInitialize.argtypes = [wt.UINT]
_combase.RoInitialize.restype = ctypes.c_long


def _wfactory(class_name, iid):
    hs = ctypes.c_void_p()
    hr = _combase.WindowsCreateString(class_name, len(class_name), ctypes.byref(hs))
    if hr < 0:
        raise RuntimeError(f"WindowsCreateString hr=0x{hr & 0xFFFFFFFF:08X}")
    try:
        out = ctypes.c_void_p()
        hr = _combase.RoGetActivationFactory(hs, ctypes.byref(iid), ctypes.byref(out))
        if hr < 0:
            raise RuntimeError(f"RoGetActivationFactory({class_name}) hr=0x{hr & 0xFFFFFFFF:08X}")
        return _WCom(out.value, class_name)
    finally:
        _combase.WindowsDeleteString(hs)


def _wclose(obj):
    if obj is None or not obj.ptr:
        return
    closable = obj.try_query(_wguid("30D5A829-7FA4-4026-83BB-D75BAE4EA99E"))
    if closable is not None:
        closable.hcall(6, ())
        closable.release()
    obj.release()


class _WDelegate:
    _alive = set()
    _dead = []
    def __init__(self, iid, callback):
        self.refs = 1
        self.callback = callback
        self.lock = threading.Lock()
        self.supported = {bytes(_wguid("00000000-0000-0000-C000-000000000046")),
                          bytes(_wguid("94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90")), bytes(iid)}
        qi_type = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p,
                                     ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))
        self.funcs = [qi_type(self._qi),
                      ctypes.WINFUNCTYPE(wt.ULONG, ctypes.c_void_p)(self._addref),
                      ctypes.WINFUNCTYPE(wt.ULONG, ctypes.c_void_p)(self._release),
                      ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p,
                                         ctypes.c_void_p, ctypes.c_void_p)(self._invoke)]
        self.vtbl = (ctypes.c_void_p * 4)(*[ctypes.cast(f, ctypes.c_void_p) for f in self.funcs])
        self.struct = type("_ComStruct", (ctypes.Structure,), {"_fields_": [("vt", ctypes.c_void_p)]})()
        self.struct.vt = ctypes.cast(self.vtbl, ctypes.c_void_p)
        self.ptr = ctypes.addressof(self.struct)
        self._alive.add(self)

    def _qi(self, this, iid, out):
        if bytes(iid.contents) in self.supported:
            out[0] = self.ptr
            self._addref(this)
            return 0
        out[0] = None
        return -2147467262

    def _addref(self, _this):
        with self.lock:
            self.refs += 1
            return self.refs

    def _release(self, _this):
        with self.lock:
            self.refs -= 1
            refs = self.refs
        if refs == 0:
            self._alive.discard(self)
            self._dead.append(self)
            if len(self._dead) > 16:
                self._dead.pop(0)
        return refs

    def _invoke(self, _this, _sender, _args):
        self.callback()
        return 0

    def release(self):
        self._release(0)


def _frame_arrived_iid():
    import uuid
    signature = ("pinterface({9de1c534-6ae1-11e0-84e1-18a905bcc53f};"
                 "rc(Windows.Graphics.Capture.Direct3D11CaptureFramePool;"
                 "{24eb6d22-1975-422e-82e7-780dbd8ddf24});cinterface(IInspectable))")
    return _GUID.from_buffer_copy(uuid.uuid5(uuid.UUID("11f47ad5-7b73-42c0-abae-878b1e16adee"),
                                            signature).bytes_le)


class _WSize(ctypes.Structure):
    _fields_ = [("Width", ctypes.c_int32), ("Height", ctypes.c_int32)]


class WGCapture:
    """自有 WGC：后台轮询帧池，双缓冲发布最新 BGRA 整屏帧。"""
    def __init__(self):
        self.ok = True
        self.last_blt = self.last_dib = 0.0
        self._closed = False
        self._lock = threading.Lock()
        self._latest = None
        self._seq = 0
        self._backs: list[_PixelBuffer | None] = [None, None]
        self._back_index = 0
        self._left = self._top = 0
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _setup(self):
        if _d3d11 is None:
            raise RuntimeError("自有 WGC 需要 d3d11")
        _d3d11.D3D11CreateDevice.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wt.UINT,
            ctypes.c_void_p, wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_void_p)]
        _d3d11.D3D11CreateDevice.restype = ctypes.c_long
        _d3d11.CreateDirect3D11DeviceFromDXGIDevice.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        _d3d11.CreateDirect3D11DeviceFromDXGIDevice.restype = ctypes.c_long
        dev, ctx = ctypes.c_void_p(), ctypes.c_void_p()
        hr = _d3d11.D3D11CreateDevice(None, 1, None, 0x20, None, 0, 7,
                                      ctypes.byref(dev), None, ctypes.byref(ctx))
        if hr < 0:
            raise RuntimeError(f"D3D11CreateDevice hr=0x{hr & 0xFFFFFFFF:08X}")
        self.dev, self.ctx = _WCom(dev.value, "D3D11Device"), _WCom(ctx.value, "D3D11Context")
        mt = self.dev.try_query(_wguid("9B7E4E00-342C-4106-A19F-4F2704F689F0"))
        if mt is not None:
            mt.call(5, ctypes.c_int, (ctypes.c_int,), 1)
            mt.release()
        dxgi_dev = self.dev.query(_IID_IDXGIDevice, "IDXGIDevice")
        try:
            rt = ctypes.c_void_p()
            hr = _d3d11.CreateDirect3D11DeviceFromDXGIDevice(
                ctypes.c_void_p(dxgi_dev.ptr), ctypes.byref(rt))
            if hr < 0:
                raise RuntimeError(f"CreateDirect3D11DeviceFromDXGIDevice hr=0x{hr & 0xFFFFFFFF:08X}")
            self.rt_device = _WCom(rt.value, "IDirect3DDevice")
        finally:
            dxgi_dev.release()
        monitor = user32.MonitorFromWindow(user32.GetShellWindow(), 1)
        mi = MONITORINFOEXW(); mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
        user32.GetMonitorInfoW(monitor, ctypes.byref(mi))
        self._left, self._top = mi.rcMonitor.left, mi.rcMonitor.top
        interop = _wfactory("Windows.Graphics.Capture.GraphicsCaptureItem",
                            _wguid("3628E81B-3CAC-4C60-B7F4-23CE0E0C3356"))
        try:
            self.item = interop.out(4, (ctypes.c_void_p, ctypes.c_void_p),
                                    ctypes.c_void_p(monitor),
                                    ctypes.byref(_wguid("79C3F95B-31F7-4EC2-A464-632EF5D30760")),
                                    name="GraphicsCaptureItem")
        finally:
            interop.release()
        size = _WSize()
        self.item.hcall(7, (ctypes.c_void_p,), ctypes.byref(size))
        self.item_size = (size.Width, size.Height)
        statics = _wfactory("Windows.Graphics.Capture.Direct3D11CaptureFramePool",
                            _wguid("589B103F-6BBC-5DF5-A991-02E28B3B66D5"))
        try:
            self.pool = statics.out(6, (ctypes.c_void_p, ctypes.c_int, ctypes.c_int32, _WSize),
                                    ctypes.c_void_p(self.rt_device.ptr), 87, 2, size,
                                    name="Direct3D11CaptureFramePool")
        finally:
            statics.release()
        self.session = self.pool.out(10, (ctypes.c_void_p,), ctypes.c_void_p(self.item.ptr),
                                     name="GraphicsCaptureSession")
        session2 = self.session.try_query(_wguid("2C39AE40-7D2E-5044-804E-8B6799D4CF9E"))
        if session2 is None:
            raise RuntimeError("IGraphicsCaptureSession2 不可用，无法保证禁用光标")
        try:
            session2.hcall(7, (ctypes.c_ubyte,), 0)
        finally:
            session2.release()
        self._frame_event = threading.Event()
        self._frame_delegate = _WDelegate(_frame_arrived_iid(), self._frame_event.set)
        self._frame_token = ctypes.c_int64()
        self.pool.hcall(8, (ctypes.c_void_p, ctypes.c_void_p),
                        ctypes.c_void_p(self._frame_delegate.ptr), ctypes.byref(self._frame_token))
        self.staging = None
        self.staging_size = (0, 0)
        self.session.hcall(6, ())

    def _read_frame(self, frame):
        surface = frame.out(6, (), name="IDirect3DSurface")
        try:
            access = surface.query(_wguid("A9B3D012-3DF2-4EE3-B8D1-8695F457D3C1"))
            try:
                tex = access.out(3, (ctypes.c_void_p,), ctypes.byref(_IID_ID3D11Texture2D),
                                 name="ID3D11Texture2D")
            finally:
                access.release()
        finally:
            surface.release()
        try:
            desc = _D3D11Tex2DDesc()
            tex.call(10, None, (ctypes.c_void_p,), ctypes.byref(desc))
            w, h = int(desc.Width), int(desc.Height)
            if self.staging is None or self.staging_size != (w, h):
                if self.staging is not None:
                    self.staging.release()
                sd = _D3D11Tex2DDesc(w, h, 1, 1, 87, 1, 0, 3, 0, 0x20000, 0)
                self.staging = self.dev.out(5, (ctypes.c_void_p, ctypes.c_void_p),
                                            ctypes.byref(sd), None, name="WGC staging")
                self.staging_size = (w, h)
            self.ctx.call(47, None, (ctypes.c_void_p, ctypes.c_void_p),
                          ctypes.c_void_p(self.staging.ptr), ctypes.c_void_p(tex.ptr))
            mapped = _D3D11Mapped()
            self.ctx.hcall(14, (ctypes.c_void_p, wt.UINT, wt.UINT, wt.UINT, ctypes.c_void_p),
                           ctypes.c_void_p(self.staging.ptr), 0, 1, 0, ctypes.byref(mapped))
            try:
                back = self._backs[self._back_index]
                if back is None or (back.w, back.h) != (w, h):
                    back = _PixelBuffer(w, h)
                    self._backs[self._back_index] = back
                row_bytes = w * 4
                if mapped.RowPitch == row_bytes:
                    ctypes.memmove(back.address, mapped.pData, row_bytes * h)
                else:
                    for row in range(h):
                        ctypes.memmove(back.address + row * row_bytes,
                                       mapped.pData + row * mapped.RowPitch, row_bytes)
                with self._lock:
                    self._latest = back
                    self._seq += 1
                self._back_index = 1 - self._back_index
            finally:
                self.ctx.call(15, None, (ctypes.c_void_p, wt.UINT),
                              ctypes.c_void_p(self.staging.ptr), 0)
        finally:
            tex.release()

    def _pump(self):
        ro_initialized = False
        try:
            hr = _combase.RoInitialize(1)
            if hr < 0 and hr != -2147417850:
                raise RuntimeError(f"RoInitialize hr=0x{hr & 0xFFFFFFFF:08X}")
            ro_initialized = hr >= 0
            self._setup()
            print("[capture] 自有 WGC 就绪（WinRT, include_cursor=False）", flush=True)
            while not self._closed:
                self._frame_event.clear()
                latest = None
                while not self._closed:
                    ptr = ctypes.c_void_p()
                    self.pool.hcall(7, (ctypes.c_void_p,), ctypes.byref(ptr))
                    if not ptr.value:
                        break
                    if latest is not None:
                        latest.release()
                    latest = _WCom(ptr.value, "Direct3D11CaptureFrame")
                if latest is not None:
                    try:
                        self._read_frame(latest)
                    finally:
                        latest.release()
                else:
                    self._frame_event.wait(0.1)
        # noinspection PyBroadException
        except Exception as e:
            self.ok = False
            print(f"[wgc] 自有采集失败: {type(e).__name__}: {e}", flush=True)
        finally:
            if getattr(self, "_frame_delegate", None) is not None:
                try:
                    self.pool.hcall(9, (ctypes.c_int64,), self._frame_token.value)
                except _NATIVE_ERRORS:
                    pass
                self._frame_delegate.release()
            for name in ("session", "pool"):
                obj = getattr(self, name, None)
                if obj is not None:
                    _wclose(obj)
            for name in ("staging", "item", "rt_device", "ctx", "dev"):
                obj = getattr(self, name, None)
                if obj is not None:
                    obj.release()
            if ro_initialized:
                _combase.RoUninitialize()

    def grab(self, x, y, w, h):
        if not self.ok:
            return None
        t0 = time.perf_counter()
        with self._lock:
            data = self._latest
            if data is None:
                return None
            sx, sy = x - self._left, y - self._top
            frame_h, frame_w = data.h, data.w
            x0, y0 = max(0, sx), max(0, sy)
            x1, y1 = min(frame_w, sx + w), min(frame_h, sy + h)
            if x1 - x0 < 8 or y1 - y0 < 8:
                return None
            row_bytes = (x1 - x0) * 4
            out = bytearray(row_bytes * (y1 - y0))
            out_view = memoryview(out)
            for row in range(y0, y1):
                si = (row * frame_w + x0) * 4
                di = (row - y0) * row_bytes
                out_view[di:di + row_bytes] = data.view[si:si + row_bytes]
        self.last_blt = time.perf_counter() - t0
        self.last_dib = 0.0
        return out

    def close(self):
        self._closed = True
        if self._thread is not threading.current_thread():
            self._thread.join(timeout=2.0)


_rng = random.Random(2026)   # 固定种子，行为可复现

def sentinel_grid_for(w):
    """由截区边长推哨兵分块数：目标块边长 sentinel_block_px，夹紧 [2, sentinel_grid_max]。
    块粒度跟随放大镜尺寸——固定 grid 会让大圆上的哨兵块过大、漏检小变化。
    上限别调太大：块数 = grid²，总采样 = 块数×每块点数，CPU 随其增长。"""
    bp = max(8, int(CFG.get("sentinel_block_px", 48)))
    gmax = max(2, int(CFG.get("sentinel_grid_max", 16)))
    return max(2, min(gmax, (w + bp - 1) // bp))

def sentinel_diff(cur, prev, w, h, grid=None, hot=None, use_bonus=True, samples=None):
    """哨兵随机化·热度偏置版（已发表算法的演进）：帧分 grid×grid 块，
    每块采样数 = 基础 + 热区加成。刚变化过的块更可能继续变化（驻留光标闪烁、
    固定区域视频），采样预算向热区倾斜；冷区保留基础采样防饿死。
    返回变化块索引列表；hot 为 {块索引: 热度} 可写状态（None 则纯均匀采样）。
    use_bonus=False 可关闭热区加投，仅维护热度计数。该采样不再决定高低频切换，
    只服务高频期的热度采样；精确 bytes 比较负责变化检测。"""
    grid = grid or sentinel_grid_for(w)
    gw = max(1, w // grid)
    gh = max(1, h // grid)
    base = max(1, int(samples if samples is not None else CFG.get("sentinel_samples", 4)))
    hot_cap = max(0, int(CFG.get("sentinel_hot_bonus", 4)))   # 热区采样加成上限（0=关闭偏置）
    blocks = []
    for by in range(grid):
        y0 = by * gh
        for bx in range(grid):
            b = by * grid + bx
            n = base + (min(hot_cap, hot.get(b, 0))
                        if (hot is not None and use_bonus) else 0)
            hit = False
            for _ in range(n):
                x = bx * gw + _rng.randrange(gw)
                y = y0 + _rng.randrange(gh)
                i = (y * w + x) * 4
                # 任一分量变化 >24/255 才算变化：滤掉亚像素抖动、压缩微光
                if max(abs(cur[i] - prev[i]), abs(cur[i + 1] - prev[i + 1]),
                       abs(cur[i + 2] - prev[i + 2])) > 24:
                    hit = True
                    break
            if hit:
                blocks.append(b)
                if hot is not None:
                    hot[b] = min(hot_cap, hot.get(b, 0) + 1)
            elif hot is not None and hot.get(b):
                hot[b] -= 1        # 未命中即降温：热区冷却回基础采样
    return blocks

def encode_frame(raw, state):
    """raw: 直接 base64 BGRA；deflate: zlib L1（零依赖，JS 用原生 DecompressionStream 解）；
    auto: 前 10 帧探测压缩率，均值 >0.67 用 raw，否则 deflate。返回 (mode, payload)。"""
    mode = CFG["encode"]
    if mode == "auto":
        if state["probe_n"] >= 900:   # 周期性重探：内容类型可能已变（桌面->视频等）
            state["probe_n"] = 0
            state["probe_ratio"] = 0.0
        if state["probe_n"] < 10:
            state["probe_n"] += 1
            comp = zlib.compress(raw, 1)
            state["probe_ratio"] += len(comp) / len(raw)
            if state["probe_n"] == 10:
                state["mode"] = "deflate" if state["probe_ratio"] / 10 < 0.67 else "raw"
                print(f"[encode] probe done, ratio={state['probe_ratio']/10:.2f}, mode={state['mode']}")
        mode = state["mode"]
    if mode == "deflate":
        return "deflate", base64.b64encode(zlib.compress(raw, 1)).decode("ascii")
    return "raw", base64.b64encode(raw).decode("ascii")

def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lens_window_drag_limits(vx, vy, vw, vh, diameter):
    """返回宿主窗口可拖到的 (min_x, min_y, max_x, max_y)。

    transform 以窗口中心缩放，可见圆四周的透明边距为 (DMAX-d)/2。
    钳制可见圆而不是整个固定宿主窗口，透明区仍能探出屏幕。
    """
    d = clamp(int(diameter), DMIN, DMAX)
    margin = (DMAX - d) // 2
    return (vx - margin, vy - margin,
            vx + vw - DMAX + margin, vy + vh - DMAX + margin)


def is_running_as_admin():
    try:
        return bool(shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def relaunch_as_admin():
    """通过 UAC 重启当前脚本/冻结程序；成功时旧进程应直接退出。"""
    if getattr(sys, "frozen", False):
        executable = sys.executable
        arguments = sys.argv[1:]
    else:
        executable = sys.executable
        arguments = [os.path.abspath(__file__), *sys.argv[1:]]
    params = subprocess.list2cmdline(arguments)
    print("[admin] 正在请求管理员权限……", flush=True)
    try:
        result = shell32.ShellExecuteW(None, "runas", executable, params, None, 1)
    except OSError as exc:
        print(f"[admin] 提权启动失败：{exc}", flush=True)
        return False
    if result <= 32:
        # ShellExecute 返回值是动作结果码，不是 GetLastError；取消 UAC 也走这里。
        print(f"[admin] 未获得管理员权限（ShellExecute={result}），继续普通权限运行", flush=True)
        return False
    return True

# ------------------------- 前台 PPT 全屏检测 -------------------------
def foreground_is_ppt_fullscreen():
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    proc = kernel32.OpenProcess(0x1000, False, pid.value)   # PROCESS_QUERY_LIMITED_INFORMATION
    exe = ""
    if proc:
        name = (wt.WCHAR * 260)()
        size = wt.DWORD(260)
        kernel32.QueryFullProcessImageNameW(proc, 0, name, ctypes.byref(size))
        kernel32.CloseHandle(proc)
        exe = name.value.rsplit("\\", 1)[-1].lower()
    if exe not in PPT_PROCESSES:
        return False
    rc_win = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc_win))
    mon = user32.MonitorFromWindow(hwnd, 2)                  # MONITOR_DEFAULTTONEAREST
    mi = MONITORINFOEXW()
    mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return False
    rc = mi.rcMonitor
    return (abs(rc_win.left - rc.left) <= 2 and abs(rc_win.top - rc.top) <= 2 and
            abs(rc_win.right - rc.right) <= 2 and abs(rc_win.bottom - rc.bottom) <= 2)



# ---------------- EWA LanczosSharp（Jinc）权重表，参数与 mpv 一致 ----------------
# 核定义来源：mpv video/out/filter_kernels.c（New BSD License，亦可按 LGPL-2.1-or-later）。
# 极坐标采样结构参考：mpv video/out/gpu/video_shaders.c（LGPL-2.1-or-later）。
# https://github.com/mpv-player/mpv/blob/master/video/out/filter_kernels.c
# https://github.com/mpv-player/mpv/blob/master/video/out/gpu/video_shaders.c
# 本移植部分按 LGPL-2.1-or-later 提供；完整源代码随本脚本交付，不链接 mpv 二进制。
EWA_JINC_R3 = 3.2383154841662362
EWA_WINDOW_RADIUS = 1.2196698912665045
EWA_BLUR = 0.9812505837223707
EWA_RADIUS = EWA_BLUR * EWA_JINC_R3
EWA_LUT_SIZE = 256


def _bessel_j1(x):
    """J1 的幂级数；本 LUT 自变量最大约 10.2，该区间可直接稳定求和。"""
    term = x / 2.0
    total = term
    for m in range(1, 80):
        term *= -(x * x / 4.0) / (m * (m + 1))
        total += term
        if abs(term) <= 1e-16 * max(1.0, abs(total)):
            break
    return total


def _jinc(x):
    if abs(x) < 1e-8:
        return 1.0
    x *= math.pi
    return 2.0 * _bessel_j1(x) / x


def _build_ewa_lut():
    """生成 mpv 的极坐标 LUT：jinc(d/blur) × jinc 窗，并记录有效半径。"""
    values = []
    cutoff = 0.0
    for i in range(EWA_LUT_SIZE):
        r = i * EWA_RADIUS / (EWA_LUT_SIZE - 1)
        weight = (_jinc(r / EWA_BLUR)
                  * _jinc(r / EWA_RADIUS * EWA_WINDOW_RADIUS))
        values.append(weight)
        if abs(weight) > 1e-3:
            cutoff = r
    packed = struct.pack("<" + "f" * len(values), *values)
    return base64.b64encode(packed).decode("ascii"), cutoff


EWA_LUT_B64, EWA_RADIUS_CUTOFF = _build_ewa_lut()

EWA_FS_GLSL = """#version 300 es
precision highp float;
uniform sampler2D uSrc;
uniform sampler2D uLut;
uniform vec2 uSrcSize;
in vec2 vUv;
out vec4 fragColor;
const float EWA_RADIUS = __EWA_RADIUS__;
const float EWA_RADIUS_CUTOFF = __EWA_RADIUS_CUTOFF__;
const float EWA_LUT_SIZE = __EWA_LUT_SIZE__;
void main() {
  vec2 pos = vUv;
  vec2 size = uSrcSize;
  vec2 pt = 1.0 / size;
  vec2 fcoord = fract(pos * size - vec2(0.5));
  vec2 base = pos - fcoord * pt;
  vec4 color = vec4(0.0);
  float wsum = 0.0;
  // ceil(radius_cutoff)=4：与 mpv 一样覆盖 [-3,4]，再按圆形支持域裁剪。
  for (int y = -3; y <= 4; y++) {
    for (int x = -3; x <= 4; x++) {
      float d = length(vec2(float(x), float(y)) - fcoord);
      if (d < EWA_RADIUS_CUTOFF) {
        // LUT_POS：把 [0,1] 映射到纹素中心，避免首尾半个纹素偏移。
        float lutPos = (d / EWA_RADIUS * (EWA_LUT_SIZE - 1.0) + 0.5) / EWA_LUT_SIZE;
        float w = texture(uLut, vec2(lutPos, 0.5)).r;
        vec4 in0 = texture(uSrc, base + pt * vec2(float(x), float(y)));
        color += vec4(w) * in0;
        wsum += w;
      }
    }
  }
  fragColor = vec4(color.rgb / vec3(wsum), 1.0);
}
"""

EWA_JS = r"""
// ---------------- EWA LanczosSharp WebGL2 管理模块 ----------------
const EWA = (function() {
  const D = __D__, N = __N__;
  const canvas = document.createElement('canvas');
  canvas.width = D; canvas.height = D;
  const gl = canvas.getContext('webgl2', { preserveDrawingBuffer: true, alpha: false,
                                         antialias: false, depth: false, stencil: false });
  let ok = !!gl;
  let program = null, srcTex = null, lutTex = null, vbo = null;
  let rcasProg = null, midTex = null, midFbo = null;   // +RCAS 锐化（修观感偏暗）
  function sh(type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source); gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) { ok = false; return null; }
    return shader;
  }
  function makeProgram() {
    const p = gl.createProgram();
    const v = sh(gl.VERTEX_SHADER, FSR_VS_GLSL);
    const f = sh(gl.FRAGMENT_SHADER, EWA_FS_GLSL);
    if (!v || !f) return null;
    gl.attachShader(p, v); gl.attachShader(p, f); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) { ok = false; return null; }
    return p;
  }
  if (ok) {
    canvas.addEventListener('webglcontextlost', function(e) { e.preventDefault(); ok = false; });
    program = makeProgram();
    srcTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, srcTex);
    // EWA 自己完成全部权重计算，源纹理必须 NEAREST，不能再叠一层硬件线性插值。
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    lutTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, lutTex);
    const lutBytes = Uint8Array.from(atob(EWA_LUT_B64), c => c.charCodeAt(0));
    const lut = new Float32Array(lutBytes.buffer);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R16F, N, 1, 0, gl.RED, gl.FLOAT, lut);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    // RCAS 锐化：中间纹理 + 程序（复用 FSR_RCAS，自适应 USM）
    midTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, midTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, D, D, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    midFbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, midFbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, midTex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    rcasProg = gl.createProgram();
    const rv = sh(gl.VERTEX_SHADER, FSR_VS_GLSL);
    const rf = sh(gl.FRAGMENT_SHADER, FSR_RCAS_GLSL);
    if (rv && rf) {
      gl.attachShader(rcasProg, rv); gl.attachShader(rcasProg, rf); gl.linkProgram(rcasProg);
    }
    vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  }
  return {
    get ok() { return ok && !!program && !!rcasProg && !!midFbo; },
    render(imgData, w, h) {
      // 与 FSR 相同：同步 readPixels，绕开离屏 GL canvas 在部分 WebView2 上不呈现的问题。
      if (!this.ok) return null;
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, srcTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, imgData.data);
      // pass1: EWA -> midTex
      gl.bindFramebuffer(gl.FRAMEBUFFER, midFbo);
      gl.viewport(0, 0, D, D);
      gl.useProgram(program);
      gl.uniform1i(gl.getUniformLocation(program, 'uSrc'), 0);
      gl.uniform2f(gl.getUniformLocation(program, 'uSrcSize'), w, h);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, lutTex);
      gl.uniform1i(gl.getUniformLocation(program, 'uLut'), 1);
      let loc = gl.getAttribLocation(program, 'aPos');
      gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      // pass2: RCAS 锐化 -> 默认帧缓冲（观感与②USM/③FSR 拉平）
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, midTex);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.useProgram(rcasProg);
      gl.uniform1i(gl.getUniformLocation(rcasProg, 'uEasu'), 0);
      gl.uniform2f(gl.getUniformLocation(rcasProg, 'uDstSize'), D, D);
      loc = gl.getAttribLocation(rcasProg, 'aPos');
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      if (!_rp || _rp.length !== D * D * 4) _rp = new Uint8Array(D * D * 4);
      gl.readPixels(0, 0, D, D, gl.RGBA, gl.UNSIGNED_BYTE, _rp);
      const out = _outImg(), o = out.data;
      for (let y = 0; y < D; y++) {
        const sp = (D - 1 - y) * D * 4;
        o.set(_rp.subarray(sp, sp + D * 4), y * D * 4);
      }
      return out;
    },
    reset() {
      if (!gl) return;
      gl.bindFramebuffer(gl.FRAMEBUFFER, midFbo);
      gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.clear(gl.COLOR_BUFFER_BIT);
    }
  };
})();
try { window.ewa_status(EWA.ok ? 1 : 0); } catch (e) {}
"""


# ---------------- GL-Lanczos：PIL LANCZOS+USM 管线的 WebGL 复刻 ----------------
# 数学上与 PIL 等价：Lanczos-3 可分离卷积（H/V 两 pass）+ σ2 高斯模糊（H/V）+
# USM 合成（c + 0.6·(c−b)，阈值 2/255）。像素重活全在浏览器进程，Python 线程只抓+压。
GLZ_LANCZOS_FS = """#version 300 es
precision highp float;
uniform sampler2D uSrc;
uniform vec2 uSrcSize;
uniform vec2 uDstSize;
in vec2 vUv;
out vec4 fragColor;
float sinc1(float x) { x *= 3.14159265358979; return abs(x) < 1e-5 ? 1.0 : sin(x) / x; }
float lanczos3(float x) { return abs(x) >= 3.0 ? 0.0 : sinc1(x) * sinc1(x / 3.0); }
void main() {
  // 单趟 2D Lanczos（49 tap）：与可分离两趟数学等价，但消除中间纹理链
  // （高倍放大断续疑为该链与 16F FBO 的状态交互所致）
  vec2 sp = (vUv * uDstSize - 0.5) * (uSrcSize / uDstSize);
  vec2 base = floor(sp);
  vec4 acc = vec4(0.0);
  float wsum = 0.0;
  for (int j = -3; j <= 3; j++) {
    for (int i = -3; i <= 3; i++) {
      vec2 tap = base + vec2(float(i), float(j));
      vec2 dd = sp - tap;
      float w = lanczos3(dd.x) * lanczos3(dd.y);
      acc += texture(uSrc, (tap + 0.5) / uSrcSize) * w;
      wsum += w;
    }
  }
  fragColor = acc / wsum;
}
"""

GLZ_GAUSS_FS = """#version 300 es
precision highp float;
uniform sampler2D uSrc;
uniform vec2 uSrcSize;
uniform vec2 uDstSize;
uniform vec2 uDir;
in vec2 vUv;
out vec4 fragColor;
void main() {
  vec2 sp = (vUv * uDstSize - 0.5) * (uSrcSize / uDstSize);
  vec2 base = floor(sp);
  vec4 acc = vec4(0.0);
  float wsum = 0.0;
  for (int i = -4; i <= 4; i++) {
    vec2 tap = base + uDir * float(i);
    float w = exp(-float(i * i) / 8.0);   // σ=2
    acc += texture(uSrc, (tap + 0.5) / uSrcSize) * w;
    wsum += w;
  }
  fragColor = acc / wsum;
}
"""

GLZ_USM_FS = """#version 300 es
precision highp float;
uniform sampler2D uOrig;
uniform sampler2D uBlur;
uniform float uAmount;
uniform float uThresh;
in vec2 vUv;
out vec4 fragColor;
void main() {
  vec4 c = texture(uOrig, vUv);
  vec4 d = c - texture(uBlur, vUv);
  vec4 m = step(vec4(uThresh), abs(d));
  fragColor = clamp(c + uAmount * d * m, 0.0, 1.0);
}
"""

# ------------------------- FSR 1.0 WebGL 着色器（AMD FidelityFX，MIT） -------------------------
# 来源：agyild 的 mpv GLSL 移植（RGB 版），适配 WebGL2（#version 300 es）。
# EASU=边缘自适应空间放大，RCAS=对比度自适应锐化；两段式，中间纹理 D×D。
FSR_VS_GLSL = """#version 300 es
in vec2 aPos;
out vec2 vUv;
void main() { vUv = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }
"""

FSR_EASU_GLSL = """#version 300 es
precision highp float;
uniform sampler2D uSrc;
uniform vec2 uSrcSize;
in vec2 vUv;
out vec4 fragColor;
float APrxLoRcpF1(float a) { return uintBitsToFloat(uint(0x7ef07ebb) - floatBitsToUint(a)); }
float APrxLoRsqF1(float a) { return uintBitsToFloat(uint(0x5f347d74) - (floatBitsToUint(a) >> uint(1))); }
vec3 AMin3F3(vec3 x, vec3 y, vec3 z) { return min(x, min(y, z)); }
vec3 AMax3F3(vec3 x, vec3 y, vec3 z) { return max(x, max(y, z)); }
void FsrEasuTap(inout vec3 aC, inout float aW, vec2 off, vec2 dir, vec2 len, float lob, float clp, vec3 c) {
  vec2 v;
  v.x = (off.x * dir.x) + (off.y * dir.y);
  v.y = (off.x * (-dir.y)) + (off.y * dir.x);
  v *= len;
  float d2 = v.x * v.x + v.y * v.y;
  d2 = min(d2, clp);
  float wB = float(2.0 / 5.0) * d2 + float(-1.0);
  float wA = lob * d2 + float(-1.0);
  wB *= wB; wA *= wA;
  wB = float(25.0 / 16.0) * wB + float(-(25.0 / 16.0 - 1.0));
  float w = wB * wA;
  aC += c * w;
  aW += w;
}
void FsrEasuSet(inout vec2 dir, inout float len, vec2 pp,
                bool biS, bool biT, bool biU, bool biV,
                float lA, float lB, float lC, float lD, float lE) {
  float w = 0.0;
  if (biS) w = (1.0 - pp.x) * (1.0 - pp.y);
  if (biT) w = pp.x * (1.0 - pp.y);
  if (biU) w = (1.0 - pp.x) * pp.y;
  if (biV) w = pp.x * pp.y;
  float dc = lD - lC, cb = lC - lB;
  float lenX = max(abs(dc), abs(cb));
  lenX = APrxLoRcpF1(lenX);
  float dirX = lD - lB;
  dir.x += dirX * w;
  lenX = clamp(abs(dirX) * lenX, 0.0, 1.0);
  lenX *= lenX;
  len += lenX * w;
  float ec = lE - lC, ca = lC - lA;
  float lenY = max(abs(ec), abs(ca));
  lenY = APrxLoRcpF1(lenY);
  float dirY = lE - lA;
  dir.y += dirY * w;
  lenY = clamp(abs(dirY) * lenY, 0.0, 1.0);
  lenY *= lenY;
  len += lenY * w;
}
void main() {
  vec2 pp = vUv * uSrcSize - vec2(0.5);
  vec2 fp = floor(pp);
  pp -= fp;
  vec2 inv = 1.0 / uSrcSize;
  vec3 b = texture(uSrc, (fp + vec2( 0.5, -0.5)) * inv).rgb;
  vec3 c = texture(uSrc, (fp + vec2( 1.5, -0.5)) * inv).rgb;
  vec3 e = texture(uSrc, (fp + vec2(-0.5,  0.5)) * inv).rgb;
  vec3 f = texture(uSrc, (fp + vec2( 0.5,  0.5)) * inv).rgb;
  vec3 g = texture(uSrc, (fp + vec2( 1.5,  0.5)) * inv).rgb;
  vec3 h = texture(uSrc, (fp + vec2( 2.5,  0.5)) * inv).rgb;
  vec3 i = texture(uSrc, (fp + vec2(-0.5,  1.5)) * inv).rgb;
  vec3 j = texture(uSrc, (fp + vec2( 0.5,  1.5)) * inv).rgb;
  vec3 k = texture(uSrc, (fp + vec2( 1.5,  1.5)) * inv).rgb;
  vec3 l = texture(uSrc, (fp + vec2( 2.5,  1.5)) * inv).rgb;
  vec3 n = texture(uSrc, (fp + vec2( 0.5,  2.5)) * inv).rgb;
  vec3 o = texture(uSrc, (fp + vec2( 1.5,  2.5)) * inv).rgb;
  float bL = b.b * 0.5 + (b.r * 0.5 + b.g);
  float cL = c.b * 0.5 + (c.r * 0.5 + c.g);
  float iL = i.b * 0.5 + (i.r * 0.5 + i.g);
  float jL = j.b * 0.5 + (j.r * 0.5 + j.g);
  float fL = f.b * 0.5 + (f.r * 0.5 + f.g);
  float eL = e.b * 0.5 + (e.r * 0.5 + e.g);
  float kL = k.b * 0.5 + (k.r * 0.5 + k.g);
  float lL = l.b * 0.5 + (l.r * 0.5 + l.g);
  float hL = h.b * 0.5 + (h.r * 0.5 + h.g);
  float gL = g.b * 0.5 + (g.r * 0.5 + g.g);
  float oL = o.b * 0.5 + (o.r * 0.5 + o.g);
  float nL = n.b * 0.5 + (n.r * 0.5 + n.g);
  vec2 dir = vec2(0.0);
  float len = 0.0;
  FsrEasuSet(dir, len, pp, true,  false, false, false, bL, eL, fL, gL, jL);
  FsrEasuSet(dir, len, pp, false, true,  false, false, cL, fL, gL, hL, kL);
  FsrEasuSet(dir, len, pp, false, false, true,  false, fL, iL, jL, kL, nL);
  FsrEasuSet(dir, len, pp, false, false, false, true,  gL, jL, kL, lL, oL);
  vec2 dir2 = dir * dir;
  float dirR = dir2.x + dir2.y;
  bool zro = dirR < float(1.0 / 32768.0);
  dirR = APrxLoRsqF1(dirR);
  dirR = zro ? 1.0 : dirR;
  dir.x = zro ? 1.0 : dir.x;
  dir *= vec2(dirR);
  len = len * 0.5;
  len *= len;
  float stretch = (dir.x * dir.x + dir.y * dir.y) * APrxLoRcpF1(max(abs(dir.x), abs(dir.y)));
  vec2 len2 = vec2(1.0 + (stretch - 1.0) * len, 1.0 - 0.5 * len);
  float lob = 0.5 + ((0.25 - 0.04) - 0.5) * len;
  float clp = APrxLoRcpF1(lob);
  vec3 min4 = min(AMin3F3(f, g, j), k);
  vec3 max4 = max(AMax3F3(f, g, j), k);
  vec3 aC = vec3(0.0);
  float aW = 0.0;
  FsrEasuTap(aC, aW, vec2( 0.0,-1.0) - pp, dir, len2, lob, clp, b);
  FsrEasuTap(aC, aW, vec2( 1.0,-1.0) - pp, dir, len2, lob, clp, c);
  FsrEasuTap(aC, aW, vec2(-1.0, 1.0) - pp, dir, len2, lob, clp, i);
  FsrEasuTap(aC, aW, vec2( 0.0, 1.0) - pp, dir, len2, lob, clp, j);
  FsrEasuTap(aC, aW, vec2( 0.0, 0.0) - pp, dir, len2, lob, clp, f);
  FsrEasuTap(aC, aW, vec2(-1.0, 0.0) - pp, dir, len2, lob, clp, e);
  FsrEasuTap(aC, aW, vec2( 1.0, 1.0) - pp, dir, len2, lob, clp, k);
  FsrEasuTap(aC, aW, vec2( 2.0, 1.0) - pp, dir, len2, lob, clp, l);
  FsrEasuTap(aC, aW, vec2( 2.0, 0.0) - pp, dir, len2, lob, clp, h);
  FsrEasuTap(aC, aW, vec2( 1.0, 0.0) - pp, dir, len2, lob, clp, g);
  FsrEasuTap(aC, aW, vec2( 1.0, 2.0) - pp, dir, len2, lob, clp, o);
  FsrEasuTap(aC, aW, vec2( 0.0, 2.0) - pp, dir, len2, lob, clp, n);
  fragColor = vec4(min(max4, max(min4, aC * (1.0 / aW))), 1.0);
}
"""

FSR_RCAS_GLSL = """#version 300 es
precision highp float;
uniform sampler2D uEasu;
uniform vec2 uDstSize;
in vec2 vUv;
out vec4 fragColor;
#define SHARPNESS 0.2
#define FSR_RCAS_LIMIT (0.25 - (1.0 / 16.0))
float APrxMedRcpF1(float a) {
  float b = uintBitsToFloat(uint(0x7ef19fff) - floatBitsToUint(a));
  return b * (-b * a + 2.0);
}
float AMax3F1(float x, float y, float z) { return max(x, max(y, z)); }
float AMin3F1(float x, float y, float z) { return min(x, min(y, z)); }
void main() {
  vec2 inv = 1.0 / uDstSize;
  vec3 b = texture(uEasu, vUv + vec2( 0.0, -1.0) * inv).rgb;
  vec3 d = texture(uEasu, vUv + vec2(-1.0,  0.0) * inv).rgb;
  vec3 e = texture(uEasu, vUv).rgb;
  vec3 f = texture(uEasu, vUv + vec2( 1.0,  0.0) * inv).rgb;
  vec3 h = texture(uEasu, vUv + vec2( 0.0,  1.0) * inv).rgb;
  float bR = b.r, bG = b.g, bB = b.b;
  float dR = d.r, dG = d.g, dB = d.b;
  float eR = e.r, eG = e.g, eB = e.b;
  float fR = f.r, fG = f.g, fB = f.b;
  float hR = h.r, hG = h.g, hB = h.b;
  float mn4R = min(AMin3F1(bR, dR, fR), hR);
  float mn4G = min(AMin3F1(bG, dG, fG), hG);
  float mn4B = min(AMin3F1(bB, dB, fB), hB);
  float mx4R = max(AMax3F1(bR, dR, fR), hR);
  float mx4G = max(AMax3F1(bG, dG, fG), hG);
  float mx4B = max(AMax3F1(bB, dB, fB), hB);
  vec2 peakC = vec2(1.0, -4.0);
  float hitMinR = min(mn4R, eR) * (1.0 / (4.0 * mx4R));
  float hitMinG = min(mn4G, eG) * (1.0 / (4.0 * mx4G));
  float hitMinB = min(mn4B, eB) * (1.0 / (4.0 * mx4B));
  float hitMaxR = (peakC.x - max(mx4R, eR)) * (1.0 / (4.0 * mn4R + peakC.y));
  float hitMaxG = (peakC.x - max(mx4G, eG)) * (1.0 / (4.0 * mn4G + peakC.y));
  float hitMaxB = (peakC.x - max(mx4B, eB)) * (1.0 / (4.0 * mn4B + peakC.y));
  float lobeR = max(-hitMinR, hitMaxR);
  float lobeG = max(-hitMinG, hitMaxG);
  float lobeB = max(-hitMinB, hitMaxB);
  float lobe = max(float(-FSR_RCAS_LIMIT), min(AMax3F1(lobeR, lobeG, lobeB), 0.0)) * exp2(-max(float(SHARPNESS), 0.0));
  float bL = bB * 0.5 + (bR * 0.5 + bG);
  float dL = dB * 0.5 + (dR * 0.5 + dG);
  float eL = eB * 0.5 + (eR * 0.5 + eG);
  float fL = fB * 0.5 + (fR * 0.5 + fG);
  float hL = hB * 0.5 + (hR * 0.5 + hG);
  float nz = 0.25 * bL + 0.25 * dL + 0.25 * fL + 0.25 * hL - eL;
  nz = clamp(abs(nz) * APrxMedRcpF1(AMax3F1(AMax3F1(bL, dL, eL), fL, hL) - AMin3F1(AMin3F1(bL, dL, eL), fL, hL)), 0.0, 1.0);
  nz = -0.5 * nz + 1.0;
  lobe *= nz;
  float rcpL = APrxMedRcpF1(4.0 * lobe + 1.0);
  fragColor = vec4((lobe * bR + lobe * dR + lobe * hR + lobe * fR + eR) * rcpL,
                   (lobe * bG + lobe * dG + lobe * hG + lobe * fG + eG) * rcpL,
                   (lobe * bB + lobe * dB + lobe * hB + lobe * fB + eB) * rcpL, 1.0);
}
"""

FSR_JS = r"""

// ------------------------- FSR 1.0 WebGL 管理模块 -------------------------
let _rp = null, _outD = null;
function _outImg() {
  if (!_outD) _outD = new ImageData(D, D);
  return _outD;
}
const FSR = (function() {
  const D = __D__;
  const canvas = document.createElement('canvas');
  canvas.width = D; canvas.height = D;
  const gl = canvas.getContext('webgl2', { preserveDrawingBuffer: true, alpha: false,
                                         antialias: false, depth: false, stencil: false });
  let ok = !!gl;
  let easuProg = null, rcasProg = null, srcTex = null, easuTex = null, easuFbo = null;
  function sh(type, src) {
    const shd = gl.createShader(type);
    gl.shaderSource(shd, src); gl.compileShader(shd);
    if (!gl.getShaderParameter(shd, gl.COMPILE_STATUS)) { ok = false; return null; }
    return shd;
  }
  function prog(fsSrc) {
    const p = gl.createProgram();
    const v = sh(gl.VERTEX_SHADER, FSR_VS_GLSL);
    const f = sh(gl.FRAGMENT_SHADER, fsSrc);
    if (!v || !f) return null;
    gl.attachShader(p, v); gl.attachShader(p, f); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) { ok = false; return null; }
    return p;
  }
  let vbo = null;
  if (ok) {
    canvas.addEventListener('webglcontextlost', function(e) { e.preventDefault(); ok = false; });
    easuProg = prog(FSR_EASU_GLSL);
    rcasProg = prog(FSR_RCAS_GLSL);
    srcTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, srcTex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    easuTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, easuTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, D, D, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    easuFbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, easuFbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, easuTex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  }
  function drawTri(p) {
    const loc = gl.getAttribLocation(p, 'aPos');
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  return {
    get ok() { return ok && !!easuProg && !!rcasProg; },
    canvas: canvas,
    render(imgData, w, h) {
      // 两段着色器 + 同步 readPixels 回读。不用 drawImage(glCanvas)：
      // 离屏 GL canvas 的呈现语义在部分 WebView2 上会静默不刷新（画面冻结但 JS 正常）。
      if (!this.ok) return null;
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.bindTexture(gl.TEXTURE_2D, srcTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, imgData.data);
      gl.bindFramebuffer(gl.FRAMEBUFFER, easuFbo);   // pass1: EASU -> easuTex
      gl.viewport(0, 0, D, D);
      gl.useProgram(easuProg);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, srcTex);
      gl.uniform1i(gl.getUniformLocation(easuProg, 'uSrc'), 0);
      gl.uniform2f(gl.getUniformLocation(easuProg, 'uSrcSize'), w, h);
      drawTri(easuProg);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);    // pass2: RCAS -> canvas
      gl.viewport(0, 0, D, D);
      gl.useProgram(rcasProg);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, easuTex);
      gl.uniform1i(gl.getUniformLocation(rcasProg, 'uEasu'), 0);
      gl.uniform2f(gl.getUniformLocation(rcasProg, 'uDstSize'), D, D);
      drawTri(rcasProg);
      if (!_rp || _rp.length !== D * D * 4) _rp = new Uint8Array(D * D * 4);
      gl.readPixels(0, 0, D, D, gl.RGBA, gl.UNSIGNED_BYTE, _rp);
      const out = _outImg();
      const o = out.data;
      for (let y = 0; y < D; y++) {          // readPixels 是 bottom-up，翻回 top-down
        const sp = (D - 1 - y) * D * 4;
        o.set(_rp.subarray(sp, sp + D * 4), y * D * 4);
      }
      return out;
    },
    reset() {   // 模式切换时清空中间纹理与输出，杜绝残留/花屏
      if (!gl) return;
      gl.bindFramebuffer(gl.FRAMEBUFFER, easuFbo);
      gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.clear(gl.COLOR_BUFFER_BIT);
    }
  };
})();
try { window.fsr_status(FSR.ok ? 1 : 0); } catch (e) {}
"""



GLZ_JS = r"""
// ---------------- GL-Lanczos 管理模块（PIL LANCZOS+USM 的 WebGL 复刻，5 pass）----------------
const GLZ = (function() {
  const D = __D__;
  const canvas = document.createElement('canvas');
  canvas.width = D; canvas.height = D;
  const gl = canvas.getContext('webgl2', { preserveDrawingBuffer: true, alpha: false,
                                         antialias: false, depth: false, stencil: false });
  let ok = !!gl;
  // 关键：中间纹理必须浮点。Lanczos 负瓣的过冲/下冲(<0/>1)写进 RGBA8 会被截断，
  // 第二遍卷积在残缺数据上进行 → 高倍放大时笔画断续。RGBA32F 全程保持过冲。
  if (ok && !gl.getExtension('EXT_color_buffer_float')) ok = false;
  function sh(type, src) {
    if (!ok) return null;
    const s = gl.createShader(type);
    gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { ok = false; return null; }
    return s;
  }
  function prog(fs) {
    const p = gl.createProgram();
    const v = sh(gl.VERTEX_SHADER, FSR_VS_GLSL);
    const f = sh(gl.FRAGMENT_SHADER, fs);
    if (!v || !f) return null;
    gl.attachShader(p, v); gl.attachShader(p, f); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) { ok = false; return null; }
    return p;
  }
  let pLanc = null, pGauss = null, pUsm = null;
  let srcTex = null, texV = null, texB1 = null, texB2 = null;
  let fboV = null, fboB1 = null, fboB2 = null;
  let vbo = null;
  function makeTex(w, h, internal) {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    const isFloat = (internal === gl.RGBA32F);
    gl.texImage2D(gl.TEXTURE_2D, 0, internal || gl.RGBA, w, h, 0,
                  gl.RGBA, isFloat ? gl.FLOAT : gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return t;
  }
  function makeFbo(t) {
    const f = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, f);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return f;
  }
  if (ok) {
    canvas.addEventListener('webglcontextlost', function(e) { e.preventDefault(); ok = false; });
    pLanc = prog(GLZ_LANCZOS_FS); pGauss = prog(GLZ_GAUSS_FS); pUsm = prog(GLZ_USM_FS);
    srcTex = makeTex(2, 2);
    texV = makeTex(D, D, gl.RGBA32F); texB1 = makeTex(D, D, gl.RGBA32F);
    texB2 = makeTex(D, D, gl.RGBA32F);
    fboV = makeFbo(texV); fboB1 = makeFbo(texB1); fboB2 = makeFbo(texB2);
    // FBO 完整性：16F 帧缓冲在个别驱动上可能不可渲染，静默渲染是未定义行为
    gl.bindFramebuffer(gl.FRAMEBUFFER, fboV);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) ok = false;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  }
  function draw(p) {
    const loc = gl.getAttribLocation(p, 'aPos');
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function pass(p, tex, sw, sh, dw, dh, fbo, dx, dy) {
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.viewport(0, 0, dw, dh);
    gl.useProgram(p);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.uniform1i(gl.getUniformLocation(p, 'uSrc'), 0);
    gl.uniform2f(gl.getUniformLocation(p, 'uSrcSize'), sw, sh);
    gl.uniform2f(gl.getUniformLocation(p, 'uDstSize'), dw, dh);
    const du = gl.getUniformLocation(p, 'uDir');
    if (du) gl.uniform2f(du, dx, dy);
    draw(p);
  }
  return {
    get ok() { return ok && !!pLanc && !!pGauss && !!pUsm; },
    render(imgData, w, h) {
      if (!this.ok) return null;
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, srcTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, imgData.data);
      pass(pLanc, srcTex, w, h, D, D, fboV, 0, 0);     // ① Lanczos 单趟 2D（49 tap）
      pass(pGauss, texV, D, D, D, D, fboB1, 1, 0);     // ② 高斯横向
      pass(pGauss, texB1, D, D, D, D, fboB2, 0, 1);    // ③ 高斯纵向
      // ⑤ USM 合成到默认帧缓冲：c + 0.6(c−b)，阈值 2/255
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, D, D);
      gl.useProgram(pUsm);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, texV);
      gl.uniform1i(gl.getUniformLocation(pUsm, 'uOrig'), 0);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, texB2);
      gl.uniform1i(gl.getUniformLocation(pUsm, 'uBlur'), 1);
      gl.uniform1f(gl.getUniformLocation(pUsm, 'uAmount'), 0.6);
      gl.uniform1f(gl.getUniformLocation(pUsm, 'uThresh'), 2.0 / 255.0);
      draw(pUsm);
      if (!_rp || _rp.length !== D * D * 4) _rp = new Uint8Array(D * D * 4);
      gl.readPixels(0, 0, D, D, gl.RGBA, gl.UNSIGNED_BYTE, _rp);
      const out = _outImg(), o = out.data;
      for (let y = 0; y < D; y++) {
        const sp = (D - 1 - y) * D * 4;
        o.set(_rp.subarray(sp, sp + D * 4), y * D * 4);
      }
      return out;
    },
    reset() {
      if (!gl) return;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT);
    }
  };
})();
try { window.glz_status(GLZ.ok ? 1 : 0); } catch (e) {}
"""

# ------------------------- 页面 -------------------------
def page_html(cfg):
    return """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html, body {{ margin:0; width:100%; height:100%; background:transparent; overflow:hidden; }}
#lens {{ width:100%; height:100%; border-radius:50%; overflow:hidden; position:relative;
         box-sizing:border-box; cursor:default; transform-origin:center center;
         transform:scale({scale});   /* 首屏就应用 CFG 直径，不能等第一次滚轮才初始化 */
         border:{bw}px {bs} {bc}; }}   /* resize 走 transform 缩放（见 resize_lens），几何不动无双圈闪现 */
#view {{ position:absolute; inset:0; width:100%; height:100%; }}
</style></head><body>
<div id="lens"><canvas id="view" width="{d}" height="{d}"></canvas></div>
<script>
const FSR_VS_GLSL = {fsr_vs};
const FSR_EASU_GLSL = {fsr_easu};
const FSR_RCAS_GLSL = {fsr_rcas};
const EWA_FS_GLSL = {ewa_fs};
const EWA_LUT_B64 = {ewa_lut};
const GLZ_LANCZOS_FS = {glz_lanczos};
const GLZ_GAUSS_FS = {glz_gauss};
const GLZ_USM_FS = {glz_usm};
const D = {d};   // 固定为窗口尺寸，不再随滚轮变（直径用 CSS transform 缩放，窗口几何不动）
const src = document.createElement('canvas');   // 原始尺寸离屏画布
const srcCtx = src.getContext('2d');
const ctx = document.getElementById('view').getContext('2d');
let lastId = 0;
function setScale(s) {{                 // 滚轮调直径=缩放整个镜头（内容+边框一体），
  document.getElementById('lens').style.transform = 'scale(' + s + ')';
}}
{fsr_js}
{ewa_js}
{glz_js}
let markerMode = '{marker}';   // cross=红十；cursor/none=抓图帧中的真实光标
function setMarker(m) {{ markerMode = m; drawSrc(src); }}
function circleCenter() {{            // 可见圆（lens 元素）的真实屏幕中心，反算回 canvas 坐标。
  // 不用 D/2：transform 缩放下 origin/视口的解析在个别环境有偏差，按包围盒算是几何真值。
  const lc = document.getElementById('lens').getBoundingClientRect();
  const cc = ctx.canvas.getBoundingClientRect();
  return {{
    x: (lc.left + lc.width / 2 - cc.left) / cc.width * D,
    y: (lc.top + lc.height / 2 - cc.top) / cc.height * D
  }};
}}
function drawMarker() {{
  if (markerMode !== 'cross') return;
  const c = circleCenter();
  ctx.strokeStyle = 'rgba(255,59,48,0.9)'; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(c.x-10, c.y); ctx.lineTo(c.x+10, c.y);
  ctx.moveTo(c.x, c.y-10); ctx.lineTo(c.x, c.y+10); ctx.stroke();
}}
function drawSrc(source) {{
  ctx.imageSmoothingQuality = 'high';   // smoothing 开关由 setSmoothing 统一控制
  ctx.globalCompositeOperation = 'copy';
  ctx.drawImage(source, 0, 0, D, D);   // 整帧替换，不与上一帧光标像素混合
  ctx.globalCompositeOperation = 'source-over';
  drawMarker();
}}
let lastSc = null;   // 放大算法档：切换时重置 WebGL 输出与 src 画布，防残留/花屏
let _imgW = 0, _imgH = 0, _img = null;
function getImg(w, h) {{   // ImageData 复用：每帧 new ImageData 是 GC 压力主源之一，
  if (!_img || _imgW !== w || _imgH !== h) {{   // 偶发几帧不更新多为 JS GC 停顿诱发
    _img = new ImageData(w, h);
    _imgW = w; _imgH = h;
  }}
  return _img;
}}
function routeFrameImg(id, img, w, h) {{
  let out = null;
  if (lastSc === 'fsr' && FSR.ok) out = FSR.render(img, w, h);
  if (lastSc === 'ewa' && EWA.ok) out = EWA.render(img, w, h);
  if (lastSc === 'gllanczos' && GLZ.ok) out = GLZ.render(img, w, h);
  if (out) {{
    if (src.width !== D || src.height !== D) {{ src.width = D; src.height = D; }}
    srcCtx.putImageData(out, 0, 0);   // 同步回读结果，不依赖 GL canvas 呈现
    drawSrc(src);
    return;
  }}
  if (src.width !== w || src.height !== h) {{ src.width = w; src.height = h; }}
  srcCtx.putImageData(img, 0, 0);
  drawSrc(src);
}}
function onFrame(id, mode, b64, w, h, sc) {{
  if (id < lastId) return;   // 异步解压完成点仍用 <：当前帧完成时 lastId 已等于 id
  lastId = id;
  if (sc !== lastSc) {{
    if (lastSc !== null) {{ FSR.reset(); EWA.reset(); GLZ.reset(); src.width = 1; src.height = 1; }}
    lastSc = sc;
  }}
  if (mode === 'deflate') {{                    // zlib L1：原生 DecompressionStream 解压
    const bin = atob(b64), n = bin.length;
    const bytes = new Uint8Array(n);
    for (let i = 0; i < n; i++) bytes[i] = bin.charCodeAt(i);
    new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate')))
      .arrayBuffer().then(ab => {{
        if (id < lastId) return;   // 当前帧解压完成时 lastId==id，<= 会误杀
        const u8 = new Uint8Array(ab);
        const img = getImg(w, h);
        const d = img.data;   // 解码+换序+写缓冲一次循环完成，零中间大对象
        for (let i = 0; i < d.length; i += 4) {{
          d[i] = u8[i + 2]; d[i + 1] = u8[i + 1]; d[i + 2] = u8[i]; d[i + 3] = 255;
        }}
        routeFrameImg(id, img, w, h);
      }}).catch(() => {{}});
    return;
  }}
  const bin = atob(b64), n = bin.length;
  const img = getImg(w, h);
  const d = img.data;   // BGRA->RGBA 与写缓冲合并为一次循环
  for (let i = 0; i < n; i += 4) {{
    d[i] = bin.charCodeAt(i + 2); d[i + 1] = bin.charCodeAt(i + 1);
    d[i + 2] = bin.charCodeAt(i); d[i + 3] = 255;
  }}
  routeFrameImg(id, img, w, h);
}}
function setSmoothing(on) {{ ctx.imageSmoothingEnabled = !!on; }}
function setBorder(w, style, color) {{
  document.getElementById('lens').style.border =
    w > 0 ? w + 'px ' + style + ' ' + color : 'none';
}}
// ---- Alt 交互：滚轮调窗口直径（150~600），右键上下拖调放大倍数（1.0x~3.0x）----
(function() {{
  const lens = document.getElementById('lens');
  lens.addEventListener('wheel', function(e) {{
    if (!e.altKey) return;
    e.preventDefault();
    window.wheel_resize(e.deltaY > 0 ? -1 : 1);   // 上滚=变大
  }}, {{passive: false}});
  let rmb = null, drag = null;   // 右键=调倍数；左键(Alt)=拖动窗口（自实现，绕过系统边缘钳制/吸附）
  lens.addEventListener('pointerdown', function(e) {{
    if (!e.altKey) return;
    if (e.button === 2) {{
      rmb = {{y: e.clientY, acc: 0}};
      lens.setPointerCapture(e.pointerId);
      e.preventDefault();
    }} else if (e.button === 0) {{
      drag = {{id: e.pointerId}};
      lens.setPointerCapture(e.pointerId);
      window.begin_drag(e.clientX + window.screenX, e.clientY + window.screenY);
      e.preventDefault();
    }}
  }});
  lens.addEventListener('pointermove', function(e) {{
    if (drag && e.pointerId === drag.id)
      window.drag_to(e.clientX + window.screenX, e.clientY + window.screenY);
  }});
  lens.addEventListener('pointerup', function(e) {{
    if (e.button === 0 && drag && e.pointerId === drag.id) {{
      drag = null;
      try {{ lens.releasePointerCapture(e.pointerId); }} catch (_) {{}}
    }}
  }});
  lens.addEventListener('pointermove', function(e) {{
    if (!rmb) return;
    rmb.acc += e.clientY - rmb.y; rmb.y = e.clientY;
    while (rmb.acc <= -30) {{ rmb.acc += 30; window.zoom_by(0.25); }}   // 上拖=放大
    while (rmb.acc >= 30)  {{ rmb.acc -= 30; window.zoom_by(-0.25); }}
  }});
  lens.addEventListener('pointerup', function(e) {{
    if (e.button === 2) {{
      rmb = null;
      try {{ lens.releasePointerCapture(e.pointerId); }} catch (_) {{}}
    }}
  }});
  lens.addEventListener('contextmenu', function(e) {{ if (e.altKey) e.preventDefault(); }});
}})();
</script></body></html>""".format(d=DMAX, bw=cfg["border_width"], marker=cfg["marker"],
                                   scale=cfg["diameter"] / DMAX,
                                   bs=cfg["border_style"], bc=cfg["border_color"],
                                   fsr_vs=json.dumps(FSR_VS_GLSL), fsr_easu=json.dumps(FSR_EASU_GLSL),
                                   fsr_rcas=json.dumps(FSR_RCAS_GLSL),
                                   ewa_fs=json.dumps(
                                       EWA_FS_GLSL.replace("__EWA_RADIUS__", repr(EWA_RADIUS))
                                       .replace("__EWA_RADIUS_CUTOFF__", repr(EWA_RADIUS_CUTOFF))
                                       .replace("__EWA_LUT_SIZE__", str(float(EWA_LUT_SIZE)))),
                                   ewa_lut=json.dumps(EWA_LUT_B64),
                                   fsr_js=FSR_JS.replace("__D__", str(DMAX)),
                                   ewa_js=EWA_JS.replace("__D__", str(DMAX))
                                   .replace("__N__", str(EWA_LUT_SIZE)),
                                   glz_lanczos=json.dumps(GLZ_LANCZOS_FS),
                                   glz_gauss=json.dumps(GLZ_GAUSS_FS),
                                   glz_usm=json.dumps(GLZ_USM_FS),
                                   glz_js=GLZ_JS.replace("__D__", str(DMAX)))

# ------------------------- 主程序 -------------------------
def main():
    if "--admin" in sys.argv[1:]:
        if is_running_as_admin():
            print("[admin] 当前已是管理员权限", flush=True)
        elif relaunch_as_admin():
            winmm.timeEndPeriod(1)
            return

    running: bool = True           # 显式标注 bool，避免 Pylance 字面量窄化
    visible = True                 # 实际是否显示
    manual_hidden = False          # 非 PPT 全屏下用户按快捷键隐藏
    manual_wake = False            # PPT 全屏下用户按快捷键唤醒
    click_through = True
    frame_id = 0
    inflight = 0
    lock = threading.Lock()
    stats = {"cap": 0.0, "enc": 0.0, "blt": 0.0, "dib": 0.0, "n": 0, "skip": 0, "trip": 0,
             "reskip": 0, "blt_max": 0.0, "t0": time.perf_counter()}   # perf_log 累计; reskip=无变化跳过的帧数
    enc_state = {"probe_n": 0, "probe_ratio": 0.0, "mode": "raw"}  # auto 探测
    frame_evt = threading.Event()   # resize/调倍数后请求立即补一帧（不等低频间隔）
    last_pos = None            # 光标静止降频：上次抓取时的光标位置
    last_grab = 0.0            # 上次抓取时刻
    prev_frame = None          # 上一帧副本，供哨兵随机化对比
    hot_blocks = {}            # 变化热度 {块索引: 热度}：热区多投采样点，冷却衰减
    hot_grid = [0]             # 上次哨兵 grid（块布局变则热度表失效）
    system_cursor_saved = [None]

    def hide_system_cursor(hide):
        if hide:
            if system_cursor_saved[0] is None:
                system_cursor_saved[0] = user32.GetCursor()
            # 某些点击穿透路径不受 ShowCursor 控制；每拍覆盖真实指针形状。
            user32.SetCursor(None)
        elif system_cursor_saved[0]:
            user32.SetCursor(system_cursor_saved[0])
            system_cursor_saved[0] = None

    print(f"livezoom v{__version__}  (Ctrl+Alt+H 显示/隐藏, Ctrl+Alt+M PPT全屏唤醒, "
          f"fps={CFG['fps']})", flush=True)

    cursor_ctx = CursorCtx()               # 唯一光标合成点，定时刷新动画图像
    wgc = WGCapture()                      # 全帧纯桌面；真实光标仅由 JS 独立层绘制
    print(f"[capture] WGC/DXGI 可用={wgc.ok}", flush=True)

    win = FramelessWindow(
        width=DMAX, height=DMAX,
        min_width=DMAX, min_height=DMAX,
        resizable=False, transparent=True, topmost=True,
        app_name="livezoom",
    )
    view = win.view
    host_hwnd = view.get_native_handle(pyminiwebview.NATIVE_HANDLE_KIND_UI_WINDOW)
    win.set_click_through(True)
    # 把镜头排除出屏幕捕获：截区滑入镜头自身时不会把红边框/十字线递归放大（全红反馈）。
    # WDA_EXCLUDEFROMCAPTURE 需 Win10 2004+；录屏可见时由背景过滤防止自捕获。
    wda_state = [False]   # 持有人：托盘「录屏可见」选项运行时切换
    if CFG.get("exclude_from_capture", True) and hasattr(user32, "SetWindowDisplayAffinity"):
        wda_state[0] = bool(user32.SetWindowDisplayAffinity(host_hwnd, 0x11))
    print(f"[lens] exclude-from-capture: {wda_state[0]}"
          f"{'' if CFG.get('exclude_from_capture', True) else '（已按配置关闭，录屏软件可拍到放大镜）'}",
          flush=True)
    # 显示器缩放比 dsf：只用于拖动坐标换算——screenX/clientX 恒为 DIP，
    # SetWindowPos 要物理 px，故乘 dsf（与 WebView2 是否做 DPI 补偿无关）。
    if hasattr(user32, "GetDpiForWindow"):
        user32.GetDpiForWindow.argtypes = [wt.HWND]
        user32.GetDpiForWindow.restype = wt.UINT
        dsf = user32.GetDpiForWindow(host_hwnd) / 96.0
    else:
        dsf = 1.0
    print(f"[lens] display scale: {dsf}", flush=True)

    def get_host():
        return host_hwnd

    window_filter = AsyncWindowFilter(
        get_host, lambda: running, lambda: visible and not wda_state[0])

    def set_lens_visible(on):
        user32.ShowWindow(get_host(), 4 if on else 0)   # SW_SHOWNOACTIVATE / SW_HIDE

    def set_lens_pos_size(x, y, d):
        user32.SetWindowPos(get_host(), None, x, y, d, d, SWP_NOZORDER | SWP_NOACTIVATE)

    def apply_click_through(on):
        nonlocal click_through
        if on != click_through:
            click_through = on
            win.set_click_through(on)

    def resize_lens(d):
        # 直径改 CSS transform 缩放：窗口几何（SetWindowPos）完全不动——分层窗口
        # 画面滞后几何一帧是残影/双圈闪现的根源，几何不动则滞后无从谈起。
        # 内容净放大倍数=zoom，与直径无关。lens 元素物理尺寸恒为 DMAX*s
        # （WebView2 做不做 DPI 补偿都成立：补偿时 CSS=DMAX/dsf 再乘 dsf 还原），故 s=d/DMAX。
        d = clamp(int(d), DMIN, DMAX)    # 统一钳制：滚轮和托盘都走这里
        CFG["diameter"] = d
        def _do():
            call_js(view, "setScale", d / DMAX)
            frame_evt.set()                    # 立即补一帧，低频态下不留空窗
        view.dispatch(_do)

    def clamp_zoom(z):
        return max(1.0, min(3.0, float(z)))   # 上限统一 3x：托盘/右键拖/bridge 曾三处不一致

    # ---- Bridge：供将来设置面板调用 ----
    def _set_zoom(z):
        CFG["zoom"] = clamp_zoom(z)
        frame_evt.set()                        # 所有调倍入口统一立即补帧，低频态不留旧画面

    def _zoom_by(dz):
        _set_zoom(round((float(CFG["zoom"]) + float(dz)) * 4) / 4)

    win.bridge.expose(_set_zoom, name="set_zoom")
    win.bridge.expose(lambda d: resize_lens(CFG["diameter"] + int(d) * 20), name="wheel_resize")
    _fsr_reported = [False]
    def _fsr_status(ok):
        if not _fsr_reported[0]:
            _fsr_reported[0] = True
            print(f"[fsr] WebGL2 可用={bool(ok)}", flush=True)
    win.bridge.expose(_fsr_status, name="fsr_status")
    _ewa_reported = [False]
    def _ewa_status(ok):
        if not _ewa_reported[0]:
            _ewa_reported[0] = True
            print(f"[ewa] WebGL2 可用={bool(ok)}", flush=True)
    win.bridge.expose(_ewa_status, name="ewa_status")
    _glz_reported = [False]
    def _glz_status(ok):
        if not _glz_reported[0]:
            _glz_reported[0] = True
            print(f"[glz] WebGL2 可用={bool(ok)}", flush=True)
    win.bridge.expose(_glz_status, name="glz_status")
    win.bridge.expose(_zoom_by, name="zoom_by")
    drag_off = [0, 0]   # 拖动起点：鼠标屏幕坐标 - 窗口左上角

    def begin_drag(sx, sy):
        rect = wt.RECT()
        user32.GetWindowRect(get_host(), ctypes.byref(rect))
        drag_off[0] = int(sx * dsf) - rect.left    # JS 是 CSS px，SetWindowPos 要物理 px
        drag_off[1] = int(sy * dsf) - rect.top

    def drag_to(sx, sy):
        # 自实现拖动：不做系统那套顶边回弹/吸附；只保证当前可见圆不离开虚拟屏。
        virtual_x, virtual_y = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
        virtual_w, virtual_h = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
        window_x = int(sx * dsf) - drag_off[0]
        window_y = int(sy * dsf) - drag_off[1]
        limit_left, limit_top, limit_right, limit_bottom = lens_window_drag_limits(
            virtual_x, virtual_y, virtual_w, virtual_h, CFG["diameter"]
        )
        window_x = clamp(window_x, limit_left, limit_right)
        window_y = clamp(window_y, limit_top, limit_bottom)
        user32.SetWindowPos(get_host(), None, window_x, window_y, 0, 0,
                            SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOSIZE)
    win.bridge.expose(begin_drag, name="begin_drag")
    win.bridge.expose(drag_to, name="drag_to")
    win.bridge.expose(lambda d: resize_lens(int(d)), name="set_diameter")
    win.bridge.expose(lambda on: (CFG.update(smoothing=bool(on)),
                                  call_js(view, "setSmoothing", bool(on))), name="set_smoothing")
    win.bridge.expose(lambda w, s, c: (CFG.update(border_width=int(w), border_style=s, border_color=c),
                                       call_js(view, "setBorder", int(w), s, c)),
                      name="set_border")

    # ---- 抓屏推送线程 ----
    def capture_loop():
        nonlocal frame_id, inflight, visible, last_pos, last_grab, prev_frame
        was_high = False          # 已确认的稳定频率状态；本轮检测结果写回这里
        stable_since = None       # 高频下首个“哨兵未命中且 bytes 相同”的时刻
        high_reason = "mouse"     # 进入高频的原因：mouse / content / cursor
        last_n = 0                # 上一段打印时的帧数（区间速率用）
        last_t = stats["t0"]
        fps_tick_n = 0            # 1s 实时 fps：循环 tick 数
        fps_tick_proc = 0         # 1s 实时 fps：实际处理帧数
        fps_tick_t = time.perf_counter()
        while running:
            # noinspection PyBroadException
            try:
              t0 = time.perf_counter()
              if visible:
                  # 按住 Alt 时临时取消穿透，允许拖动/滚轮/右键（松开后恢复）。
                  # LL 钩子已做即时翻转，这里是兜底；apply_click_through 幂等，双路无害。
                  alt_held = bool(user32.GetAsyncKeyState(DRAG_VK) & 0x8000)
                  apply_click_through(not alt_held)

                  d = CFG["diameter"]
                  z = max(1.0, float(CFG["zoom"]))
                  w = h = max(8, int(d / z))
                  cur = wt.POINT()
                  user32.GetCursorPos(ctypes.byref(cur))
                  lr = wt.RECT()
                  user32.GetWindowRect(get_host(), ctypes.byref(lr))
                  rcx, rcy = (lr.left + lr.right) / 2, (lr.top + lr.bottom) / 2
                  radius = CFG["diameter"] / 2
                  inside_lens = ((cur.x - rcx) ** 2 + (cur.y - rcy) ** 2) <= radius ** 2
                  hide_system_cursor(inside_lens and
                                     (CFG["show_cursor"] or CFG["marker"] == "cross"))
                  virtual_x, virtual_y = (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77))
                  virtual_w, virtual_h = (user32.GetSystemMetrics(78), user32.GetSystemMetrics(79))
                  x = clamp(cur.x - w // 2, virtual_x, virtual_x + virtual_w - w)
                  y = clamp(cur.y - h // 2, virtual_y, virtual_y + virtual_h - h)
                  # high：哨兵命中则继续；未命中再由 bytes 复核，连续静默后才降 low。
                  # low：只按 low_interval 抓帧，由 bytes 精确比较负责立即升 high。
                  now = time.perf_counter()
                  moved = (cur.x, cur.y) != last_pos
                  cursor_animated = cursor_ctx.poll_animation()
                  if moved:
                      high_reason = "mouse"
                  elif cursor_animated:
                      high_reason = "cursor"
                  is_high = was_high or moved or cursor_animated
                  need = (is_high or now - last_grab >= CFG["low_interval"]
                          or frame_evt.is_set())
                  # 录屏可见模式保持 WDA_NONE；重叠截区用 PrintWindow 按 Z 序
                  # 实时重建镜头下方的桌面与其他窗口，不读取旧帧、不切换采集属性。
                  recordable = not wda_state[0]
                  overlap = False
                  if recordable:
                      # 整个宿主窗口（含透明环）都由背景泵过滤，判定范围保持一致。
                      overlap = not (x + w <= lr.left or x >= lr.right or
                                     y + h <= lr.top or y >= lr.bottom)
                  window_filter.fast = overlap
                  with lock:
                      busy = inflight >= 2                   # 简单背压：UI 侧积压超过 2 帧就丢帧
                  if need and busy:
                      stats["skip"] += 1
                  # 停摆看门狗：>3s 无新帧时强制诊断一次（freeze 根因不靠猜）
                  if now - stats.setdefault("last_frame_t", now) > 3.0 and visible:
                      if not stats.get("wd_warned"):
                          stats["wd_warned"] = True
                          print(f"[watchdog] 帧停摆 {now - stats['last_frame_t']:.1f}s："
                                f"need={need} busy={busy} inflight={inflight} "
                                f"visible={visible} frame_id={frame_id}", flush=True)

                  if need and not busy:
                      t1 = time.perf_counter()
                      raw = wgc.grab(x, y, w, h)
                      if raw is None:
                          time.sleep(0.005)   # 首帧未至；主路径不再回退 GDI BitBlt
                          continue
                      # grab 返回独立的扁平 BGRA 字节串，无需 reshape 或额外转换。
                      if overlap:
                          window_filter.apply(raw, x, y, w, h, get_host())
                      # 非边缘时 cur-x/y 恒为截区中心；动画只更新 sprite 图像。
                      cursor_ctx.composite(raw, x, y, w, h, cur.x, cur.y)
                      capture_source = wgc
                      force = frame_evt.is_set()          # 强制帧标志须在 clear 之前取
                      frame_evt.clear()
                      g_now = sentinel_grid_for(w)
                      if g_now != hot_grid[0]:
                          hot_blocks.clear()   # 块布局变化（尺寸或 grid 自适应），旧热度失效
                          hot_grid[0] = g_now
                      prev_ok = prev_frame is not None and len(prev_frame) == len(raw)
                      identical = False
                      next_high = is_high
                      if prev_ok and is_high:
                          changed = sentinel_diff(raw, prev_frame, w, h, hot=hot_blocks)
                          if changed:
                              stable_since = None
                          else:
                              # 哨兵未命中只代表“可能静止”；bytes 相同才开始累计静默。
                              identical = raw == prev_frame
                              if identical:
                                  if stable_since is None:
                                      stable_since = now
                                  next_high = (now - stable_since < CFG["stable_delay"])
                              else:
                                  stable_since = None
                                  next_high = True
                      elif prev_ok:
                          # low 不做随机采样；任意像素不同立即升频。
                          stable_since = None
                          identical = raw == prev_frame
                          next_high = not identical
                          if next_high:
                              high_reason = "content"
                      else:
                          stable_since = None
                      if prev_ok and next_high:
                          stats["trip"] += 1
                      if next_high != was_high:
                          print(f"[freq] {'high' if next_high else 'low'} ({high_reason})", flush=True)
                          was_high = next_high
                      if prev_frame is not None and len(prev_frame) != len(raw):
                          hot_blocks.clear()   # 截区尺寸变化，旧热度对应的块布局失效
                      if not identical:
                          prev_frame = bytes(raw)
                      if identical and not force:
                          last_pos = (cur.x, cur.y)
                          last_grab = now
                          stats["reskip"] += 1
                          time.sleep(max(0.0, (1.0 / CFG["fps"] if visible else CFG["low_interval"])
                                         - (time.perf_counter() - t0)))
                          continue
                      last_pos = (cur.x, cur.y)
                      last_grab = now
                      t2 = time.perf_counter()
                      mode, payload = encode_frame(raw, enc_state)
                      t3 = time.perf_counter()
                      stats["cap"] += t2 - t1
                      stats["enc"] += t3 - t2
                      stats["blt"] += capture_source.last_blt
                      stats["blt_max"] = max(stats["blt_max"], capture_source.last_blt)
                      stats["dib"] += capture_source.last_dib
                      stats["n"] += 1
                      if CFG["perf_log"] and stats["n"] % 300 == 0:
                          n = stats["n"]
                          eff = (n - last_n) / max(1e-9, now - last_t)   # 区间速率，非累积
                          last_n, last_t = n, now
                          state = "high" if was_high else "low"
                          rss = _rss_mb()
                          if rss > 1500:
                              # 内存安全阀：超过阈值就明确报告采集帧引用异常
                              if wgc.ok:
                                  print(f"[mem-wd] RSS {rss:.0f}MB 超限，请检查采集帧引用", flush=True)
                          print(f"[perf] frames={n} ({eff:.1f}fps {state}, skip={stats['skip']}, trip={stats['trip']}, reskip={stats['reskip']}, rss={rss:.0f}MB)  "
                                f"capture={stats['cap']/n*1000:.2f}ms "
                                f"(blt={stats['blt']/n*1000:.2f} max={stats['blt_max']*1000:.0f}ms "
                                f"dib={stats['dib']/n*1000:.2f})  "
                                f"encode={stats['enc']/n*1000:.2f}ms", flush=True)
                      frame_id += 1
                      with lock:
                          inflight += 1
                      fid = frame_id
                      def send(_fid=fid, _mode=mode, _payload=payload, _w=w, _h=h):
                          nonlocal inflight
                          try:   # 整体包 try：Ctrl+C 也可能落在 finally 的抢锁上，那里在外层接不到
                              try:
                                  call_js(view, "onFrame", _fid, _mode, _payload, _w, _h, CFG["scale"])
                              finally:
                                  with lock:
                                      inflight -= 1
                          except KeyboardInterrupt:
                              pass   # 本函数在原生消息循环的 ctypes 回调里执行，
                                     # 异常穿出 FFI 边界会被吞并打印 traceback，必须就地捕获
                      try:
                          view.dispatch(send)
                      # noinspection PyBroadException
                      except Exception:              # dispatch 失败归还计数，防背压永久卡死
                          with lock:
                              inflight -= 1
                          raise
                      stats["last_frame_t"] = time.perf_counter()
                      stats["wd_warned"] = False
                      fps_tick_proc += 1
              else:
                  hide_system_cursor(False)
              interval = 1.0 / CFG["fps"] if visible else CFG["low_interval"]
              elapsed = time.perf_counter() - t0
              fps_tick_n += 1
              _now = time.perf_counter()
              if _now - fps_tick_t >= 1.0:
                  print(f"[fps] {fps_tick_proc/(_now-fps_tick_t):5.1f} proc/s | "
                        f"{fps_tick_n/(_now-fps_tick_t):5.1f} tick/s | "
                        f"{'high' if was_high else 'low'}", flush=True)
                  fps_tick_n = 0; fps_tick_proc = 0; fps_tick_t = _now
              time.sleep(max(0.0, interval - elapsed))
            except Exception:
                traceback.print_exc()
                time.sleep(0.2)   # 异常后降频重试，避免全速热循环刷屏（评审 #2）


    # ---- PPT 全屏状态机 ----
    def state_loop():
        nonlocal visible, manual_hidden, manual_wake
        ppt_fs_prev = None
        while running:
            # noinspection PyBroadException
            try:
                ppt_fs = foreground_is_ppt_fullscreen()
                if ppt_fs != ppt_fs_prev:                  # 状态翻转时清掉手动覆盖
                    ppt_fs_prev = ppt_fs
                    manual_hidden = manual_wake = False
                want = (not ppt_fs) and not manual_hidden
                if ppt_fs:
                    want = manual_wake
                if want != visible:
                    visible = want
                    print(f"[vis] {'show' if want else 'hide'} (ppt_fs={ppt_fs}, "
                          f"manual_hidden={manual_hidden}, wake={manual_wake})", flush=True)
                    view.dispatch(lambda w=want: set_lens_visible(w))
                # 可见性看门狗：状态机认为该显示但窗口实际不可见（异常隐藏/外部
                # 干扰/WebView 崩溃后的灵异消失）时自动恢复并留证据。
                # 启动宽限 1.5s：窗口初始 show 前的瞬间不算异常
                if (visible and time.perf_counter() - stats["t0"] > 1.5
                        and not user32.IsWindowVisible(get_host())):
                    print("[lens-wd] 窗口异常不可见，强制恢复", flush=True)
                    user32.ShowWindow(get_host(), 4)
                # 被其他同级置顶窗口压盖时重申：GW_HWNDFIRST 返回置顶组 Z 序第一的实际句柄。
                # HWND_TOPMOST(-1) 只是 SetWindowPos 的特殊参数，不是 GetWindow 的返回值。
                if user32.GetWindow(get_host(), GW_HWNDFIRST) != get_host():
                    user32.SetWindowPos(get_host(), -1, 0, 0, 0, 0,
                                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            except Exception:
                traceback.print_exc()
            time.sleep(0.3)

    # ---- 全局快捷键线程（RegisterHotKey 到本线程消息队列） ----
    def on_hotkey(toggle):   # wake 分支已由 toggle=False 表达，原 wake 形参从未被读取
        nonlocal manual_hidden, manual_wake
        if toggle:
            if foreground_is_ppt_fullscreen():
                print("[hotkey] PPT 全屏中：显示/隐藏被忽略（Ctrl+Alt+M 临时唤醒）", flush=True)
            else:
                manual_hidden = not manual_hidden
        else:
            manual_wake = not manual_wake

    def on_tray_cmd(cmd):
        if cmd == ID_TRAY_TOGGLE:
            on_hotkey(True)
        elif cmd == ID_TRAY_ZIN:
            _set_zoom(float(CFG["zoom"]) + 0.5)
            print(f"[zoom] {CFG['zoom']}", flush=True)
        elif cmd == ID_TRAY_ZOUT:
            _set_zoom(float(CFG["zoom"]) - 0.5)
            print(f"[zoom] {CFG['zoom']}", flush=True)
        elif cmd == ID_TRAY_DIN:
            resize_lens(CFG["diameter"] + 50)
        elif cmd == ID_TRAY_DOUT:
            resize_lens(CFG["diameter"] - 50)
        elif cmd == ID_TRAY_ENC:
            CFG["encode"] = "raw" if CFG["encode"] == "deflate" else "deflate"
            print(f"[encode] mode={CFG['encode']}", flush=True)
        elif cmd == ID_TRAY_SCALE:
            order = ["js", "gllanczos", "fsr", "ewa"]
            cur = CFG["scale"] if CFG["scale"] in order else "js"
            CFG["scale"] = order[(order.index(cur) + 1) % len(order)]
            frame_evt.set()   # 立即补帧，切换瞬间不留旧档画面
            print(f"[scale] {CFG['scale']}", flush=True)
        elif cmd == ID_TRAY_SMOOTH:
            CFG["smoothing"] = not CFG["smoothing"]
            view.dispatch(lambda: call_js(view, "setSmoothing", CFG["smoothing"]))
            print(f"[smooth] {CFG['smoothing']}", flush=True)
        elif cmd == ID_TRAY_CURSOR:
            CFG["show_cursor"] = not CFG["show_cursor"]
            frame_evt.set()
            print(f"[cursor] show={CFG['show_cursor']}", flush=True)
        elif cmd == ID_TRAY_EXCLUDE:
            # 只在用户切换选项时改变 WDA；录屏可见期间由背景过滤承担自捕获防护。
            wda_state[0] = not wda_state[0]
            if hasattr(user32, "SetWindowDisplayAffinity"):
                user32.SetWindowDisplayAffinity(get_host(), 0x11 if wda_state[0] else 0)
            CFG["exclude_from_capture"] = wda_state[0]
            print(f"[lens] exclude-from-capture → {wda_state[0]}",
                  flush=True)
        elif cmd == ID_TRAY_WAKE:
            on_hotkey(False)   # 与 Ctrl+Alt+M 等价：PPT 全屏期间临时唤醒
        elif cmd == ID_TRAY_MARKER:
            CFG["marker"] = "cursor" if CFG["marker"] == "cross" else "cross"
            view.dispatch(lambda: call_js(view, "setMarker", CFG["marker"]))
            print(f"[marker] {CFG['marker']}", flush=True)
        elif cmd == ID_TRAY_EXIT:
            view.dispatch(lambda: view.terminate())

    def control_loop():
        def try_reg(fid, mods, vk):
            # W/A 双名兜底：个别系统 user32 导出异常时至少诊断清楚，不让线程崩掉
            for name in ("RegisterHotKeyW", "RegisterHotKeyA"):
                fn = getattr(user32, name, None)
                if fn is None:
                    continue
                fn.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
                fn.restype = wt.BOOL
                if fn(None, fid, mods, vk):
                    return name
            return None
        # 托盘：RegisterHotKey 不可用机器上的主控入口
        tray = None
        try:
            def build_extra_menu(menu):
                flag = 0x0008 if CFG["encode"] == "deflate" else 0x0000   # MF_CHECKED
                label = "deflate 压缩"
                if CFG["encode"] == "auto":
                    label += f"（auto→{enc_state['mode']}）"
                user32.AppendMenuW(menu, flag, ID_TRAY_ENC, label)
                scale_names = {
                    "js": "JS 平滑（WebGL 不可用时的回退）",
                    "gllanczos": "GL-Lanczos+USM（默认）",
                    "fsr": "FSR 1.0（WebGL）", "ewa": "EWA LanczosSharp（Jinc，高负载）",
                }
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_SCALE,
                                   "放大算法：" + scale_names.get(CFG["scale"], CFG["scale"])
                                   + "（点击切换）")
                flag = 0x0008 if CFG["smoothing"] else 0x0000
                user32.AppendMenuW(menu, flag, ID_TRAY_SMOOTH, "平滑放大")
                flag = 0x0008 if CFG["show_cursor"] else 0x0000
                user32.AppendMenuW(menu, flag, ID_TRAY_CURSOR, "显示居中鼠标指针")
                flag = 0x0008 if wda_state[0] else 0x0000
                user32.AppendMenuW(menu, flag, ID_TRAY_EXCLUDE,
                                   "对录屏软件隐身（EV/OBS 拍不到放大镜）")
                marker_names = {"cross": "红十", "cursor": "居中鼠标指针", "none": "无"}
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_MARKER,
                                   "中心标记：" + marker_names.get(CFG["marker"], "居中鼠标指针")
                                   + "（点击切换）")
            tray = TrayIcon(f"livezoom v{__version__}（左键 显示/隐藏，右键 菜单）",
                            on_click=lambda: on_hotkey(True),
                            on_command=on_tray_cmd,
                            on_build_menu=build_extra_menu)
        except _NATIVE_ERRORS as e:
            print(f"[tray] 托盘创建失败: {e}", flush=True)
        # 热键：优先 RegisterHotKey，导出不存在的系统降级 WH_KEYBOARD_LL 钩子
        r1 = try_reg(HOTKEY_TOGGLE, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_H)
        r2 = try_reg(HOTKEY_WAKE, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_M)
        print(f"[hotkey] toggle={r1} wake={r2}", flush=True)
        registered = {VK_H: bool(r1), VK_M: bool(r2)}
        if not all(registered.values()):
            print("[hotkey] 部分热键注册失败，用 WH_KEYBOARD_LL 钩子兜底", flush=True)

            def _on_alt(down):
                view.dispatch(lambda d=down: apply_click_through(not d))

            def _on_ll_key(vk):
                if not registered[vk]:       # 已注册成功的热键仍走 WM_HOTKEY，避免双触发
                    on_hotkey(vk == VK_H)

            if install_ll_hook(_on_ll_key, on_alt=_on_alt):
                print("[hotkey] LL 钩子已安装（含拖动键即时穿透切换）", flush=True)
            else:
                print("[hotkey] LL 钩子安装失败，已注册热键与托盘仍可用", flush=True)
        msg = wt.MSG()
        while True:
            if not bool(running):   # bool() 阻断 Pylance 字面量窄化，防误报不可达
                break
            if user32.GetMessageW(ctypes.byref(msg), None, 0, 0) <= 0:
                break
            if msg.message == 0x0312:                      # WM_HOTKEY
                if msg.wParam == HOTKEY_TOGGLE:
                    on_hotkey(True)
                elif msg.wParam == HOTKEY_WAKE:
                    on_hotkey(False)
            user32.TranslateMessage(ctypes.byref(msg))     # 托盘窗口消息需要分发
            user32.DispatchMessageW(ctypes.byref(msg))
        if _LL_HOOK:
            user32.UnhookWindowsHookEx(_LL_HOOK)
        if tray:
            tray.close()

    tids = {}   # 线程原生 ID（control_loop 用于接收退出通知）
    def control_loop_tid():
        tids["control"] = threading.get_native_id()
        control_loop()
    threads = [threading.Thread(target=capture_loop, daemon=True),
               threading.Thread(target=state_loop, daemon=True),
               threading.Thread(target=control_loop_tid, daemon=True),
               threading.Thread(target=window_filter.run, daemon=True)]
    for t in threads:
        t.start()

    # 初始位置：放在光标右下方
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    vw, vh = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
    min_x, min_y, max_x, max_y = lens_window_drag_limits(
        vx, vy, vw, vh, CFG["diameter"])
    # 鼠标靠近右/下边缘启动时，默认 +40 会把整个可见圆推出屏幕。
    start_x = clamp(pt.x + 40, min_x, max_x)
    start_y = clamp(pt.y + 40, min_y, max_y)
    set_lens_pos_size(start_x, start_y, DMAX)

    # Ctrl+C / 关控制台时走正常退出路径（view.terminate），从源头杜绝回调内的
    # KeyboardInterrupt（那类异常穿出 FFI 边界只打 traceback、拦不干净）。
    # 处理器返回 True 表示事件已处理，Python 默认的 SIGINT 处理器不再触发。
    _ctrl_cb = ctypes.WINFUNCTYPE(wt.BOOL, wt.DWORD)(lambda evt: (
        view.dispatch(lambda: view.terminate()), True)[1] if evt in (0, 2) else False)
    kernel32.SetConsoleCtrlHandler(ctypes.cast(_ctrl_cb, ctypes.c_void_p), True)

    view.set_html(page_html(CFG))
    call_js(view, "setSmoothing", CFG["smoothing"])
    try:
        win.run()
    except KeyboardInterrupt:
        pass                               # Ctrl+C 同样转入下面的统一清理
    finally:
      try:   # 清理段也可能被 Ctrl+C 打断（消息泵在 FFI 调用中），整体兜底
        running = False
        # 通知 control_loop 退出：GetMessageW 收到 WM_QUIT 返回后，其清理段
        # （卸载 LL 钩子、移除托盘图标）才真正执行；join 等全部线程落定再关 GDI 对象，
        # 避免 0.05s 盲等不够、抓屏线程还在用已删除句柄的竞态
        if "control" in tids:
            user32.PostThreadMessageW(tids["control"], WM_QUIT, 0, 0)
        for _t in threads:
            _t.join(timeout=2.0)   # 隐藏期单轮 sleep 可达 low_interval，超时留余量
        hide_system_cursor(False)
        cursor_ctx.close()
        wgc.close()
        # 让 WebView2 走 WM_DESTROY 正常销毁再退出，缓解 Chromium 退出时
        # "Chrome_WidgetWin_0 Error=1412"（类注销时仍有窗口未销毁）的噪音。
        # 无害但碍眼；若仍出现，属库内部销毁顺序，不影响功能。
        try:
            user32.DestroyWindow(get_host())
        except OSError:                    # ctypes 失败抛 WinError(OSError 子类)
            pass
        winmm.timeEndPeriod(1)
        qmsg = wt.MSG()
        for _ in range(200):
            if not user32.PeekMessageW(ctypes.byref(qmsg), None, 0, 0, 0x0001):  # PM_REMOVE
                break
            user32.TranslateMessage(ctypes.byref(qmsg))
            user32.DispatchMessageW(ctypes.byref(qmsg))
            if qmsg.message == WM_QUIT:
                break
            time.sleep(0.005)
      except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("[exit] KeyboardInterrupt 在 __main__ 层拦截", flush=True)