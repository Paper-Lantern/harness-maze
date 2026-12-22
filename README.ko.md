# harness-maze

**에이전트 지침도 프로그램입니다. 코드처럼 분석해 보세요.**

[![라이브 데모](https://img.shields.io/badge/demo-live_gallery-2f6f5e)](https://paper-lantern.github.io/harness-maze/)
[![Release](https://img.shields.io/github/v/release/Paper-Lantern/harness-maze)](https://github.com/Paper-Lantern/harness-maze/releases)
[![PyPI](https://img.shields.io/pypi/v/harness-maze)](https://pypi.org/project/harness-maze/)
[![CI](https://github.com/Paper-Lantern/harness-maze/actions/workflows/ci.yml/badge.svg)](https://github.com/Paper-Lantern/harness-maze/actions/workflows/ci.yml)
![Python 3.9+ Zero Dependencies](https://img.shields.io/badge/python-3.9%2B%20·%20zero%20deps-1d1d1b)
[![License: MIT](https://img.shields.io/badge/license-MIT-6b6a64)](LICENSE)

AI 코딩 에이전트는 `AGENTS.md`, `CLAUDE.md`, `.claude/rules`, 스킬, 훅, Cursor 규칙 같은 지침 파일을 기준으로 동작합니다. 하지만 문제가 생길 때마다 지침이 한 줄씩 추가되다 보면, 몇 달 뒤에는 작업 시작 시 에이전트가 실제로 무엇을 읽는지, 어느 지점에서 두 규칙이 충돌하는지 파악하기 어려워집니다. `harness-maze`는 이 지침 파일들을 **정적 구조(데이터)**와 **실행 흐름(알고리즘)** 두 관점으로 분석해, 외부 파일 없이 단독으로 열리는 단일 HTML 리포트로 시각화합니다.

**라이브 인터랙티브 지도:** [갤러리](https://paper-lantern.github.io/harness-maze/) · [tiny-shop](https://paper-lantern.github.io/harness-maze/tiny-shop/) · [microsoft/vscode](https://paper-lantern.github.io/harness-maze/vscode/) · [n8n-io/n8n](https://paper-lantern.github.io/harness-maze/n8n/) · [claude-code-action](https://paper-lantern.github.io/harness-maze/claude-code-action/) · [astral-sh/ruff](https://paper-lantern.github.io/harness-maze/ruff/)

![예시 하네스의 미로를 걷는 세 에이전트: 둘은 막다른 길로 들어가고, 셋 모두 출구 앞에서 멈춘다](docs/demo.gif)

*예시 하네스의 실제 실행 추적 결과입니다. 소형, 중형, 대형 모델에 같은 작업 티켓을 주고 실행 흐름을 따라가게 했습니다. 실선은 이동 경로, 점선으로 꺾인 지점은 탐색이 지연된 구간, 네모는 실행이 멈춘 지점을 뜻합니다.*

## 10초 만에 실행해 보기

외부 의존성이 전혀 없습니다(Python 3.9+ 표준 라이브러리 전용). 저장소 루트에서 아래 명령을 실행하면 됩니다.

```bash
uvx harness-maze . --open
```

PyPI에서 패키지를 설치한 뒤 실행할 수도 있습니다.

```bash
pip install harness-maze
harness-maze . --open
```

`flows.json`이 없어도 `harness-maze .`만 실행하면 모든 레이어, `@import`, 마크다운 링크, 매 턴 고정 컨텍스트 비용(KB·추정 토큰), 깨진 링크, 훅 명령, 문제 있는 도구를 한눈에 보는 **정적 읽기 지도(Static Reading Map)**를 생성합니다. **실행 흐름 추적·규칙 충돌·무한 루프·모델별 워커 경로**까지 시각화하려면 아래 에이전트 스킬을 함께 사용하세요.

![검색, 이슈 필터, 줌, 2× PNG 내보내기를 지원하는 정적 읽기 지도](docs/static-map.png)

*별도 트레이싱 없이 `harness-maze .`만 실행했을 때 생성되는 정적 읽기 지도: 레이어별 파일 구조, 링크 연결, 파일 상세 인스펙터, 검색 · `Issues only` 필터, 줌, 라이트 배경 `2× PNG` 저장 기능을 바로 사용할 수 있습니다.*

### AI 코딩 에이전트와 함께 쓰기

**Claude Code 플러그인:**
```
/plugin marketplace add Paper-Lantern/harness-maze
/plugin install harness-maze@harness-maze
```
설치 후 에이전트에게 **「이 레포의 하네스를 지도로 그려 줘」**라고 요청하면 됩니다.

**Cursor / Codex / Gemini CLI:** `skills/harness-maze/` 폴더를 각 에이전트의 스킬 디렉터리(`.cursor/skills/`, `.agents/skills/`, `.gemini/skills/`)에 복사하거나 연결하면 그대로 동작합니다.

### GitHub Actions / CI 연동

```yaml
- uses: Paper-Lantern/harness-maze@v0  # 특정 버전 고정 시 @v0.13.0
  with:
    baseline: .harness-maze-baseline.json
    fail-on-regression: dead_links,tool_problems,bottlenecks_high
    sarif-file: harness-maze.sarif
    comment-pr: 'true'
```

CLI에서 직접 실행하는 예시는 다음과 같습니다.

```bash
harness-maze scan . --format markdown --baseline old-audit.json --fail-on-regression dead_links
harness-maze scan . --format sarif > harness-maze.sarif
harness-maze . --sessions ~/.claude/projects --open
```

`harness-maze init` 명령으로 `.harness-maze.json` 설정 파일 초안을 만들 수 있습니다. `ignore_links`와 `ignore_tools`는 단순 글롭 패턴뿐 아니라 제외 사유(`why`)를 담은 조건부 규칙 객체를 지원하며, `"thresholds"`로 팀 기준에 맞게 임계값(`auto_lines`, `entry_router_lines`, `skill_total_chars` 등)을 조정할 수 있습니다. 여러 루트를 함께 스캔하면 각 루트의 `.harness-maze.json`을 자동으로 병합합니다.

```json
{
  "include": ["docs/**/*.md:read"],
  "ignore_links": [
    {"file": "docs/*_ledger.md", "ref": "*", "kind": "ledger", "why": "완료 기록 보관"},
    {"ref": "outputs/*.md"}
  ],
  "ignore_tools": [
    {"file": "scripts/sync.py", "ref": "data/cache.json", "why": "실행 시 생성"}
  ],
  "thresholds": {"auto_lines": 200, "entry_router_lines": 60},
  "fail_on": ["dead_links", "tool_problems", "bottlenecks_high"]
}
```

문서 안의 의도된 예시 링크나 코드 블록은 `<!-- harness-maze-ignore -->` 주석으로 해당 줄, 바로 다음 줄, 또는 코드 블록 단위까지 감사에서 제외할 수 있습니다. `--markdown-out`과 `--sarif-out`을 `-o audit.json`과 함께 주면 한 번의 스캔으로 모든 리포트를 동시에 생성합니다.

![작은 예시 하네스의 harness-maze 지도](docs/demo.png)

*[`examples/tiny-shop`](examples/tiny-shop) 예시 하네스 분석 결과입니다(파일 10개, 4 KB). 지시의 85%에 이유(근거)가 빠져 있고, 서로 충돌하는 규칙이 3쌍(그중 1쌍은 저장소 밖 플랫폼 프롬프트와 충돌) 발견되었습니다. 링크 12개 중 4개가 깨졌고, 호출하는 도구 6개 중 5개가 없거나 고장 났으며, 같은 작업을 수행하는 스크립트가 2개 존재하고, 매시간 실행되는 감시 작업이 에이전트를 무한 루프로 몰아넣고 있습니다. [인터랙티브 지도 열기](https://paper-lantern.github.io/harness-maze/tiny-shop/)*

## 점검 항목

| 항목 | 왜 중요한가 |
|---|---|
| **매 턴 고정 컨텍스트 비용 (`auto`)** | 작업이 시작되기도 전에 매 턴 자동으로 로드되는 용량(KB와 CJK 보정 추정 토큰)을 측정합니다. |
| **이유(근거) 없는 규칙** | 근거가 없는 규칙은 예외 판단이 불가능합니다. 적용 대상이 아닌 상황까지 과도하게 적용하거나, 더 급해 보이는 다른 지시가 나오면 무시하기 쉽습니다. |
| **규칙 충돌(모순)** | 같은 상황에서 두 파일이 서로 다른 행동을 지시하는 경우입니다. 주로 지우지 않고 남겨 둔 옛 규칙 때문에 발생하며, 에이전트가 더 보수적인 쪽을 따르는 경향 탓에 나중에 정한 최신 결정이 겉으로 티 나지 않게 묻히곤 합니다. |
| **초기 탐색 단계와 읽기 비용** | 첫 실제 작업에 들어가기 전에 치러야 하는 탐색 비용입니다. 긴 경로 끝에 배치된 규칙일수록 에이전트가 놓치기 쉽습니다. |
| **경로 탐색 테스트 (Walk test)** | 추적된 각 경로에서 사전 맥락이 없는 에이전트가 진입 파일과 스스로 연 파일 2개만으로 작업 대상을 특정할 수 있는지, 단계당 약 8k 토큰을 넘기지 않는지 확인합니다. ICM(Interpretable Context Methodology)에서 도입했습니다. |
| **먼저 고칠 것** | 고칠 순서대로 최대 10개를 보여 줍니다. 아예 동작하지 않는 것, 이유 없는 지시, 예시일 수도 있는 경로 순이며, 순서의 근거는 [eval/RESULTS.md](eval/RESULTS.md)의 실험입니다. |
| **깨진 링크** | 에이전트가 없는 파일을 찾느라 턴을 낭비하거나, 해당 문서 뒤의 규칙을 통째로 놓치게 만듭니다. 마크다운 링크와 import는 `sure`로 따로 세고, 스캔 범위 밖을 가리키는 링크는 목록에만 남기고 세지 않습니다. |
| **무한 루프** | 깨움 → 할 일 없음 → 메모 → 멈춤 → 다시 깨움처럼 종료 조건 없이 반복 실행을 소모하는 루프를 찾아냅니다. |
| **규칙 중복** | 다섯 파일에 복사해 둔 규칙은 대개 한 곳만 수정됩니다. 규칙 충돌의 가장 흔한 시작점입니다. |
| **문제 있는 도구 · 훅** | 규칙이나 `.claude/settings.json` 훅이 `scripts/x.sh --fast` 같은 명령을 호출할 때, 스크립트가 없거나 해당 옵션이 소스에 없거나 참조하는 데이터 파일이 누락·노후화되었으면 에이전트가 진행하지 못하고 막힙니다. |
| **중복 도구 (Tool fork)** | 두 문서가 같은 작업에 서로 다른 스크립트를 안내하는 경우입니다. 에이전트는 먼저 읽은 문서를 따르게 되고, 두 스크립트의 동작은 점점 어긋납니다. |
| **어긋난 줄 번호 참조** | 「가드는 `app.py` 120줄 근처」처럼 지침에 적힌 줄 번호가 실제로 아직 유효한지, 해당 지침 작성 이후 코드 파일이 얼마나 자주 수정되었는지 대조합니다. |
| **작업 영역과 규칙 참조 불일치** | 최근 30일간 코드 폴더별 커밋 빈도와, 지침 파일이 그 폴더나 내부 파일을 언급하는 횟수를 비교합니다. 개발이 활발한 폴더를 하네스가 거의 언급하지 않는다면 지침이 옛 구조를 설명하고 있을 가능성이 큽니다. |
| **조용히 실패하는 설정 병목** | 에러 없이 규칙이 누락되는 구성 결함을 잡습니다.<br>• **로딩 가림·스코프 오류:** `CLAUDE.md`/`CLAUDE.local.md`에 가려진 `AGENTS.md`, 잘못된 스코프 키(`.claude/rules/`의 `globs:`), 매칭 0건 글롭, 위아래 파일의 상호 되돌림 링크, 본문 60줄 초과 라우터 진입 파일.<br>• **용량·깊이 한도:** 200줄·25 KB(`MEMORY.md`)·32 KB(`AGENTS.md`) 로딩 한계, 스킬 설명 한도(`1,536` / `15,000`자), `@import` 깊이 4 초과 및 순환.<br>• **참조·문서 결함:** 끊긴 `#heading` 앵커, 과도한 대문자 강조(`emphasis`) 포화.<br>• **런타임 설정 오류:** MCP 설정 오류·하드코딩 토큰(`mcp_config`), 위험한 셸 허용 규칙(`unsafe_permission`), 서브에이전트 정의 누락(`agent_definition`). |
| **실제 세션 로그 분석 (`--sessions`)** | `.jsonl`/`.json` 세션 로그를 정적 지도 위에 겹쳐 실제로 읽힌 파일, 미사용 파일, 행동 신호(`repeated_reads`, `blind_retry`, `tool_failure_chain`), 지침 파일과 연결된 실패 명령을 함께 보여 줍니다. |

## 동작 방식

```
scan.py   ──►  audit.json  ──►  label.py  ─┐
                  (guess)       (a reader   ├──►  render.py  ──►  maze.html
                                 judges)    │
you/agent ──────────────────►  flows.json  ─┘
```

1. **`scan.py`** (`harness-maze scan`): 문장 해석 없이도 가능한 구조 분석을 수행하므로 어떤 언어의 저장소에서도 동작합니다. Claude Code, Codex, Cursor, Gemini CLI, Copilot, Windsurf 지침 파일(`.cursor/agents/*.md` 포함)을 레이어(`auto`, `path`, `skill`, `read`, `memory`)별로 수집하고 `@import`와 마크다운 링크(`--follow-depth`, 기본값 3)를 따라갑니다. 아울러 `.claude/settings.json`·`.gemini/settings.json` 훅, `.mcp.json`·권한·서브에이전트 정의(`bottlenecks.py`), 참조 도구·줄 번호·git 커밋 집중도를 점검하고 깨진 링크의 근접 경로(`hint`)와 `--baseline` 대비 변화를 계산합니다. 지시/이유 판별은 [`lexicon.json`](skills/harness-maze/scripts/lexicon.json)(영어·한국어)으로 1차 추정만 수행하며, 영어 기술 표와 코드 식별자는 `en`으로 유지하고 그 외 언어(`es`, `fr`, `de`, `pt`, `it`, `ja`, `zh`, `latin-other`)는 언어·파일·샘플 단위로 묶어 *판정 보류(unjudged)*로 표시합니다.
2. **`label.py`** (`harness-maze label`): 1차 추정 결과를 사람이나 에이전트의 실제 판정(`rule`, `fact`, `pointer`, `data`, `other`, 그리고 이유 포함 여부)으로 교정합니다. 150개 이하는 전수 검사, 그 이상은 층화 표본과 95% 신뢰구간을 계산하며 `--reuse`와 코헨 카파(`agree`) 측정을 지원합니다.
3. **`flows.json`**: 실행 흐름 관점의 분석 데이터입니다. 진입점마다 첫 실제 작업까지의 단계(`read`, `branch`, `act`, `conflict`, `dead`, `ambig`, `first`)를 추적하고, 모순되는 규칙을 원문 그대로 인용하며, 필요 시 모델별 워커를 실행해 경로를 검증합니다([`flows-format.md`](skills/harness-maze/references/flows-format.md)).
4. **`sessions.py`** (`--sessions PATH`): `.jsonl`/`.json` 세션 로그를 겹쳐 실제 읽기 횟수, 미사용 파일, 결정론적 행동 신호(`repeated_reads`, `blind_retry`, `tool_failure_chain`), 지침 파일과 연결된 실패 명령을 HTML 지도와 Markdown 요약에 추가합니다.
5. **`render.py`** (`harness-maze render`): `flows.json`의 파일 경로와 모순 인용을 `audit.json`과 대조해 검증한 뒤 단일 `maze.html`을 생성합니다. 출력된 지도에는 진단 항목 1클릭 드릴다운, 정적 지도 검색 및 15% 감광 이슈 필터, 워커 우회 인벤토리(Detour Inventory), 라이트/다크 모드, 워커 경로 포커스, URL 딥링크, SVG 및 라이트 배경 `2× PNG` 내보내기, Markdown 복사 기능이 포함됩니다.
6. **`compare.py`** (`harness-maze compare`): 두 감사 결과의 차이가 하네스 변경 때문인지 분석 도구 업데이트 때문인지 분리해 비교하며, `--git REPO OLD_REF NEW_REF` 옵션으로 두 커밋을 현재 버전 기준으로 다시 스캔해 대조합니다.

`examples/tiny-shop` 예제를 바이트 단위까지 동일하게 재현하려면 아래 명령을 실행합니다.

```bash
cd examples/tiny-shop
S=../../skills/harness-maze/scripts
python3 $S/scan.py harness --include 'docs/*.md:read' --concepts concepts.json \
  --external platform=platform.md --dates off -o audit.json
python3 $S/label.py apply audit.json labels.json
python3 $S/render.py audit.json flows.json -o maze.html
```

이 스킬은 문제를 측정하고 시각화할 뿐 코드를 직접 수정하지는 않습니다. 각 진단 항목의 해석 가이드는 [`reading-the-map.md`](skills/harness-maze/references/reading-the-map.md)에서 확인할 수 있습니다.

## 공개 OSS 분석 사례

아래 다섯 개 인터랙티브 지도는 모두 v0.12.0 이상 뷰어(항목 1클릭 드릴다운, 라이트 배경 `2× PNG` 저장, `tiny-shop` 워커 우회 인벤토리 포함)로 최신화했습니다.

| 하네스 | 규모 | 분석 결과 요약 | 인터랙티브 지도 |
|---|---|---|---|
| **[tiny-shop](examples/tiny-shop)** | 파일 10개, 4 KB (진입점 3 · 워커 9) | 의도적으로 심어 둔 결함: 이유 없는 지시 85%, 규칙 충돌 3쌍(외부 플랫폼 포함), 깨진 링크 4개, 고장 난 도구 5개, 무한 루프 1건, 단계별 워커 우회 인벤토리. | [지도 열기](https://paper-lantern.github.io/harness-maze/tiny-shop/) |
| **[microsoft/vscode](examples/vscode)** | 파일 108개, 1.87 MB (`auto` 16.4 KB/턴) | 원문 인용 모순 1쌍(`copilot-instructions.md:101` JSDoc 필수 vs `coding-guidelines:31` 주석 없음 기본), 중복 규칙 27쌍, 누락된 `pnpm run lint`/`test-build-scripts`, `agentHost` 깨진 경로를 포착했습니다. | [지도 열기](https://paper-lantern.github.io/harness-maze/vscode/) |
| **[n8n-io/n8n](examples/n8n)** | 파일 182개, 1.96 MB (`auto` 24.7 KB/턴) | 규칙 단위 10,036개, 중복 규칙 89쌍, 중복 도구(Tool fork) 6건(`scripts/instance-seeding/AGENTS.md`의 낡은 정리 경로 `bin/seedInstance/seedInstance.mjs` 포함)을 찾아냈습니다. | [지도 열기](https://paper-lantern.github.io/harness-maze/n8n/) |
| **[anthropics/claude-code-action](examples/claude-code-action)** | 파일 10개, 27.9 KB (`auto` 5.7 KB/턴) | 서브에이전트 5개·커맨드 3개로 구조가 깔끔하지만(`0/25` dead links, `0/8` tool problems), 추적 결과 웹앱용 보안 체크리스트와 템플릿 잔여물(`android`/`ios` 라벨)이 남아 있었습니다. | [지도 열기](https://paper-lantern.github.io/harness-maze/claude-code-action/) |
| **[astral-sh/ruff](examples/ruff)** | 깊이 1 기준 18개 (`@AGENTS.md` 20.1 KB/턴) | 6개 스킬과 `.claude/settings.json` 훅은 정상 동작하지만, `triage-ty-issue/SKILL.md:83`의 `docs/reference/` 링크 2개가 실제로 빠져 있었습니다. | [지도 열기](https://paper-lantern.github.io/harness-maze/ruff/) |

## 측정 정확도

공개 지침 파일 23개(Next.js, PyTorch, VS Code, Deno, Airflow 등)에서 규칙 단위 300개를 무작위로 추출해 평가자가 하나씩 수동 라벨링한 데이터셋과 비교했습니다. 절반은 단어 목록 튜닝에 사용했고, 아래 수치는 튜닝에 쓰지 않은 나머지 절반(150개)으로 측정한 결과입니다.

| 방식 | 지시 F1 | 이유 정밀도 / 재현율 | '이유 없음' 비율 (기준: 80%) |
|---|---|---|---|
| v0.1 줄 단위 정규식 | 0.74 | 0.30 / 0.27 | 84% |
| 규칙 단위 + 단어 목록 | 0.89 | 0.67 / 0.78 | 75% |
| 표본 직접 판정 (`label.py`) | 판정 결과가 곧 기준 | | 모의 감사 400회 중 98%에서 95% 신뢰구간이 참값을 포함 (120개 판정 시 오차 폭 약 16%p) |

이 실험을 통해 두 가지를 확인했습니다. 첫째, 실제 지침 파일의 본문 중 3분의 1은 여러 줄에 걸친 규칙이므로, 줄 단위로만 읽으면 규칙과 이유가 분리됩니다. 둘째, 이유는 평범한 서술문으로 적히기 때문에 단순 키워드 목록만으로는 안정적으로 가려내기 어렵습니다. 별도의 `label.py` 판정 단계를 둔 이유입니다. 같은 단위를 `label.py` 분류 기준표와 함께 신규 에이전트 세션에 맡겼을 때 지시 F1 0.92~0.96으로 사람 라벨과 일치했고, 6회 모두 기준치 80%에서 3%p 이내로 수렴했습니다. 모델 간 일치도(카파) 역시 기준표 도입 전 0.74에서 도입 후 0.84로 높아졌습니다.

지식 공학에서 가져온 기법 3가지도 도입 전 같은 방식으로 검증했습니다. 라벨링용 분류 기준표는 효과가 검증되어 반영했고, 모순 탐색용 주제 키와 추적용 파일 그래프는 개선 효과가 없어 제외했습니다. 상세 검증 결과와 원자료는 [`eval/RESULTS.md`](eval/RESULTS.md)에 있습니다.

## 실제 에이전트 행동에 미치는 영향

통제된 시나리오에서 신규 에이전트 세션을 총 220회 실행해 본 소규모 실험 결과입니다.

- **규칙의 이유(근거):** 동일한 규칙 4개에 「~때문에」 형태의 근거를 넣은 버전과 뺀 버전을 비교했습니다. 규칙의 문면에는 걸리지만 근거에는 해당하지 않는 예외 상황에서, 근거가 없으면 90%가 규칙을 기계적으로 적용했고 근거가 있으면 62%로 줄었습니다. 대형 모델 둘은 근거에 맞는 판단 비율이 50%에서 81~88%로 뛰었지만, 소형 모델에서는 변화가 없었습니다.
- **규칙 충돌:** 에이전트는 무작위로 행동하지 않고, 충돌하는 두 규칙 중 더 보수적인 쪽을 우선 따랐습니다. 그 결과 소유자가 나중에 추가한 「기다리지 말고 선택해서 진행」 지침은 옛 규칙을 지우기 전까지 10회 중 9회 무시되었고, 옛 규칙을 삭제한 뒤에야 10회 모두 지켜졌습니다.
- **깨진 링크:** 스타일 가이드 링크가 깨져 있을 때는 10회 중 0회만 규칙을 찾았고 탐색에만 평균 5.3턴을 허비했습니다. 링크를 복구하자 10회 모두 평균 2.9턴 만에 규칙을 찾았습니다.

가상 시나리오에서 말로 보고된 판단을 조건당 10회씩 확인한 실험이므로 확정적 증명보다는 예비 검증으로 해석해야 합니다. 실험 방법, 전체 응답, 한계, 재현 절차는 [`eval/RESULTS.md`](eval/RESULTS.md)에 정리되어 있습니다.

## 개발 배경 (실제 감사 사례)

`harness-maze`의 접근법은 실제로 운영 중이던 하네스를 감사하면서 출발했습니다. 당시 v0.1 줄 단위 정규식으로 측정한 수치는 다음과 같습니다.

| 항목 | 측정값 |
|---|---|
| 본문 줄 수 | 2,380 |
| 지시 문장 | 955개 (그중 **66%가 이유 없음**) |
| 규칙 충돌 | 9건, 지침 공백 2곳 |
| 깨진 링크 | 420개 중 56개 |
| 첫 코드 수정 전 탐색 | **11단계, 약 107 KB** |
| 최다 중복 규칙 | 14곳에 중복 기재 |
| 무한 루프 | 1건 (매시간 깨어나지만 할 일이 없어 다시 멈추는 에이전트) |

개별 파일을 하나씩 열어 봤을 때는 전혀 보이지 않던 문제들이, 전체 지도로 펼쳐 놓자 한눈에 드러났습니다.

## 유사 도구와의 비교

지침 파일 린터들은 이 도구와 나란히 발전해 왔습니다. CI나 에디터 안에서 빠르게 문법을 점검할 때는 린터가 더 적합하며, `harness-maze`는 린터를 대체하려 하지 않습니다.

| 도구 | 강점 |
|---|---|
| [agnix](https://github.com/agent-sh/agnix) | 여러 에이전트의 `CLAUDE.md` · `AGENTS.md` · 스킬 · 훅 · MCP 형식 규칙 수백 개, 에디터 플러그인 · LSP · 자동 수정 지원 |
| [driftlint](https://github.com/alifurkangokce/driftlint) | 코드와 맞지 않게 된 지침 검출(없는 경로·명령, 용량 초과, 대응 파일 간 불일치), SARIF, PR diff 전용 검사, 기준선 비교 |
| [claude-md-doctor](https://github.com/agent-clinic/claude-md-doctor) | 크기·토큰 점검, 깨진 참조, 저장소 기준 수치 검증, 과거 세션 로그 기반 규칙 역추적 |

`harness-maze`가 여기에 더하는 핵심은 **실행 흐름 관점**입니다. 작업이 시작되는 경로마다 에이전트가 실제로 무엇을 읽는지, 두 규칙이 어디서 서로 다른 방향으로 끌어당기는지, 첫 실제 작업 전에 얼마나 많은 컨텍스트를 소모하는지, 그리고 워커와 `--sessions` 로그 오버레이를 통해 에이전트가 어디서 시간을 잃는지까지 함께 보여 줍니다. 반면 `--fail-on`, `--baseline` / `--fail-on-regression`, SARIF 출력, 「규칙은 코드에 대한 명제이며 시간이 지나면 낡는다」는 관점, 그리고 조용한 로딩·런타임 병목 진단(가려진 `AGENTS.md`, `globs:`/`paths:` 오용, 컨텍스트·스킬 한도, `@import` 깊이, 끊긴 `#heading` 앵커, MCP 설정 오류, 위험한 셸 권한, 서브에이전트 누락)은 위 도구들의 접근에서 영감을 받아 보강했습니다.

## 한계

- `label.py` 없이 1차 추정만 사용할 때는 단어 목록 기반으로 영어와 한국어만 판별합니다. 식별자 위주의 기술 표는 `en`으로 유지하고, 목록 밖 라틴 계열 문서는 `es`·`fr`·`de`·`pt`·`it`·`latin-other`로 분류해 `unjudged` 상세 목록으로 표시하므로 `label.py`로 이어서 판정할 수 있습니다. 세부 끝자리 수치보다는 전체 경향을 보는 용도로 쓰는 것이 좋습니다.
- 추정 토큰(`est_tokens`)은 모델 전용 BPE 토크나이저가 아니라 CJK 문자 비중을 반영한 경량 휴리스틱 계산값입니다.
- 위 정확도 평가는 단일 평가자가 영어 공개 파일만 판정한 결과이며, 한국어 단어 목록은 비공개 하네스로 다듬어 공개 평가 세트에는 포함되어 있지 않습니다. 행동 실험은 소규모이며 무한 루프와 읽기 비용 변수는 포함하지 않았고, 추적기 간 일치도는 두 개의 하네스에서만 측정했습니다.
- 읽는 용량(KB)은 하한선입니다. 중복 파일은 한 번만 계산하며 도구 출력과 대화 로그는 포함하지 않습니다.
- 도구 추적은 규칙 본문, `.claude/settings.json` · `.gemini/settings.json` 훅 명령, 스크립트 소스 코드만 정적 분석하며 실제로 스크립트를 실행하지 않습니다.
- `--sessions`는 세션 로그(`.jsonl`/`.json`)의 `Read`/`View`/`Open`/`read_file` 호출과 `reads` 요약을 파싱합니다. 스키마가 다른 커스텀 로그 래퍼는 형식을 변환한 뒤 전달해야 합니다.
- 줄 번호 참조는 `:120`, `line 120`, `120줄`, `120행` 형식을 인식하며, 작업 영역 비교는 git 이력과 코드 파일만 대상으로 삼습니다.
- 실행 흐름 분석은 사람이나 에이전트의 해석 결과를 원문 인용과 함께 검증할 수 있게 구조화한 것입니다.

## 저장소 구성

```
pyproject.toml           무의존성 패키지 메타데이터 + `harness-maze` CLI
action.yml               PR 코멘트 · SARIF · 회귀 게이트용 GitHub Action
.github/workflows/       CI 매트릭스 · GitHub Pages 배포 · 태그 릴리즈 워크플로
CLAUDE.md / AGENTS.md    저장소 운영 규칙 및 버전 동기화 기준 (자체 감사 대상)
harness_maze/            표준 스크립트로 연결되는 통합 CLI
.claude-plugin/          Claude Code 플러그인 · 마켓플레이스 매니페스트
skills/harness-maze/     SKILL.md, references/, 표준 라이브러리 전용 scripts/
examples/                tiny-shop, vscode, n8n, claude-code-action, ruff
docs/                    GitHub Pages 갤러리, 데모 GIF/PNG, og-card.png
eval/                    공개 골드 라벨, 평가 스크립트, 실험 원자료
tests/                   python3 -m unittest discover tests
```

## 크레딧

플러그인 및 마켓플레이스 구성은 [Claude Code 플러그인 문서](https://code.claude.com/docs/en/plugin-marketplaces)를 따르고, 스킬 형식은 Anthropic의 Agent Skills(`SKILL.md`) 규격을 따릅니다.

## 라이선스

[MIT](LICENSE)

## 만든 사람

**PaperLantern** — AI 에이전트와 함께 매일 게임을 만드는 개발자입니다. 문의: paperstudio2077@gmail.com

[English README](README.md)
