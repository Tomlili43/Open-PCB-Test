#!/usr/bin/env python3
"""用 PyVISA-sim 读取虚拟示波器，无需连接硬件。"""

from pathlib import Path

import pyvisa


def main() -> None:
    config = Path(__file__).resolve().parent.parent / "instruments" / "mock_scope.yaml"
    resource = "TCPIP::192.168.0.99::INSTR"

    # @sim 指定仿真后端；资源地址由 YAML 定义。
    manager = pyvisa.ResourceManager(f"{config}@sim")
    try:
        scope = manager.open_resource(resource)
        try:
            scope.write_termination = "\n"
            scope.read_termination = "\n"
            scope.timeout = 2000  # 毫秒

            print("仪器信息：", scope.query("*IDN?").strip())
            scope.write(":CHAN CH2")
            print("当前通道：", scope.query(":CHAN?").strip())
            scope.write(":TIM 0.002000")
            print("时基（秒）：", scope.query(":TIM?").strip())
            voltage = float(scope.query(":MEAS:VOLT?"))
            print(f"模拟电压：{voltage:.3f} V")
            # print("仪器错误状态：", scope.query(":SYST:ERR?").strip())
        finally:
            scope.close()
    finally:
        manager.close()


if __name__ == "__main__":
    main()
