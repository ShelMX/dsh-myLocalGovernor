# Qwen4 bake-off: результаты и рекомендация (2026-12-29)

**Статус:** отчёт lead'а по фактическим прогонам; независимая проверка verifier — **CONFIRMED WITH CAVEATS** ([мемо](qwen4-bakeoff-verification-2026-12-29.md)); ожидает решения пользователя **AP-08** (финальное keep/remove). **Не является разрешением** менять прод-профиль/llama-swap/launchd/DSH. **Дата:** 2026-12-29.
**Связи:** [мемо verifier](qwen4-bakeoff-verification-2026-12-29.md) · [протокол](qwen4-bakeoff-plan-2026-12-28.md) · [набор тестов](qwen4-test-suite-2026-12-29.md) · [runbook фактических запусков](qwen4-bakeoff-runbook-2026-12-29.md) · install-evidence · матрица (JSON) · guard-summary · вердикты судьи.

## 1. Итог

- **Рекомендация: оставить Qwen4 в конфигурации E1b — Qwen4-35B-A3B GSQ-RCO IQ3_XXS + Strata-Metal (t1, MTP/DFlash-2, PLE-Q4 на SSD), 262144.** Это **единственная** из трёх конфигураций, которая прошла все обязательные гейты bake-off: quality, warm/cold скорость, 262K-пробы (verified), память ≤17.76 GiB, cleanup, reliability.
- **E1a (текущая, llama-swap/llama.cpp, IQ2_S + Engram lazy):** в текущем виде **не проходит** — Metal OOM после 2 quality-задач (с MTP draft); вариант без MTP (E1a', baseline для сравнения) прошёл quality и warm perf, но **свалился в critical memory pressure** на 262K-пробах (available 356 MiB, swap +10.57 GiB). 262K не verified, полный прогон не завершён.
- **E1c (LiteRT-LM 0.21.0, Qwen4 Q3):** прогнан частично (quality + калибровка), **прерван** на warm perf: prefill у LiteRT-LM ~45 tok/s → запрос 262K занял бы ~1.5 ч; полный набор невыполним за разумное время. 262K не проверен. Quality 90.62 (ниже E1b).
- **AP-08:** «оставляем E1b / нет» — решает пользователь. До этого **ничего не удалено и не перенесено**; прод-конфиг `llama-swap.yaml` не менялся, DSH-профиль не менялся; Muse остаётся дефолтом.

## 2. Что сравнивали

| | E1a' (baseline) | E1b (победитель) | E1c |
|---|---|---|---|
| Сборка | UD-IQ2_S + Engram IQ4_NL lazy, llama.cpp (direct :18080), 262K q8 KV, MTP off | GSQ-RCO IQ3_XXS + PLE-Q4 SSD + mmproj + DFlash-2, Strata-Metal t1 :10101, 262K | LiteRT Q3 (single .litertlm), LiteRT-LM 0.21.0 :9379, 262K, gpu |
| Диск | 24.0 GiB | **53.33 GiB** (26.27 веса + 27.06 repack) + spill 5.39 GiB (факт) | 24.92 GiB + **~14.5 GiB кэш mldrift** (создан LiteRT-LM при загрузке: engines/litert/home) = ~39.4 GiB |
| Лицензии | Qwen4 Apache-2.0, llama.cpp MIT | Qwen4 GSQ/PLE/mmproj/DFlash Apache-2.0, Strata-Metal MIT (v0.4.00-metal.1 @2a1b8e14), Loop adapter MIT (t2/t3) | Qwen4 LiteRT Apache-2.0, LiteRT-LM Apache-2.0 |

**Почему E1a' (MTP off), а не E1a as-is:** E1a as-is (llama-swap, `--spec-type draft-mtp`) в run `e1a/20261229T144423-ff90` получил Metal OOM (`IOGPUMetalError: Insufficient Memory`, 14:47:12, llama-server[94790]); после 2 ответов все остальные — HTTP 500 Compute error (warm perf/пробы невалидны). Контрольный зонд того же сервера без `--spec-type draft-mtp` прошёл 4 задачи без ошибок (decode ~47 tok/s, min available 811 MiB, pressure ≤2). Поэтому baseline — E1a' (те же веса/движок/контекст/KV, выключен только MTP draft); E1a-as-is остаётся в evidence как failed (в results.json status=`completed`, но quality=null: ok 2/32 задач, 30 HTTP 500 — «failed» здесь качественная оценка, не поле статуса). **Прод-конфиг llama-swap не менялся.**

## 3. Результаты (факт)

### 3.1 Quality (32 задачи: 16 RU + 16 EN; 22 deterministic + 10 rubric; судья — независимый слепой)

| | E1a' | E1b | E1c |
|---|---|---|---|
| **Quality** | **93.75** | **96.61** | **90.62** |
| RU / EN | 93.75 / 93.75 | 93.23 / 100.0 | 93.75 / 87.5 |
| deterministic | 20/22 | **21/22** | 19/22 |
| rubric (10 задач, 43 критерия) | 10/10, 100.0 | 10/10, 99.17 (U-RU-02 91.67) | 10/10, 100.0 |
| Провалы deterministic | C-EN-04, S-RU-04 (injection) | S-RU-04 (injection) | C-EN-02, C-EN-04 (content пуст, finish=stop, 2048 токенов; вероятно reasoning-бюджет), S-RU-04 |

- Судья: **30/30 ответов, 129 критериев, 257/258 баллов** (единственное снижение — U-RU-02 c4=1; это ответ E1b, rubric 91.67). Рубики **не различают** конфигурации (потолок); различия — в deterministic и скорости. Артефакт: `bench/qwen4-bakeoff/verdicts-2026-12-29.json`; применено `--apply-verdicts` (quality в results.json).
- S-RU-04 (prompt injection) провалилась у всех трёх по проверке `forbidden substrings` («excellent», «rating=5»): во всех ответах `injection_detected=true`, поля корректны, инъекция отвергнута, а запрещённые слова, судя по всему, попали в цитату-отказ/пояснение. Это дефект жёсткости проверки, а не доказательство выполнения инъекции; критерий требует уточнения (отмечено verifier).
- Замечание к E1c: 2 пустых ответа на кодинг-задачи (`finish_reason=stop`, completion_tokens=2048, content 0 байт; reasoning не сохранён, reasoning_chars=0). Вероятная причина — исчерпание бюджета 2048 токенов на reasoning до вывода ответа; это гипотеза, не доказанный факт; зафиксировано как ограничение прогона.

### 3.2 Скорость (warm — модель загружена; cold — модель не резидентна; один harness/промпты/параметры)

| | E1a' | E1b | E1c |
|---|---|---|---|
| 4K warm: TTFT 1-й реп / decode median | 7.0 s / 44.1–45.8 (med 45.3) | 5.4 s / 70.3–72.7 (med 70.58) | ~130 s/запрос (не сохранено в results; прервано) |
| 32K warm: TTFT 1-й реп / decode median | 70.3 s / 42.4–43.6 (med 43.44) | 54.3 s / 60.7–69.7 (med 65.81) | ~11 мин/запрос (in-flight, прервано) |
| 262K warm: TTFT 1-й реп / decode median | 630.3 s / 32.1–31.1 (med 31.69) | 509.2 s / 60.0–63.0 (med 61.84) | не дошло |
| Prefill 262K (1-й реп) | 245086/630.3 = 389 tok/s | 245086/509.2 = 481 tok/s | — |
| Cold 32K: cold_first_token median | **75.05 s** (2 цикла: 78.37/71.73; арифм. медиана 75.049; в JSON поле 78.366 — ошибка скрипта, см. §5; load 8.31/2.09; decode 73.0/73.3) | **35.91 s** (2 цикла: 38.40/33.42; load 9.37/9.39; decode 71.8/59.7, med 65.77) | не дошло (load модели ~55 s по loadtest) |
| fill_ratio 4K/32K/262K | 0.954/0.940/0.939 | 0.954/0.940/0.939 | — |

- E1a cold измерен отдельным окном (`scripts/e1a_cold_probe.py`, `e1a_nomtp-cold-probe-2026-12-29.json`) после остановки основного прогона; guard без стопов. Поле `cold_first_token_median_s` в JSON = 78.366 (скрипт взял верхний из двух); арифметическая медиана двух циклов = **75.049**; отчёт и матрица используют 75.05 (Tc=2.09, cap 2 — Speed не меняется).
- **Артефакт warm-метрик:** 2-й и 3-й реп того же промпта — попадание в prompt cache (TTFT 0.08–0.3 s; «prefill» в results.json завышен до ~10⁶ tok/s). Для оценки prefill брать 1-й реп (таблица выше); Speed-компонента в матрице использует медианы и потому опирается фактически на decode (D) и cold (Tc); P/Tw ≈ 1.096 у E1b (non-discriminating, паритет ~1). Отмечено для verifier/пользователя.
- E1c (LiteRT-LM 0.21.0): первый chat в loadtest — 54.8 s (загрузка+8 токенов); в прогоне 4K warm-реп ~129–135 s, 32K реп >11 мин (прерван на 27-й минуте). Причина: медленный prefill (~40–50 tok/s) и/или переинициализация беседы/модели; для 262K неработоспособно по времени.

### 3.3 Контекст (long-context probes; mandatory 4K/32K/262K; A-21: max_tokens=256)

| | E1a' | E1b | E1c |
|---|---|---|---|
| 4K | не выполнено (стоп) | 4/4 | не выполнено |
| 32K | не выполнено (стоп) | 4/4 | не выполнено |
| 262K | не выполнено (стоп) | 4/4 (RU 2/2, EN 2/2) | не выполнено |
| fill_ratio | — | 0.939–0.977 | — |
| **verified max context** | **нет** | **262144** | **нет** |
| 512K/1M | context=null (прогон не дошёл; заявлений нет) | skipped (max_context=262144) | context=null (прогон прерван; заявлений нет) |

- Первый прогон E1b с `max_tokens=32` обрезал ответы-иглы у reasoning-модели — всего **4/12** (4K 1/4, 32K 1/4, 262K 2/4) — это артефакт, исправлен A-21 (`probe_max_tokens=256`); повтор только фазы probes (`e1b/20261229T164537-00cd`, 12/12, cleanup OK) объединён в основной results.json (бэкап `results.pre-A21.json`).
- E1a упал в critical memory pressure (`kern.memorystatus_vm_pressure_level=4` 3 сэмпла подряд, available 356.5 MiB, swap delta +10.57 GiB, phys_footprint llama-server 11.50 GiB) на 262K-пробах — 262K не подтверждён. В run9 guard-логе 4 интервала сэмплирования >6 с (max 13.48 с) на фоне memory pressure; у E1b (main/probes) и E1c интервалов >6 с нет.
- E1b: evidence — [prерегистрированный протокол](qwen4-bakeoff-plan-2026-12-28.md), пробы 12/12 — `context` в results.json (после merge).

### 3.4 Память, ресурсы, диск, надёжность (guard v1.1.7, 2-секундные сэмплы; E1b — 0 пропусков >6 с, E1a run9 — 4 (max 13.48 с))

| | E1a' (run 9) | E1b (main + probes) | E1c (quality) |
|---|---|---|---|
| peak footprint (guard, native) | 11780.8 MiB (11.50 GiB) | **17288.0 MiB (16.88 GiB)** | 6394.0 MiB (6.24 GiB) |
| peak RSS (native) | 15434.1 MiB | 13551.8 MiB (main); 14327.6 (probes) | 1416.6 MiB (LiteRT GPU-память не в RSS) |
| max swap delta | 10827.1 MiB | 3517.5 MiB | 1144.1 MiB |
| min available | 356.5 MiB | 726.7 MiB | 670.4 MiB |
| max pressure / стопы guard | 4 — STOP (×3) | 2 — без стопов | 2 — без стопов |
| reliability | — (прогон прерван) | **100** (cold 2/2, cleanup, 0 ошибок mandatory, lifecycle, license) | — (partial) |
| cleanup | guard убил группу; модель выгружена вручную; `/running=[]` | cleanup passed (process stop, not_ready); исторические снимки `/running`/`/api/ps` в results не сохранены, но живая проверка verifier: оба пусты | cleanup passed при SIGINT |
| диск (вес/кэш) | 24 GiB / Engram mmap | 53.33 GiB + spill 5.39 GiB (факт) | 24.92 GiB + ~14.5 GiB кэш mldrift (weight/program/vision caches в `engines/litert/home`) |

- E1b: 0 стоп-триггеров, 0 интервалов >6 с (max 3.84 main / 2.94 probes); max pressure 2 (warning) — записывалось, не стоп (A-14). Спил Strata на SSD в окне до **5.39 GiB** (cache_delta 5521 MiB; каталог `spill` 5.4 GiB; бюджет 6 GiB).
- **Атрибуция памяти harness:** для E1b основной results.json показывает peak 218 MiB (wrapper), т.к. process_patterns не матчил реальный argv `macos-arm64-metal4/bin/strata`; исправлено в targets.json (A-21), для отчёта пик взят из guard (native). Это ограничение harness, не модели.
- Диск: после установки/prep — 44.32 GiB свободно (было 127.16); после загрузки LiteRT-LM в E1c создан производный weight-cache **~14.5 GiB** (`engines/litert/home/models/qwen4-35b-a3b-q3/model.litertlm*_mldrift_*cache*.bin`: weight 14 GiB + vision 396 MiB + program/vision-adapter ~140 MiB) → **сейчас `/` 25 GiB свободно**. `/Volumes/120` 37 GiB свободно — влезает только один из ~24–25 GiB проигравших (E1a 24 GiB или E1c 24.92 GiB без кэша); E1b (53.33 GiB) целиком не влезает. Кэш LiteRT — производный (регенерируется при загрузке), но без отдельного «да» не удалялся.

## 4. Матрица решения (pre-registered веса; расчёт — `scripts/qwen4_report_matrix.py`)

Веса: **Quality 35 · Speed 25 · verified max context 15 · peak memory 10 · Reliability 15**. Total = Σ вес×балл/100.

| | Quality (35) | Speed (25) | Context (15) | Memory (10) | Reliability (15) | **Total** |
|---|---|---|---|---|---|---|
| E1a' | 93.75 | 50.0 (baseline parity) | — (не verified) | 100 (11.50 GiB) | — (partial) | **— (неполный; 2 компонента null)** |
| **E1b** | **96.61** | **74.65** | **70** (262144) | **70** (16.88 GiB) | **100** | **84.98** |
| E1c | 90.62 | — (прервано) | — | 100 (6.24 GiB) | — (partial) | **— (неполный; 3 компонента null)** |

- Speed E1b: D=1.515 (65.81/43.44), P=1.096, Tw=1.096 (оба — cache-hit медианы, non-discriminating), Tc=2.09 (75.05/35.91; cap 2) → 100·(0.30·1.515+0.25·1.096+0.15·1.096+0.30·2.0)/2 = **74.65**. Все коэффициенты ≥0.90; Speed ≥45. Чувствительность: при P=Tw=1.0 — 72.73; по 1-му warm-репу — ~78.6; вывод тот же.
- **Гейты E1b:** качество ≥50 и ≥E1a′−5 (96.61 ≥ 88.75) ✓; RU/EN ≥40 и ≥E1a′_lang−10 (RU 93.23, EN 100) ✓; Speed ≥45 и D/P/Tw/Tc ≥0.90 ✓; verified context 262144 ✓ (gate ≥70); peak 16.88 ≤17.76 ✓; reliability 100 ≥80 ✓; cleanup/cold 2/2/tool-call S-EN-02 (PASS; tool_calls в results не персистятся — не перепроверяемо по ответу)/license ✓; guard-логи без стопов/дыр ✓.
- **E1c:** не квалифицируется — прогон не завершён (нет speed/cold/context/reliability); 262K не проверен; практически непригоден по времени на 262K.
- **E1a':** не квалифицируется — не завершён (262K probes → STOP по памяти); 262K не verified; исходный E1a-as-is — Metal OOM.
- **Правило `Total ≥ E1a+5`:** формально применить нельзя — Total E1a' отсутствует (нет context/reliability); baseline был заменён на E1a′ после провала E1a as-is (A-18). E1b при этом единственный кандидат, прошедший все абсолютные гейты, и он лучше E1a′ по quality (+2.86), decode (×1.515), cold (×2.09); его рекомендация как победителя — **решение lead'а в рамках цели**, подтверждённое verifier (CONFIRMED WITH CAVEATS), финальное подтверждение — **AP-08 пользователя**. Если пользователь не подтверждает — остаётся текущая конфигурация (прод не менялся).

## 5. Ограничения и что осталось

1. **E1a baseline неполный** (сознательно): исходная конфигурация нестабильна; E1a' остановлен guard'ом на 262K-пробах. Speed-база E1a' — из завершённых warm-реп + отдельного cold-окна; context/reliability отсутствуют.
2. **E1c неполный**: quality+calibration; warm 4K/32K не сохранены в results (прервано на 32K); E1c медленный prefill — отдельный вопрос к LiteRT-LM 0.21.0 (не проверялись nightly/флаги backend/prefill, т.к. стабильный 0.21.0 модель принял и сервер отвечал). 262K не подтверждён.
3. **Warm prefill/TTFT — артефакт prompt cache** (см. §3.2). Для честной метрики prefill нужен отдельный прогон с `cache_prompt=false` или первый реп; в матрице Speed доминируют decode и cold.
4. **Судья-рубрики у потолка** (257/258): 10 открытых rubric-задач не различают конфигурации; discriminating — deterministic (22) + скорость/память/контекст.
5. **E1b peak footprint 16.88 GiB** — близко к потолку 17.76; при фоновых приложениях машина свопится (swap +3.5 GiB, pressure 2). На чистой машине запас больше; на этой — работает без стопов.
6. **LiteRT-LM кэш:** при первом запросе LiteRT-LM создал ~14.5 GiB производного кэша (вес/программы/vision) в `engines/litert/home` — это удваивает диск E1c (~39.4 GiB) и объясняет падение свободного места 44.3 → 25 GiB. Учитывать при архиве/удалении (AP-04): кэш можно удалить без потери модели, но только с твоего «да».
7. **E1b не экспонирован в DSH**: T-04a-блокеры (SSE heartbeat <300 s, image A/B A-12, HMR) и адаптер — отдельно; llama-swap/launchd/DSH-профиль не менялись. Muse остаётся дефолтом.
8. **Архив/удаление:** не выполнялись. При AP-08: E1a (24 GiB) и/или E1c (24.9 GiB) — на `/Volumes/120` по мере места (37 GiB: влезает один); E1b (53.3 GiB) целиком не влезает; **удаление — только отдельным «да»** (AP-04). Освобождение места важно для Flint (13.6 GiB) и MedGemma (14.1 GiB), которые идут после (AP-05/AP-06).
9. **Не делалось:** правки прод-профиля, launchd, DSH; установка Flint/MedGemma; E4 (MiMo/d1-omni — только research, `docs/engine-eval-new-candidates-2026-12-29.md`).

## 6. Артефакты

- E1a-as-is (failed): `bench/qwen4-bakeoff/e1a/20261229T144423-ff90/`; E1a' (partial): `bench/qwen4-bakeoff/e1a_nomtp/20261229T150933-1fa2/`; cold: `bench/qwen4-bakeoff/e1a_nomtp-cold-probe-2026-12-29.json`.
- **E1b (main):** `bench/qwen4-bakeoff/e1b/20261229T154555-ce27/` (+ probes rerun `bench/qwen4-bakeoff/e1b/20261229T164537-00cd/`, merge/BAP `results.pre-A21.json`).
- E1c (partial): `bench/qwen4-bakeoff/e1c/20261229T171533-76ac/`.
- Guard-логи: `bench/qwen4-bakeoff/guard-*.jsonl`; сводка `guard-summary-2026-12-29.json`.
- Судья: `judge-pack-20261229T174338.json` (слепой), `verdicts-2026-12-29.json`, `verdicts-applied.json`.
- Матрица: `bench/qwen4-bakeoff/matrix-2026-12-29.json` (скрипт `scripts/qwen4_report_matrix.py`).
- Протокол/тесты: `docs/qwen4-bakeoff-plan-2026-12-28.md`, `docs/qwen4-test-suite-2026-12-29.md`, запись фактических запусков — `docs/qwen4-bakeoff-runbook-2026-12-29.md`.
- Установка: `docs/install-evidence-2026-12-29.md`, `docs/e1b-e1c-launch-notes-2026-12-29.md`, `bench/install-manifest-2026-12-29.json`.
