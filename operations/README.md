# EDMS 常用操作

本文件夹面向当前 Windows 开发电脑，所有入口均调用同一个 PowerShell 脚本。可以从任意目录调用。双击 `edms.cmd` 默认启动，也可以在终端执行下列命令。

```powershell
.\operations\edms.cmd start
.\operations\edms.cmd status
.\operations\edms.cmd check
.\operations\edms.cmd logs
.\operations\edms.cmd logs -Service web -Tail 200
.\operations\edms.cmd stop
.\operations\edms.cmd restart
```

- `start`：必要时自动启动 Docker Desktop，启动完整 Compose 服务，刷新 Nginx 后端地址，等待前端及后端就绪。
- `status`：显示容器及状态；`migrate`、`minio-init` 成功退出（0）属于正常状态。
- `check`：检查 10 个常驻服务，以及数据库、Redis、MinIO、Flowable 和前端入口；失败返回非零退出码。
- `logs`：输出最近 100 行日志，可选择服务和行数。日志可能包含业务信息，分享前请检查。
- `stop`：停止容器，保留数据库、文件、配置及数据卷。
- `restart`：按依赖重新启动完整项目并检查就绪，会短暂中断服务。

地址：http://127.0.0.1:8080/ 。默认等待时间 300 秒，可加 `-TimeoutSeconds 600`。

## 固定配置

`settings.psd1` 保存公共默认配置；`settings.local.psd1` 保存本机覆盖项（已加入 gitignore），示例见 `settings.local.example.psd1`。当前本机 Docker 配置目录沿用既有环境，不包含密码；换电脑时只需修改覆盖项。服务端口或入口变化时同步调整 BaseUrl。

实例名固定为 `edms-dev`，复用现有数据卷，**不要随意改名**。脚本显式定位项目根目录与 `.env`，不依赖当前工作目录。不执行镜像下载、构建、数据清除、演示数据初始化或密码修改；数据库迁移及私有桶初始化由既有 Compose 启动步骤执行。代码更新后如需生成新镜像，仍需单独构建，再调用 start。

前提：已安装 Docker Desktop / Compose v2，本地已有项目镜像及 `.env`。脚本不会自动生成或打印凭据。本文件夹仅管理 Windows 开发实例。

## 后续助手操作约定

启动、停止、重启、状态、就绪检查和日志直接调用本文件夹脚本；先读本说明，不再重新拼接 Docker 命令。若失败，先运行 status / logs 定位，再修正脚本或环境。
