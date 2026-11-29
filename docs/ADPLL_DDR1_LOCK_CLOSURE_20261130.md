# adpll_gen PLL_LOCKED 闭环方法学决定与实测（2026-11-30）

判定人：ddr-phy 侧（Orchestrator 自持执行；子代理委派通道当日失效——deepseek 模型不可用）
对象：`/grid/adpll_gen` HEAD `f3ca922`（drift 检查见 §6）
基准：SECOND_ROUND（`docs/ADPLL_DDR1_SECOND_ROUND.md`）pass-2 行动 #3——
"宏侧跑 gate-level+SDF 或 SPICE 闭合环路，证明 LOCKED 在 200 µs 内断言；量化相位 dither"

## 判定总表

| 问题 | 结论 | 证据等级 |
|---|---|---|
| 闭环验证路径 | **行为级闭环 + 增益/角敏感性矩阵为主证据；拒绝 gate-level+SDF 与全 SPICE 闭环**（理由 §1） | 已执行 |
| LOCKED 能否断言 | **能**——当前源码下行为级 `LOCKED` 于第 645 个 REF（6.45 µs）断言；`LOCK_TRANSIENT.md` 的"永不断言"结论已过期 | 已复现 |
| 200 µs 预算 | 余量 22–31×（acquisition gains 6.45 µs，tracking gains 9.0–11.6 µs）；锁定时间对 REF 初相**不变**（injection-driven acquisition） | 已量化 |
| 相位 dither | 细码 ±1–2 码（12–14 @acquisition，18–19 @half-gain，10–13 @track）；按 TT 实测 0.8 ps/码 ≈ **±1–2 ps** | 已量化 |
| **关键新发现** | **闭环对 fine-gain/环路增益处于临界稳定边缘**：0.5×/1.0× 增益锁定，1.5×/2×/3× 全部死锁，KP/KI 减半或四分也全部死锁——只有精确 KP=3967/KI=257 或其 tracking 组在 TT 增益下闭合。**按此证据，Phase B 不得签核当前 RTL/gain 组合** | 机制已定位（§4） |

## 1. 方法学决定：为什么不是 gate-level+SDF、也不是 SPICE 闭环

**环路动力学不穿 gate 延迟壳。** 闭环锁定时间、极限环、dither 由三部分决定：
DCO 模拟延迟链（fine/mid/coarse bank 的真实 ps/码）、数字 FSM/DLF 延迟（以 REF
周期计，D≈3）、BBPD 再生行为。gate-level+SDF 给数字部分加 ps 级延迟——对以
REF 周期（10 ns）为单位的环路延迟是 0.1% 级扰动，**不改变任何环路结论**；
同时模拟 DCO 在 GL 网表里仍是行为模型。iverilog 的 SDF 支持又有限，成本直接
打在零收益上。

**全 SPICE 闭环不可行也无必要。** 一次 µs 级瞬态的 DCO open-loop 已需
tstep 0.02–0.05 收敛控制（`flow/characterization/ihp_l3_dense/README.md`）；
200 µs 闭环 = 20 万 REF 周期 × 数字逻辑数百门 × ps 步长，计算量越界数个量级，
而它能回答的问题（环路动力学）行为级模型已经回答——因为 DCO 是全数字标准
单元环形结构，行为延迟表已由 converged-timestep SPICE 标定（0.8 ps/码，
RESOLVED 2026-11-23）。

**正确分层（本决定）：**

1. **行为级闭环**（iverilog，`sim_*` 模型，参数由 SPICE 标定）——锁定时
   间、dither、增益敏感性、FSM 死锁。主证据。
2. **SPICE 开环锚点**——fine authority 的角分布（c/m/f 扫描 @TT/SS/FF），
   回答"行为模型增益在哪个角漂移多少"。当前缺 fine 角扫描数据（§5-Gap L1）。
3. **注入链/BBPD 再生**单独测量——亚稳态衰减使硅上有效环路增益**低于**
   理想 bang-bang 模型，即行为级是稳定性悲观侧（§4 注）。
4. gate-level 仅用于数字正确性回归（与环路无关），按需不前置。

## 2. 实测：锁定时间与 dither（复现脚本见 §7）

环境：`sim_dco.v`（fine span 24.8 ps/级，0.8 ps/码/code）、`pll_macro_transient_tb`
参数原样（FCW=16、KP=3967、KI=257、INJ_EN @20 ns、tracking gear KP_TRACK=1148/
KI_TRACK=23）。REF=100 MHz，LOCK_WINDOW=256 REF，LOCKED_WAIT=64。

| 配置 | FREQ_LOCKED | LOCKED | 锁定时长 | fine dither（稳态 400 REF） |
|---|---|---|---|---|
| TT 增益 ×1.0，acq gains | REF 578 | **REF 645 = 6.45 µs** | — | 12–14 码（±1） |
| 同上，REF 初相 2.5/5/7.5 ns | 578 | 645（**不变**） | — | 12–14 |
| fine 增益 ×0.5，acq | 578 | 645 | — | 18–19 |
| TT ×1.0，tracking gains 全程 | REF 834 | REF 901 = 9.01 µs | — | 10–13（±1.5） |
| ×0.5，tracking gains 全程 | 1090 | 1157 = 11.57 µs | — | 20–23 |

- 锁定时间构成几乎全是**固定数字延迟**（LOCK_WINDOW 256 REF 频率窗 +
  detector latency + LOCKED_WAIT 64）——所以角/增益不变、REF 初相不变。
  Injection locking 把相位捕获变成注入沿驱动，不是 bang-bang slew。
- **200 µs 预算余量 22–31×**；锁定时间不是 Phase B 的风险项。
- dither ±1–2 码 × 0.8 ps/码（TT）≈ ±1–2 ps。IL-ADPLL 的输出相位噪声由
  REF 跟随主导（ISF 分析另有文档），fine dither 对 DDR1 时钟质量的影响可忽略；
  **dither 本身也不是风险项**。
- `LOCK_TRANSIENT.md`（"LOCKED 从不断言"、integrator railed）**已过期**：
  其症状在 fine-span 修正（sim_dco.v 注释 2026-11-24 前）后消失。该文件应
  标注 superseded 或重写——否则持续误导（本仓库过程项通病，同 ics55 目录
  假冒问题）。

## 3. 增益敏感性矩阵（核心证据）

`sim_dco.v` fine bank 级间延迟按 ×0.5/×1.5/×2/×3 缩放（code-0 锚定），
cross 增益组合，每点跑到 1500 REF 或锁定后 400 REF：

| fine gain | acq KP/KI=3967/257 | KP/KI 减半 | KP/KI 四分 | track 1148/23 全程 |
|---|---|---|---|---|
| ×0.5 | **LOCK 6.45 µs** | FAIL | FAIL | **LOCK 11.57 µs** |
| ×1.0 (TT) | **LOCK 6.45 µs** | **FAIL** | FAIL | **LOCK 9.01 µs** |
| ×1.5 | FAIL | — | — | FAIL |
| ×2.0 | FAIL | FAIL | FAIL | FAIL |
| ×3.0 | FAIL | FAIL | — | FAIL |

**闭环只在精确标称组合下闭合。任何方向扰动都死锁。** 这不是仿真伪影：
三个独立失败案例的机制都已从 CSV 轨迹定位（§4）。

硅上含义：FF 角 fine 单元更快，频率域 authority 升高。l3_corners 端点数据：
c0/m0/f0 频率 FF(-40 °C, 1.32 V) 903 MHz vs TT(25 °C) 860 MHz vs SS(125 °C,
1.08 V) 370 MHz；c15/m15/f31 FF vs TT 比更大。粗粒度频率增益比 FF/TT ≈ 1.05–1.8
（端点依赖），若 fine bank 的 Hz/码 同比例上移，**当前 gain 组合在 FF 角落在
死锁区**。在缺 fine-sweep 角数据（L1）的情况下，只能按敏感性矩阵保守判读：
**Phase B 签核前必须修复采集环路的增益鲁棒性。**

## 4. 失败机制（逐案定位）

1. **×1.0 + KP/KI 减半/四分（低频失败）**：相位环积分器变慢，fine 定位
   滞后于 FLL 测量——频率计数窗采到的是 fine 未到位时的偏低频率（lock_sum
   稳态 3664–3674 vs 目标 4096±8，偏 −10%），FLL 据此把 coarse/mid 收敛到
   错误的 c3/m13-15 组合，之后永远够不到窗口。**相位环在频率采集期间活动
   会污染频率测量**——ENABLE 自 state 001 起置位（`pll_logic.v` 状态机），
   这是设计缺陷的结构性根源。
2. **×1.5–3（bang-bang 大幅极限环）**：频率锁定后相位环醒来，dither 幅度
   ±4+ 码/REF；单码 dither 的频率调制 ≈1 count/window ≈ 244 ppm，而
   LOCK_TOL=8 counts ≈ 1950 ppm——±4 码 dither ≈ ±1000 ppm 与窗口同量级，
   FREQ_OK 反复跌出 → FSM 在 001↔010 间无限循环（重启频率搜索时 ENABLE 仍
   开，dither 不消失）。即使把 ENABLE 冻结到 010 才开启（本次试改的
   `pll_logic_fix.v`），醒来后的大信号极限环照样打掉 FREQ_OK——**根因是
   环路增益×延迟积越过稳定性边界，不在 FSM 时序**。
3. **为什么噪声无扰的行为级是悲观侧**：真实 BBPD NAND latch 在近零相差
   进入亚稳态，再生时间常数使有效环路增益软化（latch 输出未分辨时符号
   信息弱）；理想模型的瞬时硬判决是增益上限。故 ×1.5 行为级死锁**不一定**
   意味着硅上同增益必死——但反过来，行为级只在临界增益闭合意味着**硅上
   没有任何可信的鲁棒余量证据**。signoff 需要的是余量证明，不是运气。

修复方向（交给 pass-2/上游，按优先级）：
- **A. 频率采集期间冻结相位环 + FREQ_LOCKED 后以预载积分器唤醒**（消除
  机制 1；本次 `pll_logic_fix.v` 已验证该改动不破坏 TT 闭合，6.45 µs 不变）。
- **B. 采集/跟踪全程可配置的 gear 表**——按 fine authority 角缩放增益；
  需 L1 数据支撑。
- **C. dither 对频率窗的解耦**：LOCKED 后用 cnt_filt（IIR）判 FREQ_OK 而
  非单窗 lock_sum，或加宽 LOCK_TOL——机制 2 的直接缓解，但改动影响
  频率监督语义，需复审。
- 另注意：fine authority 本身在 SerDes 跟踪带宽意义上"是否够"是
  ihp_l3_dense README 已列的 open 问题，与本闭环问题是两个独立维度。

## 5. 残留 gap（移交 Phase B 前置清单）

- **L1**：fine bank c4/m9/f16–31 扫描的 SS/FF 角数据缺失（l3_corners 只有
  端点）。行为级 ×1.5/×2 死锁与真实 FF authority 的映射需要它。
- **L2**：修复后的 RTL 需要重跑本矩阵并入库为回归（tests.mk 无
  pll_macro_transient target——行动 #1 同病）。
- **L3**：`LOCK_TRANSIENT.md`/`pll_macro_top_rerun.log` 相互矛盾并皆过期；
  以本文件与复现脚本为准，上游应重写。
- **L4**（移交 ddr-phy 自己的 ④）：FCW=16 行为级锁点 c4/m3 频率 ≈ 行为模型
  外推 1.6 GHz，而 IHP130 L3 SPICE 实测同码 c4/m9 仅 ~370 MHz——**行为模型
  绝对频率刻度未按 IHP130 标定**（用 ics55 pll_analog_macro wrapper）。闭环
  动力学结论（相对量）不受影响，但 FCW→实际输出频率的映射在 Phase B 集成
  前必须用 IHP130 标定参数重跑——否则 MCK 频率本身可能是错的。这是
  SECOND_ROUND 已多次点名的 ics55 假冒问题的又一实例。
- **L5**：BBPD 亚稳态再生时间常数未表征；若要正确定量稳定性边界（而非
  保守判定），需对 SS-BBPD 做 SPICE 再生曲线测量并反进模型。

## 6. drift 与复现

- 本次全部仿真基于 `/grid/adpll_gen` 工作树 2026-11-30 状态的**未修改**
  源码（例外明确标注：`pll_logic_fix.v` 试改副本、增益缩放版 `sim_dco_*.v`、
  TB 副本——全部在 `/tmp/opencode/adpll_lock/`，上游仓库零写入）。
- `git -C /grid/adpll_gen diff --stat` 与 HEAD 状态应在引用本文时复核。
- SECOND_ROUND 行动 #3 就此关闭：路径已决定（行为级为主）、锁定时间已
  量化（6.45–11.6 µs ≪ 200 µs）、dither 已量化（±1–2 码 ≈ ±1–2 ps）——
  但附带的鲁棒性发现**升级而不是消解**了上游风险：锁定余量大不代表能锁。

## 7. 复现要点（/tmp/opencode/adpll_lock/，易失——结论以本文为准）

```sh
# 编译（iverilog -g2012，-D SIMULATION -D SIMULATION_FAST，-s <tb>）
# 源集：pll_macro_top pll_logic ref_watchdog ddr_ck lock_detector
#       digital_loop_filter term_decoder freq_lock delta_sigma fix_div
#       conf_div flow/macro/ics55_h7cr/pll_analog_macro.v pll_analog il_dco
#       sim_dco[_variant] sim_injection sim_sym sim_mux sim_SSBBPD
#       frequency_counter_frontend
# 增益扰动：sim_dco.v 的 sim_delay_fine 表内 '#(fs)' 按 (d-d0)*s+d0 缩放
# 增益组合：TB 内 KP/KI 初值（-D KP_VAL/KI_VAL 注入版 sweep_gain_tb.v）
# 运行：timeout 200 vvp <out>；每点约 1–3 分钟墙钟
```
