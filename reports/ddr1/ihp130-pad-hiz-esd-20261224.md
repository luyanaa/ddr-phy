# IHP130 SSTL-2 DQ pad — power-up Hi-Z leakage and ESD SPICE stress (2026-12-24, errata revised on golden v18)

> **ERRATA (2026-12-24).** 首轮本报告（commit `44b12bd`）误用了
> `results/ihp130/sstl2-dq-route-eco/sstl2_dq_pex.spice`
> （md5 `d6a095618ff24ffeeea44e44a5723ced`），那是**重布线前旧 deck**
> （派发说明误称其为最终 PEX deck，责任在派发；本报告作者也未核对 golden
> 身份即使用）。该旧 deck 同时只有一半输出级有效宽度（DRIVER 节点连接统计：
> PMOS 100 µm / NMOS 36 µm，golden 为 195 µm / 72 µm），所以首轮 RX 基线
> 1.615/1.967 ns 与重布线前数据吻合、Hi-Z 漏电也只是 golden 的一半。
> 本修订全部改用 **golden v18 权威 deck**：
> `sch/pads/ihp130/sstl2_dq_pex_golden.spice`
> （md5 `07a8e696b74e471cca63e33a51ac86a1`，commit `f7b6f98`；持久副本
> `results/ihp130/pad-golden-v18/sstl2_dq_pex.spice`）。
> 首轮原始归档 `results/ihp130/pad-hiz-esd-20261224/` 原样保留作为错误证据；
> 本修订原始归档在 **`results/ihp130/pad-hiz-esd-v18-20261224/`**。
> 下文所有表格主值为 golden 复测值，并与首轮旧 deck 值并列对照。

分支 `ddr1-ihp130`。目标：关闭 `docs/ESD_STRESS_PLAN.md` / capability G1
中的 powerup Hi-Z 缺口，并给出 ESD 路径的 SPICE 级一致性评估（**不是资格/签核**）。

- 最终 PEX deck：`sch/pads/ihp130/sstl2_dq_pex_golden.spice`
  （SHA256 见归档 `inputs/`；md5 `07a8e696b74e471cca63e33a51ac86a1`）
- 原始数据/脚本/日志：`results/ihp130/pad-hiz-esd-v18-20261224/`
  （gitignored，持久；`SHA256SUMS` 见 §5）
- 仿真器：ngspice 44.2 + IHP SG13G2 CIEL `89d42ee6...` 的 OSDI
  PSP103/r3_cmc/mosvar 模型。
- 脚本默认输入已改为 golden deck（`generator/char_ihp130_hiz.py`、
  `generator/char_ihp130_esd.py`；新增 `generator/ihp130_esd_metal.py`）。

## 结论摘要

1. **Power-up Hi-Z（PU_OK=0）：golden 上仍通过 SPICE 级测试，主结论方向不变。**
   OE=0 与 OE=1 两种状态漏电差 ≤0.42 pA，证明 PU_OK=0 优先于 OE 驱动请求；
   PAD=0 时关断 PMOS 亚阈漏电主导（ESD 结仅 pA 级）；但 golden 输出级有效宽度
   约为旧 deck 的 2 倍，因此漏电整体约为首轮 2 倍。最坏 **6.640 nA @ ss_low/
   125 °C/VDDIO=2.3 V、PAD=0 V**（首轮 3.323 nA；tt 0.236 nA vs 0.119；
   ff_high 0.301 nA vs 0.152），高 rail 端 ss_low 0.921 nA。仍为 nA 量级；
   6.64 nA 约为 1 nA 开发参考的 6.6×、gf180 ss_low 参考（0.286 nA）的 23×，
   已在 §1.3 如实记录并给出路径定量；**`powerup_hiz_verified` 维持 true**。
2. **ESD SPICE 应力（2 kV HBM 波形、1.5 kΩ）：三条路径仍全部不满足 3.3 V 级
   HV 器件钳位要求，且 VDDIO↔VSSIO 无专用电源 clamp（结构性缺失）。**
   golden 复测峰值：PAD→VSSIO（VDDIO 浮空）PAD **33.75 V**、VDDIO 19.69 V；
   PAD→VDDIO / PAD→VSSIO（VDDIO 接地）PAD **25.36 V**（内部 DH_VDDIO 10.30 V）；
   VDDIO→VSSIO VDDIO **29.31 V**（内部 DH_VDDIO 14.14 V，衬底结反偏 ~10.79 V
   进入 BV=10 V 击穿）。首轮对应值为 35.55 / 29.25 / 30.49 V，golden 略降
   7–13 %，量级与“远超 3.3 V 额定”的结论不变。**`esd_verified` 保持 false。**
3. **金属电阻诊断（按任务要求停下来核对）**：golden 上
   `rppd→PAD = 12.994 Ω`（与 golden mesh2 记录 12.99 Ω 一致，符合 ~13 Ω
   后布线量级）；但 ESD 二极管支路导线电阻在 golden 上仍为
   **正向 50.755 Ω / 负向 28.624 Ω**（旧 deck 50.955 / 28.891 Ω），并非测错
   节点/路径：同一求解器在旧 deck 精确复现首轮 25.442/25.513/24.751/4.140 Ω；
   golden 提取网中 PAD→DL_PAD、DH_VDDIO→VDDIO、VSSIO→DL_VSSIO 支路仍有
   ~23–28 Ω 级串联薄金属段（见 §2.1）。**~13 Ω 是 rppd→PAD 指标，ESD 支路
   并未被降到该量级**；这本身是需在 pad-ring/ESD 布线层复查的残留缺口。
4. **标志更新**：`backends/ihp130.yaml` 的 `powerup_hiz_verified` 维持
   **true**（golden 证据、更新最坏 6.640 nA 注释）；`esd_verified` 保持
   **false**。`generator/check_capabilities.py` 已重跑，总判决仍 **NO_GO**，
   open gates 仍 `G1,G4,G6`（G1 残余仅 ESD/TLP）。

---

## 1. Power-up Hi-Z 漏电测试（golden v18）

### 1.1 方法

- 脚本：`generator/char_ihp130_hiz.py`（默认 `--cell-netlist` 指向
  `sch/pads/ihp130/sstl2_dq_pex_golden.spice`，归档副本在
  `results/ihp130/pad-hiz-esd-v18-20261224/scripts/`）。
- 条件与首轮一致：PU_OK=0；tt/ss_low/ff_high（mos_tt/res_typ/27 °C/VDD=1.20 V/
  VDDIO=2.50 V；mos_ss/wcs/125 °C/1.08 V/2.30 V；mos_ff/bcs/−40 °C/1.32 V/
  2.70 V）；OE=0 与 OE=1 两态；PAD 每角 5 点 `0, 0.20, 0.46, 0.80, 1.0×VDDIO`
  （tt=0/0.5/1.15/2.0/2.5 V；ss_low=0/0.46/1.058/1.84/2.30 V；
  ff_high=0/0.54/1.242/2.16/2.70 V）。
- 载具：每点独立 **constant-bias transient**（`tran 0.2n 20n 0 0.5n`，
  PAD 直接由 `VPAD pad 0 <VDC>` 驱动，在 10 ns/19 ns 采样 `i(vpad)`；
  early/late 差 ≤2.4e-4 nA，平台已稳）。保留首轮发现的 ngspice/OSDI
  次序注意点：`CIN` 必须放在子电路实例之后，且不能串理想 0 V 取样源。
- PU_OK=1 基线：`probe_runner.py` 已含 `f7b6f98` 的换行修复，在 golden 上
  复跑并归档于 `baseline/`。

### 1.2 结果（golden，`|i(vpad)|`，nA；带符号原值在 summary.json；PAD=0 为正，PAD=VDDIO 为负）

| 角点 | VDDIO | OE=0 五点（0 / 0.2× / 0.46× / 0.8× / 1.0×） | OE=1 最大差 | 首轮旧 deck（OE=0，同五点） |
|---|---|---|---|---|
| ss_low (125 °C, ss/wcs) | 2.30 V | **6.640 / 5.637 / 4.772 / 3.506 / 0.921** | 0.45 pA | 3.323 / 2.820 / 2.388 / 1.754 / 0.466 |
| tt (27 °C, tt/typ) | 2.50 V | **0.2356 / 0.1668 / 0.08648 / 0.01849 / 0.1002** | 0.42 pA | 0.1190 / 0.08452 / 0.04402 / 0.008586 / 0.04938 |
| ff_high (−40 °C, ff/bcs) | 2.70 V | **0.3014 / 0.1674 / 0.07353 / 0.03397 / 0.09712** | 0.14 pA | 0.1521 / 0.08490 / 0.03789 / 0.01609 / 0.04808 |

- OE=0 与 OE=1 全程几乎相同（最大差 ss_low 0.45 pA、tt 0.42 pA、
  ff_high 0.14 pA）→ PU_OK=0 在两种 OE 状态下都关断输出。
- golden/首轮比例 ss_low 1.998×、tt 1.979×、ff_high 1.982×，与输出级有效宽度
  统计（DRIVER 连接器件：golden PMOS 39×5=195 µm / NMOS 18×4=72 µm；旧 deck
  PMOS 20×5=100 µm / NMOS 9×4=36 µm）约 1.95–2.0× 一致：漏电随输出级宽度
  成比例，主因仍是关断 PMOS 亚阈漏电（§1.3）。
- 最坏 6.640 nA（ss_low/PAD=0）；tt、ff_high 全点 ≤0.302 nA。与 gf180
  参考（tt 0.146 / ss/125 °C 0.286 / ff −40 °C 0.154 nA）比：ss_low 高
  ~23×（约 1.36 个数量级），tt/ff 约 1.6–2×；仍为 nA 量级，不是 µA 级失效。

### 1.3 漏电路径分析（golden 重做）

ss_low、PAD=0 V、OE=0 下内部节点（19 ns）：
`PG=2.2999 V (≈VDDIO)`、`NG=2.69e-4 V (≈VSSIO)`、`DRIVER=2.0e-7 V`、
`P1=2.6e-4 V`、`N_B=2.2998 V`，即 400 µm 级 PMOS 输出管栅源≈0、源漏≈2.3 V
关断；漏极经 `XRDRIVER`（rppd）到 PAD=0，其亚阈/关断漏电流入 PAD。

从 golden deck 删除 `XDH`/`XDL` 后复跑（`hiz/diagnostics/no_esd/`，
`rshunt=1e15` 仅保持浮空金属岛矩阵非奇异）：

| 条件 | golden 完整 `|i(vpad)|` @19 ns | 删 XDH/XDL | ESD 结贡献 | 首轮旧 deck ESD 贡献 |
|---|---|---|---|---|
| ss_low, OE=0, PAD=0 V | 6.6401 nA | 6.6361 nA | **~4.0 pA (0.06 %)** | ~3.9 pA (0.12 %) |
| ss_low, OE=0, PAD=2.3 V | 0.9206 nA | 0.9150 nA | ~5.6 pA (0.6 %) | ~6.1 pA (1.3 %) |
| tt, OE=0, PAD=0 V | 0.23555 nA | 0.23305 nA | ~2.5 pA (1.1 %) | ~2.5 pA (2.1 %) |
| tt, OE=0, PAD=2.5 V | 0.10016 nA | 0.09822 nA | ~2.0 pA (2.0 %) | ~2.5 pA (5.0 %) |

结论不变且更明确：**原生 ESD 结反偏漏电只占 pA 级**；主因是输出级 PMOS
关断亚阈漏电（ss_low/125 °C 比 tt 高 ~28×，且随 golden 输出级有效宽度
~2× 而 ~2×）。这是设计尺寸+工艺角结果，不是测试台或 ESD 结异常。

### 1.4 PU_OK=1 正常功能基线（golden）

`baseline/` 在 golden 上用 `probe_runner.py` 复跑 ss_low（PU_OK 在 TX/RX
窗口为高，VTT=VREF）：

| 指标 | golden 本次复跑 | golden v18 归档参考（`f7b6f98` 验证表） | 首轮旧 deck |
|---|---|---|---|
| tx_rise / tx_fall | **1.765922 / 1.890796 ns** | 1.765922 / 1.890797 ns | 1.976 / 2.029 ns |
| rx_rise / rx_fall | **1.401409 / 1.612576 ns** | 1.401409 / 1.612576 ns | 1.615 / 1.967 ns |
| tx_low / tx_high | **0.6324828 / 1.670822 V** | 0.6324829 / 1.670822 V | 0.790 / 1.500 V |
| rx_level_max | 1.117592 V（新换行 bug 已修复） | 1.117592 V | null（旧 bug） |

与 v18 归档参考逐位一致（最大差 1 fs 量级），证明本次使用的确为 golden v18；
TX/RX 与电平窗全部正常。首轮旧 deck 的偏差也由此得到解释。

---

## 2. ESD SPICE 应力评估（golden v18，证据级，非资格）

### 2.1 PEX deck 的 ESD 结与金属路径电阻

golden deck（第 7558–7559 行）与旧 deck 同样只有两颗 PDK 3 端 ESD 单元：

```spice
XDH DH_VDDIO DH_PAD DH_VSSIO diodevdd_2kv
XDL DL_VDDIO DL_PAD DH_VSSIO diodevss_2kv
```

- 器件卡 `libs.tech/ngspice/models/sg13g2_esd.lib`（CIEL `89d42ee6...`）：
  `diodevdd_2kv` / `diodevss_2kv` 主二极管几何均为 area=35, pj=58.08, m=1，
  内嵌衬底二极管 sub_A=224.9559, sub_P=81.12, m=1。
  模型关键参数：`diodevdd_mod` is=4.911e-19, rs=289.6, n=1.04,
  isr=5.422e-15, ikf=10m, cj0=8.716e-16, m=0.3294, vj=0.6621,
  **bv=11.81 V**, ibv=4.744e-16；`diodevss_mod` is=9.017e-19, rs=200,
  n=1.03, isr=3.776e-15, ikf=1.754e-4, cj0=9.42e-16, m=0.3012,
  vj=0.6684, **bv=11.28 V**, ibv=1e-9, nbv=1.324；`dsub_2kv_mod`
  is=1.7e-16, rs=4.759, ikf=10m, cj=99.77e-18, vj=0.4547,
  **bv=10 V**, ibv=1e-19。
- 连接关系不变：XDH 主二极管 PAD→VDDIO；XDL 主二极管 VSSIO→PAD；
  两颗内嵌 `dsub_2kv` 为 VSSIO→VDDIO（阳极为 VSS、阴极为 VDD），即
  VDDIO→VSSIO 只有反偏衬底二极管，**没有正向并联电源钳位**。
- golden 版图位置（`results/ihp130/pad-golden-v18/pipe/layout_metadata.json`，
  bbox 142.76×206.42 µm）：`XESDHI` row 框 (0.00,147.85)–(13.06,184.90) µm，
  `XESDLO` (15.46,147.85)–(28.52,184.90) µm；六终端的 rc_labels：
  DH_VDDIO (11.27,166.84), DH_PAD (1.80,166.385), DH_VSSIO (6.98,148.525),
  DL_VDDIO (22.40,184.225), DL_PAD (17.26,166.375), DL_VSSIO (19.695,151.75) µm
  （layer 标注见 metadata）。布置框不等同结面积，结面积以 device card 为准。

**金属导线等效电阻**（`generator/ihp130_esd_metal.py`，电阻网等效求解，
同一方法如 `mesh2.py`；不含二极管结/电流源；结果归档
`metal/golden_metal_resistance.json`、`metal/old_metal_resistance.json`）：

| 区段 | golden v18 | 首轮旧 deck | 说明 |
|---|---:|---:|---|
| PAD→DH_PAD | 25.147 Ω | 25.442 Ω | 上二极管 PAD 侧引线 |
| DH_VDDIO→VDDIO | 25.608 Ω | 25.513 Ω | 上二极管 VDDIO 侧引线 |
| **正向总（PAD→上二极管→VDDIO）** | **50.755 Ω** | 50.955 Ω* | 旧日志 50.956 Ω |
| VSSIO→DH_VSSIO | 3.831 Ω | 4.140 Ω | 下二极管 VSSIO 侧引线 |
| DL_PAD→PAD | 24.793 Ω | 24.751 Ω | 下二极管 PAD 侧引线 |
| **负向总（VSSIO→下二极管→PAD）** | **28.624 Ω** | 28.891 Ω | 旧日志 28.891 Ω |
| **rppd PAD 侧→PAD** | **12.994 Ω** | 13.431 Ω | 与 golden mesh2 `12.99 Ω` 及 `f7b6f98` 报告一致 |

\* `ihp130_esd_metal.py` 分段四舍五入求和为 50.955，历史 `metal_metrics.log`
记 50.956，差 0.001 Ω 为舍入。

**“仍 ~50 Ω”诊断（按任务要求停下来核对路径/节点）**：
1. 查阅 golden deck 的 ESD 实例行与 `layout_metadata.rc_labels`，确认
   `DH_PAD / DH_VDDIO / DL_PAD / DH_VSSIO` 正对应器件卡引脚/R5 提取标签，
   不是错节点。
2. 同一求解器在旧 deck 上精确复现首轮 25.442 / 25.513 / 24.751 / 4.140 Ω，
   说明方法与节点口径一致；golden 的 `rppd PAD 侧→PAD = 12.994 Ω` 与
   `f7b6f98` 的 mesh2 12.99 Ω 一致，确认当前输入确为 golden。
3. golden 提取网的最短电阻路径分解显示：PAD→DH_PAD 路径含单段
   `R364 = 23.316 Ω`，DH_VDDIO→VDDIO 含 `R1189 = 23.243 Ω`，
   VSSIO→DH_VSSIO 含 `R2990 = 28.072 Ω`；等效电阻求解包含全部并联支路后
   仍约 25 Ω/25.6 Ω/3.8 Ω，说明这些 ~23–28 Ω 级薄金属段确实在 golden
   提取网中串联存在，无法通过换节点绕开。
4. 结论：**任务说明中 “~13 Ω” 对应的是 rppd→PAD（后布线输出路径）指标；
   ESD 二极管支路导线电阻在 golden 上仍为 ~50.8 Ω（正向）/ ~28.6 Ω（负向）。**
   若设计要求 ESD 支路也降到 ~13 Ω 量级，则 golden 版图/布线尚未达到，
   需在 pad-ring/ESD 布线层复查（列为残留问题）。

### 2.2 应力方法与收敛性

- 脚本：`generator/char_ihp130_esd.py`（默认 golden deck）。HBM 波形：
  PWL 电压源 0→2000 V 线性上升 10 ns，随后 `2000·exp(-(t−10ns)/150ns)`，
  串联 `R_HBM=1.5 kΩ` 至应力端（2 kV/1.5 kΩ Thevenin 等效，短路峰值 1.333 A）。
- 场景与条件同首轮：tt/27 °C/VDDIO=2.5 V；未应力端口接 0 V；
  `pad_to_vssio_floating`（VDDIO 浮空）、`pad_to_vssio_vddio_gnd`（VDDIO
  与 VSSIO 短地）、`pad_to_vddio`、`vddio_to_vssio`。
- 窗口 0–100 ns；采样 5/10/14/20/50/100 ns；记录各节点 max/min。
- **收敛性**：使用
  `.options klu method=gear maxord=2 reltol=1e-2 abstol=1e-9 vntol=1e-4 itl4=100`
  且把最大步长由首轮 1 ns 收紧为 **0.2 ns**（`tran 0.2n 100n 0 0.2n`）。
  golden 的 `vddio_to_vssio` 在 1 ns 最大步长下曾于 7.1 ns 在
  `diodevdd_mod` 击穿拐点出现 `Timestep too small`；0.2 ns 后四场景全部
  稳定完成。100 ns 窗覆盖 HBM 峰值及衰减到约 0.55 倍峰值电流；400 ns
  长窗的紧凑模型数值塌缩未在本次修订重跑（首轮旧 deck 的失败日志保留在
  旧归档 `esd/convergence_400ns_abort/`），作为模型局限记录。

### 2.3 仿真结果（golden 主值，括号为对应首轮旧 deck 值）

| 场景 | `|I_HBM|max` | 外部应力端 max | 内部提取端 max (V) | 观察 |
|---|---|---|---|---|
| `pad_to_vssio_floating` | 1.311 A (1.310) | PAD **33.750** (35.547), VDDIO **19.687** (18.814) | DH_PAD 20.650 (21.333), DH_VDDIO 15.571 (15.931), DH_VSSIO 4.769 (5.130), DL_PAD 19.779 (20.417), DL_VDDIO 15.519 (15.870) | 无 rail clamp；VDDIO 被上二极管抬到 19.7 V；`DH_VDDIO−DH_VSSIO≈10.80 V` > `dsub_2kv` BV=10 V，衬底结已反向击穿 |
| `pad_to_vssio_vddio_gnd` | 1.316 A (1.314) | PAD **25.362** (29.255), VDDIO 0 | DH_PAD 14.600 (16.761), DH_VDDIO 10.297 (11.897), DH_VSSIO 1.429 (1.977), DL_PAD 15.471 (16.676), DL_VDDIO 1.133 (1.313) | 上二极管导通，但 50.8 Ω 级路径+模型串联电阻在 1.316 A 下产生 ~25 V 压降；内部 DH_VDDIO 10.3 V 已超 3.3 V 额定 |
| `pad_to_vddio` | 1.316 A (1.314) | PAD **25.362** (29.255), VDDIO 0 | 同上（与 VDDIO 接地场景相同） | 同上；上二极管端压 `DH_PAD−DH_VDDIO` 峰值 ~4.30 V（10 ns），单管压降已超 HV 3.3 V 额定 |
| `vddio_to_vssio` | 1.314 A (1.313) | VDDIO **29.312** (30.489), VSSIO 0 | DH_VDDIO 14.138 (14.522), DH_VSSIO 3.346 (3.728), DL_VDDIO 14.134 (14.519), DH_PAD 1.137 (1.396), DL_PAD 1.940 (2.224) | 无专用 rail clamp；仅衬底结反向击穿（`DH_VDDIO−DH_VSSIO≈10.79 V` > BV=10 V）+金属压降，外部 VDDIO 仍 ~29 V |

时间波形摘要（10 ns 峰值附近与 50/100 ns 衰减，详见各
`esd/<scenario>/result.json`）：

| 场景 | t=10 ns (I, 外部电压) | t=50 ns | t=100 ns |
|---|---|---|---|
| `pad_to_vssio_floating` | −1.311 A, PAD 33.75 V, VDDIO 19.69 V | −1.002 A, 28.62 / 17.61 V | −0.716 A, 23.85 / 15.68 V |
| `pad_to_vddio` / `pad_to_vssio_vddio_gnd` | −1.316 A, PAD 25.36 V | −1.007 A, PAD 20.65 V | −0.721 A, PAD 16.32 V |
| `vddio_to_vssio` | −1.314 A, VDDIO 29.13 V | −1.003 A, 27.65 V | −0.716 A, 23.88 V |

### 2.4 对三项检查的回答（golden 复测结论不变）

- **(a) 触发/钳位是否超过 HV 管栅氧/漏结额定？** 是。golden 端口钳位
  **25–34 V**、内部 ESD 提取节点最高 10–21 V；HV 器件额定 Vds 仅 3.3 V
  （核心 LV 更低）。内部衬底结触发/击穿在 BV=10 V 附近，本身也高于 3.3 V 额定。
- **(b) 路径导通后钳位电压是否低于被保护器件极限？** 否。所有路径端口
  钳位 ≥25 V，远超 3.3 V；`PAD→VDDIO` 主二极管端压 ~4.3 V 也已超
  HV 栅氧额定。原因：ESD 支路导线 50.8/28.6 Ω + `diodevdd/vss_mod`
  rs=200/289.6（按面积缩放）在 ~1.3 A 下产生数十伏 IR drop，而 2 kV/1.5 kΩ
  源仍能维持 ~1.3 A。
- **(c) VDDIO→VSSIO 电源 clamp 是否缺失？** **仍缺失（结构性）**。原理图
  只有两颗 pad ESD 单元，无独立电源钳位；deck 中仅两颗内嵌 `dsub_2kv`
  反偏二极管（BV=10 V）。正向 VDDIO→VSSIO 应力时 VDDIO 被抬到 ~29.3 V。

### 2.5 局限声明（必须与结果一起引用）

- **BSIM/紧凑模型不描述 snapback 和二次击穿**；本次仅检查给定紧凑模型的
  正向导通/反向击穿拐点与钳位电平一致性，不能推断 TLP It2/Vh、HBM/CDM
  真实失效等级或 latch-up 行为。
- `diodevdd_2kv`/`diodevss_2kv` 的 “2kv” 是 **PDK 单元名，不是已测 HBM
  等级**；无硅 TLP/HBM 数据。`esd_verified` 保持 false。
- 2 kV 下提取路径把节点抬到 10–34 V，已超出 3.3 V 紧凑模型正常工作区；
  击穿拐点附近数值极硬（需松弛容差 + 0.2 ns 最大步长）。可信结论是
  **“按 golden PEX 与紧凑模型，钳位量级明显不达标且缺 rail clamp”**，
  不是真实失效阈值预测。
- 仅 tt/27 °C、0–100 ns 单脉冲；未做角点扫描、多脉冲、CDM 或封装/SI 耦合。

---

## 3. 能力标志与报告更新

- `backends/ihp130.yaml`：
  - `pad.powerup_hiz_verified` 维持 **true**。依据：golden v18 上 PU_OK=0
    在 OE=0/1 均关断输出；PAD 漏电 0.236–6.640 nA（nA 量级、关断 PMOS
    亚阈主导、ESD 结仅 pA）。注释已更新为 golden 最坏 6.640 nA，并保留
    超出 1 nA/gf180 参考的量化说明。
  - `pad.esd_verified` 保持 **false**；`esd_basis` 更新为 golden 复测
    钳位 ~25–34 V + 无专用 rail clamp。
  - `pad.evidence` 的 `hiz_esd_raw` 指向新归档
    `results/ihp130/pad-hiz-esd-v18-20261224/`，并保留
    `hiz_esd_errata_old` 指向首轮错误归档。
  - `allowed_claims` 的 Hi-Z 条目更新为 golden 值
    （0.24–0.30 nA tt/ff_high、≤6.64 nA ss_low/125 °C）。
- `generator/check_capabilities.py` 已重跑：全部 backend 仍
  `NO_GO` / `generic_sim SIM_ONLY`，ihp130 open gates 仍 `G1,G4,G6`；
  `reports/capability_report.md/json` 已重生成。
- git 提交只含任务文件（见本轮 commit）：`generator/char_ihp130_hiz.py`、
  `generator/char_ihp130_esd.py`、`generator/ihp130_esd_metal.py`、
  `backends/ihp130.yaml`、`reports/capability_report.{md,json}`、
  本报告。

## 4. 残留问题

1. **ESD 路径导线电阻仍 ~50.8 Ω（正向）/ ~28.6 Ω（负向）**：golden 只把
   rppd→PAD 降到 12.994 Ω；ESD 二极管支路仍有 ~23–28 Ω 级薄金属串联段
   （R364/R1189/R2990 等），导致 2 kV HBM 下端口钳位 25–34 V，远超 HV
   3.3 V 额定。无专用 VDDIO→VSSIO rail clamp 是结构性缺口。需要
   pad-ring 级共享钳位 + ESD 支路金属加宽/缩短，并由 TLP/HBM 实测确认；
   本任务不签核 ESD，也不改版图。
2. **ss_low Hi-Z 漏电 6.640 nA**：golden 输出级有效宽度约为旧 deck 2 倍
   带来 ~2× 漏电，主因 400 µm 级输出 PMOS 亚阈漏电（ESD 结 pA 级）。
   高于 1 nA 开发参考 6.6×、gf180 ss_low 0.286 nA 的 23×；若产品对
   ss/125 °C Hi-Z 漏电有更严硬指标，需要重评输出级尺寸/器件或预算。
3. **数值与文档**：
   - ESD 100 ns 窗需要 `reltol=1e-2 + tmax=0.2 ns` 才能稳定穿过击穿拐点；
     400 ns 长窗的旧 deck 失败记录保留在旧归档，golden 长窗未重跑。
   - 首轮归档 `results/ihp130/pad-hiz-esd-20261224/` 保留不删，其数值仅作
     errata 对照，不得再作为结论依据。
   - `probe_runner.py` 的 `.meas` 换行 bug 已由 `f7b6f98` 修复，本次
     baseline 的 `rx_level_max` 正常测得 1.117592 V。
   - `ss_low` DC 工作台仍脆弱；本任务全部使用 tran-only 载具。

## 5. 原始归档与校验

- golden 复测归档：`results/ihp130/pad-hiz-esd-v18-20261224/`
  （gitignored，持久；118 个文件；`SHA256SUMS` 自身 SHA256
  `5c10a3147d4bbe0d8c65d7c036e445d39b2584d6c02afb70caae00e4147a8fbe`）。
  含 `inputs/` golden deck 副本、`hiz/` 30 个偏置点 deck/log + summary、
  `hiz/diagnostics/` no-ESD 与节点检查、`baseline/` probe、
  `esd/` 四场景 deck/log/result + summary、`metal/` 新旧电阻 JSON、
  `scripts/` 生成器与 probe_runner 副本、`README.md`。
- 首轮错误归档：`results/ihp130/pad-hiz-esd-20261224/` **原样保留不删**
  （错误证据也是证据；其 `SHA256SUMS` 仍为
  `f6c1fafff641fc36f8336509d7f926781be6dc9ee888fe04311f7934b7ed88bc`）。
