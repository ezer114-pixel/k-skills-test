"""크리스마스 영화 홈페이지 서버. 실행: python christmas_server.py

키는 .env에서 읽고 브라우저에는 보내지 않는다. TMDB와 KOBIS 조회는 기존 두 서버 파일의 기능을 가져다 쓴다.
"""
import json
import re
import sys
import urllib.parse
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.dont_write_bytecode = True
import boxoffice_server as box  # noqa: E402
import server as site  # noqa: E402

PORT = 8782
POOL = ThreadPoolExecutor(10)
CHRISTMAS = "207317"  # TMDB의 christmas 키워드
GENRE = {"couple": "10749", "family": "10751"}  # 로맨스, 가족
HORROR = "27"


def ott(found):
    """한국에서 볼 수 있는 곳. 같은 서비스의 요금제 차이는 하나로 합친다."""
    kr = found.get("results", {}).get("KR", {})

    def names(*kinds):
        out = {}
        for kind in kinds:
            for p in kr.get(kind, []):
                name = re.sub(r" (Standard|Basic) with Ads$", "", p["provider_name"])
                out.setdefault(name, {"name": name, "logo": p.get("logo_path")})
        return list(out.values())

    return {"stream": names("flatrate", "free", "ads"), "pay": names("rent", "buy")}


def trailers(videos):
    """좋은 순서로 최대 5개. 막힌 영상이 있으면 화면에서 다음 것을 튼다."""
    keys = []
    while len(keys) < 5 and (best := site.trailer([v for v in videos if v.get("key") not in keys])):
        keys.append(best["key"])
    return keys


def movie(row):
    d = site.tmdb(f"movie/{row['id']}", append_to_response="videos,watch/providers", **site.VIDEO)
    return {**site.card(d), "trailers": trailers(d["videos"]["results"]), "ott": ott(d["watch/providers"])}


def movies(who, page):
    d = site.tmdb("discover/movie", page=page, with_keywords=CHRISTMAS, with_genres=GENRE[who], without_genres=HORROR,
                  sort_by="vote_count.desc", include_adult="false")
    rows = [m for m in d["results"] if m.get("poster_path") and m.get("overview") and not m.get("adult")]
    return {"items": list(POOL.map(movie, rows)), "more": page < min(d["total_pages"], 10)}


def latest():
    for day in box.last_week()[:3]:  # 어제 집계가 아직이면 그 전날 것을 쓴다.
        rows = box.kobis(day)
        if rows:
            return {"date": day, "items": [{"rank": int(m["rank"]), "title": m["movieNm"], "opened": m["openDt"].strip(),
                                            "audience": int(m["audiCnt"]), "sales": int(m["salesAmt"])} for m in rows]}
    raise site.ApiError("최근 박스오피스 집계가 아직 올라오지 않았습니다")


class Handler(BaseHTTPRequestHandler):
    send, log_message = site.Handler.send, site.Handler.log_message

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        try:
            if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
                raise site.ApiError("허용되지 않은 주소입니다", 403)
            if url.path in ("/", "/christmas.html"):
                return self.send(200, (site.HERE / "christmas.html").read_bytes(), "text/html")
            if url.path == "/api/movies" and q.get("who") in GENRE and re.fullmatch(r"[1-9]|10", q.get("page", "1")):
                status, data = 200, movies(q["who"], int(q.get("page", "1")))
            elif url.path == "/api/boxoffice":
                status, data = 200, latest()
            else:
                raise site.ApiError("없는 주소입니다", 404)
        except site.ApiError as e:
            status, data = e.status, {"error": str(e)}
        except (KeyError, TypeError, ValueError, AttributeError):
            status, data = 502, {"error": "받은 자료의 형식이 예상과 다릅니다"}
        self.send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")


if __name__ == "__main__":
    env = site.read_env()
    box.KEY, site.KEY = env.get("KOBIS_API_KEY", ""), env.get("TMDB_API_KEY", "")
    for name in ("KOBIS_API_KEY", "TMDB_API_KEY"):
        if not env.get(name):
            print(f".env 파일에 {name}가 없습니다.", flush=True)
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        sys.exit(f"{PORT}번 포트를 이미 쓰고 있습니다. 켜 둔 서버가 있는지 확인해 주세요.")
    print(f"열기: http://127.0.0.1:{PORT}   끄기: Ctrl+C", flush=True)
    if "--no-open" not in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{PORT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
