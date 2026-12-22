# 소프트웨어 라이선스 검토: 갱신 전에 낭비 찾기

**[English](README.md) | 한국어**

소프트웨어 자산 관리(SAM) 데모 프로젝트입니다. 직원 2,000명 규모의 가상 주정부 기반시설 기관을 대상으로 라이선스 보유 내역, 배정, 사용 기록, 인사 데이터를 대사하고, 모든 라이선스를 분류한 뒤 갱신 권고와 프로세스 개선안으로 정리했습니다.

> **모든 데이터는 가상이며** 스크립트로 만들었습니다. 가격은 호주 달러 기준 추정치입니다. 숫자는 이 방법으로 찾을 수 있는 것을 보여줄 뿐, 실제로 절감한 금액이 아닙니다.

## 이 프로젝트를 만든 이유

Logan City Council에서 IT 거버넌스 팀을 위해 Adobe, Bluebeam, AutoCAD의 연간 라이선스 감사를 했고, 자동 계정 해제에서 빠진 퇴사자 라이선스를 회수했습니다. 그전에는 서울의 Oracle에서 파트너사의 라이선스 주문과 갱신을 관리했습니다. 이 프로젝트는 그 실무를 반복 가능한 검토 방법으로 만든 것입니다. 대사하고, 분류하고, 검증하고, 낭비가 쌓이게 만드는 통제의 빈틈을 고칩니다. 자세한 내용은 [보고서 9장](docs/report.ko.md#9-내-경험이-이-검토를-어떻게-바꿨나)에 있습니다.

## 요약

- **결과:** 연간 AUD 95.9만(추정 지출 AUD 496만의 19.4%)을 좌석 회수·재배정과 갱신 수량 조정으로 회수할 수 있습니다.
- **어디서:** 44%가 기반시설 사업 부서에서 나옵니다. Autodesk 하나가 AUD 40만입니다.
- **원인:** 퇴사자 라이선스 비용의 96%가 벤더 관리자 페이지에서 수동으로 관리하는 제품에 있습니다. 계정 삭제 시 라이선스가 함께 지워지는 Microsoft는 4건뿐입니다. 해결책은 일회성 정리가 아니라 퇴사 절차에 통제를 넣는 것입니다.
- **검증:** 자동 점검 20개를 모두 통과했고, 분류 결과가 정답 파일과 4,321건 모두 일치합니다.

**보고서 읽기:** [English](docs/report.md) | [한국어](docs/report.ko.md)

### 이 프로젝트가 보여주는 역량

| 산출물 | 역량 |
|---|---|
| [대사와 분류](scripts/analyse.py) | ELP(유효 라이선스 포지션), 퇴사자·중복·미사용·등급 분석 |
| [갱신 권고](docs/report.ko.md#4-갱신-권고) | 발견 사항을 PO 수량으로 연결 |
| [원인과 통제](docs/report.ko.md#5-원인과-재발-방지) | 퇴사 절차와 라이선스 요청의 통제 설계 |
| [리스크 관리표](docs/report.ko.md#6-리스크-관리표) | 리스크 관리 |
| [자동 점검](scripts/validate.py)과 [정답 대조](scripts/evaluate.py) | 검증 설계와 감사 증거 |
| [실제 데이터 적용](docs/real-data-readiness.md#한국어) | 데이터 품질, 기록 매칭, 표본 기반 검증 |

## 실행 방법

Python 3.9 이상, 기본 라이브러리만 사용합니다.

```
python3 scripts/generate_data.py   # 데모 데이터(data/)와 정답 파일(truth/) 생성
python3 scripts/check_data.py      # 생성된 숫자 요약
python3 scripts/analyse.py         # 모든 라이선스 분류 (output/)
python3 scripts/validate.py        # 자동 점검 20개
python3 scripts/evaluate.py        # 정답 파일과 대조
```

비율과 가격은 모두 `scripts/generate_data.py` 맨 위에 있습니다. 바꾸고 다시 실행하면 됩니다.

## 레포 구성

```
README.md, README.ko.md
docs/
  report.md, report.ko.md              검토 보고서 (영어/한국어)
  real-data-readiness.md               실제 데이터에서 달라지는 점 (영어/한국어)
scripts/
  generate_data.py                     데모 데이터 생성
  check_data.py                        생성 데이터 요약
  analyse.py                           대사와 분류
  validate.py                          자동 점검
  evaluate.py                          정답 대조
data/                                  생성된 입력 데이터 (직원, 계약, 배정, 라이선스 서버 사용 기록)
truth/                                 정답 파일 (분석은 절대 읽지 않음)
output/                                분류 결과, 제품별 ELP, Cost Code별 금액
```

## AI 사용 방식

AI(Claude)는 라이선스 규칙 조사, 스크립트 작성, 보고서 초안 작성을 도왔습니다. 범위와 규칙 설정, 가정 수정, 모든 결정은 제가 했습니다. 결과를 바꾼 결정은 보고서 8장에 정리했습니다.

---

*작성자: Scarlett (김민주). 관련 프로젝트: [커리어 경로 분석](https://github.com/2020nn/career-pathway-analysis).*
