# 物料编码及属性管理系统开发完善计划

## 1. 目标和范围

本计划用于将当前系统从“编码规则引擎 + 线性状态流转原型”完善为“编码规则创建物料 + 基于物料行的可配置多角色流程属性管理系统”。

核心业务决策如下：

- 部门属于组织架构概念，当前系统不实现部门实体，只实现基于角色的用户管理。
- 一个用户可以拥有多个角色，并可承担多个流程任务。
- 编码规则模块与物料属性审批模块分开管理。
- 编码规则模块只负责依据规则生成物料大类、物料编码、物料详细描述。
- 编码生成后，后续属性编辑和审批完全由物料属性模块执行，编码规则不再跟踪已生成物料。
- 每条物料行是最小流程单位。
- 物料大类绑定审批流程，不同物料大类可以使用不同流程。
- 并行节点完成条件按物料大类绑定的流程配置决定。
- 后续节点不能直接修改已确认节点负责的属性，如需修改必须退回上一节点或指定并行分支。
- 退回默认退回上一节点；并行节点场景允许选择退回到指定并行分支。

## 2. 当前实现差距

当前系统已有以下能力：

- 用户、角色、用户角色关系。
- 物料大类、编码规则、码段、映射表。
- 物料主表和 JSONB 属性存储。
- 字段权限配置。
- 简单工作流流转表。
- 操作历史记录。
- 前端编码规则、字段权限、工作流配置、物料详情和属性编辑页面。

主要缺口：

- `Item.status` 是单一状态，无法表达并行任务。
- `WorkflowTransition` 只能表达线性 `from_status -> to_status`。
- 字段权限只绑定角色，没有绑定流程节点。
- `FieldPermission.required` 没有在流转时强制校验。
- 没有流程模板、流程版本、物料流程实例和节点任务。
- 已确认字段没有锁定机制。
- 退回、驳回、重开、并行汇聚条件未实现。
- 编码生成和属性审批边界不清晰。
- 管理类接口缺少管理员鉴权。
- 编码流水号存在并发风险。

## 3. 功能需求

### 3.1 编码规则模块

编码规则模块保留现有主要功能，并强化边界：

- 管理物料大类。
- 管理编码规则和码段。
- 管理码段映射表。
- 预览物料编码和描述。
- 批量生成一条或多条物料。
- 生成物料后创建物料属性模块中的物料行。
- 生成后记录使用的规则快照，但不再由编码规则驱动后续属性变更。

必要调整：

- 创建物料时先校验和过滤当前用户可提交字段，再生成编码和描述。
- 编码生成必须并发安全。
- 生成物料时保存编码规则快照字段，例如 `code_generation_snapshot`。
- 物料生成后进入绑定流程的初始任务。

### 3.2 物料属性模块

物料属性模块以物料行为最小流转单位：

- 每条物料独立启动流程实例。
- 物料大类决定使用哪个流程模板。
- 用户根据当前激活任务编辑本节点负责字段。
- 用户完成任务时校验必填字段。
- 任务完成后锁定该节点负责字段。
- 后续节点只读已锁定字段。
- 如需修改已锁定字段，必须退回到负责该字段的上游节点。
- 每次字段修改和任务流转均记录历史。

### 3.3 流程模板和流程编辑器

管理员可在后台维护流程模板：

- 创建流程模板。
- 创建流程节点。
- 配置节点执行角色。
- 配置节点可编辑字段、必填字段、可见字段。
- 配置节点前后关系。
- 配置并行分支。
- 配置并行汇聚条件。
- 配置退回策略。
- 将流程模板绑定到物料大类。
- 发布流程版本。

第一版流程编辑器建议采用受控 DAG，不直接实现完整 BPMN：

- 节点类型：`start`、`task`、`parallel_split`、`parallel_join`、`end`。
- 边类型：`forward`、`return`。
- 汇聚策略：`all`、`any`，预留 `custom`。
- 发布后的流程版本不可原地修改，只能复制新版本。

### 3.4 角色和权限

系统只实现角色，不实现部门：

- 用户可以绑定多个角色。
- 角色决定用户能看到和处理哪些任务。
- 管理功能需要管理员角色。
- 流程配置功能建议使用 `workflow_admin`。
- 编码规则配置功能建议使用 `coding_admin`。
- 用户角色管理功能建议使用 `user_admin`。

### 3.5 退回和修改

退回规则：

- 普通串行节点默认退回上一已完成任务。
- 并行汇聚后可选择退回指定并行分支任务。
- 被退回节点重新激活。
- 被退回节点负责字段解锁。
- 下游已完成任务视业务策略处理，第一版建议置为 `stale` 或 `returned`，重新等待上游修正后再激活。
- 退回必须填写原因。

字段锁定规则：

- 当前激活任务只能编辑本节点配置的可编辑字段。
- 任务完成后，本节点字段锁定。
- 锁定字段只能由负责节点在退回后修改。
- 所有字段变更写入历史。

## 4. 数据模型设计

### 4.1 保留并调整的模型

涉及文件：

- `app/models.py`
- `app/schemas.py`
- `app/api.py`

`Item` 建议调整：

- 保留 `category_id`、`item_code`、`internal_code`、`description`、`description_en`、`attributes`。
- 将 `status` 调整为汇总状态：`draft`、`in_progress`、`returned`、`approved`、`cancelled`。
- 新增 `workflow_instance_id` 或通过实例表反向关联。
- 新增 `code_generation_snapshot` JSONB。
- 新增 `locked_fields` JSONB，或使用独立锁表。

`FieldPermission` 不再作为主权限模型使用，后续迁移为节点字段权限。第一阶段可保留兼容。

### 4.2 新增模型

建议新增以下表。

`WorkflowTemplate`

- `id`
- `name`
- `description`
- `version`
- `status`: `draft`、`published`、`archived`
- `created_by`
- `created_at`
- `published_at`

`CategoryWorkflowBinding`

- `id`
- `category_id`
- `workflow_template_id`
- `active`
- `created_at`

`WorkflowNode`

- `id`
- `template_id`
- `node_key`
- `name`
- `node_type`: `start`、`task`、`parallel_split`、`parallel_join`、`end`
- `completion_policy`: `all`、`any`、`custom`
- `position_x`
- `position_y`
- `config` JSONB

`WorkflowNodeRole`

- `id`
- `node_id`
- `role_id`

`WorkflowEdge`

- `id`
- `template_id`
- `from_node_id`
- `to_node_id`
- `edge_type`: `forward`、`return`
- `condition` JSONB

`WorkflowNodeFieldPermission`

- `id`
- `node_id`
- `attr_key`
- `visible`
- `editable`
- `required`
- `lock_on_complete`

`ItemWorkflowInstance`

- `id`
- `item_id`
- `template_id`
- `template_version`
- `status`: `not_started`、`in_progress`、`returned`、`approved`、`cancelled`
- `started_at`
- `completed_at`
- `created_at`

`ItemWorkflowTask`

- `id`
- `instance_id`
- `item_id`
- `node_id`
- `role_id`
- `status`: `pending`、`active`、`completed`、`returned`、`skipped`、`stale`
- `assigned_to`
- `activated_at`
- `completed_by`
- `completed_at`
- `returned_from_task_id`
- `return_reason`

`ItemFieldLock`

- `id`
- `item_id`
- `attr_key`
- `locked_by_task_id`
- `locked_by_node_id`
- `locked_at`
- `unlocked_at`
- `active`

`ItemAttributeHistory`

- `id`
- `item_id`
- `task_id`
- `attr_key`
- `old_value`
- `new_value`
- `operator_id`
- `created_at`

可选：如果继续使用 `ItemHistory`，可以扩展 `action` 和字段，避免重复建表。

## 5. 后端实现步骤

### 阶段 1：修复当前明显缺陷

涉及文件：

- `app/api.py`
- `app/coding_engine.py`
- `app/auth.py`
- `frontend/src/views/WorkflowConfig.vue`
- `test_full.py`

任务：

1. 删除 `app/api.py` 中孤立的 `@prop_router.put("/{prop_id}")`。
2. 实现 `DELETE /workflow/transitions/{id}`，或前端暂时移除删除按钮。
3. 管理类接口加入鉴权。
4. 创建物料时先过滤和校验属性，再生成编码和描述。
5. 流转前检查当前角色 required 字段。
6. 编码流水号改为数据库序列或行级锁。
7. 增加当前线性流程的最小回归测试。

验收标准：

- 现有登录、预览编码、创建物料、编辑属性、线性流转不回归。
- 无权限字段不会参与编码生成。
- required 字段为空时不能流转。
- 工作流配置页面不再调用不存在的接口。

### 阶段 2：新增流程模板基础模型

涉及文件：

- `app/models.py`
- `app/schemas.py`
- `app/api.py`
- `app/main.py`
- 新增迁移脚本，例如 `migrations/` 或项目现有迁移入口

任务：

1. 新增流程模板、节点、边、节点角色、节点字段权限模型。
2. 新增物料大类和流程模板绑定模型。
3. 新增流程模板 CRUD API。
4. 新增流程发布 API。
5. 发布后禁止直接修改已发布版本。
6. 种子数据中把现有线性流程转为默认流程模板。

验收标准：

- 管理员可以创建草稿流程。
- 管理员可以配置节点、角色、字段权限和连线。
- 管理员可以发布流程。
- 物料大类可以绑定已发布流程。
- 已发布流程不能被原地修改。

### 阶段 3：新增物料流程实例和任务引擎

涉及文件：

- `app/models.py`
- `app/schemas.py`
- `app/api.py`
- 可新增 `app/workflow_engine.py`
- `app/main.py`

任务：

1. 新增 `ItemWorkflowInstance` 和 `ItemWorkflowTask`。
2. 创建物料后，根据物料大类绑定的流程模板启动流程实例。
3. 激活起始任务。
4. 实现获取当前用户待办任务 API。
5. 实现完成任务 API。
6. 完成任务后根据边和节点类型激活后续任务。
7. 实现并行 split 和 join。
8. 根据 join 的 `completion_policy` 判断是否继续流转。
9. 同步更新 `Item.overall_status`。

验收标准：

- 每条物料独立生成流程实例。
- 同一物料可同时存在多个 active 并行任务。
- 质检、仓储、采购可并行编辑互不覆盖。
- 财务任务只有在采购完成后才激活。
- 所有任务完成后物料状态变为 `approved`。

### 阶段 4：节点字段权限和字段锁定

涉及文件：

- `app/models.py`
- `app/schemas.py`
- `app/api.py`
- `app/workflow_engine.py`
- `frontend/src/views/ItemForm.vue`
- `frontend/src/views/ItemDetail.vue`

任务：

1. 使用 `WorkflowNodeFieldPermission` 替代当前 `_get_editable_attrs` 逻辑。
2. 当前用户只可编辑 active task 对应节点的 editable 字段。
3. 保存属性时校验字段是否锁定。
4. 完成任务时校验 required 字段。
5. 完成任务后写入 `ItemFieldLock`。
6. 物料详情返回字段权限、锁定状态和当前任务信息。
7. 前端按字段权限渲染可编辑、只读、锁定状态。

验收标准：

- 后续节点无法修改上游已确认字段。
- 退回前锁定字段不可被任何后续角色修改。
- required 字段未填不能完成任务。
- 前端只显示当前任务允许编辑的字段。
- 后端绕过前端直接调用接口也不能修改锁定字段。

### 阶段 5：退回流程

涉及文件：

- `app/workflow_engine.py`
- `app/api.py`
- `app/schemas.py`
- `frontend/src/views/ItemDetail.vue`
- `frontend/src/views/WorkflowConfig.vue`

任务：

1. 新增退回 API。
2. 普通节点支持退回上一已完成任务。
3. 并行 join 后支持选择退回指定并行分支。
4. 退回时记录原因。
5. 退回时解锁被退回节点负责字段。
6. 根据策略处理下游任务：第一版建议置为 `stale`，等待上游重新完成后再激活。
7. 前端展示可退回目标。

验收标准：

- 用户可退回到合法上一节点。
- 并行节点可选择退回指定分支。
- 被退回分支重新激活。
- 被退回节点字段恢复可编辑。
- 下游节点不能继续基于过期数据审批。
- 历史记录完整显示退回原因、退回人、退回目标。

### 阶段 6：流程编辑器前端

涉及文件：

- `frontend/src/router.js`
- `frontend/src/views/WorkflowConfig.vue`
- 可新增 `frontend/src/views/WorkflowEditor.vue`
- 可新增 `frontend/src/components/WorkflowCanvas.vue`
- `frontend/src/api.js`

任务：

1. 将当前列表式工作流配置升级为流程模板列表。
2. 新增流程编辑器页面。
3. 支持添加、移动、删除节点。
4. 支持配置节点角色。
5. 支持配置节点字段权限。
6. 支持连接节点。
7. 支持配置并行汇聚策略。
8. 支持发布流程版本。
9. 支持绑定物料大类。

第一版可以不引入复杂画布库，优先实现稳定的表单式 DAG 配置：

- 左侧节点列表。
- 右侧节点详情配置。
- 下方边列表。
- 后续再升级为可视化画布。

验收标准：

- 管理员可以完整创建一个含并行分支的流程。
- 流程发布后可绑定物料大类。
- 使用该物料大类创建物料后按新流程启动。
- 非管理员无法访问流程编辑功能。

### 阶段 7：批量物料生成和批量任务

涉及文件：

- `app/api.py`
- `app/schemas.py`
- `app/coding_engine.py`
- `frontend/src/views/ItemForm.vue`
- 可新增 `frontend/src/views/BatchItemCreate.vue`

任务：

1. 支持用户基于编码规则一次生成多条物料。
2. 每条物料独立创建流程实例。
3. 批量创建返回成功、失败、失败原因。
4. 批量创建时编码流水号保持并发安全。
5. 前端提供批量录入或 CSV 导入能力。

验收标准：

- 批量创建 100 条物料时编码唯一。
- 任一行失败不影响其他合法行创建，或按配置支持事务整体回滚。
- 每条物料都有独立流程实例和初始任务。

## 6. 前端页面改造清单

### 6.1 保留并调整

- `frontend/src/views/CodingRules.vue`
  - 保留编码规则管理。
  - 增加规则快照说明。
  - 增加批量生成入口。

- `frontend/src/views/ItemForm.vue`
  - 新建模式继续用于编码生成。
  - 编辑模式改为基于当前 active task 渲染字段。
  - 显示字段锁定状态。

- `frontend/src/views/ItemDetail.vue`
  - 展示流程实例、当前任务、并行任务状态。
  - 展示可执行操作：完成任务、退回、查看历史。

- `frontend/src/views/FieldPermissions.vue`
  - 后续迁移为节点字段权限配置。
  - 可保留为兼容页面，但不作为主配置入口。

- `frontend/src/views/WorkflowConfig.vue`
  - 改为流程模板列表和发布管理。

### 6.2 新增页面

- `WorkflowEditor.vue`
  - 流程模板编辑器。

- `TaskInbox.vue`
  - 当前用户待办任务。

- `WorkflowInstanceDetail.vue`
  - 单条物料流程实例详情，可合并进 `ItemDetail.vue`。

- `BatchItemCreate.vue`
  - 批量编码生成和物料导入。

## 7. API 设计建议

### 7.1 流程模板

- `GET /workflow/templates`
- `POST /workflow/templates`
- `GET /workflow/templates/{id}`
- `PUT /workflow/templates/{id}`
- `POST /workflow/templates/{id}/publish`
- `POST /workflow/templates/{id}/clone`
- `POST /workflow/templates/{id}/nodes`
- `PUT /workflow/nodes/{node_id}`
- `DELETE /workflow/nodes/{node_id}`
- `POST /workflow/templates/{id}/edges`
- `DELETE /workflow/edges/{edge_id}`
- `POST /workflow/categories/{category_id}/bind`

### 7.2 物料流程实例

- `GET /items/{item_id}/workflow`
- `POST /items/{item_id}/workflow/start`
- `GET /tasks/my`
- `GET /tasks/{task_id}`
- `PUT /tasks/{task_id}/attributes`
- `POST /tasks/{task_id}/complete`
- `POST /tasks/{task_id}/return`
- `GET /tasks/{task_id}/return-targets`

### 7.3 编码生成

- `POST /items/preview-code`
- `POST /items`
- `POST /items/batch`

## 8. 改动先后顺序

推荐顺序：

1. 修复当前明显缺陷和鉴权问题。
2. 明确编码模块和属性模块边界。
3. 新增流程模板基础表和 API。
4. 将现有线性流程迁移为默认流程模板。
5. 新增流程实例和任务表。
6. 创建物料时启动流程实例。
7. 用任务完成替代 `Item.status` 线性流转。
8. 实现节点字段权限。
9. 实现字段锁定。
10. 实现退回。
11. 实现并行 split/join。
12. 改造前端物料详情和属性编辑。
13. 实现流程编辑器。
14. 实现批量生成和批量流程启动。
15. 补充自动化测试和端到端测试。

## 9. 风险点

### 9.1 流程模型复杂度风险

风险：

- 如果直接追求完整 BPMN，开发周期和测试成本会过高。

控制：

- 第一版只实现受控 DAG。
- 节点类型和完成策略保持有限枚举。
- 自定义条件暂时只预留字段，不做表达式引擎。

### 9.2 历史数据迁移风险

风险：

- 现有 `Item.status` 和 `WorkflowTransition` 数据迁移到流程实例时可能不准确。

控制：

- 保留旧字段。
- 新增流程实例表，不立即删除旧表。
- 对历史物料生成兼容流程实例。
- 迁移前备份数据库。

### 9.3 字段锁定规则风险

风险：

- 退回、重提交流程中容易出现字段锁状态错误。

控制：

- 锁定表保留 active 标记和历史记录。
- 不做物理删除。
- 每次完成和退回都通过工作流引擎统一处理。

### 9.4 并行任务一致性风险

风险：

- 多个角色同时编辑不同字段时可能互相覆盖 JSONB。

控制：

- 保存属性时只 patch 当前字段，不整体覆盖 attributes。
- 使用数据库事务。
- 可增加乐观锁字段，例如 `attributes_version`。

### 9.5 编码并发风险

风险：

- 多用户同时创建物料导致编码重复。

控制：

- 使用数据库序列或计数表行级锁。
- 对 `item_code` 唯一冲突增加重试。

### 9.6 权限绕过风险

风险：

- 前端禁用字段不能作为安全边界。

控制：

- 所有权限、锁定、必填校验必须在后端执行。
- 管理类接口必须检查管理员角色。

## 10. 回滚方案

### 10.1 代码回滚

- 每个阶段独立提交。
- 阶段 1 只修复当前缺陷，可单独发布。
- 阶段 2 到阶段 4 使用新表并保留旧表，必要时可关闭新流程入口。
- 前端通过路由和菜单开关控制新页面是否可见。

### 10.2 数据库回滚

- 新表上线前执行数据库备份。
- 阶段 2 之后不删除旧的 `WorkflowTransition`、`FieldPermission`、`Item.status`。
- 新增表可通过停用绑定关系回退到旧线性流程。
- 已发布流程模板不做物理删除，只归档。

### 10.3 功能开关

建议新增配置：

- `ENABLE_WORKFLOW_TEMPLATE`
- `ENABLE_TASK_ENGINE`
- `ENABLE_FIELD_LOCK`
- `ENABLE_BATCH_CREATE`

回滚时关闭对应开关：

- 关闭 `ENABLE_TASK_ENGINE` 后，新建物料走旧流程。
- 关闭 `ENABLE_FIELD_LOCK` 后，仅保留旧字段权限。
- 关闭 `ENABLE_WORKFLOW_TEMPLATE` 后，隐藏流程编辑器。

## 11. 验证标准

### 11.1 单元测试

必须覆盖：

- 编码生成规则。
- 编码并发唯一性。
- 流程模板发布后不可修改。
- 物料创建后生成流程实例。
- 节点字段权限计算。
- required 字段校验。
- 字段锁定和解锁。
- 普通退回。
- 并行分支退回。
- 并行 join 的 `all` 和 `any` 策略。

### 11.2 API 集成测试

必须覆盖以下业务路径：

1. 管理员创建物料大类。
2. 管理员创建编码规则。
3. 管理员创建流程模板。
4. 管理员配置工程、质检、仓储、采购、财务节点。
5. 管理员配置质检、仓储、采购并行。
6. 管理员配置财务依赖采购完成。
7. 管理员发布流程并绑定物料大类。
8. 用户依据编码规则创建物料。
9. 系统为该物料创建流程实例。
10. 工程完成后激活并行任务。
11. 质检、仓储、采购分别编辑各自字段。
12. 财务在采购完成前不可编辑。
13. 采购完成后财务任务激活。
14. 财务发现采购字段错误，退回采购分支。
15. 采购修改并重新完成。
16. 财务继续完成。
17. 全部必要任务完成后物料 approved。

### 11.3 前端验证

必须验证：

- 非管理员看不到流程编辑器。
- 管理员可创建并发布流程。
- 物料详情能展示并行任务状态。
- 当前用户只看到自己角色可处理的任务。
- 锁定字段显示只读。
- 退回时可选择合法退回目标。
- 批量创建结果能展示成功和失败明细。

### 11.4 数据验证

必须验证：

- 每条物料只有一个 active 流程实例。
- 每个 active task 都能追溯到节点和角色。
- 每次字段变更都有历史。
- 每个锁定字段都能追溯到完成任务。
- 流程模板版本和物料实例绑定稳定，不受后续模板修改影响。

## 12. 建议优先级

P0：

- 修复当前接口缺陷。
- 管理接口鉴权。
- 编码生成并发安全。
- 创建物料时属性过滤和编码一致。
- required 字段流转校验。

P1：

- 流程模板模型。
- 物料大类绑定流程模板。
- 流程实例和任务引擎。
- 节点字段权限。
- 字段锁定。

P2：

- 并行 split/join。
- 退回指定分支。
- 流程编辑器。
- 当前用户待办。

P3：

- 批量编码生成。
- 流程模板复制和版本比较。
- 更完整的流程可视化画布。
- 高级条件表达式。

## 13. 第一轮建议开发切片

建议第一轮不要直接做完整流程编辑器，而是先完成可运行闭环：

1. 后端建流程模板、节点、边、任务模型。
2. 用种子数据写死一个含并行分支的默认模板。
3. 创建物料时启动该模板。
4. 实现任务完成和字段锁定。
5. 实现采购完成前财务不可处理。
6. 实现退回采购分支。
7. 前端只做任务列表和物料任务详情。

这一轮完成后，再开发可视化流程编辑器，风险更低。
