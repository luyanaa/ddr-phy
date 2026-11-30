# adpll_gen DDR1 第二轮深度检查 — 证据报告（2026-11-29）

检查人：ddr-phy 侧（Orchestrator 委派 explorer 深度取证，证据经逐项复核采信）
检查对象：`/grid/adpll_gen`（HEAD `f3ca922`）
基准：`docs/ADPLL_DDR1_REQUIREMENTS.md`（v0.1）§1–§5；第一轮报告 `ADPLL_DDR1_SECOND_CHECK.md`

**总判定：第一轮报告（基准 HEAD `d8bf7e0`）在过程与部分实项上已大面积过期。** adpll_gen 当前 HEAD 为 `f3ca922`（2026-11-28 深夜至 11-29），9 个 ddr1 文件**已全部提交**（P0 已完成大半）、tests.mk 仍无 ddr1 target（P0 未闭环）、TDC/monitor/TRIM 等 §2.2 项已有硬件实现（pass-2 实际已开始）。

---

## Q1. PLL_LOCKED 语义：是相位锁定，不是仅频率锁定 —— 但行为仿真从未证明它

**PROVEN（结构上 = true phase lock）**：

- 宏 `pll_logic` 的 `LOCKED` 输出 = `locked_q & ~ref_fail & ~dco_fail & REF_OK`（`src/pll_logic.v:386`）。`locked_q` 仅在 FSM 的 3'b011 态且 `PHASE_LOCK` 持续 `LOCKED_WAIT=64` 个 INJ_EDGE 周期后置位（`pll_logic.v:527-530`），`LOCKED_WAIT` 计数期间 `PHASE_LOCK` 掉即清零回 3'b010（`pll_logic.v:512-521`）。
- `PHASE_LOCK` 来自 `pll_lock_detector`（`pll_logic.v:428-438`）：**"activity/balance" 型判据** —— `LOCK_COUNT=16` 个有效 SS-BBPD 样本的窗口内必须同时出现 P(01) 和 N(11) 两种符号（`lock_detector.v:98-106`），即 bang-bang 相位环在两向间振荡 = 相位锁；单边流/stuck 判失锁（`LOSS_COUNT=4` 连续无效样本，`lock_detector.v:88-91`）。
- 频率侧：`FREQ_LOCKED`（sticky）= 锁窗（`LOCK_WINDOW=256` 个 REF，窗口和 ≈ 1 count ≈ 244 ppm @FCW=16）内 `cnt_done >= LOCK_LIMIT=64`（`pll_logic.v:25,48`；`freq_lock.v:61,434-437`）；live 的 `FREQ_OK` 在窗离开 FCW±`LOCK_TOL=8` 计数后 `FREQ_LOSS=4` 次 miss 即掉（`freq_lock.v:66,331-338`），且 `LOCK = PHASE_LOCK & FREQ_OK`（`pll_logic.v:297`）——频率窗掉出也会把相位环拉回频率再捕获（`pll_logic.v:501-506`）。
- 双看门狗：REF 丢失 → `ref_fail` sticky；DCO 停振 → `DCO_OK`（10-bit Gray + 2FF + 停振计数，`pll_logic.v:304-360,386`）。

**结论：RTL 语义是"频率+相位"完整锁定，`PLL_LOCKED` 不是频率锁放行。DDR 链带相位 dither 上电的风险不来自宏判据本身，而来自：**

- **MISSING（行为级）**：`sim/outputs/ihp-sg13g2/lock/LOCK_TRANSIENT.md:8-22` —— 行为 DCO 模型下 `FREQ_LOCKED` 第 578 REF（≈5.78 µs）断言，但**完整 `LOCKED` 在 1600 REF 内从未断言**；原因是行为 `sim_SSBBPD` 把每个 N 样本都标 `ILL_N`，相位环积分器 railed（`dlf.INT→65535, FINE→31`），fine-code ±1 极限环/dither 不可测。文档自认："A real dither transient needs a gate-level + SDF closed loop or a SPICE closed loop — neither is runnable in this repo"（L20-21）。
- handoff 文档已正面回应（`docs/DDR1_HANDOFF.md:123-130` §7）：LOCKED 由构造 = 相位锁定，"macro has never asserted LOCKED in behavioral simulation" 是已知缺口，200 µs 预算瓶颈在上游 PLL，需宏侧签核。**RISK**：200 µs 窗口（需求 §2 L45）目前只有"频率 2.5 µs + 行为 DLL 300 ns"的合成论证，上游相位锁定时间 = 未证。

**PROVEN（ddr1 链自身的相位锁定）**：`DDR1_CK90_DLL` 的 `DLL_LOCKED` 是独立相位判据（|master 残差|≤192 ps 连续 8 次，`ddr1_ck90_dll.v:122-125,695-704`；失锁 640 ps master × 3 样本 fail-closed，L126-139），不依赖宏 `LOCKED` 的相位质量——只依赖 `PLL_LOCKED` 作为使能门（`.RST(RST|~PLL_LOCKED) .EN(PLL_LOCKED)`，`ddr1_clock_top.v:164`）。

## Q2. dll8 资产评估（可复用的 PDK 签核延迟线）

**PROVEN**：

- 资产存在且签核度高：`dll8` workstream ~45 commits；element 宏 + line4 宏 `KLayout DRC 0 / LVS MATCH`（commit `212e4d8`，`flow/macro/dll8_cells/REPORT_signoff.md`）；line4 集成 LibreLane 布线 0-DRC 验证（`flow/macro/dll8_line4_macro/REPORT_integration.md`），**但电源连接被 blocked**（`REPORT_power.md`：宏 0.16 um 电源 pad 无法落 via，power respin 已 v2 signoff，commit `7916987/4e2babb`；tile PnR 当前卡在 EN pin field 0.51/0.21 um 规则极限，`f3ca922`）。
- 单元结构（`src/dll8_line.v:8-26,86-136`）：stage1+stage2 = 2×stock `sg13g2_inv_4` + 7-bit 温度计（127 finger）对称 N/P switched `sg13_moscap`（1.0×1.0 um frozen size，~12.8 fF/finger）。line4 = 4 元素级联，TAP0..3 长度匹配；**每元素独立 127-bit EN 总线**（127 码，≥32 码要求满足 4 倍）。
- PVT 表征：`flow/characterization/dll8_pex2/REPORT.md:52-62` + `stock_elem.json`（pulse 实测）：SS base 146.4 ps（code0）→ 654.3 ps（code127），**单元素 SS 全 span ~508 ps**；TT 90→512 ps；FF 61→477 ps。per-finger 步进 SS ~3.8-7.4 ps、TT ~4.7 ps、FF ~3.5 ps（REPORT §4）。**单元素 span（~0.5-0.7 ns）远不够 0–5 ns**；但 8 元素级联（dll8_line4×2）= 0.5-2.0 ns/段，这正是 ddr1 链的选法。
- 控制律/线性度：**非纯线性**。RTL 注释自认曲线强凸（"local LSB 1 ps at code 0 → 8.9 ps at code 112, SS"，`dll8_line.v:32-37`），`A2/A3` 二/三次拟合项补偿（`dll8_line.v:55-56`；`flow/characterization/ddr1_dll_chain.py` bare-cascade SPICE 21 角全 clean：锁码 32.7/71.6/94.2 SS/TT/FF、monotone、CODE_INIT=48，`docs/DDR1_CLOCKING.md:112-116`）。
- 面积/封装：`dll8_line4.lef` SIZE 69.26×358.53 um ≈ **24150 um²/宏**；ddr1 链 10 个宏 = **~241 kum²**，5 段布局需 common-centroid/interdigitate（handoff §4 L90-93）。
- 接口：IN/OUT + TAP0..3 + 4×EN[126:0] + VDD/VSS；极性契约 `strap[j]=th[j] XOR (j odd)`（`dll8_line4.v:1-30` header，`ddr1_dll_phys.v:71-87` 解码器真值表 RTL 仿真验证过 8 码×127 位）。
- 频率表征 SS 279–337 / TT 437–553 / FF 659–837 MHz（`docs/MPW_REVIEW_2026-11-25.md:153`，8-phase 闭环 conformance 5-16 ps worst，L139-143）。

**MISSING（用于判定两种复用）**：

- **(a) DQS 0-5 ns 线**：PROVEN 不足。单宏 4 元素 SS 最大 ~654×4 ≈ 2.6 ns（元素级 SPICE 上界），5-6 宏级联才有 0-5 ns span，且该级联**无 SPICE/PnR/单调性证据**；line4 的 TAP 在 macro 内长度匹配，跨宏串联需要新 PnR。控制律非线性（凸性）对 DQS"严格单调+步长≤200 ps 且边界步 ≤1.5×标称"的要求需逐角复验——**没有 DQS 用途的 dll8 码表**。
- **(b) ck90 replica 段**：PROVEN 较好。`DDR1_DLL_SEG_PHYS`（`ddr1_dll_phys.v:92-108`）= 2×dll8_line4/段、5 段共享 1 个 7-bit 温度计码（`ddr1_ck90_dll.v:393-404`），T/4 比值**由构造成立**（4 段串联锁 T，1 段 = T/4）；链 SPICE 21/21 clean（锁定码单调、FF headroom 33 码）。MISSING：宏电源 respin 后重布线（`REPORT_power.md`）、5 段 interdigitate 布局失配只给了同宏 σ≈1.7 ps（跨 die 梯度未测，handoff §4）、真实 liberty 仍是 stub placeholder（`REPORT_integration.md` "Real liberty ... placeholder arcs"）。

## Q3. FINE_DELAY_CELL / DQS 粗细链结构意图与 IHP 单调性证据

**PROVEN**：

- DQS 线结构意图 = `src/ddr1_dqs_delay_line_phys.v:118-132`：IMPL=1 时 **128×`FINE_DELAY_CELL` 串联**，每 1 cell 1 tap（CELLS_PER_TAP=1 重定尺寸，L18-25 注释：2 cell/tap 正好打穿 SS 200 ps 步进限被 FAIL 后改 1 cell）。
- `FINE_DELAY_CELL`（`src/fine_delay.v:5-31`）= `INVX5(inv_b) + NAND3(dyn) + INVX5(inv_1)` 其中 `LOAD` 被 NAND3 动态屏蔽 → 恒路径 = **2×INV 串联**；IHP130 映射（`src/pll_cells_ihp-sg13g2.v:43-58,289-306`）：`PLL_CELL_INVX5 → sg13g2_inv_4`、`PLL_CELL_INVX1 → sg13g2_inv_1`、`NAND3X1 → sg13g2_nand3_1`（该单元存在但 MUX=1 时被屏蔽）。`PLL_CELL_AND2X1 → sg13g2_and2_1`（L253-267）用于 CK90 输出 EN 门。
- **单调性 STA 证据（第一轮报告 §5 行 5 称"从未仿真"，现已过期）**：`flow/sta/run_ddr1_dqs_corners.sh` 用真实 `build/pdk_root/ihp-sg13g2` 的 `sg13g2_stdcell_{typ_1p20V_25C,slow_1p08V_125C,fast_1p32V_m40C}.lib`（L10-13）做 yosys+OpenSTA 逐 tap 提取，产物 `sim/outputs/ddr1/ihp130/ddr1_dqs_taps_{TT,SS,FF}.log/.csv`（本地生成但脚本可复现）：TT 65 ps/码 span 13.22 ns、SS 100 ps/码 span 17.65 ns、FF 45 ps/码 span 10.69 ns，**三角 128 码全部严格单调、neg step=0**（逐 CSV 复核：128 行、neg=0）。`ddr1_dqs_delay.v:51-55` 注释与之一致。这是 pre-layout（无寄生、tap 仅 0.002 pF 负载，`flow/sta/ddr1_dqs_taps.sta.tcl`）——handoff §5 明确"post-route 单调性待复验"。
- 第一轮提到的"15 个非单调 step"证据定位到了：`flow/characterization/ihp_l3_dense/README.md:37`（"There are 15 rising steps in the fine sweep"，L3 dense DCO **fine bank** 的 SPICE 频率扫描），经 `docs/DDR1_FREQ_PLAN.md:73-76` 与需求 §3.2 L71 转引。**关键辨析：那是 DCO ring 的 switched-cap fine bank（63 NAND3 位），不是 `FINE_DELAY_CELL` DQS 线**——DQS 线是 2×inv_4 纯串联无 bypass mux，单调性"by construction"（`ddr1_dqs_delay_line_phys.v:41-50` 注释）且三角 STA 已复验。第一轮把两条记录混同了。**且该 fine bank 记录本身也已被上游推翻**：`ihp_l3_dense/README.md` "RESOLVED (2026-11-23)"——15 个反转是 tstep=0.25 求解器步长伪影（步长为整个 fine 范围的 6–15 倍），tstep 收敛到 0.05/0.02 后 f16..f31 严格单调（span ~12.4 ps），"no circuit respin is needed"。即无论 DCO fine bank 还是 DQS 线，均无真实非单调证据。

**MISSING**：post-route 单调性、SS 12.65 ns > 1 个 DQS 周期时的 code 窗口封顶（`ddr1_dqs_delay_line_phys.v:27-30` 已预警，consumer 未实现封顶）、LANES=2 的 lane 间 skew。

## Q4. 系统性误差量化输入（§2.2 a-d 现状）

逐条现状（第一轮报告的 P1/P2 项多数已有对应硬件，第一轮报告写于 11-28 13:20 运行后、11-28 晚的 RTL 重写之前）：

**(a) CK90 输出未平衡 EN AND 门**：
- 现状：`CK90 = EN & ck90_int`（`ddr1_ck90_dll.v:735`）仍在；EN 在 ddr1_clock_top 接 `PLL_LOCKED`（L164 `.EN(PLL_LOCKED)`），即**门控输入是准静态的**（只在 PLL 锁状态翻转），不是时钟门。real-cell 中 `sg13g2_and2_1` 的 tpd 仍是未补偿固定超前误差。
- **替代设计已存在**：`TRIM_MASTER_PS` 参数（`ddr1_ck90_dll.v:304-325`）注释直接点名本节 P1（"matched replica gate OR calibrate in the lock target"），公式 `REGEN=0: TRIM=4·D_and; REGEN=1: TRIM=3·D_set+4·D_and`；运行时 corner 选择 `TRIM_SEL` strap 已做（`ddr1_clock_top.v:109-117,154-157`，`TRIM_TT/SS/FF_PS=1018/1472/791`，commit `376d144`，DLL TB check20c 验证 4 LSB 偏移，handoff §7 L141-148）。`DDR1_CLK_REGEN` 匹配 buf_4 输出级（`ddr1_dll_phys.v:31-40`）消掉了 master/CK90 负载失配的**主体**（load-mismatch 项 b 部分缓解）。
- **sg13g2 单元延迟数（用于 sizing D_and）**：liberty 在 `build/pdk_root/ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/`（三个角 .lib 均在树内，PDK 已解压）。从 STA 日志可得的 per-cell 数：`sim/outputs/ddr1/ihp130/de3_sta_TT.log` 首条路径 `sg13g2_dfrbpq_1 CLK→Q = 0.23 ns (TT, C=typ)`、`nor2b_1` 0.14 ns；`ddr1_dqs_taps_TT.log` 显示 **`sg13g2_inv_4` 单级 rise≈0.04 ns、fall≈0.03 ns（TT, 空载/轻载）**。nand2_1/and2_1 的 tpd 需从 .lib 直接提（本轮未逐条 grep），量级与 inv_4 同级（~30-70 ps TT）→ **D_and 量级 30-80 ps 的一轮估计站得住，但精确值待 liberty 提取**——`MISSING`（一个可 1 小时内完成的量化项）。

**(b) master/slave 负载失配**：PROVEN 部分缓解（`ddr1_dll_phys.v:31-40` 注释 + 匹配 buf_4；handoff §4 σ≈1.7 ps/element → 3σ≈16 ps vs ±100 ps 目标）。MISSING：布局 interdigitate 前无跨 die 梯度证据；`dll8_line4` stub liberty 无真实 timing arc（`REPORT_integration.md` "Remaining: Real liberty"），STA 量化未做。

**(c) $realtime 相位测量替换**：**已解决**——`src/ddr1_dll_tdc.v`（signed flash TDC：单测量链 NTAP=32 FINE_DELAY_CELL + NTAP/2 偏移链，capture 时钟 master_d，`IMPL=1` 结构体，`ddr1_dll_tdc.v:1-52`）集成在 `TDC_IMPL=1` 分支（`ddr1_ck90_dll.v:441-447,560-584`）；`$realtime` FIFO 整体在 `ifndef SYNTHESIS` 后（`ddr1_ck90_dll.v:461-482` 注释："Yosys cannot parse $realtime... silicon uses the TDC branch exclusively"）。**不是 cycle-counter+TDC 组合，而是纯 TDC**（单周期延迟、无 CDC，`ddr1_dll_tdc.v:29-36`）；MTBF 分析是 pass-2 签核项（`ddr1_dll_tdc.v:48-52`）。

**(d) assign #2.8 monitor 时钟**：**已删除**——`ddr1_clock_top.v:194-271` 现为 MCK-grid 边沿序监控（注释 L196-198 明确"replaces the behavioral `assign #2.8` third sample and the negedge-CK second sample — neither is synthesizable on the posedge-only sg13g2 library"）：`det` = CK 下降沿检出（MCK 域 2-deep 移位），每 CK 周期在 det(+0 ns，须 CK90 低) 与 det+1 MCK 边(+6.67 ns，须 CK90 高) 两点采样，3 周期连续失败 → sticky `ck90_mon_err`（L254-271，180° 拒绝 margin ≥0.8 ns by construction，L219-225）。`docs/DDR1_PASS2_BLOCKERS.md:13-14` 确认 item 4 resolved。**行为级 `#2.8` 在 commit 后已不存在于 RTL。**

## Q5. 过程状态

**PROVEN（第一轮 P0 大部分已消）**：

- `git -C /grid/adpll_gen status --short`：**空（工作树干净）**。9 个 ddr1 文件全部已提交：`src/ddr1_clock_top.v`、`ddr1_ck90_dll.v`、`ddr1_dqs_delay.v`、`ddr1_dqs_delay_line_phys.v` 及各 TB 均在 HEAD `f3ca922` 内（`git log --oneline -8` 显示 ddr1 commit 流：`0b98fd4, cb71d2d→cbfedfd, db71d2d, e473d22, a6313b9, 376d144` 等，2026-11-28 当天密集提交）。
- `sim/tests.mk`：**仍无任何 ddr1 target**（grep `ddr1|dqs` 0 命中，542 行；`test_p0` 行 520 只含 PLL/DLL 旧 test）。回归靠 TB header 记录的 ad-hoc iverilog 命令（`ddr1_clock_top_tb.v:49-52` 等）+ `flow/run_ddr1_regression.sh`（`docs/DDR1_CLOCKING.md:26`）。**P0 可复现性项未闭环。**
- **ics55 冒充证据：CONFIRMED 且比第一轮描述更实锤**——`flow/sta/run_dll_gate.sh:4-10` 硬编码 `PDK=${ICS55_REAL_ROOT:-/grid/icsprout55-pdk}`、liberty `ics55_LLSC_H7CR_typ_tt_1p2_25_nldm.lib`，输出写 `sim/outputs/ihp-sg13g2/dll_gate_*`；`run_tdc_phys_gl.sh:5-15` 同样 ICS55。直接查产物：`sim/outputs/ihp-sg13g2/dll_gate_ff.iverilog.log` 首行就是 `/grid/icsprout55-pdk/libs.ref/ics55_LLSC_H7CR/verilog/ics55_LLSC_H7CR.v` 的编译告警，`.vvp` 内含 `INVX0P7H7R`（ics55 命名）；`dcdl_tap_step_*.log` 含 `INVX5H7R`。**结论：`sim/outputs/ihp-sg13g2/` 下 dll_gate/dcdl 三角证据 100% 是 ics55 build，不得作为 IHP130 证据；只有 `sim/outputs/ddr1/ihp130/`（由 `run_ddr1_dqs_corners.sh` 指向 PDK `build/pdk_root/ihp-sg13g2` 真实 liberty 生成）与 `de3_sta_*` 是 IHP130。** 注意 `sim/outputs/` 被 `.gitignore` 忽略（`git check-ignore` 命中），所以这些证据本地可复现（脚本在树内）但不随仓库分发。

**RISK**：`sim/outputs/ddr1/*.log`（2026-11-28 13:20 运行，87/84/37 等）是 gitignored 本地产物，仓库内无 make target 绑定 → 证据可再生但需跑 `flow/run_ddr1_regression.sh`。

## Q6. 集成面（ddr-phy `ddr1_top` ← adpll_gen 的端口/参数/语义 gap 清单）

**adpll_gen 侧交付接口（`src/ddr1_clock_top.v:101-131`，handoff §2 一致）**：
`MCK_IN`(300 MHz)、`PLL_LOCKED`、`RST`(async 高有效)、`EXT_CK/EXT_CK90/EXT_SYS_CLK`、`BYPASS`(reset-only commit)、`TRIM_SEL[1:0]` → 出 `CK_PHY/CK_PHY_N/CK90_PHY/SYS_CLK/PHY_LOCKED/ERR/DBG[15:0]`。参数：`MCK_DIV`（文档用）、`USE_DLL90`(必须 1)、`BYPASS_EN`、`LOCK_DBC_CY=8`、`CK90_MON_N=3`、`TRIM_STRAP_EN=0`、`TRIM_TT/SS/FF_PS=1018/1472/791`。

**DQS 线接口（`src/ddr1_dqs_delay.v:58-77`）**：`sys_clk, rst, update_idle`(in)、`dqs_in[LANES-1:0]`(in)、`dqs_capture`(out)、`tap_valid`(in)、`tap_value[LANES*TAP_BITS-1:0]`(in)、`tap_ready`(out)、`tap_error`(out)；参数 `LANES=1, TAP_BITS=7, FIRST_STAGE=0, STEP_CELLS=1, SETTLE_CYCLES=2, LINE_NTAPS=128, CELLS_PER_TAP=1, CELL_PS=63, LINE_IMPL`。

**ddr-phy 侧现状**：`rtl/ddr1_top.sv:11-18` 顶层只有 `sys_clk, ck, ck90, rst` + `dqs_tap_ready/valid/value`（`TAP_BITS=7`，L7）——**没有 `update_idle` 顶层端口**（需求 §3.1 要求的端口 ddr-phy 仍未加）；`update_idle` 实际在 `rtl/ddr1_ihp130_io.sv:203` 内部生成：`!read_capture_busy_int && !dqs_oe_int && !dq_oe_int`。

**Gap / 不匹配清单（逐项）**：

| # | 项 | 状态 | 证据 |
|---|---|---|---|
| G1 | 参数默认值不一致 | ddr-phy `ddr_dqs_delay_adpll.sv:30-37` 默认 `TAP_BITS=4, CELL_PS=35, LINE_IMPL=1`；io 层覆盖为 `TAP_BITS=7, CELLS_PER_TAP=2, CELL_PS=35`（`ddr1_ihp130_io.sv:197-207`）。adpll_gen 侧 `DDR1_DQS_DELAY` 默认 `TAP_BITS=7, CELLS_PER_TAP=1, CELL_PS=63, LINE_IMPL=0`（`ddr1_dqs_delay.v:58-68`）。**ddr-phy 的 `CELLS_PER_TAP=2 + CELL_PS=35`（≈70 ps/码 ics55 旧尺寸）与 adpll_gen 实测 IHP130 尺寸（1 cell/tap、TT 65 ps）不符**：按 IHP130 数据 2 cell/tap 在 SS 打穿 200 ps 步进限（`ddr1_dqs_delay_line_phys.v:16-18` 自认 FAIL 改 1 cell）。ddr-phy 需改用 `CELLS_PER_TAP=1, CELL_PS=63/96/44`。 | `ddr1_ihp130_io.sv:199` |
| G2 | `DDR1_DQS_DELAY_LINE_PHYS` 双份拷贝 | ddr-phy `rtl/ddr1_dqs_delay_line_phys.v:1-4` 自称 "Copy of /grid/adpll_gen/src/... keep in sync"，且默认参数不同（`CELLS_PER_TAP=2, CELL_PS=35` vs 上游 `1, 63`，`ddr-phy:19-24` vs adpll_gen `86-89`）。同步靠人工，漂移中（L194 注释还写 "128 × 2 fine cells"）。 | 两文件对比 |
| G3 | TAP_ERROR 语义重定义 | 规格（需求 §3.1 L63）="码值越界/线失效"；adpll_gen RTL 改为 = "非 idle 更新违规 sticky"（`ddr1_dqs_delay.v:41-46` 注释自辩：TAP_VALUE 恰宽 TAP_BITS 不可能越界；L156-158 违规置位，L155 成功应用清除）。ddr-phy 的 `ddr1_ihp130_io.sv:206` 把 `tap_error` 悬空（`tap_error` 内部 wire，L80 未引出）——语义重定义**尚未写入任何接口文档**（第一轮 §1#6 偏差①仍 open）。 | `ddr1_ihp130_io.sv:80,206` |
| G4 | SETTLE_CYCLES≤4 上限无强制 | 两侧 RTL 均只查 `SETTLE_CYCLES≥1`（`ddr1_dqs_delay.v:82-85`；`ddr_dqs_delay_adpll.sv:53-56`）；当前取值 2（`ddr1_ihp130_io.sv:199`）。需求 §3.2 L72 的 ≤4 上限仍未在 RTL 强制（第一轮 §1#6 偏差②仍 open）。 | 两文件 |
| G5 | 时钟链集成完全未做 | `ddr1_top`/`ddr1_ihp130_io` 的 `ck/ck90/sys_clk` 是外部输入（`ddr1_top.sv:11`）；adpll_gen 的 `DDR1_CLOCK_TOP` 输出（CK_PHY/CK_PHY_N/CK90_PHY/SYS_CLK/PHY_LOCKED/ERR/MCK_IN/PLL_LOCKED/RST/EXT_*/BYPASS/TRIM_SEL）与 ddr-phy 顶层**零连线**。Phase A（BYPASS=1 + EXT_* 板级时钟）或 Phase B（ADPLL `LOCKED`→`PLL_LOCKED`、DCO/3→`MCK_IN`）均未在 ddr-phy 建模。`PHY_LOCKED` 也未被任何 ddr-phy 逻辑消费（ddr1_top 的 `phy_ready` 只依赖 init/train，L92-93）。 | `ddr1_top.sv:11,92-93` |
| G6 | SYS_CLK 与 DQS 线 sys 域频率 | 需求 §1 要 50 MHz SYS_CLK；但 DQS 线 `sys_clk` 是训练/系统域——ddr-phy 目前把 50 MHz SYS 当 `sys_clk` 用还是另有 sys 域时钟未定义（`ddr1_top.sv:11` 的 `sys_clk` 无频率参数约束）。handoff §6.3 建议 "SYS_CLK may be used as the DQS-line sys clock"。语义 gap，需接口表（需求 §4.4，第一轮 §1#9 仍 open）。 | handoff L115-116 |
| G7 | TRIM_SEL corner 选择来源 | adpll_gen 加了 2-bit strap（commit `376d144`），但**没有任何上游告诉 strap 该选哪个角**（test/init 烧写或 sensor 自选，handoff §7 L137-138 列为 action）；ddr-phy 侧无对应寄存器/strap 通路。 | `ddr1_clock_top.v:112-117` |
| G8 | ddr_dqs_train TAP_BITS 默认 4 | `rtl/ddr_dqs_train.sv:6` 默认 `TAP_BITS=4`，ddr1_top 传 `TAP_BITS=7`（`ddr1_top.sv:201`）所以实际 7——但默认值与需求 §3.3 L80 "从 4 扩到 5/参数化" 的表述一致，风险低；扫码空间 `TAP_BITS+1` 位（L41）对 7-bit 线可扫全 128 码，与 SS 12.65 ns alias 封顶（§Q3 MISSING）未联动——**高码训练会搜到 alias 区**（`ddr1_dqs_delay_line_phys.v:27-30` 预警，consumer 未封顶）。 | `ddr_dqs_train.sv:41` |

**PROVEN 语义兼容**：握手 FSM 两侧逐行同构（adpll_gen `ddr1_dqs_delay.v:125-160` vs ddr-phy `ddr_dqs_delay_adpll.sv:89-116`，含 ack 窗口内 idle 撤回不重编程、settle gate 强制低、TAP_ERROR 违规置位/成功清除）；`update_idle` 生成逻辑（`ddr1_ihp130_io.sv:203`）满足 adpll_gen "无突发无在途边沿才允许" 契约。



---
**G 项状态更新（2026-11-30，`8ab700a`/`5ccbf7a`）：G1/G2/G4/G8 已在 ddr-phy 侧关闭
（CELLS_PER_TAP=1/CELL_PS=63、删除双份拷贝直接编译上游源、SETTLE≤4 检查、
MAX_TAP=51 alias 封顶），G3 语义已写入 RTL header 文档化。**G5 已关闭**：
`rtl/ddr1_clocked_top.sv` 集成上游 DDR1_CLOCK_TOP，Phase A 全矩阵验证
（tt/ss × CK 10/11/12 ns × tDQSCK ±750 ps 共 18 bypass 点 + 2 phaseB smoke 全 PASS，
证据见 `docs/DDR1_CLOCK_INTEGRATION.md`）；**G6 已关闭**：50 MHz SYS_CLK 即 DQS 线
sys 域时钟，loop 全矩阵为证。G7 仍 open（trim_sel 已暴露为 chip 端口但 strap 来源
未定）；Phase B 生产签核阻塞于上游 PLL 控制架构修复
（见 `ADPLL_DDR1_FCW3_CLOSURE_20261130.md` 持久性判决）——**Phase A 第一版测试片
的时钟链路径已完整可用**。**

---

# 推荐 pass-2 行动（按 风险/努力 排序）

1. **P0-过程（极低 effort，高收益）**：把 `flow/run_ddr1_regression.sh` 固化为 make target（`sim/tests.mk` 加 `test_ddr1_clock_top / test_ddr1_ck90_dll_tdc / test_ddr1_dqs_delay` 及 STA 版），并把 `sim/outputs/ddr1/ihp130` 的 CSV 结果入库（或生成脚本产物清单）。当前 9 文件已提交但**证据不可追溯再生**。
2. **P0-证据卫生（低 effort）**：重命名/搬迁 `sim/outputs/ihp-sg13g2/dll_gate_*`、`dcdl_*`、`tdc_phys_gl_*` 到 `sim/outputs/ics55-dl/`（或在脚本层把 `run_dll_gate.sh`/`run_tdc_phys_gl.sh` 的 `OUT` 默认改到 ics55 目录）。本轮已实锤这些是 ics55 build（`.vvp` 含 `INVX0P7H7R`），不改目录会持续误导签核阅读。
3. **P1-上游 PLL_LOCKED（中 effort，关键路径）**：宏侧跑 gate-level+SDF 或 SPICE 闭合环路，证明 `LOCKED`（PHASE_LOCK+FREQ_OK 全链）在 200 µs 内断言；量化相位 dither（行为模型 railed，LOCK_TRANSIENT.md 自认不可测）。这是需求 §2 锁定预算的真实瓶颈（§Q1 RISK），也是 ddr-phy 集成 Phase B 的前置。
4. **P1-量化 D_and/D_set 并进 TRIM 表（中 effort）**：从 `sg13g2_stdcell` 三角 .lib 提取 `sg13g2_and2_1`（EN 门）与 regen buf_4/dfrbp 的 tpd，更新 `TRIM_TT/SS/FF_PS`（handoff §7 已给出 D_set=424/273/197 与 TRIM 1472/1018/791，但 `4·D_and` 项的 `D_and` 无 liberty 数值）；同时定 TRIM_SEL 的 corner 选择机制（§Q6-G7）。
5. **P1-ddr-phy 侧对齐（中 effort）**：`ddr1_ihp130_io.sv` 的延迟线改 `CELLS_PER_TAP=1, CELL_PS` 角选（TT 63/SS 96/FF 44），删除双份 `ddr1_dqs_delay_line_phys.v` 改为 include/adpll_gen 源；补 `update_idle` 顶层端口（需求 §3.3 L80 未做）；把 TAP_ERROR 重定义与 SETTLE≤4 写进接口文档并在 RTL 加 `$error` 上限检查（§Q6-G3/G4）。
6. **P2-布局与宏电源（高 effort）**：`dll8_line4` power respin v2 后重跑 LibreLane（不 skip PDN）作验收（`REPORT_integration.md` 已列明）；5 段 ck90 链 common-centroid/interdigitate + post-route PEX 单调性复验（DQS 线 + dll8 段共用此 PnR 证据路径）。
7. **P2-TDC MTBF 与 post-route**：`ddr1_dll_tdc.v:48-52` 的 capture-flop 亚稳态 MTBF 签核；DQS 线 post-route 单调性 + SS alias 区训练封顶（§Q3/G8）。

**不推荐做的**：评估 dll8 直接做 DQS 0-5 ns 线（§Q2-a）——span/线性度/PnR 证据缺口过大，而 `FINE_DELAY_CELL` 串联线已有三角单调 STA + 可复现脚本，继续走现路线风险更低。
