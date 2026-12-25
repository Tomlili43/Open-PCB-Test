# PCB 自动测试报告 · run-9a4d8b81

- 生成时间：2026-12-25T11:24:27+00:00
- 板卡：dev-board-v1 / 版本 v1.0
- 后端：mock（阶段一零硬件仿真）
- 审核人：王五（工程师）
- 结论：**PAUSED**

## 测试任务

- 测点：TP_3V3（网络 3V3）
- 测量类型：dc_voltage
- 预期范围：[3.135, 3.465] V（3V3 LDO 稳态输出，±5% 公差）
- 计划中的预期范围：3.135-3.465 V

## 执行步骤

| # | 时间 | 事件 | 摘要 |
| --- | --- | --- | --- |
| 1 | 2026-12-25T11:24:27+00:00 | `vision_locate` | 置信度 0.96 |
| 2 | 2026-12-25T11:24:27+00:00 | `plan_submitted` | 测点 TP_3V3 / dc_voltage / 预期 3.135-3.465 V |
| 3 | 2026-12-25T11:24:27+00:00 | `plan_approved` | 工程师 王五（工程师） 签发审批 token |
| 4 | 2026-12-25T11:24:27+00:00 | `approval_consumed` | 动作 arm_move_to 消费一次性 token（审核人 王五（工程师）） |
| 5 | 2026-12-25T11:24:27+00:00 | `arm_move_dry_run` | dry_run，3 个路点，20.7 mm，无碰撞=True |
| 6 | 2026-12-25T11:24:27+00:00 | `approval_consumed` | 动作 arm_move_to 消费一次性 token（审核人 王五（工程师）） |
| 7 | 2026-12-25T11:24:27+00:00 | `arm_move` | 实际移动至 TP_3V3，20.7 mm |
| 8 | 2026-12-25T11:24:27+00:00 | `arm_moved` | 位置 {'x_mm': 62.5, 'y_mm': 38.2, 'z_mm': 2.0}，伺服 on |
| 9 | 2026-12-25T11:24:27+00:00 | `approval_consumed` | 动作 arm_power_on 消费一次性 token（审核人 王五（工程师）） |
| 10 | 2026-12-25T11:24:27+00:00 | `power_on` | {"power": "on", "supply": "current_limited_mock", "timestamp": "2026-12-25T11:24:27+00:00"} |
| 11 | 2026-12-25T11:24:27+00:00 | `approval_consumed` | 动作 arm_contact 消费一次性 token（审核人 王五（工程师）） |
| 12 | 2026-12-25T11:24:27+00:00 | `probe_contact` | 接触力 0.8 N，z=0.0 mm |
| 13 | 2026-12-25T11:24:27+00:00 | `measurement` | 3.885V / FAIL |
| 14 | 2026-12-25T11:24:27+00:00 | `paused` | 暂停 out_of_threshold：测量值 3.885V 超出预期范围 [3.135, 3.465] |

## 测量数据

- 测量值：**3.885 V**
- 判定：FAIL（阈值 [3.135, 3.465]）
- 采集时间：2026-12-25T11:24:27+00:00
- 通道：CH1 · 仪器：MOCK-SCOPE (PyVISA-sim compatible)
- 波形点数：60；前 8 点：[0.0003, 0.3118, 0.5954, 0.861, 1.1, 1.3286, 1.5241, 1.7225]
- 波形数据：见 `measurement.json` 的 `waveform` 字段

## 异常与暂停

- 结论为 PAUSED，触发暂停条件；已发生的执行记录完整保留在 `trace.jsonl`。
- 请工程师按 README 的「异常即暂停」约定介入处理后重新提交计划。

## 复现与追溯

- 完整执行记录：`/Users/whitetree/Code/Python/Open-PCB-Test/nanobot-pcb-demo/output/runs/run-9a4d8b81/trace.jsonl`（14 条事件）
- 测量原始数据：`/Users/whitetree/Code/Python/Open-PCB-Test/nanobot-pcb-demo/output/runs/run-9a4d8b81/measurement.json`
- 固定随机种子，同一任务可重复测量，用于统计成功率、耗时与测量偏差，并与人工测量基准比较。

> 本板卡、测点与测量值均为阶段一演示用的虚构数据，不代表任何真实硬件测量结果。
