#!/usr/bin/env python3
"""v312_continuity.py — проверка CONTINUITY data312.js vs data311.js
(записи 0..330 dict-равны; новые 331..374 = 44 записи, все 447e710:
idx 331 = Benchmark пуша итерации 311, idx 332..374 = 43 schedule-точки
ночного Benchmark за простой лупа) + строка профиля судимой СНАЧАЛА
(урок 229) + класс meta[-1] и пары idx 373 (САМОПАРА)."""
import json
import re
import datetime
from pathlib import Path


def load(p):
    raw = Path(p).read_text()
    m = re.search(r"window\.BENCHMARK_DATA\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
    return json.loads(m.group(1))["entries"]["Rust Benchmark"]


old = load("scripts/data311.js")
new = load("scripts/data312.js")
n_old, n_new = len(old), len(new)
print(f"data311.js: {n_old} записей; data312.js: {n_new} записей")

# CONTINUITY: все старые записи dict-равны
assert n_new >= n_old, "НЕТ откатов: new < old!"
cont = all(old[i] == new[i] for i in range(n_old))
print(f"CONTINUITY 0..{n_old-1}: {'DICT-РАВНЫ' if cont else 'РАСХОЖДЕНИЕ!'}")
assert cont

# Новые записи
from collections import Counter
new_ids = Counter(new[i]["commit"]["id"][:7] for i in range(n_old, n_new))
print(f"НОВЫЕ записи idx {n_old}..{n_new-1} ({n_new-n_old} шт.): {dict(new_ids)}")
for i in range(n_old, n_new):
    r = new[i]
    if not r["commit"]["id"].startswith("447e710"):
        print(f"  !!! НЕ-447e710 idx {i}: {r['commit']['id'][:7]}")
d0 = datetime.datetime.fromtimestamp(new[n_old]["date"] / 1000, datetime.timezone.utc)
d1 = datetime.datetime.fromtimestamp(new[-1]["date"] / 1000, datetime.timezone.utc)
print(f"даты новых: первая idx {n_old} {d0.isoformat()}, последняя idx "
      f"{n_new-1} {d1.isoformat()}")


# СНАЧАЛА строка профиля судимой (урок 229)
def prof(i, label):
    vals = {b["name"]: b["value"] for b in new[i]["benches"]}
    canary = vals["parse/foxjson/session-5000"]
    v11 = vals["parse/foxurl/11"]
    k3 = vals.get("serialize/foxurl/3")
    zzz = vals.get("find/foxsearch/zzz-absent-zzz")
    small = vals.get("parse/foxjson/small")
    corpus = vals.get("parse/foxurl/corpus-all")
    p = v11 / canary
    cls = "FAST" if canary < 900_000 else ("MEDIUM" if canary < 1_200_000 else "CLASSIC")
    era = "OLD" if p < 6.0e-05 else "NEW"
    dt = datetime.datetime.fromtimestamp(new[i]["date"] / 1000, datetime.timezone.utc)
    print(f"{label} idx {i} ({dt.isoformat()}): canary {canary} | v11 {v11} | "
          f"профиль {v11}/{canary} = {p:.4e} [{era}] | k3 {k3} | zzz {zzz} | "
          f"small {small} | corpus-all {corpus} | класс {cls}")
    return vals, canary, cls


sv, scan, scls = prof(n_new - 1, "СУДИМАЯ meta[-1]")
pv, pcan, pcls = prof(n_new - 2, "ПАРА (последний одноклассный)")
gap_h = (new[n_new - 1]["date"] - new[n_new - 2]["date"]) / 3_600_000.0
print(f"интервал пара->судимая: {gap_h:.1f} ч; классы: {scls}/{pcls} — "
      f"{'САМОПАРА (тот же коммит 447e710)' if new[n_new-1]['commit']['id'] == new[n_new-2]['commit']['id'] else 'разные коммиты'}")

# кандидаты-пары: последние 3 одноклассных предшественника
def umbrella(run):
    v = {b["name"]: b["value"] for b in run["benches"]}
    c = v["parse/foxjson/session-5000"]
    return "FAST" if c < 900_000 else ("MEDIUM" if c < 1_200_000 else "CLASSIC")


preds = []
for i in range(n_new - 2, -1, -1):
    if umbrella(new[i]) == scls:
        preds.append(i)
        if len(preds) == 3:
            break
print("\n=== КАНДИДАТЫ-ПАРЫ (последние 3 одноклассных предшественника) ===")
for i in preds:
    v = {b["name"]: b["value"] for b in new[i]["benches"]}
    dist = (n_new - 1) - i
    same = "САМОПАРА" if new[i]["commit"]["id"] == new[n_new-1]["commit"]["id"] else "другой коммит"
    print(f"idx {i} {new[i]['commit']['id'][:7]} [{umbrella(new[i])}] canary "
          f"{v['parse/foxjson/session-5000']} | distance {dist} | {same}")
