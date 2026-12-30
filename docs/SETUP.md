# 환경 설정과 실행

## 코드 버전

환경 설정과 실행은 [시연 버전 `eebaad8`](https://github.com/suzybbammmm/lease-guide-agent/tree/eebaad8)을 기준으로 합니다. `main`에는 포트폴리오 문서와 이미지만 반영되어 있습니다. 먼저 별도 폴더에서 다음 명령으로 해당 코드를 준비하세요.

```bash
git clone --branch dev/C https://github.com/suzybbammmm/lease-guide-agent.git
cd lease-guide-agent
git checkout eebaad8
```

## 1. 준비 사항

- Python 가상환경과 `requirements.txt`의 패키지. 의존성 버전이 고정되어 있지 않아 새 환경의 재현성 검증이 필요합니다.
- PDF를 이미지로 바꾸는 Poppler.
- OpenAI API 키와 CLOVA OCR API Gateway URL·Secret Key.
- 건물 정보 조회용 공공데이터 API 키와 `data/법정동코드.csv`.

macOS에서 Homebrew를 사용한다면:

```bash
brew install poppler
```

Windows에서는 Poppler 실행 파일 폴더를 PATH에 추가하거나 `.env`의 `POPPLER_PATH`에 지정합니다. 가상환경 활성화는 PowerShell 기준 `.venv\Scripts\Activate.ps1`입니다.

## 2. 환경변수

프로젝트 루트에 `.env`를 만들고 아래 항목을 채웁니다. 기존 `.env`가 있다면 필요한 항목만 확인하세요.

```dotenv
OPENAI_API_KEY=your_openai_api_key
CLOVA_OCR_URL=your_clova_ocr_api_gateway_url
CLOVA_SECRET_KEY=your_clova_ocr_secret_key
REAL_ESTATE_API_KEY=your_real_estate_api_key
BUILDING_HUB_API_KEY=your_building_hub_api_key
# Poppler가 PATH에 없을 때만 설정
# POPPLER_PATH=/path/to/poppler/bin
```

| 변수 | 사용 위치·용도 |
| --- | --- |
| `OPENAI_API_KEY` | GPT-4o 문서 이미지 추출, GPT-4o-mini 요약·답변 |
| `CLOVA_OCR_URL`, `CLOVA_SECRET_KEY` | PDF 페이지의 텍스트·신뢰도 추출 |
| `REAL_ESTATE_API_KEY` | `building/market_service.py`의 아파트 매매 실거래가 API |
| `BUILDING_HUB_API_KEY` | `building/report.py`의 건축물대장 조회 |
| `POPPLER_PATH` | PDF 변환용 실행 파일 경로, 선택 사항 |

공공데이터 키가 없거나 조회가 실패하면 건물 정보·거래금액을 얻지 못할 수 있습니다. 거래금액이 없으면 비율 계산도 제한됩니다. `.env`는 Git 제외 대상입니다.

## 3. 법정동코드 데이터

주소 조회는 `data/법정동코드.csv`를 사용합니다. 이 파일은 Git 제외 대상이므로 저장소를 새로 내려받으면 별도로 준비해야 합니다.

파서가 읽는 필수 열은 `시도명`, `시군구명`, `법정동명`, `법정동코드`입니다. 법정동코드는 10자리 문자열로 유지하세요. 쉼표 또는 탭 구분을 지원하며 EUC-KR·CP949·UTF-8 계열 인코딩을 순서대로 시도합니다.

파일 준비 후 `python test_csv.py`로 기존 샘플 주소의 조회 동작을 확인할 수 있습니다. 자세한 파싱 기준은 [시연 버전 address_parser.py](https://github.com/suzybbammmm/lease-guide-agent/blob/eebaad8/building/address_parser.py)에 있습니다.

## 4. 설치·실행

프로젝트 루트에서 실행합니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m rag.loader
python -m uvicorn main:app --reload
```

`python -m rag.loader`는 `data/docs/`로 FAISS 인덱스를 다시 만듭니다. 처음에는 HuggingFace 임베딩 모델 다운로드가 필요하며, 만들어진 인덱스는 `faiss_index/`에 저장됩니다. 참고 문서를 변경했을 때도 같은 명령으로 갱신합니다.

웹 화면은 <http://localhost:8000>, API 명세는 <http://localhost:8000/docs>에서 확인합니다. 프론트엔드의 Tailwind CSS·폰트 CDN과 외부 AI·공공데이터 호출에는 네트워크 연결이 필요합니다. AI API 호출에는 사용량에 따른 비용이 발생할 수 있습니다.

## 5. 문제 해결

| 증상 | 확인할 내용 |
| --- | --- |
| PDF 변환 실패 | Poppler 설치 및 PATH / `POPPLER_PATH` |
| OCR 설정 누락 | `CLOVA_OCR_URL`, `CLOVA_SECRET_KEY` |
| OpenAI 초기화·호출 실패 | 키 설정, 사용 권한, 잔액·한도 |
| 법정동코드 검색 실패 | CSV 위치·열 이름·인코딩, 입력 주소 |
| 실거래가 조회 실패 | API 활용 승인·키, 주소 매칭, 최근 6개월 거래 유무 |
| 전세가율이 표시되지 않음 | 계약서 보증금 추출 결과와 조회 거래금액 |
| 문서 검색 오류 | 패키지 설치, 모델 다운로드, FAISS 인덱스 재생성 |

검증에는 가상 인물·가상 계약정보로 만든 PDF를 사용하세요. 업로드 문서가 OCR·OpenAI 처리 경로로 전달되고, 코드의 디버그 로그에 추출 내용이 출력됩니다.

## 6. 검증

프로젝트 루트에서 외부 API 없이 상태 전환·일정 계산을 확인합니다.

```bash
python -m tests.test_state_v2
python -m tests.test_deadlines_v2
```

유료 AI API를 사용하는 문서·그래프 통합 검증과는 별개입니다. 수동 시연은 가상 등기부등본 업로드 → 계약서 업로드 → 특약·교차검증 → 최종 분석·일정·리포트 순서로 진행합니다. 정보 누락·거래 조회 실패 시 일치나 안전으로 단정하지 않는지도 확인합니다.

`main`의 `samples/`에는 다음 검증 자료만 남겨두었습니다. 시연 버전으로 전환하기 전에 필요하면 별도로 복사해 사용합니다.

| 파일 | 용도 |
| --- | --- |
| `registry.pdf` | `ocr/extractor.py`의 직접 실행 테스트가 참조하는 기존 PDF |
| `registry-risk.pdf` | 압류·근저당과 소유자 정보 비교용 가상 등기부등본 |
| `contract-special-clauses.pdf` | 특약 검토·문서 불일치 확인용 가상 계약서 |

뒤의 두 문서는 이름 불일치와 권리관계 검토를 위한 샘플이며, 정상 계약의 예시가 아닙니다. `uploads/`는 실행 중 생기는 저장 폴더로 Git에서 제외합니다.

[README로 돌아가기](../README.md)
