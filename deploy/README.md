# GitHub Weekly 离线发布

仅使用 manifest.json 中 complete 为 true 的发布包。单服务包只更新对应服务，首次部署使用 all 包。
在发布目录运行 `sha256sum -c SHA256SUMS`，对清单中的每个镜像运行 `docker load -i 文件名.tar.gz`。
核对 `docker image inspect 镜像:版本 --format '{{.Os}}/{{.Architecture}}'` 为 linux/amd64。

将 compose.yaml 和 .env.example 放在固定部署目录。首次复制 .env.example 为 .env，按清单填写 WEB_VERSION、API_VERSION。升级只改对应版本，保留路径和另一服务版本。
使用本地磁盘，提前为 UID/GID 10001 建立两个独立的空目录，权限 0700。仅首次生成密钥，独立保管安全副本。以下命令在默认路径使用，已有部署禁止执行初始化。

```sh
sudo install -d -o 10001 -g 10001 -m 0700 /srv/githupweeks/data /srv/githupweeks/credentials
sudo install -d -m 0700 /etc/githupweeks
sudo python3 -c 'import os; f=open("/etc/githupweeks/master.key","xb"); os.fchmod(f.fileno(),0o400); f.write(os.urandom(32)); f.flush(); os.fchown(f.fileno(),10001,10001); f.close()'
docker compose config -q
docker compose run --rm --no-deps --pull never api init
docker compose up -d --pull never --wait
curl -fsS http://127.0.0.1:18000/api/v1/system/status
```

检查 data.ready 为 true 且 maintenance_mode 为 false。凭证缺失需通过加密入口重新录入。原 Mac 停止写入后导出 ZIP，再通过应用恢复。切换期间避免两端同时采集。
宿主 Nginx 示例需要可信局域网证书（IP SAN）、私钥及 htpasswd 文件。按实际网段调整并先运行 nginx -t，保留原 80 端口。使用 https://192.168.1.3:8088 同源访问，勿直接开放容器端口。

升级前导出一致性备份，另行保存密钥及凭证。加载新镜像后，在固定部署目录仅执行对应命令。

```sh
docker compose up -d --pull never --no-deps --wait web
docker compose up -d --pull never --no-deps --wait api
```

回滚前端时改回旧版本重复 web 命令。后端先确认数据库版本兼容，若已升级且旧代码不兼容，停止写入并从匹配的升级前备份在独立目录恢复验证后切换。禁止删除正式目录或重新 init。缺失挂载应恢复原路径和原密钥。

## 在 Mac 上发布和回滚

从 master 仓库根目录执行。要求 Docker Desktop、Python 3.9+、SSH 别名 home-server、SCP、交互式 sudo 及服务器 Python 3。命令会通过 SSH 上传本仓库的发布程序并用 sudo 执行，请只在可信的工作区运行。允许未提交修改，构建标签会记录 dirty。不要同时运行独立打包或其他发布工具。

| 命令 | 作用 |
|---|---|
| make deploy-status | 首次核对运行中的两个镜像、服务健康与数据库版本，登记为各自的 1.0.0，不重启服务 |
| make deploy-web VERSION=1.0.1 | 只发布前端 |
| make deploy-api VERSION=1.0.1 | 只发布后端 |
| make deploy-all VERSION=1.1.0 | 两端使用同一新版本号，联合更新 |
| make rollback-web | 前端返回上一次运行的版本 |
| make rollback-api VERSION=1.0.0 | 后端返回指定兼容版本 |
| make deploy-history | 查看版本、原始镜像标签、ID 和成功切换记录 |
| make deploy-protect SERVICE=api VERSION=1.0.0 | 保护版本，取消用 deploy-unprotect，省略 SERVICE 时匹配两端 |
| make deploy-clean | 预览清理候选，指定 CONFIRM=clean 才删除对应镜像标签 |
| make db-status | 查询当前 Alembic 版本 |
| make db-backup | 在 /srv/backups/github-weekly/ 保存 SQLite 一致性副本 |

版本号是发布记录中的别名，原镜像标签保持唯一，已用版本号不能重复发布。建议先执行 deploy-status 登记基线。每个服务保留最新五次成功发布的镜像、当前和前一运行版本、受保护版本。清理仅对已登记版本生效，保留历史记录，不清理 Mac 归档。不要用全局 Docker prune。单端回滚需要自行确认前后端 API 兼容。

本工具使用已部署的 /srv/apps/github-weekly/compose.yaml 和 /srv/config/github-weekly/deploy.env，检查回环端口 18080、18001。只更新目标 VERSION 行，不上传新的 Compose、Nginx、数据或凭证。数据库普通发布只核对版本，不创建、不迁移、不强制备份。应用业务恢复、调度仍会正常写入。目标 Schema 不匹配时服务切换前退出。健康失败只在原镜像及 Schema 仍匹配时恢复旧配置并重建对应服务。

数据库升级需要单独的维护窗口。先确认目标代码提供受控升级路径，并独立保存数据库和凭证。仅在明确批准停服后执行 `make db-upgrade VERSION=1.2.0 CONFIRM=1.2.0`（替换为实际新后端版本）。该操作停止 API，做 SQLite 备份，调用目标镜像的受控升级程序，再启动新 API。普通镜像回滚不会恢复历史数据。备份是原始 SQLite 文件，非 Web 导入 ZIP。当前 0005 不代表未来版本已实现迁移。

状态文件位于 /srv/infrastructure/deployment/state/github-weekly/，包括 versions.json、operations.log 和异常中断时的 pending.json。遇到 pending.json 时停止继续切换，检查实际容器、deploy.env、数据库版本及日志，人工核对后恢复一致状态。不要直接删除记录或重新初始化。此工具不修改现有 serverctl、appctl、releasectl，也不共享其锁。不可并发操作同一服务。

### 首次正式前端演练

在 Mac 仓库根目录执行 `make deploy-verify VERSION=1.0.1 CONFIRM=1.0.1`。需要当前两端均登记为 1.0.0 且目标版本未使用。该命令会用真实线上前端演练，切换期间可能短暂不可用。构建当前工作区 web 并上传，一次 sudo 会话内保护两端 1.0.0，发布指定前端版本，检查运行镜像、HTTP 及后端实例，再回滚到 1.0.0。演练版本会占用一个正式版本号，下一次新前端发布请用 1.0.2 或更高版本。若演练中断，先查 deploy-status 和 deploy-history，检查 pending.json，不要盲目重跑。该流程不授权免密 sudo。

演练结束报告服务器每日备份 timer 和 service 状态，并只读检查 /srv/backups/github-weekly 下最新独立 SQLite 副本（若存在）。服务器通用备份是否实际包含 GitHub Weekly，需要另行核对备份清单与隔离恢复测试。演练不会创建数据库备份或变更定时任务。
