import datetime
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.auth import get_user_role_ids
from app.models import (
    CategoryWorkflowBinding,
    FieldPermission,
    Item,
    ItemAttributeHistory,
    ItemFieldLock,
    ItemHistory,
    ItemWorkflowInstance,
    ItemWorkflowTask,
    User,
    WorkflowEdge,
    WorkflowNode,
    WorkflowTemplate,
)


def _active_instance(item_id: int, db: Session) -> Optional[ItemWorkflowInstance]:
    return (
        db.query(ItemWorkflowInstance)
        .filter(
            ItemWorkflowInstance.item_id == item_id,
            ItemWorkflowInstance.status.in_(["in_progress", "returned"]),
        )
        .order_by(ItemWorkflowInstance.id.desc())
        .first()
    )


def _node_roles(node: WorkflowNode) -> list[int]:
    return [nr.role_id for nr in node.roles]


def get_locked_attrs(item_id: int, db: Session) -> list[str]:
    rows = db.query(ItemFieldLock).filter(
        ItemFieldLock.item_id == item_id,
        ItemFieldLock.active == True,
    ).all()
    return sorted({r.attr_key for r in rows})


def get_editable_attrs_for_user(item: Item, user: User, db: Session) -> list[str]:
    role_ids = get_user_role_ids(user, db)
    instance = _active_instance(item.id, db)
    if instance:
        tasks = db.query(ItemWorkflowTask).filter(
            ItemWorkflowTask.instance_id == instance.id,
            ItemWorkflowTask.status == "active",
            ItemWorkflowTask.role_id.in_(role_ids),
        ).all()
        attrs = {
            fp.attr_key
            for task in tasks
            for fp in task.node.field_permissions
            if fp.editable
        }
        locked = set(get_locked_attrs(item.id, db))
        return sorted(attrs - locked)

    # Backward-compatible fallback for items without a workflow instance.
    fps = db.query(FieldPermission).filter(
        FieldPermission.role_id.in_(role_ids),
        ((FieldPermission.category_id == item.category_id) | (FieldPermission.category_id.is_(None))),
    ).all()
    return sorted({fp.attr_key for fp in fps})


def get_required_attrs_for_legacy_status(category_id: int, role_ids: list[int], db: Session) -> list[str]:
    fps = db.query(FieldPermission).filter(
        FieldPermission.role_id.in_(role_ids),
        FieldPermission.required == True,
        ((FieldPermission.category_id == category_id) | (FieldPermission.category_id.is_(None))),
    ).all()
    return sorted({fp.attr_key for fp in fps})


def start_workflow_for_item(item: Item, db: Session) -> Optional[ItemWorkflowInstance]:
    binding = (
        db.query(CategoryWorkflowBinding)
        .join(WorkflowTemplate, WorkflowTemplate.id == CategoryWorkflowBinding.workflow_template_id)
        .filter(
            CategoryWorkflowBinding.category_id == item.category_id,
            CategoryWorkflowBinding.active == True,
            WorkflowTemplate.status == "published",
        )
        .order_by(CategoryWorkflowBinding.id.desc())
        .first()
    )
    if not binding:
        return None

    instance = ItemWorkflowInstance(
        item_id=item.id,
        template_id=binding.workflow_template_id,
        template_version=binding.workflow_template.version,
        status="in_progress",
    )
    db.add(instance)
    db.flush()

    start_nodes = [
        n for n in binding.workflow_template.nodes
        if n.node_type == "start"
    ]
    for node in start_nodes:
        _activate_successors(instance, node, db)

    item.status = "in_progress"
    return instance


def _activate_successors(instance: ItemWorkflowInstance, node: WorkflowNode, db: Session):
    edges = db.query(WorkflowEdge).filter(
        WorkflowEdge.template_id == instance.template_id,
        WorkflowEdge.from_node_id == node.id,
        WorkflowEdge.edge_type == "forward",
    ).all()
    for edge in edges:
        _activate_node(instance, edge.to_node, db)


def _activate_node(instance: ItemWorkflowInstance, node: WorkflowNode, db: Session):
    if node.node_type in ("start", "parallel_split"):
        _activate_successors(instance, node, db)
        return

    if node.node_type == "parallel_join":
        if _join_ready(instance, node, db):
            _activate_successors(instance, node, db)
        return

    if node.node_type == "end":
        instance.status = "approved"
        instance.completed_at = datetime.datetime.utcnow()
        instance.item.status = "approved"
        return

    if node.node_type != "task":
        return

    existing = db.query(ItemWorkflowTask).filter(
        ItemWorkflowTask.instance_id == instance.id,
        ItemWorkflowTask.node_id == node.id,
        ItemWorkflowTask.status.in_(["pending", "active", "completed"]),
    ).first()
    if existing:
        if existing.status == "pending":
            existing.status = "active"
            existing.activated_at = datetime.datetime.utcnow()
        return

    role_ids = _node_roles(node)
    if not role_ids:
        raise HTTPException(status_code=400, detail=f"流程节点 {node.name} 未配置执行角色")
    for role_id in role_ids:
        db.add(ItemWorkflowTask(
            instance_id=instance.id,
            item_id=instance.item_id,
            node_id=node.id,
            role_id=role_id,
            status="active",
            activated_at=datetime.datetime.utcnow(),
        ))


def _join_ready(instance: ItemWorkflowInstance, join_node: WorkflowNode, db: Session) -> bool:
    incoming = db.query(WorkflowEdge).filter(
        WorkflowEdge.template_id == instance.template_id,
        WorkflowEdge.to_node_id == join_node.id,
        WorkflowEdge.edge_type == "forward",
    ).all()
    predecessor_ids = [e.from_node_id for e in incoming]
    if not predecessor_ids:
        return True
    completed_count = db.query(ItemWorkflowTask).filter(
        ItemWorkflowTask.instance_id == instance.id,
        ItemWorkflowTask.node_id.in_(predecessor_ids),
        ItemWorkflowTask.status == "completed",
    ).count()
    if join_node.completion_policy == "any":
        return completed_count > 0
    return completed_count >= len(predecessor_ids)


def get_user_active_tasks(user: User, db: Session) -> list[ItemWorkflowTask]:
    role_ids = get_user_role_ids(user, db)
    if not role_ids:
        return []
    return db.query(ItemWorkflowTask).filter(
        ItemWorkflowTask.status == "active",
        ItemWorkflowTask.role_id.in_(role_ids),
    ).order_by(ItemWorkflowTask.activated_at.desc()).all()


def update_task_attributes(task_id: int, attrs: dict[str, str], user: User, db: Session) -> ItemWorkflowTask:
    task = _get_user_task(task_id, user, db)
    item = task.item
    editable = {
        fp.attr_key
        for fp in task.node.field_permissions
        if fp.editable
    }
    locked = set(get_locked_attrs(item.id, db))
    allowed = editable - locked
    rejected = [k for k in attrs if k not in allowed]
    if rejected:
        raise HTTPException(status_code=403, detail=f"字段不可编辑或已锁定: {', '.join(sorted(rejected))}")

    current = dict(item.attributes or {})
    for key, value in attrs.items():
        old = current.get(key)
        current[key] = value
        db.add(ItemAttributeHistory(
            item_id=item.id,
            task_id=task.id,
            attr_key=key,
            old_value=None if old is None else str(old),
            new_value=None if value is None else str(value),
            operator_id=user.id,
        ))
        db.add(ItemHistory(
            item_id=item.id,
            action="attribute_updated",
            field_key=key,
            field_value=None if value is None else str(value),
            operator_id=user.id,
            comment=f"任务 {task.node.name}",
        ))
    item.attributes = current
    return task


def complete_task(task_id: int, user: User, db: Session, comment: str | None = None) -> ItemWorkflowTask:
    task = _get_user_task(task_id, user, db)
    item = task.item
    attrs = item.attributes or {}
    required = [
        fp.attr_key for fp in task.node.field_permissions
        if fp.required and not attrs.get(fp.attr_key)
    ]
    if required:
        raise HTTPException(status_code=400, detail=f"必填字段未填写: {', '.join(required)}")

    now = datetime.datetime.utcnow()
    task.status = "completed"
    task.completed_by = user.id
    task.completed_at = now
    db.add(ItemHistory(
        item_id=item.id,
        action="task_completed",
        to_status=task.node.node_key,
        operator_id=user.id,
        comment=comment,
    ))

    locked = dict(item.locked_fields or {})
    for fp in task.node.field_permissions:
        if not fp.lock_on_complete or not fp.editable:
            continue
        existing = db.query(ItemFieldLock).filter(
            ItemFieldLock.item_id == item.id,
            ItemFieldLock.attr_key == fp.attr_key,
            ItemFieldLock.active == True,
        ).first()
        if not existing:
            db.add(ItemFieldLock(
                item_id=item.id,
                attr_key=fp.attr_key,
                locked_by_task_id=task.id,
                locked_by_node_id=task.node_id,
            ))
        locked[fp.attr_key] = {"task_id": task.id, "node_id": task.node_id}
    item.locked_fields = locked

    db.flush()
    _activate_successors(task.instance, task.node, db)
    db.flush()
    _activate_ready_joins(task.instance, db)
    return task


def _activate_ready_joins(instance: ItemWorkflowInstance, db: Session):
    joins = db.query(WorkflowNode).filter(
        WorkflowNode.template_id == instance.template_id,
        WorkflowNode.node_type == "parallel_join",
    ).all()
    for join in joins:
        if _join_ready(instance, join, db):
            _activate_successors(instance, join, db)


def get_return_targets(task_id: int, user: User, db: Session) -> list[ItemWorkflowTask]:
    task = _get_user_task(task_id, user, db)
    node_ids = _return_target_node_ids(task, db)
    if not node_ids:
        return []
    return db.query(ItemWorkflowTask).filter(
        ItemWorkflowTask.instance_id == task.instance_id,
        ItemWorkflowTask.node_id.in_(node_ids),
        ItemWorkflowTask.status == "completed",
    ).all()


def _return_target_node_ids(task: ItemWorkflowTask, db: Session) -> list[int]:
    config = task.node.config or {}
    explicit = db.query(WorkflowEdge).filter(
        WorkflowEdge.template_id == task.instance.template_id,
        WorkflowEdge.from_node_id == task.node_id,
        WorkflowEdge.edge_type == "return",
    ).all()
    explicit_ids = [edge.to_node_id for edge in explicit]
    default_node_id = config.get("default_reject_node_id")
    if default_node_id:
        explicit_ids = [int(default_node_id), *explicit_ids]
    if explicit_ids:
        return sorted(set(explicit_ids), key=explicit_ids.index)

    incoming = db.query(WorkflowEdge).filter(
        WorkflowEdge.template_id == task.instance.template_id,
        WorkflowEdge.to_node_id == task.node_id,
        WorkflowEdge.edge_type == "forward",
    ).all()
    node_ids: list[int] = []
    for edge in incoming:
        predecessor = edge.from_node
        if predecessor.node_type == "parallel_join":
            join_incoming = db.query(WorkflowEdge).filter(
                WorkflowEdge.template_id == task.instance.template_id,
                WorkflowEdge.to_node_id == predecessor.id,
                WorkflowEdge.edge_type == "forward",
            ).all()
            node_ids.extend(e.from_node_id for e in join_incoming)
        elif predecessor.node_type == "task":
            node_ids.append(predecessor.id)
    return sorted(set(node_ids))


def return_task(task_id: int, target_task_id: int, user: User, db: Session, reason: str) -> ItemWorkflowTask:
    task = _get_user_task(task_id, user, db)
    target = db.query(ItemWorkflowTask).filter(
        ItemWorkflowTask.id == target_task_id,
        ItemWorkflowTask.instance_id == task.instance_id,
        ItemWorkflowTask.status == "completed",
    ).first()
    if not target:
        raise HTTPException(status_code=404, detail="退回目标不存在或不可退回")

    now = datetime.datetime.utcnow()
    task.status = "returned"
    task.return_reason = reason
    task.completed_by = user.id
    task.completed_at = now

    target.status = "active"
    target.completed_by = None
    target.returned_from_task_id = task.id
    target.return_reason = reason
    target.activated_at = now

    db.query(ItemWorkflowTask).filter(
        ItemWorkflowTask.instance_id == task.instance_id,
        ItemWorkflowTask.id != target.id,
        ItemWorkflowTask.completed_at != None,
        ItemWorkflowTask.completed_at >= target.completed_at,
    ).update({
        "status": "stale",
        "return_reason": f"因退回 {target.node.name} 作废",
    }, synchronize_session=False)
    target.completed_at = None

    target_editable_fields = [fp.attr_key for fp in target.node.field_permissions if fp.editable]
    for attr_key in target_editable_fields:
        db.query(ItemFieldLock).filter(
            ItemFieldLock.item_id == target.item_id,
            ItemFieldLock.attr_key == attr_key,
            ItemFieldLock.active == True,
        ).update({
            "active": False,
            "unlocked_at": now,
        }, synchronize_session=False)

    item = task.item
    locked = dict(item.locked_fields or {})
    for attr_key in target_editable_fields:
        locked.pop(attr_key, None)
    item.locked_fields = locked
    item.status = "returned"
    task.instance.status = "returned"

    db.add(ItemHistory(
        item_id=item.id,
        action="task_returned",
        from_status=task.node.node_key,
        to_status=target.node.node_key,
        operator_id=user.id,
        comment=reason,
    ))
    return target


def _get_user_task(task_id: int, user: User, db: Session) -> ItemWorkflowTask:
    role_ids = get_user_role_ids(user, db)
    task = db.query(ItemWorkflowTask).filter(ItemWorkflowTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.status != "active":
        raise HTTPException(status_code=400, detail="任务不是可处理状态")
    if task.role_id not in role_ids:
        raise HTTPException(status_code=403, detail="当前角色无权处理该任务")
    return task
