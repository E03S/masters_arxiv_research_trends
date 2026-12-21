"""
Сбор датасета статей arXiv + графа цитирований.

Этап 1. Метаданные (название, аннотация, категории, даты) через arXiv API:
    python arxiv_pipeline.py metadata --categories cs.LG cs.CV cs.CL stat.ML \
        --start-year 2015 --end-year 2024 --per-month 500 --out data/papers.jsonl

Этап 2. Цитирования через Semantic Scholar Graph API:
    python arxiv_pipeline.py citations --papers data/papers.jsonl \
        --out-dir data/ [--api-key YOUR_KEY]

Результат:
    data/papers.jsonl      - метаданные статей
    data/s2_raw.jsonl      - сырые ответы Semantic Scholar (для докачки)
    data/papers_meta.csv   - таблица статей (id, title, abstract, category, date, ...)
    data/edges.csv         - рёбра графа (src цитирует dst), только внутри датасета

Зависимости: pip install arxiv requests pandas tqdm
"""
import argparse
import calendar
import json
import re
import time
from pathlib import Path

import arxiv
import pandas as pd
import requests
from tqdm import tqdm

S2_BATCH_URL = "https://api.semanticscholar.org/graph/v1/paper/batch"


# ----------------------------------------------------------------------------
# Этап 1: метаданные arXiv
# ----------------------------------------------------------------------------
def clean_id(entry_id: str) -> str:
    """http://arxiv.org/abs/1706.03762v7 -> 1706.03762"""
    return re.sub(r"v\d+$", "", entry_id.split("/abs/")[-1])


def month_ranges(start_year: int, end_year: int):
    for y in range(start_year, end_year + 1):
        for m in range(1, 13):
            last_day = calendar.monthrange(y, m)[1]
            yield f"{y}-{m:02d}", f"{y}{m:02d}010000", f"{y}{m:02d}{last_day}2359"


def load_ids(path: Path) -> set:
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as f:
        return {json.loads(line)["id"] for line in f if line.strip()}


def cmd_metadata(args):
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done_file = out.with_suffix(".done")
    done = set(done_file.read_text().split("\n")) if done_file.exists() else set()
    seen = load_ids(out)

    # arXiv просит не чаще 1 запроса в 3 секунды
    client = arxiv.Client(page_size=100, delay_seconds=3.0, num_retries=5)

    tasks = [(c, *mr) for c in args.categories
             for mr in month_ranges(args.start_year, args.end_year)]

    with open(out, "a", encoding="utf-8") as f_out:
        for cat, label, a, b in tqdm(tasks, desc="cat/month"):
            key = f"{cat}|{label}"
            if key in done:
                continue
            # разбиваем по месяцам: у API лимит на глубину выдачи (~30k)
            search = arxiv.Search(
                query=f"cat:{cat} AND submittedDate:[{a} TO {b}]",
                max_results=args.per_month,
                sort_by=arxiv.SortCriterion.SubmittedDate,
            )
            try:
                for r in client.results(search):
                    pid = clean_id(r.entry_id)
                    if pid in seen:
                        continue
                    seen.add(pid)
                    rec = {
                        "id": pid,
                        "title": " ".join(r.title.split()),
                        "abstract": " ".join(r.summary.split()),
                        "published": r.published.isoformat(),
                        "updated": r.updated.isoformat(),
                        "primary_category": r.primary_category,
                        "categories": r.categories,
                        "authors": [x.name for x in r.authors],
                        "doi": r.doi,
                        "journal_ref": r.journal_ref,
                    }
                    f_out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f_out.flush()
            except Exception as e:  # сетевые сбои: пропускаем, повторим при следующем запуске
                print(f"[warn] {key}: {e}")
                continue
            with open(done_file, "a") as fd:
                fd.write(key + "\n")
            done.add(key)

    print(f"Готово. Статей в файле: {len(seen)}")


# ----------------------------------------------------------------------------
# Этап 2: цитирования Semantic Scholar
# ----------------------------------------------------------------------------
def s2_request(ids, api_key=None, max_retries=10):
    """Возвращает список ответов или None, если все попытки неудачны."""
    headers = {"x-api-key": api_key} if api_key else {}
    params = {"fields": "externalIds,year,citationCount,references.externalIds"}
    payload = {"ids": [f"ARXIV:{i}" for i in ids]}
    for attempt in range(max_retries):
        try:
            resp = requests.post(S2_BATCH_URL, params=params, json=payload,
                                 headers=headers, timeout=120)
        except requests.RequestException:
            time.sleep(min(120, 5 * (attempt + 1)))
            continue
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (429, 500, 502, 503, 504):
            retry_after = resp.headers.get("Retry-After", "")
            wait = float(retry_after) if retry_after.isdigit() else min(120, 5 * (attempt + 1))
            time.sleep(wait)
            continue
        resp.raise_for_status()
    return None


def cmd_citations(args):
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / "s2_raw.jsonl"

    papers = pd.read_json(args.papers, lines=True, dtype={"id": str})
    all_ids = papers["id"].tolist()
    done = load_ids(raw_path)
    todo = [i for i in all_ids if i not in done]
    print(f"Всего: {len(all_ids)}, осталось запросить: {len(todo)}")

    fails = 0
    with open(raw_path, "a", encoding="utf-8") as f:
        for k in tqdm(range(0, len(todo), args.batch), desc="Semantic Scholar"):
            chunk = todo[k:k + args.batch]
            data = s2_request(chunk, args.api_key)
            if data is None:  # пачку пропускаем, она будет запрошена при следующем запуске
                fails += 1
                print(f"[warn] пачка {k} пропущена ({fails} подряд)")
                if fails >= 5:
                    print("Слишком много сбоев подряд, останавливаюсь. "
                          "Запустите команду позже — прогресс сохранён.")
                    break
                continue
            fails = 0
            for pid, item in zip(chunk, data):
                if item is None:  # статья не найдена в S2
                    rec = {"id": pid, "found": False, "citation_count": None, "refs": []}
                else:
                    refs = [r["externalIds"]["ArXiv"]
                            for r in (item.get("references") or [])
                            if r and r.get("externalIds") and r["externalIds"].get("ArXiv")]
                    rec = {"id": pid, "found": True,
                           "citation_count": item.get("citationCount"),
                           "refs": refs}
                f.write(json.dumps(rec) + "\n")
            f.flush()
            time.sleep(1.0 if args.api_key else 3.0)

    # --- сборка итоговых таблиц ---
    raw = pd.read_json(raw_path, lines=True, dtype={"id": str})
    raw = raw.drop_duplicates("id", keep="last").reset_index(drop=True)
    id_set = set(all_ids)
    edges = [(row.id, dst) for row in raw.itertuples() for dst in row.refs if dst in id_set]
    edges_df = pd.DataFrame(edges, columns=["src", "dst"]).drop_duplicates()
    edges_df.to_csv(out_dir / "edges.csv", index=False)

    # все ссылки на arXiv-статьи, в том числе вне датасета (для расширения выборки)
    edges_all = pd.DataFrame([(r.id, d) for r in raw.itertuples() for d in r.refs],
                             columns=["src", "dst"]).drop_duplicates()
    edges_all.to_csv(out_dir / "edges_all.csv", index=False)
    print(f"S2 нашёл {int(raw['found'].sum())}/{len(raw)} статей; "
          f"всего ссылок на arXiv: {len(edges_all)}; "
          f"уникальных цитируемых статей: {edges_all['dst'].nunique()}")

    meta = papers.merge(raw[["id", "citation_count"]], on="id", how="left")
    meta["categories"] = meta["categories"].apply(lambda x: " ".join(x))
    meta["authors"] = meta["authors"].apply(lambda x: "; ".join(x))
    meta.to_csv(out_dir / "papers_meta.csv", index=False)
    print(f"Узлов: {len(meta)}, рёбер внутри датасета: {len(edges_df)}")


# ----------------------------------------------------------------------------
# Этап 1б: «снежный ком» — добавляем самые цитируемые статьи из ссылок датасета
# ----------------------------------------------------------------------------
def cmd_snowball(args):
    out = Path(args.papers)
    # dtype=str обязателен: иначе pandas превратит id вроде 1506.02140 в число
    edges = pd.read_csv(Path(args.out_dir) / "edges_all.csv", dtype=str)
    seen = load_ids(out)

    counts = edges["dst"].value_counts()
    counts = counts[counts >= args.min_cites]
    new_ids = [i for i in counts.index[: args.top_n] if i not in seen]
    print(f"Кандидатов: {len(counts)}, будет добавлено: {len(new_ids)}")

    client = arxiv.Client(page_size=100, delay_seconds=3.0, num_retries=5)
    added = 0
    with open(out, "a", encoding="utf-8") as f:
        for k in tqdm(range(0, len(new_ids), 100), desc="snowball"):
            chunk = new_ids[k:k + 100]
            search = arxiv.Search(id_list=chunk, max_results=len(chunk))
            try:
                for r in client.results(search):
                    pid = clean_id(r.entry_id)
                    if pid in seen:
                        continue
                    seen.add(pid)
                    rec = {
                        "id": pid,
                        "title": " ".join(r.title.split()),
                        "abstract": " ".join(r.summary.split()),
                        "published": r.published.isoformat(),
                        "updated": r.updated.isoformat(),
                        "primary_category": r.primary_category,
                        "categories": r.categories,
                        "authors": [x.name for x in r.authors],
                        "doi": r.doi,
                        "journal_ref": r.journal_ref,
                        "source": "snowball",  # чтобы отфильтровать при анализе трендов
                    }
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    added += 1
                f.flush()
            except Exception as e:
                print(f"[warn] chunk {k}: {e}")
    print(f"Добавлено статей: {added}. Теперь снова запустите: citations")


# ----------------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("metadata", help="скачать метаданные с arXiv")
    m.add_argument("--categories", nargs="+", default=["cs.LG", "cs.CV", "cs.CL"])
    m.add_argument("--start-year", type=int, default=2018)
    m.add_argument("--end-year", type=int, default=2023)
    m.add_argument("--per-month", type=int, default=300,
                   help="максимум статей на категорию в месяц")
    m.add_argument("--out", default="data/papers.jsonl")
    m.set_defaults(func=cmd_metadata)

    c = sub.add_parser("citations", help="скачать цитирования из Semantic Scholar")
    c.add_argument("--papers", default="data/papers.jsonl")
    c.add_argument("--out-dir", default="data")
    c.add_argument("--api-key", default=None)
    c.add_argument("--batch", type=int, default=100)
    c.set_defaults(func=cmd_citations)

    s = sub.add_parser("snowball", help="добавить самые цитируемые статьи из ссылок")
    s.add_argument("--papers", default="data/papers.jsonl")
    s.add_argument("--out-dir", default="data")
    s.add_argument("--top-n", type=int, default=3000)
    s.add_argument("--min-cites", type=int, default=2,
                   help="минимум цитирований внутри выборки")
    s.set_defaults(func=cmd_snowball)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()