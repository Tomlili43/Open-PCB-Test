# 板卡、测点与阈值数据格式

阶段一用 JSON/CSV 避免额外依赖；数据格式对齐真实工具链，便于阶段二替换。

| 文件 | 对应真实来源 | 用途 |
| --- | --- | --- |
| `boards/dev-board-v1-pos.csv` | `kicad-cli pcb export pos` 位置文件 | 测点 XY 坐标、旋转、正反面 |
| `boards/board-profile.json` | 夹具资料 + 允许的测试范围 | 限位盒、定位标记、审批与暂停规则 |
| `boards/thresholds.json` | BOM 公差 / ngspice 预期值 | 预期范围、通道、测量类型 |
| `instruments/mock_scope.yaml` | PyVISA-sim 虚拟示波器 | 可选的真实 SCPI 假仪器路径 |

CSV 表头为 KiCad 风格 `# Ref,Val,Package,PosX,PosY,Rot,Side`，
以 `Val` 列作为测点 ID（如 `TP_3V3`），`FIDUCIAL` 行是光学定位标记。
`load_position_file()` 在 `pcb_lab/backends.py`。

阶段二可把位置文件升级为 ODB++ / IPC-2581 + Gerber 阻焊层校验测点可达性
（飞针测试行业的做法），板卡 3D 模型用 `kicad-cli pcb export step` / `export glb`
导入 CoppeliaSim 或 Isaac Sim。

已登记测点：

| 测点 | 网络 | 预期 | 范围 | 通道 |
| --- | --- | --- | --- | --- |
| `TP_3V3` | 3V3 | 3.3 V | 3.135–3.465 V | CH1 |
| `TP_1V8` | 1V8 | 1.8 V | 1.71–1.89 V | CH1 |
| `TP_VIN` | VIN | 5.0 V | 4.75–5.25 V | CH2 |
| `TP_GND` | GND | 0.0 V | −0.05–0.05 V | CH1 |
