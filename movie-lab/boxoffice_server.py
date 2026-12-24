"""최근 7일 국내 박스오피스 서버. 실행: python boxoffice_server.py

키는 같은 폴더의 .env에서 읽고 브라우저에는 보내지 않는다.
.env 읽기와 TMDB 조회는 영화 사이트의 server.py에 있는 것을 가져다 쓴다(그 파일은 바꾸지 않음).
"""
import json
import re
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.dont_write_bytecode = True
import server as site  # noqa: E402

PORT = 8781
KOBIS = "https://www.kobis.or.kr/kobisopenapi/webservice/rest/boxoffice/searchDailyBoxOfficeList.json"
KEY = ""
POOL = ThreadPoolExecutor(5)
CACHE, LOCK = {}, threading.Lock()


def last_week():
    """어제부터 거꾸로 7일. 오늘 집계는 내일 나온다."""
    today = datetime.now(timezone(timedelta(hours=9))).date()
    return [(today - timedelta(days=n)).strftime("%Y%m%d") for n in range(1, 8)]


def kobis(day):
    if not KEY:
        raise site.ApiError(".env 파일에 KOBIS_API_KEY가 없습니다. 키를 넣고 서버를 다시 켜 주세요")
    with LOCK:
        hit = CACHE.get(day)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        with urllib.request.urlopen(f"{KOBIS}?{urllib.parse.urlencode({'key': KEY, 'targetDt': day})}", timeout=15) as res:
            data = json.loads(res.read())
    except OSError as e:  # 주소에 키가 있으므로 원인 종류만 알린다.
        raise site.ApiError(f"영화진흥위원회에 연결하지 못했습니다 ({type(e).__name__})") from None
    except ValueError:
        raise site.ApiError("영화진흥위원회 응답을 읽지 못했습니다") from None
    if "faultInfo" in data:
        raise site.ApiError(f"영화진흥위원회 오류: {data['faultInfo'].get('message', '원인을 알 수 없습니다')}")
    rows = data["boxOfficeResult"]["dailyBoxOfficeList"]
    if rows:  # 아직 집계 전인 빈 결과는 기억하지 않는다.
        with LOCK:
            CACHE[day] = (time.time() + 1800, rows)
    return rows


def plain(title):
    """띄어쓰기와 문장부호 차이만 무시한다."""
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", title or "")).lower()


def poster(title, opened):
    """제목과 개봉연도가 모두 같은 영화가 딱 하나일 때만 포스터를 돌려준다."""
    want, year = plain(title), opened[:4]
    if not want or not re.fullmatch(r"\d{4}", year):
        return None
    found = site.tmdb("search/movie", query=title, region="KR", include_adult="false")["results"]
    same = [m for m in found if want in (plain(m.get("title")), plain(m.get("original_title")))
            and (m.get("release_date") or "")[:4] == year]
    return same[0].get("poster_path") if len(same) == 1 else None


def boxoffice(day):
    days = last_week()
    day = day or days[0]
    if day not in days:
        raise site.ApiError("최근 7일 안의 날짜만 볼 수 있습니다", 400)
    rows, failed = kobis(day), []

    def one(m):
        try:
            image = poster(m["movieNm"], m["openDt"])
        except site.ApiError as e:  # 포스터를 못 찾아도 순위는 보여준다.
            failed.append(str(e))
            image = None
        return {"rank": int(m["rank"]), "move": int(m["rankInten"]), "isNew": m["rankOldAndNew"] == "NEW",
                "title": m["movieNm"], "opened": m["openDt"].strip(), "audience": int(m["audiCnt"]),
                "total": int(m["audiAcc"]), "sales": int(m["salesAmt"]), "poster": image}

    return {"date": day, "dates": days, "items": list(POOL.map(one, rows)), "posterError": failed[0] if failed else ""}


class Handler(BaseHTTPRequestHandler):
    send, log_message = site.Handler.send, site.Handler.log_message

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        try:
            if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
                raise site.ApiError("허용되지 않은 주소입니다", 403)
            if url.path in ("/", "/boxoffice.html"):
                return self.send(200, (site.HERE / "boxoffice.html").read_bytes(), "text/html")
            if url.path != "/api/boxoffice":
                raise site.ApiError("없는 주소입니다", 404)
            status, data = 200, boxoffice(dict(urllib.parse.parse_qsl(url.query)).get("date", ""))
        except site.ApiError as e:
            status, data = e.status, {"error": str(e)}
        except (KeyError, TypeError, ValueError, AttributeError):
            status, data = 502, {"error": "받은 자료의 형식이 예상과 다릅니다"}
        self.send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")


if __name__ == "__main__":
    env = site.read_env()
    KEY, site.KEY = env.get("KOBIS_API_KEY", ""), env.get("TMDB_API_KEY", "")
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
