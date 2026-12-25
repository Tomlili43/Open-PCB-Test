#!/usr/bin/env python3
"""异常实录演示：测量超限时暂停、保留执行记录，并导出 PAUSED 报告。

对应 README 的「定位失败或测量超限时能暂停，保留执行记录」验收目标。

    python3 demo/run_anomaly_demo.py
    python3 demo/run_anomaly_demo.py --fault low_confidence
    python3 demo/run_anomaly_demo.py --fault instrument_error
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from run_demo import six_steps  # noqa: E402
from pcb_lab.tools import get_executor, call  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段一异常暂停演示")
    ap.add_argument("--fault", default="over_voltage",
                    choices=["low_confidence", "over_voltage", "instrument_error"])
    args = ap.parse_args()
    os.environ["PCB_FAULT"] = args.fault
    os.environ["PCB_DEMO_ROOT"] = str(ROOT)

    print(f"\n>>> 注入故障：PCB_FAULT={args.fault}\n")
    ex = get_executor(ROOT)
    out = six_steps(ex)

    print("\n--- 暂停后的处置 ---")
    print("1. 停止所有后续设备动作（Skill 的硬约束）")
    print("2. 向工程师说明暂停原因与 code")
    print("3. 保留已发生的执行记录，并导出 PAUSED 报告")

    pid = out.get("plan_id")
    if pid:
        rep = call("report_export", {"plan_id": pid}, executor=ex)
        print(f"4. report_export -> verdict={rep.get('verdict')} "
              f"trace_events={rep.get('trace_events')}")
        print(f"   报告：{rep.get('report_path')}")
    else:
        d = ROOT / "output" / "runs" / "unassigned"
        print(f"4. 计划未提交，事件已写入 {d / 'trace.jsonl'}")

    print("\n>>> 处置完成。重新测量需重新提交并审核计划（防重放）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
