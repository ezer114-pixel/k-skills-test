/* GitHub Pages용: 서버에 묻던 /api/ 요청을 미리 저장한 자료 파일로 답한다. */
(() => {
  "use strict";
  const real = window.fetch.bind(window), base = new URL("data/", document.currentScript.src), kept = new Map();
  class Miss extends Error {}
  const load = name => {
    if (!kept.has(name)) kept.set(name, real(new URL(name + ".json", base)).then(r => {
      if (r.status === 404) throw new Miss("저장해 둔 자료에 없는 내용이에요");
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    }).catch(e => { kept.delete(name); throw e; }));
    return kept.get(name);
  };
  const CARD = ["id", "title", "date", "score", "votes", "poster", "backdrop", "overview"];
  const card = m => Object.fromEntries(CARD.map(k => [k, m[k]]));
  const book = async () => new Map((await load("catalog")).map(m => [m.id, m]));
  const cut = (rows, page, size = 20) => ({ items: rows.slice((page - 1) * size, page * size), more: page * size < rows.length });
  const list = async (name, page) => { const all = await book(); return cut(((await load("lists"))[name] || []).map(i => card(all.get(i))), page); };
  const plain = s => s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
  const lookup = async text => {
    const want = plain(text), rows = [];
    if (want) for (const m of await load("catalog")) {
      const a = plain(m.title), b = plain(m.original), at = a === want || b === want ? 0 : a.startsWith(want) || b.startsWith(want) ? 1 : a.includes(want) || b.includes(want) ? 2 : 9;
      if (at < 9) rows.push([at, m]);
    }
    return rows.sort((x, y) => x[0] - y[0] || y[1].votes - x[1].votes).map(r => card(r[1]));
  };
  const near = async ids => {  /* 좋아한 영화마다 저장된 추천을 모아, 여러 번 겹친 영화를 앞에 둔다 */
    const why = new Map(), all = await book();
    for (const id of ids) {
      let d; try { d = await load("m/" + id); } catch (e) { if (e instanceof Miss) continue; throw e; }
      for (const m of d.similar) if (!ids.includes(m.id)) why.set(m.id, [...(why.get(m.id) || []), id]);
    }
    return [...why].map(([id, w]) => ({ ...card(all.get(id)), why: w })).sort((a, b) => b.why.length - a.why.length || b.score * Math.min(b.votes, 500) - a.score * Math.min(a.votes, 500)).slice(0, 40);
  };
  const find = async (q, page) => {
    const { moods, times, otts, tastes } = await load("rules"), r = { ...moods[q.mood], ...times[q.time], ...tastes[q.taste] }, ko = q.land === "ko";
    if (ko) { r["vote_count.gte"] = { known: 20, best: 100, hidden: 15 }[q.taste]; if (q.taste === "hidden") r["vote_count.lte"] = 100; }
    const has = (m, rule) => rule.includes("|") ? rule.split("|").some(g => m.g.includes(+g)) : rule.split(",").every(g => m.g.includes(+g));
    const now = new Date().toLocaleDateString("sv-SE"), ott = otts[q.ott];
    const rows = (await load("catalog")).filter(m => m.date && m.date <= now && has(m, r.with_genres) && !r.without_genres.split(",").some(g => m.g.includes(+g))
      && !(m.run < r["with_runtime.gte"]) && !(m.run > r["with_runtime.lte"]) && !(m.votes < r["vote_count.gte"]) && !(m.votes > r["vote_count.lte"]) && !(m.score < r["vote_average.gte"])
      && (!ott || m.ott.includes(ott)) && (!ko || m.lang === "ko") && (q.taste !== "hidden" || /[가-힣]/.test(m.title)));
    rows.sort(r.sort_by.startsWith("vote") ? (a, b) => b.score - a.score : (a, b) => b.pop - a.pop);
    return { ...cut(rows.map(card), page), total: rows.length, pages: Math.max(1, Math.ceil(rows.length / 20)) };
  };
  const film = async (site, id) => {
    const d = await load("m/" + id);
    if (site === "night") return d;
    const out = { ...d, overview: d.story, trailers: d.clips, trailer: d.clips[0] ? { key: d.clips[0], name: d.title + " 예고편" } : null };
    if (site === "lab") { const all = await book(); out.similar = d.similar.slice(0, 10).map(m => card(all.get(m.id))); }
    return out;
  };
  async function answer(site, path, q) {
    const page = +(q.page || 1);
    if (path === "movie") return film(site, q.id);
    if (site === "lab") {
      if (path === "list") return list("lab-" + q.kind, page);
      if (path === "trailers") {
        const all = await book(), L = await load("lists"), ids = [...new Set([...L["lab-now"].slice(0, 12), ...L["lab-upcoming"].slice(0, 12)])];
        return { items: ids.map(i => all.get(i)).filter(m => m.clip).map(m => ({ ...card(m), trailer: { key: m.clip, name: m.title + " 예고편" } })), more: false };
      }
      if (path === "recommend") return { items: await near(q.ids.split(",").map(Number)), more: false };
      if (path === "search") {
        const rows = await lookup(q.q), out = { ...cut(rows, page), total: rows.length };
        if (page === 1 && rows.length) out.similar = { title: rows[0].title, items: (await near([rows[0].id])).slice(0, 12) };
        return out;
      }
    }
    if (site === "boxoffice" && path === "boxoffice") return load("box-" + (q.date || "latest"));
    if (site.startsWith("christmas")) {
      if (path === "movies") return load(`xmas-${q.who}-${page}`);
      if (path === "year") return load("xmas-year-" + q.y);
      if (path === "boxoffice") return load("xmas-box");
    }
    if (site === "cinema" && path === "showing") return load("showing");
    if (site === "night") {
      if (path === "ring") return { items: (await list("ring", 1)).items };
      if (path === "list") return list("night-" + q.kind, page);
      if (path === "find") return find(q, page);
      if (path === "boxoffice") return load("night-box-" + (q.day || "latest"));
      if (path === "booking") return load("booking");
      if (path === "foryou") return { items: await near(q.ids.split(",").map(Number)) };
      if (path === "search") {
        const want = plain(q.q), people = want ? Object.entries(await load("people")).filter(([, p]) => plain(p[0]).includes(want)).sort((a, b) => b[1][3].length - a[1][3].length).slice(0, 6) : [];
        return { ...cut(await lookup(q.q), page), people: people.map(([id, p]) => ({ id: +id, name: p[0], photo: p[1], job: p[2] })) };
      }
      if (path === "person") {
        const p = (await load("people"))[q.id], all = await book();
        if (!p) throw new Miss("저장해 둔 자료에 없는 인물이에요");
        return { name: p[0], photo: p[1], born: "", items: p[3].map(i => card(all.get(i))).sort((a, b) => b.votes - a.votes) };
      }
    }
    throw new Miss("없는 주소예요");
  }
  window.fetch = async (to, options) => {
    if (typeof to !== "string" || !to.startsWith("/api/")) return real(to, options);
    const u = new URL(to, location.origin), reply = (d, status = 200) => new Response(JSON.stringify(d), { status, headers: { "Content-Type": "application/json" } });
    try { return reply(await answer(window.SITE, u.pathname.slice(5), Object.fromEntries(u.searchParams))); }
    catch (e) { if (e instanceof Miss) return reply({ error: e.message }, 404); throw e; }
  };
  addEventListener("DOMContentLoaded", async () => {
    let d; try { d = await load("info"); } catch { return; }
    const p = document.createElement("p"), a = document.createElement("a");
    p.style.cssText = "position:relative;z-index:1;margin:0;padding:14px 18px;text-align:center;font-size:14px;line-height:1.6;background:#11151f;color:#c9d2e3";
    a.href = "../../"; a.textContent = "처음 화면으로"; a.style.cssText = "color:#fff;text-underline-offset:3px";
    p.append(`${d.at.replace(/^(\d+)-0?(\d+)-0?(\d+)/, "$1년 $2월 $3일")}에 저장한 자료예요. 검색과 추천은 저장된 영화 ${d.films.toLocaleString("ko-KR")}편 안에서 찾아요. `, a);
    document.body.append(p);
  });
})();
