#!/usr/bin/env python3
"""
Plain-text report on the collected arXiv + Semantic Scholar dataset.

Usage:
    python dataset_report.py --data-dir data --out data/dataset_report.txt

Reads:  data/papers_meta.csv, data/edges.csv, data/s2_raw.jsonl (optional)
Writes: the report to stdout and to --out (plain text, safe to paste into an e-mail).
Requires: pandas, numpy
"""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

W = 78
lines = []


def p(text=""):
    lines.append(text)


def section(title):
    p()
    p("=" * W)
    p(title)
    p("=" * W)


def sub(title):
    p()
    p(title)
    p("-" * len(title))


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "n/a"


def bar(v, vmax, width=30):
    return "#" * int(round(width * v / vmax)) if vmax else ""


def short(text, n=62):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 3] + "..."


def describe(s, label, fmt="{:,.1f}"):
    s = pd.to_numeric(s, errors="coerce").dropna()
    if s.empty:
        p(f"  {label}: no data")
        return
    q = s.quantile([0.05, 0.25, 0.5, 0.75, 0.95])
    f = fmt.format
    p(f"  {label}")
    p(f"    count={len(s):,}  mean={f(s.mean())}  std={f(s.std())}")
    p(f"    min={f(s.min())}  p5={f(q[.05])}  p25={f(q[.25])}  median={f(q[.5])}  "
      f"p75={f(q[.75])}  p95={f(q[.95])}  max={f(s.max())}")


def ranked(series, total, n=15, label_w=26):
    series = series.sort_values(ascending=False)
    if series.empty:
        return
    vmax = series.iloc[0]
    for k, v in series.head(n).items():
        p(f"  {str(k):<{label_w}} {v:>9,} {pct(v, total):>7}  {bar(v, vmax)}")


def components(edges):
    """Weakly connected components via union-find; returns sorted list of sizes."""
    nodes = pd.unique(edges[["src", "dst"]].values.ravel())
    idx = {n: i for i, n in enumerate(nodes)}
    parent = list(range(len(nodes)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in zip(edges["src"].map(idx), edges["dst"].map(idx)):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    sizes = Counter(find(i) for i in range(len(nodes)))
    return sorted(sizes.values(), reverse=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--out", default="data/dataset_report.txt")
    args = ap.parse_args()
    d = Path(args.data_dir)

    # ------------------------------------------------------------------ load
    meta = pd.read_csv(d / "papers_meta.csv", dtype={"id": str})
    edges = pd.read_csv(d / "edges.csv", dtype=str) if (d / "edges.csv").exists() \
        else pd.DataFrame(columns=["src", "dst"])
    raw = pd.read_json(d / "s2_raw.jsonl", lines=True, dtype={"id": str}) \
        if (d / "s2_raw.jsonl").exists() else None

    n_dup_ids = int(meta["id"].duplicated().sum())
    meta = meta.drop_duplicates("id", keep="first").reset_index(drop=True)
    if raw is not None:
        raw = raw.drop_duplicates("id", keep="last").reset_index(drop=True)
    if "source" not in meta:
        meta["source"] = np.nan
    meta["source"] = meta["source"].fillna("core")
    meta["published"] = pd.to_datetime(meta["published"], utc=True, errors="coerce")
    meta["year"] = meta["published"].dt.year
    meta["archive"] = meta["primary_category"].astype(str).str.split(".").str[0]
    meta["abs_words"] = meta["abstract"].fillna("").str.split().str.len()
    meta["title_words"] = meta["title"].fillna("").str.split().str.len()
    meta["n_cats"] = meta["categories"].fillna("").str.split().str.len()
    meta["n_authors"] = meta["authors"].fillna("").apply(
        lambda s: len([a for a in s.split("; ") if a]))
    core = meta[meta["source"] == "core"]
    N = len(meta)

    p("DATASET REPORT: arXiv papers + citation links (Semantic Scholar)")

    # -------------------------------------------------------------- 1 overview
    section("1. OVERVIEW")
    p(f"  Papers (nodes) in dataset ............ {N:,}")
    for src, cnt in meta["source"].value_counts().items():
        label = "random sample by category/month" if src == "core" \
            else "added by citation snowball (biased to highly cited)"
        p(f"    - source '{src}': {cnt:,} ({pct(cnt, N)})  [{label}]")
    p(f"  Citation edges inside dataset ........ {len(edges):,}")
    p(f"  Publication period ................... {meta['published'].min():%Y-%m-%d} "
      f"to {meta['published'].max():%Y-%m-%d}")
    p(f"  Distinct primary categories .......... {meta['primary_category'].nunique()}")
    p(f"  Distinct archives (top-level areas) .. {meta['archive'].nunique()}")
    p(f"  Duplicate ids in file (removed) ...... {n_dup_ids:,}")
    p(f"  Duplicate titles (case-insens.) ...... "
      f"{int(meta['title'].str.lower().str.strip().duplicated().sum()):,}")

    # ------------------------------------------------------------- 2 time axis
    section("2. TIME DISTRIBUTION (by first submission year)")
    by_year = meta.groupby(["year", "source"]).size().unstack(fill_value=0)
    cols = list(by_year.columns)
    p("  year  " + "  ".join(f"{c:>9}" for c in cols) + "      total")
    vmax = by_year.sum(axis=1).max()
    for y, row in by_year.iterrows():
        tot = int(row.sum())
        p(f"  {int(y)}  " + "  ".join(f"{int(row[c]):>9,}" for c in cols)
          + f"  {tot:>9,}  {bar(tot, vmax)}")

    # -------------------------------------------------------------- 3 categories
    section("3. SUBJECT CATEGORIES")
    sub("3.1 Top-level archives (all papers)")
    ranked(meta["archive"].value_counts(), N, n=20)
    sub("3.2 Top 25 primary categories (all papers)")
    ranked(meta["primary_category"].value_counts(), N, n=25)
    sub("3.3 Primary categories in the random 'core' sample only")
    ranked(core["primary_category"].value_counts(), len(core), n=25)
    p()
    p("  NOTE: the core sample was collected with a fixed per-category/per-month cap,")
    p("  so category counts reflect the sampling design, NOT the true volume of")
    p("  publications. For growth analysis use within-category trends, or normalise")
    p("  by the real arXiv monthly totals.")
    sub("3.4 Cross-listing")
    p(f"  Mean categories per paper: {meta['n_cats'].mean():.2f}; "
      f"papers with >1 category: {pct(int((meta['n_cats'] > 1).sum()), N)}")

    # ---------------------------------------------------------- 4 category trend
    section("4. CORE SAMPLE: PAPERS PER YEAR FOR THE 10 LARGEST CATEGORIES")
    top = core["primary_category"].value_counts().head(10).index
    pivot = (core[core["primary_category"].isin(top)]
             .groupby(["year", "primary_category"]).size()
             .unstack(fill_value=0)[list(top)])
    pivot.index = pivot.index.astype(int)
    p(pivot.to_string())

    # -------------------------------------------------------------------- 5 text
    section("5. TEXT FIELDS")
    describe(meta["abs_words"], "Abstract length (words)")
    describe(meta["title_words"], "Title length (words)")
    p(f"  Empty abstracts: {int((meta['abs_words'] == 0).sum()):,}   "
      f"Empty titles: {int((meta['title_words'] == 0).sum()):,}")

    # ----------------------------------------------------------------- 6 authors
    section("6. AUTHORS")
    all_auth = (meta["authors"].dropna().str.split("; ").explode().str.strip())
    all_auth = all_auth[all_auth != ""]
    p(f"  Distinct author names: {all_auth.nunique():,} "
      f"(names are not disambiguated; same name = same person here)")
    describe(meta["n_authors"], "Authors per paper")
    sub("Most frequent authors in the dataset")
    ranked(all_auth.value_counts(), N, n=10, label_w=30)

    # ------------------------------------------------------------ 7 completeness
    section("7. FIELD COMPLETENESS (non-empty share)")
    for c in ["title", "abstract", "published", "primary_category", "authors",
              "doi", "journal_ref", "citation_count"]:
        if c in meta:
            nn = int(meta[c].notna().sum() - (meta[c].astype(str).str.strip() == "").sum())
            nn = max(nn, 0)
            p(f"  {c:<18} {nn:>9,}  {pct(nn, N):>7}")

    # -------------------------------------------------------- 8 Semantic Scholar
    section("8. SEMANTIC SCHOLAR COVERAGE")
    if raw is None:
        p("  s2_raw.jsonl not found.")
    else:
        found = int(raw["found"].sum())
        with_refs = int((raw["refs"].str.len() > 0).sum())
        p(f"  Papers queried so far ................ {len(raw):,} of {N:,} ({pct(len(raw), N)})")
        p(f"  Found in Semantic Scholar ............ {found:,} ({pct(found, len(raw))} of queried)")
        p(f"  With >=1 reference to an arXiv paper . {with_refs:,}")
        p(f"  Total arXiv references retrieved ..... {int(raw['refs'].str.len().sum()):,}")
        p(f"  Not yet queried ...................... {N - len(raw):,}")
        sub("Number of arXiv references per paper (queried & found)")
        describe(raw.loc[raw["found"], "refs"].str.len(), "arXiv references per paper")

    # -------------------------------------------------------- 9 citation counts
    section("9. CITATION COUNTS (global, from Semantic Scholar)")
    cc = pd.to_numeric(meta["citation_count"], errors="coerce")
    p(f"  Papers with a citation count: {int(cc.notna().sum()):,} ({pct(int(cc.notna().sum()), N)})")
    describe(cc, "Citation count (all arXiv/S2, not only inside dataset)", fmt="{:,.0f}")
    p(f"  Share with zero citations: {pct(int((cc == 0).sum()), int(cc.notna().sum()))}")
    sub("Mean / median citations by publication year (core sample)")
    ct = core.assign(cc=pd.to_numeric(core["citation_count"], errors="coerce")) \
        .dropna(subset=["cc"]).groupby("year")["cc"].agg(["count", "mean", "median"])
    p("  year      n_papers      mean   median")
    for y, r in ct.iterrows():
        p(f"  {int(y)}  {int(r['count']):>10,}  {r['mean']:>8.1f}  {r['median']:>7.0f}")
    sub("Top 10 papers by global citation count")
    for _, r in meta.assign(cc=cc).nlargest(10, "cc").iterrows():
        p(f"  {int(r['cc']):>8,}  {r['id']:<12} {r['primary_category']:<10} "
          f"{int(r['year']) if pd.notna(r['year']) else '----'}  {short(r['title'])}")

    # ----------------------------------------------------------- 10 citation graph
    section("10. CITATION GRAPH (edges inside the dataset; src cites dst)")
    if edges.empty:
        p("  No edges found.")
    else:
        ids = set(meta["id"])
        done = set(raw.loc[raw["found"], "id"]) if raw is not None else ids
        n_nodes_edges = len(pd.unique(edges[["src", "dst"]].values.ravel()))
        p(f"  Edges ................................ {len(edges):,}")
        p(f"  Nodes touched by >=1 edge ............ {n_nodes_edges:,} ({pct(n_nodes_edges, N)} of papers)")
        p(f"  Density (directed) ................... {len(edges) / (N * (N - 1)):.2e}")
        p(f"  Self-loops ........................... {int((edges['src'] == edges['dst']).sum())}")
        p(f"  Edges with an endpoint missing in meta  {int((~edges['src'].isin(ids) | ~edges['dst'].isin(ids)).sum())}")
        p()
        p("  CAVEAT: out-edges exist only for papers already queried in Semantic Scholar,")
        p("  so in-degree of a paper is a lower bound until collection is complete.")

        outdeg = edges.groupby("src").size().reindex(list(done)).fillna(0)
        indeg = edges.groupby("dst").size().reindex(meta["id"]).fillna(0)
        sub("Out-degree (references inside dataset), queried papers only")
        describe(outdeg, "out-degree")
        sub("In-degree (citations from inside dataset), all papers")
        describe(indeg, "in-degree")
        p(f"  Papers never cited inside dataset: {pct(int((indeg == 0).sum()), N)}")

        sub("Top 10 papers by in-degree (most cited within the dataset)")
        info = meta.set_index("id")
        for pid, v in indeg.sort_values(ascending=False).head(10).items():
            r = info.loc[pid]
            p(f"  {int(v):>7,}  {pid:<12} {r['primary_category']:<10} "
              f"{int(r['year']) if pd.notna(r['year']) else '----'}  {short(r['title'])}")

        sub("Weakly connected components")
        sizes = components(edges)
        p(f"  Number of components: {len(sizes):,}")
        p(f"  Largest component: {sizes[0]:,} nodes ({pct(sizes[0], n_nodes_edges)} of connected nodes)")
        p(f"  Isolated papers (no edges at all): {N - n_nodes_edges:,} ({pct(N - n_nodes_edges, N)})")

        sub("Temporal sanity check")
        ymap = info["year"]
        ys, yd = edges["src"].map(ymap), edges["dst"].map(ymap)
        ok = ys.notna() & yd.notna()
        p(f"  Edges where citing year >= cited year: {pct(int((ys[ok] >= yd[ok]).sum()), int(ok.sum()))}")
        p("  (expected ~100%; small deviations come from preprint version dates)")

        sub("Citations within vs across categories")
        cmap = info["primary_category"]
        amap = info["archive"]
        cs, cd = edges["src"].map(cmap), edges["dst"].map(cmap)
        as_, ad = edges["src"].map(amap), edges["dst"].map(amap)
        p(f"  Same primary category: {pct(int((cs == cd).sum()), len(edges))}")
        p(f"  Same archive (top-level area): {pct(int((as_ == ad).sum()), len(edges))}")
        flow = (pd.DataFrame({"from": cs, "to": cd}).dropna()
                .query("`from` != `to`").groupby(["from", "to"]).size()
                .sort_values(ascending=False).head(10))
        sub("Top 10 cross-category citation flows (citing -> cited)")
        for (a, b), v in flow.items():
            p(f"  {a:<12} -> {b:<12} {v:>9,}")

    p()
    p("=" * W)
    p("END OF REPORT")

    text = "\n".join(lines)
    print(text)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"\n[saved to {args.out}]")


if __name__ == "__main__":
    main()