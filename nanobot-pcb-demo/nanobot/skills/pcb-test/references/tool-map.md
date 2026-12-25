# 工具参数与返回字段

MCP 服务名 `pcb-lab`（stdio）。工具定义与 `pcb_lab/tools.py` 的 `TOOLS` 一一对应，
NanoBot 通过 `MCPToolWrapper` 注册进 `ToolRegistry`。`config.snippet.json` 用
`enabledTools` 做了白名单，不要用 `["*"]`；`toolTimeout` 设为 120（默认 30 对运动类调用偏短）。

| 工具 | 必需参数 | 关键返回字段 | 副作用 |
| --- | --- | --- | --- |
| `arm_get_state` | — | `servo`, `power`, `position`, `error_code` | 只读 |
| `executor_status` | — | `backend`, `board_id`, `test_points`, `pause_on` | 只读 |
| `vision_locate` | `board_id` | `fiducials`, `transform`, `test_points`, `confidence` | 只读 |
| `executor_submit_plan` | `board_version`, `test_point_id`, `meas_type`, `expected_range` | `plan_id`, `pending_confirmations`, `requires_human_approval` | 审批门 |
| `executor_approve` | `plan_id`, `approver` | `approval_token` | 审批门 |
| `arm_move_to` | `test_point_id`, `approval_token`；可选 `dry_run`（默认 true） | `trajectory.waypoints`, `collision_free`, `moved` | 受控 |
| `arm_contact` | `test_point_id`, `approval_token` | `contact_force_n`, `contact_ok` | 受控 |
| `arm_power_on` | `approval_token` | `power`, `supply` | 受控 |
| `scope_measure` | `test_point_id`, `channel`, `meas_type` | `value`, `unit`, `waveform`, `timestamp`, `verdict` | 只读 |
| `report_export` | 可选 `plan_id` | `verdict`, `report_path`, `trace_path`, `steps` | 只读 |

暂停时的统一返回：`{"ok": false, "paused": true, "code": ..., "reason": ..., "hint": ...}`。
`code` 取值：`approval_required`、`token_replay`、`token_plan_mismatch`、
`unknown_test_point`、`out_of_envelope`、`vision_low_confidence`、
`instrument_error`、`out_of_threshold`、`unknown_plan`、`unknown_board`、
`invalid_plan`、`board_version_mismatch`、`backend_unavailable`。

## 后端切换

`PCB_BACKEND` 环境变量控制后端，Executor 与工具 schema 不变：

- `mock`（默认）：零依赖、确定性、固定种子，输出 `output/runs/<plan_id>/`。
- `coppeliasim`：阶段二骨架，见 `pcb_lab/backends.py` 的 `CoppeliaSimBackend` 注释。
- 真机：把 `arm_*` 换成 iNexbot Host SDK / `ros2_control` 硬件插件，仍经 Executor。

`PCB_FAULT` 用于异常演示：`low_confidence`、`over_voltage`、`instrument_error`。

## 产物

`output/runs/<plan_id>/` 下：`trace.jsonl`（逐步事件）、`measurement.json`（含完整波形）、`report.md`。
