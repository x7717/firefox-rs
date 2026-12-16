#!/usr/bin/env python3
"""analyze.py — независимый анализатор окна (пять значений + GUARD + дубли).

Роли: (1) парс dataNNN.js, (2) класс + пара последней записи, (3) пять значений
полной точности двумя формулами (fp dual-formula), (4) флаги/нули/реестр,
(5) ночные дубли schedule (белый список 11), (6) GUARD-сверка кандидата.
Запуск: python3 scripts/analyze.py [data214.js]
"""
import json
import re
import statistics
import sys
from pathlib import Path

CANARY = "parse/foxjson/session-5000"
CANARY_FALLBACK = "find/foxsearch/zzz-absent-zzz"
FAST_T, CLASSIC_T = 900_000, 1_200_000
# 87d7d86 — 8-й ночной дубли schedule (окно 228): bench.yml cron "0 4 * * *"
# UTC отложен GitHub на 6ч39м (run 41042399453, event=schedule, создан
# 10:39:54Z, bench 10:40:04-10:55:06, Store->711d5bf), атрибуция записи =
# main-тип на момент Store (87d7d861, push 10:42:50) => idx 231 [FAST 759538]
# против настоящего idx 233 [CLASSIC 1363807] — класс-конфликт FAST/CLASSIC.
# f3a9631 — 9-й дубль (окно 251, НОВЫЙ ТИП: двойной Store одного коммита —
# schedule-run bca9f03 41191363549 завершился 10:22:16Z ПОСЛЕ push f3a9631
# 10:16:37Z и записал Store с атрибуцией актуального main f3a9631
# (прецедент w228: Store->main-тип на момент Store), затем push-Benchmark
# f3a9631 41192083939 завершился 10:32:44Z и дал ВТОРУЮ запись f3a9631 —
# два Store одного коммита с интервалом 10.5 мин; значения copy1 vs copy2
# 67/75 bench РАЗЛИЧНЫ, все сдвиги микро (canary +0.28%, corpus-all
# 1184->1181, v11 76->78) — ОДИН раннер, измеренный разброс ~±1%;
# белый список расширен 8 -> 9 с пре-регистрацией диффа (урок 204).
# 628dd1f — 10-й дубль (окно 281): bench.yml schedule 41299661512 добавил
# Store-дубль 628dd1f (idx 292) — ВТОРОЙ класс-конфликт в реестре дублей
# после 87d7d86 w228 (копия-1 FAST, копия-2 CLASSIC того же коммита);
# расширен 9 -> 10 с пре-регистрацией (урок 204, запись окна 281); патч
# синхронизации скрипта — окно 306 (прецедент патча analyze.py окна 230).
# 65e4922 — 11-й дубль (окно 307): schedule Benchmark 41440487960 (старт
# bc87bb7 11:54:45Z) завершился ПОСЛЕ пушей 0d13b4b/65e4922 и записал
# Store с атрибуцией main-типу на момент Store = 65e4922 (idx 322, FAST
# 775759 — w228/w251-прецедент), затем push-Benchmark 65e4922 дал ВТОРУЮ
# запись (idx 324, CLASSIC 1351596) — ТРЕТИЙ класс-конфликт FAST/CLASSIC
# после 87d7d86 w228 и 628dd1f w281; копии 75/75 bench различны (canary
# +74.23%, top classifier/naive-std/8 +151.74% — РАЗНЫЕ хосты пула, НЕ
# один раннер — отличие от f3a9631); расширен 10 -> 11 с пре-
# регистрацией диффа (урок 204, v307_profile.log / запись окна 307).
# Окно 312: расширен 11 -> 12 с пре-регистрацией диффа (урок 204,
# v312_prereg.txt пункт 11): +447e710 x44 — idx 331 собственный
# Benchmark пуша итерации 311 + 43 ночных schedule-перепрогонов
# НЕИЗМЕННОГО main за простой лупа 3.11-16.12.2026 (все копии = один
# коммит, профили канон/low/MEDIUM/FAST по раннер-пулу —
# раннер-варианс в крайней форме, САМОПАРЫ в истории данных).
WHITELIST_DUPES = {"336e9ff", "415fe95", "2b6489b", "628dd1f", "6a239dc",
                   "76d4050", "68e6dd4", "ff7b23e", "87d7d86", "f3a9631",
                   "65e4922", "447e710"}
PAIR_RULES = [("/foxjson/", "/serde_json/"), ("/foxurl/", "/url_crate/"),
              ("/foxsearch/", "/std/")]


def classify(c):
    if c is None:
        return "UNKNOWN"
    return "FAST" if c < FAST_T else ("MEDIUM" if c < CLASSIC_T else "CLASSIC")


def partner(name):
    for a, b in PAIR_RULES:
        if a in name:
            return name.replace(a, b, 1)
    return None


def main(path):
    raw = Path(path).read_text()
    m = re.search(r"window\.BENCHMARK_DATA\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
    d = json.loads(m.group(1))
    runs = d["entries"]["Rust Benchmark"]
    meta = []
    for r in runs:
        vals = {b["name"]: b["value"] for b in r["benches"]}
        canary = vals.get(CANARY, vals.get(CANARY_FALLBACK))
        meta.append({"cid": r["commit"]["id"][:7], "cls": classify(canary),
                     "canary": canary, "vals": vals})
    print(f"записей в истории: {len(runs)}")

    from collections import Counter
    cc = Counter(m["cid"] for m in meta)
    dupes = {c: n for c, n in cc.items() if n > 1}
    print(f"коммитов-дублей: {len(dupes)} {sorted(dupes)}")
    print(f"  белый список {len(WHITELIST_DUPES)}: {'СОВПАДАЕТ' if set(dupes) == WHITELIST_DUPES else 'РАСХОЖДЕНИЕ!'}")
    print(f"  точек (уникальных коммитов): {len(cc)}")

    last = meta[-1]
    li = len(meta) - 1
    print(f"\nпоследняя запись: idx {li} {last['cid']} [{last['cls']}] "
          f"canary={last['canary']}")
    prev = next((x for x in reversed(meta[:-1]) if x["cls"] == last["cls"]), None)
    if prev is None:
        sys.exit("нет одноклассного предшественника")
    pi = meta.index(prev)
    between = [x["cid"] for x in meta[pi + 1:li]]
    print(f"пара (GUARD): {last['cid']} [{last['cls']}] vs {prev['cid']} "
          f"[{prev['cls']}] idx {li} vs {pi}, distance {li - pi}, "
          f"between={between or 'NOTHING between'}")

    def prof(x):
        # дискриминатор гетерогенности пула (окно 229): parse/foxurl/11 ÷ canary;
        # OLD <6.0e-05 <= NEW (OLD-коридор 5.57-5.91e-05, NEW 6.55-7.65e-05)
        v11 = x["vals"].get("parse/foxurl/11")
        if not (v11 and x["canary"]):
            return None, None
        p = v11 / x["canary"]
        return p, ("OLD" if p < 6.0e-05 else "NEW")

    pl_, tl_ = prof(last)
    pp_, tp_ = prof(prev)
    same = (tl_ is not None and tl_ == tp_)
    print(f"  профиль v11/canary: {last['cid']} {pl_:.4e} [{tl_}] / "
          f"{prev['cid']} {pp_:.4e} [{tp_}] — "
          f"{'SAME-PROFILE' if same else 'CROSS-PROFILE'} "
          f"(дискриминатор окна 229, порог 6.0e-05)")

    lv, pv = last["vals"], prev["vals"]
    d1, d2, names = [], [], []
    for name, v in lv.items():
        p = pv.get(name)
        if not p or not v:
            continue
        d1.append((v - p) / p * 100.0)
        d2.append((v / p - 1.0) * 100.0)
        names.append(name)
    n = len(d1)
    d1s, d2s = sorted(d1), sorted(d2)
    worst, wname = 0.0, ""
    zeros = 0
    for a, b, nm in zip(d1, d2, names):
        diff = abs(a - b)
        if diff > worst:
            worst, wname = diff, nm
        if a == 0.0:
            zeros += 1
            if repr(a) != repr(b):
                print(f"  НУЛЬ НЕ байт-равен: {nm} {a!r} vs {b!r}")
    med1 = statistics.median(d1)
    med2 = statistics.median(d2)
    p10_1 = d1s[int(n * 0.10)]
    p90_1 = d1s[min(int(n * 0.90), n - 1)]
    p10_2 = d2s[int(n * 0.10)]
    p90_2 = d2s[min(int(n * 0.90), n - 1)]
    sp1, sp2 = p90_1 - p10_1, p90_2 - p10_2
    ca, cb = prev["canary"], last["canary"]
    cd1 = (cb - ca) / ca * 100.0
    cd2 = (cb / ca - 1.0) * 100.0
    print(f"\nсравнимых бенчей: n={n}")
    if med1 in d1s:
        ri = d1s.index(med1)
        print(f"МЕДИАНА: {med1!r} (f2 {med2!r}, |diff| {abs(med1-med2):.3e})")
        print(f"  rank: [{ri}] соседи {d1s[ri-1]!r} / "
              f"{d1s[ri+1]!r}" if 0 < ri < n - 1 else f"  rank: [{ri}] край")
    else:
        print(f"МЕДИАНА интерполирована: {med1!r} (f2 {med2!r})")
    print(f"P10: {p10_1!r} (f2 {p10_2!r})")
    print(f"P90: {p90_1!r} (f2 {p90_2!r})")
    print(f"SPREAD: {sp1!r} -> {sp1:.1f} п.п. (f2 {sp2!r})")
    print(f"CANARY-vs-ПАРА: {cd1!r} -> {cd1:+.2f}% (f2 {cd2!r}) "
          f"(cur {cb} vs пара {ca})")
    print(f"НУЛИ: {zeros}")
    print(f"FP DUAL-FORMULA max |f1-f2|: {worst!r} (worst {wname})")

    flags = sorted(((a, nm) for a, nm in zip(d1, names) if a > 20.0), reverse=True)
    print(f"\nФЛАГИ (>20%): {len(flags)}")
    for a, nm in flags:
        print(f"  ФЛАГ +{a:.1f}%  {nm}: {pv[nm]:.0f} -> {lv[nm]:.0f}"
              f"  (микро={lv[nm] < 200})")

    ratios = []
    for name, v in lv.items():
        prt = partner(name)
        pp = pv.get(prt) if prt else None
        if prt and pp and pv.get(name) and v:
            ratios.append((name.split("/")[1], (v / pv[name]) / (lv[prt] / pp)))
    rmed = {}
    for crate in sorted({c for c, _ in ratios}):
        ds = [(r - 1.0) * 100.0 for c, r in ratios if c == crate]
        rmed[crate] = statistics.median(ds)
    print("ОТНОШЕНИЯ (крейт-медианы): "
          + " | ".join(f"{c} {v:+.1f}%" for c, v in sorted(rmed.items()))
          + "   exact: " + " ".join(f"{c}={v!r}" for c, v in sorted(rmed.items())))
    sup = [c for c, v in rmed.items() if v <= -5.0]
    top = max(rmed, key=rmed.get)
    span = max(rmed.values()) - min(rmed.values())
    print(f"suppressed: {sup}, top {top} {rmed[top]:+.2f}, span {span!r} -> {span:.0f}")
    if not flags:
        note = (abs(cd1) > 3 or sp1 > 20)
        print(f"ПРОГНОЗ ВЕРДИКТА: ПАРИТЕТ exit 0 {'С ЗАМЕТКОЙ' if note else 'БЕЗ заметки'}")
    elif sp1 > 20.0:
        if sup:
            print("ПРОГНОЗ ВЕРДИКТА: ДРЕЙФ СРЕДЫ exit 3 (suppressed НЕ пуст: "
                  + ", ".join(sup) + ")")
        elif rmed[top] >= 8.0:
            print("ПРОГНОЗ ВЕРДИКТА: РЕГРЕСС exit 1 (elevated)")
        else:
            print("ПРОГНОЗ ВЕРДИКТА: ДРЕЙФ СРЕДЫ exit 3 (глобальный сдвиг)")
    else:
        print("ПРОГНОЗ ВЕРДИКТА: РЕГРЕСС exit 1 (узкое распределение)")
    mat = (med1 == 0.0)
    print(f"РЕЕСТР-КАНДИДАТ: median {'МАТЕРИАЛИЗОВАЛСЯ' if mat else 'НЕ материализуется'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "scripts/data214.js")
