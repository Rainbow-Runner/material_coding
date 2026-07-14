from typing import Optional
import csv, io, re
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy.orm import Session, object_session
from sqlalchemy import text
from app.database import get_db
from app.models import (
    User, UserRoleAssignment, Role,
    ItemCategory, CodingRule, CodingRuleSegment,
    CodingLookupTable, CodingLookupRow,
    Item, FieldPermission,
    WorkflowTransition, ItemHistory,
    PropertyDef,
    WorkflowTemplate, WorkflowNode, WorkflowNodeRole, WorkflowEdge,
    WorkflowNodeFieldPermission, CategoryWorkflowBinding,
    ItemWorkflowInstance, ItemWorkflowTask,
)
from app.schemas import (
    UserCreate, UserResponse, RoleResponse,
    ItemCategoryCreate, ItemCategoryResponse,
    CodingRuleCreate, CodingRuleResponse, SegmentResponse,
    LookupTableCreate, LookupTableUpdate, LookupTableResponse,
    LookupRowCreate, LookupRowUpdate, LookupRowResponse,
    ItemCreate, ItemBatchCreate, ItemResponse, ItemPreviewRequest,
    ItemHistoryResponse,
    TransitionCreate, TransitionResponse, TransitionAction,
    FieldPermissionCreate, FieldPermissionResponse,
    PropertyDefCreate, PropertyDefUpdate, PropertyDefResponse,
    ItemSearchResult, ImportResult, BatchCreateResult,
    WorkflowTemplateCreate, WorkflowTemplateUpdate, WorkflowTemplateResponse,
    WorkflowNodeCreate, WorkflowNodeUpdate, WorkflowNodeResponse,
    WorkflowNodeFieldPermissionResponse,
    WorkflowEdgeCreate, WorkflowEdgeUpdate, WorkflowEdgeResponse,
    CategoryWorkflowBindingCreate, CategoryWorkflowBindingResponse,
    TaskResponse, WorkflowInstanceResponse, TaskAttributeUpdate,
    CompleteTaskAction, ReturnTaskAction,
)
from app.auth import hash_password, get_current_user, get_user_roles, get_user_role_ids
from app.coding_engine import generate_item_code, preview_item_code, generate_description, preview_description, build_generation_snapshot
from app.email_service import notify_task_assignment
from app.workflow_engine import (
    complete_task,
    get_editable_attrs_for_user,
    get_locked_attrs,
    get_required_attrs_for_legacy_status,
    get_return_targets,
    get_user_active_tasks,
    return_task,
    start_workflow_for_item,
    update_task_attributes,
)

router = APIRouter()


# ─── Helper ──────────────────────────────────────────────────────────

def _item_to_response(item: Item, db: Session, user: Optional[User] = None) -> ItemResponse:
    editable_attrs = get_editable_attrs_for_user(item, user, db) if user else []
    locked_attrs = get_locked_attrs(item.id, db)
    return ItemResponse(
        id=item.id,
        item_code=item.item_code,
        internal_code=item.internal_code,
        category_id=item.category_id,
        category_name=item.category.name if item.category else None,
        description=item.description,
        description_en=item.description_en,
        status=item.status,
        created_by=item.created_by,
        creator_name=item.creator.display_name if item.creator else None,
        created_at=item.created_at,
        attributes=item.attributes or {},
        code_generation_snapshot=item.code_generation_snapshot or {},
        editable_attrs=editable_attrs,
        locked_attrs=locked_attrs,
        history=[
            ItemHistoryResponse(
                id=h.id, action=h.action,
                from_status=h.from_status, to_status=h.to_status,
                field_key=h.field_key, field_value=h.field_value,
                operator=h.operator.display_name if h.operator else None,
                comment=h.comment, created_at=h.created_at,
            )
            for h in item.history
        ],
    )


def _get_editable_attrs(category_id: int, role_ids: list[int], status: str, db: Session) -> list[str]:
    """返回当前角色在当前状态下可编辑的属性键名"""
    fps = db.query(FieldPermission).filter(
        FieldPermission.role_id.in_(role_ids),
        ((FieldPermission.category_id == category_id) | (FieldPermission.category_id.is_(None))),
    ).all()
    return list(set(fp.attr_key for fp in fps)) if fps else []


def _has_any_role(user: User, db: Session, allowed_roles: set[str]) -> bool:
    roles = set(get_user_roles(user, db))
    return user.username == "admin" or bool(roles & allowed_roles)


def require_admin(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    if not _has_any_role(user, db, {"admin", "workflow_admin", "coding_admin", "user_admin"}):
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def require_coding_admin(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    if not _has_any_role(user, db, {"admin", "coding_admin"}):
        raise HTTPException(status_code=403, detail="需要编码规则管理员权限")
    return user


def require_workflow_admin(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    if not _has_any_role(user, db, {"admin", "workflow_admin"}):
        raise HTTPException(status_code=403, detail="需要流程管理员权限")
    return user


def require_user_admin(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    if not _has_any_role(user, db, {"admin", "user_admin"}):
        raise HTTPException(status_code=403, detail="需要用户管理员权限")
    return user


def _task_to_response(task: ItemWorkflowTask) -> TaskResponse:
    db = object_session(task)
    locked = set(get_locked_attrs(task.item_id, db)) if db else set()
    visible = []
    editable = []
    required = []
    for fp in task.node.field_permissions:
        if fp.visible or fp.editable or fp.required:
            visible.append(fp.attr_key)
        if fp.editable:
            editable.append(fp.attr_key)
        if fp.required:
            required.append(fp.attr_key)
    visible = sorted(set(visible))
    editable = sorted(set(editable) - locked)
    required = sorted(set(required) - locked)
    return TaskResponse(
        id=task.id,
        item_id=task.item_id,
        instance_id=task.instance_id,
        node_id=task.node_id,
        node_name=task.node.name if task.node else None,
        node_key=task.node.node_key if task.node else None,
        role_id=task.role_id,
        role_name=task.role.label if task.role else None,
        status=task.status,
        visible_attrs=visible,
        editable_attrs=editable,
        required_attrs=required,
        locked_attrs=sorted(locked.intersection(visible)),
        activated_at=task.activated_at,
        completed_at=task.completed_at,
    )


def _node_to_response(node: WorkflowNode) -> WorkflowNodeResponse:
    return WorkflowNodeResponse(
        id=node.id,
        template_id=node.template_id,
        node_key=node.node_key,
        name=node.name,
        node_type=node.node_type,
        completion_policy=node.completion_policy,
        role_ids=[nr.role_id for nr in node.roles],
        role_names=[nr.role.label for nr in node.roles if nr.role],
        field_permissions=[
            WorkflowNodeFieldPermissionResponse.model_validate(fp)
            for fp in node.field_permissions
        ],
        position_x=node.position_x or 0,
        position_y=node.position_y or 0,
        config=node.config or {},
    )


def _template_to_response(template: WorkflowTemplate) -> WorkflowTemplateResponse:
    return WorkflowTemplateResponse(
        id=template.id,
        name=template.name,
        description=template.description,
        version=template.version,
        status=template.status,
        created_by=template.created_by,
        created_at=template.created_at,
        published_at=template.published_at,
        nodes=[_node_to_response(n) for n in template.nodes],
        edges=[WorkflowEdgeResponse.model_validate(e) for e in template.edges],
    )


def _get_coding_attr_keys(db: Session) -> set[str]:
    rows = (
        db.query(CodingRuleSegment.source_field, CodingRuleSegment.label)
        .filter(CodingRuleSegment.segment_type.in_(["field", "lookup"]))
        .all()
    )
    return {source_field or label for source_field, label in rows if source_field or label}


def _record_history(
    db: Session, item_id: int, action: str, operator_id: int,
    from_status: str = None, to_status: str = None,
    field_key: str = None, field_value: str = None,
    comment: str = None,
):
    h = ItemHistory(
        item_id=item_id, action=action,
        from_status=from_status, to_status=to_status,
        field_key=field_key, field_value=field_value,
        operator_id=operator_id, comment=comment,
    )
    db.add(h)


def _create_item_record(req: ItemCreate, user: User, db: Session) -> Item:
    coding_attrs = req.coding_attributes if req.coding_attributes is not None else req.attributes
    coding_attrs = {k: v for k, v in (coding_attrs or {}).items() if v is not None and v != ""}

    try:
        item_code = generate_item_code(req.category_id, coding_attrs, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        auto_desc = generate_description(req.category_id, coding_attrs, db, lang="zh")
    except ValueError:
        auto_desc = req.description or ""
    try:
        auto_desc_en = generate_description(req.category_id, coding_attrs, db, lang="en")
    except ValueError:
        auto_desc_en = req.description_en or ""
    if req.description:
        auto_desc = req.description
    if req.description_en:
        auto_desc_en = req.description_en

    seq_val = db.execute(text("SELECT nextval('item_internal_seq')")).scalar()
    internal_code = f"MC-{seq_val:010d}"
    snapshot = build_generation_snapshot(
        req.category_id,
        coding_attrs,
        db,
        item_code=item_code,
        description=auto_desc,
        description_en=auto_desc_en,
    )
    item = Item(
        item_code=item_code,
        internal_code=internal_code,
        category_id=req.category_id,
        description=auto_desc,
        description_en=auto_desc_en,
        status="draft",
        created_by=user.id,
        attributes={},
        code_generation_snapshot=snapshot,
    )
    db.add(item)
    db.flush()
    start_workflow_for_item(item, db)
    _record_history(db, item.id, "created", user.id, to_status=item.status)
    return item


def _get_next_role_for_status(status: str, category_id: int, db: Session) -> Optional[Role]:
    """根据当前状态找到下一个需要处理此状态的角色"""
    wt = db.query(WorkflowTransition).filter(
        WorkflowTransition.from_status == status,
        (WorkflowTransition.category_id == category_id) | (WorkflowTransition.category_id.is_(None)),
    ).first()
    if wt:
        return wt.role
    return None


def _send_notification(
    db: Session, item: Item, to_role: Role, comment: str = None,
):
    """发送邮件通知给指定角色的所有用户"""
    assignees = (
        db.query(User)
        .join(UserRoleAssignment, UserRoleAssignment.user_id == User.id)
        .filter(UserRoleAssignment.role_id == to_role.id)
        .all()
    )
    for assignee in assignees:
        if assignee.email:
            notify_task_assignment(
                to_email=assignee.email,
                recipient_name=assignee.display_name,
                item_code=item.item_code,
                item_description=item.description or "",
                task=f"填写{to_role.label}属性并确认",
                from_role=getattr(item.creator, "display_name", ""),
                comment=comment,
            )


# ─── Auth ────────────────────────────────────────────────────────────

from fastapi import APIRouter, Depends, HTTPException
from app.schemas import LoginRequest, TokenResponse
from app.auth import verify_password, create_access_token, get_user_roles

auth_router = APIRouter(prefix="/auth", tags=["认证"])


@auth_router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="用户已被禁用")
    roles = get_user_roles(user, db)
    token = create_access_token({"user_id": user.id, "username": user.username})
    return TokenResponse(
        access_token=token, user_id=user.id,
        username=user.username, display_name=user.display_name,
        roles=roles,
    )


@auth_router.get("/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    roles = get_user_roles(user, db)
    return UserResponse(
        id=user.id, username=user.username, email=user.email,
        display_name=user.display_name, is_active=user.is_active, roles=roles,
    )


@auth_router.post("/users", response_model=UserResponse)
def create_user(req: UserCreate, db: Session = Depends(get_db), _: User = Depends(require_user_admin)):
    if db.query(User).filter(User.username == req.username).first():
        raise HTTPException(status_code=400, detail="用户名已存在")
    if db.query(User).filter(User.email == req.email).first():
        raise HTTPException(status_code=400, detail="邮箱已存在")
    user = User(
        username=req.username, email=req.email,
        hashed_password=hash_password(req.password),
        display_name=req.display_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return UserResponse(
        id=user.id, username=user.username, email=user.email,
        display_name=user.display_name, is_active=user.is_active,
    )


# ─── Roles ───────────────────────────────────────────────────────────

role_router = APIRouter(prefix="/roles", tags=["角色管理"])


@role_router.get("", response_model=list[RoleResponse])
def list_roles(db: Session = Depends(get_db)):
    return db.query(Role).order_by(Role.seq).all()


# ─── Item Categories ────────────────────────────────────────────────

cat_router = APIRouter(prefix="/categories", tags=["物料大类"])


@cat_router.get("", response_model=list[ItemCategoryResponse])
def list_categories(db: Session = Depends(get_db)):
    cats = db.query(ItemCategory).filter(ItemCategory.parent_id.is_(None)).all()
    return cats


@cat_router.post("", response_model=ItemCategoryResponse)
def create_category(req: ItemCategoryCreate, db: Session = Depends(get_db), _: User = Depends(require_coding_admin)):
    if db.query(ItemCategory).filter(ItemCategory.code == req.code).first():
        raise HTTPException(status_code=400, detail="分类编码已存在")
    cat = ItemCategory(code=req.code, name=req.name, parent_id=req.parent_id)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


# ─── Coding Rules ───────────────────────────────────────────────────

rule_router = APIRouter(prefix="/coding-rules", tags=["编码规则"])


@rule_router.get("", response_model=list[CodingRuleResponse])
def list_rules(db: Session = Depends(get_db)):
    rules = db.query(CodingRule).all()
    result = []
    for r in rules:
        segs = db.query(CodingRuleSegment).filter(CodingRuleSegment.rule_id == r.id).order_by(CodingRuleSegment.seq).all()
        result.append(CodingRuleResponse(
            id=r.id, category_id=r.category_id, rule_name=r.rule_name, active=r.active,
            desc_separator=r.desc_separator or "",
            segments=[SegmentResponse.model_validate(s.__dict__) for s in segs],
        ))
    return result


@rule_router.get("/by-category/{category_id}", response_model=CodingRuleResponse)
def get_rule_by_category(category_id: int, db: Session = Depends(get_db)):
    rule = db.query(CodingRule).filter(CodingRule.category_id == category_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="未找到编码规则")
    segs = db.query(CodingRuleSegment).filter(CodingRuleSegment.rule_id == rule.id).order_by(CodingRuleSegment.seq).all()
    return CodingRuleResponse(
        id=rule.id, category_id=rule.category_id, rule_name=rule.rule_name, active=rule.active,
        desc_separator=rule.desc_separator or "",
        segments=[SegmentResponse.model_validate(s.__dict__) for s in segs],
    )


@rule_router.put("/{rule_id}", response_model=CodingRuleResponse)
def update_rule(rule_id: int, req: CodingRuleCreate, db: Session = Depends(get_db), _: User = Depends(require_coding_admin)):
    rule = db.query(CodingRule).filter(CodingRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="规则不存在")
    rule.rule_name = req.rule_name
    rule.desc_separator = req.desc_separator or ""
    # 删除旧段
    db.query(CodingRuleSegment).filter(CodingRuleSegment.rule_id == rule.id).delete()
    for s in req.segments:
        db.add(CodingRuleSegment(rule_id=rule.id, **s.model_dump()))
    db.commit()
    db.refresh(rule)
    segs = db.query(CodingRuleSegment).filter(CodingRuleSegment.rule_id == rule.id).order_by(CodingRuleSegment.seq).all()
    return CodingRuleResponse(
        id=rule.id, category_id=rule.category_id, rule_name=rule.rule_name, active=rule.active,
        desc_separator=rule.desc_separator or "",
        segments=[SegmentResponse.model_validate(s.__dict__) for s in segs],
    )


@rule_router.post("", response_model=CodingRuleResponse)
def create_rule(req: CodingRuleCreate, db: Session = Depends(get_db), _: User = Depends(require_coding_admin)):
    if db.query(CodingRule).filter(CodingRule.category_id == req.category_id).first():
        raise HTTPException(status_code=400, detail="该分类已有编码规则")
    rule = CodingRule(category_id=req.category_id, rule_name=req.rule_name, desc_separator=req.desc_separator or "")
    db.add(rule)
    db.flush()
    for s in req.segments:
        db.add(CodingRuleSegment(rule_id=rule.id, **s.model_dump()))
    db.commit()
    db.refresh(rule)
    segs = db.query(CodingRuleSegment).filter(CodingRuleSegment.rule_id == rule.id).order_by(CodingRuleSegment.seq).all()
    return CodingRuleResponse(
        id=rule.id, category_id=rule.category_id, rule_name=rule.rule_name, active=rule.active,
        desc_separator=rule.desc_separator or "",
        segments=[SegmentResponse.model_validate(s.__dict__) for s in segs],
    )


@rule_router.delete("/{rule_id}")
def delete_rule(rule_id: int, db: Session = Depends(get_db), _: User = Depends(require_coding_admin)):
    rule = db.query(CodingRule).filter(CodingRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="规则不存在")
    db.delete(rule)
    db.commit()
    return {"ok": True}


# ─── Lookup Tables ──────────────────────────────────────────────────

lookup_router = APIRouter(prefix="/lookups", tags=["码段映射表"])


@lookup_router.get("", response_model=list[LookupTableResponse])
def list_lookups(db: Session = Depends(get_db)):
    return db.query(CodingLookupTable).all()


@lookup_router.get("/{table_name}", response_model=LookupTableResponse)
def get_lookup(table_name: str, db: Session = Depends(get_db)):
    tbl = db.query(CodingLookupTable).filter(CodingLookupTable.table_name == table_name).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="映射表不存在")
    return tbl


@lookup_router.post("", response_model=LookupTableResponse)
def create_lookup(req: LookupTableCreate, db: Session = Depends(get_db), _: User = Depends(require_coding_admin)):
    if db.query(CodingLookupTable).filter(CodingLookupTable.table_name == req.table_name).first():
        raise HTTPException(status_code=400, detail="映射表名已存在")
    tbl = CodingLookupTable(table_name=req.table_name, label=req.label)
    db.add(tbl)
    db.flush()
    for r in req.rows:
        db.add(CodingLookupRow(table_id=tbl.id, **r.model_dump()))
    db.commit()
    db.refresh(tbl)
    return tbl


@lookup_router.put("/{table_id}", response_model=LookupTableResponse)
def update_lookup(table_id: int, req: LookupTableUpdate, db: Session = Depends(get_db), _: User = Depends(require_coding_admin)):
    tbl = db.query(CodingLookupTable).filter(CodingLookupTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="映射表不存在")
    if req.table_name is not None:
        exists = db.query(CodingLookupTable).filter(
            CodingLookupTable.table_name == req.table_name,
            CodingLookupTable.id != table_id,
        ).first()
        if exists:
            raise HTTPException(status_code=400, detail="映射表名已存在")
        tbl.table_name = req.table_name
    if req.label is not None:
        tbl.label = req.label
    db.commit()
    db.refresh(tbl)
    return tbl


@lookup_router.delete("/{table_id}")
def delete_lookup(table_id: int, db: Session = Depends(get_db), _: User = Depends(require_coding_admin)):
    tbl = db.query(CodingLookupTable).filter(CodingLookupTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="映射表不存在")
    db.delete(tbl)
    db.commit()
    return {"ok": True}


@lookup_router.post("/{table_id}/rows", response_model=LookupRowResponse)
def add_row(table_id: int, req: LookupRowCreate, db: Session = Depends(get_db), _: User = Depends(require_coding_admin)):
    tbl = db.query(CodingLookupTable).filter(CodingLookupTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="映射表不存在")
    row = CodingLookupRow(table_id=table_id, **req.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@lookup_router.put("/rows/{row_id}", response_model=LookupRowResponse)
def update_row(row_id: int, req: LookupRowUpdate, db: Session = Depends(get_db), _: User = Depends(require_coding_admin)):
    row = db.query(CodingLookupRow).filter(CodingLookupRow.id == row_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="映射行不存在")
    row.code_value = req.code_value
    row.display_value = req.display_value
    row.is_default = req.is_default
    db.commit()
    db.refresh(row)
    return row


@lookup_router.delete("/rows/{row_id}")
def delete_row(row_id: int, db: Session = Depends(get_db), _: User = Depends(require_coding_admin)):
    row = db.query(CodingLookupRow).filter(CodingLookupRow.id == row_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="映射行不存在")
    db.delete(row)
    db.commit()
    return {"ok": True}


# ─── Items ──────────────────────────────────────────────────────────

item_router = APIRouter(prefix="/items", tags=["物料"])


@item_router.get("", response_model=list[ItemResponse])
def list_items(
    status: Optional[str] = Query(None),
    category_id: Optional[int] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Item)
    if status:
        q = q.filter(Item.status == status)
    if category_id:
        q = q.filter(Item.category_id == category_id)
    items = q.order_by(Item.created_at.desc()).all()
    return [_item_to_response(it, db, user) for it in items]


@item_router.get("/search", response_model=ItemSearchResult)
def search_items(
    q: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    category_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    base = db.query(Item)
    if q:
        like = f"%{q}%"
        base = base.filter(
            Item.internal_code.ilike(like) |
            Item.item_code.ilike(like) |
            Item.description.ilike(like) |
            Item.description_en.ilike(like)
        )
    if status:
        base = base.filter(Item.status == status)
    if category_id:
        base = base.filter(Item.category_id == category_id)

    total = base.count()
    items = base.order_by(Item.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
    return ItemSearchResult(
        items=[_item_to_response(it, db, user) for it in items],
        total=total, page=page, per_page=per_page,
    )


@item_router.get("/{item_id}", response_model=ItemResponse)
def get_item(item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="物料不存在")
    return _item_to_response(item, db, user)


@item_router.post("/preview-code")
def preview_item_code_endpoint(req: ItemPreviewRequest, db: Session = Depends(get_db)):
    """预览编码和描述（不保存，不占用流水号）"""
    attrs = req.coding_attributes if getattr(req, "coding_attributes", None) is not None else req.attributes
    try:
        code = preview_item_code(req.category_id, attrs, db)
        desc = preview_description(req.category_id, attrs, db, lang="zh")
        desc_en = preview_description(req.category_id, attrs, db, lang="en")
        return {"item_code": code, "description": desc, "description_en": desc_en}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@item_router.post("", response_model=ItemResponse)
def create_item(
    req: ItemCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = _create_item_record(req, user, db)
    db.commit()
    db.refresh(item)
    return _item_to_response(item, db, user)


@item_router.post("/batch", response_model=BatchCreateResult)
def create_items_batch(
    req: ItemBatchCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    created_ids = []
    errors = []
    for idx, item_req in enumerate(req.items, start=1):
        try:
            item = _create_item_record(item_req, user, db)
            db.commit()
            created_ids.append(item.id)
        except HTTPException as e:
            db.rollback()
            errors.append(f"第 {idx} 条错误: {e.detail}")
        except Exception as e:
            db.rollback()
            errors.append(f"第 {idx} 条错误: {str(e)}")
    return BatchCreateResult(
        total=len(req.items),
        created=len(created_ids),
        item_ids=created_ids,
        errors=errors,
    )


@item_router.put("/{item_id}/attributes", response_model=ItemResponse)
def update_attributes(
    item_id: int,
    attributes: dict[str, str],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="物料不存在")

    role_ids = get_user_role_ids(user, db)
    editable = get_editable_attrs_for_user(item, user, db)
    if not editable:
        raise HTTPException(status_code=403, detail="当前角色在此状态无可编辑字段")

    locked = set(get_locked_attrs(item.id, db))
    current = dict(item.attributes or {})
    changed = False
    for k, v in attributes.items():
        if k not in editable or k in locked:
            continue
        current[k] = v
        changed = True
        _record_history(db, item.id, "attribute_updated", user.id,
                        field_key=k, field_value=v)
    if changed:
        item.attributes = current  # force SQLAlchemy to detect change

    db.commit()
    db.refresh(item)
    return _item_to_response(item, db, user)


@item_router.post("/{item_id}/regenerate-description", response_model=ItemResponse)
def regenerate_item_description(
    item_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="物料不存在")
    try:
        desc = generate_description(item.category_id, item.attributes or {}, db, lang="zh")
        desc_en = generate_description(item.category_id, item.attributes or {}, db, lang="en")
        item.description = desc
        item.description_en = desc_en
        _record_history(db, item.id, "description_regenerated", user.id,
                        field_value=f"zh:{desc} | en:{desc_en}")
        db.commit()
        db.refresh(item)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _item_to_response(item, db, user)


@item_router.post("/{item_id}/transition", response_model=ItemResponse)
def transition(
    item_id: int,
    action: TransitionAction,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="物料不存在")

    role_ids = get_user_role_ids(user, db)

    # 查找当前角色可用的流转路径
    wt = db.query(WorkflowTransition).filter(
        WorkflowTransition.from_status == item.status,
        WorkflowTransition.role_id.in_(role_ids),
        ((WorkflowTransition.category_id == item.category_id) | (WorkflowTransition.category_id.is_(None))),
    ).first()

    if not wt:
        raise HTTPException(status_code=403, detail="当前角色无权执行状态流转")

    missing = [
        k for k in get_required_attrs_for_legacy_status(item.category_id, role_ids, db)
        if not (item.attributes or {}).get(k)
    ]
    if missing:
        raise HTTPException(status_code=400, detail=f"必填字段未填写: {', '.join(missing)}")

    from_status = item.status
    item.status = wt.to_status
    _record_history(db, item.id, "transitioned", user.id,
                    from_status=from_status, to_status=wt.to_status,
                    comment=action.comment)

    # 查找下一责任人并发送通知
    next_role = _get_next_role_for_status(wt.to_status, item.category_id, db)
    if next_role:
        _send_notification(db, item, next_role, action.comment)

    db.commit()
    db.refresh(item)
    return _item_to_response(item, db, user)


# ─── Workflow Transitions ───────────────────────────────────────────

wf_router = APIRouter(prefix="/workflow", tags=["工作流"])
task_router = APIRouter(prefix="/tasks", tags=["任务"])


@wf_router.get("/transitions", response_model=list[TransitionResponse])
def list_transitions(category_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    q = db.query(WorkflowTransition)
    if category_id:
        q = q.filter(
            (WorkflowTransition.category_id == category_id) | (WorkflowTransition.category_id.is_(None))
        )
    rows = q.all()
    return [
        TransitionResponse(
            id=r.id, from_status=r.from_status, to_status=r.to_status,
            role_name=r.role.label if r.role else None,
        )
        for r in rows
    ]


@wf_router.post("/transitions", response_model=TransitionResponse)
def create_transition(req: TransitionCreate, db: Session = Depends(get_db), _: User = Depends(require_workflow_admin)):
    wt = WorkflowTransition(**req.model_dump())
    db.add(wt)
    db.commit()
    db.refresh(wt)
    return TransitionResponse(
        id=wt.id, from_status=wt.from_status, to_status=wt.to_status,
        role_name=wt.role.label if wt.role else None,
    )


@wf_router.delete("/transitions/{transition_id}")
def delete_transition(transition_id: int, db: Session = Depends(get_db), _: User = Depends(require_workflow_admin)):
    wt = db.query(WorkflowTransition).filter(WorkflowTransition.id == transition_id).first()
    if not wt:
        raise HTTPException(status_code=404, detail="流转规则不存在")
    db.delete(wt)
    db.commit()
    return {"ok": True}


@wf_router.get("/templates", response_model=list[WorkflowTemplateResponse])
def list_workflow_templates(db: Session = Depends(get_db)):
    return [_template_to_response(t) for t in db.query(WorkflowTemplate).order_by(WorkflowTemplate.id.desc()).all()]


@wf_router.post("/templates", response_model=WorkflowTemplateResponse)
def create_workflow_template(
    req: WorkflowTemplateCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_workflow_admin),
):
    template = WorkflowTemplate(name=req.name, description=req.description, created_by=user.id)
    db.add(template)
    db.commit()
    db.refresh(template)
    return _template_to_response(template)


@wf_router.get("/templates/{template_id}", response_model=WorkflowTemplateResponse)
def get_workflow_template(template_id: int, db: Session = Depends(get_db)):
    template = db.query(WorkflowTemplate).filter(WorkflowTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="流程模板不存在")
    return _template_to_response(template)


@wf_router.put("/templates/{template_id}", response_model=WorkflowTemplateResponse)
def update_workflow_template(
    template_id: int,
    req: WorkflowTemplateUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    template = db.query(WorkflowTemplate).filter(WorkflowTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="流程模板不存在")
    if template.status == "published":
        raise HTTPException(status_code=400, detail="已发布流程不能直接修改")
    if req.name is not None:
        template.name = req.name
    if req.description is not None:
        template.description = req.description
    db.commit()
    db.refresh(template)
    return _template_to_response(template)


@wf_router.post("/templates/{template_id}/clone", response_model=WorkflowTemplateResponse)
def clone_workflow_template(
    template_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_workflow_admin),
):
    source = db.query(WorkflowTemplate).filter(WorkflowTemplate.id == template_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="流程模板不存在")
    clone = WorkflowTemplate(
        name=f"{source.name} 副本",
        description=source.description,
        version=(source.version or 1) + 1,
        status="draft",
        created_by=user.id,
    )
    db.add(clone)
    db.flush()
    node_map = {}
    for node in source.nodes:
        new_node = WorkflowNode(
            template_id=clone.id,
            node_key=node.node_key,
            name=node.name,
            node_type=node.node_type,
            completion_policy=node.completion_policy,
            position_x=node.position_x,
            position_y=node.position_y,
            config=node.config or {},
        )
        db.add(new_node)
        db.flush()
        node_map[node.id] = new_node.id
        for nr in node.roles:
            db.add(WorkflowNodeRole(node_id=new_node.id, role_id=nr.role_id))
        for fp in node.field_permissions:
            db.add(WorkflowNodeFieldPermission(
                node_id=new_node.id,
                attr_key=fp.attr_key,
                visible=fp.visible,
                editable=fp.editable,
                required=fp.required,
                lock_on_complete=fp.lock_on_complete,
            ))
    for edge in source.edges:
        db.add(WorkflowEdge(
            template_id=clone.id,
            from_node_id=node_map[edge.from_node_id],
            to_node_id=node_map[edge.to_node_id],
            edge_type=edge.edge_type,
            condition=edge.condition or {},
        ))
    db.commit()
    db.refresh(clone)
    return _template_to_response(clone)


@wf_router.get("/templates/{template_id}/compare/{other_template_id}")
def compare_workflow_templates(
    template_id: int,
    other_template_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    left = db.query(WorkflowTemplate).filter(WorkflowTemplate.id == template_id).first()
    right = db.query(WorkflowTemplate).filter(WorkflowTemplate.id == other_template_id).first()
    if not left or not right:
        raise HTTPException(status_code=404, detail="流程模板不存在")

    def node_sig(node: WorkflowNode) -> dict:
        return {
            "name": node.name,
            "node_type": node.node_type,
            "completion_policy": node.completion_policy,
            "roles": sorted(nr.role_id for nr in node.roles),
            "fields": sorted(
                (fp.attr_key, fp.visible, fp.editable, fp.required, fp.lock_on_complete)
                for fp in node.field_permissions
            ),
        }

    left_nodes = {n.node_key: node_sig(n) for n in left.nodes}
    right_nodes = {n.node_key: node_sig(n) for n in right.nodes}

    def edge_sig(template: WorkflowTemplate) -> set[tuple[str, str, str]]:
        return {
            (e.from_node.node_key, e.to_node.node_key, e.edge_type)
            for e in template.edges
        }

    left_edges = edge_sig(left)
    right_edges = edge_sig(right)
    common_nodes = set(left_nodes) & set(right_nodes)
    return {
        "left_template_id": left.id,
        "right_template_id": right.id,
        "nodes_added": sorted(set(right_nodes) - set(left_nodes)),
        "nodes_removed": sorted(set(left_nodes) - set(right_nodes)),
        "nodes_changed": sorted(k for k in common_nodes if left_nodes[k] != right_nodes[k]),
        "edges_added": sorted([list(e) for e in right_edges - left_edges]),
        "edges_removed": sorted([list(e) for e in left_edges - right_edges]),
    }


@wf_router.post("/templates/{template_id}/publish", response_model=WorkflowTemplateResponse)
def publish_workflow_template(
    template_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    template = db.query(WorkflowTemplate).filter(WorkflowTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="流程模板不存在")
    if not any(n.node_type == "start" for n in template.nodes):
        raise HTTPException(status_code=400, detail="流程必须包含开始节点")
    if not any(n.node_type == "end" for n in template.nodes):
        raise HTTPException(status_code=400, detail="流程必须包含结束节点")
    template.status = "published"
    import datetime
    template.published_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(template)
    return _template_to_response(template)


@wf_router.post("/templates/{template_id}/nodes", response_model=WorkflowNodeResponse)
def create_workflow_node(
    template_id: int,
    req: WorkflowNodeCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    template = db.query(WorkflowTemplate).filter(WorkflowTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="流程模板不存在")
    if template.status == "published":
        raise HTTPException(status_code=400, detail="已发布流程不能直接修改")
    node = WorkflowNode(
        template_id=template_id,
        node_key=req.node_key,
        name=req.name,
        node_type=req.node_type,
        completion_policy=req.completion_policy,
        position_x=req.position_x,
        position_y=req.position_y,
        config=req.config,
    )
    db.add(node)
    db.flush()
    for role_id in req.role_ids:
        db.add(WorkflowNodeRole(node_id=node.id, role_id=role_id))
    for fp in req.field_permissions:
        db.add(WorkflowNodeFieldPermission(node_id=node.id, **fp.model_dump()))
    db.commit()
    db.refresh(node)
    return _node_to_response(node)


@wf_router.delete("/nodes/{node_id}")
def delete_workflow_node(
    node_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    node = db.query(WorkflowNode).filter(WorkflowNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="流程节点不存在")
    if node.template.status == "published":
        raise HTTPException(status_code=400, detail="已发布流程不能直接修改")
    db.delete(node)
    db.commit()
    return {"ok": True}


@wf_router.put("/nodes/{node_id}", response_model=WorkflowNodeResponse)
def update_workflow_node(
    node_id: int,
    req: WorkflowNodeUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    node = db.query(WorkflowNode).filter(WorkflowNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="流程节点不存在")
    if node.template.status == "published":
        raise HTTPException(status_code=400, detail="已发布流程不能直接修改")
    data = req.model_dump(exclude_unset=True)
    role_ids = data.pop("role_ids", None)
    field_permissions = data.pop("field_permissions", None)
    for key, value in data.items():
        setattr(node, key, value)
    if role_ids is not None:
        db.query(WorkflowNodeRole).filter(WorkflowNodeRole.node_id == node.id).delete()
        for role_id in role_ids:
            db.add(WorkflowNodeRole(node_id=node.id, role_id=role_id))
    if field_permissions is not None:
        db.query(WorkflowNodeFieldPermission).filter(WorkflowNodeFieldPermission.node_id == node.id).delete()
        for fp in field_permissions:
            db.add(WorkflowNodeFieldPermission(node_id=node.id, **fp))
    db.commit()
    db.refresh(node)
    return _node_to_response(node)


@wf_router.post("/templates/{template_id}/edges", response_model=WorkflowEdgeResponse)
def create_workflow_edge(
    template_id: int,
    req: WorkflowEdgeCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    template = db.query(WorkflowTemplate).filter(WorkflowTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="流程模板不存在")
    if template.status == "published":
        raise HTTPException(status_code=400, detail="已发布流程不能直接修改")
    edge = WorkflowEdge(template_id=template_id, **req.model_dump())
    db.add(edge)
    db.commit()
    db.refresh(edge)
    return edge


@wf_router.put("/edges/{edge_id}", response_model=WorkflowEdgeResponse)
def update_workflow_edge(
    edge_id: int,
    req: WorkflowEdgeUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    edge = db.query(WorkflowEdge).filter(WorkflowEdge.id == edge_id).first()
    if not edge:
        raise HTTPException(status_code=404, detail="流程连线不存在")
    if edge.template.status == "published":
        raise HTTPException(status_code=400, detail="已发布流程不能直接修改")
    data = req.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(edge, key, value)
    db.commit()
    db.refresh(edge)
    return edge


@wf_router.delete("/edges/{edge_id}")
def delete_workflow_edge(
    edge_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    edge = db.query(WorkflowEdge).filter(WorkflowEdge.id == edge_id).first()
    if not edge:
        raise HTTPException(status_code=404, detail="流程连线不存在")
    if edge.template.status == "published":
        raise HTTPException(status_code=400, detail="已发布流程不能直接修改")
    db.delete(edge)
    db.commit()
    return {"ok": True}


@wf_router.post("/categories/{category_id}/bind", response_model=CategoryWorkflowBindingResponse)
def bind_category_workflow(
    category_id: int,
    req: CategoryWorkflowBindingCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    if category_id != req.category_id:
        raise HTTPException(status_code=400, detail="路径物料大类与请求体不一致")
    template = db.query(WorkflowTemplate).filter(
        WorkflowTemplate.id == req.workflow_template_id,
        WorkflowTemplate.status == "published",
    ).first()
    if not template:
        raise HTTPException(status_code=400, detail="只能绑定已发布流程模板")
    db.query(CategoryWorkflowBinding).filter(
        CategoryWorkflowBinding.category_id == category_id,
        CategoryWorkflowBinding.active == True,
    ).update({"active": False}, synchronize_session=False)
    binding = CategoryWorkflowBinding(
        category_id=category_id,
        workflow_template_id=req.workflow_template_id,
        active=True,
    )
    db.add(binding)
    db.commit()
    db.refresh(binding)
    return binding


@wf_router.get("/items/{item_id}", response_model=WorkflowInstanceResponse)
def get_item_workflow(item_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    instance = db.query(ItemWorkflowInstance).filter(
        ItemWorkflowInstance.item_id == item_id,
    ).order_by(ItemWorkflowInstance.id.desc()).first()
    if not instance:
        raise HTTPException(status_code=404, detail="物料尚未启动流程")
    return WorkflowInstanceResponse(
        id=instance.id,
        item_id=instance.item_id,
        template_id=instance.template_id,
        template_version=instance.template_version,
        status=instance.status,
        tasks=[_task_to_response(t) for t in instance.tasks],
    )


@item_router.get("/{item_id}/workflow", response_model=WorkflowInstanceResponse)
def get_item_workflow_alias(item_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return get_item_workflow(item_id, db, _)


@item_router.post("/{item_id}/workflow/start", response_model=WorkflowInstanceResponse)
def start_item_workflow(
    item_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_workflow_admin),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="物料不存在")
    existing = db.query(ItemWorkflowInstance).filter(
        ItemWorkflowInstance.item_id == item_id,
        ItemWorkflowInstance.status.in_(["in_progress", "returned"]),
    ).order_by(ItemWorkflowInstance.id.desc()).first()
    if existing:
        return WorkflowInstanceResponse(
            id=existing.id,
            item_id=existing.item_id,
            template_id=existing.template_id,
            template_version=existing.template_version,
            status=existing.status,
            tasks=[_task_to_response(t) for t in existing.tasks],
        )
    instance = start_workflow_for_item(item, db)
    if not instance:
        raise HTTPException(status_code=400, detail="物料大类未绑定已发布流程")
    db.commit()
    db.refresh(instance)
    return WorkflowInstanceResponse(
        id=instance.id,
        item_id=instance.item_id,
        template_id=instance.template_id,
        template_version=instance.template_version,
        status=instance.status,
        tasks=[_task_to_response(t) for t in instance.tasks],
    )


@wf_router.get("/tasks/my", response_model=list[TaskResponse])
def my_tasks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_task_to_response(t) for t in get_user_active_tasks(user, db)]


@wf_router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_workflow_task(
    task_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_ids = get_user_role_ids(user, db)
    task = db.query(ItemWorkflowTask).filter(ItemWorkflowTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.role_id not in role_ids:
        raise HTTPException(status_code=403, detail="当前角色无权查看该任务")
    return _task_to_response(task)


@wf_router.put("/tasks/{task_id}/attributes", response_model=TaskResponse)
def update_task_attrs(
    task_id: int,
    req: TaskAttributeUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = update_task_attributes(task_id, req.attributes, user, db)
    db.commit()
    db.refresh(task)
    return _task_to_response(task)


@wf_router.post("/tasks/{task_id}/complete", response_model=TaskResponse)
def complete_workflow_task(
    task_id: int,
    action: CompleteTaskAction,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = complete_task(task_id, user, db, action.comment)
    db.commit()
    db.refresh(task)
    return _task_to_response(task)


@wf_router.get("/tasks/{task_id}/return-targets", response_model=list[TaskResponse])
def task_return_targets(
    task_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return [_task_to_response(t) for t in get_return_targets(task_id, user, db)]


@wf_router.post("/tasks/{task_id}/return", response_model=TaskResponse)
def return_workflow_task(
    task_id: int,
    action: ReturnTaskAction,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = return_task(task_id, action.target_task_id, user, db, action.reason)
    db.commit()
    db.refresh(task)
    return _task_to_response(task)


@task_router.get("/my", response_model=list[TaskResponse])
def my_tasks_alias(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return my_tasks(user, db)


@task_router.get("/{task_id}", response_model=TaskResponse)
def get_task_alias(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_workflow_task(task_id, user, db)


@task_router.put("/{task_id}/attributes", response_model=TaskResponse)
def update_task_attrs_alias(
    task_id: int,
    req: TaskAttributeUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_task_attrs(task_id, req, user, db)


@task_router.post("/{task_id}/complete", response_model=TaskResponse)
def complete_task_alias(
    task_id: int,
    action: CompleteTaskAction,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return complete_workflow_task(task_id, action, user, db)


@task_router.get("/{task_id}/return-targets", response_model=list[TaskResponse])
def task_return_targets_alias(
    task_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return task_return_targets(task_id, user, db)


@task_router.post("/{task_id}/return", response_model=TaskResponse)
def return_task_alias(
    task_id: int,
    action: ReturnTaskAction,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return return_workflow_task(task_id, action, user, db)


@wf_router.get("/available-actions", response_model=list[TransitionResponse])
def get_available_actions(
    item_id: int = Query(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """返回当前用户在当前物料上可以执行的操作"""
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="物料不存在")
    role_ids = get_user_role_ids(user, db)
    wts = db.query(WorkflowTransition).filter(
        WorkflowTransition.from_status == item.status,
        WorkflowTransition.role_id.in_(role_ids),
        ((WorkflowTransition.category_id == item.category_id) | (WorkflowTransition.category_id.is_(None))),
    ).all()
    return [
        TransitionResponse(
            id=r.id, from_status=r.from_status, to_status=r.to_status,
            role_name=r.role.label if r.role else None,
        )
        for r in wts
    ]


# ─── Field Permissions ──────────────────────────────────────────────

fp_router = APIRouter(prefix="/field-permissions", tags=["字段权限"])


@fp_router.get("", response_model=list[FieldPermissionResponse])
def list_field_permissions(category_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    q = db.query(FieldPermission)
    if category_id:
        q = q.filter(
            (FieldPermission.category_id == category_id) | (FieldPermission.category_id.is_(None))
        )
    rows = q.all()
    return [
        FieldPermissionResponse(
            id=r.id, attr_key=r.attr_key, role_id=r.role_id,
            role_name=r.role.label if r.role else None,
            required=r.required, category_id=r.category_id,
        )
        for r in rows
    ]


@fp_router.post("", response_model=FieldPermissionResponse)
def create_field_permission(req: FieldPermissionCreate, db: Session = Depends(get_db), _: User = Depends(require_workflow_admin)):
    exists = db.query(FieldPermission).filter(
        FieldPermission.attr_key == req.attr_key,
        FieldPermission.role_id == req.role_id,
        FieldPermission.category_id == req.category_id,
    ).first()
    if exists:
        raise HTTPException(status_code=400, detail="该权限条目已存在")
    fp = FieldPermission(**req.model_dump())
    db.add(fp)
    db.commit()
    db.refresh(fp)
    return FieldPermissionResponse(
        id=fp.id, attr_key=fp.attr_key, role_id=fp.role_id,
        role_name=fp.role.label if fp.role else None,
        required=fp.required, category_id=fp.category_id,
    )


@fp_router.delete("/{fp_id}")
def delete_field_permission(fp_id: int, db: Session = Depends(get_db), _: User = Depends(require_workflow_admin)):
    fp = db.query(FieldPermission).filter(FieldPermission.id == fp_id).first()
    if not fp:
        raise HTTPException(status_code=404, detail="权限条目不存在")
    db.delete(fp)
    db.commit()
    return {"ok": True}


# ─── Assign role to user ────────────────────────────────────────────

@router.post("/admin/assign-role")
def assign_role(user_id: int, role_id: int, db: Session = Depends(get_db), _: User = Depends(require_user_admin)):
    exists = db.query(UserRoleAssignment).filter(
        UserRoleAssignment.user_id == user_id,
        UserRoleAssignment.role_id == role_id,
    ).first()
    if exists:
        return {"ok": True}
    db.add(UserRoleAssignment(user_id=user_id, role_id=role_id))
    db.commit()
    return {"ok": True}


@router.get("/admin/user-roles/{user_id}", response_model=list[RoleResponse])
def get_user_roles_endpoint(user_id: int, db: Session = Depends(get_db), _: User = Depends(require_user_admin)):
    rows = (
        db.query(Role)
        .join(UserRoleAssignment, UserRoleAssignment.role_id == Role.id)
        .filter(UserRoleAssignment.user_id == user_id)
        .all()
    )
    return rows


# ─── Status enumeration ─────────────────────────────────────────────

@router.get("/statuses", tags=["系统"])
def list_statuses():
    """返回所有可用的工作流状态"""
    return [
        {"value": "draft", "label": "草稿"},
        {"value": "engineering_done", "label": "工程部完成"},
        {"value": "qc_done", "label": "质检部完成"},
        {"value": "warehouse_done", "label": "仓储部完成"},
        {"value": "purchase_done", "label": "采购部完成"},
        {"value": "finance_done", "label": "财务部完成"},
        {"value": "strategic_purchase_done", "label": "战略采购部完成"},
        {"value": "execution_purchase_done", "label": "执行采购部完成"},
        {"value": "logistics_done", "label": "物流部完成"},
        {"value": "pmc_done", "label": "PMC部完成"},
        {"value": "project_done", "label": "项目部完成"},
        {"value": "approved", "label": "已批准"},
        {"value": "rejected", "label": "已驳回"},
    ]


# ─── Property Defs ─────────────────────────────────────────────────

prop_router = APIRouter(prefix="/property-defs", tags=["属性定义"])

@prop_router.get("", response_model=list[PropertyDefResponse])
def list_property_defs(
    exclude_coding: bool = Query(False),
    db: Session = Depends(get_db),
):
    q = db.query(PropertyDef)
    if exclude_coding:
        coding_keys = _get_coding_attr_keys(db)
        if coding_keys:
            q = q.filter(PropertyDef.column_name.notin_(coding_keys))
    defs = q.order_by(PropertyDef.sort_order).all()
    return [PropertyDefResponse(
        id=d.id, column_name=d.column_name, display_name=d.display_name,
        role_id=d.role_id, role_name=d.role.label if d.role else None,
        sort_order=d.sort_order, data_type=d.data_type,
    ) for d in defs]


@prop_router.get("/{prop_id}", response_model=PropertyDefResponse)
def get_property_def(prop_id: int, db: Session = Depends(get_db)):
    d = db.query(PropertyDef).filter(PropertyDef.id == prop_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="属性定义不存在")
    return PropertyDefResponse(
        id=d.id, column_name=d.column_name, display_name=d.display_name,
        role_id=d.role_id, role_name=d.role.label if d.role else None,
        sort_order=d.sort_order, data_type=d.data_type,
    )


@prop_router.put("/{prop_id}", response_model=PropertyDefResponse)
def update_property_def(prop_id: int, req: PropertyDefUpdate, db: Session = Depends(get_db), _: User = Depends(require_workflow_admin)):
    d = db.query(PropertyDef).filter(PropertyDef.id == prop_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="属性定义不存在")
    if req.display_name is not None:
        d.display_name = req.display_name
    if req.role_id is not None:
        d.role_id = req.role_id
    if req.sort_order is not None:
        d.sort_order = req.sort_order
    if req.data_type is not None:
        d.data_type = req.data_type
    db.commit()
    db.refresh(d)
    return PropertyDefResponse(
        id=d.id, column_name=d.column_name, display_name=d.display_name,
        role_id=d.role_id, role_name=d.role.label if d.role else None,
        sort_order=d.sort_order, data_type=d.data_type,
    )

# ─── Import CSV ─────────────────────────────────────────────────────

def _sanitize_col(name: str) -> str:
    s = re.sub(r'[^a-zA-Z0-9_]', '_', name.strip())
    if s and s[0].isdigit():
        s = '_' + s
    return s or '_col'

@item_router.post("/import/csv", response_model=ImportResult)
def import_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="仅支持 CSV 文件")

    content = file.file.read().decode('utf-8-sig')
    reader = csv.reader(io.StringIO(content))
    headers = next(reader, [])
    sanitized = [_sanitize_col(h) for h in headers]
    _ = next(reader, [])  # skip department row

    imp_cat = db.query(ItemCategory).filter(ItemCategory.code == "IMP").first()
    if not imp_cat:
        imp_cat = ItemCategory(code="IMP", name="导入数据")
        db.add(imp_cat)
        db.flush()

    created = 0
    errors = []
    for row_idx, row in enumerate(reader, start=3):
        if not any(cell.strip() for cell in row):
            continue
        try:
            attrs = {}
            desc = ""
            desc_en = ""
            for i, cell in enumerate(row):
                if i >= len(sanitized):
                    break
                val = cell.strip()
                key = sanitized[i]
                hdr = headers[i] if i < len(headers) else key

                if hdr == "Item notes":
                    desc = val
                elif hdr in ("Description1_English", "Description_English"):
                    desc_en = val
                elif hdr in ("2nd Item Number", "3rd Item Number", "Short Item No"):
                    attrs[key] = val
                elif val:
                    attrs[key] = val

            seq_val = db.execute(text("SELECT nextval('item_internal_seq')")).scalar()
            internal_code = f"MC-{seq_val:010d}"

            item = Item(
                item_code=internal_code,
                internal_code=internal_code,
                category_id=imp_cat.id,
                description=desc,
                description_en=desc_en,
                status="draft",
                created_by=user.id,
                attributes=attrs,
            )
            db.add(item)
            created += 1
        except Exception as e:
            errors.append(f"第 {row_idx} 行错误: {str(e)}")

    db.commit()
    return ImportResult(total=created, created=created, errors=errors)
