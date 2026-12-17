# harness-maze

**CLAUDE.md는 프로그램이다. 프로그램처럼 읽자.**

[![라이브 데모](https://img.shields.io/badge/demo-live_gallery-2f6f5e)](https://paper-lantern.github.io/harness-maze/)
[![Release](https://img.shields.io/github/v/release/Paper-Lantern/harness-maze)](https://github.com/Paper-Lantern/harness-maze/releases)
[![CI](https://github.com/Paper-Lantern/harness-maze/actions/workflows/ci.yml/badge.svg)](https://github.com/Paper-Lantern/harness-maze/actions/workflows/ci.yml)
![Python 3.9+ Zero Dependencies](https://img.shields.io/badge/python-3.9%2B%20·%20zero%20deps-1d1d1b)
[![License: MIT](https://img.shields.io/badge/license-MIT-6b6a64)](LICENSE)

에이전트는 지침 파일(`CLAUDE.md`, `AGENTS.md`, `.claude/rules`, 스킬, 훅, Cursor 규칙)로 움직인다. 이 파일들은 사고가 날 때마다 한 줄씩 늘어나고, 몇 달 지나면 일이 시작될 때 에이전트가 실제로 무엇을 읽고 어디서 두 규칙이 충돌하는지 아무도 말하지 못한다. `harness-maze`는 이 파일들을 **데이터**와 **알고리즘** 두 가지로 읽어 한 장의 자급자족 HTML 지도로 그린다.

**라이브 인터랙티브 지도:** [갤러리](https://paper-lantern.github.io/harness-maze/) · [tiny-shop](https://paper-lantern.github.io/harness-maze/tiny-shop/) · [microsoft/vscode](https://paper-lantern.github.io/harness-maze/vscode/) · [n8n-io/n8n](https://paper-lantern.github.io/harness-maze/n8n/) · [claude-code-action](https://paper-lantern.github.io/harness-maze/claude-code-action/) · [astral-sh/ruff](https://paper-lantern.github.io/harness-maze/ruff/)

![예시 하네스의 미로를 걷는 세 에이전트: 둘은 막다른 길로 들어가고, 셋 모두 출구 앞에서 멈춘다](docs/demo.gif)

*예시 하네스가 실제로 도는 모습. 작은, 중간, 큰 모델에게 같은 티켓을 주고 걷게 했다. 선은 지나간 길, 점선으로 꺾인 곳은 시간을 잃은 곳, 네모는 멈춘 곳이다.*

## 10초 만에 돌려 보기

외부 의존성이 전혀 없다(Python 3.9+ 표준 라이브러리 전용). 아무 레포 루트에서:

```bash
uvx --from git+https://github.com/Paper-Lantern/harness-maze harness-maze . --open
```

또는 설치 후 실행:

```bash
pip install git+https://github.com/Paper-Lantern/harness-maze
harness-maze . --open
```

`flows.json`이 없어도 `harness-maze .`만 실행하면 모든 레이어, `@import`, 마크다운 링크, 매 턴 컨텍스트 비용(KB·추정 토큰), 끊긴 링크, 훅 명령, 고장 난 도구를 한눈에 보는 **정적 읽기 지도(Static Reading Map)**를 바로 그려 준다. **실행 미로·모순·고리·모델별 워커**까지 그리려면 아래 에이전트 스킬을 쓴다.

### AI 코딩 에이전트와 쓰기

**Claude Code 플러그인:**
```
/plugin marketplace add Paper-Lantern/harness-maze
/plugin install harness-maze@harness-maze
```
그다음 **「이 레포의 하네스를 지도로 그려 줘」**라고 하면 된다.

**Cursor / Codex / Gemini CLI:** `skills/harness-maze/` 폴더를 에이전트 스킬 디렉터리(`.cursor/skills/`, `.agents/skills/`, `.gemini/skills/`)에 넣으면 그대로 쓸 수 있다.

### GitHub Actions / CI에서 쓰기

```yaml
- uses: Paper-Lantern/harness-maze@main
  with:
    baseline: .harness-maze-baseline.json
    fail-on-regression: dead_links,tool_problems,bottlenecks_high
    sarif-file: harness-maze.sarif
    comment-pr: 'true'
```

CLI 직접 실행:

```bash
harness-maze scan . --format markdown --baseline old-audit.json --fail-on-regression dead_links
harness-maze scan . --format sarif > harness-maze.sarif
harness-maze . --sessions ~/.claude/projects --open
```

`harness-maze init`으로 `.harness-maze.json` 초안을 만들 수 있습니다. `ignore_links`와 `ignore_tools`는 단순 글롭뿐 아니라 사유(`why`)가 담긴 조건부 규칙 객체를 지원하며, `"thresholds"`로 팀 기준(`auto_lines`, `entry_router_lines`, `skill_total_chars` 등)을 조정할 수 있습니다. 여러 루트를 함께 스캔하면 각 루트의 `.harness-maze.json`을 자동으로 병합합니다.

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

문서 안의 의도된 예시는 `<!-- harness-maze-ignore -->` 주석으로 해당 줄, 바로 다음 줄, 또는 코드 블록 단위로 건너뛸 수 있습니다. `--markdown-out` · `--sarif-out`을 `-o audit.json`과 함께 주면 한 번의 스캔으로 모든 리포트를 동시에 생성합니다.

![작은 예시 하네스의 harness-maze 지도](docs/demo.png)

*[`examples/tiny-shop`](examples/tiny-shop)의 예시 하네스: 파일 10개, 4 KB. 지시의 85%가 이유를 말하지 않고, 서로 어긋나는 규칙이 세 쌍(그중 하나는 레포 밖에 있는 플랫폼 지침과 부딪친다), 파일 링크 12개 중 4개가 끊겼고, 규칙이 부르는 도구 6개 중 5개가 없거나 고장 났고, 같은 일을 하는 스크립트가 둘이며, 매시 깨우는 감시자가 에이전트를 출구 없는 고리로 돌린다. [인터랙티브 지도 열기](https://paper-lantern.github.io/harness-maze/tiny-shop/)*

## 무엇을 재나

| 숫자 | 왜 중요한가 |
|---|---|
| **매 턴 컨텍스트 세금 (`auto`)** | 작업이 시작되기도 전에 매 턴 자동으로 붙는 용량(KB와 CJK 보정 추정 토큰). |
| **이유 없는 지시** | 이유가 없는 규칙은 지키거나 어기는 것밖에 못 한다. 언제 적용되는지 몰라 지나치게 적용하거나, 더 급해 보이는 규칙이 나오면 버린다. |
| **모순** | 같은 상황에 두 파일이 두 가지 행동을 시킨다. 대개 지우지 않은 옛 규칙이다. 에이전트는 둘 중 더 조심스러운 쪽을 따르는 편이라, 주인이 나중에 정한 결정이 조용히 지고 겉으로는 아무 문제도 보이지 않는다. |
| **첫 작업 전 단계 · 읽는 양** | 모든 일에 붙는 읽기 세금. 긴 길 끝의 규칙은 가장 덜 읽힌다. |
| **걷기 시험** | 추적한 길마다, 맥락 없는 에이전트가 입구 파일과 스스로 연 파일 둘만으로 어디서 일할지 아는가, 한 걸음에 약 8k 토큰을 넘게 읽지 않는가. ICM(Interpretable Context Methodology)에서 가져왔다. |
| **끊긴 링크** | 찾느라 비용을 쓰거나, 그 뒤의 규칙을 조용히 잃는다. |
| **출구 없는 고리** | 깨움 → 할 일 없음 → 메모 → 멈춤 → 깨움. 끝없이 실행을 태운다. |
| **반복** | 다섯 파일에 복사한 규칙은 한 곳만 고쳐진다. 다음 모순이 거기서 나온다. |
| **문제 있는 도구 · 훅** | 규칙이나 `.claude/settings.json` 훅이 「`scripts/x.sh --fast`를 돌려라」고 할 때, 스크립트가 없거나 그 옵션이 소스에 없거나 읽는 데이터 파일이 없거나 낡았으면 에이전트는 벽에 부딪친다. |
| **한 가지 일에 도구 둘** | 문서 두 곳이 같은 일에 서로 다른 스크립트를 가리킨다. 에이전트는 먼저 읽은 문서를 따르고, 두 스크립트는 점점 달라진다. |
| **옮겨 간 줄 번호** | 「가드는 `app.py` 120줄 근처」. 규칙이 가리키는 줄마다 그 줄이 아직 있는지, 규칙을 쓴 뒤 그 파일이 몇 번 바뀌었는지 본다. |
| **일하는 곳과 규칙이 가리키는 곳** | 최근 30일 코드 폴더별 커밋과, 규칙이 그 폴더나 그 안의 파일을 부르는 횟수를 맞대 본다. 팀이 한창 일하는 폴더를 하네스가 거의 부르지 않으면 대개 지도가 옛 시스템을 그리고 있다. |
| **조용한 미로 병목** | 에러 없이 규칙이 증발하는 구성 버그: `CLAUDE.md`/`CLAUDE.local.md`에 가려진 `AGENTS.md`, 잘못된 스코프 키(`.claude/rules/`의 `globs:`), 매칭 0건 글롭, 200줄·25 KB(`MEMORY.md`)·32 KB(`AGENTS.md`) 로딩 한계, 스킬 설명 한도(`1,536` / `15,000`자), `@import` 깊이 4 초과·순환, 끊긴 `#heading` 앵커, 강조어 포화, MCP 설정 오류·하드코딩 토큰(`mcp_config`), 위험한 셸 허용 규칙(`unsafe_permission`), 서브에이전트 정의 누락(`agent_definition`), 그리고 ICM에서 가져온 길 안내 점검 둘: 위아래 파일이 서로를 가리키는 되돌림 링크, 다른 파일로 안내하면서도 본문이 60줄을 넘는 입구 파일. |
| **실제 세션 사용량** | 선택 옵션 `--sessions PATH`로 `.jsonl`/`.json` 세션 로그를 겹쳐, 실제 읽힘 여부·행동 신호(`repeated_reads`, `blind_retry`, `tool_failure_chain`)·지침과 연결된 실패 명령을 한눈에 확인합니다. |

## 어떻게 동작하나

```
scan.py   ──►  audit.json  ──►  label.py  ─┐
                  (guess)       (a reader   ├──►  render.py  ──►  maze.html
                                 judges)    │
you/agent ──────────────────►  flows.json  ─┘
```

1. **`scan.py`** (`harness-maze scan`): 낱말의 뜻을 몰라도 되는 구조적 검사를 맡는다. Claude Code, Codex, Cursor, Gemini CLI, Copilot, Windsurf의 지침 파일(`.cursor/agents/*.md` 포함)을 층(`auto`, `path`, `skill`, `read`, `memory`)으로 나눠 찾고, `@import`와 링크를 따라가며(`--follow-depth`, 기본 3), `.claude/settings.json` · `.gemini/settings.json` 훅 명령, `.mcp.json` · 권한 · 서브에이전트 정의(`bottlenecks.py`), 도구 · 줄 번호 · git 커밋 집중도를 점검하고 깨진 링크의 근접 경로(`hint`)와 `--baseline` 증감을 계산한다. 지시/이유는 [`lexicon.json`](skills/harness-maze/scripts/lexicon.json)(영어·한국어)으로 1차 짐작만 하며, 영어 기술 표·식별자 목록은 `en`으로 유지하고 목록 밖 언어(`es`, `fr`, `de`, `pt`, `it`, `ja`, `zh`, `latin-other`)는 언어·파일·샘플 단위로 묶어 *판정 안 됨*으로 알린다.
2. **`label.py`** (`harness-maze label`): 1차 짐작을 읽는 쪽(사람이나 에이전트)의 판정(`rule`, `fact`, `pointer`, `data`, `other`, 그리고 이유 유무)으로 바꾼다. 150개까지는 전수 판정, 그 이상은 층화 표본과 95% 신뢰구간을 계산하며 `--reuse`와 코헨 카파(`agree`)를 지원한다.
3. **`flows.json`**: 알고리즘 보기다. 시작점마다 첫 실제 작업까지 단계(`read`, `branch`, `act`, `conflict`, `dead`, `ambig`, `first`)를 추적하고 모순을 원문 인용하며, 선택적으로 모델별 워커를 보낸다([`flows-format.md`](skills/harness-maze/references/flows-format.md)).
4. **`sessions.py`** (`--sessions PATH`): `.jsonl`/`.json` 세션 로그를 겹쳐 실제 읽기 횟수, 미사용 파일, 결정론적 행동 신호(`repeated_reads`, `blind_retry`, `tool_failure_chain`), 지침 파일과 연결된 실패 명령을 HTML 지도와 Markdown 요약에 더해 준다.
5. **`render.py`** (`harness-maze render`): 흐름의 파일과 모순 인용을 `audit.json`과 대조해 검증한 뒤, 항목 클릭 시 지도/단계 바로 이동(1클릭 드릴다운), 정적 지도 검색·15% 흐림 필터, 워커 우회 요약표(Detour Inventory), 라이트/다크 전환, 워커 경로 포커스, URL 딥링크, SVG 및 라이트 배경 2× PNG 저장, Markdown 요약을 담은 단일 `maze.html`을 쓴다.
6. **`compare.py`** (`harness-maze compare`): 두 결과 사이의 변화가 하네스 탓인지 도구 탓인지 가르고, `--git REPO OLD_REF NEW_REF`로 두 커밋을 현재 도구로 다시 훑어 비교한다.

`examples/tiny-shop` 예제를 바이트 단위까지 동일하게 다시 만들려면:

```bash
cd examples/tiny-shop
S=../../skills/harness-maze/scripts
python3 $S/scan.py harness --include 'docs/*.md:read' --concepts concepts.json \
  --external platform=platform.md --dates off -o audit.json
python3 $S/label.py apply audit.json labels.json
python3 $S/render.py audit.json flows.json -o maze.html
```

스킬은 재기만 하고 고치지 않는다. 각 발견이 보통 무엇을 뜻하는지는 [`reading-the-map.md`](skills/harness-maze/references/reading-the-map.md)에 정리돼 있다.

## 공개 OSS 사례

아래 다섯 개 인터랙티브 지도는 모두 v0.12.0 뷰어(항목 1클릭 드릴다운, 라이트 배경 `2× PNG` 저장, `tiny-shop` 워커 우회 요약표 포함)로 최신화했습니다.

| 하네스 | 규모 | 지도가 드러낸 것 | 인터랙티브 지도 |
|---|---|---|---|
| **[tiny-shop](examples/tiny-shop)** | 파일 10개, 4 KB (입구 3 · 워커 9) | 심어 둔 함정: 이유 없음 85%, 모순 3쌍(외부 플랫폼 포함), 끊긴 링크 4, 고장 난 도구 5, 고리 1, 단계별 워커 우회 요약표. | [지도 열기](https://paper-lantern.github.io/harness-maze/tiny-shop/) |
| **[microsoft/vscode](examples/vscode)** | 파일 108개, 1.87 MB (`auto` 16.4 KB/턴) | 원문 인용 모순 1쌍(`copilot-instructions.md:101` JSDoc 필수 vs `coding-guidelines:31` 주석 없음 기본), 쌍둥이 규칙 중복 27쌍, 없는 `pnpm run lint`/`test-build-scripts`, `agentHost` 죽은 경로 포착. | [지도 열기](https://paper-lantern.github.io/harness-maze/vscode/) |
| **[n8n-io/n8n](examples/n8n)** | 파일 182개, 1.96 MB (`auto` 24.7 KB/턴) | 10,036개 단위, 중복 89쌍, 도구 갈라짐 6건(`scripts/instance-seeding/AGENTS.md` 안의 낡은 정리 경로 `bin/seedInstance/seedInstance.mjs` 포함). | [지도 열기](https://paper-lantern.github.io/harness-maze/n8n/) |
| **[anthropics/claude-code-action](examples/claude-code-action)** | 파일 10개, 27.9 KB (`auto` 5.7 KB/턴) | 서브에이전트 5개·커맨드 3개로 짜임새가 좋으나(`0/25` dead links, `0/8` tool problems), 추적 결과 웹앱용 보안 체크리스트와 템플릿 잔여물(`android`/`ios` 라벨)이 보였다. | [지도 열기](https://paper-lantern.github.io/harness-maze/claude-code-action/) |
| **[astral-sh/ruff](examples/ruff)** | 깊이 1 기준 18개 (`@AGENTS.md` 20.1 KB/턴) | 6개 스킬과 `.claude/settings.json` 훅은 정상이나, `triage-ty-issue/SKILL.md:83`의 `docs/reference/` 링크 둘이 실제로 빠져 있다. | [지도 열기](https://paper-lantern.github.io/harness-maze/ruff/) |

## 얼마나 정확하게 재나

공개된 지침 파일 23개(Next.js, PyTorch, VS Code, Deno, Airflow 등)에서 규칙 단위 300개를 무작위로 뽑아 한 사람이 하나씩 판정한 것과 견줬다. 절반은 단어 목록을 다듬는 데 썼고, 아래 숫자는 쓰지 않은 나머지 절반의 것이다.

| | 지시 F1 | 이유 정밀도 / 재현율 | 「이유 없음」 비율(읽은 값 80%) |
|---|---|---|---|
| v0.1 줄 단위 정규식 | 0.74 | 0.30 / 0.27 | 84% |
| 규칙 단위 + 단어 목록 | 0.89 | 0.67 / 0.78 | 75% |
| 표본을 읽어 판정(`label.py`) | 읽는 쪽이 곧 기준 | | 모의 점검 400번 중 98%에서 95% 구간이 참값을 담음. 120개 판정 시 폭 약 16%p |

여기서 두 가지가 드러났다. 실제 파일에서는 내용 줄의 3분의 1이 여러 줄에 걸친 규칙 안에 있어서, 줄 단위로 읽으면 규칙과 이유가 갈라진다. 그리고 이유는 평범한 문장으로 쓰이기 때문에 어떤 단어 목록으로도 안정적으로 찾지 못한다. 읽어서 판정하는 길을 둔 까닭이다. 같은 단위를 `label.py`의 기준표와 함께 새 에이전트들에게 맡겼더니 지시 F1 0.92~0.96으로 이 라벨과 맞았고, 여섯 번 모두 80%에서 3%p 안쪽이었다. 서로 다른 모델끼리의 일치도(카파)는 0.84로, 기준표를 넣기 전 0.74보다 높다.

지식 공학에서 온 생각 셋도 넣기 전에 같은 방식으로 시험했다. 라벨링용 분류 기준표는 효과가 있어 넣었고(위의 기준표), 모순을 찾기 위한 주제 키와 흐름 추적을 위한 파일 그래프는 나아지는 것이 없어 넣지 않았다. 시험과 원자료는 [`eval/RESULTS.md`](eval/RESULTS.md)에 있다.

## 에이전트에게 실제로 차이가 나는가

꾸민 상황에서 새 에이전트 세션을 220번 돌린 작은 실험이다.

- **이유.** 같은 규칙 넷을 「~때문에」가 있는 판과 없는 판으로 줬다. 규칙의 글자에는 걸리지만 이유에는 해당하지 않는 경우, 이유가 없으면 90%가 규칙을 그대로 적용했고 이유가 있으면 62%였다. 큰 모델 둘은 이유에 맞는 판단이 50%에서 81~88%로 올랐고, 작은 모델은 그대로였다.
- **모순.** 에이전트는 아무렇게나 움직이지 않았다. 부딪치는 두 규칙 중 대개 더 조심스러운 쪽을 따랐다. 그래서 주인이 나중에 정한 「기다리지 말고 골라서 진행」은 옛 규칙을 지우기 전까지 10번 중 9번 졌다. 정리한 뒤에는 10번 모두 따랐다.
- **끊긴 링크.** 문체 문서가 없을 때는 10번 중 0번 규칙을 찾았고 찾느라 5.3턴을 썼다. 링크를 고치자 10번 모두 2.9턴에 찾았다.

꾸민 상황에서 말로 밝힌 판단이고 칸마다 10번뿐이라, 증명이 아니라 첫 확인으로 읽어야 한다. 방법 · 모든 답변 · 한계 · 다시 돌리는 법: [`eval/RESULTS.md`](eval/RESULTS.md).

## 현장 기록

이 방법은 실제로 쓰이던 하네스를 점검하다 나왔다. 그 숫자(v0.1 줄 단위 정규식으로 잰 값):

| | |
|---|---|
| 내용 줄 | 2,380 |
| 지시 | 955, 그중 **66%가 이유 없음** |
| 모순 | 9, 규칙이 아무 말도 하지 않는 곳 2 |
| 끊긴 링크 | 420개 중 56 |
| 첫 코드 수정 전 | **11단계, 약 107 KB** |
| 가장 많이 반복된 규칙 | 14곳 |
| 출구 없는 고리 | 1: 매시 깨워지고, 할 일이 없어 다시 멈추는 에이전트 |

어느 파일 하나만 봐서는 하나도 보이지 않았다. 지도에서는 모두 바로 보였다.

## 비슷한 도구

지침 파일 린터는 이 도구와 나란히 자랐다. CI나 편집기에서 빠르게 검사하려면 그쪽이 낫고, harness-maze는 그 자리를 대신하려 하지 않는다.

| | 잘하는 것 |
|---|---|
| [agnix](https://github.com/agent-sh/agnix) | 여러 에이전트의 CLAUDE.md · AGENTS.md · 스킬 · 훅 · MCP 형식 규칙 수백 개, 편집기 플러그인 · LSP · 자동 고침 |
| [driftlint](https://github.com/alifurkangokce/driftlint) | 코드가 더는 뒷받침하지 않는 주장: 없는 경로 · 명령, 크기 한도, 쌍둥이 파일의 어긋남. SARIF, PR 차이만 보기, 기준선 |
| [claude-md-doctor](https://github.com/agent-clinic/claude-md-doctor) | 크기 · 토큰 점검, 끊긴 참조, 레포와 맞대 보는 셀 수 있는 주장, 지난 세션으로 규칙 되짚기 |

harness-maze가 더하는 것은 알고리즘 보기다. 일이 시작되는 길마다 에이전트가 실제로 무엇을 읽는지, 어디서 두 규칙이 반대로 당기는지, 첫 실제 작업 전에 얼마나 읽는지, 그리고 워커와 `--sessions` 로그 오버레이로 에이전트가 실제로 어디를 읽고 헤매는지 보여 준다. 이 도구들에서 `--fail-on`, `--baseline` / `--fail-on-regression`, SARIF 출력, 「규칙은 코드에 대한 주장이고 낡을 수 있다」는 생각과 함께, 조용한 로딩·런타임 병목 진단(가려진 `AGENTS.md`, `globs:`/`paths:` 오용, 컨텍스트·스킬 한도, `@import` 깊이, 끊긴 `#heading` 앵커, MCP 설정 오류, 위험한 셸 권한, 서브에이전트 누락)을 가져와 보강했다.

## 한계

- `label.py` 없이 보는 지시/이유는 단어 목록의 짐작이고 영어와 한국어만 지원한다. 식별자·기술 표는 `en`으로 유지하고, 그 밖의 긴 라틴 문자는 `es`·`fr`·`de`·`pt`·`it`·`latin-other`로 구분해 `unjudged` 상세 목록으로 보여 주므로 `label.py`로 판정할 수 있다. 끝자리보다 방향을 믿자.
- 추정 토큰(`est_tokens`)은 모델 토크나이저가 아니라 CJK 비중을 고려한 휴리스틱 계산이다.
- 위 평가는 판정한 사람이 하나고 영어 공개 파일뿐이다. 한국어 목록은 비공개 하네스로 다듬었고 공개 평가 묶음에는 없다.
- 읽는 양은 하한이다. 파일은 한 번만 세고 도구 출력과 대화는 넣지 않는다.
- 도구 추적은 규칙 본문, `.claude/settings.json` · `.gemini/settings.json` 훅 명령, 스크립트 소스만 읽으며 실행하지 않는다.
- `--sessions`는 세션 로그(`.jsonl`/`.json`)의 `Read`/`View`/`Open`/`read_file` 호출과 `reads` 요약을 읽는다. 다른 형식의 로그 래퍼는 변환 후 넘겨야 한다.
- 줄 번호는 `:120`, `line 120`, `120줄`, `120행` 형식을 찾는다. 일하는 곳 비교는 git 이력과 코드 파일만 본다.
- 알고리즘 보기는 사람(또는 에이전트)의 읽기를 원문 인용으로 확인할 수 있게 만든 것이다.

## 구성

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

플러그인과 마켓플레이스 구성은 [Claude Code 플러그인 문서](https://code.claude.com/docs/en/plugin-marketplaces)를 따르고, 스킬 형식은 Anthropic의 Agent Skills(`SKILL.md`)를 따른다.

## 라이선스

[MIT](LICENSE)

## 만든 사람

**PaperLantern**. AI 에이전트와 매일 게임을 만드는 개발자. 연락: paperstudio2077@gmail.com

[English README](README.md)
