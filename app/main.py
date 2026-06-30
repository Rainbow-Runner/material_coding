import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.database import init_db, SessionLocal
from app.api import router, auth_router, role_router, cat_router, rule_router, lookup_router, item_router, wf_router, fp_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def run_migration():
    """迁移: 加描述配置列 + 清理旧 EAV 表 (幂等)"""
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
        db.commit()
        logger.info("数据库迁移完成: 新增描述配置列")
    except Exception as e:
        db.rollback()
        logger.error("描述列迁移失败: %s", e)

    # 旧 EAV 兼容 (幂等, 独立 try)
    try:
        db.execute(text("ALTER TABLE items ADD COLUMN IF NOT EXISTS attributes JSONB NOT NULL DEFAULT '{}'::jsonb"))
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
    )
    from app.auth import hash_password

    db = SessionLocal()
    try:
        # 已存在数据则跳过
        if db.query(Role).count() > 0:
            logger.info("种子数据已存在，跳过初始化")
            return

        # ── 角色 ──
        roles_data = [
            ("engineering", "工程部", 10),
            ("qc", "质检部", 20),
            ("warehouse", "仓储部", 30),
            ("purchase", "采购部", 40),
            ("finance", "财务部", 50),
        ]
        roles = {}
        for name, label, seq in roles_data:
            r = Role(name=name, label=label, seq=seq)
            db.add(r)
            db.flush()
            roles[name] = r

        # ── 用户 ──
        users_data = [
            ("admin", "admin@example.com", "admin123", "系统管理员"),
            ("eng1", "eng1@example.com", "123456", "张工"),
            ("qc1", "qc1@example.com", "123456", "李质检"),
            ("wh1", "wh1@example.com", "123456", "王仓储"),
            ("pur1", "pur1@example.com", "123456", "赵采购"),
            ("fin1", "fin1@example.com", "123456", "孙财务"),
        ]
        users = {}
        for uname, email, pwd, dname in users_data:
            u = User(
                username=uname, email=email,
                hashed_password=hash_password(pwd),
                display_name=dname,
            )
            db.add(u)
            db.flush()
            users[uname] = u

        # ── 用户-角色 关联 ──
        assignments = [
            ("eng1", "engineering"),
            ("qc1", "qc"),
            ("wh1", "warehouse"),
            ("pur1", "purchase"),
            ("fin1", "finance"),
            ("admin", "engineering"),
            ("admin", "qc"),
            ("admin", "warehouse"),
            ("admin", "purchase"),
            ("admin", "finance"),
        ]
        for uname, rname in assignments:
            db.add(UserRoleAssignment(
                user_id=users[uname].id,
                role_id=roles[rname].id,
            ))

        # ── 物料大类 ──
        cat = ItemCategory(code="GF", name="法兰")
        db.add(cat)
        db.flush()

        # ── 码段映射表 ──
        tbl_flange = CodingLookupTable(table_name="flange_type", label="法兰类型")
        db.add(tbl_flange)
        db.flush()
        for cv, dv, descv in [("WN", "对焊法兰", "法兰对焊"), ("SW", "承插焊法兰", None), ("TH", "螺纹法兰", None), ("SO", "平焊法兰", None)]:
            db.add(CodingLookupRow(table_id=tbl_flange.id, code_value=cv, display_value=dv, description_value=descv))

        tbl_seal = CodingLookupTable(table_name="seal_face", label="密封面")
        db.add(tbl_seal)
        db.flush()
        for cv, dv in [("RF", "突面"), ("FM", "凹面"), ("T", "榫面"), ("G", "槽面")]:
            db.add(CodingLookupRow(table_id=tbl_seal.id, code_value=cv, display_value=dv))

        tbl_material = CodingLookupTable(table_name="material", label="材料")
        db.add(tbl_material)
        db.flush()
        for cv, dv in [("H2", "A105"), ("A6", "A350 LF2 CL.1"), ("S4", "304"), ("S6", "316L")]:
            db.add(CodingLookupRow(table_id=tbl_material.id, code_value=cv, display_value=dv))

        # ── 编码规则 ──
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

        # ── 字段权限：哪个角色可编辑哪些属性 ──
        fp_data = [
            ("flange_type", "engineering"),
            ("dn", "engineering"),
            ("pressure", "engineering"),
            ("seal_face", "qc"),
            ("material", "purchase"),
        ]
        for attr_key, rname in fp_data:
            db.add(FieldPermission(
                category_id=cat.id, attr_key=attr_key,
                role_id=roles[rname].id, required=True,
            ))

        # ── 工作流流转规则 ──
        wf_data = [
            ("draft",              "engineering_done", "engineering"),
            ("engineering_done",   "qc_done",          "qc"),
            ("qc_done",            "warehouse_done",   "warehouse"),
            ("warehouse_done",     "purchase_done",    "purchase"),
            ("purchase_done",      "finance_done",     "finance"),
            ("finance_done",       "approved",         "finance"),
        ]
        for from_st, to_st, rname in wf_data:
            db.add(WorkflowTransition(
                category_id=cat.id,
                from_status=from_st, to_status=to_st,
                role_id=roles[rname].id,
            ))

        db.commit()
        logger.info("演示数据初始化完成")
        print("=" * 50)
        print("演示用户：")
        for uname, _, pwd, dname in users_data:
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
app.include_router(fp_router, prefix="/api")
app.include_router(router, prefix="/api")


@app.get("/health")
def health():
    return {"status": "ok", "app": "物料编码管理系统"}


# 静态文件服务 (前端 SPA)
static_dir = os.path.join(os.path.dirname(__file__), '..', 'static')
if os.path.exists(static_dir):
    app.mount('/assets', StaticFiles(directory=os.path.join(static_dir, 'assets')), name='assets')
    index_path = os.path.join(static_dir, 'index.html')

    @app.get('/{full_path:path}', include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith('api/') or full_path == 'health':
            from fastapi.responses import JSONResponse
            return JSONResponse({'error': 'Not found'}, status_code=404)
        if os.path.exists(index_path):
            return FileResponse(index_path, media_type='text/html')
        return JSONResponse({'error': 'Not found'}, status_code=404)
