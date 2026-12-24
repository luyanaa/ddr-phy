# IHP130 DDR1 DQS 接收延迟线宏化——第一期 scoping（仅电路级可行性，不做版图）

日期：2026-12-24  
分支：`ddr1-ihp130`  
范围：需求提取 + `FINE_DELAY_CELL` 候选拓扑的 ngspice 原理图级瞬态扫描 +
128-tap 物理实现/面积预估 + 风险与替代方案。**不做版图、不做 PEX/SDF/GLS、
不做 signoff 声明**。上游 `/home/yanlu/adpll_gen` 全程只读，零写入。

原始 SPICE deck、log、汇总与校验和：
`results/ihp130/dqs-line-scoping-20261224/`（`SHA256SUMS`，130 个文件）。

## 0. 结论摘要

| 项 | 结论 | 证据 |
|---|---|---|
| 电气契约 | 1.2 V core 域、0–5 ns、≥32 码（本设计 7-bit/128 码）、单调、步进 ≤200 ps、静态低进静态低出、更新仅 `UPDATE_IDLE=1` 且更新期间 `DQS_CAPTURE` 强制低 | 需求 §3（`docs/ADPLL_DDR1_REQUIREMENTS.md:49-74`）、`rtl/ddr1_ihp130_io.sv:198-207`、`rtl/ddr_dqs_delay_adpll.sv:93-128` |
| 上游 FINE_DELAY_CELL 实际构成 | 并非“PDK 缺失的定制器件”，而是上游 `pll_cells_ihp-sg13g2.v` 把 `FINE_DELAY_CELL` 映射为 `2×sg13g2_inv_4 + 1×sg13g2_nand3_1` 静态负载；Yosys/OpenSTA 能直接展开 | `adpll_gen/src/fine_delay.v:5-31`、`.../pll_cells_ihp-sg13g2.v:9-58,145-163` |
| 单元拓扑首选 | **SPICE 原理图级：2×`sg13g2_inv_1` 串联** 命中 63 ps/tap 目标；全 128-tap 链 TT/SS/FF 步进 62.8/99.3/41.4 ps（rise），单调、0 负步进；FF 范围 5.26/5.16 ns 刚过 5 ns | `decks/chain128/2inv1_*`、`summary.json` |
| 上游 Liberty 对照 | 上游 OpenSTA 对 `2×inv_4+nand3_1` 给 65/100/45 ps（TT/SS/FF）；SPICE 对同一拓扑仅 47.8/74.3/32.3 ps，FF 全链范围 4.10 ns <5 ns。**存在 25–30% 的模型相关性缺口，未解决前不能只用任一模型下签核结论** | 上游 `ddr1_dqs_taps_{TT,SS,FF}.csv`、`docs/DDR1_CLOCKING.md:52-61`；本归档 `decks/chain128/stock_*` |
| 功耗（2×inv1，128 链 + 2 fF tap 负载，100 MHz） | TT 0.263 mW / SS 0.207 mW / FF 0.331 mW（静态泄漏仅 16/78/30 nW） | `power_results.json`、`decks/power/` |
| 面积预估 | 单元 10.9 µm²（2×inv1）或 30.8 µm²（stock 2×inv4+nand）；128 链 1.39k/3.95k µm²；加 128:1 mux 约 3.2–4.8k/5.8–7.5k µm² 整宏；单个全功能 DQ pad 宏 29,469 µm²，延迟线宏约其 11–25% | LEF `sg13g2_stdcell.lef`、`reports/ddr1/ihp130-padring-plan-20261224.md:77,79` |
| 最大风险 | ① SPICE/Liberty 绝对延迟分歧（FF 5 ns 余量）；② 固定 `MAX_TAP=51` 在 FF 只到 ~2.1–2.3 ns，低于 2.5 ns 中心/3.25 ns 需求；③ SS 全范围 12.3–12.6 ns > 一个 10 ns DQS 周期，高码混叠；④ 首 tap DNL 受输入驱动影响 | 本报告 §4 |

## 1. 需求提取（电气契约）

### 1.1 电平域与接口

| 契约项 | 取值 | 依据 |
|---|---|---|
| 电源域 | **1.2 V core**（TT 1.20 V / SS 1.08 V / FF 1.32 V），不是 2.5 V VDDIO | `docs/ADPLL_DDR1_REQUIREMENTS.md:57` 明确 `DQS_IN` 是“来自 IHP130 DQ/DQS pad 的 1.2 V core 接收器输出”；pad 源网表 RX 末端 `XRXB0/XRXB1` 由 `VDD/VSS` 供电（`sch/pads/ihp130/sstl2_dq.spice:62-65`）；输出 `dqs_capture` 直接作为 `ddr_read_capture` 的上升/下降沿捕获时钟（`rtl/ddr_read_capture.sv:54,84`），位于 core 数字 harden 内 |
| 接口 | `dqs_in -> CLK_IN`；`TAP[127:0]` 链；`dqs_capture`；`tap_valid/tap_value[6:0]/tap_ready/tap_error`；`sys_clk/rst/update_idle` | `adpll_gen/src/ddr1_dqs_delay.v:58-77`、`rtl/ddr_dqs_delay_adpll.sv:35-55`、`ddr1_ihp130_io.sv:198-207` |
| 输入形态 | `DQS_IN` 静态低必须是确定低；总线高阻/接收器抖动不得产生假边沿；`DQS_IN` 静态低 ⇒ 所有 `TAP[g]` 静态低 | 需求 `:74`；上游 wrapper 注释 `ddr1_dqs_delay.v:37-39`；`ddr1_dqs_delay.v:94-105` 的同步复位初值 |
| 链极性 | 均匀**同相**链（无 bypass、无 coarse mux、无分段选择），TAP[g] = 经过 g 个元素，code 0 = `TAP[0]` = 输入（0 延迟） | 上游 `ddr1_dqs_delay_line_phys.v:41-50,59-61,119-132`；`ddr1_dqs_delay.v:107-117` |
| 输出负载 | 每个 tap 驱动 128:1 mux 的一个输入；上游 STA 用 2 fF/tap（`set_load 0.002`，Liberty 单位 pF）近似 | `adpll_gen/flow/sta/ddr1_dqs_taps.sta.tcl` 的 `set_load 0.002 [get_ports {TAP[*]}]` |

### 1.2 延迟范围、步进、单调性与 DNL/INL

- **范围**：0–5 ns。需求 `docs/ADPLL_DDR1_REQUIREMENTS.md:69` 给出中心工作点
  2.5 ns，覆盖 `tDQSCK=±0.75 ns`、DQS/DQ pad 失配和板级 skew。
- **码数/步进**：`≥32` 码；平均步进 ≤200 ps，目标 ≤170 ps；全范围单调，不允许
  负步进；分段边界步进 ≤1.5× 标称（需求 `:70`）。当前 IO 实例参数为 `TAP_BITS=7`（128 码）、`CELLS_PER_TAP=1`、
  `LINE_NTAPS=128`、行为 `CELL_PS=DQS_LINE_CELL_PS=63`
  （`rtl/ddr1_ihp130_io.sv:12,20,198-201`）；wrapper 自身默认
  `TAP_BITS=4/CELL_PS=35` 仅用于旧单测，实例处已覆盖（`rtl/ddr_dqs_delay_adpll.sv:37-46`）。
- **上游实测表**（Liberty/OpenSTA，非 SPICE）：TT 65 ps/8.22 ns，SS 100 ps/12.65 ns，
  FF 45 ps/5.69 ns，5 ns 分别在 code 78/51/112 到达；max/nominal=1.12
  （`docs/DDR1_CLOCKING.md:52-61`、`adpll_gen/src/ddr1_dqs_delay_line_phys.v:13-30`）。
- **单调性**：由结构保证——单条同相串联链，不存在可绕过链段的 mux；每个
  exposed tap 是链上节点（`ddr1_dqs_delay_line_phys.v:41-50`）。需求 `:71`
  特别要求不能只凭 Liberty 证明 fine 步进（历史 IHP fine bank 有 15 个非单调
  step 记录），必须给出真实单元/后仿单调性证据。本次 SPICE 全链给出 0 个
  非正步进（见 §2.3）。
- **DNL/INL 预算（从读捕获窗口反推）**：
  - DDR1-200：CK=10 ns，**UI=5 ns**，DQS 周期 10 ns；BL4 读突发由
    `ddr_read_capture` 计满 **2 个上升沿 + 2 个下降沿**（`ddr_read_capture.sv:2-5,
    54-101`），4 个边沿跨约 15 ns。
  - `ddr_read_capture` 的捕获边沿就是 `dqs_capture`；延迟线步进/相位误差直接
    成为采样孔径误差。DQS 占空/边沿抖动经延迟链传递；hardening SDC 的
    `t_uncertainty` 为 setup 0.268 ns / hold 0.118 ns（
    `reports/ddr1/ihp130-ddr1top-harden-v2-20261224.md:101-103`）。
  - 训练算法 `ddr_dqs_train` 对每个 tap 做 `SAMPLES_PER_TAP=2` 次真实 READ，
    保留最长连续通过窗口，取 `end-floor(len/2)` 中点，`MIN_WINDOW=2`，最后
    用一次 READ 验证（`rtl/ddr_dqs_train.sv:35-43`，`ddr1_top.sv:200-208`）。
    因此：
    - **单调/DNL**：步进必须恒正，否则通过窗口被切断；每步不能大到跳过整个
      眼窗（步进 ≤200 ps 远小于 ~1–2 ns 读窗口，且训练要 ≥2 个连续通过码）；
      边界/单步偏差需满足需求 ≤1.5× 标称。作为工作预算：**|step−nominal|/nominal
      ≤0.5，max/nominal ≤1.5，且无负步进**。
    - **INL**：训练的“通过窗口中心”是按实际延迟实测选出的，因此绝对 INL 主要
      体现为码→延迟映射偏移，可由训练/PVT 码表吸收；但若单元失配造成相邻
      tap 的非系统性弯曲，可能使窗口不连续。故要求每个 tap 负载/走线匹配、
      后仿检查逐 tap 单调。当前 SPICE 全链 max/nominal ≈1.00–1.02，首 tap
      因理想输入源为 0.84–0.91（见 §2.3/§4）。
  - 读捕获行为级闭环已在 TT/SS 各 9 点、每点扫 read offset 0/±750 ps 通过
    （`reports/ddr1/ihp130-read-capture-dqs-line-20261128.md:16-20,91-103`），
    说明在行为延迟模型下 63 ps 级步进与 2.5 ns 中心扫描有足够窗口；但该证据
    不是物理线/SDF 签核（同报告 `:22-24,113-116`）。

### 1.3 更新机制与毛刺要求

- `update_idle = !read_capture_busy && !dqs_oe && !dq_oe`
  （`rtl/ddr1_ihp130_io.sv:204`）；`read_capture_busy = |slot_busy ||
  capture_frame || return_due || read_pipe[1]`（`rtl/ddr1_phy.sv:154-156`），
  即仅无读突发、无在途 DQS 边沿、且不在驱动 DQ/DQS 时允许改码。
- 请求在第一个 `sys_clk`（50 MHz，CK/2）空闲沿应用；`SETTLE_CYCLES=2`（≤4
  上限，`ddr_dqs_delay_adpll.sv:64-66`）；`tap_ready` 仅在 `!rst &&
  update_idle && pending && settle_left==0` 成立时拉高；`update_idle` 掉下时
  请求保持且**不重编程**；复位选 code 0；`tap_valid` 在 busy 期间到来置
  sticky `tap_error`（`ddr_dqs_delay_adpll.sv:93-128`、上游 `ddr1_dqs_delay.v:14-21`）。
- **毛刺门控**：`dqs_capture = settled_q ? mux_out : 1'b0`；应用新码的沿
  `settled_q<=0`，在 `tap_ready` 首次有效沿恢复（`ddr_dqs_delay_adpll.sv:94,
  106-125`）。更新期间强制低，不能截断真实脉冲（合法更新只在无突发/静态低
  时）；物理实现仍需 mux select 在门恢复前稳定、无 hazard。
- **建立时间量级**：2 个 sys 周期 = 40 ns（50 MHz sys_clk）；SPICE 全链最慢
  SS 12.3–12.6 ns，余量 >27 ns；若将来降低 `SETTLE_CYCLES` 或 PEX 显著拉长，
  需重算。`SETTLE_CYCLES` 上限 4 的检查在 wrapper 中。

### 1.4 PVT 码值 / trim 上下文

- 上游 CK90 的 D_set 实测为 **424/273/197 ps（SS/TT/FF）**，对应
  `TRIM_MASTER_PS` SS/TT/FF = 1472/1018/791，`TRIM_SEL[1:0]` 0=TT/1=SS/2=FF；
  trim 必须按 corner 选择（`adpll_gen/docs/DDR1_CLOCKING.md:124-131`）。这是
  时钟 DLL 的 trim，不是 DQS 线本身；但说明同一芯片上 **corner strap（G7）**
  仍是开放项。
- DQS 线 PVT 码表当前只在行为级用固定值：`sim/ddr1_ihp130.sh:28-34` TT
  code=10/63 ps、SS code=6/96 ps；FF 未跑回归；`ddr1_top` 默认
  `DQS_TAP_CODE=9`（`rtl/ddr1_top.sv:8`）。上游文档明确 FF 码值只有线延迟
  估算、无 FF pad 回归（`reports/ddr1/ihp130-read-capture-dqs-line-20261128.md:81`）。
- 结论：延迟线本身是**无状态、同相串联链**，PVT 变化由 code 搜索/训练或
  corner 码表吸收；不要求片上模拟偏置/反馈。但 `MAX_TAP` 与码表必须按
  corner/实测线延迟更新（见 §4）。

## 2. FINE_DELAY_CELL 电路设计空间

### 2.1 方法与边界

- 工具：`~/.local/ngspice-44.2/bin/ngspice`（44.2，OSDI PSP103.6）。
- PDK：
  `~/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13g2`；
  模型 `libs.tech/ngspice/models/cornerMOSlv.lib` 的 `mos_tt/mos_ss/mos_ff`，
  单元网表 `libs.ref/sg13g2_stdcell/spice/sg13g2_stdcell.spice`。
- 三个 corner：TT = 1.20 V/25 °C；SS = 1.08 V/125 °C；FF = 1.32 V/−40 °C，
  与上游 Liberty corner 同一组（`adpll_gen/flow/sta/run_ddr1_dqs_corners.sh`）。
- 激励：0→VDD 输入阶跃，50 ps 线性边沿（TT/SS/FF 用各自 VDD 的 50% 阈值）。
- 负载：每个 exposed node 接 **2 fF**（对应 128:1 tap mux 一个输入；与上游
  STA `set_load 0.002` 等效）。中间单元延迟在 **4 单元链**中取
  `t(中间输出)−t(前一输出)` 的 rise/fall，使被测单元同时看到真实前级输出
  阻抗与下级输入电容；全链则对 128 个单元逐 tap 测量。
- 仅原理图级：理想电源、无走线 RC/PEX、无器件失配/Monte-Carlo、无 jitter、
  无封装/板级；线性电容替代 MOM/MOSCAP 用于 shunt-C 拓扑（Moscap 未跨 PVT）。

### 2.2 候选拓扑与单元级 SPICE 结果

归档目录：`results/ihp130/dqs-line-scoping-20261224/decks/topology/`；
解析结果见 `summary.json`/`summary.csv`。4 单元链中间单元 rise/fall 延迟：

| 拓扑（单元内） | TT rise/fall (ps) | SS rise/fall (ps) | FF rise/fall (ps) | 面积/单元 (µm²) | 评价 |
|---|---:|---:|---:|---:|---|
| `stock`：2×`inv_4` + `nand3_1` 静态负载（上游 FINE_DELAY_CELL 映射；MUX=1 时 `inv_b` 为静态，SPICE 直接把其输出 MUXB 接 0） | 47.5 / 47.7 | 74.1 / 74.3 | 31.8 / 32.0 | 30.84 | 对照基线；SPICE FF 全链不达 5 ns（§2.3） |
| `2inv4`：2×`inv_4` | 45.2 / 44.8 | 70.4 / 69.9 | 30.3 / 30.1 | 21.77 | 无 nand 负载，略快 |
| `2inv2`：2×`inv_2` | 50.2 / 49.3 | 78.5 / 77.4 | 33.4 / 33.0 | 14.51 | 中间尺寸 |
| `2inv1`：2×`inv_1` | **62.7 / 60.9** | **99.3 / 97.1** | **41.1 / 40.3** | **10.89** | SPICE 命中 63 ps 目标；最小面积 |
| `inv1_inv2` | 56.7 / 61.0 | — | — | 12.70 | 上升/下降不对称较大 |
| `inv2_inv4` | 49.3 / 53.5 | — | — | 18.14 | 偏快 |
| `inv2_inv1` | 64.7 / 58.3 | — | — | 12.70 | 上升/下降不对称 |
| shunt-C：2×`inv_2` + 4 fF 线性 C | 58.5 / 59.4 | 92.4 / 93.5 | 38.9 / 39.3 | ~15.3 (+cap) | 可调延迟；需 MOM/MOSCAP |
| shunt-C：2×`inv_2` + 8 fF 线性 C | 66.4 / 69.1 | 105.6 / 108.9 | 44.0 / 45.3 | ~16 (+cap) | FF 范围余量更大；单元偏慢 |
| shunt-C：2×`inv_1` + 2 fF 线性 C | 71.2 / 71.2 | 113.5 / 113.5 | 46.7 / 46.7 | ~10.9 (+cap) | 比 2inv1 慢 ~12%，面积小 |
| TG：always-on NMOS/PMOS (4u/8u) + C=5 fF + 2×`inv_1` | 172.7 / 154.5 | 273.8 / 252.9 | 110.7 / 102.3 | ~14 (+cap) | 太慢；TG 输入扩散电容加载前级；加宽 TG 更慢（雪上加霜） |
| TG + C=10 fF + 2×`inv_1` | 193.3 / 171.4 | — | — | ~14 (+cap) | 同上 |
| 电流 starving：2×CSINV(w=2u/4u)，VBP/VBN=0.45/0.62 V | 174.1 / 182.0 | 272.1 / 264.3 | 120.9 / 129.3 | ~? 每级多 2 管 | 太慢 |
| 同一 CS 结构 bias 扫描 TT：0.30/0.74 → 0.20/0.80 → 0.10/0.86 → 0.05/0.90 V | 101.3→88.0→80.7→77.8 rise | — | — | — | 即使强偏置仍 >77 ps；需要两条全局偏置网络且偏置不跟踪阈值，面积/功耗无优势 |
| 电流 starving：2×CSINV1(小尺寸) bias 0.45/0.62 | 239.9 / 269.1 | — | — | — | 更慢 |

说明：
- **Varactor**：sg13g2 标准单元库没有 LV varactor 单元；PDK 中只有
  `sg13_hv_svaricap`（厚氧 HV/3.3 V 域，`cornerMOShv.lib`），不适合 1.2 V
  core 直接做信号路径；LV `sg13_moscap_n` 是电压相关 MOSCAP
  （`cornerMOSCAP.lib` 仅有 `moscap_tt` 一个工艺角 section），可用于 shunt-C
  但会引入非线性且当前不能跨 PVT 表征。故 varactor 只保留为可选的全局
  trim 概念，不选为固定 63 ps tap 单元。
- **TG 的输入电容陷阱**：pass gate 的源/漏扩散直接挂在单元输入节点上，作为
  前一级的负载很大；4 单元链延迟把这一负载计入，因此 TG 拓扑 TT ~155–193 ps，
  且 5 fF→10 fF 增加 ~20 ps，不足以在 128-tap 下同时保持 63 ps 与 ≤200 ps SS。
  若在 TG 前加缓冲，又增加一级反相器延迟/面积。
- **电流 starving**：即使理想偏置源、强偏置（VBP=0.05/VBN=0.9 V），两串
  CS 反相器仍约 77–78 ps（且比普通反相器多串联器件）；要压到 63 ps 需进一步
  加宽器件（面积/动态功耗上升）或提高偏置（失去低功耗意义），还需跨阵列的
  两条偏置线，阈值漂移直接进延迟；不优于纯数字 2×inv1。

### 2.3 128-tap 全链 SPICE 结果

归档：`decks/chain128/`。条件：128 个同拓扑单元串联，节点 n0..n127 为
exposed taps（TAP[g]=n_g；n0=输入），节点 n1..n127 各接 2 fF；4 ps 最大
时间步（`tmin=12n`；2inv1 SS 用 `17n`）；50% 阈值测量。节点 n127 为 TAP[127]
（经过 127 个单元）；报告 `range` 为 n127−n0。

| 单元 | corner | 边沿 | range (ps) | step min/avg/max (ps) | 负步进数 | 达到 5 ns 的 tap |
|---|---|---:|---:|---:|---:|---:|
| stock 2×inv4+nand | TT | rise | 6071.1 | 47.6 / **47.8** / 47.8 | 0 | 106 |
| stock | SS | rise | 9434.4 | 67.3 / **74.3** / 74.4 | 0 | 69 |
| stock | FF | rise | **4097.8** | 32.0 / **32.3** / 35.7 | 0 | **None (<5 ns)** |
| **2×inv1** | TT | rise | 7979.7 | 57.3 / **62.8** / 62.9 | 0 | 81 |
| **2×inv1** | TT | fall | 7764.1 | 59.8 / **61.1** / 61.2 | 0 | 83 |
| **2×inv1** | SS | rise | 12613.0 | 83.5 / **99.3** / 99.5 | 0 | 52 |
| **2×inv1** | SS | fall | 12347.4 | 87.6 / **97.2** / 97.3 | 0 | 53 |
| **2×inv1** | FF | rise | **5255.0** | 41.2 / **41.4** / 41.9 | 0 | 122 |
| **2×inv1** | FF | fall | **5155.9** | 40.5 / **40.6** / 43.1 | 0 | 125 |

结论（SPICE 口径）：
1. `2×inv1` 在全部 TT/SS/FF、rise/fall 下**严格单调**（0 非正步进），
   max/nominal ≈1.00–1.02；步进 SS 最大 99.5 ps（<200 ps，余量 2×），
   FF 范围 5.16–5.26 ns（≥5 ns，余量约 3–5%），TT 范围 7.76–7.98 ns。
2. 首 tap 步进明显低于稳态步进：TT 57.3 vs 62.8（−9%），SS 83.5 vs 99.3
   （−16%）。原因是理想电压源直接驱动第一级，而后续节点由同尺寸单元驱动；
   真实线由 pad RX 输出驱动的首级负载/斜率可能不同。**物理实现必须用与单元
   匹配的输入缓冲/负载，并把首 tap 的 DNL 纳入后仿检查**；该首步仍为正且
   在 1.5× nominal 内。
3. SS 全范围 12.3–12.6 ns > 10 ns DQS 周期；高码位（>~code 52）延迟可超过
   一个 DQS 周期，产生混叠窗口，必须由训练/码表 cap 到 5 ns 内（当前
   `MAX_TAP=51` 正是针对 SS ~100 ps/码的 5 ns 截点，`rtl/ddr1_top.sv:203-208`）。
4. `stock` 拓扑在 SPICE 下 FF 仅 4.10 ns，**不满足 5 ns 范围**；这是与上游
   Liberty 结论的关键差异（§2.4）。

### 2.4 与上游 Liberty/OpenSTA 数值的对比与相关性缺口

| 单元拓扑 | SPICE TT/SS/FF (ps) | 上游 Liberty/OpenSTA TT/SS/FF (ps) | 差异 |
|---|---:|---:|---:|
| `2×inv4 + nand3_1`（上游 FINE_DELAY_CELL） | 47.8 / 74.3 / 32.3（rise） | 65 / 100 / 45（`docs/DDR1_CLOCKING.md:58-60`；`ddr1_dqs_delay_line_phys.v:15-24`） | **SPICE 快 ~26–30%** |
| `2×inv1`（本报告候选） | 62.8 / 99.3 / 41.4（rise） | 未在上游表中直接给出（上游只为 inv4 组合跑过） | 若按 ~1.35 同比例外推 ≈85/134/55 ps；需 SDF/后仿确认 |

- 归档的上游 CSV（`upstream_crosscheck/ddr1_dqs_taps_{TT,SS,FF}.csv`）记录
  `2×inv4+nand3_1` 在 Liberty 下的 step：TT 60–70 ps、SS 100 ps、FF 40–50 ps；
  SPICE 同拓扑为 47.8/74.3/32.3 ps。两者对 corner 比例（SS/FF ~2.3）一致，
  但绝对延迟差 ~25–30%。
- 不能仅凭此 scoping 判断哪一个是真实硅值；可能来源包括 Liberty NLDM 表
  与 OSDI PSP103 瞬态模型差异、输入斜率/负载建模、单元边缘/扩散电容假设等。
  **在任何布局/签核前必须用带 SDF 的 gate-level 仿真或 post-route STA 对同一
  单元做对齐**；在此之前，design 必须在两种模型下都留有可调余量。
- 上游 STA 结论 `FF 5.69 ns @ code127` 依赖 45 ps/step；SPICE 只有 4.10 ns；
  本报告把这一项列为最高优先级风险（§4）。

### 2.5 功耗量级

对首选的 `2×inv1` 128-tap 链 + 每 tap 2 fF 负载，100 MHz、50% 占空比周期
输入（32 ns 瞬态，20 ps 步长，12–32 ns 平均；`decks/power/`）：

| corner | VDD | 平均总电流 (µA) | 总功耗 (mW) | 静态泄漏电流 (nA) | 静态功耗 (nW) |
|---|---:|---:|---:|---:|---:|
| TT | 1.20 V | 218.75 | 0.2625 | 13.13 | 15.75 |
| SS | 1.08 V | 191.40 | 0.2067 | 72.37 | 78.16 |
| FF | 1.32 V | 250.68 | 0.3309 | 22.63 | 29.88 |

- 总功耗包含 127×2 fF 模拟 mux 输入负载的充放电，不含 mux 输出到
  `read_capture` 时钟脚的负载、pad RX 及摆幅驱动。整条延迟线是 sub-mW 量级，
  相对 `ddr1_top` harden 的 6.42 mW（`ihp130-ddr1top-harden-v2-20261224.md:24`）
  很小。
- 静态功耗为 nW 量级；动态占主导。

### 2.6 选型结论

- **首选（原理图级）**：`2×sg13g2_inv_1`（2 级反相器串联）作为
  `FINE_DELAY_CELL` 的**定制/组合等价单元**。理由：SPICE 命中 63 ps/tap
  行为参数；三 corner 单调；SS 步进 99.3 ps <200 ps；FF 范围 5.16–5.26 ns
  ≥5 ns；面积 10.89 µm² 为候选最小；无模拟偏置、无双电源轨、无 varactor/
  非线性电容。
- **备选**：如果后仿/相关性显示 2×inv1 偏慢（例如 Liberty 外推 SS 接近
  200 ps）或需要额外 FF 范围余量，可用 `2×inv1 + 2 fF`（shunt C，TT 71 ps /
  SS 114 ps / FF 46.7 ps，面积仅小幅增加并保留数字单元结构），或调整两级
  驱动尺寸为 `inv1→inv2`/`inv2→inv1` 折中；若需要更小步进/更大余量，可改
  2×inv2、每 tap 2 单元（见 §4），但需重新评估 SS 200 ps 上限与混叠。
- **不推荐**：电流 starving（需偏置网络、>77 ps、PVT 敏感）、TG+电容（输入
  扩散电容大、延迟 150–190 ps 量级）、HV varactor（域不匹配/无 LV 标准单元）。

## 3. 物理实现预估（不做版图）

### 3.1 单元尺寸与面积

来自 `~/.ciel/.../ihp-sg13g2/libs.ref/sg13g2_stdcell/lef/sg13g2_stdcell.lef`：
`CoreSite` 高度 3.78 µm。

| 标准单元 | LEF 尺寸 (µm) | 面积 (µm²) |
|---|---:|---:|
| `sg13g2_inv_1` | 1.44 × 3.78 | 5.443 |
| `sg13g2_inv_2` | 1.92 × 3.78 | 7.258 |
| `sg13g2_inv_4` | 2.88 × 3.78 | 10.886 |
| `sg13g2_nand3_1` | 2.40 × 3.78 | 9.072 |
| `sg13g2_mux2_1` | 4.80 × 3.78 | 18.144 |
| `sg13g2_mux4_1` | 10.08 × 3.78 | 38.095 |

每 tap 逻辑面积：
- `2×inv_1`：2×5.443 = **10.886 µm²** → 128 单元 = **1,393.4 µm²**。
- 上游 `2×inv_4+nand3_1`：2×10.886 + 9.072 = **30.846 µm²** → 128 = **3,948.3 µm²**。
- `2×inv_2 + 8 fF` cap：2×7.258+cap；8 fF 若用 MOSCAP 按上游 DCO 记录
  ~12.7 fF/µm² 的栅面积密度，约 0.63 µm² 有效面积，加接触/间距约 1–3 µm²；
  128 单元约 1.9–2.1k µm²。

### 3.2 128-tap 阵列布局策略

- **阵列划分**：建议 16 列 × 8 行（或 8×16），单元宽约 2.88 µm（2×inv1
  邻接）→ 行宽 ~46.1 µm、8 行高 ~30.2 µm，阵列裸面积 ~1.4k µm²（与单元
  面积一致，说明 abutment 紧凑）。若用 stock 单元，16 列宽 ~130 µm、8 行高
  ~30 µm，阵列 ~3.9k µm²。
- **链序与匹配**：按 serpentine（蛇形）顺序逐行首尾相接，相邻行交替镜像/
  翻转（cell g 的 OUT 与 cell g+1 的 IN 相邻），避免长回绕线和跨行长线；
  所有单元用同一朝向/相同邻接环境；阵列两端加 dummy/填充单元，保证首/末
  tap 的边界环境一致。
- **tap 负载匹配**：每个 tap 到 128:1 mux 的走线长度/层尽量一致；mux 输入
  电容均匀（建议 mux 树与阵列并行放置，tap 水平等距引出，避免某些 tap 走线
  更长）；若叶级负载因布线不同而偏差，在轻负载 tap 加 dummy mux 输入电容
  做补偿。tap 走线与 DQS 主链正交/异层，减少耦合；主链节点避免长并行耦合。
- **对称/差分考虑**：本线为单端（DDR1 只有单端 DQS），无需差分对；但相邻
  rise/fall 对称性由 2 级反相器匹配（PMOS/NMOS 比例由库单元保证）决定。
  SPICE 全链 rise/fall 步进差 TT 1.6 ps、SS 2.1 ps、FF 1 ps，占空失真小。
- **供电与隔离**：VDD/VSS core 轨沿阵列行/列铺设，每 8–16 单元插 decap，
  减小共享电源阻抗造成的边沿抖动/延迟调制；阵列远离 DQ/DQS TX 大驱动和
  pad 大摆幅节点（避免 VDDIO/TX 开关耦合），必要时加保护环/接地屏蔽；
  DQS 输入/输出用短而匹配的走线接 pad RX 与 mux。
- **set/tap 顺序**：保持 code 0 = TAP[0]（输入直通）、code g = TAP[g]（经过
  g 个单元）；在物理宏中 tap 0 是输入缓冲后的节点，需与 cell 1 的输入负载
  匹配（见 §2.3 首 tap DNL）。mux 及 `settled_q` 门控寄存器与阵列一起放进
  宏或紧邻硬核逻辑，保证选择稳定后再恢复输出。

### 3.3 与 DQ pad ring 的集成位置与 lane 策略

- **每 byte lane 一条独立延迟线**：x8 为 `LANES=1` → **1 条**；x16 为
  `LANES=2` → **2 条独立线**。不能共享同一条物理链：每个 lane 有独立的
  `tap_value`（需求 §3.1 `TAP_VALUE[LANES*TAP_BITS-1:0]`，`rtl/ddr_dqs_delay_adpll.sv:52`），
  且不同 DQ/DQS pad 的失配/skew 需独立校准（`docs/ADPLL_DDR1_REQUIREMENTS.md:60,65`）。
  两条 lane 版图应镜像/等长放置，便于匹配；目前 DDR1 x8 只实现 1 条。
- **位置**：延迟线在 **1.2 V core 域**，应放在 DQS pad 宏的 core 侧接收器
  输出（`IN`/`DQ_I`）与 `ddr1_top` 内 `ddr_read_capture` 之间：靠近 DQS pad
  宏的核心侧引脚（减少输入走线电容/斜率损失），并在 core 电源域；不要放进
  VDDIO 2.5 V 区，也不要跨过 TX 大电流区。上游 pad 宏全功能 DQ 尺寸
  **142.76 × 206.42 µm = 29,469 µm²**，DQS 复用同一全 DQ 宏
  （`reports/ddr1/ihp130-padring-plan-20261224.md:77,79`）。
- **宏尺寸量级**：以 2×inv1 方案，128 链阵列 ~46×30 µm；128:1 mux 树
  （2:1 树 127 个 mux2 ≈2.3k µm² 或 4:1 树 43 个 mux4 ≈1.64k µm²）可放在
  阵列一侧，约 30×50 µm；加控制寄存器/译码/guard ring/fill/走线，整宏估计
  **~80×60 µm ~ 100×70 µm（约 5–7k µm²）**。相比单个 DQ pad 宏 29,469 µm²
  约 **17–24%** 面积；相比 `ddr1_top` harden stdcell 152,916 µm² /
  core 403,581 µm²（`ihp130-ddr1top-harden-v2-20261224.md:24`）约 1–2%。
  若沿用 stock 单元，阵列本身 3.9k µm²，整宏约 **8–10k µm²**。
- **当前 harden 边界**：`ddr1_top` 综合将延迟线模块裁剪，网表中没有
  128-tap 单元（`ihp130-ddr1top-harden-v2-20261224.md:55-70`）；延迟线实例
  在 `rtl/ddr1_ihp130_io.sv:198-207`，且 `LINE_IMPL=0` 行为模型。宏化时需要
  把 128:1 mux + settle 门控 + `tap_ready/tap_error` 握手一起纳入宏或顶部
  harden，并重新做 7-bit tap 端口的后端/STA（旧 final ODB/SDF 已过期）。
- **面积汇总表**：

| 方案 | 128 链面积 (µm²) | mux+控制+布线粗估 (µm²) | 整宏粗估 (µm²) | 相对 DQ pad 宏 |
|---|---:|---:|---:|---:|
| 2×inv1（首选） | 1,393 | ~2.5–4.5k | **~4–7k** | 14–24% |
| stock 2×inv4+nand | 3,948 | ~2.5–4.5k | **~7–10k** | 24–34% |
| 2×inv2 + 8 fF | ~1.9–2.1k | ~2.5–4.5k | **~5–7k** | 17–24% |
| 2×inv1 + 2 fF | ~1.4–1.5k | ~2.5–4.5k | **~4–7k** | 14–24% |

## 4. 风险与替代方案

### 4.1 风险表

| # | 风险 | 量化证据 | 影响 | 缓解 |
|---|---|---|---|---|
| R1 | **SPICE vs Liberty 绝对延迟分歧** | 同拓扑 stock：SPICE 47.8/74.3/32.3 ps vs Liberty 65/100/45 ps，差 ~25–30%；SPICE FF 全链 4.10 ns <5 ns，Liberty 5.69 ns | 可能 FF 范围不达 5 ns / 码表偏移；只信单一模型会导致错误签核 | 先做同一单元 SDF/GLS 对齐；布局前用两模型共同留余量；不要用单一模型下 signoff |
| R2 | **FF 5 ns 范围余量小** | 2×inv1 SPICE FF range 5.16–5.26 ns（+3–5%）；routing/PEX/supply 可能推低 | 高速角无法覆盖 2.5 ns 中心 ± 0.75 ns + skew | 增大单元延迟或 tap 数：2×inv1+2 fF（FF 46.7 ps → 5.9 ns）或 TAP_BITS=8/256 码，或每 tap 2×inv2；布局后逐角复核 |
| R3 | **固定 `MAX_TAP=51` 在 FF 不够** | 2×inv1 SPICE FF 步进 41.4 ps：code51 仅 2.11 ns；中心 2.5 ns 需 code≥61，覆盖 +0.75 ns 需 code≥79；即使 Liberty 45 ps，code51 也仅 2.3 ns | 训练在 FF 无法覆盖中心/高偏移，可能锁死或选到窗口边缘（`MAX_TAP` 位于 `rtl/ddr1_top.sv:203-208`） | `MAX_TAP` 改为 corner/线延迟自适应（由 `TRIM_SEL` strap 或启动校准/参数传入）；SS 仍按 ~5 ns 截断，FF 需 ≥79（最好允许到 ~122） |
| R4 | **SS 高码混叠** | 2×inv1 SPICE SS rise 12.61 ns / fall 12.35 ns > 10 ns DQS 周期；stock Liberty 12.65 ns | 高码可能延迟超过一个 DQS 周期，捕获错位/训练窗口不唯一 | 训练/码表按 corner 限制可用 code 窗口（约 ≤5 ns：2×inv1 SS ~code 52；2cell/tap 或更慢单元需更小 cap）；建立 validated code map |
| R5 | **首 tap DNL / 输入驱动失配** | 首步 57.3/62.8 TT（−9%）、83.5/99.3 SS（−16%）因理想源；mux 负载/走线不均也会弯曲步进 | 边界 DNL 变大，极端可破坏单调/训练窗口连续性 | 物理宏加输入缓冲/与 cell 同尺寸的首级，均衡 tap 走线与 mux 负载，后仿逐 tap 检查 |
| R6 | **SPICE 模型覆盖有限** | 原理图级、理想电源、无 PEX/失配/MC、无 jitter；MOSCAP 仅 `moscap_tt`；未测温度扫描/电源噪声 | 真实硅步进、抖动、相位噪声可能偏离；127 步失配累积 | 下一期后仿 PEX + Monte-Carlo（至少单元 σ）、jitter/PSRR 仿真；版图对称/交指/保护环；不要将本报告当 signoff |
| R7 | **更新毛刺与可观测性** | `settled_q` 门在更新期间强制低，合法仅 `UPDATE_IDLE=1`；`tap_error` 在 IO 内部未上顶层（`ihp130-read-capture-dqs-line-20261128.md:129-130`）；物理 mux 需无 hazard | 违约/RX bounce 时无法从顶层观察；mux decode 毛刺若门恢复过早可能漏出 | 宏内保留 settle 门+握手机制；select 树用无险象译码/在门恢复前留足建立；将 `tap_error` 引到顶层状态寄存器；后仿更新窗口 |
| R8 | **当前 harden 不含延迟线** | `ddr1_top` 综合裁剪 `DDR1_DQS_DELAY*`/`ddr_dqs_delay_adpll`（`ihp130-ddr1top-harden-v2-20261224.md:55-70`），旧 final ODB 仍 4-bit/无物理线 | 当前面积/STA/WNS 不代表加线后的设计；不能声称已 harden | 下一期把线宏/包装器接入，重新综合+后端+STA/SDF；更新面积/时序报告 |

### 4.2 备选方案量化对比

| 方案 | TT/SS/FF 步进 (ps) | FF 全链范围 (ns) | SS 步进 ≤200 ps 余量 | 面积/功耗代价 | 适用条件 |
|---|---:|---:|---:|---|---|
| A. 保持上游映射（1×stock/tap，128 taps） | 65/100/45（Liberty）；47.8/74.3/32.3（SPICE） | 5.69（Liberty）/ **4.10（SPICE）** | 100 ps（50% 余量） | 链 3.95k µm²（最大） | 仅在 Liberty 相关性成立时满足；SPICE 模型下不满足，需先对齐模型 |
| **B. 2×inv1/tap，128 taps（首选）** | **62.8/99.3/41.4（SPICE rise）**；按比例外推 Liberty ≈85/134/55 | **5.26（SPICE rise）/5.16（fall）** | 99.3 ps（~2× 余量） | 链 1.39k µm²；0.21–0.33 mW | SPICE 命中 63 ps；需 SDF/后仿确认 Liberty 外推下的 SS 步进/FF 范围；训练需 cap 自适应 |
| C. 2×inv1 + 2 fF shunt C | 71.2/113.5/46.7 | 5.93 | 113.5 ps（~1.76× 余量） | 链约 1.4–1.5k µm² + cap；功耗略增 | 需要给 FF 范围 +18% 余量；用 MOM 稳定 cap 或 MOSCAP（注意非线性/仅 TT 模型） |
| D. 2×inv2/tap × 2 cells/tap（256 物理单元，128 码，CELLS_PER_TAP=2） | 每 cell 50.2/78.5/33.4 → 每 tap **100.4/156.9/66.7** | **8.47** | 156.9 ps（~1.27× 余量） | 链 1.86k µm²（+0.47k）；mux 不变 | 需要大 FF 余量；SS 混叠更严重（5 ns 在 code~32），必须 corner 自适应 `MAX_TAP`；若 Liberty 慢 35%，SS 会逼近/超过 200 ps，需对齐模型后再定 |
| E. 2×inv1/tap，TAP_BITS=8（256 码） | 同 B（step 不变） | **~10.5**（256 码覆盖） | 同 B | mux/控制约 ×2（+1.6–2.3k µm²），训练时间 ×2；端口/协议改 8-bit | 需要在不增加步进下保证 5 ns 全范围；仍需 cap 掉 SS 混叠高码；训练/码表按 corner |
| F. VDDIO 2.5 V 厚氧实现 | 未做 SPICE（需 hv 模型/电平搬移） | 未知 | 未知（hv 器件更慢） | 需 2 个电平搬移器（输入 1.2→2.5、输出 2.5→1.2）+ 新单元；面积/延迟/skew 增加；VDDIO 噪声耦合 | 仅当 1.2 V core 器件无法满足范围/步进时；本 scoping 证明 1.2 V 可做出 63 ps 级，故不推荐 |
| G. 上游单元重设计（CS/TG/varactor） | CS 强偏置 ≥77.8；TG 155–193（均 TT，SPICE） | — | — | 偏置网络/TG 大电容/HV varactor 不匹配 | 不优于 B；shunt-C 已作为 C 备选 |
| H. 训练/算法适配 | — | — | — | 无硬件面积 | 任何线方案都需要：`MAX_TAP` 按 corner/线延迟，训练窗口/码表按实测标定；当前固定 51 在 FF 不够（R3） |

### 4.3 下一步（供第二期决策，不是本期的承诺）

1. 先对齐 SPICE 与 Liberty/SDF：用本归档的 2×inv1 与 2×inv4+nand 两版单元
   生成 SDF 或 OpenSTA 同条件报告，确认绝对延迟/FF 5 ns 归属。
2. 确定单元版本与 tap 数：在 B/C/D/E 中按“FF 5 ns 余量 + SS ≤200 ps 余量 +
   混叠 cap 可管理 + 面积”选一个；推荐 B 或 B+小 shunt C，并预留后仿调载。
3. 物理实现：按 §3 做 128-tap 硬宏/单元 + mux + settle 门；输入缓冲与 tap
   负载匹配；版图后提取 RC/PEX，做逐 tap 单调性/DNL/三 corner 码表与
   `MAX_TAP`；将 `tap_error` 引到顶层；接入 `ddr1_top`/IO 后重跑 STA/SDF。
4. 系统级：更新 `DQS_TAP_CODE`/PVT 码表与 `MAX_TAP`（G7 strap 或启动校准），
   重跑 `TRAIN_ENABLE=1` 的 FF/TT/SS 训练与 100 MHz loop；确认 `UPDATE_IDLE`
   窗口与 `SETTLE_CYCLES` 在 PEX 最慢角仍满足。
5. 补充环境/抖动：电源噪声/PSRR、127 级失配 Monte-Carlo、DQS 边沿抖动对
   `t_uncertainty`（setup 0.268 ns / hold 0.118 ns）的贡献；本报告未覆盖。

## 5. 证据归档与复现

### 5.1 归档内容

`results/ihp130/dqs-line-scoping-20261224/`（`SHA256SUMS`，130 项）：

- `decks/topology/`：44 个拓扑/尺寸/bias 点的 deck + ngspice log（4 单元链）。
- `decks/chain128/`：`2inv1_{tt,ss,ff}_{rise,fall}` + `stock_{tt,ss,ff}_rise`
  的 128-tap 全链 deck + log。
- `decks/power/`：`2inv1` 128 链 100 MHz 周期电源 deck + log（TT/SS/FF）。
- `upstream_crosscheck/`：上游 `ddr1_dqs_taps_{TT,SS,FF}.csv` 副本。
- `summary.json` / `summary.csv`：由 `summarize.py` 从归档 log 解析的原始
  数值汇总；`power_results.json`：功耗解析结果。
- `run_chain4.py`, `run_alt.py`, `gen_chain.py`, `run_power.py`, `summarize.py`,
  `spiceinit.template`, `README.md`：生成/解析脚本与复现说明。

### 5.2 复现命令

```sh
cd /home/yanlu/ddr-phy/results/ihp130/dqs-line-scoping-20261224
export PDK_ROOT=$HOME/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008
export PDK=ihp-sg13g2
# 单点复跑示例（已有 deck/log；需将 spiceinit.template 拷成 .spiceinit）
cp spiceinit.template decks/chain128/2inv1_tt_rise/.spiceinit
(cd decks/chain128/2inv1_tt_rise && ~/.local/ngspice-44.2/bin/ngspice -b deck.spice > ngspice.log 2>&1)
python3 summarize.py
# 校验归档完整性
sha256sum -c SHA256SUMS
```

完整的生成脚本见 `run_chain4.py` / `run_alt.py` / `gen_chain.py` /
`run_power.py`（输出目录改为 `rerun/`，不覆盖归档）。上游参考 log/csv 路径：
`/home/yanlu/adpll_gen/sim/outputs/ddr1/ihp130/ddr1_dqs_taps_{TT,SS,FF}.{csv,log}`
（上游只读，未写入）。

### 5.3 未确定项（如实列出）

- 未做版图、DRC/LVS、PEX、后仿、Monte-Carlo、电源噪声/抖动、封装/板级 SI；
  面积与布局为 scoping 估算，不是物理实现结果。
- 未验证 2×inv1 在 Liberty/OpenSTA 下的绝对延迟（上游只表征了 2×inv4+nand
  映射）；SPICE/Liberty 25–30% 差距尚未定位。
- 未修改 RTL、未把延迟线接入 harden；`MAX_TAP=51` 的 FF 不足、`tap_error`
  未上顶层、FF pad 回归缺失均是现有 RTL/验证的已知缺口（引用见 §1.4/§4）。
- Varactor/MOSCAP 非线性与跨 PVT 未仿真（`cornerMOSCAP.lib` 仅 `moscap_tt`）；
  TG/CS 只做代表性 bias/尺寸扫描，未做全面优化（已显示不优于数字反相器方案）。
- 未做 signoff 声明；本报告只是第一期 scoping 与电路级可行性证据。
