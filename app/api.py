from typing import Optional
import csv, io, re
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.database import get_db
from app.models import (
    User, UserRoleAssignment, Role,
    ItemCategory, CodingRule, CodingRuleSegment,
    CodingLookupTable, CodingLookupRow,
    Item, FieldPermission,
    WorkflowTransition, ItemHistory,
    PropertyDef,
)
from app.schemas import (
    UserCreate, UserResponse, RoleResponse,
    ItemCategoryCreate, ItemCategoryResponse,
    CodingRuleCreate, CodingRuleResponse, SegmentResponse,
    LookupTableCreate, LookupTableUpdate, LookupTableResponse,
    LookupRowCreate, LookupRowUpdate, LookupRowResponse,
    ItemCreate, ItemResponse, ItemPreviewRequest,
    ItemHistoryResponse,
    TransitionCreate, TransitionResponse, TransitionAction,
    FieldPermissionCreate, FieldPermissionResponse,
    PropertyDefCreate, PropertyDefUpdate, PropertyDefResponse,
    ItemSearchResult, ImportResult,
)
from app.auth import hash_password, get_current_user, get_user_roles, get_user_role_ids
from app.coding_engine import generate_item_code, preview_item_code, generate_description, preview_description
from app.email_service import notify_task_assignment

router = APIRouter()


# ─── Helper ──────────────────────────────────────────────────────────

def _item_to_response(item: Item, db: Session, user: Optional[User] = None) -> ItemResponse:
    role_ids = get_user_role_ids(user, db) if user else []
    editable_attrs = _get_editable_attrs(item.category_id, role_ids, item.status, db)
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
        editable_attrs=editable_attrs,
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
def create_user(req: UserCreate, db: Session = Depends(get_db)):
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
def create_category(req: ItemCategoryCreate, db: Session = Depends(get_db)):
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
def update_rule(rule_id: int, req: CodingRuleCreate, db: Session = Depends(get_db)):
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
def create_rule(req: CodingRuleCreate, db: Session = Depends(get_db)):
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
def delete_rule(rule_id: int, db: Session = Depends(get_db)):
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
def create_lookup(req: LookupTableCreate, db: Session = Depends(get_db)):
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
def update_lookup(table_id: int, req: LookupTableUpdate, db: Session = Depends(get_db)):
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
def delete_lookup(table_id: int, db: Session = Depends(get_db)):
    tbl = db.query(CodingLookupTable).filter(CodingLookupTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="映射表不存在")
    db.delete(tbl)
    db.commit()
    return {"ok": True}


@lookup_router.post("/{table_id}/rows", response_model=LookupRowResponse)
def add_row(table_id: int, req: LookupRowCreate, db: Session = Depends(get_db)):
    tbl = db.query(CodingLookupTable).filter(CodingLookupTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="映射表不存在")
    row = CodingLookupRow(table_id=table_id, **req.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@lookup_router.put("/rows/{row_id}", response_model=LookupRowResponse)
def update_row(row_id: int, req: LookupRowUpdate, db: Session = Depends(get_db)):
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
def delete_row(row_id: int, db: Session = Depends(get_db)):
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
    try:
        code = preview_item_code(req.category_id, req.attributes, db)
        desc = preview_description(req.category_id, req.attributes, db, lang="zh")
        desc_en = preview_description(req.category_id, req.attributes, db, lang="en")
        return {"item_code": code, "description": desc, "description_en": desc_en}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@item_router.post("", response_model=ItemResponse)
def create_item(
    req: ItemCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 生成编码
    try:
        item_code = generate_item_code(req.category_id, req.attributes, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # 自动生成描述
    try:
        auto_desc = generate_description(req.category_id, req.attributes, db, lang="zh")
    except ValueError:
        auto_desc = req.description or ""
    try:
        auto_desc_en = generate_description(req.category_id, req.attributes, db, lang="en")
    except ValueError:
        auto_desc_en = req.description_en or ""

    # 过滤无权限属性
    role_ids = get_user_role_ids(user, db)
    editable = _get_editable_attrs(req.category_id, role_ids, "draft", db)
    filtered_attrs = {}
    for k, v in req.attributes.items():
        if not editable or k in editable:
            filtered_attrs[k] = v

    item = Item(
        item_code=item_code,
        category_id=req.category_id,
        description=auto_desc,
        description_en=auto_desc_en,
        status="draft",
        created_by=user.id,
        attributes=filtered_attrs,
    )
    db.add(item)
    db.flush()

    _record_history(db, item.id, "created", user.id, to_status="draft")
    db.commit()
    db.refresh(item)
    return _item_to_response(item, db, user)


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
    editable = _get_editable_attrs(item.category_id, role_ids, item.status, db)
    if not editable:
        raise HTTPException(status_code=403, detail="当前角色在此状态无可编辑字段")

    current = dict(item.attributes or {})
    changed = False
    for k, v in attributes.items():
        if k not in editable:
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
def create_transition(req: TransitionCreate, db: Session = Depends(get_db)):
    wt = WorkflowTransition(**req.model_dump())
    db.add(wt)
    db.commit()
    db.refresh(wt)
    return TransitionResponse(
        id=wt.id, from_status=wt.from_status, to_status=wt.to_status,
        role_name=wt.role.label if wt.role else None,
    )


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
def create_field_permission(req: FieldPermissionCreate, db: Session = Depends(get_db)):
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
def delete_field_permission(fp_id: int, db: Session = Depends(get_db)):
    fp = db.query(FieldPermission).filter(FieldPermission.id == fp_id).first()
    if not fp:
        raise HTTPException(status_code=404, detail="权限条目不存在")
    db.delete(fp)
    db.commit()
    return {"ok": True}


# ─── Assign role to user ────────────────────────────────────────────

@router.post("/admin/assign-role")
def assign_role(user_id: int, role_id: int, db: Session = Depends(get_db)):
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
def get_user_roles_endpoint(user_id: int, db: Session = Depends(get_db)):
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
def list_property_defs(db: Session = Depends(get_db)):
    defs = db.query(PropertyDef).order_by(PropertyDef.sort_order).all()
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
def update_property_def(prop_id: int, req: PropertyDefUpdate, db: Session = Depends(get_db)):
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


@prop_router.put("/{prop_id}", response_model=PropertyDefResponse)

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
