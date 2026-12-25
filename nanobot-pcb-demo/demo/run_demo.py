#!/usr/bin/env python3
"""阶段一案例：不装 NanoBot、不接硬件，跑通完整六步 PCB 测试闭环。

同一套 TOOLS 也会被 pcb_lab/server.py 注册成 NanoBot 的 MCP 工具，
所以这里打印的调用序列就是 NanoBot Agent 会走的工具调用链。

    python3 demo/run_demo.py                       # 正常路径
    python3 demo/run_demo.py --fault low_confidence
    python3 demo/run_demo.py --fault over_voltage
    python3 demo/run_demo.py --fault instrument_error
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PCB_DEMO_ROOT", str(ROOT))

from pcb_lab.tools import get_executor, call  # noqa: E402


def _brief(result: dict, keys: list[str]) -> str:
    parts = []
    for k in keys:
        if k in result:
            v = result[k]
            if isinstance(v, (dict, list)) and len(str(v)) > 70:
                v = str(v)[:67] + "..."
            parts.append(f"{k}={v}")
    return "  ".join(parts)


def show(n: int, label: str, tool: str, args: dict, result: dict, keys: list[str]) -> None:
    arg_str = ", ".join(f"{k}={v!r}" for k, v in args.items())
    print(f"\n[{n}/6] {label}")
    print(f"       -> {tool}({arg_str})")
    if result.get("paused"):
        print(f"       !! PAUSED  code={result.get('code')}")
        print(f"       !! reason={result.get('reason')}")
        print(f"       !! hint={result.get('hint')}")
    else:
        print(f"       <- {_brief(result, keys)}")


def six_steps(ex) -> dict:
    print("=" * 78)
    print("阶段一案例 · NanoBot MCP 工具调用链（mock 后端，零硬件）")
    print("=" * 78)

    r = call("executor_status", executor=ex)
    print(f"\n[init] executor_status -> {_brief(r, ['backend', 'board_id', 'test_points', 'pause_on'])}")

    pid = "TP_3V3"
    plan_args = {
        "board_version": "v1.0",
        "test_point_id": pid,
        "meas_type": "dc_voltage",
        "expected_range": "3.135-3.465 V",
        "goal": "检查 3V3 电源轨的稳态电压",
    }

    r1 = call("vision_locate", {"board_id": "dev-board-v1"}, executor=ex)
    show(1, "视觉定位：确认板卡姿态与测点位置", "vision_locate",
         {"board_id": "dev-board-v1"}, r1, ["confidence", "fiducials", "test_points"])
    if r1.get("paused"):
        return {"paused_at": "vision_locate", "result": r1}

    r2 = call("executor_submit_plan", plan_args, executor=ex)
    show(2, "生成结构化测试计划，等待人工审核", "executor_submit_plan",
         plan_args, r2, ["plan_id", "approved", "pending_confirmations"])
    if r2.get("paused"):
        return {"paused_at": "executor_submit_plan", "result": r2}
    plan_id = r2["plan_id"]

    r3 = call("executor_approve", {"plan_id": plan_id, "approver": "王五（工程师）"}, executor=ex)
    show(3, "工程师审核并签发一次性审批 token", "executor_approve",
         {"plan_id": plan_id, "approver": "王五（工程师）"}, r3, ["approval_token", "scope"])
    token = r3.get("approval_token", "")

    r4 = call("arm_move_to", {"test_point_id": pid, "approval_token": token, "dry_run": True}, executor=ex)
    traj = r4.get("trajectory", {})
    show(4, "dry_run 轨迹校验 -> 实际移动 -> 上电 -> 探针接触", "arm_move_to",
         {"test_point_id": pid, "dry_run": True}, r4, ["dry_run", "moved"])
    if not r4.get("paused"):
        print(f"       轨迹：{traj.get('waypoints')}  距离 {traj.get('distance_mm')} mm  "
              f"无碰撞={traj.get('collision_free')}")
    if r4.get("paused"):
        return {"paused_at": "arm_move_to", "result": r4}

    for tool, args, label in [
        ("arm_move_to", {"test_point_id": pid, "approval_token": token, "dry_run": False}, "实际移动"),
        ("arm_power_on", {"approval_token": token}, "上电（需人工确认）"),
        ("arm_contact", {"test_point_id": pid, "approval_token": token}, "探针接触（需人工确认）"),
    ]:
        rr = call(tool, args, executor=ex)
        print(f"       -> {tool}({', '.join(f'{k}={v!r}' for k, v in args.items())})")
        if rr.get("paused"):
            print(f"       !! PAUSED code={rr['code']} reason={rr['reason']}")
            return {"paused_at": tool, "result": rr}
        print(f"       <- {label} 完成")
    print(f"       <- arm_get_state: {_brief(call('arm_get_state', executor=ex), ['servo', 'power', 'position'])}")

    r5 = call("scope_measure", {"test_point_id": pid, "channel": "CH1", "meas_type": "dc_voltage"}, executor=ex)
    show(5, "示波器采集与阈值判定", "scope_measure",
         {"test_point_id": pid, "channel": "CH1", "meas_type": "dc_voltage"},
         r5, ["value", "unit", "passed", "verdict", "waveform_points", "timestamp"])
    if r5.get("paused"):
        return {"paused_at": "scope_measure", "result": r5, "plan_id": plan_id}

    r6 = call("report_export", {"plan_id": plan_id}, executor=ex)
    show(6, "导出报告并回流数据", "report_export", {"plan_id": plan_id},
         r6, ["verdict", "trace_events", "report_path"])
    return {"paused_at": None, "result": r6, "plan_id": plan_id}


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段一 PCB 测试闭环演示")
    ap.add_argument("--fault", default="", choices=["", "low_confidence", "over_voltage", "instrument_error"],
                    help="注入故障以演示异常暂停")
    args = ap.parse_args()
    if args.fault:
        os.environ["PCB_FAULT"] = args.fault
    else:
        os.environ.pop("PCB_FAULT", None)

    ex = get_executor(ROOT)
    out = six_steps(ex)

    print("\n" + "=" * 78)
    if out["paused_at"]:
        print(f"结论：PAUSED（在 {out['paused_at']} 暂停）")
        print("已按 README 的「异常即暂停」停止后续动作，执行记录保留在 trace.jsonl。")
    else:
        print("结论：PASS（六步闭环跑通）")
    pid = out.get("plan_id")
    if pid:
        d = ROOT / "output" / "runs" / pid
        print(f"产物目录：{d}")
        for name in ("trace.jsonl", "measurement.json", "report.md"):
            if (d / name).exists():
                print(f"  - {name}")
    else:
        d = ROOT / "output" / "runs" / "unassigned"
        if (d / "trace.jsonl").exists():
            print(f"产物目录：{d}\n  - trace.jsonl（暂停前的执行记录）")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
