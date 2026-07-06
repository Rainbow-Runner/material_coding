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
        .with_for_update()
        .all()
    )
    code = _build_code(segments, attrs, db, preview=False)

    # 保存自增段当前值
    for seg in segments:
        if seg.segment_type == "autonum":
            seg.next_number += 1
    return code


def build_rule_snapshot(category_id: int, db: Session) -> dict:
    """保存生成时的规则快照，后续属性流程不再跟踪编码规则变化。"""
    rule = db.query(CodingRule).filter(
        CodingRule.category_id == category_id,
        CodingRule.active == True,
    ).first()
    if not rule:
        return {}
    segments = (
        db.query(CodingRuleSegment)
        .filter(CodingRuleSegment.rule_id == rule.id)
        .order_by(CodingRuleSegment.seq)
        .all()
    )
    return {
        "rule_id": rule.id,
        "rule_name": rule.rule_name,
        "desc_separator": rule.desc_separator or "",
        "segments": [
            {
                "seq": s.seq,
                "segment_type": s.segment_type,
                "label": s.label,
                "fixed_value": s.fixed_value,
                "source_field": s.source_field,
                "lookup_table": s.lookup_table,
                "max_length": s.max_length,
                "pad_char": s.pad_char,
                "pad_position": s.pad_position,
                "auto_scope": s.auto_scope,
                "desc_seq": s.desc_seq,
                "desc_prefix": s.desc_prefix,
                "desc_suffix": s.desc_suffix,
            }
            for s in segments
        ],
    }


def _get_desc_for_lang(row: CodingLookupRow, lang: str) -> str:
    if lang == "en":
        return row.description_value_en or row.description_value or row.display_value
    return row.description_value or row.display_value


def preview_description(category_id: int, attrs: dict, db: Session, lang: str = "zh") -> str:
    rule = db.query(CodingRule).filter(
        CodingRule.category_id == category_id,
        CodingRule.active == True,
    ).first()
    if not rule:
        raise ValueError("物料大类未配置编码规则或规则未启用")

    segments = (
        db.query(CodingRuleSegment)
        .filter(CodingRuleSegment.rule_id == rule.id)
        .all()
    )
    return _build_description(segments, attrs, rule.desc_separator or "", db, lang)


def generate_description(category_id: int, attrs: dict, db: Session, lang: str = "zh") -> str:
    rule = db.query(CodingRule).filter(
        CodingRule.category_id == category_id,
        CodingRule.active == True,
    ).first()
    if not rule:
        raise ValueError("物料大类未配置编码规则或规则未启用")

    segments = (
        db.query(CodingRuleSegment)
        .filter(CodingRuleSegment.rule_id == rule.id)
        .all()
    )
    return _build_description(segments, attrs, rule.desc_separator or "", db, lang)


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


def _build_description(
    segments: list[CodingRuleSegment],
    attrs: dict,
    separator: str,
    db: Session,
    lang: str = "zh",
) -> str:
    ordered = [s for s in segments if s.desc_seq is not None]
    ordered.sort(key=lambda s: s.desc_seq)
    parts = []
    for seg in ordered:
        if seg.segment_type == "fixed":
            val = seg.fixed_value or ""
        elif seg.segment_type == "field":
            val = attrs.get(seg.source_field, "")
            val = str(val) if val is not None else ""
        elif seg.segment_type == "lookup":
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
            if row:
                val = _get_desc_for_lang(row, lang)
            else:
                val = "?"
        elif seg.segment_type == "autonum":
            val = str(seg.next_number).zfill(seg.max_length or 4)
        else:
            val = ""
        parts.append(seg.desc_prefix + val + seg.desc_suffix)
    return separator.join(parts)
