# 运行环境选择与工作区布局

## Conda 与 PyCharm

可选择已安装应用依赖的 Conda 解释器，在 PyCharm 中将工作目录设为项目根目录，直接运行 `start.py`。默认非严格模式允许兼容的版本差异，缺少必需依赖会报错。

受控部署可用 `ALL_IN_ONE_RUNTIME_MODE=strict` 检查声明的解释器、版本和来源。诊断使用 `python egs/entrypoints/check_runtime.py --role web`。

## 可写工作区

将 `.env`、数据库、报告、资料及历史股票池缓存放在对应工作区内。Qlib、图片处理和外部命令行工具可使用独立环境。停止服务后再迁移数据目录。[安装指南](installation.md)
