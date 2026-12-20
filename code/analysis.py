"""Build figures and summary tables for the manuscript from the result files."""
import json, os, sys, collections
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path.insert(0, os.path.dirname(__file__))
from model import Params, run_trace, INF

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "..", "paper", "figs")
os.makedirs(FIG, exist_ok=True)
plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.linewidth": 0.6,
                     "pdf.fonttype": 42})
INK, MUTED = "#1f1f1f", "#6b6b6b"
C_RUN, C_DROP, C_LATE = "#2a6fb0", "#c0392b", "#e08a1e"

LABEL = {
    "cron": "cron", "systemd": "systemd", "systemd_persist": "systemd Persistent",
    "k8s_allow": "K8s Allow", "k8s_forbid": "K8s Forbid", "k8s_forbid_deadline": "K8s Forbid+deadline",
    "k8s_replace": "K8s Replace", "aps_default": "APScheduler default", "aps_nograce": "APScheduler no-grace",
    "airflow_catchup_mar1": "Airflow catchup, mar=1", "airflow_catchup": "Airflow catchup, mar=16",
    "airflow_nocatchup": "Airflow no-catchup", "temporal_skip": "Temporal Skip",
    "temporal_bufone": "Temporal BufferOne", "temporal_bufall": "Temporal BufferAll",
    "temporal_terminate": "Temporal TerminateOther", "temporal_allowall": "Temporal AllowAll",
    "lifo_backfill": "Newest-first backfill (hyp.)", "ab_nfb": "AB-NFB (proposed)"}


def fig_timeline(configs):
    """Illustrative scenario: outage over ticks 2-4, all jobs 1 tick long."""
    pick = ["cron", "aps_default", "k8s_forbid", "systemd_persist", "temporal_skip",
            "temporal_bufone", "airflow_catchup_mar1"]
    cmap = {c[0]: c for c in configs}
    fig, ax = plt.subplots(figsize=(6.6, 2.5))
    H = 8
    ax.axvspan(1.5, 4.5, color="#dddddd", zorder=0)
    ax.text(3, -0.55, "scheduler down", ha="center", va="bottom", color=MUTED, fontsize=7)
    for i, name in enumerate(pick):
        _, _, catch, ov, W = cmap[name]
        y = len(pick) - 1 - i
        res = run_trace(Params(H, 2, 1, 3, W, catch, ov), {2, 3, 4}, {2: 1, 4: 1, 6: 1, 8: 1})
        for t, v in res.items():
            if v[0] == "start":
                col = C_RUN if v[1] == t else C_LATE
                ax.add_patch(plt.Rectangle((v[1] - 0.42, y - 0.28), 0.84, 0.56, color=col, lw=0))
                ax.text(v[1], y, f"$t_{{{t}}}$", ha="center", va="center", color="white", fontsize=7)
            elif v[0] == "drop":
                ax.text(t, y, "×", ha="center", va="center", color=C_DROP, fontsize=11)
        ax.text(0.35, y, LABEL[name], ha="right", va="center", fontsize=7.5)
    for t in range(2, H + 1, 2):
        ax.axvline(t, color="#bbbbbb", lw=0.5, ls=":", zorder=0)
    ax.set_xlim(0.4, H + 0.6)
    ax.set_ylim(-0.6, len(pick) - 0.1)
    ax.set_yticks([])
    ax.set_xticks(range(1, H + 1))
    ax.set_xlabel("tick (nominal times $t_2,t_4,t_6,t_8$ dotted)")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
    ax.legend(handles=[Patch(color=C_RUN, label="run on time"), Patch(color=C_LATE, label="run late"),
                       Line2D([], [], marker="x", ls="", color=C_DROP, label="dropped")],
              loc="upper center", bbox_to_anchor=(0.62, 1.2), ncol=3, frameon=False, fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "timeline.pdf"))
    plt.close(fig)


def sim_summary():
    d = json.load(open(os.path.join(HERE, "results_sim.json")))
    agg = collections.defaultdict(list)
    for r in d["rows"]:
        agg[(r["scenario"], r["config"])].append(r)
    out = {}
    for (scn, cfg), rs in agg.items():
        loss = np.array([r["dropped"] / r["nominal"] for r in rs]) * 100
        kill = np.array([r["killed"] / r["nominal"] for r in rs]) * 100
        late = np.array([r["late_mean"] for r in rs])
        rng = np.random.default_rng(7)
        boots = [loss[rng.integers(0, len(loss), len(loss))].mean() for _ in range(2000)]
        out[f"{scn}|{cfg}"] = dict(
            loss_mean=float(loss.mean()), loss_ci=[float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
            kill_mean=float(kill.mean()), late_mean=float(late.mean()),
            late_max=float(max(r["late_max"] for r in rs)),
            stale_mean=float(np.mean([r["stale"] for r in rs])),
            max_conc=int(max(r["max_conc"] for r in rs)),
            overlap_min=float(np.mean([r["overlap_min"] for r in rs])),
            down_min=float(np.mean([r["down_min"] for r in rs])))
    return d, out


def fig_tradeoff(d, summ, configs):
    scns = list(d["scenarios"].keys())
    titles = {"S1_healthy": "S1 healthy", "S2_unstable": "S2 unstable infrastructure",
              "S3_overloaded": "S3 overloaded job"}
    fam = {"cron": "o", "systemd": "s", "k8s": "^", "aps": "D", "airflow": "v", "temporal": "P", "lifo": "*", "ab": "X"}
    fcol = {"cron": "#555555", "systemd": "#8c6d31", "k8s": "#2a6fb0", "aps": "#7b3294",
            "airflow": "#1a9850", "temporal": "#d6604d", "lifo": "#000000", "ab": "#b5179e"}
    fig, axs = plt.subplots(1, 3, figsize=(7.0, 2.6))
    for ax, scn in zip(axs, scns):
        for c in configs:
            f = c[0].split("_")[0]
            s = summ[f"{scn}|{c[0]}"]
            lost = s["loss_mean"] + s["kill_mean"]
            ax.scatter(s["late_mean"], lost, marker=fam[f], s=34 if f in ("temporal", "lifo") else 24,
                       color=fcol[f], edgecolor="none", alpha=0.9, zorder=3)
        ax.set_title(titles[scn], fontsize=8)
        ax.set_xscale("symlog", linthresh=0.1, linscale=0.5)
        ax.set_yscale("symlog", linthresh=0.1, linscale=0.5)
        ax.set_xlim(-0.02, 200)
        ax.set_ylim(-0.01, 60)
        from matplotlib.ticker import FixedLocator, FixedFormatter, NullLocator
        ax.xaxis.set_major_locator(FixedLocator([0, 0.1, 1, 10, 100]))
        ax.xaxis.set_major_formatter(FixedFormatter(["0", "0.1", "1", "10", "100"]))
        ax.yaxis.set_major_locator(FixedLocator([0, 0.1, 1, 10]))
        ax.yaxis.set_major_formatter(FixedFormatter(["0", "0.1", "1", "10"]))
        ax.xaxis.set_minor_locator(NullLocator()); ax.yaxis.set_minor_locator(NullLocator())
        ax.set_xlabel("mean start delay (min)")
        ax.grid(color="#e5e5e5", lw=0.5)
        for s_ in ("top", "right"):
            ax.spines[s_].set_visible(False)
    axs[0].set_ylabel("runs lost: dropped + killed (%)")
    from matplotlib.lines import Line2D
    hand = [Line2D([], [], marker=fam[k], ls="", color=fcol[k], label={"aps": "APScheduler", "lifo": "newest-first (hyp.)", "ab": "AB-NFB", "k8s": "Kubernetes"}.get(k, k),
                   markersize=5) for k in fam]
    fig.legend(handles=hand, loc="upper center", ncol=8, frameon=False, fontsize=7, bbox_to_anchor=(0.5, 1.02))
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(os.path.join(FIG, "tradeoff.pdf"))
    plt.close(fig)


def age_summary():
    d = json.load(open(os.path.join(HERE, "results_sim_age.json")))
    agg = collections.defaultdict(list)
    for r in d["rows"]:
        agg[(r["scenario"], r["variant"])].append(r)
    out = {}
    for (scn, v), rs in agg.items():
        out[f"{scn}|{v}"] = dict(late_mean=float(np.mean([r["late_mean"] for r in rs])),
                                 late_p99=float(np.mean([r["late_p99"] for r in rs])),
                                 late_max=float(max(r["late_max"] for r in rs)),
                                 stale=float(np.mean([r["stale"] for r in rs])),
                                 dropped=int(sum(r["dropped"] for r in rs)))
    return d, out


def fig_age(d, summ):
    fig, axs = plt.subplots(1, 2, figsize=(6.8, 2.6))
    for ax, scn, title in zip(axs, ["S2_unstable", "S3_overloaded"], ["S2 unstable infrastructure", "S3 overloaded job"]):
        xs, ys, groups = [], [], {}
        for v in d["variants"]:
            s = summ[f"{scn}|{v}"]
            col = "#2a6fb0" if v.startswith("oldest") else "#000000" if v.startswith("newest") else "#b5179e"
            mk = "s" if v.startswith("oldest") else "*" if v.startswith("newest") else "X"
            ax.scatter(s["stale"], s["late_max"], color=col, marker=mk, s=36, zorder=3)
            lab = v.replace("AB-NFB, AGE = ", "AGE ").replace(" (BufAll)", "")
            groups.setdefault((round(s["stale"], 2), round(s["late_max"])), []).append(lab)
            if v.startswith("AB-NFB"):
                xs.append(s["stale"]); ys.append(s["late_max"])
        items = sorted(groups.items())
        xmax = max(k[0] for k, _ in items) or 1
        for k, ((x, y), labs) in enumerate(items):
            ha = "right" if x >= 0.95 * xmax else "left" if x <= 0.05 * xmax else "center"
            ax.annotate(" = ".join(labs), (x, y), textcoords="offset points", xytext=(0, 7 if k % 2 == 0 else -13),
                        fontsize=6.5, color=MUTED, ha=ha)
        ax.plot(xs, ys, color="#b5179e", lw=0.8, alpha=0.6, zorder=2)
        if scn == "S3_overloaded":
            ax.set_yscale("log")
        ax.margins(x=0.12, y=0.15)
        ax.set_title(title, fontsize=8)
        ax.set_xlabel("stale starts per 30 days (mean)")
        ax.grid(color="#e5e5e5", lw=0.5)
        for s_ in ("top", "right"):
            ax.spines[s_].set_visible(False)
    axs[0].set_ylabel("largest start delay (min)")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "abnfb.pdf"))
    plt.close(fig)


def matrix_summary(path):
    M = json.load(open(path))
    cells = {}
    for r in M["results"]:
        cells[f"{r['config']}|{r['env']}|{r['property']}"] = (r["verdict"], r["cex_steps"], r["distinct_states"])
    states = collections.defaultdict(int)
    for r in M["results"]:
        if r["verdict"] == "holds":
            k = (r["config"], r["env"])
            states[k] = max(states[k], r["distinct_states"])
    full = {f"{k[0]}|{k[1]}": v for k, v in states.items()}
    all5 = [c[0] for c in M["meta"]["configs"]
            if all(cells[f"{c[0]}|outage|{p}"][0] == "holds" for p in M["meta"]["props"])]
    return dict(meta=M["meta"], cells=cells, full_states=full,
                total_runs=len(M["results"]), total_seconds=sum(r["seconds"] for r in M["results"]),
                max_states=max(states.values()), configs_all5_under_outage=all5,
                n_violated=sum(1 for r in M["results"] if r["verdict"] == "violated"),
                max_cex=max((r["cex_steps"] or 0) for r in M["results"]))


def main():
    main_path = os.path.join(HERE, "..", "tla", "results_matrix_main.json")
    ms = matrix_summary(main_path)
    configs = [tuple(c) for c in ms["meta"]["configs"]]
    fig_timeline(configs)
    d, summ = sim_summary()
    fig_tradeoff(d, summ, configs)
    da, sa = age_summary()
    fig_age(da, sa)
    small = matrix_summary(os.path.join(HERE, "..", "tla", "results_matrix.json"))
    json.dump({"matrix_main": {k: v for k, v in ms.items() if k != "meta"},
               "matrix_small": {k: small[k] for k in ("total_runs", "total_seconds", "max_states",
                                                       "configs_all5_under_outage", "n_violated")},
               "sim": summ, "sim_age": sa}, open(os.path.join(HERE, "results_summary.json"), "w"), indent=1)
    print("runs", ms["total_runs"], "sec", round(ms["total_seconds"]), "max states", ms["max_states"],
          "violated", ms["n_violated"], "max cex", ms["max_cex"], "all5:", ms["configs_all5_under_outage"])


if __name__ == "__main__":
    main()
