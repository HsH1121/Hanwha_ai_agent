# step03/rag_by_hand.py — 6장: 프레임워크 체인 없이 RAG 직접 만들기
#   uv run python -m step03.rag_by_hand              질문 하나를 받아 검색 → 답변
#   uv run python -m step03.rag_by_hand --confusing  5절의 헷갈리는 질문으로 검색만 해 보기 (LLM 호출 없음)
import asyncio
import sys
import unicodedata

from app.config import SYSTEM_PROMPT, TOP_K
from app.llm import generate_answer
from app.prompts import load_prompt
from app.rag.store import get_vectorstore

store = get_vectorstore()  # 없으면 만들고, 있으면 연다 (app/rag/store.py)

# 5절의 헷갈리는 질문 — (질문, 정답 조항). step03/rag_fail_cases.py와 같은 목록
CONFUSING = [
    ("출장비 정산은 언제까지?", "제42조"),
    ("출장 보고서는 언제까지?", "제43조"),
    ("비밀번호는 며칠마다 바꿔?", "제52조"),
    ("노트북 보안 점검은 얼마나 자주 해?", "제57조"),
    ("할머니 돌아가시면 휴가 며칠?", "제27조"),
    ("할머니 돌아가시면 경조금 얼마?", "제65조"),
    ("제53조가 뭐야?", "제53조"),
]


async def ask(question: str, k: int = TOP_K):
    # ① 검색 — 질문과 가까운 조항 k개
    docs = store.similarity_search(question, k=k)
    # ② 조립 — 찾은 조항을 STEP 02의 grounded.md에 넣는다
    regulations = "\n\n".join(d.page_content for d in docs)
    system = load_prompt("grounded", system=SYSTEM_PROMPT, regulations=regulations)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
    # ③ 답변 — STEP 02와 같은 generate_answer
    answer, usage = await generate_answer(messages)
    return docs, answer, usage


def chapter_of(article: str) -> str:
    """조항 번호로 그 조항이 속한 장을 찾는다. 벡터 DB의 id가 조항 번호다 (app/rag/store.py)."""
    found = store.get(ids=[article])["metadatas"]
    return found[0]["chapter"] if found else "(없는 조항)"


def pad(text: str, width: int) -> str:
    """터미널에서 한글은 두 칸을 차지한다 → 화면 폭 기준으로 공백을 채운다 (f"{x:<14}"는 글자 수 기준)."""
    shown = sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)
    return text + " " * max(width - shown, 0)


def print_docs(docs, gold: str | None = None) -> None:
    """검색된 조항을 한 줄에 하나씩: 순위, 조항 번호, 제목, 장.
    gold(정답 조항)를 주면 각 조항이 정답인지, 정답과 같은 장/다른 장인지 표시한다."""
    gold_chapter = chapter_of(gold) if gold else None
    for rank, d in enumerate(docs, 1):
        m = d.metadata
        line = f"  {rank}. {pad(m['article'], 7)} {pad(m['title'], 20)} | {pad(m['chapter'], 22)}"
        if gold:
            if m["article"] == gold:
                mark = "← 정답"
            elif m["chapter"] == gold_chapter:
                mark = "같은 장"
            else:
                mark = "다른 장 !"
            line += f" {mark}"
        print(line.rstrip())


def check_confusing(k: int = TOP_K) -> None:
    """헷갈리는 질문마다 검색만 하고, 엉뚱한 조항이 정답과 같은 장에서 왔는지 다른 장에서 왔는지 센다."""
    same = other = 0
    for question, gold in CONFUSING:
        docs = store.similarity_search(question, k=k)
        found = [d.metadata["article"] for d in docs]
        gold_chapter = chapter_of(gold)
        print(f"\n[{'O' if gold in found else 'X'}] {question}  (정답 {gold} · {gold_chapter})")
        print_docs(docs, gold)
        for d in docs:
            if d.metadata["article"] != gold:
                if d.metadata["chapter"] == gold_chapter:
                    same += 1
                else:
                    other += 1
    print(f"\n검색 {k}개씩 · 엉뚱한 조항 {same + other}개 중 정답과 같은 장 {same}개, 다른 장 {other}개")


if "--confusing" in sys.argv:
    check_confusing()
else:
    question = input("질문: ") or "출장비 정산은 언제까지 해야 해?"
    print("사용한 질문:", question)
    docs, answer, usage = asyncio.run(ask(question))
    print("검색된 조항:")
    print_docs(docs)
    print("답변:", answer.answer)
    print("근거:", answer.sources, "/ 토큰:", usage)
