import json
import math
import os
import random
import itertools

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


F_START = 8.0      
F_FLOOR = 15.0     
F_TARGET = 35.0    
MIN_REST = 12      
MAX_REST = 45      


def load_museum(path=None):
    path = path or os.path.join(BASE_DIR, "museum_data.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["museum"], {r["id"]: r for r in data["rooms"]}


ELECTIVE_BOOST = 1.15
ELECTIVE_PENALTY = 0.55


def is_elective(room):
    if "elective" in room:
        return bool(room["elective"])
    return "专题" in room.get("sub", "") or "专题" in room.get("name", "")


def interest_score(room, p):
    matched = len(set(room["tags"]) & set(p["interests"]))
    return min(1.0, 0.4 + 0.3 * matched)


def build_route(rooms, p):
    fixed = [rid for rid in rooms if not is_elective(rooms[rid])]
    elective = [rid for rid in rooms if is_elective(rooms[rid])]
    return fixed + elective

def stay_minutes(room, p):
    base = room["area"] / 60.0
    if p["mode"] == "text":
        t = base + 0.90 * 2/3 * room["text_panels"] + 0.30 * math.sqrt(room["exhibits"])
    elif p["mode"] == "exhibit":
        t = base + 0.20 * 2/3 * room["text_panels"]+ 0.60 * math.sqrt(room["exhibits"])
    elif p["mode"] == "immerse":
        t = base + 0.9 * 2/3 * room["text_panels"]+ 0.80 * math.sqrt(room["exhibits"])
    else:
        t = base + 0.55 * 2/3 * room["text_panels"] + 0.45 * math.sqrt(room["exhibits"])

    hit = len(set(room["tags"]) & set(p["interests"]))
    t *= 1.20 if hit else 0.85
    return round(t)


def fatigue_gain(room, minutes, p):
    return room["fatigue_k"] * minutes * (1 + 0.5 * room["crowd"]) * (1.35 - 0.13 * p["stamina"])


def recover(f, minutes, p):
    tau = 30 - 3 * p["stamina"]
    return F_FLOOR + (f - F_FLOOR) * math.exp(-minutes / tau)


REST_CEILING = 68.0


def segment_cost(seg, rooms, p):
    cost = 0.0
    for rid in seg:
        room = rooms[rid]
        cost += room["walk_min"] * 0.45 * (1.35 - 0.13 * p["stamina"])
        cost += fatigue_gain(room, stay_minutes(room, p), p)
    return cost


def rest_minutes(f, p, target=F_TARGET):
  if f <= target:
        return 0
  tau = 30 - 3 * p["stamina"]
  return tau * math.log((f - F_FLOOR) / (target - F_FLOOR))


def satisfaction(f):
    if f <= 60:
        return 1.0
    return max(0.10, 1 - ((f - 60) / 40) ** 1.3)


def room_value(room, minutes, p, f_mid, max_info, t_now=0.0):
    if p["mode"] == "text":
        info = 0.75 * room["text_panels"] + 0.25 * math.sqrt(room["exhibits"])
    elif p["mode"] == "exhibit":
        info = 0.20 * room["text_panels"] + 0.80 * math.sqrt(room["exhibits"])
    elif p["mode"] == "immerse":
        info = 0.90 * room["text_panels"]+ 0.80 * math.sqrt(room["exhibits"])
    else:
        info = 0.50 * room["text_panels"] + 0.50 * math.sqrt(room["exhibits"])


    matched = len(set(room["tags"]) & set(p["interests"]))
    norm_info = info / max_info
    interest = min(1.0, 0.4 + 0.3 * matched)
    dwell = min(1.0, math.sqrt(minutes / 45))
    decay = 1 - 0.20 * (t_now / max(1, p["time_budget"]))

    return 20 * (0.50 * norm_info + 0.30 * interest + 0.20 * dwell) * satisfaction(f_mid) * decay
    base = 0.50 * norm_info + 0.30 * interest + 0.20 * dwell
    if is_elective(room):
        base *= ELECTIVE_BOOST if matched else ELECTIVE_PENALTY

    return 20 * base * satisfaction(f_mid) * decay

def split_by_cuts(order, cuts):
    segs, start = [], 0
    for c in list(cuts) + [len(order)]:
        segs.append(order[start:c])
        start = c
    return segs


def simulate(order, cuts, rooms, p, max_info, adaptive=True, fixed_rest=20, hard_stop=False):
    segs = split_by_cuts(order, cuts)
    t = 0.0
    f = F_START
    peak = f
    score = 0.0
    plan = []
                     
    trail = [(0.0, F_START)]

    costs = [segment_cost(s, rooms, p) for s in segs]

    for i, seg in enumerate(segs):
        for rid in seg:
            room = rooms[rid]
            if hard_stop and t + room["walk_min"] + stay_minutes(room, p) > p["time_budget"]:
                plan.append(("skip", rid, t, f, 0, None))
                continue
            t += room["walk_min"]
            f += room["walk_min"] * 0.45 * (1.35 - 0.13 * p["stamina"])

            stay = stay_minutes(room, p)
            f_mid = f + fatigue_gain(room, stay, p) / 2
            score += room_value(room, stay, p, f_mid, max_info, t)
            t += stay
            f = min(100.0, f + fatigue_gain(room, stay, p))
            peak = max(peak, f, f_mid)
            plan.append(("visit", rid, t, f, stay, None))
            trail.append((round(t, 1), round(f, 1)))

        if i < len(segs) - 1:
            if adaptive:
                target = max(F_FLOOR + 6, REST_CEILING - costs[i + 1])
                r = rest_minutes(f, p, target=target)
            else:
                r = fixed_rest
            r = max(MIN_REST, min(MAX_REST, r))
            f_before = f
            t += r
            f = recover(f, r, p)
            plan.append(("rest", None, t, f, r, f_before))
            trail.append((round(t, 1), round(f, 1)))

    pct = score / (20.0 * len(rooms)) * 100
    peak_penalty = max(0.0, peak - 75) * 0.4
    return {
        "cuts": cuts,
        "order":list(order),
        "segs": segs,
        "plan": plan,
        "trail": trail,
        "minutes": round(t),
        "peak": round(peak, 1),
        "score": round(max(0.0, pct - peak_penalty), 1),
        "feasible": t <= p["time_budget"],
        "overtime": round(max(0, t - p["time_budget"])),
    }

GA_POP = 40
GA_GENS = 60
GA_ELITE = 4
GA_TOUR = 3
GA_PC = 0.85
GA_PM = 0.12
GA_SEED = 20241102
GA_OVERTIME_W = 3.0


def decode(genes, route, rooms, p, max_segments=5):
    visited, cuts = [], []
    for rid, g in zip(route, genes):
        if g == 0:
            continue
        visited.append(rid)
        if g == 2 and len(cuts) < max_segments - 1:
            cuts.append(len(visited))
    cuts = sorted({c for c in cuts if 0 < c < len(visited)})
    return visited, tuple(cuts[:max_segments - 1])


def repair(genes, route, rooms, p):
    for i, rid in enumerate(route):
        if rooms[rid].get("must_see") and genes[i] == 0:
            genes[i] = 1

    fixed_idx = [i for i, rid in enumerate(route) if not is_elective(rooms[rid])]
    last_must = max([i for i in fixed_idx if rooms[route[i]].get("must_see")], default=-1)
    cut_at = next((i for i in fixed_idx if i > last_must and genes[i] == 0), None)

    if cut_at is not None:
        for i in range(cut_at, len(route)):
            genes[i] = 0

    elective_idx = [i for i, rid in enumerate(route) if is_elective(rooms[rid])]
    interests = set(p.get("interests", []))
    first = [i for i in elective_idx if set(rooms[route[i]]["tags"]) & interests]
    second = [i for i in elective_idx if i not in first]
    if any(genes[i] == 0 for i in first):
        for i in second:
            genes[i] = 0

    if not any(genes):
        genes[0] = 1
    return genes


def evaluate(genes, route, rooms, p, max_info, max_segments):
    visited, cuts = decode(genes, route, rooms, p, max_segments)
    if not visited:
        return None
    res = simulate(visited, cuts, rooms, p, max_info)
    res["genes"] = list(genes)
    res["visited"] = len(visited)
    return res


def fitness(res):
    if res is None:
        return -1e9
    return res["score"] - GA_OVERTIME_W * max(0, res["overtime"])


def init_population(route, rooms, p, rng, n):
    fixed_idx = [i for i, rid in enumerate(route) if not is_elective(rooms[rid])]
    last_must = max([i for i in fixed_idx if rooms[route[i]].get("must_see")], default=0)

    pop = []
    for _ in range(n):
        stop = fixed_idx[rng.randint(fixed_idx.index(last_must), len(fixed_idx) - 1)]
        genes = []
        for i, rid in enumerate(route):
            room = rooms[rid]
            if i > stop:
                genes.append(0)
            elif not is_elective(room):
                genes.append(rng.choice([1, 1, 2]))
            else:
                hit = bool(set(room["tags"]) & set(p["interests"]))
                prob = 0.80 if hit else 0.35
                genes.append(rng.choice([1, 2]) if rng.random() < prob else 0)
        pop.append(repair(genes, route, rooms,p))
    return pop


def crossover(a, b, rng):
    return [x if rng.random() < 0.5 else y for x, y in zip(a, b)]


def mutate(genes, rng):
    for i in range(len(genes)):
        if rng.random() < GA_PM:
            genes[i] = rng.choice([g for g in (0, 1, 2) if g != genes[i]])
    return genes


def tournament(pop, scores, rng):
    idx = rng.sample(range(len(pop)), GA_TOUR)
    return pop[max(idx, key=lambda i: scores[i])]


def search(rooms, p, max_info, max_cuts=4):
    route = build_route(rooms, p)
    max_segments = max_cuts + 1
    rng = random.Random(GA_SEED)

    pop = init_population(route, rooms, p, rng, GA_POP)
    archive = {}
    def record(res):
        if res is None:
            return
        key = tuple(res["genes"])
        old = archive.get(key)
        if old is None or fitness(res) > fitness(old):
            archive[key] = res

    for _ in range(GA_GENS):
        results = [evaluate(g, route, rooms, p, max_info, max_segments) for g in pop]
        for r in results:
            record(r)
        scores = [fitness(r) for r in results]

        ranked = sorted(range(len(pop)), key=lambda i: -scores[i])
        new_pop = [pop[i][:] for i in ranked[:GA_ELITE]]

        while len(new_pop) < GA_POP:
            pa = tournament(pop, scores, rng)
            pb = tournament(pop, scores, rng)
            child = crossover(pa, pb, rng) if rng.random() < GA_PC else pa[:]
            child = mutate(child, rng)
            new_pop.append(repair(child, route, rooms,p))
        pop = new_pop

    best = [r for r in archive.values() if r["feasible"]]
    best.sort(key=lambda x: (-round(x["score"], 1), x["minutes"]))
    return best

def one_go(order, rooms, p, max_info):
    res = simulate(order, (), rooms, p, max_info, hard_stop=True)
    res["visited"] = len(order)
    return res


def fixed_twenty(order, cuts, rooms, p, max_info):
    return simulate(order, cuts, rooms, p, max_info, adaptive=False, fixed_rest=20)



def fmt_plan(res, rooms, title):
    out = ["", "═" * 58, f"  {title}", "═" * 58]
    seg_idx = 0

    for item in res["plan"]:
        if item[0] == "skip":
            out.append(f"　　× {rooms[item[1]]['name']}　没时间看了")
            continue
        if item[0] == "visit":
            rid = item[1]
            room = rooms[rid]
            if seg_idx < len(res["segs"]) and rid == res["segs"][seg_idx][0]:
                names = " → ".join(rooms[r]["name"] for r in res["segs"][seg_idx])
                seg_n = len(res["segs"][seg_idx])
                out.append("")
                out.append(f"  第 {seg_idx + 1} 段　{names}")
                out.append(f"　　　　 {seg_n} 个展厅")
                seg_idx += 1
            out.append(f"　　· {room['name']}（{room['sub']}）　待 {item[4]} 分钟")
        else:
            out.append(f"　　　　☕ 坐下歇 {item[4]:.0f} 分钟　疲劳 {item[5]:.0f} → {item[3]:.0f}")

    out += ["", "─" * 58,
            f"  馆内总时长 {res['minutes']} 分钟　|　疲劳峰值 {res['peak']}　|　体验达成率 {res['score']}%",
            "═" * 58]
    return "\n".join(out)