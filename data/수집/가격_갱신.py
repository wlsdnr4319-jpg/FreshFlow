"""경락가를 공공데이터포털에서 받아 auction_price(DB) 또는 새가격.csv 에 넣는다. 하루 한 번 예약 실행용 (REQ-47).

가져온 곳: 영양맞춤 자동식단(보류) 폴더의 가격_수집.py · 정산_수집.py · 도매_변환.py (마스터.csv 를 만든 코드).
마스터 135품종 중 가락도매 72품종은 KAMIS 도매가, 가락정산 63품종은 aT 정산가를 쓴다 (품종마다 시장 1개).
- 가락도매: '한국농수산식품유통공사_일별 도,소매 가격정보 조회'(15156057), 서울(1101) 중도매(02), 마스터의 등급
- 가락정산: '전국 공영도매시장 정산정보'(15141809), 서울가락(110001). kg 거래만, kg당 = 거래액 합 ÷ 거래량 합 ÷ scale
  scale · 매칭은 정산_매칭.csv (도매_변환.py 5단계와 같은 값). kg_med 는 2021-01~2026-11-22 품종별 하루 거래량 중앙값

운영 규칙
- 받는 기간: 지금 가진 마지막 날의 7일 전 ~ 오늘. 늦게 올라온 값과 실패한 날을 다음 실행이 덮어써 채운다
- 같은 (품목, 품종, 날짜)는 덮어쓴다. 경매 없는 날은 행을 만들지 않는다
- API 응답 원본은 원본/ 폴더에 gzip 으로 둔다 (변환 규칙을 바꾸면 다시 계산하는 데 씀)
- 실행 결과는 수집_로그.txt 에 한 줄씩. 실패하면 로그를 남기고 0이 아닌 종료 코드로 끝난다 (예약 작업이 실패로 표시)

실행 (PowerShell):
  $env:DATA_GO_KEY = "<공공데이터포털 인증키>"
  DB에 넣기:   $env:DB_HOST="localhost"; $env:DB_USER="..."; $env:DB_PASSWORD="..."; $env:DB_NAME="..."  (pip install pymysql)
  DB_NAME 이 없으면 마스터.csv 뒤를 이어 같은 폴더 새가격.csv 에 넣는다. 마스터.csv 는 고치지 않는다.
매일 예약 (Windows): schtasks /create /tn 경락가수집 /sc daily /st 20:00 /tr "python <이 파일 전체 경로>"
  환경변수는 사용자 환경변수로 넣어 둔다. 인증키·DB 비밀번호는 파일에 저장하지 않는다.
"""
import csv
import gzip
import json
import os
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
MASTER = os.path.join(HERE, "..", "마스터.csv")
OUT = os.path.join(HERE, "새가격.csv")
RAW = os.path.join(HERE, "원본")
LOG = os.path.join(HERE, "수집_로그.txt")
COLS = ["date", "rank_code", "market", "price", "freq", "item_code", "kind_code", "item_name", "kind_name"]
PIECE_KG = {("223", "02"): 0.2, ("223", "03"): 0.2}  # 오이 다다기·취청 1개 무게 (도매_변환.py 와 같음)
OVERLAP = 7  # 마지막 날 며칠 전부터 다시 받나


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save_raw(name, data):
    os.makedirs(RAW, exist_ok=True)
    with gzip.open(os.path.join(RAW, name + ".json.gz"), "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def call(url, q, timeout):
    q = {"serviceKey": os.environ["DATA_GO_KEY"], "returnType": "json", **q}
    for attempt in range(4):
        try:
            res = json.loads(urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(q)}", timeout=timeout).read())
            body = res["response"]["body"]
            items = body.get("items") or {}
            items = items.get("item", []) if isinstance(items, dict) else items
            return int(body.get("totalCount") or 0), items if isinstance(items, list) else [items]
        except Exception as e:  # 4번 실패하면 멈춘다 (빈 결과로 저장하지 않음)
            if attempt == 3:
                raise
            print("  재시도", e)
            time.sleep(3 * (attempt + 1))


def pages(url, q, size, timeout):
    total, page, out = 1, 1, []
    while (page - 1) * size < total:
        total, items = call(url, {**q, "pageNo": page, "numOfRows": size}, timeout)
        out += items
        page += 1
    return out


def kamis_price(x, key):
    """도매_변환.py 1단계: kg 가격으로 바꾼다. 무게를 모르는 단위는 None."""
    if x["unit"] in ("kg", "g"):
        return round(float(x["exmn_dd_cnvs_prc"]))
    if x["unit"].startswith("kg"):
        return round(float(x["exmn_dd_prc"]) / float(x["unit_sz"]))
    if key in PIECE_KG:
        return round(float(x["exmn_dd_prc"]) / (PIECE_KG[key] * float(x["unit_sz"])))
    return None


def kamis(kinds, start, end):
    rows, raw = [], {}
    for key, m in kinds.items():
        items = pages("https://apis.data.go.kr/B552845/perDay/price", {
            "cond[exmn_ymd::GTE]": start.strftime("%Y%m%d"), "cond[exmn_ymd::LTE]": end.strftime("%Y%m%d"),
            "cond[se_cd::EQ]": "02", "cond[sgg_cd::EQ]": "1101", "cond[ctgry_cd::EQ]": key[0][0] + "00",
            "cond[item_cd::EQ]": key[0], "cond[vrty_cd::EQ]": key[1], "cond[grd_cd::EQ]": m["rank_code"]}, 1000, 60)
        raw["/".join(key)] = items
        for x in items:
            p = kamis_price(x, key)
            if x["mrkt_nm"] == "가락도매" and p and p > 0:
                d = x["exmn_ymd"]
                rows.append({**m, "date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "price": p})
    save_raw(f"kamis_{start}_{end}", raw)
    return rows


def jungsan_day(day, match):
    """하루치 정산 거래를 받아 원본을 저장하고, 품종별 (kg, 거래액) 합으로 줄인다."""
    items = pages("https://apis.data.go.kr/B552845/katSale/trades", {
        "selectable": "gds_lclsf_cd,gds_mclsf_cd,gds_sclsf_cd,plor_cd,unit_nm,unit_tot_qty,totprc",
        "cond[trd_clcln_ymd::EQ]": day, "cond[whsl_mrkt_cd::EQ]": "110001"}, 10000, 180)
    save_raw(f"정산_{day}", items)
    agg = defaultdict(lambda: [0.0, 0.0])
    for x in items:
        if x.get("unit_nm") != "kg" or not x.get("unit_tot_qty") or not x.get("totprc"):
            continue
        kg, won = float(x["unit_tot_qty"]), float(x["totprc"])
        imp = "1" if (x.get("plor_cd") or "").startswith("800") else "0"
        for j in match:
            if kg > 0 and won > 0 and (j["l_cd"], j["m_cd"]) == (x["gds_lclsf_cd"], x["gds_mclsf_cd"]) \
                    and j["s_cd"] in ("*", x["gds_sclsf_cd"]) and j["imp"] in ("*", imp):
                a = agg[(j["item_code"], j["kind_code"])]
                a[0] += kg
                a[1] += won
    return agg


def median(v):
    v = sorted(v)
    return (v[(len(v) - 1) // 2] + v[len(v) // 2]) / 2


def jungsan(kinds, start, end, recent, fetch_day=jungsan_day):
    """recent: 품종별 start 전 가격 (날짜순). 튀는 값 거르기에 쓴다. 반환: (행, 걸러진 수)"""
    match = [j for j in read(os.path.join(HERE, "정산_매칭.csv")) if (j["item_code"], j["kind_code"]) in kinds]
    conf = {(j["item_code"], j["kind_code"]): (float(j["scale"]), float(j["kg_med"])) for j in match}
    rows, dropped = [], 0
    for n in range((end - start).days + 1):
        day = str(start + timedelta(n))
        for key, (kg, won) in fetch_day(day, match).items():
            scale, kg_med = conf[key]
            price = won / kg / scale
            # 도매_변환.py 튀는 값 거르기: 거래량이 평소의 10% 미만인 날, 최근 15개 값 중앙값의 3배 초과·1/3 미만
            # shortcut: 원래는 앞뒤 15개 값으로 거르는데 뒤쪽 값이 아직 없어 앞쪽만 쓴다
            ref = median(recent[key][-15:]) if recent[key] else price
            if kg < kg_med * 0.1 or not ref / 3 <= price <= ref * 3:
                dropped += 1
                continue
            recent[key].append(price)
            rows.append({**kinds[key], "date": day, "price": round(price)})
    return rows, dropped


class CsvStore:
    """DB가 없을 때: 마스터.csv(읽기만) + 새가격.csv(덮어쓰기)."""
    def __init__(self):
        self.master = read(MASTER)
        self.new = read(OUT) if os.path.exists(OUT) else []

    def products(self):
        return {(r["item_code"], r["kind_code"]): {c: r[c] for c in COLS if c not in ("date", "price")} for r in self.master}

    def prices(self):
        return [(r["item_code"], r["kind_code"], r["date"], int(r["price"])) for r in self.master + self.new]

    def upsert(self, rows):
        by = {(r["date"], r["item_code"], r["kind_code"]): r for r in self.new + rows}
        with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, COLS)
            w.writeheader()
            w.writerows(sorted(by.values(), key=lambda r: (r["date"], r["item_code"], r["kind_code"])))


class DbStore:
    """ERD product · auction_price 테이블."""
    def __init__(self):
        import pymysql  # DB에 넣을 때만 필요
        self.db = pymysql.connect(host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", 3306)),
                                  user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
                                  database=os.environ["DB_NAME"], charset="utf8mb4")

    def products(self):
        with self.db.cursor() as c:
            c.execute("SELECT item_code, kind_code, item_name, kind_name, market, rank_code FROM product")
            return {(i, k): {"item_code": i, "kind_code": k, "item_name": a, "kind_name": b, "market": m,
                             "rank_code": rk, "freq": "day"} for i, k, a, b, m, rk in c.fetchall()}

    def prices(self):
        with self.db.cursor() as c:  # 튀는 값 거르기와 마지막 날 찾기에는 최근 60일이면 충분
            c.execute("SELECT item_code, kind_code, price_date, price FROM auction_price "
                      "WHERE price_date >= (SELECT MAX(price_date) FROM auction_price) - INTERVAL 60 DAY")
            return [(i, k, str(d), p) for i, k, d, p in c.fetchall()]

    def upsert(self, rows):
        with self.db.cursor() as c:
            c.executemany("INSERT INTO auction_price (item_code, kind_code, price_date, price) VALUES (%s, %s, %s, %s) "
                          "ON DUPLICATE KEY UPDATE price = VALUES(price)",
                          [(r["item_code"], r["kind_code"], r["date"], r["price"]) for r in rows])
        self.db.commit()


def main():
    store = DbStore() if os.environ.get("DB_NAME") else CsvStore()
    meta = store.products()
    prices = sorted(store.prices(), key=lambda p: p[2])
    last = date.fromisoformat(prices[-1][2])
    start, end = last - timedelta(OVERLAP), date.today()
    recent = defaultdict(list)
    for i, k, d, p in prices:
        if d < str(start):
            recent[(i, k)].append(p)
    print(f"가진 마지막 날 {last} → {start} ~ {end} 다시 받기 ({type(store).__name__})")
    rows = kamis({k: m for k, m in meta.items() if m["market"] == "가락도매"}, start, end)
    more, dropped = jungsan({k: m for k, m in meta.items() if m["market"] == "가락정산"}, start, end, recent)
    rows += more
    store.upsert(rows)
    days = sorted({r["date"] for r in rows})
    return f"{start}~{end} {len(rows)}행 {len({(r['item_code'], r['kind_code']) for r in rows})}품종 " \
           f"(날짜 {days[0] if days else '-'}~{days[-1] if days else '-'}, 정산 거름 {dropped})"


if __name__ == "__main__":
    t = datetime.now().strftime("%Y-%m-%d %H:%M")
    try:
        msg = main()
    except Exception as e:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{t} 실패 {type(e).__name__}: {e}\n")
        raise
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{t} 성공 {msg}\n")
    print(msg)
