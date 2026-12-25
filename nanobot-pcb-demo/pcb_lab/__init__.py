"""pcb_lab - NanoBot 阶段一演示：零硬件的 PCB 测试执行器与 MCP 工具层。

设计要点：
- 只用 Python 标准库即可运行完整六步闭环（demo/run_demo.py）。
- 安装 `mcp` 后，pcb_lab/server.py 变成 NanoBot 可连接的 stdio MCP Server。
- 设备后端可切换：MockBackend（阶段一）-> CoppeliaSimBackend（阶段二）-> 真机。
"""
__version__ = "0.1.0"
