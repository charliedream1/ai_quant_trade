# Docker 部署

## 构建与运行

在仓库根目录运行 `docker compose up --build -d`，然后打开服务的 `/app/`。用 `docker compose logs -f` 查看启动状态，用 `docker compose stop` 停止服务。保留 Compose 定义的数据卷，以便更新镜像后继续使用资料和回测记录。

## 数据与隔离

将每个实例的工作区、凭据和数据目录配置为独立位置。远程访问应通过受控域名和 HTTPS，管理凭据由部署环境注入。检查安装、端口与权限后再开放服务。[远程接入](remote_access.md) · [工作区布局](runtime_and_workspace.md)
