# -*- coding: utf-8 -*-
"""분석 자료(data/research.json) 갱신 도구. 사람과 클로드 예약 작업이 함께 씁니다.

사용:
  python scripts/research_tool.py context            지금 시세·오늘 판단·뉴스·일정·이전 판단을 한 화면에 정리(갱신 전에 읽기)
  python scripts/research_tool.py validate [--prev F] 형식·출처·금지 문자·추천일 가격 불변을 검사(오류면 종료 코드 1)
  python scripts/research_tool.py finalize [--prev F] 갱신 시각·버전 기록, 지난 브리핑을 기록으로 옮김, 검사, index.html 반영

--prev 를 주지 않으면 git 의 HEAD 판(data/research.json)을 이전 판으로 씁니다.
외부 패키지 없이 표준 라이브러리만 씁니다.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESEARCH = os.path.join(BASE, "data", "research.json")
LATEST = os.path.join(BASE, "data", "latest_briefing.json")
KST = timezone(timedelta(hours=9))
HOLD = ["005935.KS", "005930.KS", "353200.KS", "240810.KQ", "AMD", "CLS"]
NAME = {"005935.KS": "삼성전자우", "005930.KS": "삼성전자", "353200.KS": "대덕전자", "240810.KQ": "원익IPS", "AMD": "AMD", "CLS": "셀레스티카"}
MARKET = ["^KS11", "^SOX", "^IXIC", "NVDA", "000660.KS", "MU", "^VIX", "^TNX", "KRW=X", "HYG"]
FORBIDDEN = {"—": "긴 줄표(—)", "–": "짧은 줄표(–)", "…": "말줄임표(…)"}
BAD_WORDS = ("undefined", "NaN", "[object")
LIMITS = {"brief.head": 90, "brief.body": 420, "brief.kakao": 70, "brief.happened": 170, "brief.watch": 110}


def out(s: str = "") -> None:
    try:
        sys.stdout.write(s + "\n")
    except UnicodeEncodeError:
        sys.stdout.buffer.write((s + "\n").encode("utf-8"))


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def prev_research(arg: str | None) -> dict | None:
    if arg:
        return load(arg) if os.path.exists(arg) else None
    try:
        raw = subprocess.run(["git", "show", "HEAD:data/research.json"], cwd=BASE, capture_output=True, timeout=20)
        if raw.returncode == 0 and raw.stdout:
            return json.loads(raw.stdout.decode("utf-8"))
    except Exception:  # noqa: BLE001
        pass
    return None


def now_kst() -> datetime:
    return datetime.now(KST)


# ---------------------------------------------------------------- 검사
def walk_strings(obj, path="$"):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk_strings(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_strings(v, f"{path}[{i}]")


def walk_src(obj, path="$"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("src", "track_src", "contract_src") and isinstance(v, list):
                for s in v:
                    yield f"{path}.{k}", s
            else:
                yield from walk_src(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_src(v, f"{path}[{i}]")


def validate(R: dict, P: dict | None) -> tuple[list, list]:
    err, warn = [], []
    for k in ("version", "as_of", "updated_at", "brief", "outlook", "holdings", "picks", "calendar", "sources"):
        if k not in R:
            err.append(f"최상위 '{k}' 가 없습니다")
    if err:
        return err, warn
    try:
        ua = datetime.fromisoformat(R["updated_at"])
        if ua.tzinfo is None:
            err.append("updated_at 에 시간대(+09:00)가 없습니다")
        elif ua.astimezone(KST).strftime("%Y-%m-%d") != R["as_of"]:
            err.append(f"as_of({R['as_of']})가 updated_at 날짜와 다릅니다")
        if ua > now_kst() + timedelta(minutes=10):
            err.append("updated_at 이 미래 시각입니다")
    except Exception:  # noqa: BLE001
        err.append(f"updated_at 형식 오류: {R.get('updated_at')!r}")
    if sorted((R.get("holdings") or {}).keys()) != sorted(HOLD):
        err.append("holdings 의 종목 구성이 6종목과 다릅니다")
    # 금지 문자와 깨진 값
    for p, s in walk_strings(R):
        for ch, nm in FORBIDDEN.items():
            if ch in s:
                err.append(f"{nm} 사용: {p}: {s[:60]}")
        for w in BAD_WORDS:
            if w in s:
                err.append(f"'{w}' 문자열: {p}")
        if s.count("==") % 2:
            err.append(f"형광펜 표시(==)가 짝이 맞지 않습니다: {p}")
        if s.count("{{") != s.count("}}"):
            err.append(f"실시간 토큰 괄호가 짝이 맞지 않습니다: {p}")
    # 출처
    S = R.get("sources") or {}
    for k, v in S.items():
        if not isinstance(v, dict) or not v.get("n") or not str(v.get("u", "")).startswith("http"):
            err.append(f"출처 {k} 에 이름(n)이나 주소(u)가 없습니다")
    for p, sid in walk_src(R):
        if sid not in S:
            err.append(f"없는 출처 '{sid}' 참조: {p}")
    # 브리핑
    B = R.get("brief") or {}
    if not B.get("head"):
        err.append("brief.head 가 비었습니다")
    for key in ("head", "body", "kakao"):
        lim = LIMITS[f"brief.{key}"]
        if len(B.get(key) or "") > lim:
            err.append(f"brief.{key} 가 {lim}자를 넘습니다({len(B.get(key))}자)")
    ins = B.get("insights") or []
    if not (2 <= len(ins) <= 3):
        err.append(f"brief.insights(핵심 인사이트)는 2~3개여야 합니다({len(ins)}개). 사실 나열이 아니라 '그래서 무엇을 뜻하고 무엇을 하는가'입니다")
    for i, x in enumerate(ins):
        if not x.get("title") or not x.get("t") or not x.get("act"):
            err.append(f"brief.insights[{i}] 에 title(주장)·t(근거와 연결)·act(내 대응)가 모두 필요합니다")
        else:
            for k, lim in (("title", 70), ("t", 260), ("act", 160)):
                if len(x[k]) > lim:
                    err.append(f"brief.insights[{i}].{k} 가 {lim}자를 넘습니다({len(x[k])}자)")
    hp = B.get("happened") or []
    if not (2 <= len(hp) <= 6):
        err.append(f"brief.happened 는 2~6개여야 합니다({len(hp)}개)")
    for i, x in enumerate(hp):
        if not x.get("t") or not x.get("src"):
            err.append(f"brief.happened[{i}] 에 문장(t)이나 출처(src)가 없습니다")
        elif len(x["t"]) > LIMITS["brief.happened"]:
            err.append(f"brief.happened[{i}] 가 {LIMITS['brief.happened']}자를 넘습니다")
    for i, c in enumerate(B.get("changed") or []):
        if not (c.get("sym") or c.get("name")) or not c.get("from") or not c.get("to"):
            err.append(f"brief.changed[{i}] 에 sym/name, from, to 가 필요합니다")
    if len(B.get("watch") or []) > 4:
        err.append("brief.watch 는 4개까지입니다")
    for i, w in enumerate(B.get("watch") or []):
        if len(w) > LIMITS["brief.watch"]:
            err.append(f"brief.watch[{i}] 가 {LIMITS['brief.watch']}자를 넘습니다")
    # 1~3개월 전망(지금 당장의 관점)
    N = (R.get("outlook") or {}).get("near") or {}
    if not N.get("view"):
        err.append("outlook.near(1~3개월 전망)의 view 가 없습니다")
    ns = N.get("scen") or []
    if [x.get("id") for x in ns] != ["up", "flat", "down"] or sum(x.get("prob", 0) for x in ns) != 100:
        err.append("outlook.near.scen 은 up·flat·down 세 개이고 확률 합이 100이어야 합니다")
    if not (2 <= len(N.get("plan") or []) <= 8):
        err.append("outlook.near.plan(1~3개월 대응)은 2~8개여야 합니다")
    for s in HOLD:
        n = (((R.get("holdings") or {}).get(s) or {}).get("claude") or {}).get("near") or {}
        ok = n.get("view") and n.get("act") and n.get("lean") in ("up", "flat", "down") and isinstance(n.get("lo"), (int, float)) and isinstance(n.get("hi"), (int, float)) and n["lo"] < n["hi"]
        if not ok:
            err.append(f"{s} claude.near(1~3개월: view·lean(up/flat/down)·lo<hi·act)가 필요합니다")
    # 시나리오 확률
    O = R.get("outlook") or {}
    if O.get("scenarios") and sum(x.get("prob", 0) for x in O["scenarios"]) != 100:
        err.append("outlook.scenarios 확률 합이 100이 아닙니다")
    for s in HOLD:
        c = ((R["holdings"].get(s) or {}).get("claude")) or {}
        sc = c.get("scen") or []
        if sc and sum(x.get("prob", 0) for x in sc) != 100:
            err.append(f"{s} 시나리오 확률 합이 100이 아닙니다")
        for x in sc:
            if not (isinstance(x.get("lo"), (int, float)) and isinstance(x.get("hi"), (int, float)) and x["lo"] < x["hi"]):
                err.append(f"{s} 시나리오 {x.get('id')} 의 lo<hi 가 아닙니다")
        if c.get("tone") not in ("add", "hold", "trim", None):
            err.append(f"{s} claude.tone 은 add·hold·trim 중 하나")
    # 일정
    for i, e in enumerate(R.get("calendar") or []):
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(e.get("d", ""))):
            err.append(f"calendar[{i}].d 형식 오류: {e.get('d')!r}")
        if e.get("at") and not re.match(r"^\d{1,2}:\d{2}$", str(e["at"])):
            err.append(f"calendar[{i}].at 형식 오류: {e.get('at')!r}")
    # 추천: 추천일 가격(p0·d0)은 바꾸지 않습니다
    PK = R.get("picks") or {}
    items = PK.get("items") or []
    if not (3 <= len(items) <= 6):
        err.append(f"매수 추천(picks.items)은 3~6개여야 합니다({len(items)}개)")
    if PK.get("watch"):
        err.append("picks.watch(조건부 목록)는 쓰지 않습니다. 매수 추천이 아니면 빼고, 기록이 필요하면 closed 로 옮깁니다")
    for it in items:
        if it.get("sym") == "CASH":
            err.append("picks.items 에 현금(CASH)을 넣지 않습니다. 현금 몫은 시장 위험 단계가 화면에 보여 줍니다")
            continue
        if not isinstance(it.get("p0"), (int, float)) or not it.get("d0"):
            err.append(f"추천 {it.get('sym')} 에 p0·d0 가 없습니다")
        tg = it.get("target")
        if not (isinstance(tg, list) and len(tg) == 2 and all(isinstance(v, (int, float)) for v in tg) and tg[0] < tg[1]):
            err.append(f"추천 {it.get('sym')} 에 12개월 목표 target [낮은값, 높은값] 이 필요합니다")
        if not isinstance(it.get("review"), (int, float)):
            err.append(f"추천 {it.get('sym')} 에 재검토 가격 review 가 필요합니다")
        if not it.get("tv"):
            err.append(f"추천 {it.get('sym')} 에 실시간 시세용 tv 심볼이 필요합니다")
        if not it.get("check"):
            err.append(f"추천 {it.get('sym')} 에 이번 점검 내용 check(무엇을 다시 봤고 왜 여전히 매수인지)가 필요합니다")
        elif len(it["check"]) > 200:
            err.append(f"추천 {it.get('sym')} check 가 200자를 넘습니다")
    for it in PK.get("closed") or []:
        if not (isinstance(it.get("exit"), (int, float)) and it.get("exit_d") and it.get("why")):
            err.append(f"뺀 추천 {it.get('sym')} 에 exit·exit_d·why 가 필요합니다")
    if P:
        def p0map(D):
            m = {}
            for k in ("items", "watch", "avoid", "closed"):
                for it in (D.get("picks") or {}).get(k) or []:
                    if it.get("sym") and it.get("p0") is not None:
                        m[(it["sym"], it.get("d0"))] = it["p0"]
            return m
        old, new = p0map(P), p0map(R)
        for key, v in old.items():
            if key in new and new[key] != v:
                err.append(f"추천일 가격이 바뀌었습니다: {key} {v} → {new[key]}")
            if key not in new:
                warn.append(f"추천 기록이 사라졌습니다: {key}. 빼는 추천은 picks.closed 로 옮겨 성적을 남깁니다")
        if R.get("version", 0) <= P.get("version", 0) and R.get("updated_at") == P.get("updated_at"):
            warn.append("버전과 갱신 시각이 이전 판과 같습니다(finalize 를 실행했나요?)")
    size = len(json.dumps(R, ensure_ascii=False).encode("utf-8"))
    if size > 220_000:
        warn.append(f"파일이 큽니다({size // 1000}KB). 오래된 사건·기록을 줄이세요")
    return err, warn


# ---------------------------------------------------------------- 정리 화면(context)
def fmt_px(sym: str, v) -> str:
    if not isinstance(v, (int, float)):
        return "-"
    if sym.endswith((".KS", ".KQ")):
        return f"{v:,.0f}원"
    if sym in ("^TNX",):
        return f"{v:.2f}%"
    if sym.startswith("^") or sym in ("KRW=X",):
        return f"{v:,.2f}"
    return f"${v:,.2f}"


def tv_quotes(tickers: dict) -> dict:
    """TradingView 스캐너(공개). 막혀 있으면 빈 값."""
    body = json.dumps({"symbols": {"tickers": list(tickers.values()), "query": {"types": []}},
                       "columns": ["close", "change", "price_52_week_high", "price_earnings_ttm"]}).encode()
    try:
        req = urllib.request.Request("https://scanner.tradingview.com/global/scan", data=body,
                                     headers={"Content-Type": "text/plain;charset=UTF-8", "User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            j = json.loads(r.read().decode("utf-8"))
        back = {v: k for k, v in tickers.items()}
        return {back[x["s"]]: x["d"] for x in j.get("data", []) if x["s"] in back}
    except Exception as e:  # noqa: BLE001
        return {"_err": str(e)[:80]}


def context() -> None:
    R, L = load(RESEARCH), load(LATEST)
    now = now_kst()
    out(f"# 갱신 정리 · {now:%Y-%m-%d %H:%M} KST")
    ua = R.get("updated_at")
    try:
        age = (now - datetime.fromisoformat(ua)).total_seconds() / 3600
        out(f"- 지난 분석 갱신: {ua} ({age:.1f}시간 전), version {R.get('version')}")
    except Exception:  # noqa: BLE001
        out(f"- 지난 분석 갱신: {ua}")
    out(f"- 서버 시세 갱신: {L.get('updated_at')} · 못 받은 항목 {L.get('failed')}")
    Q = L.get("quotes") or {}
    snap = ((R.get("brief") or {}).get("px")) or {}
    out("\n## 시세(서버, 국내 종가·미국 종가 기준) · 지난 브리핑 뒤 변화")
    for s in HOLD + MARKET:
        q = Q.get(s) or {}
        p = q.get("price")
        since = f" · 지난 갱신 뒤 {((p / snap[s]) - 1) * 100:+.1f}%" if isinstance(p, (int, float)) and isinstance(snap.get(s), (int, float)) and snap[s] else ""
        out(f"- {NAME.get(s, s)}: {fmt_px(s, p)} ({q.get('chg_pct', 0):+.2f}%, {q.get('date')}){since}")
    # 오늘 판단(규칙 엔진)
    out("\n## 오늘 판단(규칙 엔진, 화면과 같은 계산)")
    try:
        raw = subprocess.run(["node", os.path.join("scripts", "engine_cli.js")], cwd=BASE, capture_output=True, timeout=60)
        E = json.loads(raw.stdout.decode("utf-8"))
        rk = E.get("risk") or {}
        out(f"- 결론: {E.get('head')} {E.get('body')}")
        out(f"- 시장 위험: {rk.get('kakao')}")
        for s, it in (E.get("items") or {}).items():
            was = f"(어제 {it.get('from')})" if it.get("changed") else ""
            out(f"- {NAME.get(s, s)}: {it.get('level')}{was} · {it.get('act')} · 싼 정도 {it.get('V')} · 타이밍 {it.get('T')}")
    except Exception as e:  # noqa: BLE001
        out(f"- 엔진 실행 실패: {e}")
    # 클로드 판단과 시나리오 위치
    N = (R.get("outlook") or {}).get("near") or {}
    out("\n## 지금 1~3개월 전망(매번 새로 씀)")
    out(f"- view: {N.get('view')}")
    out("- 3개월 시나리오: " + " / ".join(f"{x.get('name')} {x.get('prob')}%" for x in N.get("scen") or []))
    for x in N.get("plan") or []:
        out(f"- 대응: {x}")
    out("\n## 지금 클로드 판단(종목별)과 시나리오 안 위치")
    for s in HOLD:
        c = (R["holdings"][s].get("claude")) or {}
        p = (Q.get(s) or {}).get("price")
        pos = []
        for x in c.get("scen") or []:
            where = "안" if isinstance(p, (int, float)) and x["lo"] <= p <= x["hi"] else ("위" if isinstance(p, (int, float)) and p > x["hi"] else "아래")
            pos.append(f"{x['id']} {x['prob']}% {fmt_px(s, x['lo'])}~{fmt_px(s, x['hi'])}({where})")
        out(f"- {NAME[s]} {fmt_px(s, p)}: {c.get('stance')}({c.get('tone')}, 확신 {c.get('conv')}) · 재검토 {fmt_px(s, c.get('review'))} · " + " / ".join(pos))
        nr = c.get("near") or {}
        if nr:
            out(f"  1~3개월: {nr.get('lean')} {fmt_px(s, nr.get('lo'))}~{fmt_px(s, nr.get('hi'))} · {nr.get('act')}")
    # 추천 현황
    PK = R.get("picks") or {}
    tick = {}
    for k in ("items", "avoid"):
        for it in PK.get(k) or []:
            if it.get("tv"):
                tick[it["sym"]] = it["tv"]
    for it in (R.get("sa") or {}).get("list") or []:
        if it.get("tv"):
            tick.setdefault(it["sym"], it["tv"])
    tv = tv_quotes(tick) if tick else {}
    if "_err" in tv or not tv:
        PQ = L.get("pick_quotes") or {}
        tv = {k: [v.get("price")] for k, v in PQ.items() if isinstance(v.get("price"), (int, float))}
        if tv:
            out(f"- TradingView 대신 수집기 시세(pick_quotes, {L.get('updated_at')})를 씁니다")
    out("\n## 매수 추천·피할 종목(추천일 가격 p0 는 바꾸지 않음)")
    out("매수 추천은 '지금 사도 되는 가장 좋은 종목'만 둡니다. 12개월 목표 여력이 줄었거나 이유가 깨졌거나 더 나은 종목이 있으면 closed 로 옮기고 바꿉니다.")
    if not tv:
        out("- 추천 종목 시세를 받지 못했습니다. 가격은 검색으로 확인하세요")
    for k in ("items", "avoid"):
        for it in PK.get(k) or []:
            if it.get("sym") == "CASH":
                continue
            d = tv.get(it["sym"]) or []
            p = d[0] if d else None
            since = f"{(p / it['p0'] - 1) * 100:+.1f}%" if isinstance(p, (int, float)) and it.get("p0") else "-"
            st = ""
            tg = it.get("target")
            if isinstance(p, (int, float)) and isinstance(tg, list) and len(tg) == 2:
                st = f" · 12개월 목표 가운데까지 {((tg[0] + tg[1]) / 2 / p - 1) * 100:+.0f}%"
            if isinstance(p, (int, float)) and it.get("review") and p < it["review"]:
                st += " · 재검토 가격 아래(다시 보기)"
            out(f"- [{k}] {it.get('name')}: 지금 {fmt_px(it['sym'], p)} · 추천일 {it.get('d0')} {fmt_px(it['sym'], it.get('p0'))} · 추천 뒤 {since}{st}")
    # 일정
    out("\n## 일정(지난 10일 결과 없는 것 · 앞으로 21일)")
    today = now.date()
    for e in R.get("calendar") or []:
        try:
            d = datetime.strptime(e["d"], "%Y-%m-%d").date()
        except Exception:  # noqa: BLE001
            continue
        dd = (d - today).days
        if -10 <= dd < 0 and not e.get("result") and not e.get("auto"):
            out(f"- 결과 필요: {e['d']} {e.get('title')}")
        elif 0 <= dd <= 21:
            out(f"- D-{dd} {e['d']} {e.get('at', '')} {e.get('title')} ({e.get('tag')}, for={','.join(e.get('for') or [])})")
    # 뉴스(수집기)
    N = L.get("live_news") or {}
    out(f"\n## 자동 수집 뉴스 제목({N.get('updated_at')}) · 사실 확인 전에는 쓰지 말 것")
    out("(구글 뉴스 링크는 자동 읽기로 원문이 열리지 않습니다. 제목을 그대로 검색해 언론사 원문을 찾고, 연도와 날짜를 확인하세요)")
    for it in (N.get("sector") or [])[:18]:
        out(f"- {it.get('pubDate')} [{it.get('source')}] {it.get('title')}")
    for s in HOLD:
        for it in ((N.get("stocks") or {}).get(s) or [])[:3]:
            out(f"- ({NAME[s]}) {it.get('pubDate')} [{it.get('source')}] {it.get('title')}")
    for it in (N.get("sa") or [])[:12]:
        out(f"- (씨킹알파 {it.get('sym')}) {it.get('pubDate')} {it.get('title')}")
    # 지금 글
    B = R.get("brief") or {}
    out("\n## 지금 브리핑(이번 갱신에서 다시 씀)")
    out(f"- head: {B.get('head')}")
    for x in B.get("insights") or []:
        out(f"- 인사이트: {x.get('title')} / {x.get('t')} / 대응: {x.get('act')}")
    out(f"- body: {B.get('body')}")
    for x in B.get("watch") or []:
        out(f"- watch: {x}")
    e, w = validate(R, None)
    out(f"\n## 지금 파일 검사: 오류 {len(e)} · 경고 {len(w)}")
    for x in (e + w)[:20]:
        out(f"- {x}")


# ---------------------------------------------------------------- 마무리(finalize)
def finalize(prev_arg: str | None) -> int:
    R = load(RESEARCH)
    P = prev_research(prev_arg)
    now = now_kst().replace(microsecond=0)
    stamp = now.isoformat()
    B = R.setdefault("brief", {})
    if P and (P.get("brief") or {}).get("at") and (P.get("brief") or {}).get("at") != stamp:
        pb = P["brief"]
        entry = {"at": pb.get("at"), "head": pb.get("head", ""), "changed": pb.get("changed") or []}
        log = [x for x in (R.get("log") or []) if x.get("at") != entry["at"]]
        R["log"] = ([entry] + log)[:30]
    R["updated_at"] = stamp
    R["as_of"] = now.strftime("%Y-%m-%d")
    B["at"] = stamp
    if P:
        R["version"] = max(int(P.get("version") or 0), int(R.get("version") or 0)) + 1
    try:
        Q = (load(LATEST).get("quotes")) or {}
        B["px"] = {s: Q[s]["price"] for s in HOLD + MARKET if isinstance((Q.get(s) or {}).get("price"), (int, float))}
    except Exception:  # noqa: BLE001
        pass
    err, warn = validate(R, P)
    for x in warn:
        out(f"[경고] {x}")
    if err:
        for x in err:
            out(f"[오류] {x}")
        out("검사를 통과하지 못해 저장하지 않았습니다.")
        return 1
    tmp = RESEARCH + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(R, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, RESEARCH)
    out(f"[완료] research.json version {R['version']} · {stamp}")
    try:
        sys.path.insert(0, os.path.join(BASE, "scripts"))
        import update_market_data as umd  # noqa: E402
        umd.inject_into_index_html(load(LATEST))
    except Exception as e:  # noqa: BLE001
        out(f"[경고] index.html 반영 실패: {e}")
    return 0


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "context"
    prev = args[args.index("--prev") + 1] if "--prev" in args and args.index("--prev") + 1 < len(args) else None
    if cmd == "context":
        context()
        return 0
    if cmd == "validate":
        R = load(RESEARCH)
        e, w = validate(R, prev_research(prev))
        for x in w:
            out(f"[경고] {x}")
        for x in e:
            out(f"[오류] {x}")
        out(f"오류 {len(e)} · 경고 {len(w)}")
        return 1 if e else 0
    if cmd == "finalize":
        return finalize(prev)
    out(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
