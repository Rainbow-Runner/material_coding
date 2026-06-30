"""P0: Migrate ItemAttribute EAV table to JSONB column on items table."""
import os
import sys
sys.path.insert(0, os.path.dirname(__file__))

from sqlalchemy import create_engine, text
from app.database import DATABASE_URL

engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    # 1. Add JSONB column
    conn.execute(text("ALTER TABLE items ADD COLUMN IF NOT EXISTS attributes JSONB NOT NULL DEFAULT '{}'::jsonb"))
    # 2. Migrate existing data from item_attributes to items.attributes
    conn.execute(text("""
        UPDATE items i
        SET attributes = (
            SELECT COALESCE(jsonb_object_agg(ia.attr_key, ia.attr_value), '{}'::jsonb)
            FROM item_attributes ia
            WHERE ia.item_id = i.id
        )
    """))
    # 3. Drop old table
    conn.execute(text("DROP TABLE IF EXISTS item_attributes CASCADE"))
    conn.commit()
    print("Migration complete: item_attributes → items.attributes (JSONB)")
