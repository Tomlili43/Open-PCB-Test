# NanoBot × PCB 测试 · 阶段一案例项目

零硬件、零第三方依赖，把 `Open-PCB-Test` README 里的六步闭环跑成一条**可复现的工具调用链**。
同时给出 NanoBot 的两种扩展方式：**Skill**（流程与边界）与 **MCP Tool**（设备动作）。

案例任务：检查虚构低压开发板 `dev-board-v1` 的 `TP_3V3` 电源轨稳态电压（3.135–3.465 V）。

## 1. 先跑起来

```bash
cd /Users/whitetree/Code/Python/Open-PCB-Test/nanobot-pcb-demo

python3 demo/run_demo.py                 # 正常路径，六步闭环 PASS
python3 demo/run_anomaly_demo.py         # 测量超限 -> 暂停 -> 导出 PAUSED 报告
python3 demo/run_demo.py --fault low_confidence    # 定位不确定 -> 暂停
python3 demo/run_demo.py --fault instrument_error  # 仪器报错 -> 暂停
```

不需要装任何包（Python 3.10+）。`run_demo.py` 打印的每一行 `-> tool(...)` 就是
NanoBot Agent 会发起的 MCP 工具调用。产物在 `output/runs/<plan_id>/`：

| 文件 | 内容 |
| --- | --- |
| `trace.jsonl` | 逐步执行记录（含审批消费、暂停事件），对应"结果追溯" |
| `measurement.json` | 测量值、60 点上电稳态波形、采集时间、PASS/FAIL |
| `report.md` | 步骤、波形、测量值、结论、异常、复现说明 |

### PyVISA-sim 入门：虚拟示波器

在 `nanobot-pcb-demo` 目录中安装依赖并运行：

```bash
python3 -m pip install pyvisa pyvisa-sim
python3 demo/pyvisa_sim_scope.py
```

示例通过 `instruments/mock_scope.yaml` 定义的资源发送 SCPI 命令，读取仪器信息、
设置并查询通道和时基，再读取模拟电压与错误状态。预期电压为 `3.310 V`。
这里的电压是 YAML 中的固定值，不随通道设置变化。资源地址仅用于匹配仿真配置。

## 2. 目录结构

```
nanobot-pcb-demo/
├── boards/                     # 板卡资料：KiCad 风格位置 CSV、限位/审批规则、阈值
├── instruments/mock_scope.yaml # PyVISA-sim 虚拟示波器（可选真实 SCPI 路径）
├── pcb_lab/                    # 核心（仅标准库）
│   ├── backends.py             # MockBackend / CoppeliaSimBackend 骨架，可切换
│   ├── executor.py             # 审批 token、限位盒、dry_run、暂停、trace
│   ├── tools.py                # 10 个工具的 schema + 统一 call() 入口
│   ├── server.py               # 装了 mcp 后变成 NanoBot 的 stdio MCP Server
│   └── report.py               # 报告导出
├── nanobot/
│   ├── config.snippet.json     # 合并进 ~/.nanobot/config.json
│   └── skills/
│       ├── pcb-test/           # 按需加载：六步 SOP + 硬约束 + references/
│       └── pcb-safety/         # always: true，常驻安全纪律
├── demo/                       # 不依赖 NanoBot 也能跑的两个脚本
└── output/runs/                # 运行产物
```

## 3. 接进 NanoBot

### 3.1 装 Skill

NanoBot 启动时扫描 `~/.nanobot/workspace/skills/`（workspace 技能优先于内置、可覆盖同名内置）：

```bash
mkdir -p ~/.nanobot/workspace/skills
cp -R nanobot/skills/pcb-test  ~/.nanobot/workspace/skills/
cp -R nanobot/skills/pcb-safety ~/.nanobot/workspace/skills/
```

`pcb-test` 的 `SKILL.md` 有 YAML frontmatter（`name` / `description` / `always`），
正文是可执行操作说明；`references/` 下的三份资料由 Agent 按需读取，符合渐进式加载。
`pcb-safety` 用 `always: true` 常驻，保证安全纪律每轮生效。

### 3.2 挂 MCP Server

装可选依赖，然后把 `nanobot/config.snippet.json` 里的 `tools` 段**合并**进
`~/.nanobot/config.json`（不要覆盖整个文件）：

```bash
pip install -r requirements.txt
python3 pcb_lab/server.py        # 自检：应打印 "stdio MCP server ready, 10 tools"
```

关键配置点：`enabledTools` 用白名单而非 `["*"]`；`toolTimeout: 120`（默认 30 秒对运动类调用偏短）；
本地设备用 stdio；`env` 里 `PCB_BACKEND=mock` 控制后端。重启 NanoBot 后即可对话：

> "检查 dev-board-v1 的 3V3 电源轨稳态电压"

Agent 会匹配 `pcb-test` 技能 → 读 `SKILL.md` → 依次调用十来个 MCP 工具 →
通过 `message` 请求工程师审核 → 完成采集 → 导出报告。

### 3.3 最简路径：Skill + 内置 exec（不用 MCP）

想先体验 Skill 而不装 MCP 时，把 `pcb-test` 的"六步流程"里的工具调用换成
`exec` 跑 `python3 demo/run_demo.py`，Skill 仍负责 SOP 与硬约束。
这条路径适合阶段 1 快速原型，但**没有类型约束、白名单和结构化错误**，
阶段 2 起应换成 3.2 的 MCP Server。

## 4. 这个项目演示了什么

| README 的约定 | 这里的落地 |
| --- | --- |
| 计划审核与执行约束 | `executor_submit_plan` → `executor_approve` 签发 token |
| 上电/接触/超范围须确认 | 三个动作强制 `approval_token`，token 绑 plan 且每动作一次性、防重放 |
| 设备驱动只接受确认过的动作 | 所有 `arm_*` 经 `Executor._require_token()` + `_check_limits()` |
| 异常即暂停 | `Paused` 转成 `paused=true` 结构化返回，写 `paused` 事件到 trace，Skill 要求停止后续动作 |
| 结果可复现、可量化 | 固定随机种子、60 点波形、采集时间、trace 事件数、报告路径 |
| 从断电定位与低压测量起步 | 限位盒 + 速度/接触力上限 + `dry_run` 先行 |

故障注入开关 `PCB_FAULT`：`low_confidence` / `over_voltage` / `instrument_error`，
分别对应三类暂停条件，用来产出"异常实录"演示素材。

## 5. 数据格式与阶段二升级点

数据格式对齐真实工具链，替换时不用改上层：

- 测点坐标来自 KiCad `pcb export pos` 风格 CSV → 阶段二可升级为 ODB++ / IPC-2581 + Gerber 阻焊层校验测点可达性
- 板卡 3D 用 `kicad-cli pcb export step` / `export glb` 导入 CoppeliaSim / Isaac Sim
- 阈值来自 `thresholds.json` → 阶段二可由 BOM 公差或 ngspice 生成
- 仪器：`instruments/mock_scope.yaml` 是 PyVISA-sim 设备定义，装 `pyvisa-sim` 后
  用 `ResourceManager('mock_scope.yaml@sim')` 可走**与真机完全相同**的 SCPI 代码
- 后端：设 `PCB_BACKEND=coppeliasim`，按 `pcb_lab/backends.py` 里
  `CoppeliaSimBackend` 注释接 Remote API（IK、vision sensor、proximity/force sensor）；
  `Executor`、MCP 工具 schema、Skill 全部不用改

## 6. 边界

板卡、测点与测量值均为**虚构演示数据**。本 demo 只验证软件链路（计划、审批、
限位、暂停、报告、复现），**不能验证接触可靠性**——探针弹性、接触电阻、焊盘氧化、
阻焊覆盖、Z 轴下压量、夹具形变、hand-eye 标定都必须靠真机人工测量基准。
这也正是主项目 README 阶段 1「建立人工测量基准」的意义。
