"""Generate LaTeX tables and number macros for the manuscript from result files.
Every number in the paper that comes from an experiment is produced here."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
PAPER = os.path.join(HERE, "..", "paper")
sys.path.insert(0, HERE)
from analysis import LABEL

S = json.load(open(os.path.join(HERE, "results_summary.json")))
MM = json.load(open(os.path.join(HERE, "..", "tla", "results_matrix_main.json")))
MS = json.load(open(os.path.join(HERE, "..", "tla", "results_matrix.json")))
CT = json.load(open(os.path.join(HERE, "results_conformance_tlc_main.json")))
CSs = json.load(open(os.path.join(HERE, "results_conformance_states_small.json")))
CSm = json.load(open(os.path.join(HERE, "results_conformance_states_main.json")))
CTs = json.load(open(os.path.join(HERE, "results_conformance_tlc.json")))
CA = json.load(open(os.path.join(HERE, "results_conformance_apscheduler.json")))
CTe = json.load(open(os.path.join(HERE, "results_conformance_temporal.json")))
CAf = json.load(open(os.path.join(HERE, "results_conformance_airflow.json")))
SIM = json.load(open(os.path.join(HERE, "results_sim.json")))

configs = [c[0] for c in MM["meta"]["configs"]]
props = MM["meta"]["props"]
envs = [e[0] for e in MM["meta"]["envs"]]
cell = {(r["config"], r["env"], r["property"]): r for r in MM["results"]}
PSHORT = {"NoOverlap": "Ov", "NoLoss": "Lo", "NoKill": "Ki", "BoundedLateness": "La", "Freshness": "Fr"}


def fmt(r):
    return r"\cmark" if r["verdict"] == "holds" else r"\xmark{\tiny " + str(r["cex_steps"]) + "}"


# ---------------- Table: verdict matrix
lines = [r"\begin{tabular}{l" + "ccccc" * 3 + "}", r"\toprule",
         r" & \multicolumn{5}{c}{E1 long jobs} & \multicolumn{5}{c}{E2 outages} & \multicolumn{5}{c}{E3 both}\\",
         r"\cmidrule(lr){2-6}\cmidrule(lr){7-11}\cmidrule(lr){12-16}",
         "Configuration & " + " & ".join([PSHORT[p] for p in props] * 3) + r"\\", r"\midrule"]
for c in configs:
    lab = LABEL.get(c, c)
    if c == "lifo_backfill":
        lines.append(r"\midrule")
        lab = r"\emph{Newest-first backfill (hyp.)}"
    if c == "ab_nfb":
        lab = r"\emph{AB-NFB (proposed)}"
    lines.append(lab + " & " + " & ".join(fmt(cell[(c, e, p)]) for e in envs for p in props) + r"\\")
lines += [r"\bottomrule", r"\end{tabular}"]
open(os.path.join(PAPER, "tab_matrix.tex"), "w").write("\n".join(lines) + "\n")

# ---------------- Table: simulation
scns = list(SIM["scenarios"].keys())
lines = [r"\begin{tabular}{l" + "rrr" * 3 + "}", r"\toprule",
         r" & \multicolumn{3}{c}{S1 healthy} & \multicolumn{3}{c}{S2 unstable} & \multicolumn{3}{c}{S3 overloaded job}\\",
         r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}\cmidrule(lr){8-10}",
         r"Configuration & lost\,\% & delay & max & lost\,\% & delay & max & lost\,\% & delay & max\\", r"\midrule"]
def f2(x):
    return f"{x:.2f}" if x < 10 else f"{x:.1f}"
for c in configs:
    lab = LABEL.get(c, c)
    if c == "lifo_backfill":
        lines.append(r"\midrule")
        lab = r"\emph{Newest-first backfill (hyp.)}"
    if c == "ab_nfb":
        lab = r"\emph{AB-NFB (proposed)}"
    row = []
    for s in scns:
        v = S["sim"][f"{s}|{c}"]
        row += [f2(v["loss_mean"] + v["kill_mean"]), f2(v["late_mean"]), f"{v['late_max']:.0f}"]
    lines.append(lab + " & " + " & ".join(row) + r"\\")
lines += [r"\bottomrule", r"\end{tabular}"]
open(os.path.join(PAPER, "tab_sim.tex"), "w").write("\n".join(lines) + "\n")

# ---------------- Table: AB-NFB age sweep
SA = S["sim_age"]
AGEV = json.load(open(os.path.join(HERE, "results_sim_age.json")))["variants"]
lines = [r"\begin{tabular}{l" + "rrr" * 2 + "}", r"\toprule",
         r" & \multicolumn{3}{c}{S2 unstable} & \multicolumn{3}{c}{S3 overloaded job}\\",
         r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}",
         r"Backfill order & p99 delay & max delay & stale & p99 delay & max delay & stale\\", r"\midrule"]
for v in AGEV:
    row = []
    for scn in ("S2_unstable", "S3_overloaded"):
        a = SA[f"{scn}|{v}"]
        row += [f"{a['late_p99']:.0f}", f"{a['late_max']:,.0f}".replace(",", "{,}"), f"{a['stale']:.1f}"]
    lab = v.replace("AB-NFB, AGE = ", r"AB-NFB, AGE $=$ ")
    lines.append(lab + " & " + " & ".join(row) + r"\\")
lines += [r"\bottomrule", r"\end{tabular}"]
open(os.path.join(PAPER, "tab_abnfb.tex"), "w").write("\n".join(lines) + "\n")

# ---------------- macros
def tot_traces(rows):
    return sum(r["traces"] for r in rows)
mut = CA["mutants"]
temporal_pp = CTe["per_policy"]
m = {
    "NConfigs": len(configs) - 2,   # products only
    "NConfigsAll": len(configs),
    "NRunsMain": len(MM["results"]),
    "NRunsSmall": len(MS["results"]),
    "NViolMain": sum(1 for r in MM["results"] if r["verdict"] == "violated"),
    "SecMain": round(sum(r["seconds"] for r in MM["results"])),
    "MaxCex": max((r["cex_steps"] or 0) for r in MM["results"]),
    "MaxStatesMain": f"{CT['max_states']:,}".replace(",", "{,}"),
    "TotStatesMain": f"{CT['total_states']:,}".replace(",", "{,}"),
    "NFullGraph": len(CT["rows"]),
    "NFullGraphSmall": len(CTs["rows"]),
    "NSetsSmall": len(CSs["rows"]), "NSetsMain": len(CSm["rows"]),
    "SetsAllSmall": "all" if CSs["all_identical"] else "NOT all",
    "SetsAllMain": "all" if CSm["all_identical"] else "NOT all",
    "APSTraces": f"{CA['rows'][0]['traces']:,}".replace(",", "{,}"),
    "APSVersion": CA["apscheduler_version"],
    "APSMutMin": f"{min(x['mismatches'] for x in mut):,}".replace(",", "{,}"),
    "APSMutMax": f"{max(x['mismatches'] for x in mut):,}".replace(",", "{,}"),
    "APSMutN": len(mut),
    "TempTraces": f"{tot_traces(temporal_pp.values()):,}".replace(",", "{,}"),
    "TempWrongMin": f"{min(v['wrong_model_mismatches'] for v in temporal_pp.values()):,}".replace(",", "{,}"),
    "TempWrongMax": f"{max(v['wrong_model_mismatches'] for v in temporal_pp.values()):,}".replace(",", "{,}"),
    "AFVersion": CAf["airflow_version"],
    "AFTraces": CAf["rows"][0]["traces"],
    "AFWrong": CAf["rows"][0]["wrong_model_mismatches"],
    "SimSeeds": SIM["seeds"],
    "SimDays": SIM["days"],
    "SimEquiv": f"{SIM['equivalence_traces']:,}".replace(",", "{,}"),
}
for s in scns:
    key = {"S1_healthy": "One", "S2_unstable": "Two", "S3_overloaded": "Three"}[s]
    m[f"Down{key}"] = f"{S['sim'][s + '|cron']['down_min']:.0f}"
def put(name, val):
    return "\\newcommand{\\" + name + "}{" + str(val) + "}"
def simv(s, c, k):
    return S["sim"][f"{s}|{c}"][k]
extra = {
    "ThreeSystemdLoss": f"{simv('S3_overloaded','systemd','loss_mean'):.1f}",
    "ThreeApsLoss": f"{simv('S3_overloaded','aps_default','loss_mean'):.1f}",
    "ThreeTempSkipLoss": f"{simv('S3_overloaded','temporal_skip','loss_mean'):.1f}",
    "ThreeForbidLoss": f"{simv('S3_overloaded','k8s_forbid','loss_mean'):.1f}",
    "ThreeForbidDeadlineLoss": f"{simv('S3_overloaded','k8s_forbid_deadline','loss_mean'):.1f}",
    "ThreeReplaceKill": f"{simv('S3_overloaded','k8s_replace','kill_mean'):.1f}",
    "ThreeBufAllDelay": f"{simv('S3_overloaded','temporal_bufall','late_mean'):.1f}",
    "ThreeBufAllMax": f"{simv('S3_overloaded','temporal_bufall','late_max'):.0f}",
    "ThreeLifoDelay": f"{simv('S3_overloaded','lifo_backfill','late_mean'):.1f}",
    "ThreeLifoMax": f"{simv('S3_overloaded','lifo_backfill','late_max'):.0f}",
    "ThreeAllowConc": simv('S3_overloaded', 'k8s_allow', 'max_conc'),
    "ThreeAllowOverlap": f"{simv('S3_overloaded','k8s_allow','overlap_min')/60:.0f}",
    "TwoCronLoss": f"{simv('S2_unstable','cron','loss_mean'):.2f}",
    "TwoApsLoss": f"{simv('S2_unstable','aps_default','loss_mean'):.2f}",
    "TwoForbidLoss": f"{simv('S2_unstable','k8s_forbid','loss_mean'):.2f}",
    "TwoTempSkipLoss": f"{simv('S2_unstable','temporal_skip','loss_mean'):.2f}",
    "TwoTempSkipStale": f"{simv('S2_unstable','temporal_skip','stale_mean'):.1f}",
    "TwoBufAllStale": f"{simv('S2_unstable','temporal_bufall','stale_mean'):.1f}",
    "TwoAirflowConc": simv('S2_unstable', 'airflow_catchup', 'max_conc'),
    "TwoBufAllMax": f"{simv('S2_unstable','temporal_bufall','late_max'):.0f}",
    "TwoLifoMax": f"{simv('S2_unstable','lifo_backfill','late_max'):.0f}",
    "AgeOldMax": f"{SA['S3_overloaded|oldest-first (BufAll)']['late_max']:,.0f}".replace(",", "{,}"),
    "AgeNewMax": f"{SA['S3_overloaded|newest-first']['late_max']:,.0f}".replace(",", "{,}"),
    "AgeOldStale": f"{SA['S3_overloaded|oldest-first (BufAll)']['stale']:.0f}",
    "AgeFourMax": f"{SA['S3_overloaded|AB-NFB, AGE = 4 h']['late_max']:,.0f}".replace(",", "{,}"),
    "AgeFourStale": f"{SA['S3_overloaded|AB-NFB, AGE = 4 h']['stale']:.0f}",
    "AgeEightMax": f"{SA['S3_overloaded|AB-NFB, AGE = 8 h']['late_max']:,.0f}".replace(",", "{,}"),
    "AgeEightStale": f"{SA['S3_overloaded|AB-NFB, AGE = 8 h']['stale']:.0f}",
    "AgeTwentyFourMax": f"{SA['S3_overloaded|AB-NFB, AGE = 24 h']['late_max']:,.0f}".replace(",", "{,}"),
    "AgeTwentyFourStale": f"{SA['S3_overloaded|AB-NFB, AGE = 24 h']['stale']:.0f}",
    "AgeEightPNN": f"{SA['S3_overloaded|AB-NFB, AGE = 8 h']['late_p99']:.0f}",
    "AgeNewPNN": f"{SA['S3_overloaded|newest-first']['late_p99']:.0f}",
    "AgeOldPNN": f"{SA['S3_overloaded|oldest-first (BufAll)']['late_p99']:.0f}",
    "OneMaxLoss": f"{max(simv('S1_healthy', c, 'loss_mean') + simv('S1_healthy', c, 'kill_mean') for c in configs):.2f}",
}
m.update(extra)
open(os.path.join(PAPER, "numbers.tex"), "w").write("\n".join(put(k, v) for k, v in m.items()) + "\n")
print("\n".join(f"{k} = {v}" for k, v in m.items()))
