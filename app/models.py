import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey, UniqueConstraint, Index
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(200), unique=True, nullable=False)
    hashed_password = Column(String(200), nullable=False)
    display_name = Column(String(100), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    role_assignments = relationship("UserRoleAssignment", back_populates="user")


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True, nullable=False)  # engineering, qc, warehouse, purchase, finance
    label = Column(String(100), nullable=False)              # 工程部, 质检部, 仓储部, 采购部, 财务部
    seq = Column(Integer, default=0)                         # 工作流顺序

    user_assignments = relationship("UserRoleAssignment", back_populates="role")


class UserRoleAssignment(Base):
    __tablename__ = "user_role_assignments"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)

    user = relationship("User", back_populates="role_assignments")
    role = relationship("Role", back_populates="user_assignments")

    __table_args__ = (UniqueConstraint("user_id", "role_id"),)


# ─── 物料分类 ────────────────────────────────────────────────────────

class ItemCategory(Base):
    __tablename__ = "item_categories"

    id = Column(Integer, primary_key=True)
    code = Column(String(10), unique=True, nullable=False)      # "GF"
    name = Column(String(100), nullable=False)                   # "法兰"
    parent_id = Column(Integer, ForeignKey("item_categories.id"), nullable=True)

    children = relationship("ItemCategory", backref="parent", remote_side=[id], lazy="selectin")
    coding_rule = relationship("CodingRule", uselist=False, back_populates="category")


# ─── 编码规则 ────────────────────────────────────────────────────────

class CodingRule(Base):
    __tablename__ = "coding_rules"

    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, ForeignKey("item_categories.id"), unique=True, nullable=False)
    rule_name = Column(String(100), nullable=False)
    active = Column(Boolean, default=True)
    desc_separator = Column(String(10), default="")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    category = relationship("ItemCategory", back_populates="coding_rule")
    segments = relationship("CodingRuleSegment", back_populates="rule",
                            order_by="CodingRuleSegment.seq", cascade="all, delete-orphan")


class CodingRuleSegment(Base):
    __tablename__ = "coding_rule_segments"

    id = Column(Integer, primary_key=True)
    rule_id = Column(Integer, ForeignKey("coding_rules.id", ondelete="CASCADE"), nullable=False)
    seq = Column(Integer, nullable=False)
    segment_type = Column(String(20), nullable=False)           # fixed / field / lookup / autonum
    label = Column(String(100))                                  # 码段描述：如"法兰类型"

    # fixed
    fixed_value = Column(String(50))

    # field
    source_field = Column(String(50))                            # 来源属性键名
    max_length = Column(Integer, default=0)
    pad_char = Column(String(1), default="0")
    pad_position = Column(String(10), default="Left")            # Left / Right

    # lookup
    lookup_table = Column(String(100))                           # 映射表名

    # autonum
    auto_scope = Column(String(50))                              # 作用域：如 category / global
    next_number = Column(Integer, default=1)

    # description config
    desc_seq = Column(Integer, nullable=True)                    # null = 不参与描述
    desc_prefix = Column(String(50), default="")
    desc_suffix = Column(String(50), default="")

    rule = relationship("CodingRule", back_populates="segments")


# ─── 码段映射表 ──────────────────────────────────────────────────────

class CodingLookupTable(Base):
    __tablename__ = "coding_lookup_tables"

    id = Column(Integer, primary_key=True)
    table_name = Column(String(100), unique=True, nullable=False)  # "flange_type"
    label = Column(String(100), nullable=False)                    # "法兰类型"

    rows = relationship("CodingLookupRow", back_populates="table",
                        cascade="all, delete-orphan")


class CodingLookupRow(Base):
    __tablename__ = "coding_lookup_rows"

    id = Column(Integer, primary_key=True)
    table_id = Column(Integer, ForeignKey("coding_lookup_tables.id", ondelete="CASCADE"), nullable=False)
    code_value = Column(String(50), nullable=False)                # "WN"
    display_value = Column(String(200), nullable=False)            # "对焊法兰"
    description_value = Column(String(200), nullable=True)         # "法兰WN" (中文描述中使用的文本)
    description_value_en = Column(String(200), nullable=True)      # "WN Flange" (英文描述中使用的文本)
    is_default = Column(Boolean, default=False)

    table = relationship("CodingLookupTable", back_populates="rows")


# ─── 物料主表 ────────────────────────────────────────────────────────

class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True)
    item_code = Column(String(100), unique=True, nullable=False)
    internal_code = Column(String(20), unique=True, nullable=False)
    category_id = Column(Integer, ForeignKey("item_categories.id"), nullable=False)
    description = Column(Text)
    description_en = Column(Text)
    status = Column(String(30), default="draft", index=True)       # 工作流状态
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    attributes = Column(JSONB, default=dict, nullable=False)

    category = relationship("ItemCategory", lazy="selectin")
    creator = relationship("User", lazy="selectin")
    history = relationship("ItemHistory", back_populates="item",
                           order_by="ItemHistory.created_at", lazy="selectin")


# ─── 字段权限（哪个角色可写哪些属性） ──────────────────────────────

class FieldPermission(Base):
    __tablename__ = "field_permissions"

    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, ForeignKey("item_categories.id"), nullable=True)  # NULL 则全局
    attr_key = Column(String(50), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    required = Column(Boolean, default=False)                     # 必填字段

    role = relationship("Role", lazy="selectin")


# ─── 工作流流转记录 ──────────────────────────────────────────────────

class WorkflowTransition(Base):
    __tablename__ = "workflow_transitions"

    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, ForeignKey("item_categories.id"), nullable=True)
    from_status = Column(String(30), nullable=False)
    to_status = Column(String(30), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)

    role = relationship("Role", lazy="selectin")


# ─── 属性定义（CSV导入后生成）────────────────────────────────────────

class PropertyDef(Base):
    __tablename__ = "property_defs"

    id = Column(Integer, primary_key=True)
    column_name = Column(String(100), unique=True, nullable=False)
    display_name = Column(String(200), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=True)
    sort_order = Column(Integer, default=0)
    data_type = Column(String(20), default="text")

    role = relationship("Role", lazy="selectin")


class ItemHistory(Base):
    __tablename__ = "item_history"

    id = Column(Integer, primary_key=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    action = Column(String(50), nullable=False)                   # created / attribute_updated / transitioned
    from_status = Column(String(30))
    to_status = Column(String(30))
    field_key = Column(String(50))
    field_value = Column(Text)
    operator_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    comment = Column(Text)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    item = relationship("Item", back_populates="history")
    operator = relationship("User", lazy="selectin")
