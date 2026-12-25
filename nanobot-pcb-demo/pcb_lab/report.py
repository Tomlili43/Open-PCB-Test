"""报告导出：步骤、波形、测量值、采集时间、结论、异常与执行记录。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def export_report(ex, plan_id: str) -> dict[str, Any]:
    d: Path = ex.out_dir / plan_id
    d.mkdir(parents=True, exist_ok=True)
    trace_path = d / "trace.jsonl"
    events = []
    if trace_path.exists():
        for line in trace_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                events.append(json.loads(line))

    plan = ex.plans[plan_id]
    thr = plan["threshold"]
    measurement = next((e["payload"] for e in events if e["event"] == "measurement"), None)
    approved = next((e["payload"] for e in events if e["event"] == "plan_approved"), None)
    pauses = [e for e in events if e["event"] in ("instrument_error",) or e["payload"].get("paused")]
    measured_ok = bool(measurement and measurement.get("passed"))
    verdict = "PASS" if measured_ok and not pauses else "PAUSED"

    measurement_path = d / "measurement.json"
    measurement_path.write_text(
        json.dumps(measurement or {"note": "本次运行未取得有效测量值"}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = [
        f"# PCB 自动测试报告 · {plan_id}",
        "",
        f"- 生成时间：{datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        f"- 板卡：{ex.profile['board_id']} / 版本 {ex.profile['revision']}",
        f"- 后端：{ex.backend.name}（阶段一零硬件仿真）",
        f"- 审核人：{approved['approver'] if approved else '未审核'}",
        f"- 结论：**{verdict}**",
        "",
        "## 测试任务",
        "",
        f"- 测点：{plan['test_point_id']}（网络 {thr['net']}）",
        f"- 测量类型：{plan['meas_type']}",
        f"- 预期范围：[{thr['min']}, {thr['max']}] {thr['unit']}（{thr['source']}）",
        f"- 计划中的预期范围：{plan['expected_range']}",
        "",
        "## 执行步骤",
        "",
        "| # | 时间 | 事件 | 摘要 |",
        "| --- | --- | --- | --- |",
    ]
    for i, e in enumerate(events, 1):
        p = e["payload"]
        if e["event"] == "measurement":
            summary = f"{p['value']}{p['unit']} / {p['verdict']}"
        elif e["event"] == "arm_move_dry_run":
            t = p["trajectory"]
            summary = f"dry_run，{len(t['waypoints'])} 个路点，{t['distance_mm']} mm，无碰撞={t['collision_free']}"
        elif e["event"] == "plan_approved":
            summary = f"工程师 {p['approver']} 签发审批 token"
        elif e["event"] == "plan_submitted":
            summary = f"测点 {p['test_point_id']} / {p['meas_type']} / 预期 {p['expected_range']}"
        elif e["event"] == "approval_consumed":
            summary = f"动作 {p['action']} 消费一次性 token（审核人 {p['approver']}）"
        elif e["event"] == "arm_move":
            t = p["trajectory"]
            summary = f"实际移动至 {p['test_point_id']}，{t['distance_mm']} mm"
        elif e["event"] == "arm_moved":
            summary = f"位置 {p['position']}，伺服 {p['servo']}"
        elif e["event"] == "probe_contact":
            summary = f"接触力 {p['contact_force_n']} N，z={p['z_mm']} mm"
        elif e["event"] == "vision_locate":
            summary = f"置信度 {p['confidence']}"
        elif e["event"] == "paused":
            summary = f"暂停 {p.get('code')}：{p.get('reason')}"
        else:
            summary = json.dumps(p, ensure_ascii=False)[:110]
        lines.append(f"| {i} | {e['ts']} | `{e['event']}` | {summary.replace('|', '/')} |")

    lines += ["", "## 测量数据", ""]
    if measurement:
        wf = measurement["waveform"]
        lines += [
            f"- 测量值：**{measurement['value']} {measurement['unit']}**",
            f"- 判定：{measurement['verdict']}（阈值 [{measurement['min']}, {measurement['max']}]）",
            f"- 采集时间：{measurement['timestamp']}",
            f"- 通道：{measurement['channel']} · 仪器：{measurement['instrument']}",
            f"- 波形点数：{measurement['waveform_points']}；前 8 点：{wf[:8]}",
            f"- 波形数据：见 `measurement.json` 的 `waveform` 字段",
        ]
    else:
        lines.append("- 本次运行未取得有效测量值（流程在采集前暂停）。")

    lines += ["", "## 异常与暂停", ""]
    if pauses or verdict != "PASS":
        lines.append(f"- 结论为 {verdict}，触发暂停条件；已发生的执行记录完整保留在 `trace.jsonl`。")
        lines.append("- 请工程师按 README 的「异常即暂停」约定介入处理后重新提交计划。")
    else:
        lines.append("- 无异常。")

    lines += [
        "",
        "## 复现与追溯",
        "",
        f"- 完整执行记录：`{trace_path}`（{len(events)} 条事件）",
        f"- 测量原始数据：`{measurement_path}`",
        "- 固定随机种子，同一任务可重复测量，用于统计成功率、耗时与测量偏差，并与人工测量基准比较。",
        "",
        "> 本板卡、测点与测量值均为阶段一演示用的虚构数据，不代表任何真实硬件测量结果。",
        "",
    ]
    report_path = d / "report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")

    return {
        "ok": True,
        "plan_id": plan_id,
        "verdict": verdict,
        "report_path": str(report_path),
        "measurement_path": str(measurement_path),
        "trace_path": str(trace_path),
        "trace_events": len(events),
        "steps": [e["event"] for e in events],
    }
