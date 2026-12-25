"""测试执行器：唯一允许触碰设备的出口。

对应 README 的约束：
- 设备驱动只接受执行器确认过的动作；
- 上电、接触测点、超出已批准范围须工程师确认；
- 定位不确定、仪器报错、超限时暂停并保留执行记录。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .backends import Backend, BackendNotAvailable, InstrumentError, build_backend


class Paused(Exception):
    """可预期的暂停条件。tools 层会转成结构化返回值，不向 Agent 抛异常。"""

    def __init__(self, code: str, reason: str, hint: str = "", detail: Any = None):
        super().__init__(reason)
        self.code, self.reason, self.hint, self.detail = code, reason, hint, detail

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "paused": True,
            "code": self.code,
            "reason": self.reason,
            "hint": self.hint or "请工程师介入处理；已发生的执行记录保留在 trace.jsonl",
            "detail": self.detail,
        }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Executor:
    def __init__(self, root: Path | str, backend_name: str | None = None):
        self.root = Path(root).resolve()
        self.profile = json.loads((self.root / "boards" / "board-profile.json").read_text(encoding="utf-8"))
        raw_thresholds = json.loads((self.root / "boards" / "thresholds.json").read_text(encoding="utf-8"))
        # 下划线开头的键是文件内注释（如 _note），不是测点
        self.thresholds = {k: v for k, v in raw_thresholds.items() if not k.startswith("_")}
        self.backend: Backend = build_backend(backend_name, self.root, self.profile, self.thresholds)
        self.plans: dict[str, dict] = {}
        self.tokens: dict[str, dict] = {}
        self._used: set[tuple[str, str, str]] = set()
        self.plan_id: str | None = None
        self._pending_events: list[dict] = []
        self._written: list[dict] = []
        self.out_dir = self.root / "output" / "runs"

    # ---------- 执行记录 ----------
    def _trace(self, event: str, payload: dict[str, Any]) -> None:
        rec = {"seq": len(self._pending_events) + len(self._written), "ts": _now(),
               "event": event, "payload": payload}
        if self.plan_id:
            self._write(rec)
        else:
            self._pending_events.append(rec)

    def _write(self, rec: dict) -> None:
        d = self.out_dir / (self.plan_id or "unassigned")
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "trace.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._written.append(rec)

    def flush_pending(self, folder: str = "unassigned") -> str | None:
        """计划尚未提交就暂停时，把缓存事件落盘，保证"暂停后保留执行记录"。"""
        if not self._pending_events:
            return None
        d = self.out_dir / folder
        d.mkdir(parents=True, exist_ok=True)
        path = d / "trace.jsonl"
        with open(path, "a", encoding="utf-8") as f:
            for rec in self._pending_events:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._written.extend(self._pending_events)
        self._pending_events.clear()
        return str(path)

    def status(self) -> dict[str, Any]:
        return {
            "backend": self.backend.name,
            "board_id": self.profile["board_id"],
            "plan_id": self.plan_id,
            "plan_count": len(self.plans),
            "trace_events": len(self._pending_events) + len(self._written),
            "test_points": sorted(k for k in self.thresholds if not k.startswith("_")),
            "confirmation_required": self.profile["confirmation_required"],
            "pause_on": self.profile["pause_on"],
        }

    # ---------- 计划与审批 ----------
    def submit_plan(self, plan: dict[str, Any]) -> dict[str, Any]:
        required = ["board_version", "test_point_id", "meas_type", "expected_range"]
        missing = [k for k in required if k not in plan]
        if missing:
            raise Paused("invalid_plan", f"测试计划缺少字段：{missing}",
                         "测试任务应包含板卡版本、测点标识、测量类型、预期范围和人工批准状态")
        pid = plan["test_point_id"]
        if pid not in self.thresholds:
            raise Paused("unknown_test_point", f"测点 {pid} 不在经确认的测点资料白名单内",
                         "只允许访问 board-profile.json + thresholds.json 中登记的测点")
        if plan["board_version"] != self.profile["revision"]:
            raise Paused("board_version_mismatch",
                         f"板卡版本 {plan['board_version']} 与夹具上的 {self.profile['revision']} 不一致")

        self.plan_id = "run-" + uuid.uuid4().hex[:8]
        record = dict(plan)
        record.update({"plan_id": self.plan_id, "approved": False, "created_at": _now(),
                       "threshold": self.thresholds[pid]})
        self.plans[self.plan_id] = record
        # 先落盘 submit_plan 之前的事件（如视觉定位），保证时间顺序与 seq 连续
        for rec in self._pending_events:
            self._write(rec)
        self._pending_events.clear()
        self._trace("plan_submitted", record)
        return {
            "plan_id": self.plan_id,
            "approved": False,
            "pending_confirmations": self.profile["confirmation_required"],
            "requires_human_approval": True,
            "next": "工程师审核后调用 executor_approve(plan_id, approver) 获取一次性审批 token",
        }

    def approve(self, plan_id: str, approver: str) -> dict[str, Any]:
        if plan_id not in self.plans:
            raise Paused("unknown_plan", f"未知 plan_id：{plan_id}")
        if not approver.strip():
            raise Paused("invalid_approver", "审核人不能为空")
        token = "tok-" + uuid.uuid4().hex[:12]
        self.tokens[token] = {"plan_id": plan_id, "approver": approver, "created_at": _now()}
        self.plans[plan_id]["approved"] = True
        self._trace("plan_approved", {"plan_id": plan_id, "approver": approver})
        return {
            "approval_token": token,
            "plan_id": plan_id,
            "approver": approver,
            "scope": "仅对该 plan 内已登记测点有效；每个动作只能使用一次，防重放",
        }

    def _require_token(self, action: str, token: str, args: dict[str, Any]) -> None:
        meta = self.tokens.get(token)
        if not meta:
            raise Paused("approval_required", f"动作 {action} 需要工程师签发的一次性审批 token",
                         "先 executor_submit_plan，再由工程师调用 executor_approve")
        if meta["plan_id"] != self.plan_id:
            raise Paused("token_plan_mismatch", "审批 token 与当前 plan_id 不匹配")
        key = (token, action, json.dumps(args, sort_keys=True, ensure_ascii=False))
        if key in self._used:
            raise Paused("token_replay", "该 token 已用于这一动作，拒绝重放",
                         "如需重复测量，请重新提交并审核计划")
        self._used.add(key)
        self._trace("approval_consumed", {"action": action, "approver": meta["approver"]})

    # ---------- 执行约束 ----------
    def _check_limits(self, test_point_id: str, trajectory: dict) -> None:
        env = self.profile["work_envelope"]
        p = self.backend.points.get(test_point_id)
        if p is None:
            raise Paused("unknown_test_point", f"测点 {test_point_id} 不在测点位置文件中")
        for wp in trajectory["waypoints"]:
            if not (env["x_mm"][0] <= wp["x_mm"] <= env["x_mm"][1]
                    and env["y_mm"][0] <= wp["y_mm"] <= env["y_mm"][1]
                    and env["z_mm"][0] <= wp["z_mm"] <= env["z_mm"][1]):
                raise Paused("out_of_envelope", "轨迹超出允许的工作区域",
                             "需工程师重新确认测试范围", {"waypoint": wp, "envelope": env})
        if trajectory["speed_mm_s"] > env["max_speed_mm_s"]:
            raise Paused("out_of_envelope", "轨迹速度超过上限")

    # ---------- 设备动作 ----------
    def locate(self, board_id: str) -> dict[str, Any]:
        if board_id != self.profile["board_id"]:
            raise Paused("unknown_board", f"未知板卡 {board_id}")
        r = self.backend.locate(board_id)
        self._trace("vision_locate", {"confidence": r["confidence"], "board_id": board_id})
        if r["confidence"] < self.profile["vision_confidence_min"]:
            raise Paused("vision_low_confidence",
                         f"视觉定位置信度 {r['confidence']} 低于阈值 {self.profile['vision_confidence_min']}",
                         "暂停并检查板卡姿态、光照与定位标记", {"confidence": r["confidence"]})
        return r

    def move(self, test_point_id: str, approval_token: str, dry_run: bool = True) -> dict[str, Any]:
        self._require_token("arm_move_to", approval_token,
                            {"test_point_id": test_point_id, "dry_run": dry_run})
        traj = self.backend.plan_trajectory(test_point_id)
        self._check_limits(test_point_id, traj)
        self._trace("arm_move_dry_run" if dry_run else "arm_move",
                    {"test_point_id": test_point_id, "dry_run": dry_run, "trajectory": traj})
        if dry_run:
            return {"ok": True, "dry_run": True, "moved": False, "trajectory": traj,
                    "next": "校验通过后以 dry_run=false 实际移动"}
        r = self.backend.move(test_point_id)
        self._trace("arm_moved", r)
        return {"ok": True, "dry_run": False, "moved": True, **r}

    def contact(self, test_point_id: str, approval_token: str) -> dict[str, Any]:
        self._require_token("arm_contact", approval_token, {"test_point_id": test_point_id})
        r = self.backend.contact(test_point_id)
        self._trace("probe_contact", r)
        if r.get("contact_force_n", 0) > self.profile["work_envelope"]["max_contact_force_n"]:
            raise Paused("out_of_envelope", "接触力超过上限")
        return {"ok": True, **r}

    def power_on(self, approval_token: str) -> dict[str, Any]:
        self._require_token("arm_power_on", approval_token, {})
        r = self.backend.power_on()
        self._trace("power_on", r)
        return {"ok": True, **r}

    def measure(self, test_point_id: str, channel: str, meas_type: str) -> dict[str, Any]:
        if test_point_id not in self.thresholds:
            raise Paused("unknown_test_point", f"测点 {test_point_id} 未登记测量阈值")
        try:
            r = self.backend.measure(test_point_id, channel, meas_type)
        except InstrumentError as exc:
            self._trace("instrument_error", {"error": str(exc)})
            raise Paused("instrument_error", f"仪器报错：{exc}", "检查示波器连接与 SCPI 配置") from exc
        passed = r["min"] <= r["value"] <= r["max"]
        r["passed"] = passed
        r["verdict"] = "PASS" if passed else "FAIL"
        self._trace("measurement", r)
        if not passed:
            raise Paused("out_of_threshold",
                         f"测量值 {r['value']}{r['unit']} 超出预期范围 [{r['min']}, {r['max']}]",
                         "暂停并提示人工处理，已发生的执行记录保留",
                         {"value": r["value"], "min": r["min"], "max": r["max"]})
        return {"ok": True, **r}

    # ---------- 报告 ----------
    def export(self, plan_id: str | None = None) -> dict[str, Any]:
        pid = plan_id or self.plan_id
        if not pid or pid not in self.plans:
            raise Paused("unknown_plan", "没有可导出的已提交计划")
        from .report import export_report
        return export_report(self, pid)
