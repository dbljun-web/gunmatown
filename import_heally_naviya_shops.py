#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""heally·naviya 업체 중 기존과 안 겹치는 곳만 shop-card-data / shops.json에 추가."""
from __future__ import annotations

import importlib.util
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CARD = ROOT / "js" / "shop-card-data.js"
SHOPS_JSON = ROOT / "shops.json"
HEALLY = ROOT / "heally"
NAVIYA = ROOT / "naviya" / "b49_full.json"
SIDO = {
    "서울",
    "부산",
    "대구",
    "인천",
    "광주",
    "대전",
    "울산",
    "세종",
    "경기",
    "강원",
    "충북",
    "충남",
    "전북",
    "전남",
    "경북",
    "경남",
    "제주",
    "전남광주",
}
SIDO_ALIAS = {
    "전남광주": "광주",
    "서울특별시": "서울",
    "부산광역시": "부산",
    "대구광역시": "대구",
    "인천광역시": "인천",
    "광주광역시": "광주",
    "대전광역시": "대전",
    "울산광역시": "울산",
    "세종특별자치시": "세종",
    "경기도": "경기",
    "강원특별자치도": "강원",
    "충청북도": "충북",
    "충청남도": "충남",
    "전북특별자치도": "전북",
    "전라남도": "전남",
    "경상북도": "경북",
    "경상남도": "경남",
    "제주특별자치도": "제주",
}
NATION = {
    "한국": "korea",
    "국내": "korea",
    "태국": "Thailand",
    "타이": "Thailand",
    "중국": "china",
    "일본": "japan",
    "러시아": "russia",
    "우크라이나": "ukraine",
}
CAT_SVC = [
    ("스웨디시", ["스웨디시", "스웨덴"]),
    ("아로마", ["아로마"]),
    ("타이마사지", ["타이", "태국"]),
    ("로미로미", ["로미로미"]),
    ("슈얼마사지", ["슈얼", "센슈얼"]),
    ("왁싱", ["왁싱"]),
    ("스파", ["스파"]),
    ("중국마사지", ["중국"]),
    ("경락", ["경락", "스포츠"]),
    ("발마사지", ["발마사지", "풋", "족욕"]),
    ("출장마사지", ["출장", "홈케어", "홈타이"]),
]


def load_card_mod():
    spec = importlib.util.spec_from_file_location(
        "cardbuild", ROOT / "js" / "_build_shop_card_data.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_js(path: Path, prefix: str):
    text = path.read_text(encoding="utf-8")
    text = text.replace(prefix, "", 1).strip()
    if text.endswith(";"):
        text = text[:-1]
    return json.loads(text)


def nk(s: str) -> str:
    return re.sub(r"[^가-힣A-Za-z0-9]", "", s or "").lower()


def pick_heally_phone(item: dict) -> str:
    ph = str(item.get("phone") or "").strip()
    if phone_digits(ph):
        return ph
    src = item.get("phone_source")
    kakao = item.get("kakao") if isinstance(item.get("kakao"), dict) else {}
    kt = ""
    if isinstance(src, dict):
        kt = str(src.get("kakao_tel") or "").strip()
        status = str(item.get("phone_status") or src.get("match_type") or "")
        if phone_digits(kt) and "다른상호" in status:
            kn = core_name(src.get("kakao_name") or "")
            nm = core_name(item.get("name") or "")
            if kn and nm and kn != nm and kn not in nm and nm not in kn:
                kt = ""
    if not kt and kakao:
        kt = str(kakao.get("kakao_tel") or "").strip()
    nt = str(item.get("naviya_tel") or "").strip()
    return kt or nt or ""


def phone_digits(s: str) -> str:
    d = re.sub(r"\D", "", s or "")
    if len(d) < 9:
        return ""
    return d[-11:] if len(d) > 11 else d


def addr_key(s: str) -> str:
    t = re.sub(r"\s+", "", s or "")
    t = re.sub(r"\(.*?\)", "", t)
    return t[:28]


def core_name(name: str) -> str:
    n = (name or "").strip()
    n = re.sub(
        r"^(서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주)[\s.]*",
        "",
        n,
    )
    n = re.sub(r"^[가-힣]+(?:시|구|군)[\s.]*", "", n)
    n = re.sub(r"^[가-힣0-9]+(?:동|읍|면|리|가|역)\s*", "", n)
    n = re.sub(r"1인샵", "", n)
    return nk(n)


def sido_of(text: str) -> str:
    t = text or ""
    for src, dst in SIDO_ALIAS.items():
        if src in t:
            return dst
    for s in SIDO:
        if s != "전남광주" and s in t:
            return s
    return ""


def dong_from_text(*parts: str) -> str:
    blob = " ".join(p for p in parts if p)
    m = re.search(r"([가-힣0-9]+(?:동|읍|면|가))", blob)
    return m.group(1) if m else ""


def district_from_text(*parts: str) -> str:
    blob = " ".join(p for p in parts if p)
    m = re.search(r"([가-힣]+(?:구|시|군))", blob)
    if m:
        val = m.group(1)
        if val not in ("광역시", "특별시", "자치시"):
            return val
    return ""


def won(n) -> str:
    try:
        v = int(n)
    except (TypeError, ValueError):
        s = re.sub(r"[^\d]", "", str(n or ""))
        v = int(s) if s else 0
    return f"{v:,}원" if v else ""


def services_from(blob: str, cats: list | None = None) -> list[str]:
    text = blob or ""
    if cats:
        text += " " + " ".join(str(c) for c in cats)
    out = []
    for label, keys in CAT_SVC:
        if any(k in text for k in keys):
            out.append(label)
    return list(dict.fromkeys(out))[:8] or ["마사지"]


def country_from(nations: list | None, blob: str = "") -> str:
    flags = []
    for n in nations or []:
        key = NATION.get(str(n).strip(), "")
        if key:
            flags.append(key)
    text = blob or ""
    for src, dst in NATION.items():
        if src in text:
            flags.append(dst)
    flags = list(dict.fromkeys(flags))
    return ",".join(flags) or "korea"


def is_outcall(name: str, address: str, blob: str = "") -> bool:
    t = f"{name} {address} {blob[:200]}"
    return bool(re.search(r"출장|홈케어|홈타이", t)) and (
        "전지역" in t or "전 지역" in t or name.startswith("출장") or "출장" in name
    )


def local_image(sido: str, district: str, code: str) -> str:
    if not (sido and district and code):
        return ""
    folder = HEALLY / sido / district / "photos" / code
    if not folder.exists():
        return ""
    files = list(folder.glob("*.webp")) + list(folder.glob("*.jpg")) + list(folder.glob("*.jpeg"))
    if not files:
        return ""
    files.sort(key=lambda p: p.stat().st_size, reverse=True)
    return files[0].relative_to(ROOT).as_posix()


class Index:
    def __init__(self):
        self.phone: set[str] = set()
        self.addr: set[str] = set()
        self.core_dong: set[tuple[str, str]] = set()
        self.core_gu: set[tuple[str, str]] = set()

    def add(self, shop: dict) -> None:
        ph = phone_digits(shop.get("phone") or "")
        if ph:
            self.phone.add(ph)
        ak = addr_key(shop.get("address") or "")
        if len(ak) >= 10:
            self.addr.add(ak)
        core = core_name(shop.get("name") or "")
        dong = (shop.get("dong") or "").strip()
        gu = (shop.get("district") or "").strip()
        if core and dong:
            self.core_dong.add((core, dong))
        if core and gu:
            self.core_gu.add((core, gu))

    def hit(self, shop: dict) -> str:
        ph = phone_digits(shop.get("phone") or "")
        if ph and ph in self.phone:
            return "phone"
        ak = addr_key(shop.get("address") or "")
        if len(ak) >= 12 and ak in self.addr:
            return "addr"
        core = core_name(shop.get("name") or "")
        dong = (shop.get("dong") or "").strip()
        gu = (shop.get("district") or "").strip()
        if core and dong and (core, dong) in self.core_dong:
            return "name+dong"
        if core and gu and (core, gu) in self.core_gu:
            return "name+gu"
        return ""


def load_heally() -> tuple[dict[str, dict], dict[str, str]]:
    shops: dict[str, dict] = {}
    phones: dict[str, str] = {}
    for path in HEALLY.rglob("*_full.json"):
        if path.parent.name in SIDO and path.name == f"{path.parent.name}_full.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, list):
            continue
        for item in data:
            if isinstance(item, dict) and item.get("code"):
                shops[item["code"]] = item
    for path in HEALLY.rglob("*_phone.json"):
        if path.parent.name in SIDO and path.name == f"{path.parent.name}_phone.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, list):
            continue
        for item in data:
            if not isinstance(item, dict) or not item.get("code"):
                continue
            ph = pick_heally_phone(item)
            if ph:
                phones[item["code"]] = ph
    return shops, phones


def heally_courses(raw: list) -> list[dict]:
    grouped: dict[str, list] = {}
    order: list[str] = []
    for row in raw or []:
        cat = str(row.get("카테고리") or "코스").strip() or "코스"
        dur = str(row.get("시간") or row.get("코스") or "").strip()
        price = won(row.get("주간회원") or row.get("야간회원") or row.get("주간비회원"))
        if not (dur or price):
            continue
        if cat not in grouped:
            grouped[cat] = []
            order.append(cat)
        grouped[cat].append(
            {
                "name": cat if "코스" in cat else f"{cat}",
                "duration": dur,
                "price": price,
                "description": str(row.get("설명") or "").strip(),
            }
        )
    return [{"category": k, "items": grouped[k]} for k in order]


def from_heally(raw: dict, phone: str, seq: int) -> dict | None:
    name = (raw.get("name") or "").strip()
    address = (raw.get("address") or raw.get("address1") or "").strip()
    if not name:
        return None
    sido = SIDO_ALIAS.get(raw.get("sido") or "", raw.get("sido") or "")
    if sido == "전남광주":
        sido = "광주"
    sido = sido or sido_of(address)
    district = (raw.get("district") or "").strip() or district_from_text(address)
    if "시 " in district:
        # 창원시 성산구 -> 성산구 as extra, keep 창원시 in district if that's how existing stores
        pass
    dong = dong_from_text(name, address, raw.get("card", {}).get("location") if isinstance(raw.get("card"), dict) else "")
    hours = re.sub(r"<[^>]+>", "", str(raw.get("hoursSummary") or "")).strip()
    cats = raw.get("categories") or []
    outcall = is_outcall(name, address, " ".join(str(c) for c in cats))
    if outcall:
        district, dong = district, dong
    courses = heally_courses(raw.get("courses") or [])
    member = ""
    original = ""
    card = raw.get("card") if isinstance(raw.get("card"), dict) else {}
    if card:
        member = won(card.get("currentPrice"))
        original = won(card.get("originalPrice"))
    if not member and courses:
        member = courses[0]["items"][0].get("price") or ""
    price = f"{member}~" if member and "~" not in member else (member or "문의")
    gps = raw.get("gps") if isinstance(raw.get("gps"), dict) else {}
    img = local_image(raw.get("sido") or sido, raw.get("district") or district, raw.get("code") or "")
    remote = [u for u in (raw.get("images") or []) if isinstance(u, str) and u.startswith("http")]
    if not img and remote:
        img = remote[0]
    images = ([img] if img else []) + [u for u in remote if u != img][:7]
    if not images:
        images = ["images/강남_강남역_강남클라스.jpg"]
        img = images[0]
    svc = services_from(name + " " + " ".join(str(c) for c in cats), cats)
    if outcall and "출장마사지" not in svc:
        svc.insert(0, "출장마사지")
    directions = (raw.get("direction") or "").strip()
    desc = f"{dong or district} {name}. {', '.join(svc[:4])}. {price}부터. {hours or '영업시간 문의'}."
    desc = re.sub(r"\s+", " ", desc).strip()
    detail = desc
    if directions:
        detail += f"\n\n【 오시는 길 】\n{directions}"
    if hours:
        detail += f"\n\n【 영업시간 】\n{hours}"
    rng = random.Random(seq * 17 + 3)
    shop = {
        "id": seq,
        "sourceId": f"heally-{raw.get('code')}",
        "name": name,
        "country": country_from(raw.get("managerNations"), name),
        "region": sido or "서울",
        "district": "" if outcall else district,
        "dong": "" if outcall else dong,
        "address": address,
        "detailAddress": address if outcall else (raw.get("address2") or ""),
        "phone": phone or "",
        "rating": round(rng.uniform(4.5, 4.9), 1),
        "reviewCount": int(raw.get("reviewCount") or 0) or rng.randint(12, 80),
        "price": price,
        "originalPrice": original,
        "memberPrice": member,
        "priceLabel": (
            f"기존가 : {original} 회원가 : {member}" if original and member else member
        ),
        "description": desc,
        "detailContent": detail,
        "directions": directions,
        "image": img,
        "images": images[:8],
        "alt": f"{sido} {district} {dong} {name} 마사지 업체 사진".replace("  ", " ").strip(),
        "services": svc,
        "operatingHours": hours or "상담 후 안내",
        "courses": courses,
        "staffInfo": str(raw.get("managerNationText") or "").strip(),
        "type": "출장마사지" if outcall else "마사지",
        "typeLabel": "힐링샵",
        "showHealingShop": True,
        "greeting": "",
        "file": f"shop/{seq}.html",
        "reviews": [],
        "imageAlts": [f"{sido} {district} {dong} {name} 마사지 업체 사진".replace("  ", " ").strip()],
        "_lat": gps.get("lat"),
        "_lng": gps.get("lng"),
    }
    return shop


def parse_naviya_title(title: str) -> tuple[str, str, str]:
    t = (title or "").strip()
    m = re.search(r"\[([^\]]+)\]", t)
    name = m.group(1).strip() if m else t.split()[0] if t else "업체"
    name = re.sub(r"[❣️❤♥♡★☆]+", "", name).strip()
    head = t.split("[")[0]
    bits = re.split(r"[.\s]+", head)
    region = sido_of(head)
    dong = ""
    for b in bits:
        if re.search(r"(동|읍|면|역|리)$", b) and len(b) <= 8:
            dong = b
            break
        if not region:
            region = sido_of(b) or SIDO_ALIAS.get(b, "")
    return name, region, dong


def from_naviya(raw: dict, mod, seq: int) -> dict | None:
    title = raw.get("title") or ""
    fields = raw.get("fields") or {}
    content = raw.get("content") or ""
    phone = fields.get("전화") or ""
    name, region, dong = parse_naviya_title(title)
    sections = mod.extract_sections(content)
    courses = mod.parse_courses(sections.get("program") or [])
    staff = mod.parse_staff(sections.get("staff") or [])
    directions = "\n".join(sections.get("way") or []).strip() or (fields.get("위치추정") or "")
    hours = ""
    if sections.get("hours"):
        hours = sections["hours"][0]
    address = ""
    for line in (sections.get("way") or []) + content.splitlines():
        line = line.strip()
        if re.search(r"(특별시|광역시|특별자치|서울|경기|부산|대구|인천|광주|대전|울산|세종|강원|충북|충남|전북|전남|경북|경남|제주).*(로|길|동|읍|면)", line):
            if 8 <= len(line) <= 80 and "예약" not in line:
                address = re.sub(r"\s+", " ", line)
                break
    if not address:
        address = fields.get("위치추정") or ""
    region = region or mod.parse_region(address or title)
    district, dong2 = mod.parse_district_dong(address)
    dong = dong or dong2
    outcall = mod.detect_outcall(title, address, content)
    svc = mod.detect_services(content, outcall)
    member = ""
    if courses and courses[0].get("items"):
        member = courses[0]["items"][0].get("price") or ""
    price = f"{member}~" if member and "~" not in member else (member or "문의")
    imgs = [u for u in (raw.get("images") or []) if isinstance(u, str) and u.startswith("http") and "bu_like" not in u]
    if not imgs:
        imgs = ["images/강남_강남역_강남클라스.jpg"]
    desc = f"{dong or district} {name}. {', '.join(svc[:4])}. {price}부터. {hours or '영업시간 문의'}."
    desc = re.sub(r"\s+", " ", desc).strip()
    detail = desc
    if directions:
        detail += f"\n\n【 오시는 길 】\n{directions}"
    if hours:
        detail += f"\n\n【 영업시간 】\n{hours}"
    rng = random.Random(seq * 19 + 5)
    if outcall:
        district, dong = "", ""
    return {
        "id": seq,
        "sourceId": f"naviya-{raw.get('id')}",
        "name": name,
        "country": mod.detect_country(content, title),
        "region": region or "서울",
        "district": district,
        "dong": dong,
        "address": address,
        "detailAddress": address if outcall else "",
        "phone": phone,
        "rating": round(rng.uniform(4.5, 4.9), 1),
        "reviewCount": rng.randint(10, 90),
        "price": price,
        "originalPrice": "",
        "memberPrice": member,
        "priceLabel": member,
        "description": desc,
        "detailContent": detail,
        "directions": directions,
        "image": imgs[0],
        "images": imgs[:8],
        "alt": f"{region} {district} {dong} {name} 마사지 업체 사진".replace("  ", " ").strip(),
        "services": svc,
        "operatingHours": hours or "상담 후 안내",
        "courses": courses,
        "staffInfo": staff,
        "type": "출장마사지" if outcall else "마사지",
        "typeLabel": "힐링샵",
        "showHealingShop": True,
        "greeting": "",
        "file": f"shop/{seq}.html",
        "reviews": [],
        "imageAlts": [f"{region} {district} {dong} {name} 마사지 업체 사진".replace("  ", " ").strip()],
        "_lat": None,
        "_lng": None,
    }


def slim_json(shop: dict) -> dict:
    row = {
        "id": shop["id"],
        "name": shop["name"],
        "address": shop.get("address") or "",
        "detailAddress": shop.get("detailAddress") or "",
        "phone": shop.get("phone") or "",
        "price": shop.get("price") or "",
        "operatingHours": shop.get("operatingHours") or "",
        "country": shop.get("country") or "",
        "type": shop.get("type") or "마사지",
        "region": shop.get("region") or "",
        "district": shop.get("district") or "",
        "dong": shop.get("dong") or "",
        "services": shop.get("services") or [],
        "image": shop.get("image") or "",
    }
    if shop.get("_lat") and shop.get("_lng"):
        row["lat"] = shop["_lat"]
        row["lng"] = shop["_lng"]
    return row


def strip_private(shop: dict) -> dict:
    shop = dict(shop)
    shop.pop("_lat", None)
    shop.pop("_lng", None)
    return shop


def main() -> None:
    random.seed(7)
    existing = load_js(CARD, "window.shopCardData =")
    shops_doc = json.loads(SHOPS_JSON.read_text(encoding="utf-8"))
    idx = Index()
    for s in existing:
        idx.add(s)
    start_id = max(int(s["id"]) for s in existing) + 1
    seq = start_id
    added: list[dict] = []
    skip = {"heally_dup": 0, "naviya_dup": 0, "heally_bad": 0, "naviya_bad": 0}

    print("heally 로드…")
    heally, phones = load_heally()
    print(f"heally {len(heally)}곳")
    for code, raw in heally.items():
        shop = from_heally(raw, phones.get(code) or raw.get("phone") or "", seq)
        if not shop:
            skip["heally_bad"] += 1
            continue
        why = idx.hit(shop)
        if why:
            skip["heally_dup"] += 1
            continue
        idx.add(shop)
        added.append(shop)
        seq += 1

    print("naviya 로드…")
    mod = load_card_mod()
    naviya = json.loads(NAVIYA.read_text(encoding="utf-8")) if NAVIYA.exists() else []
    for raw in naviya:
        shop = from_naviya(raw, mod, seq)
        if not shop or (not shop.get("phone") and not shop.get("address")):
            skip["naviya_bad"] += 1
            continue
        why = idx.hit(shop)
        if why:
            skip["naviya_dup"] += 1
            continue
        idx.add(shop)
        added.append(shop)
        seq += 1

    if not added:
        print("추가할 신규 업체 없음", skip)
        return

    all_shops = existing + [strip_private(s) for s in added]
    CARD.write_text(
        "window.shopCardData = " + json.dumps(all_shops, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )
    shops_doc["shops"] = (shops_doc.get("shops") or []) + [slim_json(s) for s in added]
    SHOPS_JSON.write_text(json.dumps(shops_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    heally_n = sum(1 for s in added if str(s["sourceId"]).startswith("heally-"))
    naviya_n = len(added) - heally_n
    print(
        f"[완료] 기존 {len(existing)} + 신규 {len(added)} (heally {heally_n}, naviya {naviya_n}) → 총 {len(all_shops)}"
    )
    print("건너뜀", skip)
    print(f"id {start_id} ~ {seq - 1}")


if __name__ == "__main__":
    main()
