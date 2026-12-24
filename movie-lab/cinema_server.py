"""지금 상영 중인 영화 소개 사이트 서버. 실행: python cinema_server.py

키는 .env에서 읽고 브라우저에는 보내지 않는다. TMDB와 KOBIS 조회는 기존 서버 파일의 기능을 가져다 쓴다.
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
import christmas_server as xmas  # noqa: E402
import server as site  # noqa: E402

PORT = 8783
POOL = ThreadPoolExecutor(8)
FILES = {"/": ("cinema.html", "text/html"), "/lib/three.js": ("lib/three-0.188.0.min.js", "text/javascript")}


def find(row):
    """박스오피스 영화와 제목, 개봉연도가 모두 같은 TMDB 영화가 하나일 때만 짝짓는다."""
    want, year = box.plain(row["movieNm"]), row["openDt"][:4]
    found = site.tmdb("search/movie", query=row["movieNm"], region="KR", include_adult="false")["results"]
    same = [m for m in found if want in (box.plain(m.get("title")), box.plain(m.get("original_title")))
            and (m.get("release_date") or "")[:4] == year]
    if len(same) != 1:
        return None
    return {**site.card(same[0]), "date": row["openDt"], "rank": int(row["rank"]), "audience": int(row["audiCnt"]),
            "total": int(row["audiAcc"])}


def showing():
    """어제 박스오피스에 오른 영화를 순위대로 앞에 두고, 나머지 상영작을 잇는다."""
    day, ranked, note = "", [], ""
    try:
        latest = xmas.latest()
        day = latest["date"]
        ranked = [m for m in POOL.map(find, box.kobis(day)) if m]
    except site.ApiError as e:  # 순위를 못 받아도 상영작은 보여준다.
        note = str(e)
    ids = {m["id"] for m in ranked}
    rest = [m for page in (1, 2) for m in site.listing("now", page)["items"] if m["id"] not in ids and m["poster"]]
    rest = list({m["id"]: m for m in rest}.values())
    items = [m for m in ranked if m["poster"]] + rest
    if not items:
        raise site.ApiError("지금 상영 중인 영화를 찾지 못했습니다", 404)
    return {"date": day, "note": note, "items": items}


def detail(movie_id):
    out = site.detail(movie_id)
    videos = site.tmdb(f"movie/{movie_id}", append_to_response="credits,videos,recommendations,release_dates", **site.VIDEO)
    return {**{k: out[k] for k in ("id", "title", "overview", "english", "runtime", "rating", "genres", "directors", "cast")},
            "trailers": xmas.trailers(videos["videos"]["results"])}


class Handler(BaseHTTPRequestHandler):
    send, log_message = site.Handler.send, site.Handler.log_message

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        movie_id = dict(urllib.parse.parse_qsl(url.query)).get("id", "")
        try:
            if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
                raise site.ApiError("허용되지 않은 주소입니다", 403)
            if url.path in FILES:
                name, kind = FILES[url.path]
                return self.send(200, (site.HERE / name).read_bytes(), kind)
            if url.path == "/api/showing":
                status, data = 200, showing()
            elif url.path == "/api/movie" and re.fullmatch(r"\d{1,9}", movie_id):
                status, data = 200, detail(int(movie_id))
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
