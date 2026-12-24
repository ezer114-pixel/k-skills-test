"""관심 종목 화면용 로컬 서버 (이 컴퓨터에서만 접속 가능, 추가 설치 없음)

실행:  python stock-server.py   ->  http://127.0.0.1:8770
인증키: 환경변수 DATA_GO_KR_KEY. 없으면 실행할 때 물어보며, 파일에는 저장하지 않는다.

- 5일·1년 주가: 공공데이터포털 금융위원회 주식시세정보 (하루 단위 확정 시세)
- 영상:     YouTube Data API로 회사 공식 채널의 최신 영상만. 환경변수 YOUTUBE_API_KEY가 있어야 함. 조회만 하고 내려받지 않음
- 뉴스:     naver-news-search 스킬의 k-skill-proxy (실패해도 자동 재시도하지 않음)
- 썸네일:   기사 페이지 앞부분에서 대표 이미지(og:image) 주소만 읽음. 본문과 이미지는 저장하지 않음
- 실시간:   네이버 증권 화면이 쓰는 주소 (공식 공개 API가 아니라 예고 없이 바뀔 수 있음)
"""
import getpass
import hashlib
import html
import ipaddress
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 8770
PAGE = Path(__file__).with_name("관심종목_주가.html")
STOCKS = {"005930": "삼성전자", "000660": "SK하이닉스", "035420": "NAVER"}
DAILY = "https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V3/getStockPriceInfo_V3"
LIBS = ("lightweight-charts-5.4.0.min.js", "echarts-6.1.0.min.js", "three-0.188.0.min.js")
DAYS = {"/api/daily": 5, "/api/history": 320}  # 320거래일: 1년 + 60일 이동평균에 필요한 앞부분
LIVE = "https://polling.finance.naver.com/api/realtime/domestic/stock/"
MINUTE = "https://api.stock.naver.com/chart/domestic/item/{}/minute"
NEWS = "https://k-skill-proxy.nomadamas.org/v1/naver-news/search"
YOUTUBE = "https://www.googleapis.com/youtube/v3/"
# 각 회사 홈페이지(news.samsung.com/kr, skhynix.com, navercorp.com)가 연결한 공식 채널. 2026-12-23 확인
CHANNELS = {
    "005930": "UC2C-970d2o-YGLPqsG6FcWQ",  # 삼성전자 뉴스룸 @samsungnewsroom
    "000660": "UCltyil2FaQZZ4kUNinKkKmw",  # SK하이닉스 @skhynix
    "035420": "UCjyYouHWnID_L4QaQ6U4voQ",  # 네이버 @naverofficial
}
NEWS_WORDS = {"005930": ("삼성전자",), "000660": ("SK하이닉스", "하이닉스"), "035420": ("네이버", "NAVER")}
KEY = ""
YT_KEY = ""

_cache = {}
_locks = {}
_links = {}
_guard = threading.Lock()


class SourceError(Exception):
    status = 502


def public_only(url):
    """기사 주소가 내부망을 가리키면 열지 않는다."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("허용되지 않은 주소")
    for info in socket.getaddrinfo(parts.hostname, None):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("허용되지 않은 주소")


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_only(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class NotFound(SourceError):
    status = 404


def cached(name, seconds, load):
    """같은 자료를 짧은 시간에 여러 번 요청하지 않는다. 실패는 저장하지 않는다."""
    with _guard:
        lock = _locks.setdefault(name, threading.Lock())
    with lock:
        hit = _cache.get(name)
        if hit and time.monotonic() - hit[0] < seconds:
            return hit[1]
        value = load()
        _cache[name] = (time.monotonic(), value)
        return value


def fetch(url, source):
    # 오류 문구에 주소를 넣지 않는다(주소에 인증키가 들어 있음).
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=8) as res:
                raw = res.read()
        except urllib.error.HTTPError:
            raise
        except OSError:  # 연결이 잠깐 끊긴 경우 한 번만 다시 시도한다.
            with urllib.request.urlopen(req, timeout=12) as res:
                raw = res.read()
    except urllib.error.HTTPError as e:
        raise SourceError(f"{source} 응답 오류 (HTTP {e.code})") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        why = getattr(e, "reason", None) or type(e).__name__
        raise SourceError(f"{source} 연결 실패 ({why})") from None
    try:
        return json.loads(raw)
    except ValueError:
        raise SourceError(f"{source}이(가) JSON이 아닌 응답을 보냈습니다") from None


def load_daily(code, count):
    source = "공공데이터포털"
    if not KEY:
        raise SourceError("인증키가 없습니다. DATA_GO_KR_KEY를 설정하고 서버를 다시 켜 주세요")
    query = urllib.parse.urlencode({
        "serviceKey": KEY, "numOfRows": count, "pageNo": 1, "resultType": "json", "srtnCd": code})
    data = fetch(f"{DAILY}?{query}", source)
    try:
        head = data["response"]["header"]
        if head["resultCode"] != "00":
            raise SourceError(f"{source} 오류 {head['resultCode']}: {head.get('resultMsg', '')}")
        if int(data["response"]["body"]["totalCount"]) == 0:
            raise NotFound(f"{code} 종목을 찾지 못했습니다. 코드를 다시 확인해 주세요 (ETF·ETN은 이 자료에 없습니다)")
        items = data["response"]["body"]["items"]["item"]
        rows = [{
            "date": r["basDt"], "open": int(r["mkp"]), "high": int(r["hipr"]),
            "low": int(r["lopr"]), "close": int(r["clpr"]), "change": int(r["vs"]),
            "rate": float(r["fltRt"]), "volume": int(r["trqu"]),
        } for r in items if r["srtnCd"] == code]
    except (KeyError, TypeError, ValueError):
        raise SourceError(f"{source} 응답 형식이 예상과 다릅니다") from None
    if not rows:
        raise SourceError(f"{source}에 이 종목 자료가 없습니다")
    rows.sort(key=lambda r: r["date"])
    # 전 거래일 종가와 기준가가 다르면 액면분할이나 빠진 날짜가 있다는 뜻이라 화면에 알린다.
    breaks = [b["date"] for a, b in zip(rows, rows[1:]) if b["close"] - b["change"] != a["close"]]
    return {"name": items[0]["itmsNm"], "market": items[0].get("mrktCtg", ""), "rows": rows, "breaks": breaks}


def load_quote(code):
    source = "네이버 증권"
    data = fetch(LIVE + code, source)
    try:
        d = data["datas"][0]
        if d["itemCode"] != code:
            raise SourceError(f"{source}이(가) 다른 종목을 보냈습니다")
        sign = {"1": 1, "2": 1, "3": 0, "4": -1, "5": -1}[d["compareToPreviousPrice"]["code"]]
        price = int(d["closePriceRaw"])
        change = sign * abs(int(d["compareToPreviousClosePriceRaw"]))
        return {"price": price, "change": change, "prev": price - change,
                "rate": sign * abs(float(d["fluctuationsRatioRaw"])),
                "status": d["marketStatus"], "at": d["localTradedAt"]}
    except (KeyError, IndexError, TypeError, ValueError):
        raise SourceError(f"{source} 응답 형식이 예상과 다릅니다") from None


def load_minutes(code):
    source = "네이버 증권 분 단위 차트"
    data = fetch(MINUTE.format(code), source)
    try:
        return [{"t": p["localDateTime"], "p": p["currentPrice"]} for p in data]
    except (KeyError, TypeError):
        raise SourceError(f"{source} 응답 형식이 예상과 다릅니다") from None


def load_news(code):
    """스킬 지침: 최신순은 sort=date, 원문 링크 우선, 제목은 받은 그대로, 오류가 나도 재시도하지 않는다."""
    words = NEWS_WORDS[code]
    query = urllib.parse.urlencode({"q": words[0], "display": 100, "sort": "date"})
    try:
        req = urllib.request.Request(f"{NEWS}?{query}", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as res:
            data = json.loads(res.read())
        found = data["items"]
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read())
            detail = body.get("message") or body.get("error") or ""
        except (ValueError, AttributeError, OSError):
            detail = ""
        wait = e.headers.get("Retry-After")
        tail = f" {wait}초 뒤에 다시 눌러 주세요" if wait and wait.isdigit() else ""
        raise SourceError(f"네이버 뉴스 검색 오류 (HTTP {e.code}) {detail}{tail}".strip()) from None
    except OSError as e:
        raise SourceError(f"네이버 뉴스 검색 연결 실패 ({getattr(e, 'reason', None) or type(e).__name__})") from None
    except (ValueError, KeyError, TypeError):
        raise SourceError("네이버 뉴스 검색 응답 형식이 예상과 다릅니다") from None
    items, seen = [], set()
    for it in found:
        link, title = it.get("original_link") or it.get("link") or "", it.get("title") or ""
        # 회사 이름이 본문에 스치기만 한 기사를 빼려고 제목에 이름이 있는 것만 쓴다.
        if not link.startswith(("http://", "https://")) or link in seen or title in seen:
            continue
        if not any(w in title for w in words):
            continue
        seen.update((link, title))
        key = hashlib.sha256(link.encode()).hexdigest()[:16]
        _links[key] = link
        items.append({"id": key, "title": title, "link": link, "at": it.get("pub_date_iso"),
                      "source": (urllib.parse.urlsplit(link).hostname or "").removeprefix("www.")})
        if len(items) == 15:
            break
    if not items:
        raise NotFound(f"제목에 '{words[0]}'이(가) 들어간 최신 뉴스를 찾지 못했습니다")
    return {"items": items, "fetched": datetime.now().astimezone().isoformat(timespec="seconds")}


def youtube(path, params):
    # 키는 주소가 아닌 헤더로 보내 기록이나 오류 문구에 남지 않게 한다.
    req = urllib.request.Request(f"{YOUTUBE}{path}?{urllib.parse.urlencode(params)}",
                                 headers={"X-Goog-Api-Key": YT_KEY, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return json.loads(res.read())["items"]
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read())["error"]
            codes = {d.get("reason", "") for d in err.get("errors", []) + err.get("details", [])}
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            codes = set()
        if codes & {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded", "RATE_LIMIT_EXCEEDED"}:
            why = "사용 한도를 넘었습니다. 한도가 초기화된 뒤 다시 눌러 주세요"
        elif codes & {"keyInvalid", "API_KEY_INVALID", "badRequest"}:
            why = "API 키가 올바르지 않습니다. YOUTUBE_API_KEY를 확인해 주세요"
        elif codes & {"accessNotConfigured", "SERVICE_DISABLED"}:
            why = "Google Cloud에서 YouTube Data API v3를 사용 설정해 주세요"
        elif e.code == 403:
            why = "이 키로는 사용할 수 없습니다. 키의 제한 설정을 확인해 주세요"
        else:
            why = "잠시 뒤 다시 눌러 주세요"
        raise SourceError(f"YouTube 조회 오류 (HTTP {e.code}) {why}") from None
    except OSError as e:
        raise SourceError(f"YouTube 연결 실패 ({getattr(e, 'reason', None) or type(e).__name__})") from None
    except (ValueError, KeyError, TypeError):
        raise SourceError("YouTube 응답 형식이 예상과 다릅니다") from None


def playable(v, channel):
    """공식 채널의 영상인지, 퍼가기, 공개, 지역, 연령 제한을 영상마다 확인한다."""
    st, info = v.get("status", {}), v.get("contentDetails", {})
    region = info.get("regionRestriction", {})
    return (v["snippet"]["channelId"] == channel and st.get("embeddable") is True
            and st.get("privacyStatus") == "public" and st.get("uploadStatus") == "processed"
            and v["snippet"].get("liveBroadcastContent", "none") == "none"
            and "KR" not in region.get("blocked", []) and "KR" in region.get("allowed", ["KR"])
            and info.get("contentRating", {}).get("ytRating") != "ytAgeRestricted")


def load_videos(code):
    if not YT_KEY:
        raise SourceError("YOUTUBE_API_KEY 환경변수가 없습니다. 설정한 뒤 서버를 다시 켜 주세요")
    channel = CHANNELS[code]
    # 채널 ID의 UC를 UU로 바꾸면 그 채널의 업로드 목록이다. 최신순으로 온다.
    found = youtube("playlistItems", {"part": "contentDetails", "playlistId": "UU" + channel[2:], "maxResults": 50})
    try:
        ids = [i["contentDetails"]["videoId"] for i in found]
        ids = [i for i in ids if re.fullmatch(r"[\w-]{11}", i)]
        details = youtube("videos", {"part": "snippet,status,contentDetails", "id": ",".join(ids)}) if ids else []
        good = [v for v in details if playable(v, channel) and re.search("[가-힣]", v["snippet"]["title"])]
        good.sort(key=lambda v: v["snippet"]["publishedAt"], reverse=True)
        items = []
        for v in good[:3]:
            s, thumbs = v["snippet"], v["snippet"].get("thumbnails", {})
            items.append({"id": v["id"], "title": s["title"], "channel": s["channelTitle"], "at": s["publishedAt"],
                          "length": v["contentDetails"].get("duration", ""), "license": v["status"].get("license", ""),
                          "thumb": (thumbs.get("medium") or thumbs.get("default") or {}).get("url", "")})
    except (KeyError, TypeError, AttributeError):
        raise SourceError("YouTube 응답 형식이 예상과 다릅니다") from None
    if not items:
        raise NotFound("공식 채널에서 여기서 재생할 수 있는 최근 영상을 찾지 못했습니다")
    return {"items": items}


def load_thumb(key):
    """기사 페이지 앞부분만 받아 대표 이미지 주소를 찾는다. 없거나 실패하면 이유를 돌려준다."""
    link = _links[key]
    try:
        public_only(link)
        req = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
        with urllib.request.build_opener(SafeRedirect).open(req, timeout=8) as res:
            base, head = res.geturl(), b""
            while len(head) < 400_000 and b"</head" not in head.lower():
                part = res.read(16_384)
                if not part:
                    break
                head += part
    except (OSError, ValueError):
        return {"image": None, "why": "기사 페이지를 열지 못함"}
    for tag in re.findall(r"<meta\b[^>]*>", head.decode("utf-8", "replace"), re.I):
        if re.search(r"""(?:property|name)\s*=\s*["']?(?:og:image|twitter:image)["'\s/>]""", tag, re.I):
            m = re.search(r"""content\s*=\s*(?:"([^"]+)"|'([^']+)')""", tag, re.I)
            if m:
                image = urllib.parse.urljoin(base, html.unescape((m[1] or m[2]).strip()))
                if image.startswith(("http://", "https://")):
                    return {"image": image}
    return {"image": None, "why": "대표 이미지가 없는 기사"}


def live(code):
    out = dict(cached(("quote", code), 6, lambda: load_quote(code)))
    try:
        out["points"] = cached(("minutes", code), 25, lambda: load_minutes(code))
    except SourceError as e:
        out["points"], out["pointsError"] = [], str(e)
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        # 다른 사이트가 주소를 바꿔치기해 접근하는 것을 막는다.
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return self.send(403, {"error": "허용되지 않은 주소입니다"})
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/":
            return self.send(200, PAGE.read_bytes(), "text/html")
        if url.path.startswith("/lib/") and url.path[5:] in LIBS:
            try:
                return self.send(200, PAGE.with_name("lib").joinpath(url.path[5:]).read_bytes(), "text/javascript")
            except OSError:
                return self.send(404, {"error": "차트 라이브러리 파일이 없습니다"})
        if url.path == "/api/thumb":
            key = urllib.parse.parse_qs(url.query).get("id", [""])[0]
            if key not in _links:
                return self.send(404, {"error": "모르는 기사입니다"})
            return self.send(200, cached(("thumb", key), 3600, lambda: load_thumb(key)))
        if url.path not in DAYS and url.path not in ("/api/live", "/api/news", "/api/videos"):
            return self.send(404, {"error": "없는 주소입니다"})
        code = urllib.parse.parse_qs(url.query).get("code", [""])[0]
        if not re.fullmatch(r"[0-9][0-9A-Z]{5}", code):
            return self.send(400, {"error": "종목코드는 6자리여야 합니다"})
        if url.path != "/api/daily" and code not in STOCKS:
            return self.send(400, {"error": "관심 종목이 아닙니다"})
        try:
            if url.path in DAYS:
                count = DAYS[url.path]
                self.send(200, cached(("daily", code, count), 600, lambda: load_daily(code, count)))
            elif url.path == "/api/videos":
                self.send(200, cached(("videos", code), 600, lambda: load_videos(code)))
            elif url.path == "/api/news":
                self.send(200, cached(("news", code), 180, lambda: load_news(code)))
            else:
                self.send(200, live(code))
        except SourceError as e:
            self.send(e.status, {"error": str(e)})


if __name__ == "__main__":
    KEY = os.environ.get("DATA_GO_KR_KEY", "").strip()
    if not KEY and sys.stdin.isatty():
        KEY = getpass.getpass("공공데이터포털 인증키(입력해도 보이지 않음): ").strip()
    KEY = urllib.parse.unquote(KEY)
    YT_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()
    print(f"http://127.0.0.1:{PORT} 에서 실행 중 (끄기: Ctrl+C)", flush=True)
    if not KEY:
        print("인증키가 없어 5일 주가는 조회되지 않습니다.", flush=True)
    if not YT_KEY:
        print("YOUTUBE_API_KEY가 없어 유튜브 영상은 조회되지 않습니다.", flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
