"""오늘 밤 한 편: 영화 추천 사이트 서버. 실행: python server.py (파이썬 외에 설치할 것 없음)

API 키는 .env에서 읽고 브라우저에는 보내지 않는다. 같은 폴더에 .env가 없으면 바로 위 폴더의 것을 읽는다.
"""
import html
import json
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = 8784
TMDB = "https://api.themoviedb.org/3/"
KOBIS = "https://www.kobis.or.kr/kobisopenapi/webservice/rest/boxoffice/"
BOOKING = "https://www.kobis.or.kr/kobis/business/stat/boxs/findRealTicketList.do?loadEnd=0&searchType=search"
KEYS = {}
POOL, MATCH = ThreadPoolExecutor(10), ThreadPoolExecutor(6)
CACHE, LOCK = {}, threading.Lock()
FILES = {"/": ("index.html", "text/html"), "/index.html": ("index.html", "text/html"),
         "/lib/film-leader.js": ("lib/film-leader.js", "text/javascript"),
         "/lib/three.js": ("lib/three-0.188.0.min.js", "text/javascript"),
         "/lib/three-LICENSE.txt": ("lib/three-LICENSE.txt", "text/plain"),
         "/lib/threeui-LICENSE.txt": ("lib/threeui-LICENSE.txt", "text/plain")}
KIDS_OUT = "27,53,80,18,10749,10752"
MOODS = {"laugh": {"with_genres": "35", "without_genres": "27"}, "flutter": {"with_genres": "10749", "without_genres": "27,53"},
         "cry": {"with_genres": "18", "without_genres": "27,28,35,53,80"}, "thrill": {"with_genres": "53|28", "without_genres": "16,10751"},
         "scare": {"with_genres": "27", "without_genres": "10751"}, "away": {"with_genres": "878|14|12", "without_genres": "27"},
         "think": {"with_genres": "9648|80", "without_genres": "10751"}, "kids": {"with_genres": "10751", "without_genres": KIDS_OUT}}
TIMES = {"any": {}, "100": {"with_runtime.gte": 60, "with_runtime.lte": 100}, "120": {"with_runtime.gte": 60, "with_runtime.lte": 120},
         "long": {"with_runtime.gte": 140}}
OTTS = {"any": "", "netflix": "8", "disney": "337", "tving": "1883", "wavve": "356", "watcha": "97", "prime": "119", "apple": "350"}
TASTES = {"known": {"sort_by": "popularity.desc", "vote_count.gte": 200},
          "best": {"sort_by": "vote_average.desc", "vote_count.gte": 1500},
          "hidden": {"sort_by": "vote_average.desc", "vote_count.gte": 300, "vote_count.lte": 1500, "vote_average.gte": 6.8}}


class ApiError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def read_env():
    for folder in (HERE, HERE.parent):
        try:
            lines = (folder / ".env").read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            continue
        pairs = (line.split("=", 1) for line in lines if "=" in line and not line.lstrip().startswith("#"))
        return {k.strip(): v.strip().strip("\"'") for k, v in pairs}
    return {}


def today():
    return datetime.now(timezone(timedelta(hours=9))).date()


def fetch(who, base, path, key_param, key_name, params, keep):
    """keep초 동안 같은 결과를 쓴다. 실패는 기억하지 않고, 주소에 키가 있으므로 오류에는 종류만 적는다."""
    if not KEYS.get(key_name):
        raise ApiError(f".env 파일에 {key_name}가 없습니다. 키를 넣고 서버를 다시 켜 주세요")
    name = f"{base}{path}?{urllib.parse.urlencode(sorted(params.items()))}"
    with LOCK:
        hit = CACHE.get(name)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        with urllib.request.urlopen(f"{name}&{key_param}={urllib.parse.quote(KEYS[key_name])}", timeout=15) as res:
            data = json.loads(res.read())
    except urllib.error.HTTPError as e:
        why = {401: f"{who} 키가 올바르지 않습니다. .env의 {key_name}를 확인해 주세요", 404: f"{who}에 없는 자료입니다",
               429: "요청이 너무 많습니다. 잠시 뒤 다시 시도해 주세요"}.get(e.code, f"{who} 오류 (HTTP {e.code})")
        raise ApiError(why, 404 if e.code == 404 else 502) from None
    except OSError as e:
        raise ApiError(f"{who}에 연결하지 못했습니다 ({type(e).__name__})") from None
    except ValueError:
        raise ApiError(f"{who} 응답을 읽지 못했습니다") from None
    if "faultInfo" in data:
        raise ApiError(f"{who} 오류: {data['faultInfo'].get('message', '원인을 알 수 없습니다')}")
    with LOCK:
        if len(CACHE) > 800:
            CACHE.clear()
        CACHE[name] = (time.time() + keep, data)
    return data


def tmdb(path, **params):
    return fetch("TMDB", TMDB, path, "api_key", "TMDB_API_KEY", {"language": "ko-KR", **params}, 600)


def kobis(kind, **params):
    return fetch("영화진흥위원회", KOBIS, f"search{kind}BoxOfficeList.json", "key", "KOBIS_API_KEY", params, 1800)["boxOfficeResult"]


def card(m):
    return {"id": m["id"], "title": m.get("title") or m.get("original_title") or "제목 없음", "date": m.get("release_date") or "",
            "score": m.get("vote_average") or 0, "votes": m.get("vote_count") or 0, "poster": m.get("poster_path"),
            "backdrop": m.get("backdrop_path")}


def cards(rows):
    return [card(m) for m in rows if not m.get("adult")]


def unique(rows):
    return list({m["id"]: m for m in rows}.values())


def listing(kind, page):
    if kind == "soon":  # 이미 개봉한 영화가 섞여 오므로 내일 이후 개봉작만 날짜순으로 보여준다.
        pages = [tmdb("movie/upcoming", page=n, region="KR") for n in (1, 2, 3)]
        rows = unique([m for d in pages for m in cards(d["results"]) if m["date"] > today().isoformat()])
        return {"items": sorted(rows, key=lambda m: m["date"]), "more": False}
    path = {"now": "movie/now_playing", "week": "trending/movie/week", "popular": "movie/popular", "top": "movie/top_rated"}[kind]
    d = tmdb(path, page=page, region="KR")
    return {"items": cards(d["results"]), "more": page < min(d["total_pages"], 500)}


def ring():
    """첫 화면을 도는 포스터: 상영작과 이번 주 화제작을 번갈아 고른다."""
    now, week = listing("now", 1)["items"], listing("week", 1)["items"]
    rows = unique([m for pair in zip(now, week) for m in pair if m["poster"]])
    return {"items": rows[:14]}


def find(q, page):
    rules = {}
    for name, table in (("mood", MOODS), ("time", TIMES), ("taste", TASTES)):
        if q.get(name) not in table:
            raise ApiError("고른 조건이 올바르지 않습니다", 400)
        rules.update(table[q[name]])
    if q.get("ott") not in OTTS or q.get("land") not in ("any", "ko"):
        raise ApiError("고른 조건이 올바르지 않습니다", 400)
    if OTTS[q["ott"]]:
        rules.update(watch_region="KR", with_watch_providers=OTTS[q["ott"]], with_watch_monetization_types="flatrate")
    if q["land"] == "ko":  # 한국 영화는 TMDB 투표 수가 적어 기준을 낮춘다.
        rules["with_original_language"] = "ko"
        rules["vote_count.gte"] = {"known": 20, "best": 100, "hidden": 15}[q["taste"]]
        if q["taste"] == "hidden":
            rules["vote_count.lte"] = 100
    d = tmdb("discover/movie", page=page, include_adult="false", **{"primary_release_date.lte": today().isoformat()}, **rules)
    rows = [m for m in cards(d["results"]) if q["taste"] != "hidden" or re.search("[가-힣]", m["title"])]  # 한국어 정보가 있는 것만
    return {"items": rows, "total": d["total_results"], "pages": min(d["total_pages"], 500),
            "more": page < min(d["total_pages"], 500)}


def plain(title):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", title or "")).lower()


def match(title, opened):
    """제목과 개봉연도가 모두 같은 TMDB 영화가 딱 하나일 때만 짝짓는다."""
    want, year = plain(title), opened[:4]
    if not want:
        return None
    dated = re.fullmatch(r"\d{4}", year)  # 재개봉작은 표에 개봉일이 없기도 해서, 그때는 제목이 같은 영화가 하나뿐인지만 본다.
    same = [m for m in tmdb("search/movie", query=title, region="KR", include_adult="false")["results"]
            if want in (plain(m.get("title")), plain(m.get("original_title"))) and (not dated or (m.get("release_date") or "")[:4] == year)]
    return card(same[0]) if len(same) == 1 else None


def boxoffice(day):
    days = [(today() - timedelta(days=n)).strftime("%Y%m%d") for n in range(1, 8)]
    flow = {}
    if day == "weekend":  # 가장 최근에 끝난 금~일
        sunday = today() - timedelta(days=today().isoweekday() % 7 or 7)
        got = kobis("Weekly", targetDt=sunday.strftime("%Y%m%d"), weekGb="1")
        rows, label = got["weeklyBoxOfficeList"], got["showRange"]
    else:
        day = day or days[0]
        if day not in days:
            raise ApiError("최근 7일 안의 날짜만 볼 수 있습니다", 400)
        week = dict(zip(days, POOL.map(lambda d: kobis("Daily", targetDt=d)["dailyBoxOfficeList"], days)))
        rows, label = week[day], day
        for d in reversed(days):  # 10위 밖이던 날은 관객 수를 알 수 없어 빈칸으로 둔다.
            seen = {m["movieCd"]: int(m["audiCnt"]) for m in week[d]}
            for m in rows:
                flow.setdefault(m["movieCd"], []).append({"date": d, "count": seen.get(m["movieCd"])})
    problem = []

    def one(m):
        try:
            found = match(m["movieNm"], m["openDt"])
        except ApiError as e:
            problem.append(str(e))
            found = None
        return {"rank": int(m["rank"]), "move": int(m["rankInten"]), "isNew": m["rankOldAndNew"] == "NEW", "title": m["movieNm"],
                "opened": m["openDt"].strip(), "audience": int(m["audiCnt"]), "total": int(m["audiAcc"]),
                "sales": int(m["salesAmt"]), "share": float(m["salesShare"]), "flow": flow.get(m["movieCd"], []), "movie": found}

    return {"label": label, "days": days, "items": list(MATCH.map(one, rows)), "problem": problem[0] if problem else ""}


def booking():
    """실시간 예매율 상위 10편. 공개 API에 없는 자료라 KOBIS 누리집의 표를 10분에 한 번만 읽는다."""
    with LOCK:
        hit = CACHE.get(BOOKING)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        with urllib.request.urlopen(urllib.request.Request(BOOKING, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as res:
            page = res.read().decode("utf-8", "replace")
    except OSError as e:
        raise ApiError(f"영화진흥위원회 예매율을 불러오지 못했습니다 ({type(e).__name__})") from None
    at = re.search(r"조회일시\s*:\s*(\d{4}/\d\d/\d\d \d\d:\d\d)", page)
    rows = []
    for tr in re.findall(r'<tr[^>]*id="tr_"[^>]*>(.*?)</tr>', page, re.S)[:10]:
        cells = [html.unescape(re.sub(r"<[^>]+>", "", td)).strip() for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) < 8 or not re.fullmatch(r"\d{1,3}(\.\d+)?%", cells[3]) or not re.fullmatch(r"[\d,]+", cells[6]):
            raise ApiError("영화진흥위원회 예매율 표의 모양이 바뀌어 읽지 못했습니다")
        rows.append({"rank": int(cells[0]), "title": cells[1], "opened": cells[2], "rate": float(cells[3][:-1]),
                     "audience": int(cells[6].replace(",", ""))})
    if not rows or not at:
        raise ApiError("영화진흥위원회 예매율 표를 읽지 못했습니다")

    def one(m):
        try:
            return {**m, "movie": match(m["title"], m["opened"])}
        except ApiError:  # 영화 정보를 못 찾아도 예매율은 보여준다.
            return {**m, "movie": None}

    data = {"at": at[1], "items": list(MATCH.map(one, rows))}
    with LOCK:
        CACHE[BOOKING] = (time.time() + 600, data)
    return data


def search(text, page):
    d = tmdb("search/multi", query=text, page=page, include_adult="false", region="KR")
    people = [{"id": p["id"], "name": p["name"], "photo": p.get("profile_path"), "job": p.get("known_for_department") or ""}
              for p in d["results"] if p["media_type"] == "person" and not p.get("adult")]
    return {"items": cards(m for m in d["results"] if m["media_type"] == "movie"), "people": people[:6], "more": page < d["total_pages"]}


def person(person_id):
    d = tmdb(f"person/{person_id}", append_to_response="movie_credits")
    work = d["movie_credits"]
    rows = work["cast"] + [m for m in work["crew"] if m["job"] == "Director"]
    rows = sorted(unique([card(m) for m in rows if not m.get("adult") and m.get("poster_path")]), key=lambda m: -m["votes"])
    return {"name": d["name"], "photo": d.get("profile_path"), "born": d.get("birthday") or "", "items": rows[:40]}


def for_you(ids):
    """좋아한 영화마다 TMDB 추천을 받아, 여러 번 겹친 영화를 앞에 두고 이유도 함께 돌려준다."""
    why, found = {}, {}
    for source, d in zip(ids, POOL.map(lambda i: tmdb(f"movie/{i}/recommendations"), ids)):
        for m in cards(d["results"]):
            why.setdefault(m["id"], []).append(source)
            found[m["id"]] = m
    rows = sorted(found.values(), key=lambda m: (-len(why[m["id"]]), -m["score"] * min(m["votes"], 500)))
    return {"items": [{**m, "why": why[m["id"]]} for m in rows if m["id"] not in ids][:40]}


def theater(movie_id):
    """지금 극장에서 볼 수 있는지와 예매 순위. 이 자료를 못 받아도 영화 정보는 보여준다."""
    try:
        found = booking()
        row = next((m for m in found["items"] if m["movie"] and m["movie"]["id"] == movie_id), None)
        if row:
            return {"showing": True, "rank": row["rank"], "rate": row["rate"], "audience": row["audience"], "opened": row["opened"], "at": found["at"]}
    except ApiError:
        pass
    try:
        return {"showing": any(m["id"] == movie_id for page in (1, 2) for m in listing("now", page)["items"])}
    except ApiError:
        return {"showing": False}


def detail(movie_id):
    ticket = POOL.submit(theater, movie_id)
    videos = {"include_video_language": "ko,en,null"}
    d = tmdb(f"movie/{movie_id}", append_to_response="credits,videos,recommendations,release_dates,watch/providers", **videos)
    story, english = d.get("overview") or "", False
    if not story:
        story = tmdb(f"movie/{movie_id}", language="en-US").get("overview") or ""
        english = bool(story)
    kr = next((r["release_dates"] for r in d["release_dates"]["results"] if r["iso_3166_1"] == "KR"), [])
    kind = {"Trailer": 0, "Teaser": 1}
    clips = [v for v in d["videos"]["results"] if v["site"] == "YouTube" and v["type"] in kind and re.fullmatch(r"[\w-]{11}", v["key"])]
    clips.sort(key=lambda v: (v["iso_639_1"] != "ko", kind[v["type"]], not v.get("official")))
    shops = d["watch/providers"]["results"].get("KR", {})

    def names(*groups):
        return list(dict.fromkeys(p["provider_name"] for g in groups for p in shops.get(g, [])))

    def people(rows, role=None):
        return [{"id": p["id"], "name": p["name"], "photo": p.get("profile_path"), "role": (p.get(role) or "") if role else ""} for p in rows]

    return {**card(d), "theater": ticket.result(), "story": story, "english": english, "tagline": d.get("tagline") or "", "original": d.get("original_title") or "",
            "runtime": d.get("runtime") or 0, "rating": next((r["certification"] for r in kr if r["certification"]), ""),
            "genres": [g["name"] for g in d["genres"]], "directors": people([p for p in d["credits"]["crew"] if p["job"] == "Director"]),
            "cast": people(d["credits"]["cast"][:14], "character"), "clips": [v["key"] for v in clips[:5]],
            "stream": names("flatrate", "free", "ads"), "buy": names("rent", "buy"), "similar": cards(d["recommendations"]["results"])[:12]}


def answer(path, q):
    page = q.get("page", "1")
    if not re.fullmatch(r"[1-9]\d{0,2}", page) or int(page) > 500:
        raise ApiError("쪽 번호가 올바르지 않습니다", 400)
    page, number = int(page), q.get("id", "")
    if path == "/api/ring":
        return ring()
    if path == "/api/list" and q.get("kind") in ("now", "soon", "week", "popular", "top"):
        return listing(q["kind"], page)
    if path == "/api/find":
        return find(q, page)
    if path == "/api/boxoffice":
        return boxoffice(q.get("day", ""))
    if path == "/api/booking":
        return booking()
    if path == "/api/search":
        text = q.get("q", "").strip()
        if not 1 <= len(text) <= 100:
            raise ApiError("검색어를 1~100자로 입력해 주세요", 400)
        return search(text, page)
    if path in ("/api/movie", "/api/person") and re.fullmatch(r"\d{1,9}", number):
        return detail(int(number)) if path == "/api/movie" else person(int(number))
    if path == "/api/foryou" and re.fullmatch(r"\d{1,9}(,\d{1,9}){0,7}", q.get("ids", "")):
        return for_you([int(i) for i in q["ids"].split(",")])
    raise ApiError("없는 주소입니다", 404)


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, kind):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")  # YouTube 플레이어에 필요
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        try:
            if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
                raise ApiError("허용되지 않은 주소입니다", 403)
            if re.fullmatch(r"/movie/\d{1,9}", url.path):  # 상세페이지도 같은 화면 파일이 그린다.
                url = url._replace(path="/")
            if url.path in FILES:  # 적어 둔 파일만 내보내므로 .env는 열리지 않는다.
                name, kind = FILES[url.path]
                return self.send(200, (HERE / name).read_bytes(), kind)
            status, data = 200, answer(url.path, dict(urllib.parse.parse_qsl(url.query)))
        except ApiError as e:
            status, data = e.status, {"error": str(e)}
        except (KeyError, TypeError, ValueError, AttributeError):
            status, data = 502, {"error": "받은 자료의 형식이 예상과 다릅니다"}
        self.send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    KEYS = read_env()
    for name in ("TMDB_API_KEY", "KOBIS_API_KEY"):
        if not KEYS.get(name):
            print(f".env 파일에 {name}가 없습니다.", flush=True)
    ThreadingHTTPServer.allow_reuse_address = False  # 윈도우에서 서버가 겹쳐 켜지는 것을 막는다.
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:  # 이미 켜져 있으면 화면만 연다.
        print(f"이미 켜져 있거나 {PORT}번 포트를 다른 프로그램이 쓰고 있습니다. http://127.0.0.1:{PORT}", flush=True)
        if "--no-open" not in sys.argv:
            webbrowser.open(f"http://127.0.0.1:{PORT}")
        sys.exit(1)
    print(f"열기: http://127.0.0.1:{PORT}   끄기: Ctrl+C", flush=True)
    if "--no-open" not in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
