# 物料编码管理系统

基于 FastAPI + PostgreSQL + Vue 3 的物料编码及属性审批系统。

项目当前已经拆分为两个核心模块：

1. `编码规则创建`：根据物料大类配置编码规则、码段映射，并生成物料编码和物料详细描述。
2. `物料属性编辑和审批`：以“每条物料行”为最小流转单位，按物料大类绑定的流程模板完成属性编辑、并行审批、退回和锁定。

系统采用 `角色` 管理用户，不在业务层实现部门实体。一名用户可以拥有多个角色，以承担多个流程节点。

## 主要功能

- 物料大类管理
- 编码规则管理
- 码段映射表管理
- 编码和描述预览
- 单条物料创建
- 批量物料创建
- 物料属性编辑
- 流程模板管理
- 流程模板发布、克隆、对比
- 物料大类与流程模板绑定
- 任务待办中心
- 并行节点审批
- 串行节点审批
- 退回上一节点或指定并行分支
- 字段锁定和历史追踪
- 用户、角色、用户角色分配

## 业务说明

- 用户先依据编码规则生成一条或多条物料编码。
- 每条生成结果会传递到物料属性模块，并创建一条独立的物料行。
- 每条物料行绑定对应物料大类的审批流程。
- 流程按物料行流转，物料行是最小的审批单位。
- 后续节点不能直接修改前序节点已确认的字段，如需修改必须退回。
- 并行节点支持质检、仓储、采购等角色并行处理。
- 财务等串行节点可依赖前序节点完成结果后再激活。
- 编码规则模块与物料属性审批模块是分开的，编码规则在生成后不再跟踪后续审批过程。

## 访问入口

本地开发默认访问：

- 前端：`http://localhost:8000/coding/`
- API 文档：`http://localhost:8000/docs`

如果部署到当前环境的外部域名，常用访问地址为：

- `https://kuchibachisa.dpdns.org/coding/`
- `https://kuchibachisa.dpdns.org/coding/workflow`
- `https://kuchibachisa.dpdns.org/coding/tasks`
- `https://kuchibachisa.dpdns.org/docs`

## 启动方式

### Docker 启动

```bash
docker compose up -d --build
```

### 本地开发

后端：

```bash
python -m uvicorn app.main:app --reload --port 8000
```

前端：

```bash
cd frontend
npm install
npm run dev
```

## 默认账号

| 用户名 | 密码 | 说明 |
| --- | --- | --- |
| `admin` | `admin123` | 系统管理员 |
| `eng1` | `123456` | 工程角色 |
| `qc1` | `123456` | 质检角色 |
| `wh1` | `123456` | 仓储角色 |
| `pur1` | `123456` | 采购角色 |
| `fin1` | `123456` | 财务角色 |
| `sp1` | `123456` | 战略采购角色 |
| `ep1` | `123456` | 执行采购角色 |
| `log1` | `123456` | 物流角色 |
| `pmc1` | `123456` | PMC 角色 |
| `proj1` | `123456` | 项目角色 |

`admin` 具备 `admin`、`coding_admin`、`workflow_admin`、`user_admin` 以及业务角色权限，便于完整演示和配置。

## 常用页面

- `/coding/`：系统首页
- `/coding/tasks`：我的待办
- `/coding/items`：物料查询
- `/coding/items/new`：新建物料
- `/coding/items/batch`：批量生成物料
- `/coding/items/:id`：物料详情
- `/coding/workflow`：流程模板和流程编辑器
- `/coding/coding-rules`：编码规则管理
- `/coding/categories`：物料大类管理
- `/coding/permissions`：字段权限管理
- `/coding/users`：用户管理

## API 概览

### 认证与用户

- `POST /api/auth/login`
- `GET /api/auth/me`
- `GET /api/roles`
- `GET /api/users`
- `POST /api/admin/assign-role`

### 编码规则

- `GET /api/categories`
- `POST /api/categories`
- `GET /api/coding-rules`
- `POST /api/coding-rules`
- `PUT /api/coding-rules/{id}`
- `DELETE /api/coding-rules/{id}`
- `GET /api/lookups`
- `POST /api/lookups`
- `PUT /api/lookups/{id}`
- `DELETE /api/lookups/{id}`

### 物料

- `POST /api/items/preview-code`
- `POST /api/items`
- `POST /api/items/batch`
- `GET /api/items`
- `GET /api/items/{id}`
- `PUT /api/items/{id}/attributes`
- `POST /api/items/{id}/workflow/start`
- `GET /api/items/{id}/workflow`

### 工作流

- `GET /api/workflow/templates`
- `POST /api/workflow/templates`
- `GET /api/workflow/templates/{id}`
- `PUT /api/workflow/templates/{id}`
- `POST /api/workflow/templates/{id}/clone`
- `POST /api/workflow/templates/{id}/publish`
- `GET /api/workflow/templates/{id}/compare/{other_id}`
- `POST /api/workflow/templates/{id}/nodes`
- `PUT /api/workflow/nodes/{node_id}`
- `DELETE /api/workflow/nodes/{node_id}`
- `POST /api/workflow/templates/{id}/edges`
- `DELETE /api/workflow/edges/{edge_id}`
- `POST /api/workflow/categories/{category_id}/bind`
- `GET /api/workflow/tasks/my`
- `GET /api/workflow/tasks/{task_id}`
- `PUT /api/workflow/tasks/{task_id}/attributes`
- `POST /api/workflow/tasks/{task_id}/complete`
- `GET /api/workflow/tasks/{task_id}/return-targets`
- `POST /api/workflow/tasks/{task_id}/return`

### 兼容接口

- `GET /api/tasks/my`
- `GET /api/tasks/{task_id}`
- `PUT /api/tasks/{task_id}/attributes`
- `POST /api/tasks/{task_id}/complete`
- `GET /api/tasks/{task_id}/return-targets`
- `POST /api/tasks/{task_id}/return`

## 部署说明

当前项目后端以容器方式运行，但生产环境前端静态文件由主机 Nginx 直接读取。

因此在更新前端后，除了重新构建容器，还需要同步前端构建产物到 Nginx 静态目录：

```bash
cd frontend
npm run build
rsync -a --delete dist/ /var/www/material_coding/
```

Nginx 对外入口配置为 `/coding/`，API 通过 `/coding/api/` 和 `/coding/health` 反代到后端容器。

## 编码规则示例

示例物料大类 `GF` 的编码规则通常由这些码段组成：

| 码段 | 类型 | 来源 | 示例 |
| --- | --- | --- | --- |
| `GF` | 固定值 | 物料大类前缀 | `GF` |
| `WN` | 选项映射 | 法兰类型 | `对焊法兰` |
| `040` | 用户输入 | 公称通径 | `40` |
| `25` | 用户输入 | 压力等级 | `2500` |
| `RF` | 选项映射 | 密封面 | `突面` |
| `A6` | 选项映射 | 材料 | `A350 LF2 CL.1` |
| `01` | 自动流水 | 顺序号 | 自增 |

## 验证

仓库中包含端到端验证脚本：

```bash
docker compose exec -T api python - < test_full.py
```

该脚本覆盖：

- 登录与角色
- 编码生成
- 单条与批量物料创建
- 并行与串行审批
- 字段锁定
- 退回
- 流程模板管理
- 模板克隆与版本对比

## 邮件通知

如需启用邮件通知，可配置以下环境变量：

```bash
SMTP_HOST=smtp.qiye.aliyun.com
SMTP_PORT=465
SMTP_USER=your-email@company.com
SMTP_PASSWORD=your-password
SMTP_FROM=your-email@company.com
```

