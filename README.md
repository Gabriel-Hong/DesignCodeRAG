# Design-Code-RAG

![Design-Code-RAG 대화형 세션](docs/images/design-code-rag_image.png)

한국 건축구조기준(KBC) 및 내진설계 지침 PDF에 특화된 **도메인 특화 RAG(Retrieval-Augmented Generation) 시스템**입니다.

PDF 문서를 인덱싱하면, 자연어로 질문하여 근거 기반 답변을 받을 수 있습니다.

```
질문> 밑면 전단력 산정 방법은?

╭──── 답변 ──────────────────────────────────────────────╮
│ 밑면 전단력은 다음 공식으로 산정합니다.                    │
│                                                        │
│ V = Cₛ × W                                             │
│                                                        │
│ 여기서,                                                │
│ - V: 밑면 전단력 (kN)                                   │
│ - Cₛ: 지진응답계수                                      │
│ - W: 유효 건물 중량 (kN)                                │
│                                                        │
│ 출처: seismic_test_5pages, p.3, 1.2 설계 하중            │
╰────────────────────────────────────────────────────────╯
```

## 주요 특징

- **구조 인식 청킹** — 표, 수식, "여기서" 변수 정의 블록을 하나의 청크로 보존
- **하이브리드 검색** — BM25 키워드 매칭 + kNN 의미 검색을 결합
- **Nori 한국어 형태소 분석** — 조사/어미 제거, 복합어 분해로 한국어 검색 품질 확보
- **스캔 PDF 자동 감지** — 텍스트 PDF는 PyMuPDF, 스캔 PDF는 GPT Vision OCR로 처리
- **대화형 모드** — 이전 대화 맥락을 유지하며 연속 질문 가능

## 필수 요구사항

- Python 3.11+
- Docker (Elasticsearch 실행용)
- OpenAI API 키

## 설치

### 1. Elasticsearch + Nori 플러그인

```bash
docker run -d --name design-code-es \
  -p 9200:9200 \
  -e "discovery.type=single-node" \
  -e "xpack.security.enabled=false" \
  -e "ES_JAVA_OPTS=-Xms2g -Xmx2g" \
  elasticsearch:8.17.0

# Nori 한국어 형태소 분석기 설치
docker exec design-code-es bin/elasticsearch-plugin install analysis-nori
docker restart design-code-es
```

또는 `docker-compose.yml` 사용:

```bash
docker compose up -d
docker exec design-code-es bin/elasticsearch-plugin install analysis-nori
docker restart design-code-es
```

ES 정상 동작 확인:

```bash
curl http://localhost:9200
# → "You Know, for Search" 응답이 나오면 정상
```

### 2. Python 패키지 설치

```bash
pip install -e .
```

### 3. 환경변수 설정

```bash
cp .env.example .env
```

`.env` 파일에 OpenAI API 키를 입력합니다:

```
OPENAI_API_KEY=sk-...
ES_URL=http://localhost:9200
```

## 사용법

### 문서 인덱싱

```bash
# PDF 파일 인덱싱
design-code-rag ingest data/documents/AIK_G.pdf

# 디렉토리 내 PDF 전체 인덱싱
design-code-rag ingest data/documents/

# 재인덱싱 (기존 데이터 덮어쓰기)
design-code-rag ingest data/documents/AIK_G.pdf --force
```

### 질의

```bash
# 단일 질문
design-code-rag ask "밑면 전단력 산정 방법은?"

# 대화형 모드
design-code-rag chat
```

### 문서 관리

```bash
# 인덱싱된 문서 목록
design-code-rag list

# 인덱스 통계
design-code-rag stats

# 문서 삭제
design-code-rag delete AIK_G
```

### 대화형 세션

`design-code-rag` (서브커맨드 없이) 또는 `design-code-rag chat`으로 대화형 세션을 시작합니다. 세션 안에서 슬래시 커맨드를 사용할 수 있습니다:

| 커맨드 | 기능 |
|--------|------|
| `/ingest <경로> [--force]` | 문서 인덱싱 |
| `/list` | 인덱싱된 문서 목록 |
| `/stats` | 인덱스 통계 |
| `/delete <문서명>` | 문서 삭제 |
| `/sources` | 이전 답변의 출처 다시 보기 |
| `/clear` | 대화 이력 초기화 |
| `/help` | 도움말 |
| `/quit` | 세션 종료 |

## 아키텍처

시스템은 **Ingest 파이프라인**과 **Query 파이프라인** 두 축으로 동작합니다.

### Ingest 파이프라인 (문서 → 벡터 DB)

```
PDF 파일
  │
  ├─ 텍스트 PDF → PyMuPDF4LLM → 마크다운 변환
  ├─ 스캔 PDF  → GPT Vision OCR → 마크다운 변환
  │
  ▼
구조 인식 청킹 (Chunker)
  ├─ 헤딩 기반 섹션 분리
  ├─ table/formula/text 블록 식별
  └─ 표·수식은 통째로 보존, 텍스트는 512토큰 단위 분할
  │
  ▼
OpenAI Embedding → 1536차원 벡터
  │
  ▼
Elasticsearch Bulk 인덱싱
```

### Query 파이프라인 (질문 → 답변)

```
사용자 질문
  │
  ▼
쿼리 임베딩 생성 (OpenAI Embedding)
  │
  ▼
하이브리드 검색 (Elasticsearch)
  ├─ BM25: 키워드 매칭 (boost 0.3)
  └─ kNN: 코사인 유사도 (boost 0.7)
  │
  ▼
상위 5개 청크 + 질문 → LLM (GPT-5 Mini)
  │
  ▼
근거 기반 답변 + 출처(문서명, 페이지, 절/항)
```

## 프로젝트 구조

```
design-code-rag/
├── config/
│   ├── settings.yaml        # 모델, 토큰, 검색 가중치 등 기술 설정
│   └── prompts.yaml         # 시스템/답변/OCR 프롬프트 템플릿
├── src/
│   ├── config.py            # 설정 로더 (YAML + .env → dataclass)
│   ├── ingest/
│   │   ├── pdf_parser.py    # 텍스트 PDF → 마크다운
│   │   ├── ocr.py           # 스캔 PDF → GPT Vision OCR
│   │   ├── chunker.py       # 구조 인식 청킹 (표·수식·섹션 보존)
│   │   ├── embedder.py      # OpenAI 임베딩 (배치/단건)
│   │   └── pipeline.py      # Ingest 오케스트레이터
│   ├── store/
│   │   ├── index_settings.py  # ES 인덱스 매핑 (Nori + dense_vector)
│   │   └── es_store.py        # ES CRUD + 하이브리드 검색
│   ├── query/
│   │   ├── retriever.py     # 쿼리 임베딩 → 하이브리드 검색
│   │   ├── generator.py     # 컨텍스트 포맷팅 → LLM 답변 생성
│   │   └── pipeline.py      # Query 오케스트레이터
│   └── cli/
│       ├── app.py           # Click CLI 커맨드
│       └── display.py       # Rich 콘솔 출력
├── tests/                   # pytest 테스트
├── data/documents/          # PDF 파일 저장 경로
├── pyproject.toml           # 의존성 및 빌드 설정
├── docker-compose.yml       # Elasticsearch Docker 설정
└── .env                     # API 키, ES 접속 정보
```

## 설정

`config/settings.yaml`에서 코드 수정 없이 주요 동작을 조정할 수 있습니다:

| 설정 | 기본값 | 설명 |
|------|--------|------|
| `llm.model` | `gpt-5-mini` | 답변 생성 LLM |
| `embedding.model` | `text-embedding-3-small` | 임베딩 모델 |
| `embedding.dimensions` | `1536` | 임베딩 벡터 차원 |
| `chunking.max_tokens` | `512` | 텍스트 청크 최대 토큰 수 |
| `chunking.overlap_tokens` | `64` | 청크 간 오버랩 토큰 수 |
| `search.top_k` | `5` | 검색 결과 반환 수 |
| `search.bm25_boost` | `0.3` | BM25 키워드 검색 가중치 |
| `search.knn_boost` | `0.7` | kNN 의미 검색 가중치 |
| `conversation.max_history` | `5` | 대화형 모드에서 유지할 최근 턴 수 |

## 기술 스택

| 항목 | 기술 |
|------|------|
| LLM | GPT-5 Mini (OpenAI) |
| Embedding | text-embedding-3-small (1536차원) |
| Vector Store | Elasticsearch 8.17 |
| 한국어 형태소 분석 | Nori (decompound_mode: mixed) |
| PDF 파싱 | PyMuPDF + PyMuPDF4LLM |
| OCR | GPT Vision |
| CLI | Click + Rich |
