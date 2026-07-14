from __future__ import annotations
import datetime
import re
from typing import Optional, Any
from pydantic import BaseModel, Field, field_validator

# Patterns for input validation
IDENTIFIER_RE = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')
CODE_RE = re.compile(r'^[A-Za-z0-9]+$')
CATEGORY_CODE_RE = re.compile(r'^[A-Z0-9]{1,10}$')


def validate_identifier(v):
    if v is not None and not IDENTIFIER_RE.match(v):
        raise ValueError('只能包含字母、数字、下划线，且以字母或下划线开头')
    return v


def validate_code_value(v):
    if v is not None and not CODE_RE.match(v):
        raise ValueError('只能包含字母和数字')
    return v


# ─── Auth ──────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    username: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    username: str
    display_name: str
    roles: list[str]

class UserCreate(BaseModel):
    username: str
    email: str
    password: str
    display_name: str

class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    display_name: str
    is_active: bool
    roles: list[str] = []

    class Config:
        from_attributes = True


# ─── Role ──────────────────────────────────────────────────────────

class RoleResponse(BaseModel):
    id: int
    name: str
    label: str
    seq: int

    class Config:
        from_attributes = True


# ─── Item Category ─────────────────────────────────────────────────

class ItemCategoryCreate(BaseModel):
    code: str = Field(pattern=r'^[A-Z0-9]{1,10}$')
    name: str
    parent_id: Optional[int] = None

class ItemCategoryResponse(BaseModel):
    id: int
    code: str
    name: str
    parent_id: Optional[int] = None
    children: list[ItemCategoryResponse] = []

    class Config:
        from_attributes = True

    @field_validator("children", mode="before")
    @classmethod
    def ensure_list(cls, v):
        return v or []


# ─── Coding Rule ───────────────────────────────────────────────────

class SegmentCreate(BaseModel):
    seq: int
    segment_type: str = Field(pattern=r'^(fixed|field|lookup|autonum)$')
    label: Optional[str] = None
    fixed_value: Optional[str] = Field(default=None, pattern=r'^[A-Za-z0-9]+$')
    source_field: Optional[str] = Field(default=None, pattern=r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    max_length: Optional[int] = 0
    pad_char: Optional[str] = "0"
    pad_position: Optional[str] = "Left"
    lookup_table: Optional[str] = Field(default=None, pattern=r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    auto_scope: Optional[str] = "category"
    desc_seq: Optional[int] = None
    desc_prefix: Optional[str] = ""
    desc_suffix: Optional[str] = ""

class SegmentResponse(SegmentCreate):
    id: int
    rule_id: int
    next_number: Optional[int] = None

    class Config:
        from_attributes = True

class CodingRuleCreate(BaseModel):
    category_id: int
    rule_name: str
    desc_separator: Optional[str] = ""
    segments: list[SegmentCreate]

class CodingRuleResponse(BaseModel):
    id: int
    category_id: int
    rule_name: str
    active: bool
    desc_separator: str = ""
    segments: list[SegmentResponse] = []

    class Config:
        from_attributes = True


# ─── Lookup Table ──────────────────────────────────────────────────

class LookupRowCreate(BaseModel):
    code_value: str = Field(pattern=r'^[A-Za-z0-9]+$')
    display_value: str
    description_value: Optional[str] = None
    description_value_en: Optional[str] = None
    is_default: bool = False

class LookupRowUpdate(BaseModel):
    code_value: str = Field(pattern=r'^[A-Za-z0-9]+$')
    display_value: str
    description_value: Optional[str] = None
    description_value_en: Optional[str] = None
    is_default: bool = False

class LookupTableCreate(BaseModel):
    table_name: str = Field(pattern=r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    label: str
    rows: list[LookupRowCreate]

class LookupTableUpdate(BaseModel):
    table_name: Optional[str] = Field(default=None, pattern=r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    label: Optional[str] = None

class LookupRowResponse(BaseModel):
    id: int
    code_value: str
    display_value: str
    description_value: Optional[str] = None
    description_value_en: Optional[str] = None
    is_default: bool

    class Config:
        from_attributes = True

class LookupTableResponse(BaseModel):
    id: int
    table_name: str
    label: str
    rows: list[LookupRowResponse] = []

    class Config:
        from_attributes = True


# ─── Item ──────────────────────────────────────────────────────────

class ItemCreate(BaseModel):
    category_id: int
    description: Optional[str] = None
    description_en: Optional[str] = None
    coding_attributes: Optional[dict[str, str]] = None
    attributes: dict[str, str] = {}


class ItemBatchCreate(BaseModel):
    items: list[ItemCreate]


class ItemUpdate(BaseModel):
    description: Optional[str] = None
    description_en: Optional[str] = None
    attributes: Optional[dict[str, str]] = None

class ItemHistoryResponse(BaseModel):
    id: int
    action: str
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    field_key: Optional[str] = None
    field_value: Optional[str] = None
    operator: Optional[str] = None
    comment: Optional[str] = None
    created_at: Optional[datetime.datetime] = None

    class Config:
        from_attributes = True

class ItemResponse(BaseModel):
    id: int
    item_code: str
    internal_code: Optional[str] = None
    category_id: int
    category_name: Optional[str] = None
    description: Optional[str] = None
    description_en: Optional[str] = None
    status: str
    created_by: int
    creator_name: Optional[str] = None
    created_at: Optional[datetime.datetime] = None
    attributes: dict[str, str] = {}
    code_generation_snapshot: dict[str, Any] = {}
    editable_attrs: list[str] = []
    locked_attrs: list[str] = []
    history: list[ItemHistoryResponse] = []

    class Config:
        from_attributes = True

class ItemPreviewRequest(BaseModel):
    category_id: int
    attributes: dict[str, str] = {}
    coding_attributes: Optional[dict[str, str]] = None


class ItemPreviewResponse(BaseModel):
    item_code: str
    description: str
    description_en: str


# ─── Workflow ──────────────────────────────────────────────────────

class TransitionCreate(BaseModel):
    from_status: str
    to_status: str
    role_id: int

class TransitionResponse(BaseModel):
    id: int
    from_status: str
    to_status: str
    role_name: Optional[str] = None

    class Config:
        from_attributes = True

class TransitionAction(BaseModel):
    comment: Optional[str] = None


class WorkflowNodeFieldPermissionCreate(BaseModel):
    attr_key: str = Field(pattern=r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    visible: bool = True
    editable: bool = True
    required: bool = False
    lock_on_complete: bool = True


class WorkflowNodeFieldPermissionResponse(WorkflowNodeFieldPermissionCreate):
    id: int
    node_id: int

    class Config:
        from_attributes = True


class WorkflowNodeCreate(BaseModel):
    node_key: str = Field(pattern=r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    name: str
    node_type: str = Field(pattern=r'^(start|task|parallel_split|parallel_join|end)$')
    completion_policy: str = Field(default="all", pattern=r'^(all|any|custom)$')
    role_ids: list[int] = []
    field_permissions: list[WorkflowNodeFieldPermissionCreate] = []
    position_x: int = 0
    position_y: int = 0
    config: dict[str, Any] = {}


class WorkflowNodeUpdate(BaseModel):
    node_key: Optional[str] = Field(default=None, pattern=r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    name: Optional[str] = None
    node_type: Optional[str] = Field(default=None, pattern=r'^(start|task|parallel_split|parallel_join|end)$')
    completion_policy: Optional[str] = Field(default=None, pattern=r'^(all|any|custom)$')
    role_ids: Optional[list[int]] = None
    field_permissions: Optional[list[WorkflowNodeFieldPermissionCreate]] = None
    position_x: Optional[int] = None
    position_y: Optional[int] = None
    config: Optional[dict[str, Any]] = None


class WorkflowNodeResponse(BaseModel):
    id: int
    template_id: int
    node_key: str
    name: str
    node_type: str
    completion_policy: str
    role_ids: list[int] = []
    role_names: list[str] = []
    field_permissions: list[WorkflowNodeFieldPermissionResponse] = []
    position_x: int = 0
    position_y: int = 0
    config: dict[str, Any] = {}

    class Config:
        from_attributes = True


class WorkflowEdgeCreate(BaseModel):
    from_node_id: int
    to_node_id: int
    edge_type: str = Field(default="forward", pattern=r'^(forward|return)$')
    condition: dict[str, Any] = {}


class WorkflowEdgeUpdate(BaseModel):
    edge_type: Optional[str] = Field(default=None, pattern=r'^(forward|return)$')
    condition: Optional[dict[str, Any]] = None


class WorkflowEdgeResponse(BaseModel):
    id: int
    template_id: int
    from_node_id: int
    to_node_id: int
    edge_type: str
    condition: dict[str, Any] = {}

    class Config:
        from_attributes = True


class WorkflowTemplateCreate(BaseModel):
    name: str
    description: Optional[str] = None


class WorkflowTemplateUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class WorkflowTemplateResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    version: int
    status: str
    created_by: Optional[int] = None
    created_at: Optional[datetime.datetime] = None
    published_at: Optional[datetime.datetime] = None
    nodes: list[WorkflowNodeResponse] = []
    edges: list[WorkflowEdgeResponse] = []

    class Config:
        from_attributes = True


class CategoryWorkflowBindingCreate(BaseModel):
    category_id: int
    workflow_template_id: int


class CategoryWorkflowBindingResponse(BaseModel):
    id: int
    category_id: int
    workflow_template_id: int
    active: bool

    class Config:
        from_attributes = True


class TaskResponse(BaseModel):
    id: int
    item_id: int
    instance_id: int
    node_id: int
    node_name: Optional[str] = None
    node_key: Optional[str] = None
    role_id: Optional[int] = None
    role_name: Optional[str] = None
    status: str
    visible_attrs: list[str] = []
    editable_attrs: list[str] = []
    required_attrs: list[str] = []
    locked_attrs: list[str] = []
    activated_at: Optional[datetime.datetime] = None
    completed_at: Optional[datetime.datetime] = None

    class Config:
        from_attributes = True


class WorkflowInstanceResponse(BaseModel):
    id: int
    item_id: int
    template_id: int
    template_version: int
    status: str
    tasks: list[TaskResponse] = []

    class Config:
        from_attributes = True


class TaskAttributeUpdate(BaseModel):
    attributes: dict[str, str]


class CompleteTaskAction(BaseModel):
    comment: Optional[str] = None


class ReturnTaskAction(BaseModel):
    target_task_id: int
    reason: str


# ─── Field Permission ──────────────────────────────────────────────

class FieldPermissionCreate(BaseModel):
    attr_key: str = Field(pattern=r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    role_id: int
    required: bool = False
    category_id: Optional[int] = None

class FieldPermissionResponse(BaseModel):
    id: int
    attr_key: str
    role_id: int
    role_name: Optional[str] = None
    required: bool
    category_id: Optional[int] = None

    class Config:
        from_attributes = True


# ─── Email Config ──────────────────────────────────────────────────

class EmailConfigUpdate(BaseModel):
    smtp_host: str
    smtp_port: int = 587
    smtp_user: str
    smtp_password: str
    smtp_from: str
    smtp_tls: bool = True


# ─── Property Def ────────────────────────────────────────────────

class PropertyDefCreate(BaseModel):
    column_name: str
    display_name: str
    role_id: Optional[int] = None
    sort_order: int = 0
    data_type: str = "text"

class PropertyDefUpdate(BaseModel):
    display_name: Optional[str] = None
    role_id: Optional[int] = None
    sort_order: Optional[int] = None
    data_type: Optional[str] = None

class PropertyDefResponse(BaseModel):
    id: int
    column_name: str
    display_name: str
    role_id: Optional[int] = None
    role_name: Optional[str] = None
    sort_order: int = 0
    data_type: str = "text"

    class Config:
        from_attributes = True


# ─── Search / Import ─────────────────────────────────────────────

class ItemSearchResult(BaseModel):
    items: list[ItemResponse]
    total: int
    page: int
    per_page: int

class ImportResult(BaseModel):
    total: int
    created: int
    errors: list[str] = []


class BatchCreateResult(BaseModel):
    total: int
    created: int
    item_ids: list[int] = []
    errors: list[str] = []
