"""设备后端：把"具体机械臂/相机/示波器"从 Executor 里隔离出去。

阶段一用 MockBackend：完全确定性、可复现、无硬件、无第三方依赖。
阶段二把 backend 换成 CoppeliaSimBackend，Executor 与 NanoBot 侧工具 schema 不变。
"""
from __future__ import annotations

import csv
import json
import os
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class BackendNotAvailable(RuntimeError):
    """后端依赖缺失或仿真器未启动。"""


class InstrumentError(RuntimeError):
    """仪器报错，对应 README 的"仪器报错即暂停"。"""


def load_position_file(path: Path) -> dict[str, dict[str, Any]]:
    """解析 KiCad `pcb export pos` 风格 CSV，以 Val 列作为测点 ID。"""
    points: dict[str, dict[str, Any]] = {}
    with open(path, newline="", encoding="utf-8") as f:
        lines = [ln for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
    reader = csv.DictReader(
        lines, fieldnames=["Ref", "Val", "Package", "PosX", "PosY", "Rot", "Side"]
    )
    for row in reader:
        val = (row.get("Val") or "").strip()
        if not val or val.upper() == "VAL":
            continue
        try:
            x, y = float(row["PosX"]), float(row["PosY"])
        except (KeyError, TypeError, ValueError):
            continue
        points[val] = {
            "ref": (row.get("Ref") or "").strip(),
            "x_mm": x,
            "y_mm": y,
            "rot_deg": float(row.get("Rot") or 0.0),
            "side": (row.get("Side") or "top").strip(),
            "package": (row.get("Package") or "").strip(),
        }
    return points


class Backend:
    """所有后端必须实现的接口。Executor 只依赖这一层。"""

    name = "base"

    def state(self) -> dict[str, Any]: ...
    def locate(self, board_id: str) -> dict[str, Any]: ...
    def plan_trajectory(self, test_point_id: str) -> dict[str, Any]: ...
    def move(self, test_point_id: str) -> dict[str, Any]: ...
    def contact(self, test_point_id: str) -> dict[str, Any]: ...
    def power_on(self) -> dict[str, Any]: ...
    def measure(self, test_point_id: str, channel: str, meas_type: str) -> dict[str, Any]: ...


class MockBackend(Backend):
    """确定性假设备。故障注入通过环境变量 PCB_FAULT 控制，用于演示异常暂停。

    PCB_FAULT 可选值：
      low_confidence   视觉定位置信度低于阈值 -> 暂停
      over_voltage     测量超限 -> 暂停
      instrument_error 示波器报错 -> 暂停
    """

    name = "mock"

    def __init__(self, root: Path, profile: dict, thresholds: dict):
        self.root = root
        self.profile = profile
        self.thresholds = thresholds
        self.points = load_position_file(root / "boards" / profile["position_file"])
        self.fault = os.environ.get("PCB_FAULT", "").strip()
        self._servo = False
        self._power = False
        self._position = {"x_mm": 50.0, "y_mm": 30.0, "z_mm": 10.0}

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def state(self) -> dict[str, Any]:
        return {
            "backend": self.name,
            "servo": "on" if self._servo else "off",
            "power": "on" if self._power else "off",
            "position": dict(self._position),
            "error_code": 0,
            "timestamp": self._now(),
        }

    def locate(self, board_id: str) -> dict[str, Any]:
        conf = 0.42 if self.fault == "low_confidence" else 0.96
        return {
            "board_id": board_id,
            "fiducials": list(self.profile.get("fiducials", [])),
            "transform": {
                "origin_x_mm": self.profile["fixture"]["origin_x_mm"],
                "origin_y_mm": self.profile["fixture"]["origin_y_mm"],
                "rotation_deg": self.profile["fixture"]["rotation_deg"],
            },
            "test_points": {
                pid: {"x_mm": p["x_mm"], "y_mm": p["y_mm"]}
                for pid, p in self.points.items()
                if pid in self.thresholds
            },
            "confidence": conf,
            "camera": "fixed_top_view_mock",
            "timestamp": self._now(),
        }

    def plan_trajectory(self, test_point_id: str) -> dict[str, Any]:
        p = self.points[test_point_id]
        start = self._position
        # 三段：抬升 -> 平移 -> 下降到探针接近高度。真机/仿真里换成 IK + 碰撞检测。
        waypoints = [
            {"x_mm": start["x_mm"], "y_mm": start["y_mm"], "z_mm": 10.0},
            {"x_mm": p["x_mm"], "y_mm": p["y_mm"], "z_mm": 10.0},
            {"x_mm": p["x_mm"], "y_mm": p["y_mm"], "z_mm": 2.0},
        ]
        distance = abs(p["x_mm"] - start["x_mm"]) + abs(p["y_mm"] - start["y_mm"])
        return {
            "test_point_id": test_point_id,
            "waypoints": waypoints,
            "distance_mm": round(distance, 3),
            "speed_mm_s": min(self.profile["work_envelope"]["max_speed_mm_s"], 20.0),
            "estimated_s": round(distance / 20.0 + 0.4, 3),
            "collision_free": True,
        }

    def move(self, test_point_id: str) -> dict[str, Any]:
        p = self.points[test_point_id]
        self._servo = True
        self._position = {"x_mm": p["x_mm"], "y_mm": p["y_mm"], "z_mm": 2.0}
        return {
            "test_point_id": test_point_id,
            "position": dict(self._position),
            "servo": "on",
            "timestamp": self._now(),
        }

    def contact(self, test_point_id: str) -> dict[str, Any]:
        self._position["z_mm"] = 0.0
        return {
            "test_point_id": test_point_id,
            "contact_force_n": 0.8,
            "z_mm": 0.0,
            "contact_ok": True,
            "timestamp": self._now(),
        }

    def power_on(self) -> dict[str, Any]:
        self._power = True
        return {"power": "on", "supply": "current_limited_mock", "timestamp": self._now()}

    def measure(self, test_point_id: str, channel: str, meas_type: str) -> dict[str, Any]:
        if self.fault == "instrument_error":
            raise InstrumentError("SCPI :MEAS:VOLT? timeout (mock scope)")
        spec = self.thresholds[test_point_id]
        # 固定 seed 保证同一任务重复测量结果可复现、可与人工基准比较。
        rng = random.Random(sum(ord(c) for c in test_point_id))
        value = round(spec["expected"] + rng.uniform(-0.012, 0.012), 4)
        if self.fault == "over_voltage":
            value = round(spec["max"] + 0.42, 4)
        # 简化的上电稳态波形：指数趋近稳态 + 微小纹波。
        waveform = [
            round(value * (1 - pow(2.718281828, -i / 12.0)) + rng.uniform(-0.006, 0.006), 4)
            for i in range(60)
        ]
        ts = self._now()
        return {
            "test_point_id": test_point_id,
            "net": spec["net"],
            "meas_type": meas_type,
            "channel": channel,
            "value": value,
            "unit": spec["unit"],
            "min": spec["min"],
            "max": spec["max"],
            "waveform": waveform,
            "waveform_points": len(waveform),
            "instrument": "MOCK-SCOPE (PyVISA-sim compatible)",
            "timestamp": ts,
        }


class CoppeliaSimBackend(Backend):
    """阶段二接入点（骨架）。

    在 CoppeliaSim 里建一个 scene：机械臂 + 俯视 vision sensor + 探针 +
    volumetric proximity sensor + 由 KiCad STEP/GLB 导入的板卡模型。
    然后通过 ZeroMQ Remote API 连进来：

        from coppeliasim_zmqremoteapi_client import RemoteAPIClient
        client = RemoteAPIClient()
        self.sim = client.getObject('sim')
        # IK:            sim.getObject('/ProbeTip'), sim.setObjectPosition(...)
        # 视觉:          sim.getVisionSensorImg(sensor_handle)
        # 接近/接触:     sim.checkProximitySensor(...), sim.readProximitySensor(...)
        # 力:            sim.readForceSensor(force_handle)

    其余方法把 MockBackend 的返回值替换成上述真实读数即可，
    Executor / MCP tools / NanoBot Skill 全部不用改。
    """

    name = "coppeliasim"

    def __init__(self, root: Path, profile: dict, thresholds: dict):
        self.root, self.profile, self.thresholds = root, profile, thresholds
        self.sim = None
        self.points = load_position_file(root / "boards" / profile["position_file"])

    def connect(self) -> None:
        try:
            from coppeliasim_zmqremoteapi_client import RemoteAPIClient
        except ImportError as exc:
            raise BackendNotAvailable(
                "CoppeliaSim 后端需要 `pip install coppeliasim-zmqremoteapi-client` "
                "并启动 CoppeliaSim 的 ZeroMQ Remote API 服务"
            ) from exc
        self.sim = RemoteAPIClient().getObject("sim")

    def _require(self):
        if self.sim is None:
            raise BackendNotAvailable("请先调用 CoppeliaSimBackend.connect()")
        return self.sim

    def state(self):
        self._require()
        return {"backend": self.name, "connected": True}

    def locate(self, board_id):
        raise BackendNotAvailable("阶段二实现：vision sensor 图像 -> 测点匹配与置信度")

    def plan_trajectory(self, test_point_id):
        raise BackendNotAvailable("阶段二实现：CoppeliaSim IK + OMPL + 最小距离校验")

    def move(self, test_point_id):
        raise BackendNotAvailable("阶段二实现：sim.setObjectPosition / IK 求解")

    def contact(self, test_point_id):
        raise BackendNotAvailable("阶段二实现：proximity sensor + force sensor 判定接触")

    def power_on(self):
        raise BackendNotAvailable("真机动作：应由人工确认后由限流电源执行")

    def measure(self, test_point_id, channel, meas_type):
        raise BackendNotAvailable("阶段二实现：仍可复用 PyVISA-sim 或接真实示波器 SCPI")


def build_backend(name: str | None, root: Path, profile: dict, thresholds: dict) -> Backend:
    name = (name or os.environ.get("PCB_BACKEND") or "mock").strip().lower()
    if name == "mock":
        return MockBackend(root, profile, thresholds)
    if name == "coppeliasim":
        return CoppeliaSimBackend(root, profile, thresholds)
    raise BackendNotAvailable(f"未知后端 {name!r}，可用：mock | coppeliasim")
