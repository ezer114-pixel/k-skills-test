"""영화 추천 사이트 서버. 실행: python server.py  (파이썬 외에 설치할 것 없음)

TMDB 키는 같은 폴더의 .env에서 읽고, 브라우저에는 보내지 않는다.
"""
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = 8780
TMDB = "https://api.themoviedb.org/3/"
KEY = ""
POOL = ThreadPoolExecutor(10)
CACHE, LOCK = {}, threading.Lock()


class ApiError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def read_env():
    try:
        lines = (HERE / ".env").read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.lstrip().startswith("#"))
    return {k.strip(): v.strip().strip("\"'") for k, v in pairs}


def tmdb(path, **params):
    """TMDB 조회. 10분 동안 같은 결과를 쓰고, 실패는 기억하지 않는다."""
    if not KEY:
        raise ApiError(".env 파일에 TMDB_API_KEY가 없습니다. 키를 넣고 서버를 다시 켜 주세요")
    query = urllib.parse.urlencode(sorted({"language": "ko-KR", **params}.items()))
    name = f"{path}?{query}"
    with LOCK:
        hit = CACHE.get(name)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        with urllib.request.urlopen(f"{TMDB}{name}&api_key={KEY}", timeout=15) as res:
            data = json.loads(res.read())
    except urllib.error.HTTPError as e:
        why = {401: "TMDB 키가 올바르지 않습니다. .env의 TMDB_API_KEY를 확인해 주세요",
               404: "TMDB에 없는 영화입니다",
               429: "요청이 너무 많습니다. 잠시 뒤 다시 시도해 주세요"}.get(e.code, f"TMDB 오류 (HTTP {e.code})")
        raise ApiError(why, 404 if e.code == 404 else 502) from None
    except OSError as e:  # 주소에 키가 있으므로 원인 종류만 알린다.
        raise ApiError(f"TMDB에 연결하지 못했습니다 ({type(e).__name__})") from None
    except ValueError:
        raise ApiError("TMDB 응답을 읽지 못했습니다") from None
    with LOCK:
        if len(CACHE) > 500:
            CACHE.clear()
        CACHE[name] = (time.time() + 600, data)
    return data


def card(m):
    return {"id": m["id"], "title": m.get("title") or m.get("original_title") or "제목 없음",
            "date": m.get("release_date") or "", "score": m.get("vote_average") or 0, "votes": m.get("vote_count") or 0,
            "poster": m.get("poster_path"), "backdrop": m.get("backdrop_path"), "overview": m.get("overview") or ""}


def cards(rows):
    return [card(m) for m in rows if not m.get("adult")]


def listing(kind, page):
    if kind == "good":  # 찜한 영화가 없을 때 보여줄 추천
        d = tmdb("discover/movie", page=page, region="KR", sort_by="vote_average.desc", include_adult="false",
                 **{"vote_count.gte": 1500, "primary_release_date.gte": f"{date.today().year - 5}-01-01"})
    elif kind in ("day", "week"):
        d = tmdb(f"trending/movie/{kind}", page=page)
    else:
        d = tmdb("movie/" + {"popular": "popular", "now": "now_playing", "upcoming": "upcoming"}[kind], page=page, region="KR")
    return {"items": cards(d["results"]), "more": page < min(d["total_pages"], 500)}


def recommend(ids):
    """찜한 영화마다 TMDB 추천을 받아, 여러 번 겹친 영화를 앞에 둔다."""
    count, found = {}, {}
    for d in POOL.map(lambda i: tmdb(f"movie/{i}/recommendations"), ids):
        for c in cards(d["results"]):
            if c["id"] not in ids:
                count[c["id"]] = count.get(c["id"], 0) + 1
                found[c["id"]] = c
    order = sorted(found.values(), key=lambda c: (-count[c["id"]], -c["score"] * min(c["votes"], 500)))
    return {"items": order[:40], "more": False}


def search(q, page):
    d = tmdb("search/movie", query=q, page=page, include_adult="false", region="KR")
    out = {"items": cards(d["results"]), "more": page < d["total_pages"], "total": d["total_results"]}
    if page == 1 and out["items"]:
        first = out["items"][0]
        try:
            out["similar"] = {"title": first["title"], "items": recommend([first["id"]])["items"][:12]}
        except ApiError:  # 추천을 못 받아도 검색 결과는 보여준다.
            pass
    return out


def trailer(videos):
    rank = {"Trailer": 0, "Teaser": 1}
    good = [v for v in videos if v.get("site") == "YouTube" and v.get("type") in rank
            and re.fullmatch(r"[\w-]{11}", v.get("key") or "")]
    good.sort(key=lambda v: (v.get("iso_639_1") != "ko", rank[v["type"]], not v.get("official")))
    return {"key": good[0]["key"], "name": good[0]["name"]} if good else None


VIDEO = {"include_video_language": "ko,en,null"}


def trailers():
    rows = listing("now", 1)["items"][:12] + listing("upcoming", 1)["items"][:12]
    rows = list({c["id"]: c for c in rows}.values())
    found = POOL.map(lambda c: trailer(tmdb(f"movie/{c['id']}/videos", **VIDEO)["results"]), rows)
    return {"items": [{**c, "trailer": t} for c, t in zip(rows, found) if t], "more": False}


def detail(movie_id):
    d = tmdb(f"movie/{movie_id}", append_to_response="credits,videos,recommendations,release_dates", **VIDEO)
    out, english = card(d), False
    if not out["overview"]:
        out["overview"] = tmdb(f"movie/{movie_id}", language="en-US").get("overview") or ""
        english = bool(out["overview"])
    kr = next((r["release_dates"] for r in d["release_dates"]["results"] if r["iso_3166_1"] == "KR"), [])
    theater = sorted(r["release_date"][:10] for r in kr if r["type"] in (2, 3))
    people = d["credits"]
    return {**out, "english": english, "original": d.get("original_title") or "", "runtime": d.get("runtime") or 0,
            "krDate": theater[0] if theater else "", "rating": next((r["certification"] for r in kr if r["certification"]), ""),
            "genres": [g["name"] for g in d["genres"]],
            "directors": [{"name": p["name"], "photo": p.get("profile_path")} for p in people["crew"] if p["job"] == "Director"],
            "cast": [{"name": p["name"], "role": p.get("character") or "", "photo": p.get("profile_path")} for p in people["cast"][:12]],
            "trailer": trailer(d["videos"]["results"]), "similar": cards(d["recommendations"]["results"])[:10]}


def answer(path, q):
    page = q.get("page", "1")
    if not re.fullmatch(r"[1-9]\d{0,2}", page) or int(page) > 500:
        raise ApiError("쪽 번호가 올바르지 않습니다", 400)
    if path == "/api/list" and q.get("kind") in ("popular", "now", "upcoming", "day", "week", "good"):
        return listing(q["kind"], int(page))
    if path == "/api/trailers":
        return trailers()
    if path == "/api/search":
        text = q.get("q", "").strip()
        if not 1 <= len(text) <= 100:
            raise ApiError("영화 제목을 1~100자로 입력해 주세요", 400)
        return search(text, int(page))
    if path == "/api/movie" and re.fullmatch(r"\d{1,9}", q.get("id", "")):
        return detail(int(q["id"]))
    if path == "/api/recommend" and re.fullmatch(r"\d{1,9}(,\d{1,9}){0,4}", q.get("ids", "")):
        return recommend([int(i) for i in q["ids"].split(",")])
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
            if url.path in ("/", "/index.html"):  # 이 파일 하나만 내보내므로 .env는 열리지 않는다.
                return self.send(200, (HERE / "index.html").read_bytes(), "text/html")
            status, data = 200, answer(url.path, dict(urllib.parse.parse_qsl(url.query)))
        except ApiError as e:
            status, data = e.status, {"error": str(e)}
        except (KeyError, TypeError, ValueError):
            status, data = 502, {"error": "TMDB 응답 형식이 예상과 다릅니다"}
        self.send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    KEY = read_env().get("TMDB_API_KEY", "")
    if not KEY:
        print(".env 파일에 TMDB_API_KEY가 없습니다.", flush=True)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        sys.exit(f"{PORT}번 포트를 이미 쓰고 있습니다. 켜 둔 서버가 있는지 확인해 주세요.")
    print(f"열기: http://127.0.0.1:{PORT}   끄기: Ctrl+C", flush=True)
    if "--no-open" not in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
