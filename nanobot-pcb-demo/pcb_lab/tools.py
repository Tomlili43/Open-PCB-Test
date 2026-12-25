"""统一工具定义与调用入口。

同一份 TOOLS 被两处消费：
- pcb_lab/server.py   -> 注册成 NanoBot 的 stdio MCP Server 工具
- demo/run_demo.py    -> 无 NanoBot 时直接 import，跑完整六步闭环
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .executor import Executor, Paused
from .backends import BackendNotAvailable


def default_root() -> Path:
    return Path(os.environ.get("PCB_DEMO_ROOT", Path(__file__).resolve().parent.parent)).resolve()


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    side_effect: str  # read | controlled | approval_gate


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


STR = {"type": "string"}

TOOLS: list[ToolSpec] = [
    ToolSpec(
        "arm_get_state",
        "读取机械臂当前位置、伺服状态、电源状态与错误码。只读，无副作用。排查异常时先调用它。",
        _obj({}), "read",
    ),
    ToolSpec(
        "executor_status",
        "查看执行器当前状态：后端、板卡、已登记测点、审批要求、暂停条件、trace 事件数。",
        _obj({}), "read",
    ),
    ToolSpec(
        "vision_locate",
        "用固定俯视相机定位板卡与测点，返回板卡姿态、测点坐标、坐标变换与定位置信度。"
        "置信度低于阈值时返回 paused=true 并暂停，需人工检查板卡姿态与定位标记。",
        _obj({"board_id": {**STR, "description": "板卡标识，如 dev-board-v1"}}, ["board_id"]), "read",
    ),
    ToolSpec(
        "executor_submit_plan",
        "提交结构化测试计划（板卡版本、测点标识、测量类型、预期范围），返回 plan_id 与待人工确认事项。"
        "未审核前不得执行任何设备动作。",
        _obj({
            "board_version": {**STR, "description": "板卡版本，如 v1.0"},
            "test_point_id": {**STR, "description": "已登记测点 ID，如 TP_3V3"},
            "meas_type": {**STR, "description": "测量类型，如 dc_voltage"},
            "expected_range": {**STR, "description": "预期范围描述，如 3.135-3.465 V"},
            "goal": {**STR, "description": "测试目标自然语言描述"},
        }, ["board_version", "test_point_id", "meas_type", "expected_range"]), "approval_gate",
    ),
    ToolSpec(
        "executor_approve",
        "工程师审核并签发一次性审批 token。token 绑定 plan，每个动作只能使用一次，防重放。",
        _obj({
            "plan_id": {**STR, "description": "submit_plan 返回的 plan_id"},
            "approver": {**STR, "description": "审核人工号或姓名"},
        }, ["plan_id", "approver"]), "approval_gate",
    ),
    ToolSpec(
        "arm_move_to",
        "把探针移动到已标注测点。必须携带工程师签发的 approval_token；默认 dry_run=true "
        "只做限位与轨迹校验并返回轨迹，不实际运动。校验通过后再以 dry_run=false 实际移动。",
        _obj({
            "test_point_id": STR,
            "approval_token": STR,
            "dry_run": {"type": "boolean", "default": True},
        }, ["test_point_id", "approval_token"]), "controlled",
    ),
    ToolSpec(
        "arm_contact",
        "探针下压接触测点。属于必须人工确认的动作，需要 approval_token。",
        _obj({"test_point_id": STR, "approval_token": STR},
             ["test_point_id", "approval_token"]), "controlled",
    ),
    ToolSpec(
        "arm_power_on",
        "给被测板上电（限流电源）。属于必须人工确认的动作，需要 approval_token。"
        "阶段一从断电定位与低压测量起步。",
        _obj({"approval_token": STR}, ["approval_token"]), "controlled",
    ),
    ToolSpec(
        "scope_measure",
        "配置示波器通道并采集一次测量，返回测量值、波形、采集时间与 PASS/FAIL 判定。"
        "测量超限时返回 paused=true 并暂停，保留执行记录。",
        _obj({
            "test_point_id": STR,
            "channel": {**STR, "description": "示波器通道，如 CH1"},
            "meas_type": {**STR, "description": "测量类型，如 dc_voltage"},
        }, ["test_point_id", "channel", "meas_type"]), "read",
    ),
    ToolSpec(
        "report_export",
        "导出包含执行步骤、波形、测量值、采集时间、结论与异常记录的测试报告，返回文件路径。",
        _obj({"plan_id": {**STR, "description": "可选，默认导出当前 plan"}}), "read",
    ),
]

TOOL_NAMES = [t.name for t in TOOLS]
BY_NAME = {t.name: t for t in TOOLS}

_EXECUTOR: Executor | None = None


def get_executor(root: Path | str | None = None) -> Executor:
    global _EXECUTOR
    if _EXECUTOR is None:
        _EXECUTOR = Executor(root or default_root())
    return _EXECUTOR


def _dispatch(ex: Executor, name: str, a: dict[str, Any]) -> dict[str, Any]:
    if name == "arm_get_state":
        return {"ok": True, **ex.backend.state()}
    if name == "executor_status":
        return {"ok": True, **ex.status()}
    if name == "vision_locate":
        return {"ok": True, **ex.locate(a["board_id"])}
    if name == "executor_submit_plan":
        return {"ok": True, **ex.submit_plan(a)}
    if name == "executor_approve":
        return {"ok": True, **ex.approve(a["plan_id"], a["approver"])}
    if name == "arm_move_to":
        return ex.move(a["test_point_id"], a["approval_token"], bool(a.get("dry_run", True)))
    if name == "arm_contact":
        return {"ok": True, **ex.contact(a["test_point_id"], a["approval_token"])}
    if name == "arm_power_on":
        return {"ok": True, **ex.power_on(a["approval_token"])}
    if name == "scope_measure":
        return ex.measure(a["test_point_id"], a["channel"], a["meas_type"])
    if name == "report_export":
        return ex.export(a.get("plan_id"))
    return {"ok": False, "error": f"unknown tool: {name}"}


def call(name: str, args: dict[str, Any] | None = None, executor: Executor | None = None) -> dict[str, Any]:
    """调一个工具，永远返回结构化 dict，不向 Agent 抛异常。"""
    args = dict(args or {})
    if name not in BY_NAME:
        return {"ok": False, "error": f"unknown tool: {name}", "available": TOOL_NAMES}
    spec = BY_NAME[name]
    missing = [k for k in spec.parameters.get("required", []) if k not in args]
    if missing:
        return {"ok": False, "error": f"missing arguments: {missing}", "tool": name}
    ex = executor or get_executor()
    try:
        return _dispatch(ex, name, args)
    except Paused as p:
        ex._trace("paused", p.as_dict())
        ex.flush_pending()
        return p.as_dict()
    except BackendNotAvailable as e:
        return {"ok": False, "paused": True, "code": "backend_unavailable", "reason": str(e)}
    except Exception as e:  # noqa: BLE001 - 设备层异常统一转成可读结果
        return {"ok": False, "paused": True, "code": "unexpected_error",
                "reason": f"{type(e).__name__}: {e}",
                "hint": "请工程师介入处理；已发生的执行记录保留在 trace.jsonl"}
