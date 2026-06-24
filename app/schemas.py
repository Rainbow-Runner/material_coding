from __future__ import annotations
import datetime
from typing import Optional
from pydantic import BaseModel, Field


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
    code: str
    name: str
    parent_id: Optional[int] = None

from pydantic import field_validator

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
    segment_type: str  # fixed / field / lookup / autonum
    label: Optional[str] = None
    fixed_value: Optional[str] = None
    source_field: Optional[str] = None
    max_length: Optional[int] = 0
    pad_char: Optional[str] = "0"
    pad_position: Optional[str] = "Left"
    lookup_table: Optional[str] = None
    auto_scope: Optional[str] = "category"

class SegmentResponse(SegmentCreate):
    id: int
    rule_id: int
    next_number: Optional[int] = None

    class Config:
        from_attributes = True

class CodingRuleCreate(BaseModel):
    category_id: int
    rule_name: str
    segments: list[SegmentCreate]

class CodingRuleResponse(BaseModel):
    id: int
    category_id: int
    rule_name: str
    active: bool
    segments: list[SegmentResponse] = []

    class Config:
        from_attributes = True


# ─── Lookup Table ──────────────────────────────────────────────────

class LookupRowCreate(BaseModel):
    code_value: str
    display_value: str
    is_default: bool = False

class LookupTableCreate(BaseModel):
    table_name: str
    label: str
    rows: list[LookupRowCreate]

class LookupRowResponse(BaseModel):
    id: int
    code_value: str
    display_value: str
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

class AttributeInput(BaseModel):
    attr_key: str
    attr_value: str

class ItemCreate(BaseModel):
    category_id: int
    description: Optional[str] = None
    attributes: list[AttributeInput] = []

class ItemAttributeResponse(BaseModel):
    attr_key: str
    attr_value: Optional[str] = None
    updated_by: int
    updated_at: Optional[datetime.datetime] = None

    class Config:
        from_attributes = True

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
    category_id: int
    category_name: Optional[str] = None
    description: Optional[str] = None
    status: str
    created_by: int
    creator_name: Optional[str] = None
    created_at: Optional[datetime.datetime] = None
    attributes: list[ItemAttributeResponse] = []
    editable_attrs: list[str] = []
    history: list[ItemHistoryResponse] = []

    class Config:
        from_attributes = True

class ItemPreviewRequest(BaseModel):
    category_id: int
    attributes: list[AttributeInput]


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


# ─── Field Permission ──────────────────────────────────────────────

class FieldPermissionCreate(BaseModel):
    attr_key: str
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
