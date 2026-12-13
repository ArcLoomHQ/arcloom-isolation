# arcloom-isolation

`ProcessExecutor({"lookup": "arcloom_library:lookup"}, timeout=10, max_bytes=65536)` 只允许明确指定的模块顶层函数。工具和内核必须安装到当前 Python 环境。执行器核对注册的函数，启动隔离模式的解释器，使用临时工作目录、最小环境和单次 JSON 请求。限制请求和响应大小，超时终止当前工作进程，默认不重试。

配方中使用 `{"executor":{"name":"process","options":{"handlers":{"lookup":"arcloom_library:lookup"}}}}`。子进程不读取宿主 PYTHONPATH。它沿用当前系统账户的文件和网络权限，适合可信代码的故障隔离。运行不可信代码还需要部署层的权限、进程树及资源隔离。闭包、运行内委派及持有活连接的插件保留在宿主。

安装相邻的 `../arcloom` 和本包后运行 `python -m unittest discover -s tests -v`。安装馆藏包后可运行其 `examples/isolated.json` 做真实子进程测试。
