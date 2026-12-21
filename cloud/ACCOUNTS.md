# 拾题云端账号服务

`accounts.py` 在 FastAPI 中处理账户和设备会话。管理员在可信终端建号，HTTP 接口没有注册、管理员建号或资料库初始化功能。备份内容由客户端加密，账号数据库只存登录验证值、恢复验证值、两份加密后的仓库凭据及设备会话信息。

## 部署与检查

Python 3.11 环境安装 `requirements.txt` 中的依赖。开发环境可在 `cloud/` 运行下列命令，测试直接使用临时 SQLite 数据库。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -m unittest -v test_accounts
```

生产配置见 `deploy/gleaner-accounts.service` 和 `deploy/gleaner-https.conf`。服务账户为 `gleaner-auth`，环境变量 `GLEANER_DB` 指向 `/var/lib/gleaner-auth/accounts.sqlite3`。数据库目录权限为 `0700`，服务以 `umask 0077` 启动。先初始化数据库，再启动进程。数据库丢失时服务停止提供认证，避免创建空库。

生产环境只允许反向代理访问本机端口。Nginx 负责 HTTPS、请求大小限制和账号接口限流。关闭访问日志，不记录 Authorization、请求体、令牌或客户端导出的建号资料。

### RakSmart 服务布局

- 在 `/opt/gleaner-cloud` 安装 `accounts.py`、含依赖的 `venv` 和按发布摘要校验的 Rest Server 0.15.0 可执行文件 `rest-server`。程序与服务定义由 root 管理。创建无登录权限的独立系统用户 `gleaner-auth`、`gleaner-rest`，分别拥有 `/var/lib/gleaner-auth`、`/srv/gleaner-cloud`，目录权限为 `0700`。将 `deploy/gleaner-admin` 安装到 `/usr/local/sbin/`，仅供有服务器管理权限的人使用。
- 把 `deploy/` 中的两个 service 和一个 socket 安装到 `/etc/systemd/system/`，执行 `systemctl daemon-reload`、`gleaner-admin init` 和 `systemctl enable --now gleaner-accounts.service gleaner-rest.socket`。Rest Server 由套接字按需启动，Nginx 工作用户为 `www-data`。账号服务仅监听本机 8783。
- 现有 443 入口按 SNI 转发并附带 PROXY 协议。HTTP 配置提供 `/var/www/letsencrypt` 的证书验证目录，先配置域名和证书，再启用 HTTPS 配置。变更后先执行 `nginx -t` 再重载。检查证书续期定时器和续期后的 Nginx 重载。其他机器的入口端口、PROXY 协议和证书路径须与实际环境匹配。
- 验收时确认 `/healthz` 返回 200，公开访问 `/internal/auth` 和 `/v1/register` 返回 404，匿名访问仓库返回 401。用独立测试账号检查上传、跨账号隔离、设备撤销和新设备恢复。出现问题时可仅停用该站点、账号服务和存储套接字，保留数据库与两套仓库。

### 迁移旧主仓库

旧版和账号版使用独立目录。等待旧库无上传或恢复任务后，在服务器将完整仓库复制到 `/srv/gleaner-cloud/<用户名>/`，不使用硬链接，不初始化该副本。逐文件核对 SHA-256，仅将副本所有权交给 `gleaner-rest`。在原 Mac 使用下方旧库导入命令。用新账号读取快照，核对原库编号，独立恢复两套仓库并逐文件比对。

原 Mac 如需延续已有主资料库的标签与完整性检查，先确认本机旧备份记录与两套仓库中的最新无附加标签快照相同。关闭拾题，使用 `backup._account_state(backup.STATE_ROOT, username, folder)` 定位该账号在本机的状态目录，`folder` 为资料库的绝对路径。仅在目标尚无记录时预置旧库的 `result.json`，保留已验证的页与记录摘要。不要复制自动开关、临时任务、设备标识或凭据。其他设备和新路径自动分组，首次上传不替换原设备的快照。

## 在 Mac 上为用户建号

在项目根目录运行 `cloud/admin.py`。下列示例使用已安装的新版本拾题内置的 Python、Restic 和 `cloud-vault`。将 `admin-host` 替换成已验证主机密钥的 SSH 管理别名。SSH 登录用户需可执行服务器上的 `/usr/local/sbin/gleaner-admin`。在 `--` 后只给出 SSH 参数和目标主机，工具会追加固定的建号命令。

**新用户**分两步执行。先建号，收到成功确认后，再通过账号连接初始化空仓库。

```sh
resources="/Applications/拾题.app/Contents/Resources"
python="$resources/runtime/bin/python3"
"$python" -B cloud/admin.py family-1 -- ssh admin-host
"$python" -B cloud/admin.py family-1 --initialize
```

**已有仓库**先确认原仓库已有完整的独立副本且归属正确，再导入旧密码文件。此命令只读取本机旧密码来生成加密凭据，不复制服务器仓库，也不会初始化或覆盖任何仓库。

```sh
"$python" -B cloud/admin.py family-2 \
  --import-password-file "$HOME/.config/gleaner/restic-password" \
  -- ssh admin-host
```

- 提交到服务器的是验证值和加密后的凭据。不可将旧仓库密码或用户初始密码作为命令行参数。旧密码文件必须是仅当前用户可读写的普通文件。
- Mac 会创建 `~/Library/Application Support/拾题云端/<用户名>/`，目录权限 `0700`。其中 `初始密码.txt` 和 `恢复密钥.txt` 权限为 `0600`。凭据只写入本机，已有目录不会被覆盖。通过可信渠道分别交付，提示用户首次登录后更改密码、单独离线保管恢复密钥。密码修改后，初始密码不再可用。
- SSH 中断时先核对服务器是否已建号。仅当确认尚未创建时才在原命令的 `--` 前加入 `--retry`，复用本机已保存的两份凭据。新账号创建后已保留 `.needs-init`，仅该标记存在时可执行 `--initialize`，成功后移除。若初始化后连接中断，先验证能否正常读取，不要删除现有仓库。
- 使用构建中的工具时，建号与初始化都可传入 `--helper /path/to/cloud-vault`。初始化还支持 `--restic /path/to/restic`。只使用可信来源的本地工具。

## 管理员命令

在服务器安装 `deploy/gleaner-admin` 后，使用管理员终端调用下列命令。示例用户名 `family-1` 应替换为对应账号。

```sh
gleaner-admin init
gleaner-admin create < /path/to/provision.json
gleaner-admin revoke family-1
gleaner-admin disable family-1
gleaner-admin enable family-1
```

- `init` 可重复执行，保留已有账户。
- `create` 从标准输入读取一份 JSON，包含 `username`、`auth`、`wrapped`、`recoveryAuth`、`recoveryWrapped`。推荐让受信任的客户端工具通过加密连接直接传入，避免中间文件。若需临时文件，仅允许本人读取，完成后清除。已有同名账户时拒绝覆盖。账号创建与仓库准备是两个步骤。
- `revoke` 撤销该账号全部会话。用户可使用原密码重新登录。
- `disable` 禁止登录和恢复，同时撤销所有会话。`enable` 恢复账号使用权，用户需重新登录。两者均不会移除备份。
- 备份服务器时同时保留 SQLite 的一致性副本和 Restic 仓库。账号库使用 WAL，可用 SQLite 的在线备份功能保存副本。仅复制运行中数据库的主文件可能遗漏最近的更改。

## 接口

请求使用 HTTPS 和 JSON。用户名为 3 至 32 个小写英文字母、数字、下划线或连字符。登录与恢复验证值均为客户端独立派生的 64 位小写十六进制串。密文为 16 至 4096 个 URL 安全 Base64 字符，可带末尾填充。设备名称为 1 至 80 个可打印字符。所有登录验证值、密文、令牌均应作为敏感数据处理。

| 接口 | 认证 | 请求字段 | 成功响应 |
| --- | --- | --- | --- |
| `POST /v1/login` | 登录验证值 | `username, auth, device` | `token, id, wrapped` |
| `GET /v1/devices` | Bearer | 无 | `devices` 数组，每项含 `id, device, createdAt` |
| `POST /v1/logout` | Bearer | 空对象 | 撤销当前会话 |
| `POST /v1/revoke` | Bearer | `id` | 撤销同账号指定会话 |
| `POST /v1/change` | Bearer 与原登录验证值 | `auth, newAuth, newWrapped` | 更换密码并撤销全部会话 |
| `POST /v1/recover` | 恢复验证值 | `username, recoveryAuth` | `recoveryWrapped` |
| `POST /v1/reset` | 恢复验证值 | `username, recoveryAuth, newAuth, newWrapped` | 重置密码并撤销全部会话 |
| `GET /healthz` | 无 | 无 | 数据库可读时返回 `{"ok":true}` |

变更操作成功时返回 HTTP 200 和 `{"ok":true}`。HTTP 400 表示输入格式不符，401 表示认证失败、会话失效或账号停用，404 表示找不到对应设备，429 表示请求过多，503 表示数据库暂不可用。服务端不会在参数错误中返回原始输入。

每次登录创建独立的 90 天会话。令牌为 64 位十六进制串，设备会话编号为 32 位十六进制串。账号库以独立随机盐和 scrypt 处理两种验证值，只存令牌摘要。修改密码或恢复后原快照和恢复密钥保持不变，客户端必须重新登录。

## 仓库访问

Restic 请求经过 `/store/`，在 HTTPS 下以 HTTP Basic 提交用户名和登录后取得的会话令牌。Nginx 以内部子请求访问 `GET /internal/auth`。认证通过时服务返回 HTTP 204 和 `X-Gleaner-User`，代理以该值覆盖来自客户端的同名头，移除 Authorization，再交给启用 `--private-repos` 的 Rest Server。内部鉴权端点和存储监听套接字都不对公网开放。撤销会话后后续的存储请求将失效，已下载到本机的资料仍留在本机。
