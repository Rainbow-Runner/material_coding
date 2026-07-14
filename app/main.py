import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.database import init_db, SessionLocal
from app.api import router, auth_router, role_router, cat_router, rule_router, lookup_router, item_router, wf_router, task_router, fp_router, prop_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def run_migration():
    """迁移: 加描述配置列 + internal_code + 清理旧 EAV 表 (幂等)"""
    from sqlalchemy import text
    db = SessionLocal()
    try:
        # 描述配置列 (先做, 独立于旧 EAV)
        db.execute(text("ALTER TABLE coding_rules ADD COLUMN IF NOT EXISTS desc_separator VARCHAR(10) NOT NULL DEFAULT ''"))
        db.execute(text("ALTER TABLE coding_rule_segments ADD COLUMN IF NOT EXISTS desc_seq INTEGER"))
        db.execute(text("ALTER TABLE coding_rule_segments ADD COLUMN IF NOT EXISTS desc_prefix VARCHAR(50) NOT NULL DEFAULT ''"))
        db.execute(text("ALTER TABLE coding_rule_segments ADD COLUMN IF NOT EXISTS desc_suffix VARCHAR(50) NOT NULL DEFAULT ''"))
        db.execute(text("ALTER TABLE coding_lookup_rows ADD COLUMN IF NOT EXISTS description_value VARCHAR(200)"))
        db.execute(text("UPDATE coding_rules SET desc_separator = '' WHERE desc_separator IS NULL"))
        db.execute(text("UPDATE coding_rule_segments SET desc_seq = seq WHERE desc_seq IS NULL"))
        db.execute(text("UPDATE coding_rule_segments SET desc_prefix = '' WHERE desc_prefix IS NULL"))
        db.execute(text("UPDATE coding_rule_segments SET desc_suffix = '' WHERE desc_suffix IS NULL"))
        db.execute(text("UPDATE coding_lookup_rows SET description_value = display_value WHERE description_value IS NULL"))
        db.execute(text("ALTER TABLE coding_lookup_rows ADD COLUMN IF NOT EXISTS description_value_en VARCHAR(200)"))
        db.execute(text("ALTER TABLE items ADD COLUMN IF NOT EXISTS description_en TEXT"))
        db.execute(text("ALTER TABLE items ADD COLUMN IF NOT EXISTS code_generation_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb"))
        db.execute(text("ALTER TABLE items ADD COLUMN IF NOT EXISTS locked_fields JSONB NOT NULL DEFAULT '{}'::jsonb"))
        db.execute(text("CREATE SEQUENCE IF NOT EXISTS item_internal_seq START 1"))
        db.execute(text("ALTER TABLE items ADD COLUMN IF NOT EXISTS internal_code VARCHAR(20)"))

        # 回填已有 Item 的 internal_code
        rows = db.execute(text("SELECT id FROM items WHERE internal_code IS NULL")).fetchall()
        for (row_id,) in rows:
            seq_val = db.execute(text("SELECT nextval('item_internal_seq')")).scalar()
            code = f"MC-{seq_val:010d}"
            db.execute(text("UPDATE items SET internal_code = :code WHERE id = :id"), {"code": code, "id": row_id})
        db.commit()
        logger.info("数据库迁移完成: 新增 internal_code 序列+列+回填 %d 条", len(rows))
    except Exception as e:
        db.rollback()
        logger.error("迁移失败: %s", e)
        return

    # 旧 EAV 兼容 (幂等, 独立 try)
    try:
        db.execute(text("ALTER TABLE items ADD COLUMN IF NOT EXISTS attributes JSONB NOT NULL DEFAULT '{}'::jsonb"))
        has_eav = db.execute(text("SELECT to_regclass('public.item_attributes')")).scalar()
        if has_eav:
            db.execute(text("""
                UPDATE items i
                SET attributes = (
                    SELECT COALESCE(jsonb_object_agg(ia.attr_key, ia.attr_value), '{}'::jsonb)
                    FROM item_attributes ia
                    WHERE ia.item_id = i.id
                )
                WHERE EXISTS (SELECT 1 FROM item_attributes WHERE item_id = i.id)
            """))
            db.execute(text("DROP TABLE IF EXISTS item_attributes CASCADE"))
        db.commit()
        logger.info("数据库迁移完成: item_attributes → items.attributes (JSONB)")
    except Exception as e:
        db.rollback()
        logger.error("EAV 迁移忽略: %s", e)
    finally:
        db.close()


def seed_demo_data():
    """初始化演示数据"""
    from app.models import (
        User, Role, UserRoleAssignment,
        ItemCategory, CodingRule, CodingRuleSegment,
        CodingLookupTable, CodingLookupRow,
        FieldPermission, WorkflowTransition,
        PropertyDef,
        WorkflowTemplate, CategoryWorkflowBinding, WorkflowNode,
        WorkflowNodeRole, WorkflowEdge, WorkflowNodeFieldPermission,
    )
    from app.auth import hash_password
    import csv, os, re

    def sanitize_col(name: str) -> str:
        s = re.sub(r'[^a-zA-Z0-9_]', '_', name.strip())
        if s and s[0].isdigit():
            s = '_' + s
        return s or '_col'

    def map_dept(dept: str) -> str | None:
        if not dept:
            return None
        dept = dept.strip()
        mapping = {
            '工程': 'engineering',
            '质检': 'qc',
            '质保': 'qc',
            '仓储': 'warehouse',
            '仓库': 'warehouse',
            '采购': 'purchase',
            '财务': 'finance',
            '战略采购': 'strategic_purchase',
            '执行采购': 'execution_purchase',
            '物流': 'logistics',
            'pmc': 'pmc',
            'PMC': 'pmc',
            '项目': 'project',
        }
        # Try exact match first, then partial
        if dept in mapping:
            return mapping[dept]
        for key, val in mapping.items():
            if key in dept:
                return val
        return None

    db = SessionLocal()
    try:
        seeds_exist = db.query(Role).count() > 0

        # ── 角色 (幂等: 仅追加不存在的) ──
        all_roles_data = [
            ("admin", "系统管理员", 1),
            ("coding_admin", "编码管理员", 2),
            ("workflow_admin", "流程管理员", 3),
            ("user_admin", "用户管理员", 4),
            ("engineering", "工程部", 10),
            ("qc", "质检部", 20),
            ("warehouse", "仓储部", 30),
            ("purchase", "采购部", 40),
            ("finance", "财务部", 50),
            ("strategic_purchase", "战略采购部", 60),
            ("execution_purchase", "执行采购部", 70),
            ("logistics", "物流部", 80),
            ("pmc", "PMC部", 90),
            ("project", "项目部", 100),
        ]
        roles = {}
        for name, label, seq in all_roles_data:
            r = db.query(Role).filter(Role.name == name).first()
            if not r:
                r = Role(name=name, label=label, seq=seq)
                db.add(r)
                db.flush()
            roles[name] = r

        # 如果种子数据已存在且新角色刚添加完，继续追加用户/PropertyDef
        has_coding_data = db.query(CodingRule).count() > 0
        first_time = not has_coding_data

        # ── 用户 ──
        all_users_data = [
            ("admin", "admin@example.com", "admin123", "系统管理员"),
            ("eng1", "eng1@example.com", "123456", "张工"),
            ("qc1", "qc1@example.com", "123456", "李质检"),
            ("wh1", "wh1@example.com", "123456", "王仓储"),
            ("pur1", "pur1@example.com", "123456", "赵采购"),
            ("fin1", "fin1@example.com", "123456", "孙财务"),
            ("sp1", "sp1@example.com", "123456", "周战略"),
            ("ep1", "ep1@example.com", "123456", "吴执行"),
            ("log1", "log1@example.com", "123456", "郑物流"),
            ("pmc1", "pmc1@example.com", "123456", "冯PMC"),
            ("proj1", "proj1@example.com", "123456", "陈项目"),
        ]
        users = {}
        for uname, email, pwd, dname in all_users_data:
            u = db.query(User).filter(User.username == uname).first()
            if not u:
                u = User(username=uname, email=email,
                         hashed_password=hash_password(pwd),
                         display_name=dname)
                db.add(u)
                db.flush()
            users[uname] = u

        # ── 用户-角色 关联 (幂等) ──
        all_assignments = [
            ("eng1", "engineering"),
            ("qc1", "qc"),
            ("wh1", "warehouse"),
            ("pur1", "purchase"),
            ("fin1", "finance"),
            ("sp1", "strategic_purchase"),
            ("ep1", "execution_purchase"),
            ("log1", "logistics"),
            ("pmc1", "pmc"),
            ("proj1", "project"),
            ("admin", "admin"),
            ("admin", "coding_admin"),
            ("admin", "workflow_admin"),
            ("admin", "user_admin"),
            ("admin", "engineering"),
            ("admin", "qc"),
            ("admin", "warehouse"),
            ("admin", "purchase"),
            ("admin", "finance"),
            ("admin", "strategic_purchase"),
            ("admin", "execution_purchase"),
            ("admin", "logistics"),
            ("admin", "pmc"),
            ("admin", "project"),
        ]
        for uname, rname in all_assignments:
            exists = db.query(UserRoleAssignment).join(Role).filter(
                UserRoleAssignment.user_id == users[uname].id,
                Role.name == rname,
            ).first()
            if not exists:
                db.add(UserRoleAssignment(
                    user_id=users[uname].id,
                    role_id=roles[rname].id,
                ))

        # ── 物料大类 (已有则跳过) ──
        cat = db.query(ItemCategory).filter(ItemCategory.code == "GF").first()
        if not cat:
            cat = ItemCategory(code="GF", name="法兰")
            db.add(cat)
            db.flush()
        imp_cat = db.query(ItemCategory).filter(ItemCategory.code == "IMP").first()
        if not imp_cat:
            imp_cat = ItemCategory(code="IMP", name="导入数据")
            db.add(imp_cat)
            db.flush()

        if first_time:
            # ── 码段映射表 (幂等) ──
            if not db.query(CodingLookupTable).filter(CodingLookupTable.table_name == "flange_type").first():
                tbl_flange = CodingLookupTable(table_name="flange_type", label="法兰类型")
                db.add(tbl_flange)
                db.flush()
                for cv, dv, descv, descv_en in [("WN", "对焊法兰", "法兰对焊", "WN Flange"), ("SW", "承插焊法兰", None, None), ("TH", "螺纹法兰", None, None), ("SO", "平焊法兰", None, None)]:
                    db.add(CodingLookupRow(table_id=tbl_flange.id, code_value=cv, display_value=dv, description_value=descv, description_value_en=descv_en))

            if not db.query(CodingLookupTable).filter(CodingLookupTable.table_name == "seal_face").first():
                tbl_seal = CodingLookupTable(table_name="seal_face", label="密封面")
                db.add(tbl_seal)
                db.flush()
                for cv, dv, descv_en in [("RF", "突面", "Raised Face"), ("FM", "凹面", "Female Face"), ("T", "榫面", "Tongue"), ("G", "槽面", "Groove")]:
                    db.add(CodingLookupRow(table_id=tbl_seal.id, code_value=cv, display_value=dv, description_value_en=descv_en))

            if not db.query(CodingLookupTable).filter(CodingLookupTable.table_name == "material").first():
                tbl_material = CodingLookupTable(table_name="material", label="材料")
                db.add(tbl_material)
                db.flush()
                for cv, dv in [("H2", "A105"), ("A6", "A350 LF2 CL.1"), ("S4", "304"), ("S6", "316L")]:
                    db.add(CodingLookupRow(table_id=tbl_material.id, code_value=cv, display_value=dv, description_value_en=dv))

            # ── 编码规则 (幂等) ──
            if not db.query(CodingRule).filter(CodingRule.category_id == cat.id).first():
                rule = CodingRule(category_id=cat.id, rule_name="法兰编码规则", desc_separator=" ")
                db.add(rule)
                db.flush()
                segments_data = [
                    dict(seq=1, stype="fixed",   label="固定大类码",    fixed="GF",  field=None, lookup=None,   maxlen=0, pad="0", pos="Left", scope="category", desc_seq=3, desc_prefix="", desc_suffix=""),
                    dict(seq=2, stype="lookup",  label="法兰类型",      fixed=None,  field="flange_type", lookup="flange_type", maxlen=0, pad="0", pos="Left", scope="category", desc_seq=1, desc_prefix="", desc_suffix=""),
                    dict(seq=3, stype="field",   label="公称通径(DN)",  fixed=None,  field="dn", lookup=None, maxlen=3, pad="0", pos="Left", scope="category", desc_seq=2, desc_prefix="DN", desc_suffix=""),
                    dict(seq=4, stype="field",   label="压力等级",      fixed=None,  field="pressure", lookup=None, maxlen=0, pad="0", pos="Left", scope="category", desc_seq=4, desc_prefix="PN", desc_suffix=""),
                    dict(seq=5, stype="lookup",  label="密封面",        fixed=None,  field="seal_face", lookup="seal_face", maxlen=0, pad="0", pos="Left", scope="category", desc_seq=5, desc_prefix="", desc_suffix=""),
                    dict(seq=6, stype="lookup",  label="材料",          fixed=None,  field="material", lookup="material", maxlen=0, pad="0", pos="Left", scope="category", desc_seq=6, desc_prefix="", desc_suffix=""),
                    dict(seq=7, stype="autonum", label="流水号",        fixed=None,  field=None, lookup=None,   maxlen=2, pad="0", pos="Left", scope="category", desc_seq=None, desc_prefix="", desc_suffix=""),
                ]
                for s in segments_data:
                    db.add(CodingRuleSegment(
                        rule_id=rule.id, seq=s["seq"], segment_type=s["stype"],
                        label=s["label"], fixed_value=s["fixed"],
                        source_field=s["field"], lookup_table=s["lookup"],
                        max_length=s["maxlen"], pad_char=s["pad"],
                        pad_position=s["pos"], auto_scope=s["scope"],
                        next_number=1,
                        desc_seq=s["desc_seq"], desc_prefix=s["desc_prefix"], desc_suffix=s["desc_suffix"],
                    ))

            # ── 字段权限 ──
            fp_data = [
                ("flange_type", "engineering"),
                ("dn", "engineering"),
                ("pressure", "engineering"),
                ("seal_face", "qc"),
                ("material", "purchase"),
            ]
            for attr_key, rname in fp_data:
                exists_fp = db.query(FieldPermission).filter(
                    FieldPermission.category_id == cat.id,
                    FieldPermission.attr_key == attr_key,
                    FieldPermission.role_id == roles[rname].id,
                ).first()
                if not exists_fp:
                    db.add(FieldPermission(
                        category_id=cat.id, attr_key=attr_key,
                        role_id=roles[rname].id, required=True,
                    ))

        # ── PropertyDef (从 CSV 解析, 幂等) ──
        csv_path = os.path.join(os.path.dirname(__file__), '..', 'Item_Code_Property.csv')
        if os.path.exists(csv_path) and db.query(PropertyDef).count() == 0:
            with open(csv_path, encoding='utf-8-sig') as f:
                reader = csv.reader(f)
                headers = next(reader, [])
                depts = next(reader, [])
                for idx, (hdr, dept) in enumerate(zip(headers, depts)):
                    col = sanitize_col(hdr)
                    role_id = None
                    role_name = map_dept(dept)
                    if role_name and role_name in roles:
                        role_id = roles[role_name].id
                    db.add(PropertyDef(
                        column_name=col,
                        display_name=hdr.strip(),
                        role_id=role_id,
                        sort_order=idx,
                    ))
                    # 自动生成 FieldPermission
                    if role_id:
                        existing_fp = db.query(FieldPermission).filter(
                            FieldPermission.attr_key == col,
                            FieldPermission.role_id == role_id,
                            FieldPermission.category_id.is_(None),
                        ).first()
                        if not existing_fp:
                            db.add(FieldPermission(attr_key=col, role_id=role_id, required=False, category_id=None))
            logger.info("PropertyDef 初始化完成: %d 个属性", len(headers))

        demo_props = [
            ("storage_location", "仓储库位", "warehouse", 1000),
            ("purchase_material", "采购确认材料", "purchase", 1010),
            ("qc_inspection_result", "质检结果", "qc", 1020),
            ("valuation_class", "评估类", "finance", 1030),
            ("project_code", "项目号", "project", 1040),
        ]
        for col, label, role_name, sort_order in demo_props:
            if not db.query(PropertyDef).filter(PropertyDef.column_name == col).first():
                db.add(PropertyDef(
                    column_name=col,
                    display_name=label,
                    role_id=roles[role_name].id,
                    sort_order=sort_order,
                    data_type="text",
                ))

        coding_fields = {"flange_type", "dn", "pressure", "seal_face", "material"}
        db.query(WorkflowNodeFieldPermission).filter(
            WorkflowNodeFieldPermission.attr_key.in_(coding_fields)
        ).delete(synchronize_session=False)

        # ── 工作流流转规则 (幂等) ──
        wf_data = [
            ("draft",              "engineering_done",        "engineering"),
            ("engineering_done",   "qc_done",                 "qc"),
            ("qc_done",            "warehouse_done",          "warehouse"),
            ("warehouse_done",     "purchase_done",           "purchase"),
            ("purchase_done",      "finance_done",            "finance"),
            ("finance_done",       "strategic_purchase_done", "strategic_purchase"),
            ("strategic_purchase_done", "execution_purchase_done", "execution_purchase"),
            ("execution_purchase_done", "logistics_done",     "logistics"),
            ("logistics_done",     "pmc_done",                "pmc"),
            ("pmc_done",           "project_done",            "project"),
            ("project_done",       "approved",                "project"),
        ]
        for from_st, to_st, rname in wf_data:
            exists_wf = db.query(WorkflowTransition).filter(
                WorkflowTransition.from_status == from_st,
                WorkflowTransition.to_status == to_st,
            ).first()
            if not exists_wf:
                db.add(WorkflowTransition(
                    from_status=from_st, to_status=to_st,
                    role_id=roles[rname].id,
                ))

        # ── 默认可配置流程模板: 工程 -> 并行(质检/仓储/采购), 采购 -> 财务, 汇聚 -> 项目 -> 完成 ──
        default_template = db.query(WorkflowTemplate).filter(WorkflowTemplate.name == "默认物料属性流程").first()
        if not default_template:
            default_template = WorkflowTemplate(
                name="默认物料属性流程",
                description="工程确认后并行质检、仓储、采购；采购完成后财务处理；全部汇聚后项目批准。",
                version=1,
                status="published",
                created_by=users["admin"].id,
            )
            db.add(default_template)
            db.flush()

            def add_node(key, name, node_type, role_names=None, fields=None, completion_policy="all", x=0, y=0):
                node = WorkflowNode(
                    template_id=default_template.id,
                    node_key=key,
                    name=name,
                    node_type=node_type,
                    completion_policy=completion_policy,
                    position_x=x,
                    position_y=y,
                )
                db.add(node)
                db.flush()
                for role_name in role_names or []:
                    db.add(WorkflowNodeRole(node_id=node.id, role_id=roles[role_name].id))
                for field in fields or []:
                    db.add(WorkflowNodeFieldPermission(
                        node_id=node.id,
                        attr_key=field,
                        visible=True,
                        editable=True,
                        required=True,
                        lock_on_complete=True,
                    ))
                return node

            n_start = add_node("start", "开始", "start", x=0, y=0)
            n_engineering = add_node(
                "engineering", "工程属性确认", "task",
                ["engineering"], [], x=180, y=0,
            )
            n_split = add_node("parallel_attributes", "并行属性处理", "parallel_split", x=360, y=0)
            n_qc = add_node("qc", "质检属性确认", "task", ["qc"], ["qc_inspection_result"], x=540, y=-120)
            n_warehouse = add_node("warehouse", "仓储属性确认", "task", ["warehouse"], ["storage_location"], x=540, y=0)
            n_purchase = add_node("purchase", "采购属性确认", "task", ["purchase"], ["purchase_material"], x=540, y=120)
            n_finance = add_node("finance", "财务属性确认", "task", ["finance"], ["valuation_class"], x=720, y=120)
            n_join = add_node("join_attributes", "属性汇聚", "parallel_join", completion_policy="all", x=900, y=0)
            n_project = add_node("project", "项目批准", "task", ["project"], ["project_code"], x=1080, y=0)
            n_end = add_node("approved", "完成", "end", x=1260, y=0)

            for from_node, to_node in [
                (n_start, n_engineering),
                (n_engineering, n_split),
                (n_split, n_qc),
                (n_split, n_warehouse),
                (n_split, n_purchase),
                (n_purchase, n_finance),
                (n_qc, n_join),
                (n_warehouse, n_join),
                (n_finance, n_join),
                (n_join, n_project),
                (n_project, n_end),
            ]:
                db.add(WorkflowEdge(
                    template_id=default_template.id,
                    from_node_id=from_node.id,
                    to_node_id=to_node.id,
                    edge_type="forward",
                ))
        if default_template:
            default_node_fields = {
                "qc": ["qc_inspection_result"],
                "warehouse": ["storage_location"],
                "purchase": ["purchase_material"],
                "finance": ["valuation_class"],
                "project": ["project_code"],
            }
            business_props = (
                db.query(PropertyDef)
                .filter(~PropertyDef.column_name.in_(coding_fields))
                .order_by(PropertyDef.sort_order)
                .all()
            )
            published_templates = db.query(WorkflowTemplate).filter(WorkflowTemplate.status == "published").all()
            for template in published_templates:
                nodes = db.query(WorkflowNode).filter(
                    WorkflowNode.template_id == template.id,
                    WorkflowNode.node_type == "task",
                ).all()
                for node in nodes:
                    node_role_ids = {role.role_id for role in node.roles}
                    required_fields = set(default_node_fields.get(node.node_key, []))
                    for prop in business_props:
                        field = prop.column_name
                        can_edit = bool(prop.role_id and prop.role_id in node_role_ids)
                        is_required = field in required_fields
                        lock_on_complete = can_edit
                        exists_perm = db.query(WorkflowNodeFieldPermission).filter(
                            WorkflowNodeFieldPermission.node_id == node.id,
                            WorkflowNodeFieldPermission.attr_key == field,
                        ).first()
                        if exists_perm:
                            exists_perm.visible = True
                            exists_perm.editable = can_edit
                            exists_perm.required = is_required
                            exists_perm.lock_on_complete = lock_on_complete
                        else:
                            db.add(WorkflowNodeFieldPermission(
                                node_id=node.id,
                                attr_key=field,
                                visible=True,
                                editable=can_edit,
                                required=is_required,
                                lock_on_complete=lock_on_complete,
                            ))

        existing_binding = db.query(CategoryWorkflowBinding).filter(
            CategoryWorkflowBinding.category_id == cat.id,
            CategoryWorkflowBinding.active == True,
        ).first()
        if not existing_binding and default_template:
            db.add(CategoryWorkflowBinding(
                category_id=cat.id,
                workflow_template_id=default_template.id,
                active=True,
            ))

        db.commit()
        logger.info("种子数据初始化完成")
        print("=" * 50)
        print("演示用户：")
        for uname, _, pwd, dname in all_users_data:
            print(f"  {uname} / {pwd}  ({dname})")
        print("=" * 50)
    except Exception as e:
        db.rollback()
        logger.error("种子数据初始化失败: %s", e)
        raise
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("正在初始化数据库...")
    init_db()
    run_migration()
    seed_demo_data()
    logger.info("应用启动完成")
    yield


app = FastAPI(
    title="物料编码管理系统",
    description="物料编码规则引擎 + 多部门工作流流转",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(auth_router, prefix="/api")
app.include_router(role_router, prefix="/api")
app.include_router(cat_router, prefix="/api")
app.include_router(rule_router, prefix="/api")
app.include_router(lookup_router, prefix="/api")
app.include_router(item_router, prefix="/api")
app.include_router(wf_router, prefix="/api")
app.include_router(task_router, prefix="/api")
app.include_router(fp_router, prefix="/api")
app.include_router(prop_router, prefix="/api")
app.include_router(router, prefix="/api")


@app.get("/health")
def health():
    return {"status": "ok", "app": "物料编码管理系统"}


# 静态文件服务 (前端 SPA): 本地开发优先使用 Vite 构建产物，容器内回退到 /app/static。
frontend_dist_dir = os.path.join(os.path.dirname(__file__), '..', 'frontend', 'dist')
static_dir = frontend_dist_dir if os.path.exists(frontend_dist_dir) else os.path.join(os.path.dirname(__file__), '..', 'static')
if os.path.exists(static_dir):
    app.mount('/assets', StaticFiles(directory=os.path.join(static_dir, 'assets')), name='assets')
    app.mount('/coding/assets', StaticFiles(directory=os.path.join(static_dir, 'assets')), name='coding-assets')
    index_path = os.path.join(static_dir, 'index.html')

    @app.get('/{full_path:path}', include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith('api/') or full_path == 'health':
            from fastapi.responses import JSONResponse
            return JSONResponse({'error': 'Not found'}, status_code=404)
        if full_path == 'coding' or full_path.startswith('coding/'):
            if os.path.exists(index_path):
                return FileResponse(index_path, media_type='text/html')
        if os.path.exists(index_path):
            return FileResponse(index_path, media_type='text/html')
        return JSONResponse({'error': 'Not found'}, status_code=404)
