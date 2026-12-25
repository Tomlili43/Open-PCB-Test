---
name: pcb-test
description: 低压 PCB 自动测试闭环。用于"测某电源轨稳态电压""跑一次回归测量""定位并采集某个测点""导出测试报告"等请求。设备动作走 pcb-lab MCP 工具。
always: false
---

# PCB 自动测试 SOP（阶段一 · 零硬件仿真）

所有设备能力来自 MCP 服务 `pcb-lab`。**任何动作都必须经过执行器**：不要自行拼运动指令、
不要调用 exec 直接操作设备、不要绕过审批。工具返回的 `paused=true` 表示流程已暂停，
此时必须停止后续动作、向用户说明原因，并告知执行记录已保留。

## 六步流程

1. **视觉定位** — `vision_locate(board_id="dev-board-v1")`
   读取 `confidence` 和 `test_points`。若 `paused=true`（置信度不足），停止并提示人工检查姿态、光照与定位标记。
2. **生成计划** — `executor_submit_plan(board_version="v1.0", test_point_id=..., meas_type="dc_voltage", expected_range=..., goal=...)`
   返回 `plan_id` 与 `pending_confirmations`。计划必须包含板卡版本、测点标识、测量类型、预期范围。
3. **人工审核** — 用 `message` 工具向工程师说明测点、测量类型与预期范围，**等待明确同意**，
   然后 `executor_approve(plan_id, approver)` 拿 `approval_token`。未经同意不得调用任何受控动作。
4. **执行与采集**（顺序固定，`dry_run` 先行）
   - `arm_move_to(test_point_id, approval_token, dry_run=true)` — 只校验轨迹，检查 `collision_free` 与限位。
   - `arm_move_to(test_point_id, approval_token, dry_run=false)` — 实际移动。
   - `arm_power_on(approval_token)` — 上电须人工确认；阶段一从低压测量起步。
   - `arm_contact(test_point_id, approval_token)` — 接触测点须人工确认。
   - `scope_measure(test_point_id, channel, meas_type)` — 返回 `value`、`waveform`、`timestamp`、`verdict`。
5. **阈值判定** — 对照 `min`/`max`。`verdict=FAIL` 或 `paused=true` 时立即暂停并保留记录，不要自行重试。
6. **报告与回流** — `report_export(plan_id)`，向用户复述结论、测量值、采集时间与报告路径；
   需要时根据数据建议下一步测点（如再测 TP_1V8），但新测点必须重新提交并审核计划。

## 硬约束

- 三类动作必须工程师确认：上电、接触测点、超出已批准范围。它们都要求 `approval_token`。
- 三类暂停条件：定位不确定、仪器报错、测量超限。暂停后提示人工处理，已发生的执行记录保留。
- token 绑定 plan 且每个动作只能用一次；重复动作请重新提交并审核计划。
- 只允许访问已登记测点：`TP_3V3`、`TP_1V8`、`TP_VIN`、`TP_GND`。
- 首版只做断电定位与低压测量；限位盒、急停与人工接管优先。
- 报告须含步骤、波形、测量值、采集时间、结论与异常。

## 可用工具速查

| 工具 | 作用 |
| --- | --- |
| `arm_get_state` / `executor_status` | 只读状态排查 |
| `vision_locate` | 板卡姿态与测点坐标 |
| `executor_submit_plan` / `executor_approve` | 计划与审批门 |
| `arm_move_to` / `arm_contact` / `arm_power_on` | 受控动作 |
| `scope_measure` | 采集与判定 |
| `report_export` | 导出报告 |

## 参考资料（按需读取 references/）

- `references/tool-map.md` — 工具参数、返回字段与后端切换
- `references/safety.md` — 安全边界与异常处置
- `references/board-data.md` — 板卡、测点与阈值数据格式
