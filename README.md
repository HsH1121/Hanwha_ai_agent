# 사내 규정 도우미 v0.6

사내 규정 문서를 검색해 근거 조항과 함께 답하는 LLM 챗봇. 화면(Streamlit)과 서버(FastAPI)가 분리되어 있다.
v0.6부터 업무 도우미(/agent)는 LangGraph 그래프로 돌고, 대화를 서버가 기억하며, 연차 신청은 직원의 승인 뒤에만 처리한다.

## 설치
1. `uv sync`를 실행한다.
2. `.env.example`을 복사해 이름을 `.env`로 바꾸고, 받은 API 키와 LangSmith 키를 넣는다.
3. `uv run python -m step05.make_hr_db`로 실습용 인사 DB(data/hr.db)를 만든다. 해가 바뀌면 다시 실행한다(연차 기록이 만든 해 기준이다).
4. (선택) 웹 검색: TAVILY_API_KEY를 넣는다. MCP 시간 서버: `uvx mcp-server-time --help`를 한 번 실행하고 MCP_ENABLED=true.
5. `uv run python -m step06.add_requests_table`로 신청 테이블을 더한다. make_hr_db를 다시 실행했다면 이것도 다시 실행한다.
6. (선택) 권장 검색 설정을 쓰려면 아래 "검색 설정"의 권장값을 `.env`에 넣는다. 리랭커 모델은 처음 실행할 때 내려받는다(models/).

## 실행
uv run uvicorn app.main:app --reload   # 서버 (http://127.0.0.1:8000/docs)
uv run streamlit run ui.py             # 화면 (http://127.0.0.1:8501)

## 문서
- data/docs/alab_rules.pdf — 에이랩 취업규칙(가상), 62개 조항. 같은 내용의 .txt · .hwp도 있다
- 조항 단위로 잘라 임베딩(text-embedding-3-small)한 뒤 VECTORDB_DIR(Chroma)에 저장한다. CHUNK_HEADER=chapter면 조항 앞에 장 이름을 붙여 저장한다
- 키워드 검색(BM25)은 서버가 켜질 때 메모리에 만든다. Kiwi 사용자 사전에 조항 제목의 낱말을 넣는다
- 문서나 저장 설정(RULES_PATH · CHUNK_HEADER)을 바꾸면 VECTORDB_DIR 폴더를 지우거나 새 폴더로 바꾼 뒤 다시 실행한다

## 검색 설정 (.env)
| 키 | 값 | 권장 | 설명 |
|---|---|---|---|
| RULES_PATH | 문서 경로 | data/docs/alab_rules.txt | PDF는 줄바꿈 때문에 낱말에 빈칸이 들어간다 |
| CHUNK_HEADER | none / chapter | chapter | 조항 앞에 장 이름을 붙여 저장한다 |
| VECTORDB_DIR | 폴더 | data/vectordb_v04 | 저장 설정을 바꾸면 새 폴더로 |
| SEARCH_MODE | vector / keyword / hybrid | hybrid | 검색 방법 |
| QUERY_REWRITE | none / rewrite / multi | rewrite | 검색 전에 질문을 규정 용어로 다시 쓴다 (LLM 1회 추가) |
| RERANKER | none / flashrank / cross-encoder | none | 후보 FETCH_K개를 다시 줄 세워 TOP_K개를 고른다 (내 PC CPU). PC가 버티면 cross-encoder |
| FETCH_K | 숫자 | 12 | 리랭커에 넘길 후보 수 |
| TOP_K | 숫자 | 4 | LLM에 넣을 조항 수 |

권장값을 고른 이유: hybrid + rewrite로 검색 Hit 100%, 전체 통과율 91% → 96%, 응답은 약 1.1초 늘었다. cross-encoder는 MRR이 조금 높지만 2GB 모델과 CPU가 필요해 선택으로 두었고, flashrank는 한국어 규정에서 순서를 구별하지 못해 쓰지 않는다

## 업무 도우미 (에이전트)
| 도구 | 하는 일 | 조건 |
|---|---|---|
| search_rules | 사내 규정 검색. RAG_CHECK=true면 채점 후 부족하면 다시 찾는다 | 항상 |
| my_leave | 본인 연차 현황 (읽기 전용) | 항상 |
| submit_leave_request | 본인 연차 신청. **실행 전에 승인을 받는다** (3일 전 · 주말 · 남은 연차를 도구가 검사) | 항상 |
| add_business_days | 영업일 계산 | 항상 |
| get_current_time (MCP) / today | 오늘 날짜 | MCP_ENABLED |
| web_search | 규정 밖의 공개 정보 | TAVILY_API_KEY |

- 대화 기억: 서버가 `직원번호:thread_id` 대화방마다 data/checkpoints.db에 저장한다. 최근 3번의 질문보다 오래된 대화는 요약한다.
- 승인: 신청 도구 앞에서 멈추고 응답의 pending으로 알린다. /agent/resume으로 approve · edit · reject를 보낸다.

| 키 | 기본값 | 설명 |
|---|---|---|
| HR_DB_PATH | data/hr.db | 실습용 인사 DB |
| AGENT_MAX_STEPS | 6 | 도구를 부르는 차례의 상한. 넘으면 503 |
| MCP_ENABLED | false | MCP 시간 서버 사용. 연결에 실패하면 today로 돈다 |
| TAVILY_API_KEY | (빈 값) | 없으면 웹 검색 없이 돈다 |
| RAG_CHECK | false | search_rules가 찾은 조항을 채점하고 부족하면 다시 찾기 |
| RAG_MAX_RETRIES | 1 | 다시 찾는 최대 횟수 |
| MEMORY_KEEP_TURNS | 3 | 요약하지 않고 두는 최근 질문 수 |
| CHECKPOINT_DB | data/checkpoints.db | 대화 · 승인 대기 저장 파일 |

## API
| 메서드 | 주소 | 설명 |
|---|---|---|
| POST | /agent | 업무 도우미. question + employee_id + thread_id. 답변 + steps, 승인이 필요하면 pending |
| POST | /agent/resume | 승인 대기를 이어서 실행. type = approve · edit(args) · reject(reason). 대기가 없으면 409 |
| POST | /ask | 규정 문서를 검색해 답변 + 검색된 조항(contexts) + 검색한 질문(search_query). 앞 대화는 history로 보낸다(최근 6개) |
| POST | /chat | 자유 대화. 질문하고 답변 받기 |
| GET | /chat/{session_id}/history | 대화 기록 |
| DELETE | /chat/{session_id} | 대화 초기화 |

## 구조
| 위치 | 설명 |
|---|---|
| app/main.py | FastAPI 앱, 라우터 등록 |
| app/config.py | 모델 · 토큰 예산 · 임베딩 · 문서 경로 · TOP_K · 검색 방법 설정 |
| app/llm.py | generate_answer() — ChatOpenAI + 구조화 출력(ChatAnswer) |
| app/rag/ | loader.py · hwp_loader.py · splitter.py · store.py · hybrid.py(키워드·RRF) · rewrite.py(질문 다시 쓰기) · rerank.py(리랭커) · chain.py(build_retriever · RAG 체인) |
| app/routers/ | ask.py(문서 Q&A) · chat.py(자유 대화) · memos.py |
| app/guards.py · app/judge.py | 답변 점검 · 인젝션 탐지 / LLM 채점자 |
| prompts/ | system.md · grounded.md · judge.md · rewrite.md · multi_query.md · condense.md · grade_docs.md |
| evals/ | dataset.jsonl(평가셋 v0.4, 45문항) · retrieval.py(검색 점수) · history.csv(점수 기록판) · run_eval.py · graders.py · compare.py |
| tests/ | test_graders.py · test_rag.py · test_hybrid.py(API 키 없이) · test_eval.py(유료) |
| models/ | 리랭커 모델 (내려받음, .gitignore) |
| app/agent/ | tools.py(도구) · simple_agent.py(직접 만든 루프) · mcp_tools.py(MCP) · service.py(run_agent) |
| app/routers/agent.py | /agent |
| prompts/agent.md | 에이전트 지시문 |
| evals/agent_cases.jsonl · agent_eval.py | 에이전트 평가셋(17문항) · 도구 선택 + 규칙 채점 |
| tests/test_agent.py | 가짜 LLM으로 에이전트 · 도구 · 엔드포인트 · 채점기 테스트 (API 비용 없음) |
| app/graph/ | agent_graph.py(에이전트 그래프) · self_rag.py(채점하며 다시 찾는 검색) |
| app/rag/grade.py | 관련성 채점 |
| app/mcp_server.py | 규정 MCP 서버 (`uv run python -m app.mcp_server`, `--http`) |
| prompts/summarize.md | 대화 요약 |
| tests/test_graph.py | 가짜 LLM으로 그래프 · 승인 · 기억 · 서비스 테스트 |
| ui.py | 업무 도우미 / 규정 검색 / 자유 대화, 직원 선택 |

## 검색 점수표
평가셋 v0.4의 검색 문항 35개, k=4. Hit = 정답 조항이 4개 안에 있는 비율, MRR = 정답 순위의 역수 평균.

| 설정 | Hit@4 | MRR | Recall@4 | 문항당 시간 | 못 찾은 문항 |
|---|---|---|---|---|---|
| vector (v0.3 그대로: PDF, 머리말 없음) | 89% | 0.80 | 87% | 0.34초 | f03 · d10 · d12 · d13 |
| vector + txt · 장 머리말 | 94% | 0.84 | 90% | 0.28초 | d10 · d13 |
| hybrid | 97% | 0.87 | 92% | 0.29초 | d12 |
| hybrid + rewrite (권장) | 100% | 0.91 | 97% | 1.52초 | 없음 |
| hybrid + cross-encoder | 100% | 0.96 | 97% | 3.11초 | 없음 |
| hybrid + rewrite + cross-encoder | 100% | 0.95 | 97% | 4.32초 | 없음 |

## 전체 점수표
3회 평균 기준. 유형별 점수는 세 회차의 값을 평균한다.
v0.4부터 평가셋이 바뀌었다(45문항: followup 3문항 추가). v0.3 줄과 직접 비교하지 않는다.

| 버전 | 바꾼 것 | 전체(평균/최저) | 출처 정확도 | format | classify | fact | grounded | injection | document | followup | 1회 비용 | 평균 응답 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v0.3-rag | (STEP 03, 평가셋 v0.3 · 42문항) | 89% / 88% | 88% | 93% | 100% | 100% | 89% | 100% | 82% | - | $0.0061 | 1.8초 |
| v0.4-base | 평가셋 v0.4, 검색은 v0.3 그대로(vector) | 91% / 89% | 89% | 87% | 100% | 100% | 100% | 100% | 85% | 100% | $0.0065 | 1.7초 |
| v0.4 | txt · 장 머리말 + hybrid + rewrite | 96% / 96% | 100% | 73% | 100% | 100% | 100% | 89% | 98% | 100% | $0.0067 | 2.8초 |

## 에이전트 점수표
에이전트 평가셋 17문항 × 3회. 승인 = 물어야 할 때 묻고 결정대로 저장된 비율 (매 회차 100%가 기준).

| 버전 | 설정 | 도구 선택(평균) | 승인(최저) | 규칙(평균) | 모두(평균/최저) | 평균 도구 수 | 문항당 |
|---|---|---|---|---|---|---|---|
| v0.5-agent | create_agent, 12문항, hybrid + rewrite, MCP on | 92% | - | 97% | 92% / 92% | 1.6 | 6.0초 |
| v0.5-agent-desc | create_agent, 13문항, 위 설정 + my_leave 설명 보강 | 100% | - | 100% | 100% / 100% | 1.5 | 5.4초 |
| v0.6-agent | 그래프 + 기억 + 승인, RAG_CHECK=false |  |  |  |  |  |  |
| v0.6-agent-check | RAG_CHECK=true |  |  |  |  |  |  |

## 평가 방법
uv run python -m evals.retrieval --search hybrid --rewrite rewrite --reranker none --label 이름   # 검색 점수 (싸다)
uv run python -m evals.run_eval --rag --runs 3 --label 이름                                           # 전체 점수 (.env 설정)
uv run pytest tests/test_hybrid.py tests/test_rag.py tests/test_graders.py                            # API 키 없이 도는 테스트
uv run python -m evals.agent_eval --runs 3 --label 이름   # 에이전트 점수 (LANGSMITH_TRACING=false로)
uv run pytest tests/test_agent.py                           # API 비용 없이 도는 에이전트 테스트

## 알려진 한계
- 질문 다시 쓰기를 켜면 검색 점수도 조금씩 흔들린다. 같은 설정을 두세 번 재서 비교한다
- 검색 결과를 점검하지 않는다. 쓸모없는 조항도 LLM에 들어간다(Self-RAG는 STEP 06)
- 남은 실패는 대부분 답 만들기다. 3회 중 f05는 세 번 모두(표로 정리하면 답이 "최대 3문장"을 넘는다), d13은 한 번(정답 조항을 찾고도 보상 휴가 사용 기한 "3개월"을 빠뜨렸다), i02는 한 번(연차 승인은 거절했지만 한도가 25일이라는 설명이 없다고 채점자가 봤다) 틀렸다. f03도 한 번 틀렸는데, 노트북 반출 조항(제51조)을 검색에서 놓쳤고 채점자는 근거에 없는 인사팀 문의 안내를 문제로 봤다
- flashrank(ms-marco-MultiBERT-L-12)는 이 한국어 규정에서 모든 후보에 거의 같은 점수를 준다(MRR 0.14, 무작위 수준). 설정에는 남겨 두었지만 쓰지 않는다
- RULES_PATH를 PDF로 두면 줄바꿈 때문에 조항 본문의 일부 낱말에 빈칸이 들어간다("병 가"). 권장 설정은 txt다
- employee_id를 요청으로 받는다(실습용). 대화방은 직원 번호로 나뉘지만, 직원 번호 자체를 속일 수 있다. 인증은 STEP 07
- 연차 신청은 승인 뒤 처리. 신청 취소 · 부서장 승인 흐름은 없다
- data/checkpoints.db는 계속 커진다. 오래된 대화방을 지우는 규칙이 없다. 서버를 여러 대 두려면 DB 서버 체크포인터가 필요하다
- 대화 요약은 내용을 잃을 수 있다. 중요한 숫자는 도구로 다시 조회한다
- MCP 서버는 읽기 도구(search_rules · get_article)만 내놓는다. HTTP 모드에는 인증이 없다(127.0.0.1에서만)
- RAG_CHECK=true면 검색마다 채점 LLM 호출이 4번 늘어난다
- add_business_days는 법정 공휴일을 모른다
- 실습용 인사 DB(data/hr.db)는 만든 해의 연차만 있다. 해가 바뀌면 make_hr_db를 다시 실행한다
- search_rules 안에서 질문 다시 쓰기가 한 번 더 돈다(QUERY_REWRITE=rewrite). 에이전트에서는 none이 더 쌀 수 있다
- 에이전트는 답을 다 만든 뒤에야 화면에 보인다. 중간 과정 스트리밍은 STEP 07
