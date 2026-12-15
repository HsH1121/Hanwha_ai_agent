# step04/rank_dist.py — 정답 조항이 몇 위에서 찾아졌는지 분포 (k=8)
import asyncio
from collections import Counter

from app.rag.chain import build_retriever
from evals.retrieval import retrieval_items, run
from evals.run_eval import load_dataset

K = 8

rows = asyncio.run(run(retrieval_items(load_dataset()), build_retriever(k=K)))
counts = Counter(r["rank"] for r in rows)  # 못 찾은 문항은 rank가 None

dist = " · ".join(f"{rank}위 {counts[rank]}개" for rank in range(1, K + 1))
print(f"{dist} · 못 찾음 {counts[None]}개")
