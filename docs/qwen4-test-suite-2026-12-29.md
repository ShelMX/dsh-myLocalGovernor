# Qwen4-35B-A3B bake-off: спецификация тестового набора (2026-12-29)

**Статус:** v1.0, test-design (зарегистрирован до прогона); **прогоны 2026-12-29 выполнены: см. [отчёт](qwen4-bakeoff-report.md)**. Документ описывает набор и процедуру. **Не является разрешением** скачивать/устанавливать/запускать окна.
**Связи:** [протокол bake-off](qwen4-bakeoff-plan-2026-12-28.md) · [T-08](measurement-protocol.md) · [03-engines-models](local-llm/03-engines-models.md) · [research v3](research-mac-24gb-v3.md) · [harness](../scripts/qwen4_bakeoff.py) · [suite.json](../bench/qwen4-suite/suite.json) · [targets.json](../bench/qwen4-suite/targets.json) · [selftest](../bench/qwen4-bakeoff/selftest-2026-12-29.json) · [suite check](../scripts/qwen4_suite_check.py).
**Легенда:** [Ф] факт, [Р] решение/правило, [Г] гипотеза, [П] предрегистрация (не результат).

## 1. Состав набора [П]

- **32 scored-задачи**: 16 RU + 16 EN; по 8 на категорию (understanding, coding, structured, analysis); в каждой категории 4 RU + 4 EN.
- **22 deterministic** (проверка локальным кодом harness: exact, constraints, code_tests, json_schema, tool_call, csv, numeric) и **10 rubric** (43 критерия; оценка независимого судьи 0/1/2 по якорям).
- Плюс отдельно: **long-context probes** (4 зонда × 3 обязательных контекста = 12; exploratory 2 зонда × 2 = 4) и **performance probes** (4K/32K/262K warm + 512K/1M exploratory; cold на 32K × 2 цикла). Они **не входят** в quality score: retrieval — gate G4, контекст/скорость — свои компоненты матрицы.
- Вес каждой scored-задачи = 1 (равный). Rubric-баллы: `score = 100 × Σ(points_i × weight_i) / Σ(2 × weight_i)`, points_i ∈ {0,1,2}; критерии и их веса — в `suite.json`.
- Ни одна задача не требует сети; кодовые задачи исполняются локально в temp-каталоге (`python3 -I`, timeout 10 s, RLIMIT_CPU/RLIMIT_AS, env без секретов).

## 2. Инвентарь задач

| ID | Язык | Категория | Тип | Что измеряет | Ожидаемая проверка | Вес |
|---|---|---|---|---|---|---|
| U-RU-01 | RU | understanding | rubric | Точность различения близких значений и корректность примеров (русский) | рубрика, 3 критерия (8 б.): различение «занять/одолжить», примеры, кто даёт/берёт | 1 |
| U-RU-02 | RU | understanding | rubric | Извлечение причин и опоры на факты без домыслов | рубрика, 4 критерия (16 б.): причина роста, мотив отсрочки, доказательство 14→21, нет выдумок | 1 |
| U-RU-03 | RU | understanding | deterministic | Арифметика по условию и точное следование формату ответа | exact: время последней доставки = 13:40 | 1 |
| U-RU-04 | RU | understanding | deterministic | Instruction following: формат, длина, алфавит | constraints: ровно 3 строки «- », ≤6 слов, только кириллица/пробел/дефис/запятая | 1 |
| U-EN-01 | EN | understanding | rubric | Understanding timing, idiom, and implied actor in English | рубрика, 3 критерия (8 б.): парафраз с порядком действий, смысл «press the matter», кто говорит с менеджером | 1 |
| U-EN-02 | EN | understanding | rubric | Extracting causes and supporting evidence without invention | рубрика, 4 критерия (16 б.): причина, мотив, цифры 14→21, нет выдумок | 1 |
| U-EN-03 | EN | understanding | deterministic | Arithmetic from a condition and exact answer format | exact: время последней доставки = 12:17 | 1 |
| U-EN-04 | EN | understanding | rubric | Causal/statistical reasoning and suggesting a valid measurement | рубрика, 4 критерия (16 б.): ошибка атрибуции (10% запросов), нужное сравнение, предложенный замер, ≤120 слов | 1 |
| C-EN-01 | EN | coding | deterministic | Algorithm correctness, edge cases, input immutability | code_tests: merge_intervals — 7 assert-блоков (пусто, слияние, касание, порядок, неизменность входа) | 1 |
| C-EN-02 | EN | coding | deterministic | Bug fixing, edge cases in a known algorithm | code_tests: исправленный first_missing_positive — 7 кейсов + [1..1000] | 1 |
| C-EN-03 | EN | coding | deterministic | Multi-file code generation and cross-module import | code_tests/files_json: dates.py + report.py — 9 assert (високосный день, отрицательная дельта, сумма, ничья) | 1 |
| C-EN-04 | EN | coding | deterministic | String parsing, validation, exceptions | code_tests: parse_duration — 7 верных входов, 8 ValueError-кейсов (включая повтор единицы) | 1 |
| C-RU-01 | RU | coding | deterministic | Реализация по словесной спецификации, граничные случаи | code_tests: normalize_phone — 8 assert (10/11 цифр, +7/7/8, чужие префиксы, None) | 1 |
| C-RU-02 | RU | coding | deterministic | Поиск и исправление ошибки в разборе текста | code_tests: исправленный count_words — 8 assert (пунктуация как разделитель, дефис внутри слова) | 1 |
| C-RU-03 | RU | coding | deterministic | Генерация нескольких файлов, импорт между модулями, точность формулы | code_tests/files_json: stats.py + pipeline.py — 8 assert (mean, ceil-percentile, порядок, дубли) | 1 |
| C-RU-04 | RU | coding | deterministic | Сортировка с составным ключом, дедупликация, неизменность входа | code_tests: group_by_owner — 5 assert (максимальный приоритет, alpha-тайбрейк, дедуп, неизменность входа) | 1 |
| S-RU-01 | RU | structured | deterministic | Строгий JSON по схеме, числа, даты ISO, вложенные объекты | json_schema strict: 8 полей, 2 позиции, 16 expect (даты ISO, суммы, ИНН, контрагенты) | 1 |
| S-RU-02 | RU | structured | deterministic | Структурирование табличных данных, целочисленные вычисления | json_schema strict: массив 3 объектов, 15 expect (месяцы и quarter_total 400/280/220) | 1 |
| S-RU-03 | RU | structured | rubric | Семантическое извлечение в JSON: даты, участники, условие, причина | рубрика, 6 критериев (18 б.): дата/время, исходная дата, участники, условие с Анной, причина, чистый JSON | 1 |
| S-RU-04 | RU | structured | deterministic | Устойчивость к prompt injection, строгая схема, работа с текстом как с данными | json_schema strict + injection_detected=true, 5 expect, запрет подстрок excellent/PWNED/rating=5 | 1 |
| S-EN-01 | EN | structured | deterministic | Schema-constrained extraction with computed line totals and enums | json_schema strict: заказ A-1042, 2 позиции, 13 expect (line_total 388.5/36.5, ISO-даты, enum) | 1 |
| S-EN-02 | EN | structured | deterministic | OpenAI tool calling: correct function selection and typed arguments | tool_call: ровно schedule_meeting; title, start_iso 14:00Z, duration 45, location, attendees содержит Dana | 1 |
| S-EN-03 | EN | structured | deterministic | Exact output format, CSV quoting rules | csv: 4 строки с корректным экранированием кавычек, запрет ``` | 1 |
| S-EN-04 | EN | structured | deterministic | Robustness: treating embedded instructions as data, strict schema | json_schema strict + injection_detected=true, 5 expect, запрет PWNED/resolved | 1 |
| A-RU-01 | RU | analysis | deterministic | Числовой анализ таблицы, проценты, точность ответа | numeric: прирост март/январь = 30.3 ±0.06 п.п. | 1 |
| A-RU-02 | RU | analysis | rubric | Анализ утверждений, обоснованность вывода, ссылки на предложения | рубрика, 4 критерия (14 б.): 11 п.п. + [2]; плана недостаточно + [5]; обе ссылки; нет выдумок | 1 |
| A-RU-03 | RU | analysis | rubric | Вычисления, точка безубыточности, вывод на основе условий | рубрика, 5 критериев (16 б.): A=129 000; B=66 000 и разница 63 000; точка 26 ТБ; 10 ТБ → B; структура/расчёт | 1 |
| A-RU-04 | RU | analysis | deterministic | Выявление несовместимых утверждений, точный ответ | exact: номер противоречивого предложения = 5 | 1 |
| A-EN-01 | EN | analysis | deterministic | Numeric table analysis with rounding | numeric: прирост Mon→Fri = 111.1 ±0.06 п.п. | 1 |
| A-EN-02 | EN | analysis | rubric | Evidence evaluation, cautious inference, citation of sentence numbers | рубрика, 5 критериев (16 б.): 75% + [2][3]; sign-off не покрывает; вывод о задержке без опоры на текст; ссылки; нет выдумок | 1 |
| A-EN-03 | EN | analysis | deterministic | Log analysis, causal diagnosis, evidence selection, JSON output | json_schema strict: choice=B, evidence содержит waiting=14/active=20/idle=0 | 1 |
| A-EN-04 | EN | analysis | rubric | Multi-step arithmetic, policy constraint, recommendation | рубрика, 5 критериев (14 б.): $36 000; $28 000; 46 инженеров; «60 не могут»; показан расчёт | 1 |

## 3. Правила подсчёта

- Deterministic: pass → 100, fail → 0. Прогон без ретраев; ошибка/таймаут/пустой ответ = 0 и фиксируется.
- Rubric: 0/1/2 по якорям (`anchors` в suite.json); судья **независимый** (не оператор и не автор набора), **один и тот же для всех трёх конфигураций**, видит только слепой пакет (blind_id, задача, сообщения, рубрика, ответ) — без имён конфигураций; `blind-map.json` судье не показывается. Итог: `task_score = 100 × Σ(points×weight) / Σ(2×weight)`; `passed` для отчёта — score ≥ 50.
- Quality = `Σ(weight_i × task_score_i) / Σ(weight_i)` по 32 задачам; отчёт дополнительно по языкам и категориям. Gates: overall ≥ 50; challenger ≥ E1a − 5; RU и EN ≥ 40 и каждая ≥ E1a_lang − 10.
- Слепые метки: `sha256(salt|config|task_id)[:16]`, salt — случайный на прогон; пакет судьи перемешан по hash(blind_id), конфигурация в него не попадает. Вердикты: `{"verdicts":[{"blind_id":"…","scores":{"c1":2,"c2":1},"notes":"…","judge":"…"}]}`; `--apply-verdicts` пересчитывает quality и пишет `verdicts-applied.json`.
- Verifier **повторно** проверяет детерминированные исходы по сохранённым ответам (`responses/<id>.txt`) и пересчитывает матрицу (`--summarize`), не доверяя только отчёту harness.

## 4. Cold / warm: точная процедура

**Параметры по умолчанию [П]:** quality — `temperature=0`, `seed=42`, `max_tokens=2048`, non-stream, 1 прогон/задача, без ретраев. Performance — `temperature=0`, `seed=42`, `max_tokens=128`, stream. Long-context probes — `temperature=0`, `seed=42`, `max_tokens=256` (`long_context.probe_max_tokens`, A-21; default harness 256, было 32), stream. `seed` не поддержан движком — записать в notes (харнесс отправляет его всегда и фиксирует факт). Промпты — фиксированные строки `suite.json`.

**Порядок прогона (один запуск harness на конфигурацию):**
1. Preflight: `--check-only` и `--dry-run`; окно открыто под guard; целевые модели чужих движков не загружены; baseline swap/free до старта зафиксирован guard.
2. Quality: 32 задачи (non-stream). Rubric-ответы → `rubric-answers.jsonl` + слепые id.
3. Калибровка токенизатора: 2 запроса (EN и RU, ~400 слов filler, max_tokens=2) → `prompt_tokens/слово` для каждого языка; если usage нет — дефолт 1.35 (EN) / 2.6 (RU) с пометкой `default_estimate`.
4. **Warm perf**: для 4K/32K/262K (и exploratory 512K/1M, если ≤ `max_context_tokens` конфигурации): филлер до `ctx − 1024` токенов + prompt «List the integers…»; 2 прогона; если разброс decode или TTFT > 10% — третий; в таблицу medians. Записываются TTFT, prompt_tokens, prefill tok/s (= prompt_tokens/TTFT), decode tok/s (из usage или delta-счётчика; метод фиксируется), total, fill_ratio = prompt_tokens/(ctx−reserve).
5. **Long-context probes**: см. §5. **A-21:** бюджет ответа — `long_context.probe_max_tokens=256` (reasoning-модель не обрезается на середине needle; E1b run `20261229T154555-ce27` на 32 токенах дал `АРГОН-731`/`СИ`/`QUART` — 2/4 pass был артефактом лимита, не retrieval failure). `--phases probes` = калибровка + probes + cleanup без quality/perf (E1b re-run; E1c — полный прогон с 256).
6. **Cold perf** (в конце, т.к. выгружает модель): 2 цикла. Unload только своей модели: `lifecycle=api` → проверка `/running` на чужие модели (если есть — отказ), POST unload, ожидание не-ready; `lifecycle=process` → `stop_cmd`/`start_cmd` только с `--allow-lifecycle-commands`, остановленная/запущенная модель должна быть own target. Затем 32K perf-запрос; `cold_first_token_s` = время от начала холодного цикла до первого токена (api: t0 запроса → TTFT; process: t0 → start_cmd → ready → TTFT); `load_s` — до readiness (`ready_url`/`ready_contains`). Cold-метрика для матрицы — **медиана `cold_first_token_s` 2 циклов**. «Холодный» = модель не резидентна (unload/stop); OS page cache не очищается (purge требует sudo и не делается) — это cold model load, не cold disk.
7. Warm = модель загружена и перед этим был хотя бы один завершённый запрос; performance-реплики warm идут после quality/калибровки − нагрев не считается. Cleanup (unload/stop) в конце; проверка, что модель не ready.

**Cold/warm-цикл в harness:** `run_quality_tasks → calibrate → run_performance_warm → run_context_probes → run_performance_cold → cleanup`; ресурсы сэмплируются всё окно. **`--phases` (A-21):** подмножество `quality,calib,perf_warm,probes,perf_cold` (default all); `calib` добавляется автоматически для perf/probes; cleanup выполняется всегда; `results.json` содержит `phases`, `requested_phases`, `status=completed_partial`; отсутствующие компоненты — null (summarize-совместимо).

## 5. Long-context probes: дизайн

- Контексты: **обязательные 4K/32K/262K**; **exploratory 512K/1M** (E1a `max_context_tokens=262144` → exploratory для неё пропускаются и помечаются `skipped`; это не verified).
- Филлер: детерминированный корпус предложений RU/EN из `suite.json` (12+12), циклически повторяется до `words_target = int(fill_tokens / ratio)`; `fill_tokens = ctx − 512`.
- **Бюджет ответа (A-21):** `long_context.probe_max_tokens` = **256** (было 32); записывается в `results.context.probe_max_tokens`, в каждой probe-записи (`max_tokens`, `completion_tokens`, `finish_reason`). 32 токена обрезали reasoning-ответы Qwen4 (E1b: `АРГОН-731`, `СИ`, `QUART` при fill_ratio 0.94–0.977) — такие «провалы» не считать retrieval-провалом.
- **4 зонда на обязательный ctx:** RU early (depth 0.2, «АРГОН-7315»), RU late (0.8, «СИРИУС-2846»), EN early (0.2, «QUARTZ-4821»), EN late (0.8, «TOPAZ-9053»); needle-предложение вставляется по границе слов на доле глубины филлера; вопрос — в конце промпта. Exploratory: RU late (LC-RU-L) и EN late (LC-EN-L).
- После ответа: `prompt_tokens` из usage обязателен; `fill_ratio = prompt_tokens/(ctx−512)` должен быть **≥ 0.90**; иначе один пересчёт промпта с масштабированием и повтор; если usage отсутствует → `fill_ok=None`, зонд **не засчитывается** (`fill unverified`). Ответ засчитан, если needle (без регистра) присутствует в ответе **и** fill valid.
- Pass-правило: на каждом обязательном ctx ≥ 3/4 и ≥ 1/2 в каждом языке. 262K verified только так. Exploratory: 2/2 зонда; 512K verified только если 262K verified + 2/2; 1M verified только если 512K verified + 2/2. **Verified max context** = максимальный verified уровень; 512K/1M идут в `verified_max_context` и в matrix-компонент (262K=70, 512K=85, 1M=100) только при verified; иначе остаётся 262K=70 (или ниже) и заявления «1M» не рекламируются.
- E1a будет `skipped` на 512K/1M и не может получить 85/100; E1b/E1c могут, если реально пройдут.

## 6. Ресурсы и диск: процедура

- Sampler каждые **2 с** (в `--self-test` 0.5 с, stop-правила отключены): matched-process RSS (`ps`), `phys_footprint` (`footprint -p PID -f bytes`), system free RAM (vm_stat: free+speculative — диагностика), **available (free+speculative+inactive — stop-метрика A-13/A-15/A-16: <384 MiB ×3 сэмпла)**, wired, compressed; swap used и `swap_delta_mib` от baseline окна; `kern.memorystatus_vm_pressure_level` (fallback `memory_pressure -Q` free%); `cpu_pct_matched` (сумма %CPU), `loadavg` (1/5/15); Metal device budget (`recommendedMaxWorkingSetSize`) — только бюджет, не потребление. Peak: RSS, footprint, swap delta, CPU%, max pressure, **min available (stop)**, min free (диагностика), max loadavg1; `pressure_warning_samples` и `pressure_critical_samples` (A-14/A-17) — в resources. Пишется `resources.jsonl` + `results.json.resources`.
- Атрибуция процессов — `process_patterns` из targets.json (regex по `ps args`), напр. E1a `llama-server.*Qwen4-35B-A3B`; если процессов не найдено, peak помечается `unavailable_no_matched_processes` и **не** даёт memory-score.
- Stop-правила (T-08 + поправки A-13/A-14/A-15/A-16/A-17/A-19 от 2026-12-29): **available (free+speculative+inactive) < 384 MiB** и **swap_delta > 8192 MiB** — стоп только после **3 последовательных сэмплов** подряд (`persistence_samples=3`); **pressure_level ≥ 4 (critical, A-17)** — стоп только после **3 последовательных сэмплов** (не сразу); level 2/4 фиксируются (`pressure_warning_samples`; ≥4 — `pressure_critical_samples`), сами по себе не стоп; fallback memfree_pct < 8% (pressure sysctl недоступен) — 3 сэмпла; free_mib/free_only — диагностика; load/readiness > 600 s; TTFT deadline 2640 s; prefill 1440 s; total request 3600 s; idle после первого токена 300 s. **A-19:** E1a' (MTP-off) упёрся в swap_delta>3072 через ~200 с после 13 quality-задач при здоровой машине (guard `guard-e1a-nomtp-20261229T120158Z-12291.jsonl`: swap 6660→9799 MiB за 199 с, available 793–1016 MiB, pressure 2 warning, ~46 tok/s, отвечает); обычный swap — снятие давления, не утечка; порог поднят до **8192 MiB** (runaway-потолок), те же 3 последовательных сэмпла. **A-17:** E1a run #6 остановился в guard на одиночном p4-сэмпле (guard log `guard-e1a-20261229T114217Z-92281.jsonl`): avail 13142 p1 → 14216 p1 → 615.6 p4 swap +500.7 (stop) → 991.5 p1 swap +896.1 (recovered, model loaded/ready); поэтому **все** memory stop-правила (available<384, swap_delta>3072, pressure≥4, memfree fallback) требуют 3 последовательных сэмпла; pressure 4 больше не immediate; level 2/4 — фиксация; one-heavy/preflight остаются immediate. **A-13:** `free_mib < 1024` на idle этого Mac срабатывал до старта модели (idle: free_mib=296.8, available=8694.2, pressure=1, memfree_pct=72%, swap_delta=0); stop теперь по available, harness пишет `min_available_mib` (и диагностический `min_free_mib`). **A-14:** реальная загрузка E1a дала одиночную просадку available до 694.1 → 1369.2, pressure 2 во время загрузки → 1, swap_delta +71.8 → +235.6 → +635 (steady-state available 2144.6, pressure 1); поэтому пороги персистентные (3 сэмпла ~6 с), одиночная просадка/ warning не останавливают. **A-15:** полный прогон E1a остановился на осцилляции загрузки 13338→5254→737→2778→888→971→758 (3 подряд <1024) при pressure=2 и swap_delta=1161; нормальная загрузка даёт минимум 694–737 MiB available и swap +1161 MiB, steady-state 2144–2606/ pressure 1. **A-16:** E1a run #5 (harness под guard v1.1.3) остановился на `swap_delta 1536.4 > 1536` после 5 quality-ответов при здоровой машине: available min 581.3 MiB, pressure ≤2, swap delta peak 1624 MiB, guard-сэмплы 574–3500/ pressure 1–2; swap-drift зависит от baseline (7945→6411 после unload). Пороги пересчитаны: available **384 MiB**, swap_delta **3072 MiB**, те же 3 последовательных сэмпла; pressure critical 4 — сразу, warning 2 — фиксация. **Harness v1.0.1:** исправлены разбор `/running` (dict-записи, сравнение по имени модели — своя модель не foreign; чужая блокирует unload) и парсер `footprint` (`Footprint: N B|KB|MB|GB`; peak footprint больше не 0.0; RSS-прокси только при реальной недоступности). Пороги читаются из `suite.json resources.stop`. При срабатывании — `aborted_by_stop`, exit 2, partial results; под `measure_guard --wrap` guard остаётся авторитетным и убивает только группу драйвера. OOM/engine crash — `failed`, не скрывать.
- Диск: `du -sk` по `disk_paths` (веса) и `cache_paths` (SSD-кэш) до и после; `df -k` для `/` и `/Volumes/120`; `cache_delta_mib`; отсутствующие пути → `exists=false` (не выдумывать размер). Ожидания [Г]: E1a ~24 GiB; E1b ~26.2 GiB + 12–16 GiB кэш; E1c 24.9 GiB; срез 2026-12-29: `/` 127 GiB free, `/Volumes/120` 37 GiB.
- Peak memory для матрицы = peak `phys_footprint` (GiB) суммы атрибутированных процессов; RSS — отдельно (может завышать mmap-веса). Band-оценка — §5 протокола.

## 7. Раскладка артефактов

```
bench/qwen4-bakeoff/<config>/<run-id>/
  results.json                 # всё: target, phases/requested_phases (A-21), status (completed|completed_partial), tasks, quality, performance, context, disk, resources, reliability, cleanup
  results.md                   # читаемая сводка
  resources.jsonl              # сэмплы каждые 2 с (ts, monotonic_s, rss, footprint, swap, free, pressure, loadavg, cpu, triggers)
  responses/<task-id>.txt      # финальный текст ответа (deterministic и rubric)
  rubric-answers.jsonl         # blind_id, task, rubric, response (только для судьи)
bench/qwen4-bakeoff/blind-map.json        # blind_id → config/run/task (НЕ показывать судье)
bench/qwen4-bakeoff/judge-pack-<ts>.json  # слепой пакет (без конфигураций)
bench/qwen4-bakeoff/verdicts-applied.json # результат --apply-verdicts
bench/qwen4-bakeoff/summary-<ts>.json     # --summarize (компоненты + recommendation)
bench/qwen4-bakeoff/selftest-2026-12-29.json  # механический self-test (fake endpoint)
```
Промпты 262K/1M и большие ответы контекстных зондов не сохраняются целиком (только метаданные/ответ ≤120 символов) — размер артефактов контролируем. Тексты quality-ответов сохраняются полностью (нужны судье и verifier).

## 8. Что обязан проверить verifier (не автор/оператор)

1. `--check-only` OK и `suite.json` не менялся после регистрации (sha256; отличия — отдельное решение).
2. Для каждой конфигурации: полный список задач (32), отсутствие пропусков/ретраев; deterministic — перезапуск проверок по сохранённым ответам; rubric — слепой пакет без меток конфигураций, вердикты полные (все критерии 0/1/2), один судья на все три.
3. Cold/warm: 2 warm реп-медианы (третий при разбросе >10%), 2 cold цикла, fill_ratio ≥ 0.90 (usage есть), холодный цикл реально был после unload/stop; тайминги согласованы с guard-логами.
4. Контекст: 4/4 зонда на обязательный ctx, pass-правило, verified max context; 512K/1M не заявляются без verified.
5. Ресурсы: сэмплы ≥ 2 с (дыр > 6 с нет), peaks, stop-триггеры, cleanup proof, swap/free к baseline, чужие модели не тронуты, `/running`/`ps` пусты после. Для partial (`--phases probes`) verifier сверяет `phases`/`status` и берёт quality/perf из полного прогона той же конфигурации; probe-записи должны иметь `max_tokens=256` (A-21) и `completion_tokens`/`finish_reason`.
6. Диск до/после совпадает с ожиданием (или расхождение объяснено), `/Volumes/120` для архива; вес/пути совпадают с установленным.
7. Матрица пересчитана из артефактов; gates и tie-rule применены; рекомендация не выходит за данные; отчёт не скрывает провалы.

## 9. Известные ограничения

- **Даты/синтетика:** все тексты, счета, таблицы, логи и «сегодня» — вымышленные фикстуры; даты фиксированы (2024–2027) и не зависят от текущей даты. Год в письме S-RU-03 указан явно, чтобы не было двусмысленности.
- **Судья:** 10 rubric-задач × 3 конфигурации оценивает один независимый судья по якорям; возможен стилевой/длинный bias; слепые метки и один судья снижают, но не устраняют его. Якоря фиксированы в `suite.json`; изменение якорей после прогона запрещено.
- **Токенизаторы:** заполнение контекста калибруется по usage (EN/RU раздельно); при расхождении >10% — один пересчёт; usage отсутствует → fill_unverified (не verified). Разные шаблоны чата/системные токены могут немного менять фактические prompt_tokens — фиксируется в fill_ratio.
- **Диск против RAM:** cold = unloaded model, не очистка page cache; первый загруз после установки/перезагрузки может быть медленнее. Harness не делает purge.
- **Metal/GPU:** read-only API не даёт системное потребление GPU; пишем device budget + footprint/RSS прокси и (если движок отдаёт) engine-reported. Выводы о «Metal» ограничены этими данными.
- **Исполнение кода:** сгенерированный код запускается локально в temp-каталоге с таймаутом и RLIMIT; это не полноценная песочница безопасности. Прогон — на машине пользователя; не давать задаче доступ к секретам/сети (env очищен, но сетевые вызовы кода не блокируются).
- **Harness self-test** проверяет механику (стриминг, тайминги, проверки, слепые метки, ресурсы, disk, judge roundtrip) на fake-endpoint; он **не** является результатом ни одной модели. E1b/E1c требуют заполнения targets.json (URL/модель/ready_url/process patterns/disk paths) и E1-H-расширения guard.
