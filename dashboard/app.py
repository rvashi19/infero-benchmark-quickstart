"""Streamlit dashboard. Reads saved results from results/ and needs no API key.

streamlit run dashboard/app.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so `benchmark` imports work when launched via `streamlit run`

from benchmark import routing  # noqa: E402
from benchmark.failover import demo_scenarios  # noqa: E402
from benchmark.metrics import accuracy_by_category  # noqa: E402
from benchmark.reporting import LIMITATIONS, SYNTHETIC_BANNER, fmt  # noqa: E402

st.set_page_config(page_title="Infero benchmark quickstart", layout="wide")
TEMPLATE = "plotly_white"
COLORS = {"direct": "#6B7280", "infero-auto": "#2563EB", "infero-pinned": "#0D9488"}


@st.cache_data
def find_runs() -> list[str]:
    return sorted((p.parent.relative_to(ROOT).as_posix() for p in ROOT.glob("results/*/*/summary.json")), reverse=True)


@st.cache_data
def load_run(rel: str):
    d = ROOT / rel
    return json.loads((d / "summary.json").read_text(encoding="utf-8")), json.loads(
        (d / "requests.json").read_text(encoding="utf-8")
    )


@st.cache_data(ttl=300)
def load_public(offline: bool):
    return routing.load_all(offline=offline)


st.title("Your first 100 requests with Infero")
st.caption("Independent community project, not an official Infero product.")

runs = find_runs()
with st.sidebar:
    st.header("Data")
    if not runs:
        st.warning("No results yet. Run `python -m benchmark.cli run` first.")
        st.stop()
    run_dir = st.selectbox("Benchmark run", runs)
    live_public = st.toggle(
        "Fetch live public routing data",
        value=False,
        help="Off = use the saved snapshot in results/demo/public_snapshot (works offline).",
    )

full, records = load_run(run_dir)
meta, summary = full["meta"], full["summary"]
df = pd.DataFrame(records)
df = df[~df["warmup"]]
synthetic = meta.get("synthetic", False)
if synthetic:
    st.warning(f"**{SYNTHETIC_BANNER}** Run with `--live` to produce real measurements.")
else:
    st.info(
        f"Live run {meta['run_id']}: {meta['prompts']} prompts per target, "
        f"{meta['started_at']} to {meta['finished_at']}."
    )

overview, compare, routing_tab, inspector, failover_tab = st.tabs(
    ["Overview", "Benchmark comparison", "Provider routing", "Request inspector", "Failover (simulated)"]
)

with overview:
    targets = list(summary["targets"])
    focus = st.radio(
        "Target", targets, horizontal=True, index=targets.index("infero-auto") if "infero-auto" in targets else 0
    )
    s = summary["targets"][focus]
    d = summary["vs_baseline"].get(focus, {})
    c = st.columns(5)
    diff = d.get("cost_per_success_pct")
    c[0].metric(
        "Cost per success vs direct",
        fmt(diff, "diff") if diff is not None else "n/a",
        help="Negative = cheaper than direct. Estimated from tokens x list price.",
        delta=None if diff is None else ("cheaper" if diff < 0 else "more expensive"),
        delta_color="normal" if diff is not None and diff < 0 else "inverse",
    )
    c[1].metric("Median latency", fmt(s["latency_median_ms"], "ms"))
    c[2].metric("P95 latency", fmt(s["latency_p95_ms"], "ms"))
    c[3].metric("Success rate", fmt(s["success_rate"], "pct"))
    c[4].metric("Output accuracy", fmt(s["accuracy"], "pct"))
    st.markdown(
        f"Sample: **{meta['prompts']} prompts per target**, seed {meta['seed']}, "
        f"temperature {meta['temperature']}, max_tokens {meta['max_tokens']}."
    )
    price_rows = [
        {
            "target": k,
            **(v or {"input_per_m": None, "output_per_m": None, "source": "no verified price", "fetched_at": None}),
        }
        for k, v in meta["prices"].items()
    ]
    st.subheader("Pricing used")
    st.dataframe(pd.DataFrame(price_rows), hide_index=True, use_container_width=True)
    with st.expander("Limitations"):
        for x in LIMITATIONS:
            st.markdown(f"- {x}")

with compare:
    rows = [{"target": k, **v} for k, v in summary["targets"].items()]
    sdf = pd.DataFrame(rows)
    a, b = st.columns(2)
    a.plotly_chart(
        px.bar(
            sdf,
            x="target",
            y="avg_cost_per_success_usd",
            color="target",
            color_discrete_map=COLORS,
            template=TEMPLATE,
            title="Estimated cost per successful request (USD)",
        ),
        use_container_width=True,
    )
    ok = df[df["success"]]
    b.plotly_chart(
        px.box(
            ok,
            x="target",
            y="latency_ms",
            color="target",
            color_discrete_map=COLORS,
            points="all",
            template=TEMPLATE,
            title="End-to-end latency (ms), successful requests",
        ),
        use_container_width=True,
    )
    a, b = st.columns(2)
    sf = df.assign(result=df["success"].map({True: "success", False: "failure"}))
    sf = sf.groupby(["target", "result"]).size().reset_index(name="requests")
    a.plotly_chart(
        px.bar(
            sf,
            x="target",
            y="requests",
            color="result",
            template=TEMPLATE,
            color_discrete_map={"success": "#16A34A", "failure": "#DC2626"},
            title="Success vs failure",
        ),
        use_container_width=True,
    )
    tok = sdf.melt(id_vars="target", value_vars=["input_tokens", "output_tokens"], var_name="kind", value_name="tokens")
    b.plotly_chart(
        px.bar(
            tok,
            x="target",
            y="tokens",
            color="kind",
            barmode="group",
            template=TEMPLATE,
            title="Token usage (successful requests)",
        ),
        use_container_width=True,
    )
    acc = accuracy_by_category(records)
    st.plotly_chart(
        px.bar(
            acc,
            x="category",
            y="accuracy",
            color="target",
            barmode="group",
            color_discrete_map=COLORS,
            template=TEMPLATE,
            range_y=[0, 1],
            title="Accuracy by prompt category",
        ),
        use_container_width=True,
    )
    if summary["vs_baseline"]:
        st.subheader("Difference vs direct (negative = lower)")
        st.dataframe(pd.DataFrame(summary["vs_baseline"]).T.round(1), use_container_width=True)

with routing_tab:
    st.markdown(
        "**Two different kinds of data live here.** *Published* numbers come from Infero's public endpoints "
        "(their measurements across all traffic). *Observed* numbers come from this benchmark run "
        "(our requests, from this machine). Neither guarantees which provider serves your next request."
    )
    try:
        pub = load_public(offline=not live_public)
    except Exception as e:  # noqa: BLE001 - show any network/parse problem, fall back to the snapshot
        st.error(f"Could not load live public data ({e}); using the saved snapshot.")
        pub = load_public(offline=True)
    st.caption(
        f"Source: {pub['pricing']['source']} | read {pub['pricing']['fetched_at']} | "
        f"status generated {routing.status_generated_at(pub)}"
    )
    st.subheader("Observed: who actually served our requests (x-infero-provider)")
    prov = df.assign(provider=df["provider"].fillna("unknown")).groupby(["target", "provider"]).size()
    st.plotly_chart(
        px.bar(prov.reset_index(name="requests"), x="target", y="requests", color="provider", template=TEMPLATE),
        use_container_width=True,
    )
    models = routing.models_table(pub)
    chat = models[models["kind"] == "chat"]
    default = meta["target_models"].get("infero-auto", "gpt-oss-120b")
    names = sorted(chat["model"])
    model = st.selectbox("Model", names, index=names.index(default) if default in names else 0)
    sp = routing.sticker_price(pub, model) or {}
    st.markdown(f"Infero price: **${sp.get('price_in')}/1M input, ${sp.get('price_out')}/1M output**")
    st.subheader("Published: provider routes for this model")
    st.dataframe(routing.providers_for_model(pub, model), hide_index=True, use_container_width=True)
    st.caption(
        "upstream_cost_* is what Infero discloses it pays each provider; you are billed the Infero price. "
        "Canary columns appear only when /v1/quality has results for this model."
    )
    hist = routing.price_history(pub, model)
    if len(hist) > 1:
        st.plotly_chart(
            px.line(
                hist,
                x="time",
                y=["sticker_in", "sticker_out"],
                markers=True,
                template=TEMPLATE,
                title="Published price history (USD / 1M tokens)",
            ),
            use_container_width=True,
        )
    else:
        st.caption(f"Price history: {len(hist)} observation(s) for this model, nothing to chart yet.")
    st.subheader("Published: provider reliability")
    st.dataframe(routing.provider_overview(pub), hide_index=True, use_container_width=True)
    with st.expander("All available models"):
        st.dataframe(models, hide_index=True, use_container_width=True)

with inspector:
    f1, f2, f3 = st.columns(3)
    tsel = f1.multiselect("Target", sorted(df["target"].unique()), default=sorted(df["target"].unique()))
    csel = f2.multiselect("Category", sorted(df["category"].unique()), default=sorted(df["category"].unique()))
    only_bad = f3.checkbox("Only failures or wrong answers")
    view = df[df["target"].isin(tsel) & df["category"].isin(csel)]
    if only_bad:
        view = view[(~view["success"]) | (view["correct"] == False)]  # noqa: E712 - pandas element-wise
    cols = [
        "prompt_id",
        "category",
        "target",
        "provider",
        "success",
        "correct",
        "latency_ms",
        "input_tokens",
        "output_tokens",
        "estimated_cost_usd",
        "error_category",
    ]
    st.dataframe(view[cols], hide_index=True, use_container_width=True)
    if len(view):
        pick = st.selectbox(
            "Inspect request", view.index, format_func=lambda i: f"{df.loc[i, 'prompt_id']} / {df.loc[i, 'target']}"
        )
        r = df.loc[pick]
        prompts = {
            p["id"]: p
            for p in json.loads((ROOT / "datasets/benchmark_prompts.json").read_text(encoding="utf-8"))["prompts"]
        }
        p = prompts.get(r["prompt_id"], {})
        a, b = st.columns(2)
        a.markdown("**Prompt**")
        a.code(p.get("prompt", ""), language=None)
        a.markdown(f"**Evaluation:** `{p.get('method')}`, expected `{p.get('expected', p.get('pattern'))}`")
        b.markdown("**Model response**")
        b.code(r["response_text"] or "(none)", language=None)
        b.markdown(f"**Outcome:** {r['eval_detail'] or r['error_detail'] or ''}")
        st.json({k: (None if pd.isna(v) else v) for k, v in r.items() if k not in ("response_text",)}, expanded=False)
    st.download_button("Download requests (CSV)", view.to_csv(index=False), "requests.csv", "text/csv")
    st.download_button("Download summary (JSON)", json.dumps(full, indent=1), "summary.json", "application/json")

with failover_tab:
    st.warning(
        "SIMULATED. These journeys come from a local, in-process model of the documented routing "
        "controls. They do not test Infero's production infrastructure."
    )
    for name, (status, journey) in demo_scenarios().items():
        st.markdown(f"**{name}**: final status `{status}`")
        cols = st.columns(max(len(journey), 1))
        for col, step in zip(cols, journey, strict=False):
            ok = step.status == 200
            col.markdown(
                f"<div style='border:1px solid {'#16A34A' if ok else '#DC2626'};border-radius:6px;padding:8px'>"
                f"<b>{step.provider}</b><br>HTTP {step.status}<br>{step.outcome}<br>{step.latency_ms:,.0f} ms</div>",
                unsafe_allow_html=True,
            )
    st.markdown("See `docs/failover-tutorial.md` for what each scenario means.")
