from sqlalchemy.orm import Session
from app.models import CodingRule, CodingRuleSegment, CodingLookupRow


def preview_item_code(category_id: int, attrs: dict, db: Session) -> str:
    """预览编码（不影响流水号）"""
    rule = db.query(CodingRule).filter(
        CodingRule.category_id == category_id,
        CodingRule.active == True,
    ).first()
    if not rule:
        raise ValueError("物料大类未配置编码规则或规则未启用")

    segments = (
        db.query(CodingRuleSegment)
        .filter(CodingRuleSegment.rule_id == rule.id)
        .order_by(CodingRuleSegment.seq)
        .all()
    )
    return _build_code(segments, attrs, db, preview=True)


def generate_item_code(category_id: int, attrs: dict, db: Session) -> str:
    """生成编码并更新流水号"""
    rule = db.query(CodingRule).filter(
        CodingRule.category_id == category_id,
        CodingRule.active == True,
    ).first()
    if not rule:
        raise ValueError("物料大类未配置编码规则或规则未启用")

    segments = (
        db.query(CodingRuleSegment)
        .filter(CodingRuleSegment.rule_id == rule.id)
        .order_by(CodingRuleSegment.seq)
        .all()
    )
    code = _build_code(segments, attrs, db, preview=False)

    # 保存自增段当前值
    for seg in segments:
        if seg.segment_type == "autonum":
            seg.next_number += 1
    db.commit()

    return code


def _build_code(
    segments: list[CodingRuleSegment],
    attrs: dict,
    db: Session,
    preview: bool = False,
) -> str:
    parts = []
    for seg in segments:
        if seg.segment_type == "fixed":
            parts.append(seg.fixed_value or "")

        elif seg.segment_type == "field":
            val = attrs.get(seg.source_field, "")
            val = str(val) if val is not None else ""
            if seg.max_length and len(val) < seg.max_length:
                pad = seg.pad_char or "0"
                if seg.pad_position == "Left":
                    val = val.rjust(seg.max_length, pad)
                else:
                    val = val.ljust(seg.max_length, pad)
            parts.append(val)

        elif seg.segment_type == "lookup":
            # Try source_field first, fallback to label
            key = seg.source_field or seg.label or ""
            raw_val = attrs.get(key)
            row = None
            if raw_val:
                row = (
                    db.query(CodingLookupRow)
                    .filter(
                        CodingLookupRow.table.has(table_name=seg.lookup_table),
                        CodingLookupRow.display_value == raw_val,
                    )
                    .first()
                )
            parts.append(row.code_value if row else "XX")

        elif seg.segment_type == "autonum":
            num = seg.next_number if not preview else seg.next_number
            parts.append(str(num).zfill(seg.max_length or 4))

    return "".join(parts)
