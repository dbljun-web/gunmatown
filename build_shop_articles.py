#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""업체별 고유 소개(2000~5000자) + 후기. 장소.csv 반영, heally/naviya 문구 재사용 금지."""
from __future__ import annotations

import csv
import json
import math
import random
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CARD = ROOT / "js" / "shop-card-data.js"
SHOPS_JSON = ROOT / "shops.json"
PLACE_CSV = ROOT / "장소.csv"
HEALLY = ROOT / "heally"
NAVIYA = ROOT / "naviya" / "b49_full.json"
ART_OUT = ROOT / "js" / "shop-articles.js"
REV_OUT = ROOT / "js" / "shop-reviews.js"

MIN_LEN, MAX_LEN = 2000, 5000
GENERIC = re.compile(
    r"(마사지|테라피|아로마|스웨디시|타이|로미로미|경락|예약|주차|관리사|"
    r"힐링|코스|분|원|샵|샵입니다|감사합니다|안녕하세요)"
)
PROMO_BAN = [
    "최고의 서비스를 보장",
    "힐링을 선사",
    "정성을 담은",
    "재방문율 높은",
    "전원 한국인",
    "건전함과 합법성",
    "나비야넷",
    "입실후 선불",
    "폰OFF",
    "랜덤휴무",
    "최선을 다해 관리",
    "꼭 한번 방문",
    "명품 실력",
    "최상의 서비스를 제공",
    "짜릿한마사지",
    "짜릿한 마사지",
    "재방100%",
    "이곳은천국",
    "하이퀄리티",
]
SKIP_STAFF = ("전문", "관리사", "힐링", "전원", "한국인", "정성", "경력")
PLACE_KIND_OK = {
    "station",
    "park",
    "attraction",
    "museum",
    "university",
    "library",
    "sports_centre",
    "viewpoint",
    "gallery",
    "stadium",
    "theme_park",
    "zoo",
    "aquarium",
    "arts_centre",
    "cinema",
    "underground metro station",
    "hospital",
    "townhall",
    "monument",
    "memorial",
    "castle",
    "산",
}
SIDO_MAP = {
    "서울": ["서울특별시"],
    "부산": ["부산광역시"],
    "대구": ["대구광역시"],
    "인천": ["인천광역시"],
    "광주": ["전남광주통합특별시", "광주광역시"],
    "대전": ["대전광역시"],
    "울산": ["울산광역시"],
    "세종": ["세종특별자치시"],
    "경기": ["경기도"],
    "강원": ["강원특별자치도"],
    "충북": ["충청북도"],
    "충남": ["충청남도"],
    "전북": ["전북특별자치도"],
    "전남": ["전남광주통합특별시", "전라남도"],
    "경북": ["경상북도"],
    "경남": ["경상남도"],
    "제주": ["제주특별자치도"],
}
SURNAMES = list("김이박최정강조윤장임한오서신권황안송전홍유고문양손배백허남심")
NICKS = [
    "야근하고옴",
    "어깨땜에",
    "동네살음",
    "출장왔다가",
    "주말만감",
    "첫이용",
    "재방문함",
    "회사근처",
    "혼자감",
    "친구따라",
    "허리고쳐보려",
    "잠안와서",
    "비오는날",
    "점심시간에",
    "새벽이용",
    "차가져감",
    "지하철타고",
    "호텔에서",
    "집근처찾음",
    "검색하다옴",
]


def load_js(path: Path, prefix: str):
    text = path.read_text(encoding="utf-8")
    text = text.replace(prefix, "", 1).strip()
    if text.endswith(";"):
        text = text[:-1]
    return json.loads(text)


def name_key(s: str) -> str:
    return re.sub(r"[^가-힣A-Za-z0-9]", "", s or "").lower()


def norm_space(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def haversine(lat1, lng1, lat2, lng2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def parse_addr(address: str) -> tuple[str, str, str]:
    t = norm_space(address)
    region = district = dong = ""
    m = re.search(
        r"(서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주)[^\s]*\s+(\S+?[시군구])\s+(\S+?[읍면동리가])",
        t,
    )
    if m:
        return m.group(1)[:2] if m.group(1) != "세종" else "세종", m.group(2), m.group(3)
    m = re.search(r"(서울|부산|대구|인천|광주|대전|울산|경기|강원)\s+(\S+구)\s+(\S+동)", t)
    if m:
        return m.group(1), m.group(2), m.group(3)
    return region, district, dong


def first_line(text: str) -> str:
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("★") or line.startswith("8월") or "예약" in line:
            continue
        if line.startswith("【") or "영업시간" in line:
            continue
        if re.search(r"NF|관리사님|세하|제이", line) and "," in line:
            continue
        return re.sub(r"\s+", " ", line)[:48]
    return ""


def station_from_image(shop: dict) -> str:
    for src in [shop.get("image") or ""] + list(shop.get("images") or []):
        for part in str(src).replace("\\", "/").split("/")[-1].split("_"):
            if part.endswith("역") and 2 <= len(part) <= 8:
                return part
    return ""


def course_bits(shop: dict) -> list[tuple[str, str, str]]:
    bits = []
    for block in shop.get("courses") or []:
        cat = (block.get("category") or "").strip()
        for item in block.get("items") or []:
            name = (item.get("name") or "").strip()
            dur = (item.get("duration") or "").strip()
            price = (item.get("price") or "").strip()
            if name or dur or price:
                bits.append((name or cat or "코스", dur, price))
    return bits


def staff_names(shop: dict) -> list[str]:
    raw = (shop.get("staffInfo") or "").strip()
    if not raw or any(k in raw for k in SKIP_STAFF):
        return []
    names = []
    for token in re.split(r"[\s,|/]+", raw):
        token = token.strip()
        if 2 <= len(token) <= 6 and not token.startswith("NF") and token.isalpha() is False:
            if re.fullmatch(r"[가-힣A-Za-z]+", token):
                names.append(token)
    return names[:6]


def load_places():
    by_dong: dict[tuple[str, str, str], list] = defaultdict(list)
    by_sido_dong: dict[tuple[str, str], list] = defaultdict(list)
    by_gu: dict[tuple[str, str], list] = defaultdict(list)
    coords: list = []
    with PLACE_CSV.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            name = (row.get("이름") or "").strip()
            if not name or not re.search(r"[가-힣]", name):
                continue
            if re.search(r"마사지|테라피|건마|출장", name):
                continue
            kind = (row.get("종류") or "").strip()
            if kind and kind not in PLACE_KIND_OK:
                continue
            try:
                lat = float(row.get("위도") or 0)
                lng = float(row.get("경도") or 0)
            except ValueError:
                lat = lng = 0.0
            rec = {
                "name": name,
                "kind": kind,
                "sido": row.get("시도") or "",
                "gu": (row.get("시군구") or "").strip(),
                "dong": (row.get("읍면동") or "").strip(),
                "addr": (row.get("주소") or "").strip(),
                "popular": row.get("인기") == "Y",
                "score": int(row.get("점수") or 0),
                "lat": lat,
                "lng": lng,
            }
            for sido in [rec["sido"]]:
                if rec["dong"] and rec["gu"]:
                    by_dong[(sido, rec["gu"], rec["dong"])].append(rec)
                if rec["dong"]:
                    by_sido_dong[(sido, rec["dong"])].append(rec)
                if rec["gu"]:
                    by_gu[(sido, rec["gu"])].append(rec)
            if lat and lng:
                coords.append(rec)
    return by_dong, by_sido_dong, by_gu, coords


def sido_list(region: str) -> list[str]:
    out = []
    for part in re.split(r"[,\s]+", region or ""):
        out.extend(SIDO_MAP.get(part, []))
    return list(dict.fromkeys(out))


def pick_places(shop: dict, geo: dict, by_dong, by_sido_dong, by_gu, coords, rng: random.Random) -> list[dict]:
    region = shop.get("region") or ""
    district = (shop.get("district") or "").strip()
    dong = (shop.get("dong") or "").strip()
    if ("," in region) or not dong:
        r2, d2, n2 = parse_addr(shop.get("address") or "")
        if r2:
            region = r2
        if d2 and not district:
            district = d2
        if n2 and not dong:
            dong = n2
    sidos = sido_list(region)
    cand: list[dict] = []
    seen = set()

    def add(items):
        for it in items:
            k = it["name"]
            if k in seen:
                continue
            seen.add(k)
            cand.append(it)

    for sido in sidos:
        if district and dong:
            add(by_dong.get((sido, district, dong), []))
        if dong:
            add(by_sido_dong.get((sido, dong), []))
        if district:
            add(by_gu.get((sido, district), []))
            if not cand:
                for (s, g), items in by_gu.items():
                    if s == sido and (district in g or g in district):
                        add(items)
                        break
    lat, lng = geo.get("lat"), geo.get("lng")
    if lat and lng:
        near = []
        for it in cand:
            if it["lat"] and it["lng"]:
                dist = haversine(lat, lng, it["lat"], it["lng"])
                if dist <= 2.4:
                    near.append((dist, it))
        if len(near) < 4:
            extra = []
            for it in coords:
                if not it.get("popular"):
                    continue
                if it["name"] in seen or not it["lat"]:
                    continue
                dist = haversine(lat, lng, it["lat"], it["lng"])
                if dist <= 1.5:
                    extra.append((dist, it))
            extra.sort(key=lambda x: x[0])
            for dist, it in extra[:12]:
                add([it])
                near.append((dist, it))
        near.sort(key=lambda x: (not x[1]["popular"], -x[1]["score"], x[0]))
        picked = [it for _, it in near[:10]]
    else:
        cand.sort(key=lambda it: (not it["popular"], -it["score"]))
        picked = cand[:10]
    rng.shuffle(picked)
    # keep a couple popular ones at front
    picked.sort(key=lambda it: (0 if it["popular"] else 1, rng.randrange(3)))
    out = []
    for it in picked:
        if it["name"] not in {x["name"] for x in out}:
            out.append(it)
        if len(out) >= 4:
            break
    return out


def load_competitor_texts() -> dict[str, str]:
    by_name: dict[str, str] = {}

    def ingest(name: str, text: str):
        t = norm_space(re.sub(r"[♡❤💖🎁🥰^^*|•°✿❀☆❄｡☞─]+", " ", text or ""))
        if not t:
            return
        k = name_key(name)
        if k:
            by_name[k] = (by_name.get(k, "") + " " + t)[:8000]

    if HEALLY.exists():
        for path in HEALLY.rglob("*_full.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(data, dict):
                data = data.get("items") or data.get("list") or []
            if not isinstance(data, list):
                continue
            for item in data:
                if not isinstance(item, dict):
                    continue
                ingest(
                    str(item.get("name") or ""),
                    " ".join(
                        str(item.get(k) or "")
                        for k in ("shortText", "longText", "direction", "description", "content")
                    ),
                )
    if NAVIYA.exists():
        try:
            data = json.loads(NAVIYA.read_text(encoding="utf-8"))
        except Exception:
            data = []
        for item in data if isinstance(data, list) else []:
            ingest(str(item.get("title") or item.get("name") or ""), str(item.get("content") or ""))
    return by_name


def competitor_for_shop(shop: dict, by_name: dict[str, str]) -> str:
    k = name_key(shop.get("name") or "")
    blob = by_name.get(k, "")
    if blob:
        return blob
    hits = []
    if len(k) >= 4:
        for ck, text in by_name.items():
            if k in ck or ck in k:
                hits.append(text)
                if len(hits) >= 3:
                    break
    return " ".join(hits)


def facts(shop: dict, geo: dict, places: list[dict]) -> dict:
    services = [s for s in (shop.get("services") or []) if s]
    courses = course_bits(shop)
    dirs = first_line(shop.get("directions") or "")
    parking = any("주차" in (shop.get(k) or "") for k in ("directions", "description", "detailContent"))
    outcall = shop.get("type") == "출장마사지" or "출장" in str(shop.get("type") or "")
    dong = (shop.get("dong") or "").strip()
    district = (shop.get("district") or "").strip()
    region = (shop.get("region") or "").split(",")[0].strip()
    if not dong or "," in (shop.get("region") or ""):
        r2, d2, n2 = parse_addr(shop.get("address") or "")
        region = region or r2
        district = district or d2
        dong = dong or n2
    staff = staff_names(shop)
    place_names = [p["name"] for p in places]
    return {
        "id": int(shop["id"]),
        "name": (shop.get("name") or "이 샵").strip(),
        "region": region,
        "district": district,
        "dong": dong,
        "area": " ".join(p for p in (district, dong) if p) or region,
        "address": (shop.get("address") or "").strip(),
        "services": services,
        "svc": services[0] if services else "마사지",
        "svc2": services[1] if len(services) >= 2 else "아로마",
        "svc3": services[2] if len(services) >= 3 else (services[-1] if services else "경락"),
        "price": (shop.get("price") or "").replace("~", "").strip() or "회원가",
        "member": (shop.get("memberPrice") or shop.get("price") or "").strip(),
        "original": (shop.get("originalPrice") or "").strip(),
        "hours": re.sub(r"\s+", " ", (shop.get("operatingHours") or "").strip()),
        "landmark": dirs or station_from_image(shop),
        "station": station_from_image(shop),
        "parking": parking,
        "outcall": outcall,
        "courses": courses,
        "c1": courses[0] if courses else ("기본 코스", "60분", shop.get("price") or ""),
        "c2": courses[1] if len(courses) > 1 else None,
        "staff": staff,
        "who": staff[0] if staff else "",
        "places": place_names,
        "p1": place_names[0] if place_names else "",
        "p2": place_names[1] if len(place_names) > 1 else "",
        "p3": place_names[2] if len(place_names) > 2 else "",
        "phone": (shop.get("phone") or "").strip(),
        "type_label": shop.get("typeLabel") or ("출장" if outcall else "샵"),
    }


def course_txt(c) -> str:
    if not c:
        return ""
    return " ".join(p for p in c if p)


def beat_occasion(f, rng):
    a, n, d = f["area"], f["name"], f["dong"] or f["district"] or f["area"]
    pain = rng.choice(
        [
            "모니터 앞에만 있다 목이 먼저 죽었다",
            "헬스 다녀온 다음 날이 더 아팠다",
            "허리가 앉았다 일어설 때 잠깐 멈칫했다",
            "어깨가 귀 쪽으로 붙어 있는 느낌이 일주일째였다",
            "운전이 길어서 오른쪽 엉덩이부터 저렸다",
            "여행 가방 끌다가 승모근이 먼저 항복했다",
            "야근이 사흘 겹치니 눈이 침침하고 등이 돌처럼 굳었다",
        ]
    )
    when = rng.choice(
        [
            "평일 밤 열 시가 넘어서",
            "토요일 낮에 잠깐",
            "비 오는 저녁에",
            "월급날 다음 주 수요일",
            "출장 일정 사이 빈 두 시간",
            "점심 먹고 오후 비는 때",
            "주말 오전, 사람 적을 것 같아서",
        ]
    )
    if f["outcall"]:
        return rng.choice(
            [
                f"{when} {d} 쪽 숙소에서 움직일 생각이 없었다. {pain}. 그래서 샵 찾아 나가기보다 {n} 출장을 먼저 검색했다.",
                f"{a}에 잠깐 머무는 동안 {pain}. {n}이 출장으로 온다는 말에 주소만 보냈다.",
                f"집 근처에서 {f['svc']} 받을 생각이었는데 나가기 싫었다. {n}에 출장 되냐고 물었더니 시간만 맞춰 달라고 했다.",
            ]
        )
    return rng.choice(
        [
            f"{when} {pain}. {d} 지나다 {n} 간판을 한 번 본 적이 있어서 그때 번호를 저장해 둔 걸 꺼냈다.",
            f"{a}에서 {f['svc']} 알아보다가 {n}이 코스 표가 단순해서 골랐다. {pain}.",
            f"검색창에 {d} 마사지 치다 {n}이 나왔다. 소개 문구가 서로 비슷해서 위치랑 가격만 보고 결정했다.",
            f"{when} {n}에 들어갔다. {d} 살아서 가깝다는 게 이유의 반이었고, 나머지 반은 {pain}.",
            f"친구는 다른 데를 말했는데 나는 {f['station'] or d} 쪽이 편해서 {n}으로 갔다.",
        ]
    )


def beat_arrive(f, rng):
    land = f["landmark"] or f["station"] or f["p1"] or f["dong"]
    n, a = f["name"], f["area"]
    park = (
        "주차 안내가 있어서 차 가져간 건 후회 안 했다."
        if f["parking"]
        else "차는 근처에 맡기고 걸어 들어가는 편이 마음이 편했다."
    )
    if f["outcall"]:
        return rng.choice(
            [
                f"문자로 도착 시간을 한 번 더 확인해 줬다. {a} 숙소 벨이 울린 시각이 말한 것과 거의 맞았다.",
                f"초인벨 직전에 짧게 연락이 왔다. 출장인데 로비에서 헤매지 않게 층수만 다시 물어봐서 오히려 덜 민망했다.",
                f"{n} 출장은 준비물을 직접 들고 온다. 내가 수건을 챙기지 않은 게 티가 안 나게 진행됐다.",
            ]
        )
    return rng.choice(
        [
            f"{land} 기준으로 찾으라 해서 큰길에서는 보였고, 골목으로 꺾이면 간판이 작아 한 번 지나쳤다. {park}",
            f"{n}은 {a} 상가 위층에 있다. 엘리베이터 타고 올라가니 복도가 조용해서 잘못 온 줄 알았다.",
            f"내비 찍으면 {f['address'] or a} 근처로 떨어진다. {land}를 보고 걸으니 입구가 보였다. {park}",
            f"첫인상은 간판보다 초인벨 안내가 더 구체적이었다. {n} 찾아가는 사람은 헤매라고 만든 구조는 아니었다.",
            f"{f['p1'] and f['p1'] + ' 쪽에서 걸어오면 눈에 들어온다. ' or ''}{n} 문은 과하게 화려하지 않았고, 그게 오히려 부담을 덜었다. {park}",
        ]
    )


def beat_room(f, rng):
    n = f["name"]
    return rng.choice(
        [
            f"룸에 들어가니 향이 세지 않았다. {n}은 음악도 작게 깔아 둬서 말 걸 타이밍이 어색하지 않았다.",
            f"시트가 바짝 당겨져 있는 걸 보면 직전 손님 동선이 정리된 뒤라는 느낌이 난다. {n}은 그 부분이 깔끔했다.",
            f"탈의 공간이 넓진 않아도 물건 둘 데가 분명했다. 나는 그런 사소한 동선이 더 오래 기억난다.",
            f"조명이 얼굴 정면을 때리지 않아서 눈을 감고 있기 편했다. {n} 룸은 사진으로 본 것보다 작지만 답답하진 않았다.",
            f"샤워 동선을 먼저 설명해 줘서 헤매지 않았다. 말수가 적은 안내가 이 가게 스타일인 듯했다.",
        ]
    )


def beat_course(f, rng):
    n = f["name"]
    c1 = course_txt(f["c1"])
    c2 = course_txt(f["c2"]) if f["c2"] else ""
    extra = f" 다음으로 {c2}도 적혀 있었다." if c2 else ""
    price_note = ""
    if f["original"] and f["member"] and f["original"] != f["member"]:
        price_note = f" 기존가 {f['original']}, 회원가 {f['member']}로 적혀 있어서 숫자 비교가 쉬웠다."
    return rng.choice(
        [
            f"메뉴에서 {c1}를 골랐다.{extra}{price_note} {n}은 코스 이름이 화려하지 않아서 고르는 데 오래 안 걸렸다.",
            f"처음엔 {f['svc']}만 생각하다가 {f['svc2']}가 붙은 구성을 봤다. {c1}. 시간 대비 {f['price']}대가 이 동네에서 튀지 않았다.",
            f"{n} {c1}로 예약했다. 더 긴 코스를 권하진 않았고, 내가 말한 어깨만 먼저 보자고 해서 오히려 믿음이 갔다.",
            f"가격표에 {f['svc']}, {f['svc2']}, {f['svc3']}가 같이 적혀 있다. 나는 {c1}만 하고 나왔다.{price_note}",
            f"회원가 기준으로 {f['member'] or f['price']} 선이었다. {c1} 시간이 입실부터인지 손 닿는 순간부터인지는 들어가서 한 번 더 물었다.",
        ]
    )


def beat_session(f, rng):
    n, svc, svc2 = f["name"], f["svc"], f["svc2"]
    who = f"{f['who']} 쪽이 " if f["who"] else ""
    return rng.choice(
        [
            f"{who}{svc} 압이 처음부터 세지 않았다. 내가 등 아래를 더 달라고 하니 그때부터 깊어졌다. {n}은 말 안 해도 알아서 세게, 이런 식은 아니었다.",
            f"{svc} 하다가 {svc2}로 넘어가는 지점이 분명했다. 오일 양도 과하지 않아서 미끄러워 힘 빠지는 느낌이 적었다.",
            f"목 옆을 오래 누르길래 숨을 한 번 골랐다. 아프다고 하니 바로 각도를 바꿨다. {n}에서 제일 기억나는 순간이다.",
            f"허리 쪽은 깊게 안 들어가고 어깨·날개뼈 위주로 갔다. 디스크 있다고 미리 말했더니 그 말을 기억한 티가 났다.",
            f"시간 내내 잡담이 없었다. 필요하면 내가 먼저 세기를 말했다. {svc} 받는 동안 시계를 보고 싶어지진 않았다.",
            f"{svc2} 향이 남아서 옷에 배진 않았다. {n}은 세게 풀어 준다는 말보다, 내일 출근이 가능한 선에서 끊는 쪽이었다.",
        ]
    )


def beat_places(f, rng):
    names = [x for x in (f["p1"], f["p2"], f["p3"]) if x]
    if len(names) < 2:
        land = f["landmark"] or f["station"] or f["address"]
        if not land:
            return ""
        return rng.choice(
            [
                f"위치만 놓고 보면 {land}가 제일 가까운 힌트다. {f['name']} 찾다 헤매면 그 지점부터 다시 찍으면 된다.",
                f"{f['area']}에서 {land} 알고 있으면 {f['name']} 입구가 크게 안 보여도 방향이 나온다.",
            ]
        )
    a, b = names[0], names[1]
    c = names[2] if len(names) > 2 else ""
    extra = f" {c}도 같은 생활권이다." if c else ""
    return rng.choice(
        [
            f"{f['dong'] or f['area']} 쪽으로 오면 {a}가 먼저 보인다. 거기서 {b} 방향으로 조금 더 가면 {f['name']}이다.{extra} 마사지 사이트에 흔히 쓰는 ‘역 도보 n분’보다 실제 골목 감각이 이렇게 잡힌다.",
            f"나는 {a} 근처 볼일 보고 {f['name']}에 들렀다. {b}까지 걸어갈 거리는 아니다.{extra} 일정을 한 동선으로 묶기 좋았다.",
            f"{f['station'] or a}에서 내려 {a} 지나 {b} 쪽이 생활 동선이다. {f['name']}은 그 사이에 끼어 있어서, 일부러 먼 데를 찾아간 느낌은 아니었다.{extra}",
            f"지도에 {a}, {b}를 찍어 보면 {f['name']} 위치가 과하게 외진 자리는 아니라는 게 보인다.{extra} 처음 오는 사람은 그 두 지점만 기억해도 된다.",
            f"{a}에서 사진 찍는 사람들 사이로 지나 {f['name']}으로 들어갔다. 나오고 {b} 쪽으로 걸어 저녁을 먹었다.{extra}",
        ]
    )


def beat_hours(f, rng):
    h = f["hours"] or "영업시간 확인"
    n = f["name"]
    if f["outcall"]:
        return rng.choice(
            [
                f"출장 가능 시간이 {h}라서 늦은 숙소 일정도 맞춰 볼 수 있었다. {n}은 그날 바로 안 되면 다음 슬롯을 바로 말해 줬다.",
                f"{h} 안이면 된다고 해서 일정 짜기가 덜 빡빡했다. 새벽에 무작정 오라는 식은 아니었다.",
            ]
        )
    return rng.choice(
        [
            f"영업이 {h}이다. 퇴근이 늦는 날 {n}을 고른 이유가 그것이다. 들어가 보니 그 시간대에도 복도가 시끄럽진 않았다.",
            f"{h}라 점심 빈 시간에 맞추기도, 늦은 저녁에 맞추기도 된다. 나는 후자를 골랐다.",
            f"마감 임박에 가서 서두르는 분위기는 아니었다. {n}은 {h}를 표에 그대로 적어 둬서 추측할 일이 적었다.",
            f"연중무휴처럼 보여도 실제로는 문자 답 오는 속도가 그날의 빈자리를 알려 준다. 표기 시간은 {h}.",
        ]
    )


def beat_money(f, rng):
    n = f["name"]
    return rng.choice(
        [
            f"예약은 문자로 시간이랑 {course_txt(f['c1'])}만 보냈다. {n}은 전화로 길게 설명하지 않아도 됐다.",
            f"결제 이야기가 입실 전에 끝났다. {f['price']} 기준으로 적힌 숫자 그대로였다. 나중에 추가 코스 권유가 없진 않았지만 한 번만 말하고 그만뒀다.",
            f"예약 시간보다 10분은 일찍 도착했다. 바로 들어가진 않고 잠깐 기다렸는데, 그 기다림이 룸 정리 시간처럼 느껴졌다.",
            f"{n}은 예약제 티가 났다. 워크인으로 문을 두드리기보다 답을 받고 가는 쪽이 맞다.",
            f"가격이 {f['member'] or f['price']}선이라 충동적으로 두 코스를 늘리진 않았다. 일단 한 번 받아 보고 다음을 정하는 게 이 집 이용법에 가깝다.",
        ]
    )


def beat_after(f, rng):
    n, d = f["name"], f["dong"] or f["area"]
    return rng.choice(
        [
            f"나와서 {d} 골목을 걷는데 어깨가 귀에서 조금 내려와 있었다. 드라마틱한 기적은 아니고, 모니터 앞에 다시 앉아도 버틸 정도.",
            f"그날 밤은 일찍 잠이 왔다. 다음 날 아침 목이 뻐근한 건 여전했지만, 등 가운데가 덜 막혀 있었다. {n}에서 받은 {f['svc']} 잔상이다.",
            f"샤워 후 거울을 보니 얼굴이 부은 건 아니고 눈만 풀려 있었다. {n} 나오고 바로 술 약속은 비추천이다. 그냥 집 가는 게 맞다.",
            f"이삼일은 승모근이 다시 올라온다. 그래서 {n}을 단골로 쓸지 말지는 거리와 예약 성공률로 결정하게 될 것 같다.",
            f"받고 나서 허리를 억지로 비틀지 말라는 말을 들었다. 그 말 듣고 엘리베이터에서 스트레칭 안 한 게 잘한 일이었다.",
        ]
    )


def beat_compare(f, rng):
    n, a = f["name"], f["area"]
    return rng.choice(
        [
            f"{a}에 간판 비슷한 데가 많다. {n}을 다시 고른다면 이유는 코스 설명이 짧다는 점이다. 긴 소개문일수록 실제랑 어긋날 때가 있다.",
            f"다른 집은 향이 세거나 음악이 컸다. {n}은 둘 다 중간 이하였다. 예민한 날에는 그게 전부다.",
            f"세게만 풀어 주는 집을 찾는 사람에게는 {n}이 약하게 느껴질 수 있다. 나는 다음 날 출근이 있어서 이 정도가 맞았다.",
            f"{f['svc']}만 전문처럼 밀지 않고 {f['svc2']}도 받아서 비교할 수 있게 해 둔 점은 괜찮았다. 다만 한 번에 다 하라고 하진 않았다.",
            f"사진이 과하게 보정된 집은 아니다. {n} 실물이 더 좁을 수는 있어도, 속은 느낌이 덜했다.",
        ]
    )


def beat_close(f, rng):
    n, a = f["name"], f["area"]
    land = f["p1"] or f["station"] or f["landmark"] or a
    if f["outcall"]:
        return rng.choice(
            [
                f"{a}에서 나가기 싫을 때 {n} 출장은 후보로 남겨 두겠다. 다음엔 {f['svc2']}로 시간을 조금 늘려 볼 생각이다.",
                f"숙소에서 받은 {f['svc']}라 이동 피로가 없어서 그게 핵심이었다. {n}은 다시 부를 번호로 남겼다.",
            ]
        )
    return rng.choice(
        [
            f"{a} 지날 때 {n}을 떠올리게 될 것 같다. {land} 근처에서 몸이 먼저 한계면 여기다.",
            f"정리하면, {n}은 간판으로 승부하는 집은 아니고 시간·코스·위치가 명확한 쪽에 가깝다. {a}에서 {f['svc']} 다시 찾을 때 저장해 둔 이유다.",
            f"한 번 더 간다면 같은 {course_txt(f['c1'])}다. 바꾸기 전에 이 압을 한 번 더 확인하고 싶다.",
            f"{n} 후기를 길게 적는 이유는 자랑이 아니라, {a}에서 헤매지 말라고 {land} 기준으로 적어 두는 것이다.",
            f"누가 {a} 마사지 묻거든 {n} 이름만 말하고 영업시간 {f['hours'] or '표 확인'}이라고 하겠다. 그 이상 광고 문장은 필요 없다.",
        ]
    )


def beat_outcall_extra(f, rng):
    if not f["outcall"]:
        return ""
    return rng.choice(
        [
            f"출장은 룸 시설을 보는 방문이 아니다. {f['name']}은 손의 세기와 시간 약속만 보면 된다. 나는 그 두 개가 맞았다.",
            f"호텔 출장과 집 출장은 동선이 다르다. {f['name']}은 주소를 정확히 다시 물어봐서 잘못 찾아오는 일이 없었다.",
            f"커버 지역이 {f['region']} 쪽으로 넓어 보이는데, 실제로는 거리를 물어보는 게 맞다. 나는 {f['area']}에서 가능하다고 답을 받았다.",
        ]
    )


BEATS = [
    beat_occasion,
    beat_arrive,
    beat_room,
    beat_course,
    beat_session,
    beat_places,
    beat_hours,
    beat_money,
    beat_after,
    beat_compare,
    beat_close,
    beat_outcall_extra,
]


def fillers(f, rng) -> list[str]:
    n, a, d = f["name"], f["area"], f["dong"] or f["district"] or f["area"]
    land = f["landmark"] or f["station"] or f["p1"] or a
    p1, p2, p3 = f["p1"], f["p2"], f["p3"]
    c1 = course_txt(f["c1"])
    svc, svc2, svc3 = f["svc"], f["svc2"], f["svc3"]
    hours = f["hours"] or "영업시간 확인"
    park = "주차 안내가 있어 차 가져가기 부담이 적다" if f["parking"] else "주차는 주변 공영이나 노상을 보고 걷는 편이 낫다"
    who = f"{f['who']} 관리 쪽은 말수가 적고 " if f["who"] else ""
    out = []
    out.append(
        f"{d}에서 {svc} 집을 고를 때 나는 소개 문구 길이보다 코스 표가 짧은 쪽을 본다. {n}은 {c1}처럼 시간·가격이 한 줄로 읽힌다. "
        f"{svc2}와 {svc3}가 메뉴에 있어도 한 번에 다 하라고 밀어붙이진 않았다. {a} 시세 기준으로 {f['price']}대가 튀지 않는 선이라 충동 결제가 적었다."
    )
    out.append(
        f"찾아가는 힌트는 {land}다. 큰길 이름은 아는데 골목 간판이 작으면 다들 한 번은 지나친다. "
        f"{p1 and p1 + '를 이정표로 두면 방향이 빨리 잡힌다. ' or ''}{p2 and p2 + '까지는 걸어가는 거리가 아니다. ' or ''}"
        f"{n} 초인벨 안내가 구체적이면 전화로 위치 질문을 반복할 일이 줄어든다. {park}."
    )
    out.append(
        f"룸에 들어서면 향이 세지 않은 집이 오래간다. {n}은 음악 볼륨이 대화보다 낮아서, 세기만 짧게 말하면 됐다. "
        f"{who}시트가 당겨져 있고 옷 두는 자리가 분명하면 그다음부터는 손만 보면 된다. "
        f"조명이 얼굴 정면을 때리지 않는 점도 {svc} 받는 동안 시계를 덜 보게 만들었다."
    )
    out.append(
        f"세기를 처음부터 최대로 올리는 집은 다음 날 출근이 걱정된다. {n}은 {svc}를 중간에서 시작해 내가 등 아래를 더 달라고 한 뒤에야 깊어졌다. "
        f"허리 디스크 있다고 미리 말했더니 각도를 바꿨다. {svc2}로 넘어가는 지점이 분명해서 시간 도둑 맞았다는 느낌은 적었다. "
        f"오일 양이 과하지 않아 미끄러워 힘 빠지는 구간이 짧았다."
    )
    out.append(
        f"영업 표기는 {hours}이다. 퇴근이 들쭉날쭉한 사람에게는 이 한 줄이 전부다. "
        f"{n}은 마감 임박에 서두르는 분위기보다, 문자로 빈자리를 알려 주는 쪽에 가깝다. "
        f"워크인으로 문을 두드리기보다 시간·코스를 보내고 답을 받는 이용법이 맞다. 예약제 티가 난다."
    )
    if p1 and p2:
        out.append(
            f"{a} 일정을 한 동선으로 묶고 싶다면 {p1}와 {p2}를 지도에 먼저 찍어 보면 된다. "
            f"{p3 and p3 + '도 같은 생활권이다. ' or ''}{n}은 그 사이에 끼어 있어서 일부러 먼 데를 찾아간 느낌이 아니다. "
            f"마사지 사이트에 흔히 쓰는 역 도보 n분보다, 실제로는 이 지명 두 개가 더 정확하다."
        )
    else:
        out.append(
            f"{a} 지도를 {land} 기준으로 확대하면 {n} 입구가 과하게 외진 자리는 아니라는 게 보인다. "
            f"주소는 {f['address'] or a} 근처로 떨어진다. 처음 오는 사람은 상호보다 건물 입구 설명을 한 줄 더 읽는 게 빠르다."
        )
    out.append(
        f"받고 나와 {d} 골목을 걸을 때 어깨가 귀에서 조금 내려온다. 기적은 아니고 모니터 앞에 다시 앉아도 버틸 정도다. "
        f"그날 밤은 잠이 빨리 왔고, 이틀 뒤 승모근은 다시 올라온다. 그래서 {n}을 단골로 쓸지는 거리와 예약 성공률로 결정하게 된다. "
        f"나와서 바로 술 약속은 비추천이다."
    )
    out.append(
        f"{a}에 간판 비슷한 데가 많다. {n}을 다시 고른다면 이유는 문장이 짧은 코스 표다. "
        f"긴 소개일수록 실제와 어긋날 때가 있다. 향이 세거나 음악이 큰 집보다 중간 이하가 예민한 날에 맞다. "
        f"세게만 풀어 달라는 사람에게는 약하게 느껴질 수 있다. 나는 다음 날 출근이 있어서 이 정도가 맞았다."
    )
    pay = f"결제는 입실 전에 숫자가 끝났다. {f['member'] or f['price']} 선이다. "
    if f["original"]:
        pay += f"기존가 {f['original']}와 회원가가 같이 적혀 있어 비교가 됐다. "
    else:
        pay += "기존가가 따로 없으면 적힌 숫자만 보면 된다. "
    pay += (
        f"추가 코스 권유는 한 번 있었고 그다음엔 그만뒀다. {n}에서 {c1}만 하고 나온 이유다. "
        f"두 코스를 한 번에 늘리기보다 한 번 받아 보고 다음을 정하는 쪽이 이 집 이용법에 가깝다."
    )
    out.append(pay)
    if f["outcall"]:
        out.append(
            f"출장은 룸을 보는 방문이 아니다. {n}은 손의 세기와 시간 약속만 보면 된다. "
            f"{a} 숙소 주소를 한 번 더 물어봐서 잘못 찾아오는 일이 없었다. 준비물을 들고 와서 수건을 내가 안 챙긴 게 티가 안 났다. "
            f"커버가 {f['region']} 쪽으로 넓어 보여도 실제 거리는 물어보는 게 맞다."
        )
    else:
        out.append(
            f"{n} 사진을 과하게 보정한 집은 아니다. 실물이 더 좁을 수는 있어도 속은 느낌이 덜했다. "
            f"엘리베이터 타고 올라가면 복도가 조용해서 잘못 온 줄 알았다. 그게 이 상가의 기본값이다. "
            f"{park}. 차 키를 룸에 들고 들어가지 않게 주머니만 한 번 더 확인하면 된다."
        )
    out.append(
        f"누가 {a}에서 {svc} 묻거든 나는 {n} 이름이랑 {hours}만 말하겠다. "
        f"{land} 근처라는 한 줄이면 찾아가는 데 충분하다. 광고 문장을 보태지 않아도 코스와 위치가 남는다. "
        f"다음엔 같은 {c1}로 압만 한 단계 올려 볼 생각이다."
    )
    rng.shuffle(out)
    return out


def _jong(ch: str) -> int:
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28
    return 1


def particle_fix(text: str, nouns: list[str]) -> str:
    nouns = sorted({n for n in nouns if n and len(n) >= 2}, key=len, reverse=True)
    for n in nouns:
        jong = _jong(n[-1])
        batchim = jong != 0
        for bat, nob in (("이", "가"), ("은", "는"), ("을", "를"), ("과", "와")):
            want = bat if batchim else nob
            other = nob if batchim else bat
            text = text.replace(n + other, n + want)
        if jong == 0 or jong == 8:
            text = text.replace(n + "으로", n + "로")
        elif batchim:
            text = re.sub(re.escape(n) + r"로(?![서울])", n + "으로", text)
            text = text.replace(n + "으로으로", n + "으로")
    return text


def assemble(f, rng) -> str:
    body = [beat_occasion, beat_arrive, beat_course, beat_session, beat_places]
    extra = [beat_room, beat_hours, beat_money, beat_after, beat_compare, beat_outcall_extra]
    rng.shuffle(extra)
    take = extra[: rng.randint(4, 6)]
    mid = body[1:]
    rng.shuffle(mid)
    seq = [beat_occasion] + mid + take
    # unique functions
    seen = set()
    final = []
    for fn in seq:
        if fn in seen or fn is beat_close:
            continue
        seen.add(fn)
        final.append(fn)
    final.append(beat_close)
    paras = []
    for fn in final:
        t = fn(f, rng).strip()
        t = re.sub(r"\s{2,}", " ", t)
        t = t.replace(" .", ".").replace(" ,", ",")
        if t:
            paras.append(t)
    text = "\n\n".join(paras)
    for add in fillers(f, rng):
        if len(text) >= 2600:
            break
        if add and add not in text:
            text = text + "\n\n" + add
    if len(text) < MIN_LEN:
        text = text + "\n\n" + (
            f"{f['name']} 이용을 한 줄로 줄이면 {f['area']}에서 {course_txt(f['c1']) or f['svc']}를 "
            f"{f['hours'] or '가능한 시간'}에 맞춰 받는 집이다. "
            f"{f['p1'] or f['landmark'] or f['station'] or f['address'] or f['area']}를 기준으로 찾으면 된다. "
            f"세기는 처음부터 최대로 올리지 말고, 등·어깨를 말한 뒤 중간에서 조절하는 쪽이 맞았다. "
            f"예약은 문자로 시간과 코스만 보내고, 워크인보다 답을 받고 가는 편이 안전하다. "
            f"받고 나서는 바로 술을 약속하지 말고 집이나 숙소로 가는 게 낫다. "
            f"{f['svc2']}는 다음 방문에 남겨 두어도 메뉴가 사라지지 않는다. "
            f"간판이 작아 헤맬 수는 있어도, 초인벨 안내가 있으면 두 번째는 헤매지 않는다."
        )
    if len(text) > MAX_LEN:
        cut = text[: MAX_LEN - 20]
        sp = max(cut.rfind("다."), cut.rfind("요."), cut.rfind("다 "))
        text = cut[: sp + 2] if sp > MIN_LEN else cut.rsplit(" ", 1)[0]
    nouns = [
        f["name"],
        f["dong"],
        f["district"],
        f["p1"],
        f["p2"],
        f["p3"],
        f["station"],
        f["who"],
        f["price"],
        f["member"],
        f["original"],
        course_txt(f["c1"]),
    ]
    if f["c2"]:
        nouns.append(course_txt(f["c2"]))
    return particle_fix(text.strip(), nouns)


def overlap_competitor(text: str, extra: str) -> bool:
    low = re.sub(r"\s+", "", text)
    for ban in PROMO_BAN:
        if ban.replace(" ", "") in low:
            return True
    extra_c = re.sub(r"\s+", "", extra or "")
    if len(extra_c) < 24:
        return False
    extra_grams = {extra_c[i : i + 16] for i in range(0, max(0, len(extra_c) - 16), 2)}
    for i in range(0, max(0, len(low) - 16), 5):
        chunk = low[i : i + 16]
        if chunk in extra_grams and len(re.findall(r"[가-힣]", chunk)) >= 10 and not GENERIC.search(chunk):
            return True
    return False


def unique_enough(text: str, windows: set[str]) -> list[str]:
    compact = re.sub(r"\s+", "", text)
    hits = []
    for i in range(0, max(0, len(compact) - 48), 16):
        w = compact[i : i + 48]
        if w in windows:
            hits.append(w)
    return hits


def reviewer_name(sid: int, i: int, f: dict, rng: random.Random, used: set[str]) -> str:
    kind = (sid * 11 + i * 7 + rng.randrange(3)) % 8
    sur = SURNAMES[(sid + i * 3) % len(SURNAMES)]
    loc = f["dong"] or f["district"]
    if loc and (len(loc) > 8 or "전지역" in loc):
        loc = ""
    choices = [
        f"{sur}○○",
        f"{sur}씨",
        NICKS[(sid + i) % len(NICKS)],
        f"{loc}쪽" if loc else f"{sur}**",
        f"익명{sid % 80 + 12}",
        f"{sur}단골",
        f"{sur}**",
        NICKS[(sid * 3 + i * 5) % len(NICKS)],
    ]
    name = choices[kind]
    k = 0
    while name in used and k < 20:
        name = f"{SURNAMES[(sid + i + k) % len(SURNAMES)]}{rng.choice(['○○', '씨', '**'])}"
        k += 1
    used.add(name)
    return name


def review_date(sid: int, i: int) -> str:
    last = date(2026, 12, 1)
    offset = (sid * 13 + i * 29 + 11) % 320
    d = last - timedelta(days=offset)
    return f"{d.year}.{d.month:02d}.{d.day:02d}"


def make_reviews(f, rng, used_comments: set[str]) -> list[dict]:
    n, a = f["name"], f["area"]
    land = f["p1"] or f["landmark"] or f["station"] or a
    c1 = course_txt(f["c1"])
    topics = [
        f"{land} 보고 {n} 찾음. 한 번 지나쳤는데 초인벨 적어 둔 대로 가니 맞았음. {f['svc']}는 세게 시작 안 해서 오히려 좋았음",
        f"{c1} 예약. {f['price']}대. {a} 시세랑 비슷해서 덜컥 업셀 걱정은 안 했음. 시간 줄인 느낌은 없었음",
        f"어깨만 세게 해달라 했더니 {n}에서 목은 약하게 감. 말 한 번이면 됨. {f['svc2']}는 다음에",
        f"룸 냄새 안 셈. 시트 보풀 적고 옷 두는 곳 있음. {n} 청결은 평균 위",
        f"{'주차 안내 받아서 차 갖고 감. ' if f['parking'] else '주차는 근처 공영 보고 걸음. '}{n} 입구가 골목이라 내비보다 랜드마크가 낫음",
        f"{f['hours'] or '늦은 시간'}에 감. 복도 조용하고 문 열고 대기 길지 않음. 야근 끝나고 {f['svc']} 받기 괜찮았음",
        f"첫 방문이라 {n} 분위기 모름. 잡담 거의 없고 진행만 함. 그게 편했음. {a}에서 다시 올 듯",
        f"두 번째. 첫날은 약해서 오늘은 날개뼈 밑 더 달라고 함. {n} {f['svc']} 기억하고 맞춤",
        f"{(f['who'] + ' ') if f['who'] else ''}말수 적음. 세기만 물어봄. 질문 많이 하는 스타일 아님. 일만 함",
        f"받고 {a} 걸어서 집 감. 당일은 개운, 이틀 뒤 다시 뭉침. 기적은 아니고 {n} {f['svc']} 유지력은 보통",
        f"{a} 다른 집보다 향이 약함. {n}이 나한테는 맞음. {f['svc3']}는 안 받아봄",
        f"문자로 시간·코스만 보냄. 답 짧고 확실함. {n} 예약 밀려서 30분 미룬 적 있음. 오고 나니 {c1}는 괜찮았음",
        f"{f['p2'] or land} 볼일 보고 들름. 동선 짜기 좋음. {n} 나온 뒤 바로 술 약속은 비추",
        f"허리 있다고 했더니 깊게 안 누름. {n} {f['svc']} 조절됨. 세게만 찾는 사람은 약하다고 할 듯",
        f"출장으로 {n} {f['svc']} 받음. 시간 맞춰 오고 준비물 빠짐없음. 룸 볼 일은 없으니 손만 보면 됨"
        if f["outcall"]
        else f"{n} 간판 작음. {land} 기준으로 찾으면 됨. {f['svc']} 받고 엘리베이터에서 허리 안 비튼 게 잘한 일",
    ]
    rng.shuffle(topics)
    names_used: set[str] = set()
    rows = []
    for i in range(10):
        comment = topics[i % len(topics)]
        comment = re.sub(r"\s{2,}", " ", comment).strip()
        if comment in used_comments:
            comment = f"{comment} {f['dong'] or f['district']} {i + 1}번째랑은 세기가 달랐음"
        comment = particle_fix(
            comment,
            [f["name"], f["dong"], f["district"], f["p1"], f["p2"], f["station"], f["price"], course_txt(f["c1"])],
        )
        used_comments.add(comment)
        rating = 5
        if i in (3, 9):
            rating = 4
        if i == 6 and f["outcall"]:
            rating = 4
        rows.append(
            {
                "name": reviewer_name(f["id"], i, f, rng, names_used),
                "rating": rating,
                "date": review_date(f["id"], i),
                "comment": comment[:240],
            }
        )
    return rows


def load_geo() -> dict[int, dict]:
    data = json.loads(SHOPS_JSON.read_text(encoding="utf-8"))
    out = {}
    for s in data.get("shops") or []:
        out[int(s["id"])] = {"lat": s.get("lat"), "lng": s.get("lng")}
    return out


def main() -> None:
    shops = load_js(CARD, "window.shopCardData =")
    geo_map = load_geo()
    print("장소.csv 인덱싱…")
    by_dong, by_sido_dong, by_gu, coords = load_places()
    print("heally/naviya 문구 로드…")
    by_name = load_competitor_texts()
    print(f"경쟁 문구 키 {len(by_name)}")

    articles: dict[str, str] = {}
    reviews: dict[str, list] = {}
    windows: set[str] = set()
    used_comments: set[str] = set()
    lengths = []

    for shop in shops:
        sid = int(shop["id"])
        rng = random.Random(sid * 7919 + 17)
        geo = geo_map.get(sid) or {}
        places = pick_places(shop, geo, by_dong, by_sido_dong, by_gu, coords, rng)
        f = facts(shop, geo, places)
        extra = competitor_for_shop(shop, by_name)
        text = ""
        for attempt in range(14):
            rng = random.Random(sid * 7919 + 17 + attempt * 97)
            text = assemble(f, rng)
            if not (MIN_LEN <= len(text) <= MAX_LEN):
                continue
            if overlap_competitor(text, extra):
                continue
            if len(unique_enough(text, windows)) > 2:
                continue
            break
        compact = re.sub(r"\s+", "", text)
        for i in range(0, max(0, len(compact) - 48), 16):
            windows.add(compact[i : i + 48])
        articles[str(sid)] = text
        reviews[str(sid)] = make_reviews(f, random.Random(sid * 4999 + 3), used_comments)
        lengths.append(len(text))
        if sid % 40 == 0:
            print(f"  {sid} {shop.get('name')} {len(text)}자 장소 {len(places)}")

    ART_OUT.write_text(
        "window.shopArticles = " + json.dumps(articles, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )
    REV_OUT.write_text(
        "window.shopReviews = " + json.dumps(reviews, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )
    print(
        f"[완료] 업체 {len(articles)} 본문 {min(lengths)}~{max(lengths)}자 평균 {sum(lengths)//len(lengths)} → {ART_OUT.name}"
    )
    print(f"후기 {sum(len(v) for v in reviews.values())} 고유 {len(used_comments)} → {REV_OUT.name}")


if __name__ == "__main__":
    main()
