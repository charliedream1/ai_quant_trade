# 安装 AIQuant Python 软件包

在源码目录运行 `python -m pip install .`，开发时可以使用 `python -m pip install -e .`。使用 uv 时按锁文件同步。可安装 wheel 或源码发行包。

通过 `ALL_IN_ONE_WORKSPACE` 指定可写工作区。在所选解释器下运行 `aiquant-server` 启动服务，运行 `aiquant --help` 查看客户端命令。配置、本地秘密及运行产物应保存在工作区。可选的命令行工具和外部文件转换器分别配置。[依赖安装](installation.md) · [命令行](cli.md)
