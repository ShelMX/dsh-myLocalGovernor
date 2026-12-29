# Qwen4 bake-off: три конфигурации — один победитель

**Статус:** v1.0.2, часть плана; ожидает утверждения. **Не является разрешением** скачивать/устанавливать модели и рантаймы, запускать окна или менять профиль/сервисы/launchd.

<!-- block:begin id="bakeoff.scope" -->
## 1. Суть и рамка

**Связи:** [навигатор](local-llm-master-plan.md) · [03-engines-models](local-llm/03-engines-models.md) · [decision-log](decision-log.md) · [T-08](measurement-protocol.md) · T-04a · [research v3.2](research-mac-24gb-v3.md) · [model matrix](../bench/model-matrix-2026-12-28.csv).
**Решение пользователя [Р]:** «прогнать два новых квена, сравнить с текущим и выбрать один лучший. оставим один квен из трех»; «давай дополняй свой план решением по тесту моделей».

- Сравниваются **три конфигурации одной модели** Qwen4-35B-A3B: E1a текущая, E1b GSQ-RCO IQ3_XXS + Strata-Metal, E1c LiteRT Q3. Это **не новые семейства**.
- Baseline — установленная E1a. Strata-Metal и LiteRT-LM **не установлены**, веса/рантаймы не скачаны.
- Остаётся **ровно одна**; если новая не проходит/регрессирует — текущая. **Muse остаётся дефолтом**, пока пользователь не решит иначе.
- Одна тяжёлая модель; каждое скачивание/окно — отдельное «да»; удаление/архив — отдельное «да» после решения. Ничего не скачивалось и не удалялось.
<!-- block:end id="bakeoff.scope" -->

<!-- block:begin id="bakeoff.variants" -->
## 2. Три конфигурации

| | E1a текущая | E1b Strata | E1c LiteRT |
|---|---|---|---|
| Сборка/рантайм | UD-IQ2_S + Engram IQ4_NL lazy; llama.cpp/llama-swap | GSQ-RCO IQ3_XXS + PLE-Q4 на SSD; Strata-Metal t1/t3; сторонний | Q3 (~3,4 bpw); Google LiteRT-LM; один файл |
| Диск | ~24 GiB [Ф] | ~26,2 GiB + 12–16 GiB SSD-кэш для 512K/1M [Г] | 24,9 GB [Г] |
| Память | 262K q8 KV работает; 320K/512K нестабильны [Ф] | @256K: 10,4 GB (≈9,7 GiB) arena + 1,51 GiB KV [Г] | 14,1 GiB GPU [Г] |
| Контекст/заявки | 262K; ~19 tok/s [Ф] | 1M заявлен; 93 tok/s @256K, 1M 44,6 @40K, 512K NIAH 3/3 t3 [Г] | 256K default/1M max; M5 Max 54,4 tok/s @256K; MTP нет [Г] |
| Качество | точного индекса E1a нет; GSQ IQ2_S 51,35 — другая сборка [Г] | OpenEvals 60,65; Muse 71,2 — ниже, не quality-апгрейд | независимой оценки именно LiteRT Q3 нет |
<!-- block:end id="bakeoff.variants" -->

<!-- block:begin id="bakeoff.memory" -->
## 3. Память, контекст, допуск

- **Metal 17,76 GiB** (18186,2 MiB) [Ф]; одна тяжёлая; swap/free — под guard.
- **4K/32K/262K обязательны**; 512K/1M — exploratory/claim-verification (Strata 512K/1M; LiteRT 1M); verified/not verified; только verified max context — в scoring; unverified не рекламировать.
- `metal_margin=1 GiB` — стартовый default, не жёсткий потолок; Muse (~17,3 GiB @262K q8 [Г], известна рабочей [Ф]) и E1a — calibration evidence; `usable=16,76`; E1-H готовит evidence/рекомендацию; **изменение margin/исключения — только AP-09**; новые конфигурации fail-closed до AP-09.
- **Flint (E2):** текущая оценка ~16,9 GiB @256K q4 [Г] выше 16,76; 256K fail-closed; fallback на ближайший режим — после замера и отдельного «да» (AP-09); 128K не дефолт.
- Strata arena — 10,4 **GB** (≈9,7 GiB), не GiB; 16 GiB кэш — верхняя оценка [Г]; проверить после установки.
<!-- block:end id="bakeoff.memory" -->

<!-- block:begin id="bakeoff.harness" -->
## 4. E1-H, окна и дизайн измерения

- **E1-H — до любых E1b/E1c окон:** T-08/`measure_guard.py` сейчас не покрывают Strata/LiteRT. Расширить: процессы/порты/PID-PGID, атрибуция RSS/Metal, one-heavy между всеми движками, stop/cleanup, self-test; **evidence/рекомендация по margin, не изменение**; **AP-09 — зависимость E1-H и E1b/E1c**; E1a может идти на существующем guard.
- Без pass E1-H и AP-09 окна E1b/E1c не открывать; каждое окно — отдельное «да», карточка, guard, stop, cleanup.
- 2 с sampling; один harness/seed/temperature/max_tokens; порядок E1a → E1b → E1c; baseline E1a заново в том же окне.
- Stop T-08: swap +1 GiB, free RAM <1 GiB, pressure, load >600 с; плюс OOM/peak Metal >17,76 GiB. Cleanup: только своя выгрузка; проверить `/running`/`/api/ps`/`lms ps`, PID, RAM/swap; proof.
- Замеры: resident/RSS/swap/Metal, KV, load/TTFT/prefill/decode, стабильность, tool/needle/coding/agent; vision — только если заявлен. Независимые цифры отдельно от вендорских; 51,35 — ориентир по другой сборке, не E1a.
<!-- block:end id="bakeoff.harness" -->

<!-- block:begin id="bakeoff.matrix" -->
## 5. Матрица решения (pre-registered)

**Владелец:** tester/verifier recommend → **lead signs** → **пользователь AP-08**; если AP-08 не получен — текущая. Удаление/архив — AP-04.

### 5.1. Жёсткие gates (все обязательны)

| Gate | Условие |
|---|---|
| G1 одна тяжёлая | нет второго heavy-процесса/модели во всех движках |
| G2 память/стабильность | нет OOM, stop T-08, forced kill; peak Metal ≤17,76 GiB |
| G3 контекст | 4K/32K/262K — успешные прогоны; 512K/1M — не gate |
| G4 retrieval | `NEEDLE-01..03` — 3/3 точных ответа |
| G5 tool | `TOOL-01..03` — 3/3 валидных вызова и верный результат |
| G6 vision (если заявлен) | `VIS-01..02` — 2/2; не заявлен — N/A; заявил и провалил — не допускается |
| G7 cleanup | своя выгрузка, пустые `/running`/`/api/ps`/`lms ps`, нет orphan, swap/free к baseline, чужие не убиты |
| G8 runtime/license | stop/cleanup документирован и работает; лицензия допускает локальное использование |

### 5.2. Fixtures, судья, повторы

- **Base 12:** `CODE-01..02` (2) + `AGENT-01..02` (2) + `NEEDLE-01..03` (3) + `TOOL-01..03` (3) + `FMT-01..02` (2). **VIS-01..02** — только gate G6 и отдельный отчёт, **не входят в base 12/quality score**. `PERF-4K/32K/262K`; exploratory `PERF-512K/1M`.
- **Judge:** независимый verifier (не оператор/автор); task-level 0/1; anchors: CODE — тесты/результат без правки; AGENT — финальное состояние/валидные tool calls без цикла; NEEDLE — точный ключ; TOOL — валидные аргументы/результат; FMT — формат; VIS — требуемая деталь. **No self-judging.**
- **Повторы/seed:** performance — 2 реп/median (третий при разбросе >10%); quality — 1 прогон/задача с seed; quality `temperature=0`, `seed=42`, `max_tokens=4096` (NEEDLE 1024; TOOL/VIS 2048); performance `temperature=0`, `seed=42`, `max_tokens=512`; промпты фиксированы; seed не поддержан — записать.

### 5.3. Веса, оценки и пороги

| Категория | Вес | Оценка 0–100 | Порог |
|---|---|---|---|
| Quality | 35 | `100 × passed/12` (base 12; VIS отдельно) | ≥50 и ≥ current−5 |
| Speed | 25 | `100 × (0.45·min(D,2)+0.35·min(P,2)+0.20·min(T,2))/2`; D=decode_c/current, P=prefill_c/current, T=TTFT_current/TTFT_c; current=50 | ≥45 и D,P,T ≥0,90 |
| Verified max context | 15 | 262K=70; 512K=85; 1M=100; только verified | ≥70 |
| Peak memory | 10 | ≤14 GiB=100; ≤15=90; ≤16=80; ≤17=70; ≤17,76=60; >17,76=fail | ≤17,76 GiB |
| Operational reliability | 15 | 5×20: load 2/2; unload/cleanup; без ошибок/ретраев на 262K; stop/PID/PGID; лицензия | ≥80 |

`Total = Σ(вес × оценка)/100`. **Tie/clear advantage:** кандидат побеждает только при `Total ≥ current + 5` и всех gates; иначе остаётся текущая. **Muse** — дефолт; Qwen-победитель — отдельная роль; авто-замены/тихой экспозиции нет.
<!-- block:end id="bakeoff.matrix" -->

<!-- block:begin id="bakeoff.decision" -->
## 6. Решение и approvals

- Остаётся одна; новая не прошла — текущая; при близком результате — текущая (tie +5). Победитель — отдельная конфигурация, не автоматический дефолт.
- **AP-08** — утверждение победителя пользователем; **AP-09** — изменение margin/исключения или 128K/ближайший режим Flint; **AP-01/AP-02/AP-03** — скачивание/установка и окна; **AP-04** — удаление/архив проигравших; **AP-07** — архив/`/Volumes/120`.
- `/Volumes/120` не смонтирован; 37 GiB при монтировании [Г] не вмещают оба новых Qwen; место архива — отдельное решение. Прод-профиль/DSH/сервисы для замеров не меняются.
- T-04a-блокеры (heartbeat, image A/B ADR A-12, HMR) — до DSH-экспозиции новых движков.
<!-- block:end id="bakeoff.decision" -->

<!-- block:begin id="bakeoff.dod" -->
## 7. Артефакты, verifier, DoD

- `bench/qwen4-bakeoff-*.json` (+ логи/сэмплы) по каждой конфигурации; `bench/e1h-selftest-*.json` и `bench/e1h-margin-evidence-*.json`; позже `docs/qwen4-bakeoff-report.md`.
- Отчёт: версии/движки/кванты, команды, окно, ctx, память, TTFT/prefill/decode/load, ошибки, quality, cleanup proof; выводы не выходят за данные.
- Verifier (не автор) проверяет воспроизводимость, stop/cleanup, matrix; без артефакта/verifier решение не закрывается.
- DoD: 4K/32K/262K; E1-H + AP-09 для E1b/E1c; все gates; Total ≥ current+5; AP-08; удаление/экспозиция — отдельными «да»; DSH-профиль не менялся.
<!-- block:end id="bakeoff.dod" -->
