"""크리스마스 영화 홈페이지 2 서버. 실행: python christmas2_server.py

키는 .env에서 읽고 브라우저에는 보내지 않는다. 영화와 박스오피스 조회는 기존 서버 파일의 기능을 가져다 쓴다.
"""
import json
import re
import sys
import urllib.parse
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.dont_write_bytecode = True
import christmas_server as xmas  # noqa: E402

site, box = xmas.site, xmas.box
PORT = 8785
FILES = {"/": ("christmas2.html", "text/html"), "/christmas2.html": ("christmas2.html", "text/html"),
         "/lib/three.js": ("lib/three-0.188.0.min.js", "text/javascript"),
         "/lib/three-LICENSE.txt": ("lib/three-LICENSE.txt", "text/plain")}


def by_year(year):
    """그해 나온 크리스마스 영화. 많은 사람이 평가한 순서로 최대 8편."""
    d = site.tmdb("discover/movie", with_keywords=xmas.CHRISTMAS, without_genres=xmas.HORROR, primary_release_year=year,
                  sort_by="vote_count.desc", include_adult="false")
    rows = [m for m in d["results"] if m.get("poster_path") and m.get("overview") and not m.get("adult")][:8]
    return {"year": year, "items": list(xmas.POOL.map(xmas.movie, rows))}


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # 윈도우에서 같은 포트로 두 번 켜지는 것을 막는다.


class Handler(BaseHTTPRequestHandler):
    send, log_message = site.Handler.send, site.Handler.log_message

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        try:
            if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
                raise site.ApiError("허용되지 않은 주소입니다", 403)
            if url.path in FILES:
                name, kind = FILES[url.path]
                return self.send(200, (site.HERE / name).read_bytes(), kind)
            if url.path == "/api/movies" and q.get("who") in xmas.GENRE and re.fullmatch(r"[1-9]|10", q.get("page", "1")):
                status, data = 200, xmas.movies(q["who"], int(q.get("page", "1")))
            elif url.path == "/api/year" and re.fullmatch(r"\d{4}", q.get("y", "")) and 1940 <= int(q["y"]) <= date.today().year:
                status, data = 200, by_year(int(q["y"]))
            elif url.path == "/api/boxoffice":
                status, data = 200, xmas.latest()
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
        httpd = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        sys.exit(f"{PORT}번 포트를 이미 쓰고 있습니다. 켜 둔 서버가 있는지 확인해 주세요.")
    print(f"열기: http://127.0.0.1:{PORT}   끄기: Ctrl+C", flush=True)
    if "--no-open" not in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{PORT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
