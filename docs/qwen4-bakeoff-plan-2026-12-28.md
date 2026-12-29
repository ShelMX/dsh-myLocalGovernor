# Qwen4 bake-off: три конфигурации — один победитель

**Статус:** v1.2 (2026-12-29), часть плана; **прогоны выполнены частично/полностью — результаты в [отчёте](qwen4-bakeoff-report.md)**: E1b прошёл все гейты (рекомендация lead, AP-08 за пользователем), E1a нестабильна по памяти, E1c прервана (медленный prefill). **Не является разрешением** скачивать/устанавливать модели и рантаймы, запускать окна или менять профиль/сервисы/launchd.
**Связи:** [навигатор](local-llm-master-plan.md) · [03-engines-models](local-llm/03-engines-models.md) · [T-08](measurement-protocol.md) · [спецификация набора](qwen4-test-suite-2026-12-29.md) · [suite.json](../bench/qwen4-suite/suite.json) · [targets.json](../bench/qwen4-suite/targets.json) · [harness](../scripts/qwen4_bakeoff.py) · [selftest](../bench/qwen4-bakeoff/selftest-2026-12-29.json) · [research v3.2](research-mac-24gb-v3.md) · [model matrix](../bench/model-matrix-2026-12-28.csv) · execution state.

<!-- block:begin id="bakeoff.scope" -->
## 1. Суть и рамка

- Пользователь [Р]: «прогнать два новых квена, сравнить с текущим и выбрать один лучший. оставим один квен из трех»; нужны RU+EN (понимание, кодинг, структурные ответы, анализ), скорость **cold и warm**, покрытие контекста, диск, ресурсы; проигравших не удалять, переносить на `/Volumes/120` (37 GiB может не вместить обоих).
- Сравниваются **три конфигурации одной модели** Qwen4-35B-A3B: **E1a** текущая, **E1b** GSQ-RCO IQ3_XXS + Strata-Metal, **E1c** LiteRT Q3. Это не новые семейства. **Baseline — установленная E1a**; E1b/E1c ставятся параллельно (installer), но в замер ещё не введены.
- **Остаётся ровно одна**; новая не проходит/регрессирует — остаётся текущая. **Muse остаётся дефолтом**, пока пользователь не решит иначе. Qwen-победитель — отдельная роль/конфигурация, не тихая замена.
- **Вне скоупа решения:** vision (отдельный smoke, если движок заявляет; в quality не входит), DSH-экспозиция новых движков (T-04a-блокеры: heartbeat, ADR A-12, HMR), правки governor/плана/прод-профиля.
- **Ничего не удаляется** без отдельного явного «да» (AP-04); архив — AP-07/AP-08; каждое скачивание/окно — отдельное «да».
- **Срез 2026-12-29:** AP-01/02/03/07 даны (диск 120 смонтирован, 37 GiB); AP-08 (финальное keep/remove) и AP-10 открыты; AP-09 как вопрос снят пользователем: цель — «как можно ближе к 256K» (200K тоже хорошо), финальное «оставляем/нет» за пользователем. `/` — 127 GiB свободно; E1a ~24 GiB; E1b — качается (~26.2 GiB + кэш 12–16 GiB для 512K/1M); E1c — 24.9 GiB, не установлен. **E1-H: guard v1.1.0 готов** (self-test 28/28, `bench/e1h-self-test-2026-12-29.json`); **окна E1b/E1c — только после установки, заполнения targets.json и отдельного «да»**. Результатов нет.
<!-- block:end id="bakeoff.scope" -->

<!-- block:begin id="bakeoff.variants" -->
## 2. Три конфигурации

| | E1a текущая | E1b Strata | E1c LiteRT |
|---|---|---|---|
| Рантайм/сборка | UD-IQ2_S + Engram IQ4_NL lazy; llama.cpp через llama-swap; 262K q8 KV | GSQ-RCO IQ3_XXS + PLE-Q4 на SSD; Strata-Metal t1/t3 (~26.2 GiB incl. PLE/vision/draft) | Q3 (~3.4 bpw), один файл 24.9 GB; Google LiteRT-LM; 256K default / 1M max |
| Диск | ~24 GiB [Ф] | ~26.2 GiB + 12–16 GiB SSD-кэш для 512K/1M [Г] | 24.9 GB [Г] |
| Память/заявки | 262K q8 KV работает; 320K/512K нестабильны [Ф] | @256K 10.4 GB arena + 1.51 GiB KV; 1M заявлен, 512K NIAH 3/3 t3 [Г] | 14.1 GiB GPU; 1M max; MTP нет [Г] |
| Качество (независимое) | точного индекса E1a нет; GSQ IQ2_S 51.35 — другая сборка [Г] | OpenEvals 60.65; ниже Muse 71.2 | независимой оценки LiteRT Q3 нет |
| Статус | установлена; baseline | ставится; E1-H+окно | ставится; E1-H+окно |
| Контекст в тесте | 4K/32K/262K; 512K/1M **skipped** (max_context=262144) | 4K/32K/262K + exploratory 512K/1M | 4K/32K/262K + exploratory 512K/1M |
<!-- block:end id="bakeoff.variants" -->

<!-- block:begin id="bakeoff.prereq" -->
## 3. Предусловия, окна, порядок

1. **E1-H:** guard **v1.1.0** (e1h-engineer) расширен на процессы/порты/PID-PGID Strata/LiteRT, атрибуцию RSS/Metal, one-heavy между всеми движками, stop/cleanup; self-test **28/28** — `bench/e1h-self-test-2026-12-29.json` (проверить перед окном). **E1a идёт на существующем CLI** (старые `--wrap --out` работают). Новые флаги для E1b/E1c: `--engine-profile strata|litert --label <run> --out-dir <dir>`; порты по умолчанию: Strata **10101**, LiteRT **9379**. **E1b/E1c окна не открывать без установки, заполнения targets.json, чистого guard dry-run/self-test и отдельного «да».** Результатов нет.
2. **Окно = отдельное явное «да»** (AP-01/02/03 — карточка окна, цитата «да», `window_id`, разрешённые модели/сценарии/действия, запреты, baseline dry-run guard + хэши, время, порядок stop/cleanup, verifier не автор). Окна: **E1a → E1b → E1c**, последовательно, на тихой машине; одна тяжёлая модель за раз.
3. **Baseline E1a** снимается заново в своём окне. Если окно challenger'а наступило позже чем через 24 ч после окна E1a **или** изменилось состояние хоста (reboot, обновление ОС/драйвера/движка/весов, установка/удаление моделей, заполнение диска), E1a перезамеряется в тех же условиях и в тот же день; в матрице используется свежий E1a. Все три конфигурации — один harness, один suite, один судья, одни промпты/параметры.
4. **Окно под guard:** E1a и E1b/E1c — `python3 scripts/measure_guard.py --wrap --interval 2.0 --baseline-swap-mib <pre> --out bench/qwen4-bakeoff/<config>-<ts>.samples.jsonl -- python3 scripts/qwen4_bakeoff.py --target <config> --out-root bench/qwen4-bakeoff`; для E1b/E1c дополнительно `--engine-profile strata|litert --label <run> --out-dir <dir>` (либо `--out`). Guard — авторитетный stop; harness дополнительно сам сэмплирует ресурсы и применяет те же stop-пороги, но никогда не убивает движки/чужие процессы. **Процессы движка должны оставаться в PGID обёрнутой команды** (guard убивает/чистит PGID драйвера); `start_cmd`/`run.sh` — без `setsid`/новой сессии/launchd; Strata `run.sh start` (nohup & disown) остаётся в PGID — проверено e1h-engineer. `ttl:900`, `unloadTimeout:30`, `healthCheckTimeout:600` и профиль не меняются.
5. **Harness не трогает сервисы/profile/launchd.** Unload — только своей модели: POST `/api/models/unload` лишь если `/running` не содержит чужих моделей; для Strata/LiteRT — `stop_cmd`/`start_cmd` из окна только с явным `--allow-lifecycle-commands`. Cleanup — только своё (unload/stop своей конфигурации); чужие не убиваются.
6. **E1b/E1c до окна:** заполнить `targets.json` (base_url, model, max_context, ready_url/ready_contains, process_patterns, disk/cache paths, license, start/stop) по install evidence/launch notes; `--check-only` + `--dry-run` + `--self-test`; отдельный «да» на загрузку/окно. Если cold нельзя измерить (нет unload API/start-stop), harness фиксирует `cold=unavailable`; **Speed = null → challenger не может квалифицироваться** до устранения (фиксируется, не подменяется).
7. **AP-09:** вопрос о margin снят пользователем 2026-12-29 в пользу «как можно ближе к 256K»; E1-H всё равно готовит evidence по margin; **тихо менять margin нельзя**, новые конфигурации fail-closed до E1-H; финальное keep/remove — AP-08. `metal_margin=1 GiB` — стартовый default, не жёсткий потолок; `usable=16.76 GiB`. Muse (~17.3 GiB) и E1a — calibration evidence.
<!-- block:end id="bakeoff.prereq" -->

<!-- block:begin id="bakeoff.harness" -->
## 4. Что и как измеряется

### 4.1 Quality (32 задачи; [спецификация](qwen4-test-suite-2026-12-29.md))

- **32 задачи = 16 RU + 16 EN; 8 на категорию × 4 категории (understanding, coding, structured, analysis); в каждой категории 4 RU + 4 EN.** **22 deterministic** (unit-тесты кода в temp-каталоге, strict JSON-schema, tool-call, exact, CSV, numeric, constraints) + **10 rubric** (43 критерия, 0/1/2 по якорям). Prompt-injection/robustness: S-RU-04, S-EN-04 (текст = данные).
- **Deterministic:** pass → 100, fail → 0; 1 прогон/задача, без ретраев; ошибка/таймаут/пустой ответ = 0. Запуск кода: `python3 -I`, temp dir, timeout 10 s, RLIMIT_CPU/RLIMIT_AS, env без секретов (не security boundary).
- **Rubric:** независимый судья (не оператор/автор), **один и тот же для всех трёх**, только слепой пакет (blind_id, задача, сообщения, рубрика, ответ; без имён конфигураций; `blind-map.json` судье не показывать). `task_score = 100 × Σ(points×weight) / Σ(2×weight)`; якоря фиксированы в `suite.json` и не меняются после прогона.
- **Quality** = `Σ(weight×task_score)/Σ(weight)` (вес задачи = 1). Доп. отчёт по языкам/категориям.

### 4.2 Speed: cold и warm

- **Cold** = модель **не резидентна** (unload/stop подтверждён, ready=false), затем первый perf-запрос: `cold_first_token_s` = t0 холодного цикла → первый токен (api: t0 запроса→TTFT; process: t0→start_cmd→ready→TTFT); `load_s` = t0→readiness. **2 цикла**, медиана. Модель unload между циклами. **OS page cache не очищается** (purge требует sudo) — это cold model load, не cold disk.
- **Warm** = модель загружена и перед этим был хотя бы один завершённый запрос; cold-циклы в конце прогона, чтобы не греть модель перед warm.
- **Probes:** филлер до `ctx − 1024` токенов; `max_tokens=128`, `temperature=0`, `seed=42`, stream; contexts **4K/32K/262K** + exploratory 512K/1M (только если ≤ max_context конфигурации; E1a: skipped). 2 warm-реплики; если разброс decode или TTFT > 10% — третий прогон; в таблицу — median. Метрики: TTFT, prefill tok/s (`prompt_tokens/TTFT`), decode tok/s (usage или delta-счётчик; метод фиксируется), total, `fill_ratio = prompt_tokens/(ctx−reserve)`.
- **Speed-компонента считается на 32K** (наиболее показательный обязательный контекст): `D = decode_warm(cand)/decode_warm(E1a)`, `P = prefill_warm(cand)/prefill_warm(E1a)`, `Tw = TTFT_warm(E1a)/TTFT_warm(cand)`, `Tc = cold_first_token(E1a)/cold_first_token(cand)`. Считается только при наличии всех четырёх и E1a-baseline.

### 4.3 Context coverage и long-context retrieval

- **A-21 (бюджет ответа зонда):** `long_context.probe_max_tokens` в `suite.json`, default **256** (было жёстко 32). Причина: E1b (Qwen4 reasoning) обрезал ответы на 32 токенах — `АРГОН-731`, `СИ`, `QUART` (run `bench/qwen4-bakeoff/e1b/20261229T154555-ce27`); 2/4 pass — артефакт лимита, не retrieval failure. Harness v1.0.2 читает `probe_max_tokens` и пишет его в results/entries; в записи probe добавлены `completion_tokens`/`finish_reason`. **`--phases probes`** (A-21) перезапускает только калибровку + probes + cleanup (quality/perf не трогает): E1b probe re-run — `--phases probes`; E1c — полный прогон с `probe_max_tokens=256`. `results.json` получает `phases`, `requested_phases`, `status=completed_partial` для частичного прогона; summarize трактует отсутствующие компоненты как null.
- **Обязательные 4K/32K/262K; exploratory 512K/1M.** На обязательных — 4 зонда (RU early/late, EN early/late; depth 0.2/0.8), на exploratory — 2 (RU/EN late). Филлер — детерминированный корпус RU/EN, токен-калибровка по usage. **`fill_ratio` обязан быть ≥ 0.90** (usage `prompt_tokens`); иначе один пересчёт; usage отсутствует → `fill_unverified`, зонд не засчитывается.
- **Pass-правило обязательного ctx:** ≥3/4 и ≥1/2 в каждом языке. **Verified max context:** 262K — только при pass-правиле; 512K — если 262K verified и 2/2 на 512K; 1M — если 512K verified и 2/2 на 1M. **512K/1M — exploratory: verified/not verified; в scoring идут только verified; unverified не рекламировать.** E1a на 512K/1M — `skipped` (не verified).
- Контекстный компонент: 262K=70, 512K=85, 1M=100; только verified; gate ≥70 (E1a по построению 70).
- Perf-промпты на обязательных ctx тоже обязаны иметь fill_ratio ≥ 0.90; иначе G3 не пройден (запись/повтор с новым фиксированным промптом — только по правилам harness, иначе partial).

### 4.4 Диск

- `du -sk` по `disk_paths` (веса) и `cache_paths` (SSD-кэш) **до и после**; `df -k` для `/` и `/Volumes/120`; `cache_delta_mib`. Отсутствующий путь → `exists=false` (не выдумывать). Ожидания [Г]: E1a ~24 GiB; E1b ~26.2 GiB + 12–16 GiB (кэш растёт на 512K/1M); E1c 24.9 GiB.
- **Диск не входит в веса v1.0.2** — это отчётность и gate D1: победитель остаётся на `/`; проигравшие — на `/Volumes/120`, **если помещаются**; 37 GiB может не вместить оба (~50 GiB) → lead/пользователь решает, что архивировать/оставить; **удаление — только отдельным явным «да» (AP-04)**, хэши/квитанции архива фиксируются.
- Кэш E1b (12–16 GiB) — верхняя оценка [Г]; фактический рост измеряется (512K/1M прогоны увеличат кэш).

### 4.5 Ресурсы (peak + stop)

- Sampler каждые **2 с**: summed RSS и `phys_footprint` атрибутированных процессов (regex `process_patterns`), system free RAM (vm_stat free+speculative — диагностика), **available = free+speculative+inactive** (stop-метрика A-13), wired, compressed, swap used и **swap_delta_mib** от baseline окна, `kern.memorystatus_vm_pressure_level` (fallback `memory_pressure -Q` free%), CPU% matched, loadavg 1/5/15, Metal device budget (`recommendedMaxWorkingSetSize`; **не** системное GPU-потребление). Пишутся peaks: RSS, footprint, swap delta, CPU%, max pressure, **min available (stop)**, min free (диагностика), max loadavg. Если атрибутируемых процессов нет — peak = unavailable (не 0!).
- **Stop T-08 (поправки A-13..A-19):** **available (free+spec+inactive) < 384 MiB** — стоп только после **3 последовательных сэмплов** подряд (`persistence_samples=3`, ~6 с при 2 с сэмплинге); **swap_delta > 8192 MiB** (A-19: потолок runaway-свопа; обычный рост swap — это снятие давления, не стоп) — так же 3 последовательных сэмпла; **pressure_level ≥ 4 (critical) в A-17** — тоже стоп только после **3 последовательных сэмплов** (не сразу); level 2/4 события фиксируются (`pressure_warning_samples`, `pressure_critical_samples`, max), сами по себе **не стоп**; fallback memfree_pct < 8% (если pressure sysctl недоступен) — 3 сэмпла; free_mib/free_only — только диагностика; load/readiness > 600 s; TTFT deadline 2640 s; prefill 1440 s; total request 3600 s; idle > 300 s. Пороги берутся из `suite.json resources.stop` (A-19: 384/8192); harness v1.0.1; срабатывание → `aborted_by_stop`, exit 2, partial evidence; guard остаётся главным stop-механизмом; после memory-STOP новые сценарии в окне не запускаются. OOM/engine crash → `failed`, не скрывать.
- **Поправка A-13 (2026-12-29):** на этом Mac `free_mib < 1024` срабатывал на idle до старта любой модели (guard: STOP_CONDITION_ALREADY_ACTIVE, observed free_ram 397.6). Idle-снимок: free_mib=296.8, available=8694.2, pressure=1/normal, memfree_pct=72%, swap_used=3410, delta=0, heavy=0; 2026-12-28 free_mib был 1475. Поэтому stop-правило переведено на `available_mib < 1024`; `min_available_mib` фиксируется в пиках, `min_free_mib` остаётся для диагностики. guard/протокол обновляет e1h-engineer; harness реализует то же правило: `min_available_mib` в peaks, legacy-ключ `free_mib` в stop-конфиге читается как порог available.
- **Поправка A-14 (2026-12-29):** при реальной загрузке E1a (qwen4-35b-a3b) available_mib кратковременно падал до 694.1 (1 сэмпл), затем 1369.2; pressure=2 (warning) во время загрузки, затем 1; swap_delta +71.8 → +235.6 → устойчиво +635; steady-state: available 2144.6, pressure 1, free 257.2, wired 18209, compressed 1567; idle до загрузки available 10924.9. Одиночные просадки/ warning — нормальная загрузка, не повод для stop. Поэтому: available/swap/memfree-пороги — только 3 последовательных сэмпла; pressure 4 (critical) — сразу, pressure 2 — только фиксация; `min_available_mib` и dips пишутся всегда (peak), `pressure_warning_samples` — в resources. harness: `persistence_samples` (default 3) в `resources.stop`.
- **Поправка A-15 (2026-12-29):** полный прогон E1a остановился на guard-правиле available из-за нормальной осцилляции загрузки: 13338 → 5254 → 737 → 2778 → 888 → 971 → 758 (3 сэмпла <1024 подряд) при pressure=2 (warning) и swap_delta=1161, модель ещё грузилась; устойчивое состояние после загрузки: available 2144–2606, pressure 1. Обычная загрузка даёт минимум 694–737 MiB available и swap +1161 MiB — это не утечка. Пороги пересчитаны: `min_available_mib` 1024 → 512, `swap_delta_mib` 1024 → 1536; оба по-прежнему требуют 3 последовательных сэмпла; pressure 4 (critical) — сразу, 2 (warning) — только фиксация.
- **Поправка A-21 (2026-12-29) + harness v1.0.2:** длинные probes обрезались на `max_tokens=32` (Qwen4 reasoning): E1b run `20261229T154555-ce27` дал ответы `АРГОН-731`/`СИ`/`QUART` при корректных `fill_ratio` 0.94–0.977; 2/4 pass — артефакт лимита. Бюджет вынесен в `suite.json long_context.probe_max_tokens` = **256** (default в harness 256); записан в results/entries вместе с `completion_tokens`/`finish_reason`. Добавлен **`--phases`** (quality,calib,perf_warm,probes,perf_cold; default all): `--phases probes` = калибровка + probes + cleanup, статус `completed_partial`, `phases`/`requested_phases` в results.json; summarize/summary-совместимость сохранена (отсутствующие фазы → null). E1b probe re-run: `--phases probes`; E1c: полный прогон с probe_max_tokens 256. Также e1b `process_patterns` включает `macos-arm64-metal4/bin/strata` и `e1b_strata_serve.sh` (реальный argv; peak RSS/footprint E1b: guard 13551.8/17288.0 MiB; прошлая атрибуция 218/180 MiB была неверной).
- **Поправка A-19 (2026-12-29):** E1a' (MTP-off baseline) упёрся в harness/guard `swap_delta > 3072` через ~200 с после 13 quality-задач, хотя машина работала нормально: `guard-e1a-nomtp-20261229T120158Z-12291.jsonl`: swap 6660 → 7329 (19 с) → 8083 (38 с) → 8641 (57 с) → 8955 (95 с) → 9273 (133 с) → 9490 (189 с) → 9799 (199 с); available 793–1016 MiB; pressure 2 (warning); ~46 tok/s; сервер отвечает. Это обычный swap на macOS-хосте 24 GiB с ~15 GB моделью и фоновыми приложениями: swap — средство снятия давления, а не утечка; порог 3072 слишком низкий. **A-19:** `swap_delta_mib` 3072 → **8192** (потолок runaway-свопа, 8 GiB), по-прежнему **3 последовательных сэмпла**; available < 384 — 3 сэмпла; pressure ≥ 4 — 3 сэмпла (A-17); one-heavy/preflight — immediate. `suite.json resources.stop` = 384/8192/4/3; harness читает порог оттуда (selftest-конфиг обновлён на 8192).
- **Поправка A-17 (2026-12-29):** E1a run #6 остановился в guard на одиночном транзиентном сэмпле pressure critical (guard log `guard-e1a-20261229T114217Z-92281.jsonl`): avail 13142 p1 → 14216 p1 → **615.6 p4** swap +500.7 (stop) → **991.5 p1** swap +896.1 (восстановилось, модель loaded/ready). Поэтому **все memory stop-правила** (available < 384, swap_delta > 3072, pressure ≥ 4, memfree fallback) требуют **3 последовательных сэмплов** (`persistence_samples=3`); pressure 4 больше не immediate; level 2/4 — только фиксация (`pressure_warning_samples`, ≥4 дополнительно `pressure_critical_samples`); one-heavy/preflight остаются immediate. harness `_triggers`: счётчик `pressure` в `_persist`; `suite.json resources.stop` = 384/3072/4/3. guard/protocol обновляет e1h-engineer.
- **Поправка A-16 (2026-12-29) + harness v1.0.1:** E1a run #5 (harness под guard v1.1.3) аварийно завершился после 5 quality-ответов: `swap_delta_mib 1536.4 > 1536` (3 сэмпла), при этом pressure ≤2, available min 581.3 MiB, swap delta peak 1624 MiB, guard-сэмплы здоровы (available 574–3500, pressure 1–2), 5 задач успели выполниться. Swap-delta зависит от baseline окна (baseline fell 7945→6411 after unload), поэтому абсолютный порог 1536 слишком жёсткий, а 512 был близко. **A-16:** `min_available_mib` 512 → **384**, `swap_delta_mib` 1536 → **3072**; persistence 3 и pressure 4/2 без изменений; `suite.json resources.stop` = 384/3072/4/3. **Harness 1.0.1 fixes:** (1) `/running` — список dict-записей, сравнение по имени модели (`model`/`name`), своя модель больше не считается foreign; unload/cleanup проходит; чужая модель по-прежнему блокирует unload; (2) `footprint -p PID -f bytes` печатает `Footprint: 51446432 B (16384 bytes per page)` — парсер `Footprint: <n> <B|KB|MB|GB>`, peak `phys_footprint` больше не 0.0; (3) пороги A-16. Selftest дополнен: unload own/foreign, footprint parser + реальный `footprint(self pid)`, A-16 пороги.
- **Peak memory (для матрицы)** = peak `phys_footprint` суммы своих процессов (GiB); RSS пишется отдельно (mmap-веса могут завышать RSS; footprint точнее). Если footprint недоступен — RSS-прокси с пометкой, решение verifier.

### 4.6 Reliability и cleanup

- 5 пунктов × 20: (1) cold loads 2/2 успешны (≤600 s); (2) cleanup/unload своей конфигурации подтверждён; (3) обязательные 4K/32K/262K прошли без ошибок/ретраев и без stop; (4) lifecycle/stop/cleanup документирован и проверен (E1-H evidence для E1b/E1c); (5) лицензия допускает локальное использование, версия/SHA-256 зафиксированы. Gate ≥ 80.
- Cleanup proof: `/running`, `/api/ps`, `lms ps --json` пусты (все движки), нет orphan-процессов своего target, swap/free к baseline (в пределах stop-порогов), чужие не убиты; `cleanup.passed=true`; без этого окно не закрывается и следующее не стартует.
<!-- block:end id="bakeoff.harness" -->

<!-- block:begin id="bakeoff.matrix" -->
## 5. Матрица решения (pre-registered; **не результаты**)

**Владелец:** независимый **verifier рекомендует → lead подписывает → пользователь AP-08 (финальное keep/remove)**. Если AP-08 не получен — остаётся текущая. Удаление/архив — отдельное «да» (AP-04/AP-07). Verifier не автор/оператор.

### 5.1 Жёсткие gates (для challenger; все обязательны)

| Gate | Условие |
|---|---|
| G1 одна тяжёлая | ни одного второго heavy/модели во всех движках во время окна (guard + `/running`/`/api/ps`/`lms ps`/ps) |
| G2 память/стабильность | нет OOM, stop-триггеров T-08 (A-13..A-19: available_mib < 384 MiB, swap_delta > 8192 MiB, pressure ≥ 4 — все memory-правила требуют 3 последовательных сэмплов; level 2/4 фиксируются, не стоп; one-heavy/preflight — сразу), forced kill; все обязательные прогоны завершены; peak footprint ≤ 17.76 GiB; guard-лог чист |
| G3 обязательные контексты | 4K/32K/262K perf+probes успешны; fill_ratio ≥ 0.90 (usage есть) на обязательных probes и perf; без ретраев (кроме предписанного пересчёта филлера) |
| G4 retrieval | на каждом из 4K/32K/262K: ≥3/4 зондов и ≥1/2 в каждом языке |
| G5 совместимость формата/tool | S-EN-02 — валидный tool call; все 32 quality-задачи выполнены; deterministic-проверки исполнены; rubric-пакет полный |
| G6 cleanup | своя выгрузка/остановка; `/running`/`/api/ps`/`lms ps` пусты; нет orphan; swap/free к baseline в пределах T-08; чужие не убиты; cleanup proof |
| G7 runtime/license | stop/cleanup документирован и проверен; версии/SHA-256 записаны; лицензия допускает локальное использование; для E1b/E1c — pass E1-H self-test |
| G8 правда о контексте | 512K/1M заявляются только как verified (pass-правило); unverified не рекламируются и не входят в scoring |
| G9 cold+warm perf | cold 2 цикла (медиана) и warm 2 реплики (третий при разбросе >10%) на 4K/32K/262K; cold доступен (иначе Speed=null → не квалифицируется) |
| G10 валидность окна | окно под guard v1.1.0+ (A-13; E1b/E1c — `--engine-profile`), лог есть, sampling gap >6 s необъяснённых нет; E1a-baseline свежий (условия §3.3) |
| D1 диск | размеры измерены (du до/после); победитель остаётся на `/`; проигравшие архивируются на `/Volumes/120` по мере вместимости; без удаления без явного «да» |

### 5.2 Веса, формулы, пороги

| Категория | Вес | Оценка 0–100 | Порог |
|---|---|---|---|
| Quality | 35 | `Σ(weight×task_score)/Σ(weight)` по 32 задачам | ≥50 и ≥ E1a−5; RU ≥40, EN ≥40 и каждый язык ≥ E1a_lang−10 |
| Speed | 25 | `100 × (0.30·min(D,2) + 0.25·min(P,2) + 0.15·min(Tw,2) + 0.30·min(Tc,2)) / 2` (32K; E1a=50 при паритете) | ≥45 и D, P, Tw, Tc ≥ 0.90 |
| Verified max context | 15 | 262K=70; 512K=85; 1M=100 (только verified) | ≥70 |
| Peak memory | 10 | ≤14 GiB=100; ≤15=90; ≤16=80; ≤17=70; ≤17.76=60; >17.76=fail | ≤17.76 GiB (peak footprint) |
| Operational reliability | 15 | 5 пунктов × 20 (§4.6) | ≥80 |

`Total = Σ(weight × score)/100`. Веса в сумме 100; все компоненты обязательны (null → не квалифицируется). Speed-компоненты: D=decode_warm cand/E1a, P=prefill_warm cand/E1a, Tw=TTFT_warm E1a/cand, Tc=cold_first_token E1a/cand, все на 32K; E1a=50 при паритете (ratio cap 2).

### 5.3 Повторы, seed, параметры (одни для всех)

- Quality: `temperature=0`, `seed=42`, `max_tokens=2048`, non-stream, 1 прогон/задача. Performance: `temperature=0`, `seed=42`, `max_tokens=128`, stream, 2 warm реплики (третий при разбросе >10%), 2 cold цикла. Probes: `temperature=0`, `seed=42`, `max_tokens=256` (`suite.json long_context.probe_max_tokens`, A-21; было 32), stream. `seed` не поддержан — записать; промпты фиксированы; **авто-ретраев нет** (исключение — предписанный пересчёт филлера при fill<0.90, фиксируется).
- Один harness/seed/temperature/max_tokens/судья/набор промптов для всех трёх; порядок E1a→E1b→E1c; E1a-baseline — свежий (§3.3). `--dry-run`/`--self-test` — только механика, не результат.

### 5.4 Tie rule / clear advantage

- Побеждает challenger только при **всех gates** и **`Total ≥ E1a + 5.0`**. Если квалифицировались оба challenger'а — берётся с большим Total; если разница ≤ 1.0 балла — приоритет у E1a (incumbent); если challenger'ы в пределах 1.0 друг от друга — выше Quality, затем verified max context, затем E1a; если никто не набрал E1a+5 — остаётся E1a. Рекомендация verifier «оставить текущую» допустима и не требует замены. Итог фиксируется в отчёте `docs/qwen4-bakeoff-report.md` (позже) с числами/ссылками на артефакты; выводы не выходят за данные.
- **Решение:** verifier рекомендует → lead подписывает → пользователь AP-08 (keep/remove). После AP-08: проигравшие — на `/Volumes/120` (что влезает; 37 GiB против ~50 GiB обоих — решает пользователь; ничего не удалять без отдельного «да»); победитель — одна Qwen-конфигурация; Muse остаётся дефолтом; экспозиция в DSH — отдельно (T-04a/ADR A-12/HMR).
<!-- block:end id="bakeoff.matrix" -->

<!-- block:begin id="bakeoff.dod" -->
## 6. Артефакты, verifier, DoD, зависимости

- **Артефакты:** `bench/qwen4-bakeoff/<config>/<run-id>/{results.json, results.md, resources.jsonl, responses/, rubric-answers.jsonl}`; `blind-map.json`; `judge-pack-<ts>.json`; `verdicts-applied.json`; `summary-<ts>.json`; `bench/qwen4-bakeoff/selftest-2026-12-29.json` (уже есть — только механика, fake endpoint, **не результат модели**); `docs/qwen4-bakeoff-report.md` — позже, после прогонов. Guard-логи — `bench/qwen4-bakeoff/<config>-<ts>.samples.jsonl` (вне harness, через `--wrap --out`).
- **Verifier проверяет:** `--check-only`; неизменность suite (sha256) после регистрации; полный список 32 задач/без ретраев; повторный прогон deterministic-проверок по сохранённым ответам; слепой пакет без меток конфигураций, полные вердикты, один судья; cold/warm-условия и fill_ratio; 4/4 зонда и verified max context; ресурсные сэмплы (дыр >6 с нет), peaks, stop/cleanup proof, чужие не тронуты; диск до/после; пересчёт матрицы из артефактов; gates/tie применены; отчёт не скрывает провалы.
- **DoD:** E1-H pass self-test до E1b/E1c; по каждому окну — отдельное «да» + guard-лог; 4K/32K/262K пройдены; все gates; свежий E1a; 32 quality-задачи + rubric-вердикты; `Total ≥ E1a + 5` для победителя (или «оставить E1a»); AP-08; архив/удаление — отдельными «да»; DSH-профиль/сервисы/guard/протокол не изменены (guard/протокол — отдельный e1h-engineer). **Частичный прогон `--phases probes`** допустим только как re-run probes (E1b, A-21): quality/perf берутся из полного прогона той же конфигурации, `phases`/`status=completed_partial` фиксируются; вердикт verifier обязателен.
- **Зависимости/остаток:** (1) **E1-H guard v1.1.0 готов** — self-test 28/28, evidence/margin приложить к отчёту (не менять margin тихо); (2) installer — докачать E1b/E1c, заполнить `targets.json` (URL/модель — Strata 10101, LiteRT 9379; ready_url/ready_contains, process_patterns, start/stop, disk/cache, license, SHA-256) и приложить install/launch notes; (3) отдельные «да» на окна; (4) прогоны E1a→E1b→E1c, судья, verifier, отчёт; (5) AP-08, архив на `/Volumes/120`. До этого **результатов нет**; единственный исполненный артефакт — `selftest-2026-12-29.json` (fake endpoint, без тяжёлой модели) + e1h self-test guard.
<!-- block:end id="bakeoff.dod" -->
