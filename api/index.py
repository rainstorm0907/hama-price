from __future__ import annotations

import gzip
import json
import os
import random
import re
import statistics
import zlib
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

MIN_PLAUSIBLE_PRICE = 1000
MAX_PLAUSIBLE_PRICE = 20_000_000
SUMMARY_PRICE_FLOOR_RATIO = 0.2

ACCESSORY_TOKENS = (
    "케이스", "젤리케이스", "범퍼케이스", "case", "필름", "보호필름", "액정필름",
    "카메라필름", "강화유리", "맥세이프", "magsafe", "충전기", "충전케이블",
    "케이블", "어댑터", "커버", "스트랩", "거치대", "파우치", "시계줄",
    "빈박스", "상자", "트레이",
)

BASE_DIR = Path(__file__).resolve().parent.parent
SNAPSHOT_PATH = Path(
    os.environ.get("HAMA_SNAPSHOT_PATH", str(BASE_DIR / "data" / "hama_snapshot.json.gz"))
)
STATIC_DIST_DIR = os.environ.get("HAMA_STATIC_DIST_DIR", "")

app = FastAPI(title="Hama Live Demo API (Snapshot Serverless)")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def normalize_title(value: str) -> str:
    text = value.lower()
    text = re.sub(r"([가-힣])([a-z0-9])", r"\1 \2", text)
    text = re.sub(r"([a-z0-9])([가-힣])", r"\1 \2", text)
    text = text.replace("프로맥스", "프로 맥스")
    text = text.replace("플러스", " 플러스 ")
    text = text.replace("울트라", " 울트라 ")
    text = re.sub(r"(?<=[a-z0-9])plus\b", " 플러스", text)
    text = re.sub(r"\bplus\b|[+＋]", " 플러스 ", text)
    text = re.sub(r"\bpro\b", " 프로 ", text)
    text = re.sub(r"\bmax\b", " 맥스 ", text)
    text = re.sub(r"\bultra\b", " 울트라 ", text)
    text = re.sub(r"[^0-9a-z가-힣\s]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def compact(value: str) -> str:
    return "".join(value.lower().split())


def is_smartphone_body_query(q: str) -> bool:
    cq = compact(q)
    return any(tok in cq for tok in ("아이폰", "iphone", "갤럭시", "galaxy"))


def has_accessory_intent(q: str) -> bool:
    cq = compact(q)
    return any(compact(tok) in cq for tok in ACCESSORY_TOKENS)


def matches_smartphone_brand(q: str, text_compact: str) -> bool:
    cq = compact(q)
    if "아이폰" in cq or "iphone" in cq:
        return "아이폰" in text_compact or "iphone" in text_compact
    if "갤럭시" in cq or "galaxy" in cq:
        return "갤럭시" in text_compact or "galaxy" in text_compact
    return True


@lru_cache(maxsize=1)
def load_store() -> dict[str, Any]:
    with gzip.open(SNAPSHOT_PATH, "rb") as f:
        raw = json.loads(f.read().decode("utf-8"))

    items: list[dict[str, Any]] = raw["items"]
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    by_cluster: dict[str, list[dict[str, Any]]] = defaultdict(list)
    clean_joongna: list[dict[str, Any]] = []
    clean_all: list[dict[str, Any]] = []

    for it in items:
        nt = it.get("nt") or normalize_title(it["t"])
        cn = normalize_title(it.get("cn") or "")
        cat = normalize_title(it.get("cat") or "")
        kw_str = " ".join(it.get("kw") or [])
        search_norm = f"{nt} {cn} {cat} {normalize_title(kw_str)}".strip()
        it["_sn"] = search_norm
        it["_sc"] = search_norm.replace(" ", "")
        it["_qfs"] = set(it.get("qf") or [])
        by_key[(it["pl"], str(it["pid"]))] = it
        cluster_name = (it.get("cat") or "").strip()
        if cluster_name:
            by_cluster[cluster_name].append(it)
        if not it["_qfs"] and MIN_PLAUSIBLE_PRICE <= it["p"] < MAX_PLAUSIBLE_PRICE:
            clean_all.append(it)
            if it["pl"] == "중고나라" and it.get("img"):
                clean_joongna.append(it)

    return {
        "exportedAt": raw.get("exportedAt", ""),
        "items": items,
        "by_key": by_key,
        "by_cluster": by_cluster,
        "clean_joongna": clean_joongna,
        "clean_all": clean_all,
    }


def to_product_dto(it: dict[str, Any], price_history_override: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    ph_list = price_history_override
    if ph_list is None:
        raw_ph = it.get("ph") or []
        if raw_ph:
            ph_list = [
                {"label": entry[2], "date": entry[1], "price": entry[0]}
                for entry in raw_ph
                if len(entry) >= 3
            ]
        else:
            dt = it.get("dt") or ""
            iso = dt[:10] if len(dt) >= 10 else ""
            label = f"{iso[5:7]}.{iso[8:10]}" if len(iso) == 10 else "현재"
            ph_list = [{"label": label, **({"date": iso} if iso else {}), "price": it["p"]}]

    img = it.get("img")
    return {
        "id": it["id"],
        "platform": it["pl"],
        "pid": str(it["pid"]),
        "name": it["t"],
        "brand": "",
        "price": it["p"],
        "status": it["st"],
        "description": it.get("desc") or "",
        "imageUrl": img,
        "images": [img] if img else [],
        "link": it.get("url") or "",
        "date": it.get("dt") or "",
        "category": it.get("cat") or "",
        "priceHistory": ph_list,
    }


def compute_summary(items: list[dict[str, Any]]) -> dict[str, Any]:
    prices = [it["p"] for it in items if MIN_PLAUSIBLE_PRICE <= it["p"] < MAX_PLAUSIBLE_PRICE]
    if not prices:
        prices = [it["p"] for it in items if it["p"] > 0]
    if not prices:
        return {"lowestPrice": 0, "averagePrice": 0, "updatedAt": load_store()["exportedAt"][:16]}

    if len(prices) >= 5:
        median = statistics.median(prices)
        floor = max(MIN_PLAUSIBLE_PRICE, round(median * SUMMARY_PRICE_FLOOR_RATIO))
        refined = [p for p in prices if p >= floor]
        if refined:
            prices = refined

    latest_dt = max((it.get("dt") or "" for it in items), default="")
    return {
        "lowestPrice": min(prices),
        "averagePrice": round(sum(prices) / len(prices)),
        "updatedAt": latest_dt or load_store()["exportedAt"][:16],
    }


def build_cluster_daily_points(cluster_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_day: dict[str, list[int]] = defaultdict(list)
    for it in cluster_items:
        p = it["p"]
        if not (MIN_PLAUSIBLE_PRICE <= p < MAX_PLAUSIBLE_PRICE):
            continue
        raw_ph = it.get("ph") or []
        if raw_ph:
            for entry in raw_ph:
                if len(entry) >= 2 and entry[1] and MIN_PLAUSIBLE_PRICE <= entry[0] < MAX_PLAUSIBLE_PRICE:
                    by_day[entry[1]].append(entry[0])
        elif it.get("dt") and len(it["dt"]) >= 10:
            by_day[it["dt"][:10]].append(p)
    points = []
    for iso_day in sorted(by_day.keys()):
        vals = by_day[iso_day]
        points.append({
            "label": f"{iso_day[5:7]}.{iso_day[8:10]}",
            "date": iso_day,
            "price": round(sum(vals) / len(vals)),
        })
    return points


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    store = load_store()
    return {
        "status": "ok",
        "dataSource": "snapshot",
        "searchSource": "python-inmemory",
        "itemCount": len(store["items"]),
        "exportedAt": store["exportedAt"],
    }


@app.get("/api/products/search")
def search_products(
    q: Annotated[str, Query()] = "",
    platforms: Annotated[str, Query()] = "",
    sort: Annotated[str, Query()] = "relevance",
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=5000)] = 16,
) -> dict[str, Any]:
    store = load_store()
    platform_filter = {p.strip() for p in platforms.split(",") if p.strip()}
    q_norm = normalize_title(q)
    q_tokens = q_norm.split()
    q_compact = q_norm.replace(" ", "")
    acc_intent = has_accessory_intent(q)
    phone_query = is_smartphone_body_query(q) and not acc_intent

    matched: list[dict[str, Any]] = []
    for it in store["items"]:
        if platform_filter and it["pl"] not in platform_filter:
            continue
        qfs = it["_qfs"]
        if "noise_candidate" in qfs or "invalid_price" in qfs:
            continue
        if not acc_intent and "accessory_candidate" in qfs:
            continue
        if q_tokens:
            sn = it["_sn"]
            sc = it["_sc"]
            if not (all(tok in sn for tok in q_tokens) or (q_compact and q_compact in sc)):
                continue
        if phone_query:
            if not matches_smartphone_brand(q, it["_sc"]):
                continue
            if any(compact(tok) in it["_sc"] for tok in ACCESSORY_TOKENS):
                continue
        matched.append(it)

    summary = compute_summary(matched)

    if sort == "low-price":
        matched.sort(key=lambda x: (x["p"], x["id"]))
    elif sort == "recent":
        matched.sort(key=lambda x: (x.get("dt") or "", x["id"]), reverse=True)
    else:
        avg_p = summary["averagePrice"] or 1
        def rel_score(it: dict[str, Any]) -> float:
            score = 0.0
            cn_norm = normalize_title(it.get("cn") or "")
            nt = it.get("nt") or ""
            if q_norm and q_norm in cn_norm:
                score += 5.0
            if q_norm and q_norm in nt:
                score += 4.0
            if q_tokens:
                score += 2.0 * (sum(1 for t in q_tokens if t in nt) / len(q_tokens))
            # Slightly prefer live-thumbnail platform (중고나라) on ties for clean visual demo
            if it["pl"] == "중고나라" and it.get("img"):
                score += 0.4
            dist = abs(it["p"] - avg_p) / max(avg_p, 1)
            score += max(0.0, 1.0 - dist) * 1.5
            score += (zlib.crc32(f"{q_norm}:{it['pl']}:{it['pid']}".encode()) / 0xFFFFFFFF) * 0.25
            return score
        matched.sort(key=rel_score, reverse=True)

    start = (page - 1) * limit
    paged = matched[start : start + limit]
    return {
        "items": [to_product_dto(it) for it in paged],
        "total": len(matched),
        "page": page,
        "limit": limit,
        "summary": summary,
        "searchSource": "python-inmemory",
    }


@app.get("/api/products/recommended")
def recommended_products(limit: int = Query(default=16, ge=1, le=32)) -> dict[str, Any]:
    store = load_store()
    pool = store["clean_joongna"] or store["clean_all"] or store["items"]
    chosen = random.sample(pool, k=min(limit, len(pool))) if pool else []
    return {
        "items": [to_product_dto(it) for it in chosen],
        "total": len(store["items"]),
        "limit": limit,
        "summary": compute_summary(chosen),
    }


@app.get("/api/products/anomalies")
def product_anomalies(
    mode: Literal["low_confidence", "accessory"] = "low_confidence",
    sort: Literal["confidence_asc", "confidence_desc", "price_asc", "price_desc"] = "confidence_asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    store = load_store()
    rows = [it for it in store["items"] if it.get("cat")]
    if mode == "accessory":
        rows = [it for it in rows if any(tok in it["t"] for tok in ACCESSORY_TOKENS)]

    field, _, direction = sort.partition("_")
    rev = direction == "desc"
    if field == "price":
        rows.sort(key=lambda it: (it["p"], it["id"]), reverse=rev)
    else:
        rows.sort(key=lambda it: (it["cc"] is None, it["cc"] if it["cc"] is not None else 9.0, it["id"]), reverse=rev)

    sliced = rows[offset : offset + limit]
    return {
        "mode": mode,
        "sort": sort,
        "limit": limit,
        "offset": offset,
        "rows": [
            {
                "itemId": it["id"],
                "platform": it["pl"],
                "pid": str(it["pid"]),
                "title": it["t"],
                "price": it["p"],
                "saleStatus": it["st"],
                "clusterName": it.get("cat") or "",
                "clusterConfidence": it.get("cc"),
                "matchedTokens": [tok for tok in ACCESSORY_TOKENS if tok in it["t"]],
                "link": it.get("url") or "",
            }
            for it in sliced
        ],
    }


@app.get("/api/products/anomalies/summary")
def product_anomalies_summary() -> dict[str, int]:
    store = load_store()
    low_conf = sum(1 for it in store["items"] if it.get("cat") and it.get("cc") is not None and it["cc"] < 0.5)
    acc = sum(1 for it in store["items"] if it.get("cat") and any(tok in it["t"] for tok in ACCESSORY_TOKENS))
    return {"lowConfidence": low_conf, "accessory": acc}


@app.get("/api/products/{platform}/{pid}")
def product_detail(platform: str, pid: str) -> dict[str, Any]:
    store = load_store()
    it = store["by_key"].get((platform, pid))
    if it is None:
        raise HTTPException(status_code=404, detail="상품을 찾을 수 없습니다.")
    cluster_items = store["by_cluster"].get(it.get("cat") or "", [])
    ph_override = None
    if len(it.get("ph") or []) <= 1 and len(cluster_items) >= 2:
        pts = build_cluster_daily_points(cluster_items)
        if len(pts) > 1:
            ph_override = pts
    return to_product_dto(it, price_history_override=ph_override)


@app.get("/api/products/{platform}/{pid}/insights")
def product_insights(platform: str, pid: str) -> dict[str, Any]:
    store = load_store()
    it = store["by_key"].get((platform, pid))
    if it is None:
        raise HTTPException(status_code=404, detail="상품을 찾을 수 없습니다.")
    cluster_name = (it.get("cat") or "").strip()
    if not cluster_name:
        return {"clusterName": "", "relatedClusters": []}

    tokens = [t for t in normalize_title(cluster_name).split() if len(t) >= 2]
    candidates: list[tuple[str, list[dict[str, Any]]]] = []
    for cname, citems in store["by_cluster"].items():
        if cname == cluster_name or (tokens and any(tok in normalize_title(cname) for tok in tokens[:2])):
            candidates.append((cname, citems))

    related = []
    for cname, citems in candidates:
        valid_p = [x["p"] for x in citems if MIN_PLAUSIBLE_PRICE <= x["p"] < MAX_PLAUSIBLE_PRICE]
        if not valid_p:
            continue
        related.append({
            "clusterName": cname,
            "avgPrice": round(sum(valid_p) / len(valid_p)),
            "count": len(valid_p),
            "points": build_cluster_daily_points(citems),
        })
    related.sort(key=lambda x: (x["clusterName"] != cluster_name, -int(x["count"])))
    return {"clusterName": cluster_name, "relatedClusters": related[:5]}


class ChatbotRequest(BaseModel):
    message: str = ""


@app.post("/api/chatbot/message")
def chatbot_message(req: ChatbotRequest) -> dict[str, Any]:
    msg = req.message.strip()
    if not msg:
        return {"answer": "찾으시는 중고 상품명을 입력해 주세요. 예: 아이폰 16 프로", "items": [], "intent": "empty"}
    res = search_products(q=msg, limit=5, page=1, sort="relevance")
    items = res["items"]
    s = res["summary"]
    if not items:
        return {"answer": f"'{msg}' 관련 매물을 찾지 못했어요. 모델명이나 브랜드로 다시 검색해 보세요.", "items": [], "intent": "search"}
    return {
        "answer": f"'{msg}' 검색 결과 {res['total']:,}건 기준 평균 시세는 약 {s['averagePrice']:,}원(최저 {s['lowestPrice']:,}원)입니다.",
        "items": items,
        "intent": "search",
    }


@app.get("/api/me")
def current_user() -> JSONResponse:
    return JSONResponse(status_code=401, content={"message": "로그인이 필요합니다."})


@app.get("/api/mypage/admin/check")
def admin_check() -> dict[str, bool]:
    return {"admin": False}


@app.get("/api/admin/users")
def admin_users() -> list[Any]:
    return []


# Optional local static serving for combined frontend+backend local verification
if STATIC_DIST_DIR and Path(STATIC_DIST_DIR).is_dir():
    dist_path = Path(STATIC_DIST_DIR)
    assets_dir = dist_path / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        candidate = dist_path / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(dist_path / "index.html"))
