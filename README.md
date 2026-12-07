# Hama — 중고 거래 시세 비교 플랫폼 (Standalone Live Snapshot)

**Hama**는 중고나라·번개장터 등 여러 중고 거래 플랫폼의 매물을 한곳에서 검색하고, 클러스터 기반 평균 시세·최저가·가격 추이를 비교할 수 있는 서비스입니다.

이 저장소는 팀 프로젝트 원본([`shortKDT/main`](https://github.com/shortKDT/main))의 실데이터 스냅샷을 기반으로, 외부 서버(EC2/OpenSearch/DB) 종료 이후에도 누구나 직접 검색·시세 비교를 체험할 수 있도록 구성한 **단독 라이브 데모(Standalone Live Snapshot)** 배포본입니다.

## 원본 프로젝트 크레딧

- 원본 팀 레포지토리: [shortKDT/main](https://github.com/shortKDT/main) (KDT 팀 프로젝트)
- 본 저장소는 원본 팀 레포를 변경하지 않고, 프론트엔드(React + Vite)와 Vercel Python Serverless FastAPI 백엔드, 실운영 크롤링 스냅샷 데이터를 하나의 Vercel 프로젝트로 묶어 상시 운영하기 위해 별도 분리했습니다.

## 아키텍처 & 스냅샷 구성

- **프론트엔드**: React 19, TypeScript, Vite, Tailwind CSS, TanStack Query
- **백엔드 API**: Vercel Python Serverless Function (`api/index.py`, FastAPI)
- **데이터 스냅샷**: `data/hama_snapshot.json.gz` (~3.1 MB)
  - 실운영 DB에서 추출한 매물 **45,249건** (중고나라 23,331건 / 번개장터 21,918건) 및 가격 이력 **45,578건** 포함
  - 기존 OpenSearch 검색·품질 필터링(잡글/악세서리/이상가 제외, 중앙값 20% 미만 낚시가 제외) 및 클러스터 일별 가격 추이 로직을 순수 Python 인메모리로 이식
- **데모 환경 UX 보완**:
  - 만료된 외부 CDN 썸네일(HTTP 404) 로드 실패 시 하마 이미지 자리(`hairline.image`)로 조용히 전환 (`ProductVisual.tsx`)
  - 홈 인기 검색어 칩과 첫 배너 랜덤 검색어를 스냅샷에 실매물이 많은 키워드로 갱신 (`SearchBar.tsx`, `Banner.tsx`)
  - 원본 백엔드가 필요한 계정 기능(로그인·찜·알림·챗봇)은 `src/config/features.ts` 한 곳에서 꺼 두어, 동작하지 않는 버튼이 화면에 남지 않음

## 로컬 실행 방법

```bash
# 1) 프론트엔드 의존성 설치 및 빌드
npm ci
npm run build

# 2) 로컬 통합 서버 실행 (빌드된 SPA + FastAPI API)
pip install -r requirements.txt uvicorn
HAMA_STATIC_DIST_DIR=./dist uvicorn api.index:app --host 127.0.0.1 --port 8780
```

브라우저에서 `http://127.0.0.1:8780`에 접속해 `아이폰 16 프로`, `갤럭시 S25`, `PS5`, `세이코` 등을 검색할 수 있습니다.
