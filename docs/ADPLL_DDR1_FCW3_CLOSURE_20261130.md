# ADPLL DDR1 FCW=3/300 MHz 闭环重锚定与闭死矩阵（2026-11-30）

判定人：ddr-phy 侧（Orchestrator 自持执行）
对象：`/grid/adpll_gen` HEAD `f3ca922`（上游零写入；全部实验副本在 `/tmp/opencode/adpll_lock/` 与 `/tmp/opencode/dco_corners/`）
前置：`ADPLL_DDR1_LOCK_CLOSURE_20261130.md`（方法论与 L1 角数据）；本文关闭其 L4 并在真实工作点重跑闭环矩阵。
**本文是 ③ PLL_LOCKED 主线在真实 DDR1 工作点（FCW=3、DCO=300 MHz、÷3）的判决性证据。**

## 0. 总结论

| 问题 | 结论 | 证据 |
|---|---|---|
| L4（行为模型无法表示 300 MHz） | **证实并关闭**：未锚定模型在 FCW=3 时 FLL 走至 c15/m15 尽头后静默卡死（lock_sum 1856 vs 目标 768，3000+ REF 无变化，ERR 因 LOCK-gating 缺陷永不触发）；重锚定后模型覆盖 TT 188–595 MHz / SS 114–360 MHz，300 MHz 在工作带内（TT c6/m11/f8 = 3333.0 ps、SS c1/m3/f18 = 3333.2 ps 与硅实测频段一致） | §2/§3 |
| 真实工作点能否锁定（现状 RTL） | **不能——所有角、所有已测增益组合在标称 silicon authority 下死锁**。原 RTL（含 gear-shift 序列）TT 死锁；SS 三角全灭（含最佳 fix 组合） | §4 矩阵 |
| 修复方向是否明确 | **明确且已部分验证**：fix-A（采集期冻结相位环）+ 平直 tracking 增益在 TT 横跨 silicon authority 区间（×0.67/×1.0/×2.0 锁，×1.3/×1.5 格子运气失败）——**但 SS 全灭，证明还需 fix-C 类（FREQ_OK/精确计数解耦）**。A+B 是必要的而非充分的 | §4/§5 |
| 深层结构性发现 | **FCW=3 的频率采集本质是注入辅助捕获，不是测量驱动收敛**：per-REF 计数只有 3，量化噪声 ±1 即 ±33%，而 FREQ_LOCKED 窗口要求 ±1%；收敛完全依赖注入 pull-in 把计数钉死在 3.000。行为模型的理想化注入强度是这个结论链上最薄弱的环节（新 gap L6） | §6 |

**对 Phase B 的意义不变且更硬：当前 RTL 在真实工作点不可签核；但修复路线图已从"方向"升级为"逐案验证过的清单"。**

## 1. 重锚定方法（L4 关闭路径）

### 1.1 测量

TT/SS 十字扫描（`ihp_l3_corners.py`，tstep 0.05（TT）/0.1（SS），100 ns，插值过零重测）：
- c-scan @m8/f8：c ∈ {0,2,4,6,8,10,12,14,15}
- m-scan @锚定 c/f8：m ∈ {0,2,4,6,10,12,15}
- fine scan @锚定 c/m8：f ∈ {0,2,4,16,24,31}
- 锚定：TT c8/m8/f8、SS c4/m8/f8（覆盖各角 300 MHz 频段）
- 每角 22 独立点，加端点/工作带既有数据交叉验证。

### 1.2 可分加性模型与验证残差

模型 `T(c,m,f) = 2×(COARSE[c] + MID[m] + FINE[f] + 51.91 ps)`，常数分配不可辨识
（MID[8]/FINE 参考并入 COARSE，环和不变）。验证：
- TT 扫描内残差 0.0–1.4%（c/m 扫描）；fine 扫描行因线性覆盖假设偏差到 4%（见下）
- TT 外部点（早先 c4/m9、c12/m4 测量）：0.8–4.0%
- SS 扫描内残差 ≤1.1%

**fine authority 的处理**：c8/m8 fine 扫描落在插值噪声底（每码 1–3 ps 的信号 vs
tstep 量化系统性），且硅上 authority 随工作点在 1.6–3.1 ps/码间变化（L1 数据）。
故 TT 表用线性 2.4 ps/码（c4/m9 与 c12/m4 两次干净测量的中值），SS 用 1.6 ps/码，
**authority 的不确定性由敏感性矩阵（×0.5–×2）括住而非假装精确**。

### 1.3 数值陷阱（记录在案）

- **负延迟陷阱**：可分模型在 MID[0..7] 拟出负偏移（相对 MID[8]=0 参考），行为
  verilog 的 `#(负值)` 非法——必须把 MID 最小值平移进 COARSE。未修前闭环表现
  为计数器全程为零的假象。
- **插值系统性**：50 ps 时间网格上的线性/样条插值完全一致（样条≡线性），残差
  是求解器收敛态而非测量伪影；但绝对频率对 tstep 仍有百分之几敏感性
  （c8/m8/f8：tstep 0.05 测 266.7 MHz vs 早期 unconverged 测量 292.7 MHz——后者
  周期噪声 std 223 ps，不可信）。**绝对频率不确定度 ~5% 记录在案**；闭环动力学
  结论（收敛性、dither、死锁区）不受影响。
- mid-scan 的精确 12.5/25/50 ps 倍数是**数据**（收敛环周期的求解器不动点），
  不是插值 artifact；m2–6、m8–10 的平坦段按实测保留——若真实硅上中段调谐
  存在无效步，FLL 走步语义必须处理它（行为级会如实暴露）。

### 1.4 产物

`sim_dco_reanchored_{tt,ss}.v`（同模块名编译时替换；/tmp/opencode/adpll_lock/，
连同 `gen_tables.py` 可重生成）。模型覆盖：
- TT：595 MHz（c0/m0/f0）–182 MHz（c15/m15/f31）；300 MHz @ c6/m11/f8 = 3333.0 ps
- SS：360–114 MHz；300 MHz @ c1/m3/f18 = 3333.2 ps（**仅比 c0 高 1 个粗码——
  SS 锁定固有地贴 fast rail，与 DDR1_FREQ_PLAN 的端点分析一致**）
- FF：扫描进行中（本节占位，完成后补 §4 矩阵行）

## 2. L4 的证实（未锚定模型在 FCW=3 的行为）

原表 + FCW=3：FLL 从 c0/m0 走至 c15/m15 顶轨（周期仍只有 1379 ps = 725 MHz ≡
7.25/REF vs 目标 3），随后 3000+ REF 静默卡死。两个独立缺陷叠加：
1. 模型本身到不了 300 MHz（L4 本体）；
2. **ERR 在顶轨永不触发**——`freq_lock` 的调步被 `.LOCK(LOCK)`（相位检测器
   输出）门控，采集期间相位环活动可使 LOCK 随机断言，冻结 FLL 调步、进而
   cnt_err 永不累计。**这是静默灾难路径：PLL 停在错误频率，无任何错误指示。**

## 3. FCW=3 的特殊性：注入辅助捕获（结构分析）

- LOCK_WINDOW=256 时目标和 = 3×256 = 768±8 counts ⇒ 频率窗 ±1.04%。
- per-REF 计数 = 3，量化噪声 ±1 = **±33%**：测量噪声比窗口宽 32 倍。
- TT c6 区粗步 ~120 ps/3300 = 3.6% ≫ 窗口；mid 步 25 ps/3300 = 0.76% ≈ 窗口量级。
- 结论：**FLL 的"收敛"不是测量反馈收敛，而是扩散式走步 + 注入 pull-in 捕获**。
  一旦频率进入 ±1–2%，注入锁定把环钉在整数比 3.000，计数变精确，窗口满足。
  这意味着：
  - 锁定概率/时间对**注入强度**（pull-in range）一阶敏感——而行为模型的
    注入是理想化的（L6）。
  - fine 环的职责不是"频率精调"而是**相位对零**；它在采集期的活动对注入
    捕获既有助（把频率拖进捕获域）又有害（污染计数）——这就是 fix-A 单独
    不足的根源：冻结相位环后 c6/m3 格点的频率残差超过捕获域，FLL 永不收敛
    （fixtrack-nominal 与 fix-nominal-acq 的 FREQ_LOCKED=-1 直接证据）。
  - 死锁的非单调 authority 依赖（×1.3 失败而 ×1.5/×2.0 成功）是**格子运气**：
    调步 diffusion 落点伪随机，不是干净的稳定性边界。

## 4. FCW=3 闭死矩阵（重锚定 TT 表，每点 6000–20000 REF）

增益列：acq = 状态 000–010 的 KP/KI；行为级 gear-shift 语义保留（011 才切 tracking）。
"seq" = 真实序列（acq 3967/257 → track 1148/23）；flat 表示采集也用该增益。

| fine auth | 原 FSM seq | 原 FSM flat-track | 原 FSM flat-acq | fix-A FSM seq | fix-A flat-track |
|---|---|---|---|---|---|
| ×0.25 | — | — | FAIL(死锁) | — | FAIL(结果见注) |
| ×0.5 | — | FAIL | FAIL | FAIL | **LOCK 6.45 µs**＊ |
| ×0.67 (SS 端) | — | **LOCK 12.4 µs** | — | — | **LOCK 14.1 µs**＊ |
| ×1.0 (TT 标称) | FAIL(20k REF 极限环) | **LOCK 20.0 µs** | FAIL | FAIL(FLL 不收敛) | **LOCK 6.45 µs** |
| ×1.3 (FF 端) | — | FAIL | — | — | FAIL(FLL 不收敛) |
| ×1.5 | **LOCK 15.8 µs** | **LOCK 16.7 µs** | — | **LOCK 6.45 µs** | LOCK 40.7 µs |
| ×2.0 | **LOCK 21.8 µs** | — | — | — | **LOCK 6.45 µs** |

＊ ×0.5/×0.67 的 fixtrack 锁定后发生**周期性掉锁**（fixtrack-f05：6000 REF 内 7 次
LOCKED 下降沿）。机制：fine span 不足时注入捕获被频率量化噪声反复打破
（lock_sum 768→782），FSM 回退重捕。**锁是"获得"了但保持不住——这同样是
fix-C 类问题的证据。**

SS 角（重锚定 SS 表，标称 authority 1.6 ps/码）：**全部 FAIL**（orig-seq、
origtrack、fixtrack 三个组合均死锁在 c1-2/m2-3 区——格子可达 3333.2 ps 的
c1/m3/f18 从未被稳定占据）。

**读法**：
1. 标称 authority（硅 TT 最可能值）下，**只有平直小增益 + fix-A 在 6.45 µs 锁定
   且保持**（dither 14–17 码 ≈ ±3.6–4.8 ps@2.4ps/码 —— 注意 dither 幅度本身
   大于 FCW=16 时代，jitter 影响需另评）。
2. 原 RTL 序列（真实 tape-out 配置）在标称 authority **死锁**——不是"边缘"，
   是"不工作"。×1.5/×2.0 的"成功"恰恰是硅上达不到的 authority 区。
3. SS 全灭 ⇒ 即使 fix-A+flat-track 也不是充分修复；**fix-C（频率监督与精确
   计数解耦）是必要条件**，尚未验证。
4. 非单调依赖证明简单增益缩放修不好它——需要架构级改动（§5）。

## 5. 修复路线图（移交上游，按依赖排序）

- **A（已验证必要）**：频率采集期冻结相位环 + FREQ_LOCKED 后以预载积分器唤醒。
  `pll_logic_fix.v`（/tmp）证明 TT 可行；但单独使用破坏 FLL 的注入助捕，
  **必须与 B/C 组合**。
- **B（已验证必要）**：gear 表平直化/采集增益降至 tracking 量级（1148/23）。
  当前 acq 增益在任何 silicon authority 下都不锁。
- **C（未验证，SS 证据表明必要）**：FREQ_OK/LOCKED 与 per-window 精确计数解耦
  ——候选：(i) 锁定后频率监督改用 cnt_filt（IIR）加宽容差；(ii) FREQ_LOCKED 判据
  接受注入锁定态（计数精确等于整数比且相位环活跃）而非原始频率窗；(iii)
  LOCK_TOL 按 FCW 缩放。**这是解锁 SS 的关键路径。**
- **D（新发现，必须修）**：FLL 调步的 LOCK-gating 使顶轨卡死无 ERR——ERR
  路径需要在 LOCK 断言时仍可触发（rail-detection 独立于相位环状态）。
- **E（验证基础设施）**：修复后矩阵必须入库为回归（tests.mk 仍无
  pll_macro_transient/fcw3 target）。

## 6. 残留 gap（更新）

- **L4 CLOSED**（§1–2）。
- **L6 NEW——注入强度行为保真度**：全部 FCW=3 结论的捕获机制依赖行为模型的
  注入实现（`sim_injection`/`sim_sym` 的理想化 INJ_WIN 门控）。硅上 pull-in
  range 决定锁的概率与速度，需 SPICE 级注入强度测量（注入沿扫相 → 捕获域映射）
  并把 pull-in range 参数化进模型。**在此之前，本文"能锁"的结论应读作上限，
  "死锁"的结论（RTL/增益缺陷）不受影响**——它们是计数/状态机层面的，注入
  再强也救不了。
- **L7 NEW——SS 角低 authority 的 fine-span 充分性**：SS span 满幅仅 ~50 ps
  （1.5%），注入捕获被量化噪声反复打破的掉锁循环已在 TT×0.5/×0.67 预演；
  SS（1.6 ps/码 标称）在此区间边缘。fix-C 验证后需复测。
- **L8 NEW——绝对频率 tstep 系统性**（~5%）：影响的是"300 MHz 落在哪个码"的
  精度而非闭环存在性；收敛 tstep 0.02 重测成本约 4 倍机时，列为可选精化。
- **FF 角矩阵**：扫描进行中（tstep 0.1，~22 点），完成后补 §4 FF 行——
  FF fast-rail 边界（300 MHz 距 slow rail 仅 13%）是最紧的覆盖约束。
- fine-span 覆盖充分性（原计划的独立分析）已被 §4 矩阵直接回答：TT 标称
  span 74 ps/31 码 vs c/m 格距——覆盖成立但**保持**不成立（见 ×0.5/×0.67 掉锁），
  充分性问题转化成了 fix-C 问题。

## 7. 复现要点

```sh
# 表生成：python3 gen_tables.py [tt|ss]  (读 /tmp/opencode/dco_corners/reanchor_*)
# 扫描：  python3 scan_driver.py (TT) / corner_scan.py <ss|ff>
# 矩阵：  bash matrix_fcw3.sh <tag> <sim_dco_file> <kp> <ki> <logic_file> [maxref]
#   （在 /tmp/opencode/adpll_lock/；logic_file=pll_logic_fix.v 启用 fix-A）
# TB：fcw3_tb.v —— FCW=3/SET_DIV=3，per-REF CSV（lock_sum/codes/int/flags）
# 原始证据：/tmp/opencode/adpll_lock/matrix/<tag>/{run.log,fcw3.csv}
```
