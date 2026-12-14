# arcloom-isolation

在独立的 Python 进程里执行明确批准的工具，限制等待时长与 JSON 大小。

**Python 3.9+** · [版本 0.1.4](pyproject.toml) · [源码](src/) · [ArcLoom 内核](https://github.com/ArcLoomHQ/arcloom) · [Apache-2.0](LICENSE)

## 安装

在 [ArcLoomHQ](https://github.com/ArcLoomHQ) 下检出以下依赖仓库，与本仓库放在同一级目录。安装命令包含下方示例和测试所需的本地组件。

[arcloom](https://github.com/ArcLoomHQ/arcloom)

激活虚拟环境，在本仓库根目录执行。

```shell
python -m pip install ../arcloom .
```

## 快速开始

验证未批准的处理器在创建子进程前就被拒绝。将以下代码保存到临时目录下的 `demo.py`，用当前环境执行 `python demo.py`。

```python
from arcloom.contracts import Tool, ToolSpec, ToolFailure, ToolInvocation
from arcloom_isolation import ProcessExecutor

tool = Tool(ToolSpec("write", "demo", ()), "1", lambda args, inv: {})
try:
    ProcessExecutor({}).invoke(tool, {}, ToolInvocation("demo", 1, 1))
except ToolFailure as error:
    print(error.failure.code)
```

预期输出

```text
unapproved_handler
```

## 使用说明

### 容器执行器

`arcloom_isolation.container.ContainerExecutor` 只接受已固定镜像摘要的处理器。镜像从标准输入读取 arguments 和 invocation，以 JSON 对象回复。要求本机已安装并启动受信任的 Docker 引擎且事先准备好镜像，禁用自动拉取和网络，限制进程数、内存和 CPU。可在 commands 映射里指定管理员审核过的固定参数列表，只有工具参数从标准输入进入。切勿把模型输出直接用作启动命令。

[容器探针](examples/docker_probe.py) 要求本机已有脚本中指定摘要的 Python 镜像，运行 `python examples/docker_probe.py`。在 Docker Desktop Linux 引擎上验证了非 root 用户、只读根目录、仅回环网络、1 个 CPU、128 MiB 内存、32 个进程上限和临时写入目录。取消与超时场景结束后无测试容器残留。探针不下载镜像、不挂载宿主路径，不会读取已有服务的凭据。此结果只覆盖所测环境，不能替代目标平台的隔离评审。

在活动运行中，执行器轮询剩余时间和取消信号，退出前回收直接工作进程。`trusted=False` 默认拒绝在普通 Python 进程执行。应用不能将子进程隔离视为对恶意插件的系统级防护。

`ProcessExecutor({"lookup": "arcloom_library:lookup"}, timeout=10, max_bytes=65536)` 只允许明确指定的模块顶层函数。工具和内核必须安装到当前 Python 环境。执行器核对注册的函数，启动隔离模式的解释器，使用临时工作目录、最小环境和单次 JSON 请求。限制请求和响应大小，超时终止当前工作进程，默认不重试。

配方中使用 `{"executor":{"name":"process","options":{"handlers":{"lookup":"arcloom_library:lookup"}}}}`。子进程不读取宿主 PYTHONPATH。它沿用当前系统账户的文件和网络权限，适合可信代码的故障隔离。运行不可信代码还需要部署层的权限、进程树及资源隔离。闭包、运行内委派及持有活连接的插件保留在宿主。

安装馆藏包后可运行其 `examples/isolated.json` 做真实子进程测试。

`ProcessExecutor` 使用独立的系统进程组。受信处理函数可以在分段间调用 `current_control().check()`，获知宿主已请求结束。宿主先通知进程并等待最多 0.3 秒，随后回收 Windows Job 或 POSIX 会话中同组的剩余进程，再清理临时目录。取消时不交付半截输出。系统禁止建立作业时拒绝运行。主动脱离进程组的程序和任意不可信代码仍须使用受控容器。

## 测试与验证

在仓库根目录运行[测试用例](tests/)。

```shell
python -m unittest discover -s tests -v
```

上面的快速示例和回归测试不需要远程模型凭据。提交问题时请附上 Python 版本、最小输入和预期结果，并删去本地凭据与用户数据。

## 许可证

本项目采用 [Apache License 2.0](LICENSE)，SPDX 标识为 `Apache-2.0`。
