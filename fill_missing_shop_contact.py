#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""원본 heally/naviya에서 빠진 전화·코스를 다시 채운다. 둘 다 없으면 listed=false."""
from __future__ import annotations

import json
import re
from pathlib import Path

import import_heally_naviya_shops as imp

ROOT = Path(__file__).resolve().parent
CARD = ROOT / "js" / "shop-card-data.js"
SHOPS_JSON = ROOT / "shops.json"


def load_js(path: Path, prefix: str):
    text = path.read_text(encoding="utf-8")
    text = text.replace(prefix, "", 1).strip()
    if text.endswith(";"):
        text = text[:-1]
    return json.loads(text)


def has_phone(shop: dict) -> bool:
    return bool(imp.phone_digits(shop.get("phone") or ""))


def has_courses(shop: dict) -> bool:
    for block in shop.get("courses") or []:
        items = block.get("items") or block.get("courses") or []
        if items:
            return True
        if block.get("name") and (block.get("price") or block.get("duration")):
            return True
    return False


def first_course_price(courses: list) -> str:
    for block in courses or []:
        for item in block.get("items") or block.get("courses") or []:
            price = str(item.get("price") or "").strip()
            if price:
                return price if "~" in price else f"{price}~"
    return ""


def heally_phone_map() -> dict[str, str]:
    shops, phones = imp.load_heally()
    out = dict(phones)
    for code, raw in shops.items():
        if out.get(code):
            continue
        ph = imp.pick_heally_phone(raw)
        if ph:
            out[code] = ph
    return out


def heally_course_map() -> dict[str, list]:
    shops, _ = imp.load_heally()
    out = {}
    for code, raw in shops.items():
        courses = imp.heally_courses(raw.get("courses") or [])
        if courses:
            out[code] = courses
    return out


def naviya_maps(mod):
    path = ROOT / "naviya" / "b49_full.json"
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    by_id = {}
    by_core = {}
    by_phone = {}
    for raw in rows:
        nid = str(raw.get("id") or "")
        title = raw.get("title") or ""
        fields = raw.get("fields") or {}
        content = raw.get("content") or ""
        phone = str(fields.get("전화") or "").strip()
        name, region, dong = imp.parse_naviya_title(title)
        sections = mod.extract_sections(content)
        program = sections.get("program") or []
        courses = mod.parse_courses(program) if program else []
        if not courses:
            courses = mod.parse_courses(
                [ln.strip() for ln in content.splitlines() if ln.strip()]
            )
        by_id[nid] = {"phone": phone, "courses": courses, "name": name, "dong": dong}
        core = imp.core_name(name)
        if core:
            by_core.setdefault((core, dong), []).append(by_id[nid])
            by_core.setdefault((core, ""), []).append(by_id[nid])
        digits = imp.phone_digits(phone)
        if digits:
            by_phone[digits] = by_id[nid]
    return by_id, by_core, by_phone


def apply_courses(shop: dict, courses: list) -> bool:
    if not courses or has_courses(shop):
        return False
    shop["courses"] = courses
    price = first_course_price(courses)
    if price and (not shop.get("price") or shop.get("price") == "문의"):
        shop["price"] = price
        shop["memberPrice"] = price.rstrip("~")
        shop["priceLabel"] = shop["memberPrice"]
    return True


def main() -> None:
    shops = load_js(CARD, "window.shopCardData =")
    shops_doc = json.loads(SHOPS_JSON.read_text(encoding="utf-8"))
    mod = imp.load_card_mod()
    h_phones = heally_phone_map()
    h_courses = heally_course_map()
    n_by_id, n_by_core, n_by_phone = naviya_maps(mod)

    filled_phone = 0
    filled_course = 0
    hidden = 0

    for shop in shops:
        sid = str(shop.get("sourceId") or "")
        if sid.startswith("heally-"):
            code = sid.split("-", 1)[1]
            if not has_phone(shop) and h_phones.get(code):
                shop["phone"] = h_phones[code]
                filled_phone += 1
            if apply_courses(shop, h_courses.get(code) or []):
                filled_course += 1
            if not has_phone(shop):
                core = imp.core_name(shop.get("name") or "")
                dong = (shop.get("dong") or "").strip()
                hits = n_by_core.get((core, dong)) or n_by_core.get((core, "")) or []
                for hit in hits:
                    if hit.get("phone"):
                        shop["phone"] = hit["phone"]
                        filled_phone += 1
                        break
        elif sid.startswith("naviya-"):
            nid = sid.split("-", 1)[1]
            raw = n_by_id.get(nid) or {}
            if not has_phone(shop) and raw.get("phone"):
                shop["phone"] = raw["phone"]
                filled_phone += 1
            if apply_courses(shop, raw.get("courses") or []):
                filled_course += 1
        else:
            digits = imp.phone_digits(shop.get("phone") or "")
            hit = n_by_phone.get(digits) if digits else None
            if hit and apply_courses(shop, hit.get("courses") or []):
                filled_course += 1

        listed = has_phone(shop) and has_courses(shop)
        if listed:
            shop.pop("listed", None)
        else:
            shop["listed"] = False
            hidden += 1

    CARD.write_text(
        "window.shopCardData = " + json.dumps(shops, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )

    listed_map = {int(s["id"]): s.get("listed", True) is not False for s in shops}
    phone_map = {int(s["id"]): s.get("phone") or "" for s in shops}
    price_map = {int(s["id"]): s.get("price") or "" for s in shops}
    json_shops = shops_doc.get("shops") or []
    for row in json_shops:
        sid = int(row.get("id") or 0)
        if sid in phone_map:
            row["phone"] = phone_map[sid]
        if sid in price_map and price_map[sid]:
            row["price"] = price_map[sid]
        if sid in listed_map and not listed_map[sid]:
            row["listed"] = False
        else:
            row.pop("listed", None)
    SHOPS_JSON.write_text(json.dumps(shops_doc, ensure_ascii=False, indent=2), encoding="utf-8")

    no_p = sum(1 for s in shops if not has_phone(s))
    no_c = sum(1 for s in shops if not has_courses(s))
    print(
        f"[완료] 전화채움 {filled_phone}, 코스채움 {filled_course}, "
        f"남은 전화없음 {no_p}, 코스없음 {no_c}, 목록숨김 {hidden}/{len(shops)}"
    )


if __name__ == "__main__":
    main()
