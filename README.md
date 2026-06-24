# 物料编码管理系统

FastAPI + PostgreSQL 轻量化物料编码规则引擎 + 多部门工作流系统。

## 启动

```bash
docker compose up -d
```

访问 http://localhost:8000/docs 查看 API 文档。

## 演示用户

| 用户名 | 密码 | 所属部门 |
|--------|------|---------|
| admin  | admin123 | 全部部门 |
| eng1   | 123456   | 工程部 |
| qc1    | 123456   | 质检部 |
| wh1    | 123456   | 仓储部 |
| pur1   | 123456   | 采购部 |
| fin1   | 123456   | 财务部 |

## API 概览

| 路径 | 说明 |
|------|------|
| `POST /auth/login` | 登录 |
| `GET /auth/me` | 当前用户信息 |
| `GET /roles` | 角色列表 |
| `GET /categories` | 物料大类 |
| `POST /coding-rules` | 创建编码规则 |
| `GET /lookups/{table}` | 查询映射表 |
| `POST /items/preview-code` | 预览编码 |
| `POST /items` | 创建物料（自动生成编码） |
| `PUT /items/{id}/attributes` | 编辑属性 |
| `POST /items/{id}/transition` | 流转到下一部门 |
| `GET /workflow/available-actions` | 当前可用操作 |
| `GET /field-permissions` | 字段权限配置 |
| `POST /admin/assign-role` | 用户分配角色 |

## 编码规则配置示例（法兰 GF）

码段 | 类型 | 来源 | 示例值
-----|------|------|-------
GF | fixed | - | GF
WN | lookup | 法兰类型 | 对焊法兰
040 | field | 公称通径(DN) | 40
25 | field | 压力等级 | 2500
RF | lookup | 密封面 | 突面
A6 | lookup | 材料 | A350 LF2 CL.1
01 | autonum | 流水号 | 自增

生成结果：`GFWN04025RFA601`

## 邮件通知

设置环境变量启用：

```bash
SMTP_HOST=smtp.qiye.aliyun.com
SMTP_PORT=465
SMTP_USER=your-email@company.com
SMTP_PASSWORD=your-password
SMTP_FROM=your-email@company.com
```
