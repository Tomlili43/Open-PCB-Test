#!/usr/bin/env python3
"""NanoBot 可用的 stdio MCP Server（阶段一 mock 后端）。

安装可选依赖后由 NanoBot 的 tools.mcpServers 拉起：
    pip install -r requirements.txt
    python3 pcb_lab/server.py            # stdin/stdout 走 MCP 协议，不要往 stdout 打日志
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:
    sys.stderr.write(
        "[pcb-lab] 缺少可选依赖 mcp。请先 `pip install -r requirements.txt`。\n"
        "不装也能用：直接运行 `python3 demo/run_demo.py` 走同一套工具定义。\n"
    )
    raise SystemExit(2)

from pcb_lab.tools import TOOL_NAMES, call  # noqa: E402

mcp = FastMCP("pcb-lab")


@mcp.tool()
def arm_get_state() -> dict:
    """读取机械臂当前位置、伺服状态、电源状态与错误码。只读，无副作用。排查异常时先调用它。"""
    return call("arm_get_state")


@mcp.tool()
def executor_status() -> dict:
    """查看执行器状态：后端、板卡、已登记测点、审批要求、暂停条件、trace 事件数。"""
    return call("executor_status")


@mcp.tool()
def vision_locate(board_id: str) -> dict:
    """用固定俯视相机定位板卡与测点，返回板卡姿态、测点坐标与定位置信度。置信度低于阈值时暂停。"""
    return call("vision_locate", {"board_id": board_id})


@mcp.tool()
def executor_submit_plan(board_version: str, test_point_id: str, meas_type: str,
                         expected_range: str, goal: str = "") -> dict:
    """提交结构化测试计划，返回 plan_id 与待人工确认事项。未审核前不得执行任何设备动作。"""
    return call("executor_submit_plan", {
        "board_version": board_version, "test_point_id": test_point_id,
        "meas_type": meas_type, "expected_range": expected_range, "goal": goal,
    })


@mcp.tool()
def executor_approve(plan_id: str, approver: str) -> dict:
    """工程师审核并签发一次性审批 token。token 绑定 plan，每个动作只能用一次，防重放。"""
    return call("executor_approve", {"plan_id": plan_id, "approver": approver})


@mcp.tool()
def arm_move_to(test_point_id: str, approval_token: str, dry_run: bool = True) -> dict:
    """把探针移动到已标注测点。需 approval_token；默认 dry_run=true 只校验轨迹不实际运动。"""
    return call("arm_move_to", {"test_point_id": test_point_id,
                                "approval_token": approval_token, "dry_run": dry_run})


@mcp.tool()
def arm_contact(test_point_id: str, approval_token: str) -> dict:
    """探针下压接触测点。属于必须人工确认的动作，需要 approval_token。"""
    return call("arm_contact", {"test_point_id": test_point_id, "approval_token": approval_token})


@mcp.tool()
def arm_power_on(approval_token: str) -> dict:
    """给被测板上电（限流电源）。属于必须人工确认的动作，需要 approval_token。"""
    return call("arm_power_on", {"approval_token": approval_token})


@mcp.tool()
def scope_measure(test_point_id: str, channel: str, meas_type: str) -> dict:
    """配置示波器并采集一次测量，返回测量值、波形、采集时间与 PASS/FAIL。超限时暂停并保留记录。"""
    return call("scope_measure", {"test_point_id": test_point_id,
                                  "channel": channel, "meas_type": meas_type})


@mcp.tool()
def report_export(plan_id: str = "") -> dict:
    """导出包含步骤、波形、测量值、采集时间、结论与异常记录的测试报告，返回文件路径。"""
    return call("report_export", {"plan_id": plan_id} if plan_id else {})


if __name__ == "__main__":
    sys.stderr.write(f"[pcb-lab] stdio MCP server ready, {len(TOOL_NAMES)} tools: {', '.join(TOOL_NAMES)}\n")
    mcp.run(transport="stdio")
