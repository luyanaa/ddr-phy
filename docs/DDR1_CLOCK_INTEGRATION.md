# DDR1 时钟链集成（G5）——ddr-phy 侧接口与验证（2026-11-30）

对象：`rtl/ddr1_clocked_top.sv` + `tb/tb_ddr1_clocked_loop.sv` + `sim/ddr1_clocked.sh`
上游：`/grid/adpll_gen` `DDR1_CLOCK_TOP`（HEAD `f3ca922`，只读使用）
关闭项：SECOND_ROUND G5（时钟链集成零连线）、G6（SYS_CLK 语义）
状态：**Phase A 已验证可用；Phase B 行为级集成通过、生产签核仍阻塞于上游 PLL 控制架构修复。**

## 0. 总结

| 项 | 状态 | 证据 |
|---|---|---|
| Phase A（BYPASS=1 板级时钟）集成 | **PASS**：tt/ss 两 pad profile × CK 10/11/12 ns × tDQSCK ±750 ps 三角，共 18 个 loop 点全过；旁路锁 145 ns；PLL 掉线不影响时钟/数据 | §3 |
| Phase B（片上 MCK 路径）集成 | **行为级 PASS**（非签核）：行为 DLL 锁定 348 ns，loop 过，PLL-loss 失败关闭 + ERR + 复位 + 重锁序列过 | §3 |
| `PHY_LOCKED` 消费 | 集成进 `phy_ready` 门控 + `rst_core = rst \| CLK_ERR` 核心复位策略 | §2.3 |
| 生产阻塞 | 上游 ADPLL 在 FCW=3/300 MHz 无持久锁定（`ADPLL_DDR1_FCW3_CLOSURE_20261130.md`）；Phase B 签核须等其控制架构修复 | — |

## 1. 接口（ddr1_clocked_top）

时钟链控制面：

| 信号 | 方向 | 说明 |
|---|---|---|
| `mck_in` | in | 300 MHz 主时钟（Phase B 源；Phase A 可空闲——但建议保持运行，见 §4 注） |
| `pll_locked` | in | 上游 ADPLL 锁定状态（Phase A 下被忽略，可常高/常低） |
| `ext_ck/ext_ck90/ext_sys_clk` | in | Phase A 板级时钟，相位关系要求见 §2.1 |
| `bypass` | in | 1=板级时钟直通。**只在 RST 期间 commit**（上游 BLOCKER 8c）；RST 外改变被忽略 |
| `trim_sel[1:0]` | in | corner strap 0=TT/1=SS/2=FF（`TRIM_STRAP_EN=1` 才生效；G7 strap 来源未定） |
| `rst` | in | async 高有效，同时是时钟链与核心的复位源 |
| `phy_locked` | out | 时钟链输出有效（bypass: EXT 时钟存在性 debounce；on-chip: 全链合格锁存） |
| `clk_err` | out | sticky 时钟链错误（只能被 `rst` 清除） |
| `clk_dbg[15:0]` | out | 上游 DBG 直通（[15]lock [14]err [13]bypass [11]dll_locked [10]dll_err [7:0]dll_code） |

其余 Native/pad/status 端口与 `ddr1_ihp130_io` 一致。`BYPASS_EN` 未再暴露——上游声明了该参数但从未使用（bypass mux 无条件存在）。

## 2. 集成语义

### 2.1 Phase A 板级时钟要求（板级/测试机责任）

`ddr1_phy` 的相位假设（与旧 loop 回归一致）：

- `EXT_CK`：100 MHz（生产），仿真扫 10/11/12 ns；占空比 45–55%。
- `EXT_CK90` = `EXT_CK` 滞后 T/4 ±0.2 ns（目标 ±0.1 ns）。
- `EXT_SYS_CLK` = `EXT_CK/2`，**上升沿与 CK 上升沿对齐**——`ddr1_phy` 以 sys_clk 电平作 DFI 相位选择器（`sys_clk` 高 = phase-0 数据拍），misaligned SYS 直接错位全部写拍。

### 2.2 时钟启动/切换

- bypass commit 窗口 = RST 断言期。切换 Phase A↔B 必须过 RST。
- 输出门控 fail-closed：lock/blatch 前三路输出停低；首个输出脉冲全宽（上游 BLOCKER 7/8 已测）。
- `phy_locked` 时间：旁路 ~145 ns（8×EXT_SYS debounce）；片上行为级 ~348 ns。均远低于 200 µs 验收要求。

### 2.3 时钟失效语义（集成策略，写在 rtl header）

时钟链 fail-closed 失锁 = 三路时钟停低 = 核心逻辑冻结（时钟驱动的逻辑无法在时钟停止时自救）。策略：

1. `rst_core = rst | clk_err` 只进核心（**不回灌时钟链 RST**——ERR 在链内是 sticky-until-RST，回灌构成振荡环）。
2. `phy_ready` 与 `phy_locked` 相与：native 接口在时钟链无效期间不接受/不宣告完成。
3. sticky ERR 后即使 PLL 恢复输出也保持停低，唯一恢复路径是外部 RST（重初始化）。
4. 无 ERR 的 `phy_locked` 丢失（Phase A 下 EXT 时钟停止）冻结核心于原状态——在途数据丢失，系统级按 fatal 处理。

### 2.4 G6 澄清（SYS_CLK 语义关闭）

50 MHz SYS_CLK **就是** DQS 线/训练/控制器的 sys 域时钟（handoff §6.3 建议确认可行）：
全部训练、settle、init、controller 逻辑在该域，loop 在 10/11/12 ns 全矩阵通过即证据。
不存在第二个 sys 域。

## 3. 验证矩阵与证据

`sim/ddr1_clocked.sh`（`PAD_PROFILE=tt|ss`），每点 = LiteDRAM controller + ddr1_phy + IHP130 pad 行为模型 + Micron 设备模型 + pin 时序检查器的完整 loop：

| 模式 | 矩阵 | 结果 |
|---|---|---|
| Phase A bypass | tt: CK 10/11/12 ns × read corner 0/±1（tDQSCK ±750 ps）= 9 点 | （回归输出附） |
| Phase A bypass | ss: 同矩阵 = 9 点 | （回归输出附） |
| Phase A bypass | PLL 掉线后 native 读仍完成、无 ERR（tt, CK=10 ns） | PASS |
| Phase B smoke | tt CK=10 ns × corner 0：行为 DLL 锁定 + loop + PLL-loss 失败关闭/ERR/核心复位/RST 重锁 | PASS |

命令输出（证据）见 commit 信息与本文件 §5 复现。旁路矩阵也覆盖了
"PLL 未锁定甚至不存在的第一版测试片"场景——这是 Phase A 的设计目的。

### 测试平台陷阱（记录在案）

1. **MCK 量化**：1 ps timescale 下 `#1667` 半周期使 DE3 输出占空 49.95%，DRAM 模型 ±1 ps 写 DQS 网格检查立即失败。TB 用 `1ps/1fs` + 实数 `#(CK_PS/6.0)`。这不是设计 bug——但它暴露了**硅上 MCK 占空比误差会 1:1 传入 DE3 输出高时间**（上游注释已述：40/60% 输入 → 46.7/53.3% 输出，规格内；**仿真平台必须比硅更精确才有意义**）。
2. **上游 TB compile 列表过时**：`ddr1_clock_top_tb.v` header 的命令缺 `ddr1_dll_tdc.v`（2026-11-28 TDC 重写后必需）。集成编译清单以本仓库 `sim/ddr1_clocked.sh` 为准。
3. `init_done`/`phy_ready` delta 竞争：集成检查需 1-delta 沉淀，纯 TB 问题。

## 4. 残留项（显式未做）

- **Phase B 生产签核**：阻塞于上游 ADPLL 控制架构修复（FCW=3 持久性判决）。
  行为级 smoke 不构成签核证据。
- **G7**：`trim_sel` 已暴露为 chip-level 端口，但 strap 来源（烧写/sensor）未定——
  本 pass 固定 `TRIM_STRAP_EN=0`（compile-time TT，行为级无差异）。
- **训练集成**：本矩阵 TRAIN_ENABLE=0（固定 tap）。TRAIN_ENABLE=1 的训练 loop
  集成 sweep 未跑——`ddr_dqs_train` 的 MAX_TAP=51 封顶已在 G8 就位，训练回归
  (`sim/ddr_dqs_train.sh`) 与时钟链无关，列为后续可选。
- **Phase A 下 `mck_in` 空闲**：上游 bypass commit/debounce 全部在 EXT_SYS_CLK/EXT_CK
  域，MCK 空闲不影响 bypass；但片上 CK90 monitor 与 `rel_sync` 在 MCK 域，
  建议板级保持 MCK 运行以备切换，非强制。
- **`dqs_tap_ready` 死端口**：`ddr1_ihp130_io` 的外部 `dqs_tap_ready` 输入从未被消费
  （内部 `dqs_tap_ready_line` 直接进 `ddr1_top`）；`ddr1_clocked_top` 依原 TB 惯例 tie 0。
  属历史遗留整洁项，不影响功能。
- **BYPASS 切换的运行时安全性**：RST 外改变 BYPASS 被忽略（上游已测）；
  切换必须过 RST = 全重初始化。

## 5. 复现

```sh
# 全矩阵（tt 约 35–45 min，ss 同量级，可并行）
bash sim/ddr1_clocked.sh                 # PAD_PROFILE=tt
PAD_PROFILE=ss bash sim/ddr1_clocked.sh

# 编译清单权威源：sim/ddr1_clocked.sh 内 CLKSRC + compile()
```
