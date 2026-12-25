# API 使用说明

前缀 `/api/v1/`；列表默认每页 25 条，返回 `{count,next,previous,results}`。部门、分类、标签、目录候选、版本、文档直接授权和批准副本返回数组。
除登录、CSRF 与健康检查外，全部接口要求有效登录会话。写请求必须携带 CSRF Cookie 对应的 `X-CSRFToken`，上传用 multipart/form-data。浏览器与 API 通过 Nginx 或 Vite 代理保持同源。

## 认证

| 方法与路径 | 用途 |
|---|---|
| GET `auth/csrf/` | 获得 CSRF Cookie 与令牌 |
| POST `auth/login/` | `{username,password}`，登录也校验 CSRF |
| POST `auth/logout/` | 清除会话 |
| GET `auth/me/` | 当前用户 |
| POST `auth/password/` | `{old_password,new_password}` |
| GET `directory/` | 活跃用户最小信息，供审批 / 授权选择 |

## 管理

- `users/`：管理员 GET / POST，`users/{id}/` GET / PATCH，不支持删除账号。
- `users/{id}/reset_password/`：管理员 POST `{password}`。
- `departments/`、`catalogs/`：登录用户只读；管理员创建、修改与删除。`tags/`：全员可创建和读取，创建人或管理员可修改、删除。被保护外键引用时删除返回 409。
- 部门字段：`name,code,parent`；分类：`name,description`；标签：`name`。
- 管理员创建用户：`username,password,first_name,last_name,email,department,is_active`。只有超级管理员可设置 `is_staff`，没有可写 `is_superuser` 字段。

## 文档

| 方法与路径 | 用途 |
|---|---|
| GET / POST `documents/` | 权限内列表 / 新建元数据 |
| GET / PATCH `documents/{uuid}/` | 查询 / 修改草稿 |
| DELETE `documents/{uuid}/` | 软归档，不删除数据 |
| GET / POST `documents/{uuid}/versions/` | 版本列表 / multipart `{file,note}` 上传 |
| GET `documents/{uuid}/versions/{version_uuid}/download/` | 授权原件下载 |
| GET / POST / DELETE `documents/{uuid}/grants/` | 直接授权；POST `{user,role}`，DELETE `{user}` |
| POST `documents/{uuid}/submit/` | `{reviewers:[user_id,...]}`，顺序审批 |
| POST `documents/{uuid}/release/` | 发布当前已批准版本 |
| POST `documents/{uuid}/revise/` | 建立草稿修订 |
| POST `documents/{uuid}/archive/` | 软归档 |
| GET / POST `documents/{uuid}/artifacts/` | 批准副本记录 / `{seal:uuid或null}` 生成副本 |
| GET `documents/{uuid}/artifacts/{artifact_uuid}/download/` | 授权副本下载 |

新建可写：`code,title,description,department,catalog,tags,visibility`。负责人由服务器指定。状态、版本编号、散列、对象 key 均不可由客户端指定。
可见范围：`private,department,company`；授权角色：`reader,editor`。
列表参数：`q,status,catalog,department,mine=1,page`；q 搜索编号、标题、描述和标签。

## 审批、印章与审计

- GET `approvals/`：可见审批记录；`mine=1` 筛选分配给我的进行中流程（可能等待前序审批），`document=uuid` 筛选文档。
- POST `approvals/{uuid}/decide/`：`{decision:'approved'或'rejected',comment}`，退回必须填写原因；仅当前审批人可处理。
- POST `approvals/{uuid}/cancel/`：提交人或文档管理人员在首个环节签名或决定前撤回。
- GET / POST `seals/`：自己的有效印章；multipart `{name,file}` 上传 PNG。
- DELETE `seals/{uuid}/`：停用，不破坏既有副本记录。
- GET `audit/`：权限内事件；可传 `document=uuid,page`；无写 API。
- GET `dashboard/`：权限内文档状态统计及可处理待办。

## 常见返回

400：输入不合法或状态不允许；401：登录凭据错误；403：未登录 / 权限不足 / CSRF；404：文档不可访问或不存在；409：关联记录 / 唯一键冲突；429：登录限频；503：对象存储不可用。不同对象不可通过 UUID 直接绕过文档授权。


## AD / Flowable 内网集成

- 登录请求增加 `auth_source: local|ldap`；默认 local。本地与目录登录明确区分。
- `auth/csrf/` 额外返回可用 `auth_methods`，不会返回任何目录配置凭据。
- 用户信息增加只读 `auth_source`。AD 账号资料和密码由目录管理。
- 管理员 GET / PATCH `integrations/directory/`：目录配置，password 只写，空值保留旧密码。
- 管理员 POST `integrations/directory/ca/`：multipart `{file}`，上传无私钥 PEM CA。
- 管理员 POST `integrations/directory/test/`：测试已保存的 TLS、只读查询绑定及搜索 DN。
- 管理员 POST `integrations/directory/sync/`：请求后台同步，返回 202。GET 配置可查看 last_sync_at / last_sync_status。
- 审批记录增加 backend、sync_status、engine_instance_id、can_retry。
- 负责人 / 管理员 POST `approvals/{uuid}/retry/`：安排失败命令重试，返回 202。
- Flowable 决定先持久化为 queued；后台确认后更新任务、审批及文档状态。客户端须按 sync_status 显示处理中，不能把提交响应当作引擎已完成。
- 内部 Java 服务使用独立服务凭据，提供 `/api/commands` 和 `/health`；这不是可直接访问任意 Flowable REST 安装的适配器，须使用随项目部署的命令桥接服务。

文档 `code` 可自定义，省略或空白创建时自动分配；已有草稿可 PATCH 编号，唯一性校验失败返回 400。审计接口普通用户严格限定 actor 为本人。标签返回 created_by、created_by_name、can_manage、can_delete，支持 q 名称搜索。

成员授权 GET 现返回包含范围成员与来源的有效权限表；POST 支持 permissions 数组，DELETE 恢复范围默认。文档增加 can_upgrade、can_manage_grants；详细约定见 [用户手册](用户使用手册.md)第 8 章。
