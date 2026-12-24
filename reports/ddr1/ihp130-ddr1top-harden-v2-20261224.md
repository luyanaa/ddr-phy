# IHP130 DDR1 full-top harden v2（2026-12-24）

状态：数字核心 harden 结果记录。**No signoff claim**。本报告只覆盖
`ddr1_top` 数字核心（LiteDRAM controller + init + PHY），不含 pad ring、
level shifter、封装/板级、时钟链硬宏和 DQS 延迟线结构化实现。

对象：`/home/yanlu/ddr-phy`，分支 `ddr1-ihp130`，HEAD `c1a7457`。
Run 目录：`flow/runs/ihp130-ddr1_top-v2/`（未覆盖旧
`flow/runs/ihp130-ddr1_top/`）。最终视图：`flow/runs/ihp130-ddr1_top-v2/final/`。

## 0. 结论摘要

| 项 | 结果 | 证据 |
|---|---|---|
| 多角 setup WNS | fast `+1.650761 ns` / slow `+0.858701 ns` / typ `+1.362384 ns` | `final/metrics.json` `timing__setup__ws__corner:*` |
| 多角 hold WNS | fast `+0.084637 ns` / slow `+0.414882 ns` / typ `+0.202429 ns` | `final/metrics.json` `timing__hold__ws__corner:*` |
| Setup/Hold 违例 | 0 / 0（TNS 均 0） | `timing__setup_vio__count*`、`timing__hold_vio__count*` |
| Route DRC | `route__drc_errors = 0` | `final/metrics.json` |
| Magic DRC | `magic__drc_error__count = 0`；`No errors found. COUNT: 0` | `final/metrics.json`、`60-magic-drc/magic-drc.log:97-98` |
| KLayout DRC | `klayout__drc_error__count = 0` | `final/metrics.json` |
| Magic illegal overlap | `magic__illegal_overlap__count = 0` | `final/metrics.json` |
| LVS | `design__lvs_error__count = 0`；全部 unmatched/difference 为 0；netgen `Circuits match uniquely.` | `final/metrics.json`、`66-netgen-lvs/netgen-lvs.log` |
| 天线 | `route__antenna_violation__count = 0`，`antenna__violating__nets = 0`，`pins = 0`；插入 9 个天线二极管 | `final/metrics.json` |
| 面积 | die `430793 µm²`，core `403581 µm²`，stdcell `152916 µm²`，利用率 `0.378898` | `final/metrics.json` |
| 实例 | total `32969`，stdcell `8298`，fill `24671` | `final/metrics.json` |
| 功耗（vectorless） | total `6.4237 mW`（internal `5.3244`，switching `1.0827`，leakage `0.01661` mW） | `final/metrics.json` |
| 流程状态 | LibreLane `RC=0`，stage 80/80，`flow__errors__count = 0` | `/tmp/opencode/librelane_v2b.log`（本次执行） |

## 1. 输入与流程配置

### 1.1 Bundle 与综合文件清单

`flow/prep_ddr1_top.sh` 重新运行 `generator/emit_ddr1.py --ck-period-ps 10000`，
把当前 11-30 RTL 重新拷入 `flow/runs/ddr1_top_build/`。本次对生成器/准备脚本
的改动：

- `generator/emit_ddr1.py`：bundle 清单增加 `ddr_dqs_delay_adpll.sv`。
- `flow/prep_ddr1_top.sh`：从只读上游
  `ADPLL_GEN=${ADPLL_GEN:-/home/yanlu/adpll_gen}` 拷贝
  `ddr1_dqs_delay.v`、`ddr1_dqs_delay_line_phys.v` 到 bundle（不拷 TB）。
- `flow/config.ddr1_top.json` 的 `VERILOG_FILES` 加入上述三个文件；顶层
  `DESIGN_NAME` 仍为 `ddr1_top`。

输入 sha256（本次实际使用）：

| 文件 | sha256 |
|---|---|
| `rtl/ddr1_top.sv`（bundle copy） | `b49c6f99dbf87b7b924f99cca421dd3d69aecf757afbca6fd83fb5b5c7effe79` |
| `rtl/ddr_dqs_delay_adpll.sv`（bundle copy） | `2a1bec2d549e3bd831aee6eb14115294d4663d5747ffabe3527faa2122506e84` |
| 上游 `/home/yanlu/adpll_gen/src/ddr1_dqs_delay.v`（bundle copy） | `a04e1b8bfef491ee46343e47bee7a4e60b0debf724cfb66460ed1f4927271c55` |
| 上游 `/home/yanlu/adpll_gen/src/ddr1_dqs_delay_line_phys.v`（bundle copy） | `a2371d87006bf0fdc652921de61a12765237debea306cedb5190a38e8171d67f` |
| `flow/ddr1_top_realio_pkg.sdc` | `5606fcd7cf884f47bd492cc8dc665b24356898bd2a2738153023fee0bf1eae9e` |
| `flow/config.ddr1_top.json`（最终） | 4927ed3e4d717a20f8ecbf27dc23d4519f6da5b938b31295b0838b20e1105cd8 |

**延迟线在 harden 中的真实边界（重要）**：`ddr_dqs_delay_adpll.sv` 和上游
`DDR1_DQS_DELAY_LINE_PHYS` RTL 已进入综合编译清单，但当前 `ddr1_top` 顶层
只 export/import 7-bit tap 信号，**没有实例化延迟线**；延迟线实例在行为级 IO
包装 `rtl/ddr1_ihp130_io.sv` 中（`LINE_IMPL=0`）。因此 Yosys 顶层综合按未使用
模块裁剪，日志明确记录：

```
Removing unused module `$abstract\DDR1_DQS_DELAY_LINE_PHYS'.
Removing unused module `$abstract\DDR1_DQS_DELAY'.
Removing unused module `$abstract\ddr_dqs_delay_adpll'.
...
Removed 11 unused modules.
```

见 `flow/runs/ihp130-ddr1_top-v2/02-yosys-synthesis/yosys-synthesis.log:130-141`。
所以最终 harden 网表中**没有** 128-tap 延迟线单元；报告不宣称“延迟线已 harden”。
这是当前 RTL 结构的事实，未为满足清单而修改 `ddr1_top` 端口/功能。

### 1.2 时钟链不进本期综合的决策

`ddr1_clock_top` 系列（`ddr1_clock_top.v`、`ddr1_clk_de3.v`、
`ddr1_ck90_dll.v`、`ddr1_dll_tdc.v`、`sim_mux.v`、`ddr1_cells_bb.v`）**不进入**
`ddr1_top` 综合：

- 当前 harden 顶层 `ddr1_top` 的 `sys_clk/ck/ck90` 是顶层输入，时钟链位于
  更高层 `ddr1_clocked_top.sv`。按任务要求，时钟链以预硬化宏进 floorplan；
  本期只 harden 数字核心。
- 上游时钟链含模拟导向子块：`ddr1_dll_tdc.v` 使用 `FINE_DELAY_CELL`
  （sg13g2_stdcell PDK 中无此标准单元），且 `ddr1_cells_bb.v` 为 Yosys
  blackbox 声明；直接并入 stdcell LibreLane 综合需要引入宏/黑盒单元，不能
  作为纯标准单元 harden 合法映射。
- 上游已有独立 yosys 结构综合验证（任务背景：1414 cells / 10 macros，
  269/269 回归）；`docs/DDR1_CLOCK_INTEGRATION.md` 记录 Phase A 行为级
  集成通过，Phase B 生产签核仍阻塞于上游 ADPLL 持久锁定问题
  （`ADPLL_DDR1_FCW3_CLOSURE_20261130.md`）。因此没有证据支持“把时钟链
  数字部分直接并入本次 stdcell 综合更优”，按默认决策保持宏边界更干净。

### 1.3 SDC 适配（基线 `flow/ddr1_top_realio_pkg.sdc`）

- 新顶层端口适配：
  - `dqs_tap_value[*]` 兼容 7-bit（`TAP_BITS=7`）总线；最终 verilog header
    为 `output[6:0] dqs_tap_value`，DEF 中 `dqs_tap_value[0..6]` 全部存在。
  - 新增 `read_capture_busy` 加入 `sys_out_ports`（`sys_clk` 0.5 ns
    output delay 占位）。
  - `dqs_tap_ready` / `dqs_tap_valid` / `dqs_tap_value[*]` 继续 false-path，
    注释说明延迟线在当前顶层之外。
- 保持实验性 package/board 约束：`PKG_FLIGHT = 0.061`、
  `CHANNEL_SKEW = 0.068`；`set_clock_uncertainty` setup = `0.268 ns`、
  hold = `0.118 ns`（后两行覆盖前面的基础 0.200/0.050 行）。
- 异步关系仍为 `set_clock_groups -asynchronous -group {dqs_capture}` 对
  `{sys_clk ck ck90 pad_ck pad_ck_n}`。这是当前约束事实，不是签核豁免。
- 不确定项（实验性 package/board、0.5 ns SoC 端口占位、无 DQS training）
  在 SDC 注释中保留。

`flow/config.ddr1_top.json` 的 `PNR_SDC_FILE` 和 `SIGNOFF_SDC_FILE` 均指向
`dir::ddr1_top_realio_pkg.sdc`。

### 1.4 工具、PDK 与本次 flow 修正

- LibreLane v3.0.17；使用 `flow/patches/librelane-3.0.17-cts.patch` 的
  `PYTHONPATH` 补丁版（应用到 `/tmp/opencode/librelane_patched`）。
- PDK：`~/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13g2`
  （当前机器唯一版本；旧 11-27 run 用的是已不存在的 `c4b8b4e5...`）。
- 当前 PDK 的 `sg13g2_stdcell/config.tcl` 与旧 run 的兼容配置有差异；
  为保证当前 run 能达到旧 run 的物理闭合条件，在 flow config 中显式恢复：
  - `DIODE_CELL = "sg13g2_antennanp/A"`（否则天线修复被跳过，本机实测会
    留下 17 net / 18 pin 天线违例）
  - `HEURISTIC_ANTENNA_THRESHOLD = 90`
  - `PDN_RAIL_WIDTH = 0.44`（当前 PDK 默认 1.0 在 sg13g2 上产生大量
    M1.b/M1.e 间距违例：Magic 348722、KLayout 35806、LVS 241；改回旧值
    0.44 后全部归零）
- CTS 根缓冲：当前 PDK 默认 `sg13g2_buf_4`（旧 run 是 `buf_16`）。当前
  `cts.tcl` 补丁原只识别 `sg13g2_buf_16`，导致 `clkbuf_0_sys_clk` /
  `clkbuf_0_dqs_capture` 各驱动 16 个 `buf_8` 负载，产生 2 个 max-fanout
  违例。本次把补丁泛化为：对任意 `sg13g2_buf_*` 根，若驱动 16 个 `buf_8`
  sink 则拆成 2 个同 master 根（各 8 loads）。日志：
  `Split CTS root clkbuf_0_dqs_capture into 2 x sg13g2_buf_4 (8 loads each)`
  / `...sys_clk...`（`31-openroad-cts/openroad-cts.log:412-413`），最终
  `design__max_fanout_violation__count = 0`。

执行命令（从仓库根，nix-shell 内）：

```sh
PYTHONPATH=/tmp/opencode/librelane_patched \
librelane flow/config.ddr1_top.json \
  --manual-pdk \
  --pdk-root ~/.ciel/ciel/ihp-sg13/versions/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008 \
  --pdk ihp-sg13g2 --scl sg13g2_stdcell \
  --run-tag ihp130-ddr1_top-v2 -j 4
```

## 2. 最终指标摘录（`final/metrics.json`）

### 2.1 时序（3 角，post-PNR RCX + SDC）

| Corner | Setup WNS (ns) | Setup TNS | Setup vio | Hold WNS (ns) | Hold TNS | Hold vio | Worst setup skew | Worst hold skew |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `nom_fast_1p32V_m40C` | `+1.650761` | 0 | 0 | `+0.084637` | 0 | 0 | `0.364949` | `-0.206553` |
| `nom_slow_1p08V_125C` | `+0.858701` | 0 | 0 | `+0.414882` | 0 | 0 | `0.492794` | `-0.328471` |
| `nom_typ_1p20V_25C` | `+1.362384` | 0 | 0 | `+0.202429` | 0 | 0 | `0.414024` | `-0.253408` |

三个角的 `design__max_slew_violation__count`、`max_fanout`、`max_cap` 均为 0。
`51-openroad-stapostpnr/summary.rpt` 与 `final/metrics.json` 的
`timing__*` 数值一致（以 `metrics.json` 全精度为准）。

### 2.2 物理闭合

| 指标 | 值 |
|---|---:|
| `route__drc_errors` | 0 |
| `magic__drc_error__count` | 0 |
| `klayout__drc_error__count` | 0 |
| `magic__illegal_overlap__count` | 0 |
| `design__lvs_error__count` | 0 |
| `design__lvs_device_difference__count` | 0 |
| `design__lvs_net_difference__count` | 0 |
| `design__lvs_unmatched_device__count` | 0 |
| `design__lvs_unmatched_net__count` | 0 |
| `design__lvs_unmatched_pin__count` | 0 |
| `route__antenna_violation__count` | 0 |
| `antenna__violating__nets` / `pins` | 0 / 0 |
| `antenna_diodes_count` | 9 |
| `design__power_grid_violation__count` | 0 |
| `design__violations` | 0 |
| `design__xor_difference__count` | 0 |
| `flow__errors__count` | 0 |
| `flow__warnings__count` | 1（GRT-0281：`sys_clk` placement 时 1227 terminals） |

### 2.3 面积、实例、功耗、线长

| 指标 | 值 |
|---|---:|
| `design__die__area` | `430793 µm²` |
| `design__core__area` | `403581 µm²` |
| `design__instance__area` | `403581 µm²` |
| `design__instance__area__stdcell` | `152916 µm²` |
| `design__instance__utilization` | `0.378898` |
| `design__instance__count` | `32969` |
| `design__instance__count__stdcell` | `8298` |
| `design__instance__count__class:fill_cell` | `24671` |
| `design__instance__count__class:sequential_cell` | `1376` |
| `design__instance__count__class:multi_input_combinational_cell` | `4207` |
| `design__instance__count__class:timing_repair_buffer` | `1938` |
| `design__instance__count__class:clock_buffer` | `290` |
| `design__instance__count__class:antenna_cell` | `17` |
| `power__total` | `0.006423711311072111 W`（6.4237 mW） |
| `power__internal__total` | `0.005324407946318388 W`（5.3244 mW） |
| `power__switching__total` | `0.001082690665498376 W`（1.0827 mW） |
| `power__leakage__total` | `1.6612424587947316e-05 W`（0.01661 mW） |
| `route__wirelength` | `285533`（DBU/µm as OpenROAD metric） |
| `route__wirelength__estimated` | `247749` |

功耗为 OpenROAD vectorless 默认活动率结果，**不是**带 VCD/SAIF 的工作负载功耗，
也不是 IR/EM signoff。

## 3. 与 11-27 旧 harden（`flow/runs/ihp130-ddr1_top`）差异表

| 项目 | 旧 run（11-27 RTL） | 新 run（v2，11-30 RTL） |
|---|---|---|
| RTL 顶层 | `ddr1_top.sv`（旧 11-27，`TAP_BITS=4`） | 当前 11-30：`TAP_BITS=7`、`DQS_TAP_CODE=9`、`read_capture_busy` 门控、trainer `MAX_TAP=51` |
| `dqs_tap_value` 端口 | `[3:0]` | `[6:0]`（`final/vh` + DEF 确认 `[0..6]`） |
| `read_capture_busy` | 无 | 有（顶层输出，SDC 已约束） |
| 综合文件清单 | 7 个核心 RTL | + `ddr_dqs_delay_adpll.sv`、`ddr1_dqs_delay.v`、`ddr1_dqs_delay_line_phys.v`（bundle；当前顶层未实例化，被 Yosys prune） |
| SDC | `ddr1_top_realio.sdc`（`PKG_FLIGHT=0.050`，无 `CHANNEL_SKEW`） | `ddr1_top_realio_pkg.sdc`（`PKG_FLIGHT=0.061`、`CHANNEL_SKEW=0.068`；setup uncertainty `0.268`、hold `0.118`） |
| PDK 版本/路径 | `c4b8b4e5e7a05f375cca3815d51b3a37721fbf5c` | `89d42ee6d2fd9b50b86a1aada6fee6673c3e6008` |
| PDK 默认 CTS 根 | `sg13g2_buf_16`（补丁拆成 2×`buf_8`） | `sg13g2_buf_4`（补丁泛化为拆成 2×`buf_4`） |
| PDK 兼容配置 | 旧 PDK config 自带 `DIODE_CELL`/`HEURISTIC`/`PDN_RAIL_WIDTH=0.44` | 新 PDK config 缺省；flow config 中显式恢复三项 |
| Setup WNS fast/slow/typ (ns) | `+1.760/ +1.128/ +1.560` | `+1.651/ +0.859/ +1.362` |
| Hold WNS fast/slow/typ (ns) | `+0.114/ +0.345/ +0.202` | `+0.085/ +0.415/ +0.202` |
| 利用率 | `0.339998` | `0.378898` |
| core/die 面积 (µm²) | `400269 / 428898` | `403581 / 430793` |
| stdcell 面积 (µm²) | `136091` | `152916` |
| 实例 total / stdcell | `32116 / 7139` | `32969 / 8298` |
| timing repair buffer 数 | `795` | `1938` |
| 功耗 total (mW) | `7.1434` | `6.4237`（vectorless，两 run 活动率/约束不同，不能作功耗改善结论） |
| 线长 `route__wirelength` | `272520` | `285533` |
| 天线二极管 / 违例 | `5 / 0` | `9 / 0` |
| Route/Magic/KLayout DRC | `0 / 0 / 0` | `0 / 0 / 0` |
| LVS | 0 | 0 |

说明：新 run 的 setup/hold 裕量比旧 run 小约 0.27 ns/0.03 ns（最差角），
主要来自 SDC 基线改为实验性 `realio_pkg.sdc`（多 0.068 ns channel skew +
0.011 ns package flight），同时 PDK 版本、CTS 根缓冲和更严格的 PDK 默认
transition/cap 约束也改变了综合/优化结果；不是 RTL 功能回退。

## 4. 诚实边界（未做 / 不能据此宣称）

1. **无 pad ring / level shifter / ESD / package**：`ddr1_top` 是数字核心；
   本 run 不包含任何 pad macro、电源 pad、封装键合或板级模型，不能用于
   tapeout signoff。
2. **时钟链是外部宏**：`ddr1_clock_top` 系列未进综合，`ddr1_clocked_top`
   未作为 harden 顶层；Phase B 上游 ADPLL 持久锁定问题仍阻塞
   （`docs/DDR1_CLOCK_INTEGRATION.md`、`ADPLL_DDR1_FCW3_CLOSURE_20261130.md`）。
   本报告不声称时钟链已硬化或已 jointly timed。
3. **DQS 延迟线仍是行为级/未硬化**：虽然 wrapper + 上游物理 RTL 在编译
   清单里且已记录 sha256，但 `ddr1_top` 未实例化它们，综合网表中不存在
   延迟线标准单元；`ddr1_ihp130_io.sv` 中以 `LINE_IMPL=0` 行为模型为例化
   默认。`LINE_IMPL=1` 所需的 `FINE_DELAY_CELL` 不在 sg13g2_stdcell PDK 中，
   没有 routed 128-tap line、没有 line SDF/GLS、没有 PVT 校准。
4. **异步 clock group 现状**：`dqs_capture` 对核心时钟组仍是
   `set_clock_groups -asynchronous`；`TRAIN_ENABLE=0`（默认）下没有 DQS
   training，顶层固定输出 `DQS_TAP_CODE=9`，7-bit tap 总线被 false-path。
   package/board 的 0.061/0.068 ns 是未签核占位，SoC 侧输入/输出 0.5 ns
   也是占位。
5. **双沿捕获**：`ddr_edge_out` 用 `posedge/negedge ck90`，
   `ddr_read_capture` 用 `posedge/negedge dqs_capture`，`ddr1_phy` 用
   `posedge pad_ck_n` / `posedge ck`；综合映射到普通 stdcell 触发器，SDC
   用显式 `ck/ck90` 波形和异步 `dqs_capture` 组约束。**没有** gate-level
   功能仿真（GLS/SDF）验证双沿路径与 hold/边沿语义；RTL 未改。
6. **无 GLS / 无门级 TB**：`final/sdf` 三个角已生成，但没有 DDR1 gate-level
   TB 消费它；此前报告 §6 gap 9 仍开放。没有 VCD/SAIF 工作负载功耗；
   `final/metrics.json` 的 `design__power_grid_violation__count=0` 只是几何/
   连接检查，不是 IR/EM 签核。
7. **PDK 版本迁移风险**：本次使用当前唯一 PDK `89d42ee6...`，其
   `sg13g2_stdcell/config.tcl` 与旧 run 所用 `c4b8b4e5...` 有多项默认差异。
   已在 flow config 中恢复三项关键值（`DIODE_CELL`、
   `HEURISTIC_ANTENNA_THRESHOLD`、`PDN_RAIL_WIDTH`），但这不是完整旧 PDK
   复刻；面积、buffer 数和功耗与旧 run 的差异包含这些 PDK 配置变化的影响。
8. **`TRAIN_ENABLE=1` 和 `TAP_BITS` 参数化之外的配置**：本次综合按默认
   `TRAIN_ENABLE=0`；训练路径（`ddr_dqs_train`）在默认配置下被 Yosys 作为
   未使用模块裁剪，未在此 harden 中做训练模式时序/面积签核。

## 5. 复现与产物

- 生成 bundle：`sh flow/prep_ddr1_top.sh flow/runs/ddr1_top_build`
- 应用 CTS 补丁：
  ```sh
  rm -rf /tmp/opencode/librelane_patched
  mkdir -p /tmp/opencode/librelane_patched/librelane
  cp -a /nix/store/abmh7jj4bkf725p7rrrr98r9ax077v6d-python3.13-librelane-3.0.17/lib/python3.13/site-packages/librelane/. \
        /tmp/opencode/librelane_patched/librelane/
  chmod -R u+w /tmp/opencode/librelane_patched
  patch -p1 -d /tmp/opencode/librelane_patched < flow/patches/librelane-3.0.17-cts.patch
  ```
- LibreLane 命令见 §1.4。run 目录保留全部阶段日志、`final/metrics.json`、
  `final/def`、`final/gds`、`final/odb`、`final/lef`、`final/spice`、
  `final/sdf`、`final/sdc` 及中间 DRC/LVS/天线报告。
- 本次结论直接引用字段均来自
  `flow/runs/ihp130-ddr1_top-v2/final/metrics.json`；DRC 日志字段还见
  `60-magic-drc/magic-drc.log`、`61-klayout-drc/`、`66-netgen-lvs/netgen-lvs.log`。
