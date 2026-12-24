"""영화 사이트 6개를 GitHub Pages에서 도는 형태로 만든다. 실행: python pages_build.py

서버가 하던 조회를 미리 해서 ../movie 폴더에 자료 파일로 저장하고, 화면은 그 파일을 읽게 바꾼다.
키는 .env나 환경변수에서 읽고 결과 파일에는 넣지 않는다. 원래 사이트 파일은 고치지 않는다.
"""
import importlib.util
import itertools
import json
import os
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

sys.dont_write_bytecode = True
import boxoffice_server as box  # noqa: E402
import christmas2_server as xmas2  # noqa: E402
import cinema_server as cinema  # noqa: E402

site, xmas, HERE = box.site, xmas2.xmas, box.site.HERE
spec = importlib.util.spec_from_file_location("night_server", HERE / "movie-night" / "server.py")
night = importlib.util.module_from_spec(spec)
spec.loader.exec_module(night)

OUT = HERE.parent / "movie"
NEW = HERE.parent / "movie.new"  # 다 만든 뒤에 바꿔 끼워, 중간에 실패해도 예전 결과가 남는다.
PAGES = {"lab": "index.html", "boxoffice": "boxoffice.html", "christmas": "christmas.html", "christmas2": "christmas2.html",
         "cinema": "cinema.html", "night": "movie-night/index.html"}
YEARS = (1988, 1990, 1993, 2000, 2003, 2004, 2006, 2009, 2019)
WORK = ThreadPoolExecutor(12)


def keys():
    env = {**site.read_env(), **{k: os.environ[k] for k in ("TMDB_API_KEY", "KOBIS_API_KEY") if os.environ.get(k)}}
    missing = [k for k in ("TMDB_API_KEY", "KOBIS_API_KEY") if not env.get(k)]
    if missing:
        sys.exit(f"키가 없습니다: {', '.join(missing)}")
    site.KEY, box.KEY, night.KEYS = env["TMDB_API_KEY"], env["KOBIS_API_KEY"], env
    return [env["TMDB_API_KEY"], env["KOBIS_API_KEY"]]


def save(name, data):
    path = NEW / "data" / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def optional(what, job, default):
    """한 부분을 못 받아도 나머지는 만든다. 빠진 것은 알린다."""
    try:
        return job()
    except (site.ApiError, night.ApiError) as e:
        print(f"빠짐: {what}: {e}", flush=True)
        return default


def film(movie_id):
    """상세 자료 하나와, 검색과 골라보기에 쓰는 요약 하나."""
    try:
        full = night.detail(movie_id)
        raw = night.tmdb(f"movie/{movie_id}", append_to_response="credits,videos,recommendations,release_dates,watch/providers",
                         include_video_language="ko,en,null")
    except (night.ApiError, KeyError, TypeError, ValueError):
        return None
    if raw.get("adult"):
        return None
    kr = next((r["release_dates"] for r in raw["release_dates"]["results"] if r["iso_3166_1"] == "KR"), [])
    full["krDate"] = min((r["release_date"][:10] for r in kr if r["type"] in (2, 3)), default="")
    known = set(filter(None, night.OTTS.values()))
    flat = raw["watch/providers"]["results"].get("KR", {}).get("flatrate", [])
    brief = {**site.card(raw), "original": full["original"], "g": [g["id"] for g in raw["genres"]], "run": full["runtime"],
             "lang": raw.get("original_language") or "", "pop": raw.get("popularity") or 0,
             "ott": [str(p["provider_id"]) for p in flat if str(p["provider_id"]) in known], "clip": (full["clips"] or [None])[0]}
    return full, brief


def collect():
    ticket = optional("예매율", night.booking, None)
    if ticket:
        night.booking = lambda: ticket  # 영화마다 KOBIS 누리집을 다시 읽지 않게 한다.
        save("booking", ticket)
    else:
        def closed():
            raise night.ApiError("예매율을 불러오지 못했습니다")
        night.booking = closed

    lists, ids = {}, set()

    def pages(name, job, last):
        rows = []
        for n in range(1, last + 1):
            d = job(n)
            rows += [m["id"] for m in d["items"]]
            if not d.get("more"):
                break
        lists[name] = list(dict.fromkeys(rows))
        ids.update(rows)

    for kind, last in (("now", 2), ("soon", 1), ("week", 2), ("popular", 2), ("top", 2)):
        pages(f"night-{kind}", lambda n, k=kind: night.listing(k, n), last)
    for kind, last in (("popular", 2), ("now", 2), ("upcoming", 2), ("day", 2), ("week", 2), ("good", 2)):
        pages(f"lab-{kind}", lambda n, k=kind: site.listing(k, n), last)
    pages("ring", lambda n: night.ring(), 1)

    asks = [dict(mood=m, taste=t, land=l, time="any", ott="any") for m, t, l in itertools.product(night.MOODS, night.TASTES, ("any", "ko"))]
    asks += [dict(mood=m, taste="known", land="any", time="any", ott=o) for m, o in itertools.product(night.MOODS, night.OTTS) if o != "any"]
    for d in WORK.map(lambda q: optional("골라보기", lambda: night.find(q, 1), {"items": []}), asks):
        ids.update(m["id"] for m in d["items"])

    showing = optional("상영작", cinema.showing, None)
    if showing:
        save("showing", showing)
        ids.update(m["id"] for m in showing["items"])
    for m in (ticket or {"items": []})["items"]:
        if m["movie"]:
            ids.add(m["movie"]["id"])
    for day in ["", *box.last_week(), "weekend"]:
        d = optional(f"박스오피스 {day}", lambda: night.boxoffice(day), None)
        if d:
            save(f"night-box-{day or 'latest'}", d)
            ids.update(m["movie"]["id"] for m in d["items"] if m["movie"])
        if day != "weekend":
            d = optional(f"박스오피스 {day}", lambda: box.boxoffice(day), None)
            if d:
                save(f"box-{day or 'latest'}", d)
    d = optional("박스오피스", xmas.latest, None)
    if d:
        save("xmas-box", d)
    for who in xmas.GENRE:
        for page in (1, 2, 3):
            d = xmas.movies(who, page)
            d["more"] = d["more"] and page < 3
            save(f"xmas-{who}-{page}", d)
            if not d["more"]:
                break
    for year in YEARS:
        save(f"xmas-year-{year}", xmas2.by_year(year))

    films = [f for f in WORK.map(film, sorted(ids)) if f]
    have = {b["id"] for _, b in films}
    if len(have) < 100:
        sys.exit(f"영화 자료를 {len(have)}편만 받아서 멈췄습니다")
    people = {}
    for full, brief in films:
        full["similar"] = [m for m in full["similar"] if m["id"] in have]
        save(f"m/{full['id']}", full)
        for job, group in (("Acting", full["cast"]), ("Directing", full["directors"])):
            for p in group:
                one = people.setdefault(p["id"], [p["name"], p["photo"], job, []])
                if full["id"] not in one[3]:
                    one[3].append(full["id"])
    save("people", people)
    save("catalog", [b for _, b in films])
    save("lists", {k: [i for i in v if i in have] for k, v in lists.items()})
    now = datetime.now(timezone(timedelta(hours=9)))
    save("info", {"at": now.strftime("%Y-%m-%d %H:%M"), "films": len(have)})
    return len(have)


def change(text, old, new, count=1):
    if text.count(old) != count:
        sys.exit(f"화면 파일이 바뀌어 고칠 곳을 찾지 못했습니다: {old[:60]}")
    return text.replace(old, new)


def screens():
    for slug, source in PAGES.items():
        s = (HERE / source).read_text(encoding="utf-8")
        s, n = re.subn(r"서버에 연결하지 못했어요\. [\w.-]+(?:가|이) 켜져 있는지 확인해 주세요", "자료를 불러오지 못했어요. 인터넷 연결을 확인해 주세요", s)
        if n != 1:
            sys.exit(f"{source}: 안내 문구를 찾지 못했습니다")
        s = s.replace('"/lib/', '"../lib/')
        if slug == "night":  # 상세페이지 주소를 /movie/번호 대신 ?m=번호로 쓴다.
            s = change(s, r"const PAGE=/^\/movie\/(\d{1,9})$/", r"const PAGE=/^\?m=(\d{1,9})$/")
            s = s.replace("PAGE.test(location.pathname)", "PAGE.test(location.search)")
            s = change(s, "location.pathname.match(PAGE)", "location.search.match(PAGE)")
            s = change(s, '"/movie/"+id', 'location.pathname+"?m="+id')
            s = change(s, '"","/"+a.getAttribute("href")', '"",location.pathname+a.getAttribute("href")')
            s = change(s, 'history.pushState(null,"","/")', 'history.pushState(null,"",location.pathname)')
            s = change(s, "<li><div><b>켜기</b><code>movie-night</code> 폴더의 <code>start.bat</code>을 두 번 누르면 이 화면이 열려요.</div></li>", "")
            s = change(s, "<li><div><b>끄기</b>함께 열린 검은 창을 닫으면 꺼져요.</div></li>", "")
            s = change(s, "이렇게 켜고 써요", "이렇게 써요")
            s = s.replace("실행 방법", "사용 방법")
        s = change(s, "</head>", f'<script>window.SITE="{slug}"</script><script src="../static.js"></script>\n</head>')
        (NEW / slug).mkdir(parents=True)
        (NEW / slug / "index.html").write_text(s, encoding="utf-8", newline="\n")
    (NEW / "lib").mkdir()
    for old, new in (("movie-night/lib/three-0.188.0.min.js", "three.js"), ("movie-night/lib/film-leader.js", "film-leader.js"),
                     ("movie-night/lib/three-LICENSE.txt", "three-LICENSE.txt"), ("movie-night/lib/threeui-LICENSE.txt", "threeui-LICENSE.txt")):
        shutil.copyfile(HERE / old, NEW / "lib" / new)
    shutil.copyfile(HERE / "pages_static.js", NEW / "static.js")
    rules = {"moods": night.MOODS, "times": night.TIMES, "otts": night.OTTS, "tastes": night.TASTES}
    save("rules", rules)


if __name__ == "__main__":
    secret = keys()
    if NEW.exists():
        shutil.rmtree(NEW)
    NEW.mkdir()
    screens()
    total = collect()
    for f in NEW.rglob("*"):
        if f.is_file() and any(k in f.read_text(encoding="utf-8", errors="ignore") for k in secret):
            sys.exit(f"결과 파일에 키가 들어 있어 멈췄습니다: {f.name}")
    if OUT.exists():
        shutil.rmtree(OUT)
    NEW.rename(OUT)
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"완료: 영화 {total}편, {size / 1e6:.1f}MB", flush=True)
