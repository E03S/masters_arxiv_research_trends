import pandas as pd
raw = pd.read_json("data/s2_raw.jsonl", lines=True)
print("найдено в S2:", raw["found"].sum(), "из", len(raw))
print("со списком ссылок:", (raw["refs"].str.len() > 0).sum())
print("всего ссылок на arXiv:", raw["refs"].str.len().sum())
print(raw.head())