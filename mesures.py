import csv
import math
import random
import statistics
import sys
import time
import types

# Désactiver l'interface graphique
sys.modules["tkinter"] = types.ModuleType("tkinter")

import caveworld
import agent


class CountingPriorityQueue:
    """Enveloppe autour de utils.PriorityQueue pour compter les appels à pop()."""

    def __init__(self, inner, counter):
        self._inner = inner
        self._counter = counter

    def push(self, item, priority):
        return self._inner.push(item, priority)

    def pop(self):
        self._counter[0] += 1
        return self._inner.pop()

    def isEmpty(self):
        return self._inner.isEmpty()

    def __getattr__(self, name):
        return getattr(self._inner, name)


def set_risk_threshold(ag, value):
    """Compatibilité avec MAX_RISK (agents.py fourni) ou riskThreshold."""
    if hasattr(ag, "MAX_RISK"):
        ag.MAX_RISK = value
    elif hasattr(ag, "riskThreshold"):
        ag.riskThreshold = value
    else:
        raise AttributeError(
            "Ni MAX_RISK ni riskThreshold trouvé sur RationalAgent."
        )


def is_blocked_by_breeze(kb):
    """Vérifie si au moins une case frontière non sûre est bloquée par une brise."""
    no_pit = {
        c
        for v in kb.visited
        if not kb.breeze[v]
        for c in kb.neighbors(v)
    }
    return any(
        kb.breeze[v]
        for c in kb.frontier()
        if c not in kb.safe and c not in no_pit
        for v in kb.neighbors(c)
        if v in kb.visited
    )


def play(width, seed, risk_threshold):
    random.seed(seed)

    n = width + 2
    ag = agent.RationalAgent()
    ag.init(n)
    set_risk_threshold(ag, risk_threshold)

    world = caveworld.CaveWorld(n, ag, False, False)
    # Sécurité au cas où CaveWorld.__init__ rappellerait ag.init(n)
    set_risk_threshold(ag, risk_threshold)

    # Instrumentation de think() (temps pur de l'agent)
    think_times_ms = []
    orig_think = ag.think

    def timed_think(*args, **kwargs):
        start = time.perf_counter()
        try:
            return orig_think(*args, **kwargs)
        finally:
            think_times_ms.append((time.perf_counter() - start) * 1000.0)

    ag.think = timed_think

    # Instrumentation de search() (états extraits par A* / UCS)
    search_pops = []
    if (
        hasattr(ag, "search")
        and hasattr(agent, "utils")
        and hasattr(agent.utils, "PriorityQueue")
    ):
        orig_search = ag.search

        def counted_search(*args, **kwargs):
            counter = [0]
            orig_pq = agent.utils.PriorityQueue
            agent.utils.PriorityQueue = (
                lambda *a, **kw: CountingPriorityQueue(orig_pq(*a, **kw), counter)
            )
            try:
                return orig_search(*args, **kwargs)
            finally:
                agent.utils.PriorityQueue = orig_pq
                search_pops.append(counter[0])

        ag.search = counted_search

    # Instrumentation du CSP
    csp_sizes = []
    csp_fallbacks = 0
    kb = getattr(ag, "knowledge", None)
    if kb is not None and hasattr(kb, "solveComponent"):
        orig_solve = kb.solveComponent
        max_comp = getattr(kb, "MAX_COMPONENT_SIZE", 16)

        def counted_solve(variables, constraints):
            nonlocal csp_fallbacks
            size = len(variables)
            csp_sizes.append(size)
            if size > max_comp:
                csp_fallbacks += 1
            return orig_solve(variables, constraints)

        kb.solveComponent = counted_solve

    # Boucle de jeu
    while True:
        world.currentTime += 0.1
        world.stepAgent()
        if world.action in ("dead", "end"):
            break

    dead = world.action == "dead"
    gold_grabbed = world.getGold() == 1
    gold_returned = (world.action == "end") and gold_grabbed
    immediate_exit = (world.action == "end") and (len(think_times_ms) == 1)

    shot = (not ag.hasArrow) if hasattr(ag, "hasArrow") else False
    ogre_killed = (
        kb is not None and hasattr(kb, "ogreAlive") and not kb.ogreAlive
    )

    death_cause = None
    if dead:
        if (
            kb is not None
            and hasattr(ag, "state")
            and hasattr(kb, "ogreAlive")
            and hasattr(kb, "ogreCandidates")
        ):
            fatal_cell = (ag.state.posx, ag.state.posy)
            if kb.ogreAlive and fatal_cell in kb.ogreCandidates:
                death_cause = "ogre_possible"
            else:
                death_cause = "pit"
        else:
            death_cause = "unknown"

    breeze_blocked = (
        (world.action == "end")
        and (not gold_grabbed)
        and (kb is not None)
        and hasattr(kb, "frontier")
        and is_blocked_by_breeze(kb)
    )

    return {
        "score": world.score,
        "gold_returned": gold_returned,
        "gold_grabbed": gold_grabbed,
        "dead": dead,
        "death_cause": death_cause,
        "immediate_exit": immediate_exit,
        "shot": shot,
        "ogre_killed": ogre_killed,
        "breeze_blocked": breeze_blocked,
        "think_times_ms": think_times_ms,
        "search_pops": search_pops,
        "csp_sizes": csp_sizes,
        "csp_fallbacks": csp_fallbacks,
    }


def run_tests(group, width, threshold, seeds):
    results = [play(width, seed, threshold) for seed in seeds]
    count = len(results)
    scores = [r["score"] for r in results]

    mean_score = statistics.mean(scores)
    std_score = statistics.stdev(scores) if count > 1 else 0.0
    stderr_score = std_score / math.sqrt(count) if count > 0 else 0.0

    all_think = [t for r in results for t in r["think_times_ms"]]
    all_pops = [p for r in results for p in r["search_pops"]]
    all_csp = [s for r in results for s in r["csp_sizes"]]

    gold_ret = sum(r["gold_returned"] for r in results)
    gold_grab = sum(r["gold_grabbed"] for r in results)
    deaths = sum(r["dead"] for r in results)
    pit_deaths = sum(1 for r in results if r["death_cause"] == "pit")
    ogre_possible = sum(
        1 for r in results if r["death_cause"] == "ogre_possible"
    )
    imm_exits = sum(r["immediate_exit"] for r in results)
    shots = sum(r["shot"] for r in results)
    kills = sum(r["ogre_killed"] for r in results)
    fails = count - gold_ret
    breeze_fails = sum(r["breeze_blocked"] for r in results)
    csp_fallbacks = sum(r["csp_fallbacks"] for r in results)

    return {
        "group": group,
        "size": f"{width}x{width}",
        "threshold": threshold,
        "games": count,
        "score": round(mean_score, 2),
        "std": round(std_score, 2),
        "stderr": round(stderr_score, 2),
        "gold_returned_pct": round(100.0 * gold_ret / count, 1),
        "gold_grabbed_pct": round(100.0 * gold_grab / count, 1),
        "deaths_pct": round(100.0 * deaths / count, 1),
        "pit_deaths": pit_deaths,
        "ogre_possible_deaths": ogre_possible,
        "immediate_exit_pct": round(100.0 * imm_exits / count, 1),
        "shots": shots,
        "ogre_killed": kills,
        "kill_pct": round(100.0 * kills / count, 1),
        "fails": fails,
        "breeze_fails": breeze_fails,
        "mean_think_ms": round(statistics.mean(all_think), 3) if all_think else 0.0,
        "max_think_ms": round(max(all_think), 3) if all_think else 0.0,
        "search_calls": len(all_pops),
        "mean_search_pops": round(statistics.mean(all_pops), 2) if all_pops else 0.0,
        "max_search_pops": max(all_pops) if all_pops else 0,
        "mean_csp_vars": round(statistics.mean(all_csp), 2) if all_csp else 0.0,
        "max_csp_vars": max(all_csp) if all_csp else 0,
        "csp_fallbacks": csp_fallbacks,
    }


def print_result(r):
    print(
        f"  Score : {r['score']:.2f} (éc.-t. {r['std']:.1f}, err.-t. {r['stderr']:.1f}) | "
        f"Or ramené : {r['gold_returned_pct']:.1f}% (ramassé : {r['gold_grabbed_pct']:.1f}%)"
    )
    print(
        f"  Morts : {r['deaths_pct']:.1f}% (puits sûrs : {r['pit_deaths']}, "
        f"ogre possible : {r['ogre_possible_deaths']}) | Sort. imméd. : {r['immediate_exit_pct']:.1f}%"
    )
    print(
        f"  Tirs  : {r['shots']} ({r['ogre_killed']} ogres tués, {r['kill_pct']:.1f}%) | "
        f"Échecs : {r['fails']} (dont brise : {r['breeze_fails']})"
    )
    print(
        f"  A*    : {r['search_calls']} appels, moy {r['mean_search_pops']:.2f} "
        f"(max {r['max_search_pops']}) | Think : moy {r['mean_think_ms']:.3f} ms "
        f"(max {r['max_think_ms']:.3f} ms)"
    )
    print(
        f"  CSP   : moy {r['mean_csp_vars']:.2f} var (max {r['max_csp_vars']}), "
        f"replis >16 : {r['csp_fallbacks']}"
    )
    print()


def main():
    all_results = []
    cache = {}  # évite de rejouer deux fois les mêmes (width, threshold, graines 1000..1499)

    def get_or_run(group, width, threshold, seeds, use_cache=False):
        key = (width, threshold, seeds.start, seeds.stop)
        if use_cache and key in cache:
            row = dict(cache[key])
            row["group"] = group
            return row
        print(
            f"[{group}] {width}x{width} | seuil = {threshold} | "
            f"{len(seeds)} parties ({seeds.start}..{seeds.stop - 1})..."
        )
        row = run_tests(group, width, threshold, seeds)
        print_result(row)
        if use_cache:
            cache[key] = row
        return row

    # 1. Réglage du seuil (graines 0..299)
    tune_seeds = range(0, 300)
    for threshold in [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]:
        all_results.append(get_or_run("reglage", 10, threshold, tune_seeds))

    # 2. Test principal sur les graines 1000..1499 (sections 2 à 6)
    test_seeds = range(1000, 1500)
    for threshold in [0.0, 0.2, 0.3, 0.4]:
        all_results.append(
            get_or_run("test_10x10", 10, threshold, test_seeds, use_cache=True)
        )

    # 3. Tableau 1 multi-tailles (réutilise exactement 10x10 pour 0.0 et 0.3)
    for width in [4, 6, 10, 15]:
        for threshold in [0.0, 0.3]:
            all_results.append(
                get_or_run("tableau_1", width, threshold, test_seeds, use_cache=True)
            )

    with open("resultats_tests.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=all_results[0].keys())
        writer.writeheader()
        writer.writerows(all_results)

    print("Résultats enregistrés dans resultats_tests.csv")


if __name__ == "__main__":
    main()