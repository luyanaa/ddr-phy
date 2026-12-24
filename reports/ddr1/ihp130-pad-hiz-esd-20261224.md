# IHP130 SSTL-2 DQ pad — power-up Hi-Z leakage and ESD SPICE stress (2026-12-24)

分支 `ddr1-ihp130`（起点 `c1a7457`）。两份证据合并归档，目的是关闭
`docs/ESD_STRESS_PLAN.md`、capability G1 中的 powerup Hi-Z 缺口，并给出
ESD 路径的 SPICE 级一致性评估（**不是资格/签核**）。

- 最终 PEX deck：`results/ihp130/sstl2-dq-route-eco/sstl2_dq_pex.spice`
  （SHA256 `5e25233331447331e9b62bdb09d9d57b7498a15657a092e3366fd4cc66618e35`）
- 原始数据/脚本/日志：`results/ihp130/pad-hiz-esd-20261224/`
  （gitignored，持久；`SHA256SUMS` 覆盖 115 个文件，自身 SHA256
  `f6c1fafff641fc36f8336509d7f926781be6dc9ee888fe04311f7934b7ed88bc`）
- 仿真器：ngspice 44.2 + IHP SG13G2 CIEL `89d42ee6...` 的 OSDI
  PSP103/r3_cmc/mosvar 模型；PDK device card 与 deck 注释见 §2.1。

## 结论摘要

1. **Power-up Hi-Z（PU_OK=0）：SPICE 级通过。** OE=0 与 OE=1 两种状态下
   PAD 漏电几乎完全相同（最大差 ≤0.16 nA @ ss_low），证明 PU_OK=0 的关断
   优先于 OE 驱动请求。最坏 PAD 漏电 **3.323 nA @ ss_low/125 °C/VDDIO=2.3 V、
   PAD=0 V**；tt 0.119 nA、ff_high 0.152 nA；高 rail 端 ss_low 0.466 nA。
   泄漏路径经诊断是**关断输出级 PMOS 亚阈漏电**主导（移除两颗 ESD 二极管后
   ss_low/PAD=0 仅从 3.3234 nA 变到 3.3195 nA，ESD 结仅贡献 ~3.9 pA）；
   并非先前预期的 ESD 结反偏漏电主导。ss_low 最坏值约 3.3× 1 nA 参考、
   ~11.6× gf180 ss_low 参考（0.286 nA），但仍为 nA 量级，已在 §1.3 如实说明。
2. **ESD SPICE 应力（2 kV HBM 波形、1.5 kΩ）：三条路径都不能把钳位压到
   HV 器件 3.3 V 额定以内，且 VDDIO→VSSIO 没有专用电源钳位。** 外部端口
   钳位：PAD→VDDIO / PAD→VSSIO(VDDIO 接地) 的 PAD 峰值 ~29.25 V；
   PAD→VSSIO(VDDIO 浮空) PAD 峰值 ~35.55 V（VDDIO 被抬到 18.81 V）；
   VDDIO→VSSIO 的 VDDIO 峰值 ~30.49 V。内部紧凑模型结在 ~10–11 V 附近
   进入反向击穿（`dsub_2kv_mod` BV=10 V；`diodevdd/vss_mod` BV=11.81/11.28 V），
   金属+二极管串联电阻在 ~1.31 A 下产生数十伏压降；这些电压远超 3.3 V
   HV 管额定，也远超模型中保守的结触发电压。**`esd_verified` 保持 false。**
3. **标志更新**：`backends/ihp130.yaml` 的 `powerup_hiz_verified` 翻
   **true**（有最终 PEX deck 的 tran 证据与路径标注；见 §1）；`esd_verified`
   保持 **false**（无 TLP/HBM 硅数据 + 本次 SPICE 应力显示钳位不足）。
   `generator/check_capabilities.py` 已重跑，总判决仍 **NO_GO**，
   open gates 仍 `G1,G4,G6`（G1 残余项仅剩 ESD/TLP）。

---

## 1. Power-up Hi-Z 漏电测试

### 1.1 方法

- 脚本：`generator/char_ihp130_hiz.py`（归档副本在
  `results/ihp130/pad-hiz-esd-20261224/scripts/`）。
- 被测对象：最终 PEX deck 的 `ihp130_sstl2_dq` 子电路；端口按
  `OUT OE IN PAD VREF PU_OK VDD VSS VDDIO VSSIO` 连接。
- 扫描条件：PU_OK=0；`VDD=1.2/1.08/1.32 V`、`VDDIO=2.5/2.3/2.7 V`
  对应 tt/ss_low/ff_high；温度 27/125/-40 °C；MOS 角 mos_tt/mos_ss/mos_ff、
  电阻角 res_typ/wcs/bcs；`OE=0`（Hi-Z）与 `OE=1`（驱动使能请求，core 域
  1.2 V 高电平）各测一遍。
- PAD 电压：固定偏置，每角 5 点 `0, 0.20, 0.46, 0.80, 1.0 × VDDIO`
  （tt/VDDIO=2.5 V 即 0/0.5/1.15/2.0/2.5 V；ss_low 为 0/0.46/1.058/1.84/2.30 V；
  ff_high 为 0/0.54/1.242/2.16/2.70 V，保证 PAD 不越出本角 I/O rail）。
- 载具：**constant-bias transient**，不是 DC sweep。原因：最终分布式 RC
  PEX 网表在 ss_low 的 DC 工作台已知脆弱；另外一次 PWL 连扫 5 点的试验显示
  大 RC 网络在阶跃后有数百 ns 松弛尾（例如 tt 0.5 V 阶跃后在 50–59 ns 仍显示
  −9 nA 级的位移电流，而恒定偏置下稳定值为 +0.0845 nA），故每个 PAD 点
  单独用恒定电压源起算，`tran 0.2n 20n 0 0.5n`，在 10 ns 与 19 ns 两次采样
  `i(vpad)`。所有点的 early/late 差值 ≤ 8e-6 nA（除个别 1e-7 nA），平台已稳。
- 测试台细节：`VPAD pad 0 <VDC>` 直接驱动 PAD，电流即 `i(vpad)`（无需串联
  0 V 取样源；串联理想源会让该 ngspice/OSDI 构建的时间步长塌缩）。`CIN in 0 30f`
  保留接收输出负载；输入端口 `OUT/OE/VREF/PU_OK` 为理想源，`VSS/VSSIO=0`。
  另注意一个 ngspice/OSDI 初始工作点毛病：把 `CIN` 放在子电路实例前会产生
  奇异矩阵；脚本已把共享域无源件放在实例之后（不影响电路方程）。
- 基线功能对照：见 §1.4。

### 1.2 结果（`i(vpad)` 绝对值，nA；带符号原值见 summary.json）

| 角点 | VDDIO | OE | 0 V | 点1 | 点2 | 点3 | VDDIO |
|---|---|---|---|---|---|---|---|
| ss_low (125 °C, mos_ss/wcs) | 2.30 V | 0 | **3.323** (0 V) | **2.820** (0.460 V) | **2.388** (1.058 V) | **1.754** (1.840 V) | **0.466** (2.300 V) |
| ss_low | 2.30 V | 1 | 3.323 | 2.820 | 2.388 | 1.754 | 0.466 |
| tt (27 °C, mos_tt/typ) | 2.50 V | 0 | 0.1190 (0 V) | 0.08452 (0.500 V) | 0.04402 (1.150 V) | 0.008586 (2.000 V) | 0.04938 (2.500 V) |
| tt | 2.50 V | 1 | 0.1190 | 0.08454 | 0.04404 | 0.008569 | 0.04937 |
| ff_high (-40 °C, mos_ff/bcs) | 2.70 V | 0 | 0.1521 (0 V) | 0.08490 (0.540 V) | 0.03789 (1.242 V) | 0.01609 (2.160 V) | 0.04808 (2.700 V) |
| ff_high | 2.70 V | 1 | 0.1521 | 0.08491 | 0.03791 | 0.01607 | 0.04806 |

- OE=0 与 OE=1 最大差：ss_low 0.16 pA、tt 0.017 pA、ff_high 0.023 pA
  → PU_OK=0 时输出级在两种 OE 状态下都保持关断（PG≈VDDIO、NG≈VSSIO，
  DRIVER≈0 V，见 §1.3 节点检查）。
- 最坏值：**3.323 nA @ ss_low, PAD=0 V**（绝对值；带符号为 +3.323 nA）。
  高 rail 端最坏 0.466 nA @ ss_low, PAD=VDDIO。tt/ff_high 全点 ≤0.153 nA。
  与 gf180 参考（tt 0.146 nA / ss/125 °C 0.286 nA / ff −40 °C 0.154 nA）比：
  tt、ff_high 同量级；**ss_low 高约 11.6×，超出“≤1 nA 级”参考约 3.3×**，
  但仍是 nA 级（不是 µA 级失效），且原因已定位（§1.3）。

### 1.3 漏电路径分析

在 ss_low、PAD=0 V、OE=0 下测得内部节点（19 ns）：
`PG=2.2998 V (≈VDDIO)`、`NG=2.7e-4 V (≈VSSIO)`、`DRIVER=1.7e-7 V`、
`P1=2.7e-4 V`、`N_B=2.2997 V`，即 PMOS 输出管 `XDRVH`（w=400 µm）
栅源电压 ≈0、源漏电压 ≈2.3 V 处于关断；漏极经 `XRDRIVER`（rppd）
连到 PAD=0。NMOS 输出管此时 Vds≈0。因此 PAD=0 的 +3.32 nA 是从 VDDIO
经关断 PMOS 沟道/漏结流入 PAD 的亚阈/结漏电。

为区分 ESD 结贡献，在归档的 `hiz/diagnostics/no_esd/` 中从同一 PEX
deck 删除 `XDH`/`XDL` 后复跑（`rshunt=1e15` 仅用于保持浮空金属岛矩阵
非奇异）：

| 条件 | 完整 deck `i(vpad)` @19 ns | 删 XDH/XDL | ESD 结贡献 |
|---|---|---|---|
| ss_low, OE=0, PAD=0 V | 3.3234 nA | 3.3195 nA | ~3.9 pA (0.12 %) |
| ss_low, OE=0, PAD=2.3 V | −0.4664 nA | −0.4603 nA | ~6.1 pA (1.3 %) |
| tt, OE=0, PAD=0 V | 0.1190 nA | 0.1165 nA | ~2.5 pA (2.1 %) |
| tt, OE=0, PAD=2.5 V | −0.04938 nA | −0.04691 nA | ~2.5 pA (5.0 %) |

结论：**原生 ESD 结反偏漏电只占 pA 级**，不是 ss_low 3.32 nA 的主因；
主因是 400 µm HV PMOS 输出级在 ss/125 °C 下的关断亚阈漏电（工艺角/
温度依赖极强：ss_low 是 tt 的 ~28×，ff_high 只有 0.15 nA）。这是
设计参数（输出管宽度）与工艺角的结果，不是测试台或 ESD 结异常。

### 1.4 PU_OK=1 正常功能对照（基线）

在 `baseline/` 用 `tools/ihp130_pex/probe_runner.py` 对同一最终 PEX deck
复跑 ss_low 基线（PU_OK 在 TX/RX 测量窗口内为高，VTT=VREF；完整日志和
`probe_result.json` 已归档）：

| 指标 | 本次基线复跑 | 归档 raw `pex_ss_low.json`（VTT+40 mV） |
|---|---|---|
| tx_rise / tx_fall | 1.976 / 2.029 ns | 1.865 / 2.201 ns |
| rx_rise / rx_fall | 1.615 / 1.967 ns | 1.615 / 1.967 ns |
| tx_low / tx_high | 0.790 / 1.500 V | 0.819 / 1.529 V |

本次复跑仍过 SSTL-2 硬电平窗（VOH ≥1.46 V、VOL ≤0.84 V；RX 功能正常），
延迟超过已退役 1.5 ns 参考仅属信息性 watch。与 2026-11-30 closure 报告
正文表格的 ss_low 数值（1.77/1.89 ns、0.632/1.671 V）存在差异；本次
rx 与归档 `pex_ss_low.json` 完全一致（1.6148/1.9674 ns），tx 差异与
VTT offset/版本记录有关，作为文档一致性残留项列在 §4（不影响 PU_OK=0
的 Hi-Z 判定）。另外 `probe_runner.py` 拼装 `.meas` 时在 body 与 probe
之间少一个换行，导致 `rx_level_max` 等个别探针解析为 null；本次只取
tx/rx 主指标，该工具小缺陷已在归档原样保留。

---

## 2. ESD SPICE 应力评估（证据级，非资格）

### 2.1 PEX deck 里的 ESD 结盘点

PEX deck 头部注明：“Native ESD junctions are compact models at the six
physically extracted terminals.” 实际 deck 中只有两颗 PDK 3 端 ESD 单元
（第 5965–5966 行）：

```spice
XDH DH_VDDIO DH_PAD DH_VSSIO diodevdd_2kv
XDL DL_VDDIO DL_PAD DH_VSSIO diodevss_2kv
```

器件卡 `libs.tech/ngspice/models/sg13g2_esd.lib`（CIEL `89d42ee6...`）：

| 实例 | 子电路 | 几何参数（单元默认） | 器件模型与关键参数 |
|---|---|---|---|
| `XDH` | `diodevdd_2kv`（VDD/PAD/VSS） | 主二极管 area=35, pj=58.08, m=1；衬底二极管 sub_A=224.9559, sub_P=81.12, m=1 | 主 `diodevdd_mod`: is=4.911e-19, rs=289.6, n=1.04, isr=5.422e-15, ikf=10m, cj0=8.716e-16, m=0.3294, vj=0.6621, **bv=11.81 V**, ibv=4.744e-16；衬底 `dsub_2kv_mod`: is=1.7e-16, rs=4.759, ikf=10m, cj=99.77e-18, vj=0.4547, **bv=10 V**, ibv=1e-19 |
| `XDL` | `diodevss_2kv`（VDD/PAD/VSS） | 主二极管 area=35, pj=58.08, m=1；衬底二极管 sub_A=224.9559, sub_P=81.12, m=1 | 主 `diodevss_mod`: is=9.017e-19, rs=200, n=1.03, isr=3.776e-15, ikf=1.754e-4, cj0=9.42e-16, m=0.3012, vj=0.6684, **bv=11.28 V**, ibv=1e-9, nbv=1.324；衬底同为 `dsub_2kv_mod`（bv=10 V） |

- 连接关系：`XDH` 主二极管 PAD→VDDIO（PAD 为阳极、VDDIO 为阴极）；
  `XDL` 主二极管 VSSIO→PAD（VSSIO 为阳极、PAD 为阴极）；两颗单元各自
  内嵌一只 `dsub_2kv` 从 VSSIO 到 VDDIO（阳极为 VSS、阴极为 VDD）。
  因此 VDDIO→VSSIO 方向**没有正向并联钳位二极管**，只有两颗反偏衬底
  二极管（阴极在 VDDIO）；正向导通只能靠它们进入反向击穿（BV=10 V）。
- 版图位置（`results/ihp130/sstl2-dq-route-eco/layout_metadata.json`
  的 `device_boxes_nm`，pad macro bbox 106.06 × 204.46 µm）：`XESDHI`
  框 (0.00,149.01)–(13.06,186.06) µm，`XESDLO` 框
  (15.46,149.01)–(28.52,186.06) µm；这是生成器 row 的布置框（含连接），
  不是结面积；结面积以 device card 的 area=35/sub_A=224.9559 为准。
- 从金属网络提取的 ESD 路径小信号线电阻（`metal_metrics.log`，不含结）：
  正向 `PAD→DH_PAD 25.442 Ω + DH_VDDIO→VDDIO 25.513 Ω = 50.956 Ω`；
  负向 `VSSIO→DH_VSSIO 4.140 Ω + DL_PAD→PAD 24.751 Ω = 28.891 Ω`。
  这些是随后钳位电压被抬高的直接原因之一。

### 2.2 应力方法与收敛性

- 脚本：`generator/char_ihp130_esd.py`（归档副本同前）。
- HBM 波形：PWL 电压源 0→2000 V 线性上升 10 ns，随后
  `2000·exp(-(t−10ns)/150ns)` 衰减，串联 `R_HBM=1.5 kΩ` 到应力端；
  即 2 kV/1.5 kΩ Thevenin 等效（短路峰值电流 1.333 A）。这是任务允许的
  分段线性 HBM 逼近，不是完整 100 pF 电容+封装寄生网络。
- 条件：tt、27 °C、VDDIO=2.5 V（ESD 评估取标称角；未做角点扫描）；
  未应力端口接 0 V。场景：
  1. `pad_to_vssio_floating`：PAD 应力，VSSIO=0，**VDDIO 浮空**（真实
     pin-to-pin 时应由片内电源钳位把它拉回 VSSIO，本测试正是检查钳位）。
  2. `pad_to_vssio_vddio_gnd`：PAD 应力，VDDIO 与 VSSIO 均 0 V
     （外部把 VDDIO 短到地时，只测上二极管）。
  3. `pad_to_vddio`：PAD 应力，VDDIO=0、VSSIO=0。
  4. `vddio_to_vssio`：VDDIO 应力，VSSIO=0，PAD 及其余端口 0 V。
- 时间窗 0–100 ns；采样 5/10/14/20/50/100 ns，并记录各节点 max/min。
- **收敛性如实记录**：默认 ngspice 容差在二极管击穿拐点附近会
  `Timestep too small`；最终使用
  `.options klu method=gear maxord=2 reltol=1e-2 abstol=1e-9 vntol=1e-4 itl4=100`。
  以默认/较紧容差在 80 ns 窗对照时得到同一 `PAD max 29.2549 V`（差
  <1 mV），说明数值松弛没有改变钳位结论。把 `pad_to_vddio` 延长到
  400 ns 仍会在约 155 ns 因紧凑模型击穿拐点/节点 `vdd#branch` 时间步
  塌缩而中止；该失败 deck/log 归档在 `esd/convergence_400ns_abort/`。
  100 ns 窗已覆盖 HBM 峰值及衰减至约 0.55 倍峰值电流的部分。

### 2.3 仿真结果

峰值电流 `|i(VHBM)|` 约 1.31–1.314 A（对 1.5 kΩ 串联源合理），各场景
外部端口与内部 ESD 端子峰值：

| 场景 | `|I_HBM|max` | 外部应力端 max | 内部提取端 max (V) | 观察 |
|---|---|---|---|---|
| `pad_to_vssio_floating` | 1.310 A | PAD **35.547**, VDDIO **18.814** | DH_PAD 21.333, DH_VDDIO 15.931, DH_VSSIO 5.130, DL_PAD 20.417, DL_VDDIO 15.870 | 无电源钳位；VDDIO 被上二极管抬到 18.8 V；`DH_VDDIO−DH_VSSIO≈10.80 V`，衬底 `dsub_2kv` 已进入 BV=10 V 反向击穿 |
| `pad_to_vssio_vddio_gnd` | 1.314 A | PAD **29.255**, VDDIO 0 | DH_PAD 16.761, DH_VDDIO 11.897, DH_VSSIO 1.977, DL_PAD 16.676, DL_VDDIO 1.313 | 上二极管正偏导通，但 50.9 Ω 级路径+模型串联电阻在 1.31 A 下产生 ~29 V 压降；内部 DH_VDDIO 11.9 V 已高于 3.3 V 额定，且接近/触及衬底结 BV |
| `pad_to_vddio` | 1.314 A | PAD **29.255**, VDDIO 0 | 同上（与 VDDIO 接地场景完全相同） | 同上；二极管结压降（DH_PAD−DH_VDDIO）峰值 **4.864 V**，远不再是 ~1 V 级 |
| `vddio_to_vssio` | 1.313 A | VDDIO **30.489**, VSSIO 0 | DL_VDDIO 14.519, DH_VDDIO 14.522, DH_VSSIO 3.728, DL_PAD 2.224, DH_PAD 1.396 | 无专用 rail clamp；仅衬底二极管反向击穿（`DH_VDDIO−DH_VSSIO≈10.79 V > BV=10 V`）+金属压降，外部 VDDIO 仍 ~30 V |

时间波形摘要（10 ns 峰值附近与 50/100 ns 衰减，详见各
`esd/<scenario>/result.json` 的 `samples_v` / `samples_i_a`）：

| 场景 | t=10 ns (I, PAD, VDDIO) | t=50 ns | t=100 ns |
|---|---|---|---|
| `pad_to_vssio_floating` | −1.310 A, 35.55 V, 18.81 V | −1.001 A, 30.01 V, 16.94 V | −0.715 A, 24.85 V, 15.20 V |
| `pad_to_vddio` / `pad_to_vssio_vddio_gnd` | −1.314 A, 29.25 V, 0 V | −1.005 A, 23.86 V, 0 V | −0.719 A, 18.86 V, 0 V |
| `vddio_to_vssio` | −1.313 A, VDDIO 30.19 V | −1.003 A, VDDIO 28.09 V | −0.716 A, VDDIO 23.98 V |

### 2.4 对三项检查的回答

- **(a) 触发/钳位是否超过 HV 管栅氧/漏结额定？** 是。焊盘/电源端口在
  2 kV HBM 峰值被抬到 **29–36 V**，内部 ESD 提取节点 10–21 V；被保护
  HV 器件额定 Vds 仅 3.3 V（核心 LV 器件更低）。即使按最乐观的内部
  结击穿触发点，`dsub_2kv` BV=10 V 本身也高于 3.3 V 额定，更不用说
  外部端口电压。
- **(b) 路径导通后钳位电压是否低于被保护器件极限？** 否。所有导通路径
  的端口钳位都 >29 V，远超 3.3 V；`PAD→VDDIO` 主二极管在 1.31 A 下
  自身端压也 ~4.86 V（模型 rs 与金属串联电阻叠加），单管压降都已超过
  HV 栅氧额定。原因是 ESD 路径金属电阻（小信号 29–51 Ω 量级）与
  `diodevdd/vss_mod` 的 rs=200–289.6（按面积缩放）在 ~1.3 A 下共同
  产生数十伏 IR drop，而对外 2 kV/1.5 kΩ 源仍能维持 ~1.3 A。
- **(c) VDDIO→VSSIO 电源 clamp 是否缺失？** **缺失。** 单个 pad 单元
  没有独立的电源钳位器件；deck 中只有两颗 ESD 单元内嵌的 `dsub_2kv`
  反偏二极管（阳极 VSSIO、阴极 VDDIO，BV=10 V）。正向 VDDIO→VSSIO
  应力只能等到内部衬底二极管反向击穿才导通，外部 VDDIO 被抬到
  ~30.5 V。这是 **pad-ring / 共享 rail clamp 级缺口**（schematic 头也
  写明“A separately validated rail clamp is a pad-ring obligation”）。

### 2.5 局限声明（必须与结果一起引用）

- **BSIM/紧凑模型不描述 snapback 和二次击穿**；本次只检查了给定紧凑
  模型下的正向导通/反向击穿拐点与钳位电平一致性，不能推断 TLP It2/Vh、
  HBM/CDM 真实失效等级或 latch-up 行为。
- `diodevdd_2kv`/`diodevss_2kv` 中的 “2kv” 是 **PDK 单元名，不是已测
  HBM 等级**；无任何硅 TLP/HBM 数据。`esd_verified` 保持 false。
- 2 kV 下提取路径把节点电压抬到 10–36 V，已超出 3.3 V 紧凑模型的正常
  工作区；模型在击穿拐点（`ibv` 极小、极陡）附近数值极硬，400 ns 延伸
  仿真发生时间步塌缩（归档于 `esd/convergence_400ns_abort/`）。因此
  本结果的可信结论是**“按现有 PEX 与紧凑模型，钳位量级明显不达标/
  缺 rail clamp”**，不是对真实器件失效阈值的预测。
- 应力只取 tt/27 °C 角、0–100 ns 窗、单脉冲；未做角点扫描、多脉冲、
  CDM 或片上电源网络耦合。

---

## 3. 能力标志与报告更新

- `backends/ihp130.yaml`：
  - `pad.powerup_hiz_verified` 由 false → **true**。依据：最终 PEX deck 上
    PU_OK=0 在 OE=0/1 均关断输出；PAD 漏电 0.119–3.323 nA（nA 量级，
    路径已定位并量化 ESD 贡献 pA）。证据注释已写明 ss_low 最坏值超出
    gf180 参考/1 nA 级 3.3× 的事实，避免把它说成优于 gf180。
  - `pad.esd_verified` 保持 **false**；`esd_basis` 与 `notes` 更新为 ESD/
    TLP 仍是 G1 唯一残余 blocker，并记录本次 SPICE 应力钳位不足。
  - `pad.evidence` 增加 `hiz_esd` 报告路径与 `hiz_esd_raw` 原始归档路径；
    `allowed_claims` 增加一条范围严格限定的 PU_OK=0 实测声明
    （不含 tapeout/signoff/silicon/ready for production 等禁用词）。
- `generator/check_capabilities.py` 已重跑：全部 backend 仍
  `NO_GO` / `generic_sim SIM_ONLY`，ihp130 open gates 仍
  `G1, G4, G6`；`reports/capability_report.md/json` 已重生成。
- git 提交只含任务文件：新增 `generator/char_ihp130_hiz.py`、
  `generator/char_ihp130_esd.py`、本报告；修改
  `backends/ihp130.yaml`、`reports/capability_report.md`、
  `reports/capability_report.json`。未动他人未提交改动。

## 4. 残留问题

1. **ESD 钳位/电源 clamp**：当前 pad 单元 ESD 金属路径电阻大（正向
   50.956 Ω、负向 28.891 Ω 小信号）且无专用 VDDIO→VSSIO rail clamp；
   2 kV HBM 下端口钳位 29–36 V、超 HV 3.3 V 额定 9–11×。需要 pad-ring
   级共享 rail clamp + 更宽/更短 ESD 金属连接（或重新评估 2 kV 目标与
   单元选型），并由 TLP/HBM 实测确认；本任务不签核 ESD。
2. **ss_low Hi-Z 漏电 3.323 nA**：高于 1 nA 开发参考/gf180 ss_low
   0.286 nA；主因 400 µm 输出 PMOS 亚阈漏电（非 ESD）。若产品对 ss/125 °C
   的 Hi-Z 漏电有更严硬指标，需要重新评估输出管尺寸/器件选型或工艺角
   预算；当前作为 nA 级实测证据记录。
3. **数值/文档**：
   - ESD 400 ns 长窗在紧凑模型击穿拐点时间步塌缩；100 ns 窗 + 松弛容差
     是本次可用载具，结果与 80 ns 默认容差对照一致。
   - `tools/ihp130_pex/probe_runner.py` 拼装 `.meas` 缺少换行，导致
     `rx_level_max` 等少量探针为 null；不影响 tx/rx 主指标。
   - 本次 ss_low 基线复跑数额与 closure 报告正文表格存在差异（尽管
     都过 SSTL-2 硬电平窗，且 rx 与归档 `pex_ss_low.json` 一致）；建议
     后续核对报告表与归档 deck/VTT offset 的一致性。
   - `ss_low` 的 DC 工作台脆弱性仍然存在，本任务全部使用 tran-only 载具。
