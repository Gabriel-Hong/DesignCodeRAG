# Design-Code-RAG 프로젝트 전체 분석

## 1. 프로젝트 개요

한국 건축구조기준(KBC) 및 내진설계 지침 PDF 문서를 대상으로 한 **도메인 특화 RAG 시스템**입니다.

| 항목 | 기술 |
|------|------|
| LLM | GPT-5 Mini (OpenAI) |
| Embedding | text-embedding-3-small (1536차원) |
| Vector Store | Elasticsearch 8.17 (WSL Docker) |
| 한국어 형태소 분석 | Nori (decompound_mode: mixed) |
| 검색 방식 | 하이브리드 (BM25 boost + kNN boost) |
| PDF 파싱 | PyMuPDF + PyMuPDF4LLM |
| OCR | GPT Vision (스캔 PDF 대응) |
| CLI | Click + Rich |

---

## 2. 프로젝트 디렉토리 구조

```
design-code-rag/
├── config/
│   ├── settings.yaml          # 모든 기술적 설정 (모델, 토큰, 검색 가중치 등)
│   └── prompts.yaml           # 프롬프트 템플릿 (시스템/답변/OCR/출처 포맷)
├── src/
│   ├── config.py              # 설정 로더 (YAML + .env → dataclass)
│   ├── ingest/                # ── Ingestion 파이프라인 ──
│   │   ├── pdf_parser.py      # 텍스트 기반 PDF → 마크다운 변환
│   │   ├── ocr.py             # 스캔 PDF → GPT Vision OCR
│   │   ├── chunker.py         # 구조 인식 청킹 (표/수식/섹션 보존)
│   │   ├── embedder.py        # OpenAI 임베딩 생성 (배치)
│   │   └── pipeline.py        # 인제스트 오케스트레이터
│   ├── store/                 # ── 벡터 저장소 ──
│   │   ├── index_settings.py  # ES 인덱스 매핑 (Nori + dense_vector)
│   │   └── es_store.py        # ES CRUD + 하이브리드 검색
│   ├── query/                 # ── 질의 파이프라인 ──
│   │   ├── retriever.py       # 쿼리 임베딩 → 하이브리드 검색
│   │   ├── generator.py       # 검색 결과 + LLM → 답변 생성
│   │   └── pipeline.py        # 질의 오케스트레이터
│   └── cli/                   # ── 사용자 인터페이스 ──
│       ├── app.py             # Click CLI (ingest/ask/chat/list/delete/stats)
│       └── display.py         # Rich 콘솔 출력 + Win cp949 인코딩 처리
├── tests/                     # pytest 테스트
├── data/documents/            # PDF 파일 저장 경로
├── docs/                      # 문서 및 트러블슈팅 기록
├── pyproject.toml             # 의존성 + 빌드 설정
├── docker-compose.yml         # ES Docker 설정
└── .env                       # API 키, ES URL
```

---

## 3. 전체 데이터 플로우

시스템은 크게 **두 가지 파이프라인**으로 나뉩니다.

### A. Ingestion 파이프라인 (문서 → 벡터 DB)

```
[PDF 파일]
    │
    ▼
┌──────────────────────────────────────────┐
│ Step 1: PDF 파싱                          │
│ ┌─────────────────────┐                  │
│ │ is_scanned_pdf()    │ ← 5페이지 샘플링  │
│ │ (평균 글자수 < 50?) │   으로 스캔 판별   │
│ └────────┬────────────┘                  │
│      Yes │         No │                  │
│          ▼            ▼                  │
│  OCRProcessor    PDFParser               │
│  (GPT Vision)    (PyMuPDF4LLM)          │
│                                          │
│  결과: [{"page": 1, "text": "...md"}, ...]│
└──────────────────────────────────────────┘
    │
    ▼
┌──────────────────────────────────────────┐
│ Step 2: 구조 인식 청킹 (Chunker)          │
│                                          │
│ 1. 헤딩(##) 기반으로 섹션 분리             │
│ 2. 각 섹션 내에서 블록 타입 식별           │
│    - table: |...|...| 행 연속             │
│    - formula: 수식 + "여기서" 블록          │
│    - text: 일반 텍스트                    │
│ 3. table/formula → 단일 청크 보존          │
│    text → 토큰 기반 분할 (512토큰, 64겹침) │
│                                          │
│ 결과: [Chunk(text, doc_name, page,        │
│        section_title, chunk_type, ...), ...]│
└──────────────────────────────────────────┘
    │
    ▼
┌──────────────────────────────────────────┐
│ Step 3: 임베딩 (Embedder)                 │
│                                          │
│ OpenAI text-embedding-3-small            │
│ 1536차원, 배치 100건씩                    │
│                                          │
│ 결과: [[0.012, -0.034, ...], ...]        │
└──────────────────────────────────────────┘
    │
    ▼
┌──────────────────────────────────────────┐
│ Step 4: ES 인덱싱 (ESStore)               │
│                                          │
│ Bulk API로 일괄 저장                      │
│ 각 문서: text + embedding + 메타데이터      │
│ refresh="wait_for" 로 즉시 검색 가능       │
└──────────────────────────────────────────┘
```

### B. Query 파이프라인 (질문 → 답변)

```
[사용자 질문: "밑면 전단력 산정 방법은?"]
    │
    ▼
┌──────────────────────────────────────────┐
│ Step 1: 쿼리 임베딩 (Retriever)           │
│                                          │
│ embed_query("밑면 전단력 산정 방법은?")    │
│ → [0.023, -0.015, ...] (1536차원)        │
└──────────────────────────────────────────┘
    │
    ▼
┌──────────────────────────────────────────┐
│ Step 2: 하이브리드 검색 (ESStore)          │
│                                          │
│ BM25 (키워드 매칭):                       │
│   ├─ text 필드: "밑면 전단력" (boost 0.3) │
│   └─ section_title: 같은 쿼리 (boost 0.3)│
│                                          │
│ kNN (의미 검색):                          │
│   └─ embedding cosine similarity         │
│      (boost 0.7, k=5, candidates=25)    │
│                                          │
│ ES가 두 점수를 결합 → top_k=5 반환        │
└──────────────────────────────────────────┘
    │
    ▼
┌──────────────────────────────────────────┐
│ Step 3: 답변 생성 (Generator)             │
│                                          │
│ 시스템 프롬프트:                           │
│   "구조공학 전문 AI, 참고 자료만 기반..."   │
│                                          │
│ 유저 프롬프트:                             │
│   "## 참고 자료                            │
│    ### 참고 1 [doc_name, p.3, 1.2 설계하중]│
│    {chunk_text}                           │
│    ### 참고 2 [...]                        │
│    ...                                    │
│    ## 질문                                 │
│    밑면 전단력 산정 방법은?"               │
│                                          │
│ + 대화 이력 (chat 모드 시, 최근 5턴)       │
│                                          │
│ → GPT-5 Mini가 참고 자료 기반 답변 생성    │
└──────────────────────────────────────────┘
    │
    ▼
[답변 + 출처 표시 (Rich 콘솔)]
```

---

## 4. 각 모듈 상세 분석

### 4.1 `src/config.py` — 설정 관리

**역할**: YAML 파일 2개 + .env 파일 → 단일 `Settings` 객체로 병합

```
settings.yaml  ─┐
prompts.yaml   ─┼→ Settings dataclass
.env           ─┘
```

**핵심 설계 포인트**:
- **Dataclass 계층 구조**: `Settings` → `LLMConfig`, `EmbeddingConfig`, `ChunkingConfig` 등 7개 서브 dataclass. 타입 안전성 확보.
- **`_apply_dict()` 재귀 함수** (95~104행): YAML dict를 dataclass에 재귀적으로 매핑. `hasattr`로 존재하지 않는 키는 무시하므로, YAML에 오타가 있어도 에러 없이 넘어감 (장단점).
- **3단계 설정 우선순위**: dataclass 기본값 → YAML → .env 환경변수. `.env`가 최종 오버라이드.

**실무 고려사항**: 설정을 코드 밖(YAML)으로 분리한 것은 좋은 패턴입니다. 모델을 바꾸거나 검색 가중치를 조정할 때 코드 수정 없이 설정 파일만 변경하면 됩니다.

---

### 4.2 `src/ingest/pdf_parser.py` — 텍스트 PDF 파싱

**역할**: 텍스트가 이미 포함된 PDF에서 페이지별 마크다운 추출

**핵심 동작** (18~37행):
1. `fitz.open(path)` — PyMuPDF로 PDF 열기
2. 페이지를 하나씩 순회하며 `pymupdf4llm.to_markdown()` 호출
3. `table_strategy="lines_strict"` — 표를 마크다운 테이블로 정확하게 변환
4. 결과: `[{"page": 1, "text": "# 1. 총칙\n\n..."}, ...]`

**왜 PyMuPDF4LLM인가?**: 일반 `fitz.get_text()`는 순수 텍스트만 추출합니다. PyMuPDF4LLM은 **헤딩, 표, 수식, 볼드/이탤릭**을 인식해서 마크다운으로 변환합니다. LLM이 마크다운 구조를 이해하므로 RAG 품질에 직접적인 영향을 줍니다.

**실무 고려사항**: 건축기준 PDF는 복잡한 표, 수식, 다단 레이아웃이 많습니다. `lines_strict` 전략은 표 경계를 엄격하게 인식하지만, 셀 병합이 복잡한 경우 깨질 수 있습니다.

---

### 4.3 `src/ingest/ocr.py` — 스캔 PDF OCR

**역할**: 이미지 기반 PDF를 GPT Vision API로 텍스트 추출

**두 가지 핵심 기능**:

**1) `is_scanned_pdf()` (22~35행) — 스캔 PDF 자동 감지**:
- 최대 5페이지를 샘플링하여 `get_text()`로 텍스트 추출
- 페이지당 평균 글자수 < 50이면 "스캔 PDF"로 판정
- 이 임계값(`scanned_threshold`)은 `settings.yaml`에서 조정 가능

**2) `OCRProcessor._ocr_page()` (81~102행) — GPT Vision OCR**:
- PDF 페이지를 `300 DPI` PNG로 렌더링
- base64 인코딩하여 GPT Vision API에 전송
- OCR 프롬프트가 구조를 지시:
  - "표는 Markdown 표 형식으로 변환"
  - "수식은 원본 표현 유지"
  - "절 번호는 Markdown 헤딩으로"

**실무 고려사항**:
- OCR은 **페이지당 1회 API 호출**이므로, 100페이지 PDF면 100회 API 호출 발생 → 비용과 시간 고려 필요
- DPI 300은 품질과 이미지 크기의 균형점. 너무 낮으면 한글이 깨지고, 너무 높으면 토큰 비용 증가
- GPT Vision의 `detail: "high"` 옵션으로 최대 해상도 처리

---

### 4.4 `src/ingest/chunker.py` — 구조 인식 청킹 (이 프로젝트의 핵심)

이 모듈이 RAG 품질에 가장 큰 영향을 미치는 부분입니다.

**전체 청킹 과정**:

```
페이지별 텍스트
    │
    ▼
_split_into_sections()     ← 헤딩 기반 섹션 분리
    │
    ▼
_identify_blocks()         ← 각 섹션 내에서 table/formula/text 블록 식별
    │
    ▼
_chunk_section()           ← 블록 타입별 청킹 전략 적용
    │
    ▼
_token_split()             ← text 블록만 토큰 기반 분할 (512/64)
```

**4가지 정규식 패턴** (12~38행):

| 패턴 | 용도 | 예시 |
|------|------|------|
| `_HEADING_RE` | 섹션 헤딩 감지 | `## 1.2 설계 하중`, `1.2.3 제목` |
| `_FORMULA_RE` | 수식 감지 | `V = C_s x W`, `식 (1.2-3)`, `$E=mc^2$` |
| `_WHERE_BLOCK_RE` | "여기서" 변수정의 블록 | `여기서,` → 빈 줄까지가 한 블록 |
| `_TABLE_ROW_RE` | 마크다운 표 행 | `\| 지진구역 \| 구역계수 \|` |

**`_identify_blocks()` 로직 (194~266행)** — 이 함수가 청킹 품질의 핵심:

줄 단위로 순회하면서 상태 머신처럼 동작합니다:
1. `|...|` 패턴이 연속되면 → `table` 블록
2. 수식 패턴 + `여기서` 블록 → `formula` 블록 (수식과 변수 설명을 함께 묶음)
3. 나머지 → `text` 블록
4. 블록 타입이 바뀌는 시점에서 이전 블록을 저장하고 새 블록 시작

**"여기서" 블록 보존이 핵심인 이유**: 건축기준서에서 수식은 반드시 "여기서," 뒤에 각 변수 설명이 따라옵니다.
```
V = C_s x W
여기서,
V = 밑면 전단력 (kN)
C_s = 지진응답계수
W = 유효 건물 중량 (kN)
```
이걸 쪼개면 "V가 뭔데?"라는 질문에 답을 못합니다. `formula` 타입으로 묶어서 하나의 청크로 유지합니다.

**`_token_split()` (270~289행)** — 일반 텍스트 분할:
- `tiktoken`의 `o200k_base` 인코딩 사용 (GPT-5/4o 계열 토크나이저)
- 최대 512 토큰, 64 토큰 오버랩
- 오버랩은 청크 경계에서 문맥이 끊기는 것을 방지

**Chunk 메타데이터** (42~65행):
```python
@dataclass
class Chunk:
    text: str                    # 실제 텍스트
    doc_name: str                # 문서명 (파일명에서 추출)
    page_start: int              # 시작 페이지
    page_end: int                # 끝 페이지
    section_title: str           # 섹션 제목 ("1.2 설계 하중")
    section_hierarchy: str       # 계층 번호 ("1.2")
    chunk_type: str              # "text" | "table" | "formula"
    has_formula: bool            # 수식 포함 여부
    has_table: bool              # 표 포함 여부
```

이 메타데이터는 검색 시 필터링, 가중치 부여, 출처 표시에 모두 활용됩니다.

---

### 4.5 `src/ingest/embedder.py` — 임베딩 생성

**역할**: 텍스트 → 1536차원 벡터 변환

**두 가지 메서드**:
- `embed_texts()` (19~37행): **인제스트용**. 배치 100건씩 처리하여 API 호출 횟수 최소화
- `embed_query()` (39~46행): **검색용**. 단일 쿼리 임베딩

**왜 배치 처리인가?**: 문서 1개에서 수백 개 청크가 나올 수 있습니다. 하나씩 API 호출하면 네트워크 오버헤드가 커지므로, 100개씩 묶어서 한 번에 보냅니다.

**`text-embedding-3-small` 선택 이유**: OpenAI의 임베딩 모델 중 비용 대비 성능이 가장 균형 잡힌 모델입니다. `text-embedding-3-large`(3072차원)보다 저렴하고, 1536차원이면 대부분의 도메인에서 충분한 표현력을 제공합니다.

---

### 4.6 `src/ingest/pipeline.py` — 인제스트 오케스트레이터

**역할**: 위의 4단계를 순서대로 실행하고, 진행 상태를 Rich Progress로 표시

**`ingest_document()` (29~83행) 핵심 로직**:
```
1. ensure_index()       → ES 인덱스 없으면 생성
2. doc_exists() 체크    → 이미 있으면 skip (--force면 삭제 후 재진행)
3. is_scanned_pdf()     → 스캔이면 OCR, 아니면 PDFParser
4. chunk_document()     → 구조 인식 청킹
5. embed_texts()        → 배치 임베딩
6. index_chunks()       → ES에 bulk 저장
```

**`force` 옵션**: 같은 문서를 재인덱싱할 때 기존 청크를 먼저 삭제(`delete_by_doc_name`)하고 새로 인덱싱. 문서가 업데이트되었을 때 사용.

**`ingest_directory()`**: 디렉토리 내 `*.pdf` 전체를 순회하며 일괄 인제스트.

---

### 4.7 `src/store/index_settings.py` — ES 인덱스 스키마

**역할**: Elasticsearch 인덱스 생성 시 사용되는 매핑(스키마) 정의

**Nori 한국어 분석기 설정** (10~51행):

```
tokenizer: nori_tokenizer (decompound_mode: mixed)
    ↓
filter: nori_readingform (한자→한글 변환)
    ↓
filter: nori_pos_filter (불용어 품사 제거)
    ↓
filter: lowercase
```

- **`decompound_mode: mixed`**: 복합어를 원형+분해형 모두 인덱싱. 예) "내진설계" → ["내진설계", "내진", "설계"]. 검색 시 "내진"으로도, "내진설계"로도 매칭.
- **`nori_pos_filter`**: 조사(J), 어미(E), 감탄사(IC), 구두점 등을 제거하여 검색 정확도 향상. 한국어 BM25의 품질을 크게 좌우하는 설정.

**필드 매핑** (53~78행):

| 필드 | ES 타입 | 용도 |
|------|---------|------|
| `text` | text (nori_analyzer) | BM25 키워드 검색 대상 |
| `embedding` | dense_vector (1536, cosine) | kNN 의미 검색 대상 |
| `doc_name` | keyword | 문서별 필터링/삭제 |
| `section_title` | text (nori_analyzer) | 섹션 제목 검색 (추가 boost) |
| `section_hierarchy` | keyword | 계층 번호 정확 매칭 |
| `chunk_type` | keyword | 타입별 필터링 |
| `has_formula` / `has_table` | boolean | 수식/표 포함 여부 필터링 |
| `ingested_at` | date | 인제스트 시점 추적 |

---

### 4.8 `src/store/es_store.py` — ES 저장소 래퍼

**역할**: Elasticsearch의 모든 CRUD + 검색을 추상화

**`hybrid_search()` (79~121행) — 가장 중요한 메서드**:

하나의 ES 쿼리에서 BM25와 kNN을 동시에 수행합니다:

```python
body = {
    "query": {              # ── BM25 부분 ──
        "bool": {
            "should": [
                {"match": {"text": {"query": question, "boost": 0.3}}},
                {"match": {"section_title": {"query": question, "boost": 0.3}}},
            ]
        }
    },
    "knn": {                # ── kNN 부분 ──
        "field": "embedding",
        "query_vector": query_embedding,
        "k": 5,
        "num_candidates": 25,   # ANN 후보군 크기
        "boost": 0.7,
    },
    "size": 5,              # 최종 상위 5개 반환
}
```

**왜 하이브리드 검색인가?**:
- **BM25만**: "밑면 전단력"이라는 정확한 용어가 있는 청크를 찾음. 하지만 "base shear"라고 물어보면 못 찾음.
- **kNN만**: 의미적으로 비슷한 청크를 찾음. 하지만 정확한 용어/수식 번호가 있을 때 키워드 매칭보다 정확도가 떨어질 수 있음.
- **하이브리드**: 둘의 장점을 결합. `knn_boost: 0.7 > bm25_boost: 0.3`이므로 의미 검색에 더 큰 가중치.

**`section_title` 추가 boost의 의미**: 질문이 특정 섹션 제목과 매칭되면 추가 점수를 부여. "내진설계 범주"라고 물으면 "내진설계 범주"라는 제목의 섹션이 우선 검색됨.

**`num_candidates_multiplier: 5`**: kNN은 정확한 최근접 이웃이 아닌 **근사 최근접 이웃(ANN)**을 사용합니다. `num_candidates`가 클수록 정확하지만 느립니다. `k * 5 = 25`개 후보에서 상위 5개를 선택하는 것은 속도와 정확도의 균형점.

**`index_chunks()` (47~59행)** — Bulk API:
- `refresh="wait_for"`: 인덱싱 직후 바로 검색 가능하도록 대기. 실시간성 확보.

---

### 4.9 `src/query/retriever.py` — 검색기

**역할**: 쿼리 임베딩 생성 → ES 하이브리드 검색 실행

```python
def retrieve(self, question: str, top_k: int | None = None) -> list[dict]:
    query_embedding = self._embedder.embed_query(question)
    return self._store.hybrid_search(question, query_embedding, top_k=k)
```

단 3줄이지만, 내부에서 일어나는 일:
1. 질문 문자열 → OpenAI API → 1536차원 벡터
2. 벡터 + 질문 텍스트 → ES 하이브리드 검색 → 상위 5개 청크

---

### 4.10 `src/query/generator.py` — 답변 생성기

**역할**: 검색된 청크를 컨텍스트로 조합하여 LLM에 전달, 답변 생성

**`_format_context()` (52~65행)** — 컨텍스트 포맷팅:
```
### 참고 1 [seismic_test_5pages, p.3, 1.2 설계 하중]
구조물에 작용하는 지진하중은 다음과 같이 산정한다.
V = C_s x W
여기서, ...

### 참고 2 [seismic_test_5pages, p.5, 1.3 내진등급]
건축물의 내진등급은 ...
```

각 청크에 **문서명, 페이지, 섹션 제목**을 명시하여 LLM이 출처를 추적할 수 있게 합니다.

**`generate()` (19~50행)** — 메시지 조립:
```
messages = [
    {"role": "system", "content": 시스템 프롬프트},     # 구조공학 전문 AI 역할
    ... 대화 이력 (chat 모드 시, 최근 5턴) ...,
    {"role": "user", "content": "## 참고 자료\n...\n## 질문\n..."},
]
```

**시스템 프롬프트의 핵심 규칙** (prompts.yaml):
1. "제공된 참고 자료만을 기반으로" → **환각(hallucination) 방지**
2. "참고 자료에 없으면 명시" → 모르는 것을 인정하게 유도
3. "수식은 변수 의미와 함께" → 도메인 특화 출력 품질
4. "출처 명시" → 검증 가능한 답변

---

### 4.11 `src/query/pipeline.py` — 질의 오케스트레이터

**역할**: Retriever + Generator를 조합하고, 대화 이력을 관리

**두 가지 모드**:
- **`ask()`** (27~31행): 단일 질문. 이력 없음.
- **`chat()`** (33~41행): 대화형. `_history` 리스트에 user/assistant 메시지를 누적하고, Generator에 전달.

**`max_history: 5`**: 최근 5턴(10개 메시지)만 유지. 이유:
- 컨텍스트 윈도우 절약 (검색 결과 청크가 이미 토큰을 많이 차지)
- 오래된 대화가 현재 질문의 답변 품질을 떨어뜨릴 수 있음

---

### 4.12 `src/cli/app.py` — CLI 인터페이스

**Click 명령어 6개**:

| 명령어 | 기능 |
|--------|------|
| `ingest <path>` | PDF/디렉토리 인제스트 |
| `ask <question>` | 단일 질문 |
| `chat` | 대화형 모드 |
| `list` | 인덱싱된 문서 목록 |
| `delete <doc_name>` | 문서 삭제 |
| `stats` | 인덱스 통계 |

**Chat 모드 슬래시 명령** (94~111행):
- `/quit` — 종료
- `/clear` — 대화 이력 초기화
- `/docs` — 문서 목록 조회
- `/sources` — 마지막 답변의 출처 다시 보기

**Lazy import 패턴** (32행, 62행 등): `from src.ingest.pipeline import IngestPipeline`을 함수 안에서 import. CLI 시작 시간을 줄이기 위해 실제로 필요한 시점에만 무거운 모듈을 로드합니다.

---

### 4.13 `src/cli/display.py` — 콘솔 출력

**역할**: Rich 라이브러리로 답변/출처/통계를 포맷팅

**Windows cp949 인코딩 문제 해결** (13~19행):
Windows의 기본 인코딩이 cp949이므로, Rich가 사용하는 유니코드 특수문자(bullet `•`, box drawing `│` 등)가 깨집니다. stdout/stderr/stdin 3개 스트림 모두 UTF-8로 래핑하여 해결.

---

## 5. RAG 시스템의 핵심 설계 결정 요약

### 이 프로젝트에서 잘 한 점

| 설계 결정 | 이유 |
|-----------|------|
| **구조 인식 청킹** (table/formula 보존) | 건축기준서는 표와 수식이 핵심. 이것을 쪼개면 답변 품질 급락 |
| **하이브리드 검색** (BM25 + kNN) | 키워드 정확도와 의미 유사도를 모두 확보 |
| **Nori 형태소 분석** | 한국어 BM25 품질의 핵심. 조사/어미 제거, 복합어 분해 |
| **"여기서" 블록 보존** | 수식과 변수 설명을 하나의 청크로 유지 |
| **섹션 메타데이터** | 출처 추적 + section_title boost로 검색 정확도 향상 |
| **스캔 PDF 자동 감지** | 텍스트 PDF와 스캔 PDF를 자동으로 구분하여 처리 |
| **설정의 외부화** (YAML) | 모델, 가중치, 토큰 수 등을 코드 수정 없이 조정 가능 |
| **OCR 프롬프트 엔지니어링** | "표는 마크다운으로, 수식은 원형 유지" 등 구체적 지시 |

### 고도화 시 고려할 점

| 영역 | 현재 상태 | 고도화 방향 |
|------|-----------|-------------|
| **청킹 전략** | 고정 512 토큰 | Semantic chunking (의미 단위 분할), parent-child chunk |
| **검색** | 단일 쿼리 하이브리드 | Query expansion, HyDE (가상 문서 임베딩), Re-ranking |
| **컨텍스트** | 상위 5개 청크 그대로 | Contextual compression, 청크 주변 문맥 확장 |
| **평가** | 없음 | RAGAS 등으로 Retrieval 정확도/답변 품질 정량 평가 |
| **중복 처리** | doc_exists() 체크만 | 문서 버전 관리, 변경분만 재인덱싱 |
| **멀티모달** | OCR → 텍스트 변환 | 도면/그래프를 이미지 그대로 LLM에 전달 |
| **캐싱** | 없음 | 동일 질문 캐싱, 임베딩 캐싱 |
| **에러 처리** | 최소한 | API 재시도, partial failure 처리, 타임아웃 |
| **모니터링** | 없음 | 쿼리 로깅, 지연시간 추적, 비용 추적 |

---

## 6. 코드 실행 흐름 예시

### `design-code-rag ingest data\documents\seismic_test_5pages.pdf`

```
main() [app.py:22]
  └→ ingest() [app.py:30]
       └→ load_settings() [config.py:107]
            ├→ .env 로드 (OPENAI_API_KEY, ES_URL)
            ├→ settings.yaml 파싱
            └→ prompts.yaml 파싱
       └→ IngestPipeline(settings) [pipeline.py:21]
            ├→ OCRProcessor 초기화
            ├→ PDFParser 초기화
            ├→ Chunker 초기화 (tiktoken 인코더 로드)
            ├→ Embedder 초기화 (OpenAI 클라이언트)
            └→ ESStore 초기화 (ES 클라이언트)
       └→ ingest_document() [pipeline.py:29]
            ├→ ensure_index()        → ES에 design-code 인덱스 확인/생성
            ├→ doc_exists() 체크     → False면 계속 진행
            ├→ is_scanned_pdf()      → 5페이지 샘플링 → 텍스트 PDF로 판정
            ├→ PDFParser.parse()     → 5개 페이지 → 5개 마크다운 dict
            ├→ Chunker.chunk_document() → 섹션 분리 → 블록 식별 → 청크 생성
            ├→ Embedder.embed_texts()   → N개 청크 → N개 1536차원 벡터
            └→ ESStore.index_chunks()   → Bulk API로 일괄 저장
```

### `design-code-rag ask "밑면 전단력 산정 방법은?"`

```
main() [app.py:22]
  └→ ask() [app.py:58]
       └→ load_settings()
       └→ QueryPipeline(settings) [query/pipeline.py:19]
            ├→ Retriever 초기화 (Embedder + ESStore)
            └→ Generator 초기화 (OpenAI 클라이언트)
       └→ pipeline.ask(question) [query/pipeline.py:27]
            ├→ Retriever.retrieve() [retriever.py:18]
            │    ├→ embed_query("밑면 전단력 산정 방법은?")
            │    │    → OpenAI API → [0.023, -0.015, ...] (1536dim)
            │    └→ hybrid_search(question, embedding)
            │         → ES에 BM25(0.3) + kNN(0.7) 쿼리 → 상위 5개 청크
            └→ Generator.generate(question, chunks) [generator.py:19]
                 ├→ _format_context() → 5개 청크를 "### 참고 1 [...]\n..." 포맷
                 ├→ 메시지 조립: system + user(context + question)
                 └→ OpenAI Chat API → 답변 텍스트
       └→ print_answer() [display.py:24]
            ├→ Rich Panel로 답변 출력
            └→ Rich Table로 출처(문서명, 페이지, 섹션) 출력
```
