# 사내 규정 도우미

사내 규정을 찾아 근거 조항과 함께 답하고, 본인의 연차 조회와 신청까지 돕는 LLM 챗봇이다. FastAPI 서버와 Streamlit 화면으로 이루어져 있다.

파이썬 기초에서 시작해 RAG, 에이전트, LangGraph를 배우며 단계별로 키운 학습 프로젝트다. 규정(에이랩 주식회사 취업규칙)과 직원 기록은 모두 실습용으로 만든 가상의 자료다.

## 주요 기능

화면 왼쪽에서 모드를 고른다.

| 모드 | 하는 일 | 앞 대화 |
|---|---|---|
| 업무 도우미 (`/agent`) | 규정 검색, 연차 조회, 연차 신청과 취소, 영업일 계산 중 필요한 도구를 골라 처리한다 | 서버가 기억한다 |
| 규정 검색 (`/ask`) | 규정을 검색해 답하고, 찾은 조항의 원문을 함께 보여 준다 | 화면이 최근 질문 3개와 답을 함께 보낸다 |
| 자유 대화 (`/chat`) | 검색 없이 LLM만으로 답한다. 규정 원문을 보지 않으므로 규정 내용은 답하지 못한다 | 서버가 파일로 저장한다 |

- 답변에 근거로 쓴 조항 번호가 붙는다. 규정에 없는 내용은 찾지 못했다고 답한다.
- 연차 신청과 취소는 실행 직전에 멈춘다. 직원이 승인, 고쳐서 승인, 거절 중 하나를 골라야 이어진다.
- 업무 도우미의 대화와 승인 대기 상태는 파일에 저장되어 서버를 다시 켜도 남는다.
- 규정 검색은 MCP 서버로도 제공하므로 다른 에이전트에서 쓸 수 있다.

## 시작하기

[uv](https://docs.astral.sh/uv/)와 OpenAI API 키가 필요하다. Python 3.13은 uv가 준비한다.

**1. 패키지를 설치하고 설정 파일을 만든다.** 리랭커용 PyTorch가 포함되어 내려받는 양이 많다.

```bash
uv sync
cp .env.example .env
```

**2. `.env`의 `OPENAI_API_KEY`에 키를 넣고, 맨 아래에 권장 검색 설정을 붙여 넣는다.** 같은 키가 두 번 있으면 아래쪽 값이 쓰인다.

```dotenv
RULES_PATH=data/docs/alab_rules.txt
VECTORDB_DIR=data/vectordb_v04
CHUNK_HEADER=chapter
SEARCH_MODE=hybrid
QUERY_REWRITE=rewrite
```

붙여 넣지 않아도 기본 설정(PDF, 벡터 검색)으로 동작한다. 두 설정의 차이는 [검색 점수](#검색-점수)에 있다.

> `MAX_OUTPUT_TOKENS`와 `HISTORY_TOKEN_BUDGET`은 빈 칸으로 두지 않는다. 비어 있으면 서버가 켜지지 않는다.

**3. 실습용 인사 DB를 만든다.** 가상의 직원 3명(E001~E003)과 연차 기록이 들어간다.

```bash
uv run python -m step05.make_hr_db
uv run python -m step06.add_requests_table
```

**4. 서버와 화면을 서로 다른 터미널에서 실행한다.**

```bash
uv run uvicorn app.main:app --reload   # 서버, API 문서는 http://127.0.0.1:8000/docs
uv run streamlit run ui.py             # 화면, http://127.0.0.1:8501
```

화면에서 이렇게 물어본다. 첫 규정 질문은 벡터 DB를 만드느라 조금 더 걸린다.

- 할머니가 돌아가시면 휴가 며칠 받아?
- 내 연차 며칠 남았어?
- 다음 주 금요일에 연차 하루 신청해 줘. 사유는 가족 행사야.

## 동작 방식

```mermaid
flowchart LR
    UI["Streamlit 화면<br/>ui.py"] --> API["FastAPI 서버<br/>app/main.py"]
    API -->|"/agent"| AGENT["업무 도우미<br/>app/graph/agent_graph.py"]
    API -->|"/ask"| RAG["규정 검색<br/>app/rag/chain.py"]
    API -->|"/chat"| LLM["LLM 호출<br/>app/llm.py"]
    AGENT --> TOOLS["도구<br/>app/agent/tools.py"]
    AGENT --> CP[("대화, 승인 대기<br/>data/checkpoints.db")]
    TOOLS --> RAG
    TOOLS --> HR[("인사 DB<br/>data/hr.db")]
    RAG --> DOCS[("규정 62개 조항<br/>Chroma, BM25")]
    CLIENT["다른 에이전트"] -->|MCP| MCP["MCP 서버<br/>app/mcp_server.py"]
    MCP --> TOOLS
```

### 규정 검색

권장 설정에서는 이 순서로 답을 만든다.

1. 규정 문서를 조항 하나씩 잘라 벡터 DB에 저장해 둔다. 조항 앞에는 장 이름을 붙인다.
2. 질문이 오면 일상어를 규정 용어로 바꾼 문장을 하나 더 만든다. 예: 야근 → 연장 근무
3. 두 문장으로 각각 벡터 검색과 키워드 검색(BM25)을 하고, 순위를 합쳐 조항 4개를 고른다.
4. 고른 조항만 근거로 답을 만든다.

`/ask`는 검색에 앞서 "그럼 반차는?"처럼 앞 대화에 기댄 질문을 혼자 읽어도 뜻이 통하는 질문으로 바꾼다.

### 업무 도우미

LLM이 도구를 고르고 결과를 보는 일을 답할 수 있을 때까지 반복한다.

```mermaid
flowchart LR
    Q(["질문"]) --> M["model<br/>다음 할 일 고르기"]
    Q -->|"대화가 길면"| S["summarize<br/>앞 대화 요약"]
    S --> M
    M -->|"조회, 계산"| T["tools<br/>도구 실행"]
    T --> M
    M -->|"신청, 취소"| A["approve<br/>멈추고 승인 받기"]
    A --> M
    M -->|"답할 수 있으면"| E(["answer<br/>답변"])
```

| 도구 | 하는 일 |
|---|---|
| `search_rules` | 규정에서 관련 조항을 찾는다 |
| `my_leave` | 본인의 올해 연차 현황을 조회한다 |
| `submit_leave_request` | 본인의 연차를 신청한다. **승인 필요** |
| `cancel_leave_request` | 본인이 낸 신청을 취소한다. **승인 필요** |
| `add_business_days` | "5영업일 이내" 같은 기한을 날짜로 계산한다 |
| `today` | 오늘 날짜를 알려 준다. MCP 시간 서버를 켜면 그쪽 도구로 바뀐다 |
| `web_search` | 규정에 없는 공개 정보를 찾는다. `TAVILY_API_KEY`가 있을 때만 붙는다 |

직원 번호는 LLM이 아니라 서버가 도구에 넣으므로, LLM이 다른 직원의 기록을 조회할 수 없다. 신청 도구는 3일 전 신청, 주말 제외, 남은 연차, 0.5일 단위 규칙을 직접 검사한다.

## 설정

모두 `.env`에서 바꾼다. 전체 목록과 기본값은 `app/config.py`에 있다.

### 검색

| 키 | 기본값 | 권장값 | 설명 |
|---|---|---|---|
| `RULES_PATH` | `data/docs/alab_rules.pdf` | `data/docs/alab_rules.txt` | 규정 문서. txt, pdf, docx, hwp를 읽는다(hwpx는 안 된다). PDF는 줄이 바뀌는 자리에서 낱말이 갈라진다 |
| `VECTORDB_DIR` | `data/vectordb` | `data/vectordb_v04` | 벡터 DB 폴더 |
| `CHUNK_HEADER` | `none` | `chapter` | `chapter`면 조항 앞에 장 이름을 붙여 저장한다 |
| `SEARCH_MODE` | `vector` | `hybrid` | `vector`, `keyword`, `hybrid` |
| `QUERY_REWRITE` | `none` | `rewrite` | `rewrite`는 규정 용어로 다시 쓰고, `multi`는 여러 질문으로 나눈다. LLM 호출이 한 번 늘어난다 |
| `RERANKER` | `none` | `none` | 후보를 다시 줄 세우는 모델. `cross-encoder`는 정확하지만 느리다. `flashrank`는 [쓰지 않는다](#알려진-한계) |
| `FETCH_K` | `12` | `12` | 리랭커에 넘길 후보 수 |
| `TOP_K` | `4` | `4` | 답변에 넣을 조항 수 |

`RULES_PATH`나 `CHUNK_HEADER`를 바꿀 때는 `VECTORDB_DIR`도 새 폴더로 바꾼다. 폴더가 이미 있으면 예전에 저장한 내용을 그대로 쓴다. 새 폴더는 `.gitignore`에도 더한다.

### 업무 도우미

| 키 | 기본값 | 설명 |
|---|---|---|
| `AGENT_MAX_STEPS` | `6` | 도구를 부르는 차례의 상한. 넘으면 503을 돌려준다 |
| `MEMORY_KEEP_TURNS` | `3` | 요약하지 않고 그대로 두는 최근 질문 수 |
| `RAG_CHECK` | `false` | `true`면 찾은 조항을 LLM이 채점하고, 쓸 만한 것이 없으면 질문을 바꿔 다시 찾는다. 검색마다 LLM 호출이 조항 수만큼 늘어난다 |
| `RAG_MAX_RETRIES` | `1` | 다시 찾는 최대 횟수 |
| `HR_DB_PATH` | `data/hr.db` | 인사 DB 파일 |
| `CHECKPOINT_DB` | `data/checkpoints.db` | 대화와 승인 대기 상태를 저장하는 파일 |

### 선택 기능

| 키 | 설명 |
|---|---|
| `TAVILY_API_KEY` | 웹 검색 도구를 붙인다 |
| `MCP_ENABLED=true` | MCP 시간 서버(`uvx mcp-server-time`)를 띄워 현재 시각과 시간대 변환 도구를 쓴다. 연결하지 못하면 `today` 도구를 대신 쓴다 |
| `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` | LLM 호출 과정을 LangSmith에 기록한다. 질문과 답변 내용이 외부로 전송된다 |

## API

요청과 응답의 전체 모양은 서버를 켠 뒤 `/docs`에서 볼 수 있다.

| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | `/agent` | 업무 도우미에게 묻는다. 답과 함께 쓴 도구(`steps`)를 돌려주고, 승인이 필요하면 `pending`을 돌려준다 |
| POST | `/agent/resume` | 승인을 기다리는 작업에 `approve`, `edit`, `reject`로 답한다. 기다리는 작업이 없으면 409 |
| POST | `/ask` | 규정을 검색해 답한다. 찾은 조항(`contexts`)과 검색에 쓴 질문(`search_query`)도 돌려준다 |
| POST | `/chat` | 검색 없이 대화한다 |
| GET | `/chat/{session_id}/history` | `/chat`의 대화 기록 |
| DELETE | `/chat/{session_id}` | `/chat`의 대화 초기화 |
| GET, POST | `/memos` | 메모 목록과 등록. FastAPI 실습용이며 메모리에만 저장한다 |
| GET, PUT, DELETE | `/memos/{memo_id}` | 메모 조회, 수정, 삭제 |
| GET | `/health` | 서버 상태 확인 |

연차 신청은 요청 두 번으로 끝난다.

```jsonc
// 1. POST /agent
{
  "question": "2027-01-11부터 연차 1일 신청해 줘. 사유는 개인 사정이야.",
  "employee_id": "E001",
  "thread_id": "demo"
}

// 응답: 아직 신청하지 않고 승인을 기다린다 (일부 생략)
{
  "answer": null,
  "pending": {
    "tool": "submit_leave_request",
    "args": {"start": "2027-01-11", "days": 1, "reason": "개인 사정"}
  }
}

// 2. POST /agent/resume: 같은 employee_id와 thread_id로 결정을 보낸다
{"type": "approve", "employee_id": "E001", "thread_id": "demo"}
```

고쳐서 승인하려면 `{"type": "edit", "args": {"days": 0.5}}`, 거절하려면 `{"type": "reject", "reason": "날짜 변경"}`처럼 보낸다.

### MCP 서버

```bash
uv run python -m app.mcp_server          # stdio: MCP 클라이언트가 직접 띄운다
uv run python -m app.mcp_server --http   # HTTP: http://127.0.0.1:8001/mcp
```

- 도구: `search_rules`(규정 검색), `get_article`(조항 번호로 원문 보기)
- 리소스: `rules://articles`(조항 번호와 제목 목록)
- 프롬프트: `rule_question`(규정 질문 틀)

## 프로젝트 구조

```text
app/                  챗봇 본체
├─ main.py            FastAPI 앱, 라우터 등록
├─ config.py          .env 설정 읽기
├─ llm.py             LLM 호출, 정해진 모양(schemas.py)으로 답 받기
├─ guards.py          답변 점검, 프롬프트 인젝션 탐지
├─ judge.py           평가에 쓰는 LLM 채점자
├─ mcp_server.py      규정 검색 MCP 서버
├─ routers/           API 경로 (agent, ask, chat, memos)
├─ agent/             업무 도우미의 도구와 실행
├─ graph/             업무 도우미 그래프, 채점하며 다시 찾는 검색
└─ rag/               문서 읽기, 조항 나누기, 검색, 리랭커, 답변 체인
ui.py                 Streamlit 화면
prompts/              LLM 지시문
data/docs/            규정 문서 (txt, pdf, hwp)
evals/                평가셋, 채점 코드, 검색 점수 기록
tests/                pytest 테스트
step01/ ~ step06/     단계별 실습 코드
```

루트의 `main.py`, `class.py`, `method.py`는 연습용 파일이며 챗봇과 관계없다. 서버는 `app/main.py`에서 시작한다.

### 학습 단계

| 폴더 | 내용 |
|---|---|
| `step01` | 파이썬 기초, Pydantic, HTTP 요청, FastAPI, 비동기, 첫 LLM 호출 |
| `step02` | 토큰과 비용, 프롬프트 작성, 구조화 출력, 답변 점검, LLM 채점자 |
| `step03` | LangChain, 문서 읽기와 자르기, 임베딩, 벡터 DB, RAG 체인 |
| `step04` | 검색 평가, 하이브리드 검색, 질문 다시 쓰기, 리랭커, 검색 결과 채점 |
| `step05` | 도구 호출, 에이전트 루프, MCP 도구 연결, 에이전트 패턴 |
| `step06` | LangGraph 그래프, 대화 기억, 사람 승인, 멀티 에이전트, MCP 서버 |

실습 파일은 `uv run python -m step06.graph_basic`처럼 실행한다. `step02`부터는 대부분 LLM이나 임베딩을 호출해 비용이 든다. `step04`부터는 비용이 드는지를 대부분 첫 줄 주석에 적어 두었다. 커밋은 교재의 장마다 하나씩이다(`step6 chapter7`).

`step01`의 `chapter08.py`와 `llm_demo.py`는 이후 바뀐 `app/` 코드와 맞지 않아 끝까지 실행되지 않는다. `review3.py`는 빈칸을 채우는 문제 파일이다.

## 평가

세 가지를 따로 잰다. 모두 OpenAI API 비용이 든다.

```bash
uv run python -m evals.retrieval --label 이름               # 검색: 정답 조항을 찾았나 (35문항)
uv run python -m evals.run_eval --rag --runs 3 --label 이름  # 답변: 형식, 규칙, LLM 채점을 모두 통과했나 (45문항)
uv run python -m evals.agent_eval --runs 3 --label 이름      # 업무 도우미: 도구 선택, 승인, 답변 규칙 (17문항)
```

검색 방법은 `--search`, `--rewrite`, `--reranker`로 바꿔 가며 비교할 수 있다. 앞의 두 명령만 이 옵션을 받는다.

### 검색 점수

Hit@4는 정답 조항이 상위 4개 안에 든 비율이고, MRR은 정답 순위의 역수를 평균한 값이다(항상 1위면 1).

| 설정 | Hit@4 | MRR | 문항당 시간 |
|---|---|---|---|
| 벡터, PDF | 89% | 0.80 | 0.34초 |
| 벡터, txt와 장 이름 | 94% | 0.84 | 0.28초 |
| 하이브리드 | 97% | 0.87 | 0.29초 |
| **하이브리드 + 질문 다시 쓰기 (권장)** | **100%** | **0.91** | **1.52초** |
| 하이브리드 + cross-encoder | 100% | 0.96 | 3.11초 |
| 하이브리드 + 질문 다시 쓰기 + cross-encoder | 100% | 0.95 | 4.32초 |

cross-encoder는 정답을 조금 더 위에 올리지만 검색 시간이 두 배 넘게 걸려 권장 설정에서 뺐다.

### 답변 점수

3회 평균이다. 출처 정확도는 답변이 든 근거에 정답 조항이 들어간 비율이다.

| 설정 | 문항 | 통과율 | 출처 정확도 | 평균 응답 |
|---|---|---|---|---|
| 검색 없음 | 42 | 36% | 0% | 1.8초 |
| 벡터 검색 | 42 | 89% | 88% | 1.8초 |
| 벡터 검색 | 45 | 91% | 89% | 1.7초 |
| **권장 설정** | 45 | **96%** | **100%** | 2.8초 |

42문항과 45문항은 평가셋이 달라 서로 비교하지 않는다. 45문항에는 앞 대화에 기댄 질문 3개가 더 있다.

### 업무 도우미 점수

승인 단계가 들어간 지금 버전(17문항)은 아직 재지 않았다. 아래는 LangChain의 `create_agent`로 만든 이전 버전의 3회 평균이다.

| 버전 | 문항 | 도구 선택 | 답변 규칙 | 모두 통과 | 문항당 시간 |
|---|---|---|---|---|---|
| `create_agent` | 12 | 92% | 97% | 92% | 6.0초 |
| `my_leave`의 도구 설명 보강 | 13 | 100% | 100% | 100% | 5.4초 |

## 테스트

```bash
uv run pytest --ignore=tests/test_eval.py   # 39개, API를 호출하지 않는다
uv run pytest tests/test_eval.py            # 실제 LLM으로 평가셋을 돌린다 (비용 발생)
```

옵션 없이 `uv run pytest`를 실행하면 비용이 드는 평가까지 함께 돈다. 첫 번째 명령에도 `OPENAI_API_KEY`가 있어야 하지만, 호출하지 않으므로 아무 값이나 넣어도 된다.

## 알려진 한계

- **로그인이 없다.** 직원 번호를 요청으로 받으므로 다른 직원의 번호를 넣을 수 있다. MCP 서버의 HTTP 모드에도 인증이 없다. 내 PC(127.0.0.1)에서만 쓴다.
- **연차 신청은 기록으로만 남는다.** 부서장 승인 절차가 없다. `my_leave`의 남은 일수는 신청 중인 연차를 빼지 않은 값이다.
- **신청 취소의 승인 화면이 맞지 않는다.** 연차 신청에 맞춘 화면이라 시작일, 일수, 사유가 모두 `None`으로 보인다.
- **인사 DB는 만든 해를 기준으로 한다.** 해가 바뀌면 [시작하기](#시작하기) 3번의 두 명령을 다시 실행한다. 이때 저장된 신청 기록도 지워진다.
- **영업일 계산은 법정 공휴일을 모른다.** 주말과 창립기념일(3월 15일)만 뺀다.
- **flashrank 리랭커는 이 규정에 맞지 않는다.** 한국어 조항의 순서를 구별하지 못해 Hit@4가 97%에서 28%로 떨어졌다(32문항).
- **`data/checkpoints.db`는 계속 커진다.** 오래된 대화를 지우는 규칙이 없다.
