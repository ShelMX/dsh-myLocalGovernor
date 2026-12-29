# Протокол замеров локального LLM-контура DSH (M0-T08)

**Статус:** [П] протокол готов к gate-ревью; живые замеры в M0-T08 **не выполнялись**. Документ описывает, что и как измерять в согласованных окнах T-14, T-15, M3-T03, M3-T04, M3-T05 и как результаты питают admission/A-04b.
**Дата:** 2026-12-28. **Автор:** tester/architect (M0-T08).
**Проект:** репозиторий `dsh-myLocalGovernor`. **Площадка:** MacBook M4 Pro (Mac16,8, 12 CPU), 24 ГБ unified memory, macOS 26.5.2 (build 25F84) [Ф, dry-run 2026-12-28 22:16 MSK].
**Связанные документы:** [мастер-план](local-llm-master-plan.md) (далее План): §3 (аренды/TTL/допуск), §5 (модели/24 ГБ/замеры), §6 (M3, тесты и замеры), §7 (M0-T08), Приложение A (AC-27…AC-31, AC-34, AC-36); план-вход: текущее состояние; [журнал решений](decision-log.md); плейбук.
**Артефакты M0-T08:** этот документ; read-only guard scripts/measure_guard.py; доказательство dry-run bench/measurement-guard-dryrun-2026-12-28.json.
**Теги:** [Ф] — проверенный факт; [Р] — зафиксированное решение/правило Плана; [Г] — гипотеза/требует проверки; [П] — предложение протокола (не факт и не решение пользователя).


---

## 1. Цель, границы и что НЕ измеряется сейчас

**Цель.** Один воспроизводимый протокол, по которому tester/verifier получает для **всех 19 DSH-exposed записей** (5 тяжёлых llama-swap + 8 Ollama + 6 LM Studio) и дополнительных сущностей (d3.1-nano:latest 4096/8192/default, embeddings, heavy+decision/embedding, heavy+sidecar, A→B, placement, LM Studio load/JIT, llama-swap TTL, Fermion stop/PGID/RAM, old-stack baseline M3-T05) сравнимые числа `resident/KV/prefill/TTFT/decode`/`contextWindow` и доказательства соблюдения stop/cleanup-правил. Результаты — вход M3-T03, допуска памяти (M2), A-04a/b (M5) и M4/M7 exposure-gate.

**В M0-T08 сделано только это:** написан протокол; написан и проверен read-only guard; выполнен `--dry-run` (односнимковый отчёт) и compile check; доказательство состояния — measurement-guard-dryrun-2026-12-28.json.

**В M0-T08 НЕ делалось [Ф]:** ни одной загрузки/выгрузки модели; ни одного изменения конфигов, launchd-сервисов, профиля DSH, home patch, reflex-конфига, весов/архивов; ни одного обращения за пределы loopback; governor daemon не запускался; T-14/T-15/M3-сессии не проводились. Все значения ниже — определения, команды и критерии, а не результаты замеров; в матрице покрытия статус всех живых строк — **не измерено**.

**Вне scope протокола:** изменение прод-профиля DSH и home patch, cutover, правка `config/llama-swap.yaml`, `ttl:900`, TTL/preempt-политик governor, установка/обновление движков, rerank (M8), Strata/MLX/native Fermion (M8), серверный лейн, UI-страница, ComfyUI (TCC).

> **Planned E1 extension — not implemented yet (v0.5.2).** Этот протокол и `scripts/measure_guard.py` сейчас **не покрывают** Strata-Metal и LiteRT-LM (Strata/MLX/native Fermion остаются вне scope §1; guard распознаёт только `llama-server`/`fermion serve` и смотрит llama-swap/Ollama/LM Studio). До **любого** окна E1b/E1c обязателен gate **E1-H**: (1) расширить протокол и guard на процессы/порты/PID-PGID Strata/LiteRT, атрибуцию RSS/Metal по процессу/движку, контроль «одна тяжёлая модель» между всеми движками, stop/cleanup и self-test; (2) подготовить evidence/рекомендацию по `metal_margin` по Muse/E1a; **изменение margin/исключения — только AP-09 пользователя** (Muse ~17,3 GiB @262K q8 — калибровочное свидетельство, не жёсткий потолок; новые конфигурации fail-closed до AP-09). E1a может идти на существующем guard. В v0.5.1/v0.5.2 guard/протокол **не изменялись**; это только заявление о планируемом расширении.

**Что не измеряется в T-08 (и почему):**
- системное GPU-потребление Mac целиком (нет read-only API без `powermetrics`/sudo; `MTLCreateSystemDefaultDevice` даёт только бюджет, не текущее потребление) [Г];
- качество ответов моделей (это parity/quality-фикстуры M3-T03/T-13; здесь только capability-пробы и фиксация токенов/схем);
- поведение llama-swap «B вытесняет A без явной выгрузки»: в прод-конфиге нет `groups`, а два тяжёлых одновременно запрещены инвариантом; вопрос [Г] для M2/ADR-теста на безопасной копии;
- DSH end-to-end (провайдер-row, HMR, SSE/tools/timeouts) — M0-T04a/T-04b, M4;
- долгий soak/утечки — M6 (AC-36), кроме короткого TTL-цикла в S10;
- DSH-часть таймаутов на уровне исходников установленного DSH — T-04a; протокол использует значения Плана [Р].

---

## 2. Инварианты, запреты, правила безопасности

1. **Одно окно = одно явное «да» пользователя** [Р]. «Да» фиксируется дословно в `decision-log.md` (A-04/A-10) и в карточке окна; оно ограничено списком моделей/сценариев/действий/времени и не переносится на следующее окно. Без «да» живые загрузки запрещены (blocked).
2. **Одна тяжёлая модель за раз** [Р]. «Тяжёлые» — 5 llama-swap моделей: `qwen4-35b-a3b`, `inkling-2-mini`, `muse-glimmer-1.5`, `molmoweb2`, `neutrino-2`. До любой загрузки: `llama-swap /running` пуст, `ollama /api/ps` пуст, `lms ps --json` = `[]`, heavy-процессов (дочерние llama-swap `llama-server`/`fermion serve` или процессы с путями моделей проекта) нет. Второй тяжёлый процесс/модель — немедленный STOP. Sidecar (Ollama/LM Studio decision/embedding) допустим **только** в сценарии heavy+sidecar и только из разрешённого списка; в остальных сценариях все движки должны быть пусты.
3. **Чужие загрузки не убиваются** [Р]. Если на старте окна что-то загружено или процесс не наш — `SKIP`/перенос окна, не выгрузка. Очистка после окна — только то, что загружено этим окном; для llama-swap — только когда `/running` в точности равен нашему списку, иначе per-model endpoint/ожидание TTL (см. §7).
4. **До окна и после окна — read-only baseline**: guard `--dry-run`, хэши конфигов/профиля/plist, состояния движков, список процессов, swap/free/pressure.
5. **Guard не мутирует**: только GET к loopback (127.0.0.1/localhost/::1; иные URL отклоняются), только чтение ОС-утилит; никаких POST/PUT/DELETE, load/unload, launchctl, правок файлов; `--dry-run` не открывает `--out` на запись (проверено: exit 64, файл не создан). В режиме `--wrap` guard может послать сигнал **только** собственной группе процессов запущенного им measurement-драйвера — не движкам.
6. **Прод-конфиг, TTL и профиль DSH не меняются** [Р]. `ttl:900`, `unloadTimeout:30`, `healthCheckTimeout:600` остаются как есть. Тесты с укороченным TTL/иным ctx для тяжёлых — только на **изолированной копии конфига и отдельном порту**, копия создаётся в `run/measure/<run_id>/`, хэш и diff копии фиксируются; прод-файл не трогается. Тест на копии не заменяет baseline продового `ttl:900` (S9).
7. **Секреты и тела промптов не пишутся** в артефакты/логи [Р]. В JSON — id фикстур/хэши/счётчики токенов, не тексты промптов и не изображения; ответы моделей — только метаданные (usage/finish_reason/наличие tool_calls/флаги capability), не содержимое. Секреты и заголовки не печатаются.
8. **Никаких автоматических повторов запросов** в замере: один сценарий = одна попытка; таймаут фиксируется как исход. Причина — second-order эффект: DSH default (300 с первый контент, `mode normal`, 5 retry) может повторять prefill и удвоить нагрузку/память; поэтому замеры идут в обход DSH-дефолтов, а provider-row с `retryPolicy {mode: normal, maxRetries: 0}` и таймаутами из конфига проверяется T-04a до любых DSH-прогонов [Р]/[П].
9. **Один писатель артефактов окна**: measurement-драйвер/оператор пишет `bench/<run_id>.json`, `bench/<run_id>.samples.jsonl`, `logs/measure-<run_id>/`; guard — только свой `--out` JSONL. Существующие артефакты не перезаписываются (новое имя run_id; `--out` без `--append` падает, если файл существует).
10. **Окно не начинается при грязном состоянии**; окно не закрывается без cleanup proof и verifier sign-off [Р].

**Falsification-инварианты (что сделает сравнение недействительным):**
- сравнение «нового» и старого стека при разных квантах/ctx/placement/входной длине/маршруте (bridge vs :8081) или при прогретой vs холодной модели;
- числа, снятые при уже загруженной посторонней модели, при `allow-loaded` без пометки, при незакрытом предыдущем окне;
- `memory_pressure` «free %» вместо `vm_stat` free RAM или наоборот — разные метрики;
- пропуски сэмплов >6 с (3× интервал) или отсутствие phase-маркеров, из-за которых TTFT нельзя привязать к сэмплам;
- ретраи/повторы prefill, скрытые в wall-clock;
- TTL-вывод по копии с укороченным TTL без пометки, либо по прод-`ttl:900` без выдержанного idle ≥ ttl+unloadTimeout;
- baseline old-stack, снятый **после** behavior-changing работ (недействителен; см. §8 S12).

---

## 3. Что и как измеряем: определения и единицы

Все определения ниже — [П], если не указано иное; они обязательны для драйвера и verifier. Команды read-only перечислены в §6.

### 3.1 Системная память (RAM/swap/pressure)

| Метрика | Определение/команда | Использование |
|---|---|---|
| `physical_ram_mib` | `sysctl -n hw.memsize` / 1048576 | контекст; текущий [Ф] 24576.0 MiB |
| `free_mib` | `(Pages free + Pages speculative) × page_size` из `vm_stat` | **stop-правило free RAM <1024 MiB**; name `free_ram` |
| `free_only_mib` | `Pages free × page_size` | диагностика (на macOS «free» почти всегда мал) |
| `available_mib` | `(Pages free + speculative + inactive) × page_size` | для интерпретации/допуска; **не** stop-порог |
| `wired_mib`, `compressed_mib`, `purgeable_mib` | соответствующие строки `vm_stat` | диагностика; compressor-рост — вторичный признак |
| `swap_used_mib` | `sysctl -n vm.swapusage`, поле `used` (M/G → MiB) | baseline и `swap_delta_mib = used − baseline` |
| `swap_total_mib`, `swap_free_mib` | `vm.swapusage` `total`/`free` | диагностика |
| `pressure_level` | `sysctl -n kern.memorystatus_vm_pressure_level`: 1=normal, 2=warning, 4=critical | **stop-правило: уровень ≥2**; `pressure_name` для отчёта |
| `memfree_pct` | `memory_pressure -Q` → `System-wide memory free percentage` | только fallback-порог при недоступном sysctl (<8%, как в `smoke_models.py` [Ф]) и диагностика; **не** «свободная RAM» |
| `loadavg` | `os.getloadavg()` / `sysctl -n vm.loadavg` | только диагностика; **не путать** с «load/readiness >600 с» (это время готовности модели, п. 3.4) |

[Ф] На 2026-12-28 22:16 MSK (снимок в артефакте): `free_mib ≈ 1475`, `free_only ≈ 1240`, `available ≈ 10608`, `swap_used ≈ 4074 MiB` (total 5120), `pressure_level=1`, `memory_pressure` free% = 83. Это иллюстрирует, что `memory_pressure` free% и `vm_stat` free — разные величины; смешивать нельзя. Текущее `swap_used` — историческое (swap на macOS не обнуляется после прошлых нагрузок), поэтому stop-условие всегда **относительно baseline окна**, а не абсолютное.
[Ф] `sysctl -n vm.memory_pressure` на этом хосте возвращает `0` (не уровень), тогда как `kern.memorystatus_vm_pressure_level` = 1. Governor-код использует `vm.memory_pressure` — его поле `pressure` будет пустым/0; замеры и guard используют `kern.memorystatus_vm_pressure_level`. Это расхождение зафиксировано для lead/M2/M6 (правка governor вне scope T-08).

**Стартовые stop-условия (конфиг; по Плану §6 «уточняются после первой сессии»)** [Р]/[П]:
- `swap_delta_mib > 1024` (ровно +1 GiB от baseline окна) — STOP по **одному** сэмплу (без подтверждения вторым сэмплом; безопаснее остановиться раньше);
- `free_mib < 1024` (свободная RAM <1 GiB) — STOP по одному сэмплу;
- `pressure_level ≥ 2` (warning/critical) — STOP; если sysctl недоступен, fallback `memfree_pct < 8`;
- `load/readiness > 600 s` (время до готовности движка, таймер драйвера) — STOP сценария;
- больше одной тяжёлой модели/процесса (`llama-swap /running` >1 или >1 heavy-процесса: дочерние llama-swap / процессы с путями моделей проекта; backend-хелперы LM Studio/Ollama, даже если бинарь называется `llama-server`, heavy не считаются) — STOP (нарушение инварианта);
- абсолютный дедлайн до первого токена >2640 с; очередь+drain >600 с; загрузка >600 с; prefill >1440 с; idle после первого токена >300 с — STOP сценария (таймеры драйвера; проектные значения Плана §3, не измерения);
- истечение таймаута сценария/`--max-seconds`, OOM/системное убийство, падение движка, ошибка сэмплера, просьба пользователя — STOP и запись.
Порог 1024 MiB/1 GiB не «подкручивается» в ходе сессии; изменение после первой сессии — только через checkpoint/ADR с записью [Р].
[Ф] На idle-хосте `free_mib` уже ~1.4 GiB — близко к порогу; метрика плавает на гигабайт от фоновой активности хоста (в ходе подготовки наблюдалось кратковременное падение ниже 1 GiB, и `--dry-run` корректно вернул exit 2 — окно в такой момент не стартует; зафиксированный снимок 22:16 — exit 0). Это осознанный fail-safe: окна проводятся на тихой машине; если `--dry-run` возвращает exit 2 из-за start-блокеров/порогов, сессия не стартует. При тяжёлой загрузке срабатывание порога — валидный результат («не влезает в бюджет»), а не повод молча поднять порог.

### 3.2 Metal

| Метрика | Как получить | Ограничение |
|---|---|---|
| `metal_budget_mib` | `MTLCreateSystemDefaultDevice().recommendedMaxWorkingSetSize` (ctypes, Metal.framework; guard делает это read-only) | только бюджет устройства, не потребление. [Ф] 18186.2 MiB (19 069 665 280 B), unified=true, Apple M4 Pro |
| `ollama_size_vram_mib` | `GET /api/ps` → `size_vram` (bytes) для загруженной модели | поле появляется только у загруженной модели |
| `engine_reported_*` | Ollama `/api/ps` `size`/`size_vram`; LM Studio `lms ps --json` (все поля возвращаются в артефакт); llama.cpp/Fermion — если движок отдаёт через штатные GET (`/metrics`, `/props`) без изменения конфига | для LM Studio/llama.cpp/Fermion состав полей памяти не подтверждён до загрузки — [Г]; не выдумывать, писать `null` и источник |
| `phys_footprint_mib` | `footprint -p <pid> -f bytes` (текстовый парс строки `Footprint:`), + `ps -o rss=` как `rss_mib` | unified memory: RSS/footprint включают разделяемую память; для mmap-весов (Qwen4 Engram lazy) это завышает «чистую» память; фиксировать метод |
| системное GPU-потребление | не измеряется | `powermetrics` требует прав; `currentAllocatedSize` процесса guard к системе не относится; [Г] |

[Ф] Текущий замер guard: `recommendedMaxWorkingSetSize = 18186.2 MiB ≈ 17.76 GiB ≈ 19.07 GB`; План/README говорят «≈18.2 GiB». Расхождение единиц (GiB vs GB) зафиксировать; в допуске использовать **измеренное** `metal_budget_mib` (18186.2 MiB) как консервативное значение, а не текст README [Г → проверить на gate]. Плановые margins 2 GiB RAM / 1 GiB Metal — стартовые defaults до калибровки (План §3); в этом протоколе не пересматриваются.

### 3.3 Память модели: resident, weights, KV

- **Процесс-атрибуция [П].** Модель загружается движком; resident считается по процессу(ам), принадлежащим этой загрузке:
  - *llama-swap (llama.cpp/Fermion)*: дочерний процесс `llama-server ...` или `fermion serve neutrino-2` с родителем = PID llama-swap; пишем `pid`, `ppid`, `pgid`, `args` (усечённо), `etime`.
  - *Ollama*: дочерний процесс `ollama`-runner под `ollama serve`, появившийся после запроса; сверять с `GET /api/ps` (`name`, `size`, `size_vram`, `context_length`, `expires_at`) и пиком RSS нового процесса.
  - *LM Studio*: дочерние engine-процессы, появившиеся/выросшие после загрузки; сверять с `lms ps --json` и `/api/v1/models.loaded_instances`.
  Если атрибуция неоднозначна (несколько новых процессов, нет дочернего) — записать `attribution=ambiguous`, перечислить PID и использовать `engine_reported` (Ollama `size`) или суммарный дельта-footprint; не выбирать удобное число молча.
- **`resident_load_mib(ctx)`** = пик суммарного `phys_footprint` атрибутированных процесс(ов) модели (и, если это LM Studio/Ollama-раннер, с учётом дельты демона) после загрузки и прогрева, **без длинной генерации** (KV пуст/мал), минус pre-load footprint тех же процессов (если они существовали до загрузки). Дополнительно всегда пишем `rss_mib`, `engine_reported_size_mib`, `engine_reported_size_vram_mib`, `processes[]`, `method` и `uncertainty_mib`.
- **`kv_bytes_per_token` / `kv_mib(ctx)` [П].** Замеряем `resident_load_mib` на сетке ctx модели `{4096, 32768, ctx_candidate}` (для тяжёлых — на изолированной копии с разным `-c`, см. §8 S1; для Ollama/LM Studio — `num_ctx`/`context_length` на запрос/загрузку). Наклон: `kv_bytes_per_token = (resident_load_mib(high) − resident_load_mib(low)) × 1048576 / (high − low)` (low=32768, high=ctx_candidate). Проверяем линейность по 4K/32K: если расхождение >10% или остаток >256 MiB — пишем `fit=piecewise`, не экстраполируем за пределы измеренного; для admission на не-сеточных ctx интерполируем только между измеренными точками, иначе `[Г]`. `kv_source`: `derived_resident_slope` | `engine_reported` (напр. Ollama `size` при разных ctx) | `unavailable`. Для Ollama дополнительно пишем `size` из `/api/ps` на каждом ctx — это engine-reported resident+KV.
- **Компоненты для admission** (используются в §9): `weights_resident_mib` = оценка свободного члена линейной регрессии `resident_load_mib(ctx)` или `resident_load(4096) − kv(4096)` (помечается `derived=true`; включает фиксированный per-engine overhead, если он не выделен отдельно); `overhead_mib` = дельта демона движка, не входящего в модель-процесс (Ollama/LM Studio), измеренная до/после; `instance_cost_mib(ctx) = resident_load_mib(ctx)` — **основной** вход допуска. Для mmap-весов (Qwen4 lazy Engram, флаг `--load-mode mmap --lazy-mode on`) отдельно фиксировать `file_backed_or_mmap` (если движок/`vmmap` доступно read-only) и не считать их полностью «резидентными» без пометки; решение, как учитывать mmap в допуске, — M2/ADR с review.
- **Пик vs после загрузки.** В `scenario.memory` пишем и `resident_load_mib` (после загрузки/прогрева), и `peak_epoch_mib` (пик footprint за сценарий из guard-сэмплов + boundary-снимков). Для stop-правил используется системный free/swap/pressure, а не footprint.

### 3.4 Время: load, TTFT, prefill, decode, switch

Все времена — по монотонным часам драйвера; в артефакт — секунды (3 знака) и ISO-время; драйвер пишет phase-маркеры с монотонным временем, совместимым с guard-сэмплами (общий источник — системные часы + monotonic_s в каждом сэмпле guard).

| Метрика | Определение |
|---|---|
| `t0` | момент отправки HTTP-запроса (stream=true) |
| `load_s` / `readiness_s` | `t0` → момент, когда движок сообщает готовность: llama-swap — `/running` содержит модель и `/health` бэкенда 200; Ollama — модель есть в `/api/ps`; LM Studio — `loaded_instances`/`lms ps` непусты. Плюс `load_s_total` (t0 → первый токен) и `request_wall_s` |
| `ttft_s` | `t0` → первый полученный SSE-чанк с любым токеном (включая reasoning); `first_content_s` — `t0` → первый непустой `delta.content` или `delta.tool_calls` (DSH-таймаут «первый контент» считает именно его; пишем оба) |
| `prefill_tokens` | из usage движка (`prompt_tokens`/`prompt_eval_count`/Ollama финальный чанк); если нет — токенизатор движка/оценка, с пометкой `method` |
| `prefill_s` | приоритетно engine-reported (`timings.prompt_ms/1000`, Ollama `prompt_eval_duration/1e9`); иначе `ttft_s − load_s − queue_s` с пометкой; `prefill_tok_s = prefill_tokens/prefill_s` |
| `decode_tok_s` | engine-reported (`predicted_per_second`, Ollama `eval_count/eval_duration`); иначе `(completion_tokens)/(end_s − ttft_s)`; пишем `completion_tokens`, `finish_reason`, `decode_method` |
| `queue_s` | время до принятия запроса движком/губернатором (в прямых замерах 0; в будущих DSH-замерах — из трейсов) |
| `switch_s` | (A→B) `t_first_token_B − t_end_last_token_A` при явной выгрузке A (см. S6), включая unload A + settle + load B + prefill B; отдельно `unload_A_s`, `unload_settle_s` |
| `load/readiness` | таймер `t_request_start → readiness`; >600 с — STOP (SLO Плана; не путать с `loadavg`!) |

**Условия сравнения [П]:** одинаковые фикстуры промпта/входа, `temperature=0`, `seed=0` (где поддерживается), `stream=true`, `max_tokens=128` (для decode; для prefill-свипа оставляем 128 токенов запаса), входные длины 4096/32768/`ctx_candidate` минус 512 запас; фактическое `prompt_tokens` из usage проверяется на ±2% от цели, иначе прогон `partial`/повтор с новым fixture (фиксируется). Для моделей с reasoning/thinking фиксируется, включён ли reasoning и какие токены считаются первым контентом. Повторы: 1 cold (включает load) + 2 warm; в таблицу — median warm и все значения; одиночные выбросы не отбрасываются молча. Один и тот же драйвер/фикстуры используются для M3-T03 и M3-T05 baseline.

**SLO-бюджеты и derivation `contextWindow`** ([Р] План §3/§6; [П] правила bisection):
- проектные стартовые: очередь+drain ≤600 с, загрузка ≤600 с, prefill ≤1440 с, абсолютный дедлайн до первого токена ≤2640 с, idle после первого токена ≤300 с; DSH provider `provider_idle_timeout_ms=2700000`, `provider_total_timeout_ms=3600000` (defaults из конфига, не константы), `retryPolicy {mode: normal, maxRetries: 0}` (всё проверяет T-04a; DSH-дефолт 300 с/5 retry не должен применяться к замерам).
- `contextWindow_slo(model, engine)` = максимальный ctx из проверенной сетки, при котором **все** условия выполнены: запрос успешен (HTTP 200, валидный ответ), `queue_s + drain_s ≤ 600 с`, `load_s ≤ 600 с`, `prefill_s ≤ 1440 с` (каждая граница отдельно, проектные SLO), `load_s + queue_s + prefill_s ≤ 2640 с` (абсолютный дедлайн до первого токена), полный `request_wall_s ≤ 3600 с` (provider total), ни одно stop-правило не сработало, KV/память стабильны, `sampling_gap` отсутствует/объяснён. Если `ctx_candidate` не проходит — бинарный поиск между последним успешным ctx (≥32768) и неуспешным (шаг: середина, до 4 итераций или пока разница ≤8192 токенов); записываются все точки, `limiting_factor` ∈ {ttft_deadline, total_timeout, memory/stop, engine_error, prefill, no_fit}; если причина — prefill/TTFT, это вход вопроса A-01/A-05 (уменьшить `contextWindow`/вход или поднять DSH idle; значение — после замеров, gate M3/M4) [Р].
- В DSH-row `contextWindow` = `contextWindow_slo` (не native, не 1M, не «заявленное»); `maxTokens` — отдельно, не 128K (конкретика M4/T-04a). Непомеренная/непрошедшая запись не выставляется (см. §9).
- **Методическая ловушка [П]:** для тяжёлых моделей `-c` в прод-конфиге фиксирован (262144 у 4 GGUF, 131072 у neutrino-2), поэтому «4K/32K/262K» для них — это две разные вещи: (a) длина входа на экспонированном сервисе с фиксированной KV-ёмкостью; (b) конфигурируемая KV-ёмкость на изолированной копии. Протокол требует **обе** (S1). Трактовка «4K/32K как длина входа» или «как ёмкость» должна быть подтверждена на gate; без этого DoD «4K/32K/262K» неоднозначен [Г].

### 3.5 Capability-пробы и фикстуры

Для каждой chat-записи фиксируем `declared` (capabilities из движка) и `probed` (факт в окне):
- `text`: короткий детерминированный запрос (`OK`-фикстура);
- `tools`: запрос с одним tool (`get_weather`/`bash`-совместимый), ожидаем `finish_reason=tool_calls`/`tool_calls[]`; сохраняем только `present/absent`, имена и `finish_reason`;
- `vision` (если заявлен): синтетическое маленькое PNG-изображение (фикстура из T-13; хэш, не байты) + вопрос о цвете/форме; фиксируем принято/отказ/ошибку;
- `reasoning` (если заявлен): проверяем наличие reasoning/thinking-поля и его влияние на `first_content_s`; сохраняем флаги и счётчики, не текст.
Capability-проба ≠ quality parity: golden fixtures (запросы/схемы/токены/ответы) создаются T-13/M3-T03; percent-parity проверяется в M3 (AC-28), не в T-08.
**Эмбеддинги:** фиксированный корпус из 24 текстов (EN/RU/медицинские/retrieval-пары) и 30 документов/10 запросов; хранится в `tests/fixtures/embeddings/` (T-13); в T-08 фиксируются только требования. Порог качества [П]: `dim` совпадает с выдачей `/api/embed`/`/v1/embeddings`; L2-норма 1.0±1e-3 (если движок нормализует; иначе фиксируем); косинус к old-stack вектору mean ≥0.999, min ≥0.995; retrieval recall@5 ≥ baseline −1 п.п.; детерминизм: два прогона, max |Δ| ≤1e-4. Порог не снижается молча; отклонение — отдельным решением reviewer.

### 3.6 Состояния движков (read-only)

| Движок | Команды/поля | Примечание |
|---|---|---|
| llama-swap (:8081) | `GET /health` (ожидается 200), `GET /running` (JSON `{"running":[...]}`), `GET /v1/models` (каталог: 5 id) | `/running` — источник «кто загружен»; прогрев/загрузка видны по появлению и `/health` бэкенда |
| bridge (:8080) | `GET /health` (200) | DSH-маршрут `local-llamacpp`: `:8080/v1` → llama-swap; замеры тяжёлых — через bridge (плюс атрибуция :8081) |
| Ollama (:11434) | `GET /api/ps` (`models[]`: `name`, `size`, `size_vram`, `context_length`, `expires_at`), `GET /api/tags` (каталог: 20 = 15 локальных + 5 cloud [Ф]) | метаданные `/api/show` — только вне guard (`POST /api/show` не загружает модель; guard остаётся GET-only) |
| LM Studio (:1234) | `GET /api/v1/models` (`loaded_instances[]` непустые = загружено; `max_context_length`; каталог 10 [Ф]); fallback `lms ps --json` (`[]`) | `lms load --help` подтверждает опции `--context-length`, `--gpu off|max|ratio`, `--identifier`, `--ttl` [Ф]; `lms unload` без `-a` — только свой id |
| Процессы | `ps -axo pid=,ppid=,pgid=,rss=,etime=,args=`; `footprint -p PID -f bytes` | heavy = дочерние процессы llama-swap (`llama-server`/`fermion serve`) или процессы с путями моделей проекта (`/local-llm-mac/models/`, `fermion serve neutrino-2`); backend-хелперы LM Studio/Ollama не считаются heavy |

---

## 4. Прибор: `scripts/measure_guard.py`

**Назначение.** Read-only guard/сэмплер для окон: проверяет стартовые блокеры, снимает системную память/Metal/состояния движков/процессы каждые 2 с, применяет stop-правила, пишет JSONL, при `--wrap` останавливает только свою measurement-команду.

**Режимы и коды выхода** (проверено 2026-12-28):

| Режим | Команда | Поведение | Exit |
|---|---|---|---|
| dry-run (по умолчанию) | `python3 scripts/measure_guard.py --dry-run` (или без флагов) | один снимок; печатает память/движки/список проверяемых правил; **не пишет файлы**, не делает POST, не грузит/не выгружает | 0 — нет активных stop-правил и start-блокеров; 2 — правило уже активно или старт заблокирован; 64 — ошибка CLI (в т.ч. `--out` с dry-run) |
| dry-run JSON | `python3 scripts/measure_guard.py --dry-run --json` | то же, машиночитаемый объект `schema=measure-guard-snapshot/v1` | те же |
| watch | `python3 scripts/measure_guard.py --watch --samples N` или `--duration S [--out file]` | сэмплит каждые 2.0 с (настраивается `--interval`, мин 0.5), печатает компактные строки; при stop — exit 2, событие `stop`; сам ничего не убивает/не выгружает; `--out` пишет JSONL (только новый файл, без `--append` — падает, если существует) | 0/2/3/64/130(Ctrl-C) |
| wrap (рекомендуется для окон) | `python3 scripts/measure_guard.py --wrap --interval 2.0 --baseline-swap-mib <pre> --out bench/<run>.samples.jsonl -- python3 <driver.py> ...` | драйвер запускается в собственной группе процессов (`start_new_session`), guard сэмплит; при stop/max-seconds шлёт SIGTERM только этой группе, через `--grace` (10 с) SIGKILL; движки не трогает; после завершения — финальный сэмпл | 0/2/3/64/124(max-seconds)/код ребёнка |
| preflight (внутри watch/wrap) | — | до старта: все движки достижимы, модели не загружены, heavy-процессов ≤1; иначе exit 3 (`PREFLIGHT_BLOCKED`) или 2 (`STOP_CONDITION_ALREADY_ACTIVE`) | 2/3 |

**Порог по умолчанию:** `--max-swap-delta-mib 1024`, `--min-free-mib 1024`, `--max-pressure-level 2`, `--min-memfree-pct 8` (fallback), `--interval 2.0`. `--baseline-swap-mib` — **обязательно передавать в окне** (иначе baseline = swap на старте guard; для dry-run это даёт delta=0 и не заменяет pre-window baseline). `--dry-run` с `--baseline-swap-mib` проверяет stop-условия относительно него; для post-cleanup используется `--max-swap-delta-mib 256` (см. §5.4).

**Что guard проверяет (dry-run перечисляет это в `would_check`):** swap_delta >1024 MiB; free (free+speculative) <1024 MiB; pressure level ≥2 (или fallback <8%); >1 heavy в `/running` или >1 heavy-процесса (дочерние llama-swap / проектные пути моделей; LM Studio/Ollama helper-бинари исключены); стартовые блокеры (недоступный движок/bridge, уже загруженные модели, >1 heavy-процесс). **Не входит в guard (driver-enforced, перечислено в `driver_enforced`):** load/readiness >600 с, абсолютный дедлайн первого токена ≤2640 с, очередь/load/prefill/idle-таймауты сценария, TTFT/decode, phase-маркеры, bisection `contextWindow`, join сэмплов.

**Формат JSONL (`--out`, watch/wrap):** первая строка `{"type":"start","mode":"watch|wrap","guard_version":"1.0.0","timestamp","baseline_swap_mib","baseline_source","argv"|"child_cmd"}`, далее сэмплы `{"type":"sample","timestamp","monotonic_s","swap_used_mib","swap_delta_mib","free_mib","free_only_mib","available_mib","wired_mib","compressed_mib","pressure_level","pressure_name","memfree_pct","loadavg","llama_swap_running","ollama_loaded":[{"name","size_mib","size_vram_mib","context_length"}],"lmstudio_loaded","heavy_process_count","triggers"}`, события `{"type":"stop"|"sampling_gap"|"interrupted"|"end"}`. При опоздании сэмплера >интервала пишется `sampling_gap{late_by_s}`; дыра >6 с помечает сценарий `partial` (если не объяснена в отчёте). В `wrap` дополнительно финальный сэмпл после остановки ребёнка.

**Гарантии кода (инварианты):** HTTP-хелпер принимает только `GET`, только `http://` loopback (127.0.0.1/localhost/::1), обходит env-прокси; нет HTTP-вызовов с методами кроме GET (grep по `scripts/measure_guard.py` не находит POST/PUT/PATCH/DELETE); нет `subprocess` с мутирующими командами; `--dry-run` отклоняет `--out/--append`; Metal-проба только читает `MTLCreateSystemDefaultDevice`; `--wrap` может сигналить лишь процессу-ребёнку, которого сам запустил. Скрипт не импортирует governor/плагин, не стартует daemon, не ходит в сеть дальше loopback.

**Dry-run доказательство (записано 2026-12-28 22:16 MSK; полностью — в JSON-артефакте):**
- `PYTHONPYCACHEPREFIX=/tmp/measure-guard-pycache-recorded python3 -m py_compile scripts/measure_guard.py` → **exit 0**;
- `python3 scripts/measure_guard.py --dry-run` → **exit 0**, `result: OK`;
- `python3 scripts/measure_guard.py --dry-run --json` → **exit 0**, `start_blockers: []`, `would_stop_now: []`;
- read-only self-test: `--watch --samples 1 --json --out /tmp/...` → exit 0 (3 JSONL-строки); `--wrap --max-seconds 10 --out /tmp/... -- true` → exit 0 (4 строки);
- `--dry-run --out /tmp/x` → **exit 64**, файл не создан;
- до/после всех команд: sha256 guard, `config/llama-swap.yaml`, plist-ов, профиля DSH, home patch (отсутствует), reflex-конфига — **не изменились**; `/running`=`[]`, `/api/ps`=`{"models":[]}`, `lms ps --json`=`[]`, heavy-процессов 0, набор launchctl-строк тот же.
- Снимок: macOS 26.5.2 arm64, Mac16,8 / Apple M4 Pro, RAM 24576 MiB; Metal budget 18186.2 MiB; free(free+spec) 1475.3 MiB, free_only 1240.3 MiB, available 10607.9 MiB; swap used 4073.88 MiB (baseline = текущий, delta 0), pressure 1/normal, memory_pressure free% 83%; llama-swap reachable, health ok, running [], catalog 5; Ollama reachable, loaded [], catalog 20; LM Studio reachable, loaded [], catalog 10; bridge reachable, health ok.
- **Вывод [Ф]:** dry-run guard читает состояние и перечисляет правила, не меняя состояние; DoD «dry-run не меняет состояние» воспроизводим командами из `verifier_must_reproduce` артефакта.

---

## 5. Окна, «да», stop и cleanup

### 5.1 Карточка окна (обязательна до старта)

`window_id` (напр. `m0-t14-2026-12-29T10-00`), задача/AC (T-14/T-15/M3-T03/M0-T04a/M3-T05), владелец (tester), approver (lead + пользователь, если нужно «да»), **дословная цитата «да»** с датой и ссылкой на decision-log/timeline, разрешённые модели и сценарии (явный список), разрешённые действия (load/unload через API движков, запуск measurement-драйвера, guard, очистка только своего), запрещённые действия, `baseline_ref` (guard dry-run JSON + хэши), время окна (начало/конец), порядок stop/cleanup, verifier (не автор). Без карточки с «да» окно не стартует. «Да» на T-14/T-15/T-04b/M3-T03/T-04a/M3-T05 — отдельные (A-04/A-10 OPEN) [Р].
Один сценарий = один прогон; допускается несколько сценариев в одном окне, если список разрешённых моделей/действий покрывает все, соблюдён инвариант «одна тяжёлая» и после каждого сценария выполняется cleanup. T-14/T-15 и полная сетка 19 записей могут быть разбиты на несколько окон (каждое со своим «да»); покрытие накапливается только по завершённым строкам.

### 5.2 Pre-window checklist (read-only; выполняется до «да» и повторно в начале окна)

```bash
cd <каталог-репозитория>
python3 scripts/measure_guard.py --dry-run            # exit 0, start_blockers пусты
python3 scripts/measure_guard.py --dry-run --json > /tmp/guard-pre-<run>.json   # (dry-run печатает в stdout; перенаправление файла — вне guard)
shasum -a 256 config/llama-swap.yaml config/com.example.llama-swap.plist config/com.example.dsh-image-bridge.plist \
  ~/.dsh/profiles/desktop/cordis.patch.yml \
  ~/Library/LaunchAgents/com.example.llama-swap.plist ~/Library/LaunchAgents/com.example.dsh-image-bridge.plist
curl -fsS http://127.0.0.1:8081/health; curl -fsS http://127.0.0.1:8081/running; curl -fsS http://127.0.0.1:8081/v1/models
curl -fsS http://127.0.0.1:11434/api/ps;     curl -fsS http://127.0.0.1:1234/api/v1/models; lms ps --json
ps -axo pid=,ppid=,pgid=,rss=,etime=,args= | grep -E 'llama-server|fermion|llama-swap|ollama|LM Studio' | grep -v grep
```
(Примечание: `--dry-run --json` можно просто сохранить вывод в артефакт; guard сам файл не создаёт.) Проверить: все движки idle, heavy-процессов 0, `--dry-run` exit 0; пользователь не полагается на локальные модели в этот момент; версии движков записаны (DSH Desktop 0.4.0-rc.1 / CLI 0.1.1-rc.2, Ollama 0.40.26, LM Studio 0.4.26+4, llama-swap v286, llama.cpp b13735/fd36a77, Fermion 0.3.43 — срез current-state [Ф]); baseline: swap_used, free_mib, available_mib, metal_budget_mib, pressure; `run_id`; прогноз стоимости сценария (по ранее измеренным `instance_cost_mib`, если есть; иначе пометка «первый замер — прогноза нет, fail-closed» [Р]); драйвер/guard готовы, `--out` указывает на новый файл.

### 5.3 Во время окна

- Запуск: `python3 scripts/measure_guard.py --wrap --interval 2.0 --baseline-swap-mib <pre> --out bench/<run>.samples.jsonl -- python3 <driver.py> --run-id <run> --window-card <card>` (guard сам проверит preflight; при блокерах exit 3). Для одного сценария можно `--watch --duration` без wrap, но тогда остановку драйвера обеспечивает оператор/драйвер; для защиты используем `--wrap`.
- Драйвер выполняет сценарии **последовательно**; перед каждой тяжёлой загрузкой проверяет `/running` пуст, heavy-процессов 0; после сценария — cleanup; один тяжёлый за раз. Sidecars — только в S6.
- Phase-маркеры в JSON драйвера (монотонные, `t_rel_s` к старту окна): `scenario_start`, `preflight_ok`, `request_sent`, `model_ready`, `first_any_token`, `first_content`, `stream_end`, `unload_start`, `unloaded`, `scenario_end`, `cleanup_check`. По ним guard-сэмплы (каждые 2 с, поле `monotonic_s`) привязываются к фазам; `sampling_gap` >6 с → сценарий `partial`, пока не объяснён.
- **STOP** (любое из §3.1/§3.4): guard печатает `STOP` и (в `--wrap`) шлёт SIGTERM группе драйвера; драйвер прекращает слать запросы; оператор НЕ убивает движки/чужие процессы; фиксирует `stop{rule,observed,threshold,sample_ts,phase}`, `status=aborted_by_stop`; далее cleanup (ниже). После memory-STOP (swap/free/pressure) новые сценарии в этом окне не запускаются; новое окно — только после cleanup и решения lead. После не-памятного STOP (таймаут prefill/load, engine error, context too big) допускается максимум один повтор в том же окне, если состояние чистое; повтор и причина записываются. При OOM/убийстве ОС/падении движка — `status=failed_oom|failed_engine`, полный дамп доступных сэмплов/логов; не скрывать.
- Таймаут клиента драйвера: на сценарий выставлять по SLO (например, load ≤600, first-token ≤2640, total ≤3600); по истечении — STOP и запись, без автоматического retry.

### 5.4 Cleanup после окна (обязателен до закрытия; критерии [Р]/[П])

1. Выгрузить **только своё**: llama-swap — `POST /api/models/unload` с телом `{}` только если `/running` в точности равен нашим моделям (иначе per-model unload, если v286 его поддерживает, иначе ждать TTL и не трогать чужие); Ollama — `ollama stop <tag>` (или `keep_alive:0` для модели, которую мы загрузили); LM Studio — `lms unload <identifier>` (не `-a`). Команды и exit-коды записать.
2. Подождать завершения (llama-swap `unloadTimeout:30`; TTL 900 не ждать, если разрешена явная выгрузка своих; если per-model API недоступен — окно планируется с учётом до 15 мин ожидания). Убийство процесса — только по ownership (S10), с проверкой PID/PGID/родителя; никогда `pkill` по имени.
3. Проверить и записать: `GET :8081/running` = `{"running":[]}`; `GET :11434/api/ps` = `{"models":[]}`; `lms ps --json` = `[]`; heavy-процессов (в смысле guard: дочерние llama-swap/проектные модели) 0; нет наших HTTP-соединений/дочерних процессов-сирот; `swap_used ≤ baseline + 256 MiB` (AC-27/План §6); `free_mib ≥ baseline_free − 512 MiB` (допуск [П]; План говорит «свободная память у baseline»); `pressure_level = 1` после ≥30 с покоя; `loadavg` вернулся к допороговому (информативно); хэши config/профиля/plist совпадают с pre-window; `df` не изменился существенно (если писались только логи).
4. Guard post-check: `python3 scripts/measure_guard.py --dry-run --baseline-swap-mib <pre> --max-swap-delta-mib 256 --min-free-mib <baseline_free-512>` → exit 0; приложить вывод/снимок. (Математически это проверяет swap ≤ baseline+256 и free ≥ baseline−512; pressure/движки — как в dry-run.)
5. Записать `cleanup` в session JSON: `{passed, unloaded[], commands[], checks{...}, post_snapshot{}, guard_post_exit, orphan_pids[], swap_delta_mib, free_delta_mib, config_hashes_equal, cleaned_at}`. Cleanup proof = этот блок + post-снимок + ссылка на артефакт. **Следующее окно запрещено, пока `cleanup.passed != true`**; при неудаче — `cleanup_failed`, блокер lead, разбор (не «спрятать»).

### 5.5 Неудачные/частичные сессии и verifier

- Каждая сессия (успешная, частичная, прерванная, провалившаяся, пропущенная на preflight) получает JSON с `status` и сохраняется; запрещено удалять/перезаписывать/подменять; в сводной таблице отражается как есть (`ok|partial|aborted_by_stop|failed_*|skipped_preflight|not_run`). Провал не считается покрытием; «не влезло» — валидный результат для A-04b, а не пропуск.
- **Verifier (не автор):** независимо запускает `--dry-run` (exit 0 на чистом стенде), сверяет exit-коды/вывод в JSON, пересчитывает `contextWindow_slo` из сохранённых метрик и сетки, проверяет: `sampling_interval_s==2.0`/фактические интервалы и дыры, join phase-маркеров, отсутствие HTTP-методов кроме GET в guard (чтение кода), хэши до/после, cleanup-критерии (AC-27), полноту строк матрицы, отсутствие секретов/тел промптов, соответствие лимитам SLO, baseline old-stack снят до behavior-changing работ. Подписывает `verifier`-блок в JSON и запись в timeline. **Reviewer** проверяет методологию/контрпримеры (не автор); **lead** закрывает только после sign-off. Автор не верифицирует свой результат [Р].

---

## 6. Read-only команды и запуск замеров

### 6.1 Зафиксированные (read-only) команды

```bash
# один снимок и проверяемые правила
python3 scripts/measure_guard.py --dry-run
python3 scripts/measure_guard.py --dry-run --json

# системная память (guard делает это сам; для ручной сверки)
sysctl -n hw.memsize
vm_stat
sysctl -n vm.swapusage
sysctl -n kern.memorystatus_vm_pressure_level
memory_pressure -Q
sysctl -n vm.loadavg

# металл (guard: Metal.framework)
# recommendedMaxWorkingSetSize -> 19069665280 B = 18186.2 MiB (2026-12-28)

# движки (GET only)
curl -fsS http://127.0.0.1:8081/health
curl -fsS http://127.0.0.1:8081/running
curl -fsS http://127.0.0.1:8081/v1/models
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:11434/api/ps
curl -fsS http://127.0.0.1:11434/api/tags
curl -fsS http://127.0.0.1:1234/api/v1/models
lms ps --json
# метаданные Ollama без загрузки (POST /api/show — не load; вне guard, с разрешения окна/read-only)
curl -fsS -X POST http://127.0.0.1:11434/api/show -H 'Content-Type: application/json' -d '{"name":"<tag>"}'
```
[Ф] Read-only `/api/show` 2026-12-28 (model_info.context_length): medgemma2=131072, lfm3=262144, gemma4:12b=262144, granite4.2:8b=131072, minicpm-v4.6=262144, qwen3.5:2b=262144, qwen3.5:0.8b=262144, translategemma:4b=131072, d3.1-nano=262144. LM Studio max_context_length: qwen/qwen3-4b-2507=262144, paddleocr-vl-1.5=131072, tinygemma3=131072, google/gemma-4-e2b=131072, openai/gpt-oss-20b=131072, nvidia/nemotron-3-nano-4b=1048576. Эмбеддинги: embeddinggemma-2/biomed model_info context=262144, embedding_length=512; nomic-embed-text=2048/768; qwen3-embedding:0.6b=32768/1024. Последние цифры — `model_info`, а не гарантия выхода эмбеддинга; выходная размерность снимается из ответа `/api/embed` в окне [Г].

### 6.2 Запросы для замеров (в окне; не выполнялись в M0-T08)

**Тяжёлые — экспонированный маршрут (через bridge :8080):**
```bash
curl -fsS -N -X POST http://127.0.0.1:8080/v1/chat/completions \
  -H 'Content-Type: application/json' -H 'Authorization: Bearer local' \
  -d '{"model":"muse-glimmer-1.5","stream":true,"temperature":0,"seed":0,"max_tokens":128,
       "messages":[{"role":"user","content":"<fixture: target input 4096/32768/262144 minus 512>"}]}'
# атрибуция движка (raw): тот же запрос на http://127.0.0.1:8081/v1/chat/completions
```
[Ф] bridge — WebP→PNG прокси на :8080 → llama-swap :8081; `Authorization: Bearer local` используется в `smoke_models.py`. Замеры через :8080 включают overhead bridge и совпадают с DSH-маршрутом; raw :8081 — для атрибуции задержки/движка.
**KV/ёмкость тяжёлых:** изолированная копия конфига (только для замера; прод не менять): скопировать `config/llama-swap.yaml` в `run/measure/<run_id>/llama-swap-<model>-c<ctx>.yaml`, оставить один `models`-ключ, изменить только `-c <ctx>` (и при необходимости `ttl`/`unloadTimeout` для оборота — записать diff), запустить `./bin/llama-swap --config <copy> --listen 127.0.0.1:8765` (порт проверить `lsof -nP -iTCP:8765`), остановить только свой процесс после проверки, прод :8081 не трогать; sha256 копии и diff — в артефакт; одновременно с прод-сервисом копия не должна держать вторую тяжёлую модель (сначала убедиться, что `/running` прод-сервиса пуст и heavy-процессов 0). Альтернатива для 4K/32K без копии — только длина входа на фиксированной KV; это не заменяет ёмкостный замер, см. §3.4.
**Ollama chat:** `POST http://127.0.0.1:11434/api/chat` с `stream:true`, `options:{num_ctx:<ctx>, num_predict:128, temperature:0, seed:0}`, `keep_alive:"10m"`, фикстурой; всегда передавать `num_ctx` явно (сервер запущен с `OLLAMA_CONTEXT_LENGTH=262144` [Ф]); финальный чанк даёт `prompt_eval_count`/`prompt_eval_duration`/`eval_count`/`eval_duration`/`load_duration`; после ответа — `GET /api/ps` (size/size_vram/context_length/expires_at); очистка — `ollama stop <tag>` (проверить `/api/ps` пуст). `keep_alive` в замере — только чтобы модель дожила до снятия метрик; это не боевая политика governor (safety horizon — M3/AC-11).
**Ollama embeddings:** `POST /api/embed` `{"model":"<tag>","input":[...],"options":{"num_ctx":<ctx>},"keep_alive":"10m"}`; batch 1/8/32 по 512 токенов; одиночный на 8192/2048/32768 (native cap, см. §7.4/S5).
**LM Studio:** явная загрузка `lms load -y -c <ctx> --identifier <run>_<model>_<ctx> [--gpu max|off|0.5] [--ttl <s>] <key>` (опции подтверждены `lms load --help` [Ф]) или `POST http://127.0.0.1:1234/api/v1/models/load {"model":"<key>","context_length":<ctx>}`; снять загруженное — `lms ps --json` и `GET /api/v1/models` (`loaded_instances`); чат `POST http://127.0.0.1:1234/v1/chat/completions` streaming; выгрузка `lms unload <identifier>` (не `-a`). JIT-путь — запрос `/v1/chat/completions` без предварительного load; фиксировать, что LM Studio выбрал (loaded_instances.config.context_length), `load_s`, resident, вытесняет ли JIT уже загруженные инстансы. `lms load --estimate-only <key>` — оценка ресурсов без загрузки (read-only) для preflight, если доступна.
**Fermion:** запуск только через llama-swap/копию; процесс `fermion serve neutrino-2 --host 127.0.0.1 --port ${PORT} --ctx 131k ...` (текущий конфиг [Ф]); модель — `neutrino-2`, 131072; stop-тест — S10.

---

## 7. Матрица покрытия: 19 DSH-exposed записей + extras

**Статус всех строк:** [П] протокол; **не измерено** (M0-T08 без живых загрузок). Сетка ctx — [П]; native max — [Ф] read-only 2026-12-28; для тяжёлых «4K/32K/max» требуют ёмкостного (копия) и входного (экспонированный маршрут) замеров — §3.4/S1. Для каждой chat-строки обязательны: `load_s/readiness`, `resident_load_mib`, `KV` (метод §3.3), `prefill_tokens/s`, `ttft_s`/`first_content_s`, `decode_tok_s`, `contextWindow_slo`, `capability-пробы` (по declared), ссылка на сэмплы; для 14 chat (Ollama/LM Studio) — то же самое.

### 7.1 Тяжёлые (local-llamacpp → bridge :8080 → llama-swap :8081) — 5

| # | DSH entry (старый id) | движок | сетка ctx (токены) [П] | особенности/пробы | статус |
|---|---|---|---|---|---|
| H1 | `llamacpp\|muse-glimmer-1.5` (`muse-glimmer-1.5`) | llama.cpp | 4096 / 32768 / 262144 | vision (mmproj); KV q8_0 в конфиге; 13/52 слоёв global attention | не измерено |
| H2 | `llamacpp\|qwen4-35b-a3b` (`qwen4-35b-a3b`) | llama.cpp | 4096 / 32768 / 262144 | text; Engram IQ4_NL lazy/mmap, `--load-mode mmap --lazy-mode on`; KV q8_0; MTP draft; text-probe + tool-probe если declared | не измерено |
| H3 | `llamacpp\|inkling-2-mini` (`inkling-2-mini`) | llama.cpp | 4096 / 32768 / 262144 | vision (mmproj); DSpark draft; `-ub 128`, KV q4_0 (в конфиге) | не измерено |
| H4 | `llamacpp\|molmoweb2` (`molmoweb2`) | llama.cpp | 4096 / 32768 / 262144 | vision; KV f16; 9B | не измерено |
| H5 | `fermion\|neutrino-2` (`neutrino-2`) | Fermion через llama-swap | 4096 / 32768 / 131072 | text; 131K max; stop/PGID/RAM — S10/T-15; tools/vision — по declared/факту | не измерено |

### 7.2 Ollama chat (8 DSH entries; :11434) — 8

| # | DSH entry (tag) | native ctx [Ф] | сетка ctx [П] | declared capabilities [Ф] | статус |
|---|---|---|---|---|---|
| O1 | `ollama\|medgemma2` (`medgemma2:latest`) | 131072 | 4096 / 32768 / 131072 | completion, vision, audio, tools, thinking | не измерено |
| O2 | `ollama\|lfm3` (`lfm3:latest`) | 262144 | 4096 / 32768 / 262144 | completion, tools, thinking | не измерено |
| O3 | `ollama\|gemma4:12b` (`gemma4:12b`) | 262144 | 4096 / 32768 / 262144 | completion, vision, audio, tools, thinking | не измерено |
| O4 | `ollama\|granite4.2:8b` (`granite4.2:8b`) | 131072 | 4096 / 32768 / 131072 | completion, tools, thinking | не измерено |
| O5 | `ollama\|minicpm-v4.6` (`minicpm-v4.6:latest`) | 262144 | 4096 / 32768 / 262144 | completion, vision, tools, thinking | не измерено |
| O6 | `ollama\|qwen3.5:2b` (`qwen3.5:2b`) | 262144 | 4096 / 32768 / 262144 | completion, vision, tools, thinking | не измерено |
| O7 | `ollama\|qwen3.5:0.8b` (`qwen3.5:0.8b`) | 262144 | 4096 / 32768 / 262144 | completion, vision, tools, thinking | не измерено |
| O8 | `ollama\|translategemma:4b` (`translategemma:4b`) | 131072 | 4096 / 32768 / 131072 | completion, vision | не измерено |

### 7.3 LM Studio chat (6 DSH entries; :1234) — 6

| # | DSH entry (engine key) | native max ctx [Ф] | сетка ctx [П] | формат/пробы | статус |
|---|---|---|---|---|---|
| L1 | `lmstudio\|qwen/qwen3-4b-2507` | 262144 | 4096 / 32768 / 262144 | MLX 4bit; tools; text/tool-probe | не измерено |
| L2 | `lmstudio\|paddleocr-vl-1.5` | 131072 | 4096 / 32768 / 131072 | GGUF; OCR-smoke (vision по факту) | не измерено |
| L3 | `lmstudio\|tinygemma3` | 131072 | 4096 / 32768 / 131072 | GGUF; vision | не измерено |
| L4 | `lmstudio\|google/gemma-4-e2b` | 131072 | 4096 / 32768 / 131072 | GGUF; vision, tools | не измерено |
| L5 | `lmstudio\|openai/gpt-oss-20b` | 131072 | 4096 / 32768 / 131072 | MLX; tools (12.1 GB — вероятный кандидат на давление памяти) | не измерено |
| L6 | `lmstudio\|nvidia/nemotron-3-nano-4b` | 1048576 (native) | 4096 / 32768 / 262144 [П: cap 262144, **не** 1M без отдельного evidence) | GGUF; tools | не измерено |

**Итого: 5 + 8 + 6 = 19** DSH-exposed записей. [П] Fallback по Плану§5/AC-29: непомеренная запись не выставляется; если это ломает миграцию 19 записей/один провайдер — scope/S1 и migration table пересматриваются отдельным решением, не тихим пропуском.

### 7.4 Дополнительное покрытие (не входит в 19 DSH-exposed, но обязательно по T-08)

| ID | Что | Сетка/режим | Что снимаем | Артефакт/окно | статус |
|---|---|---|---|---|---|
| D1 | `d3.1-nano:latest` (Ollama, decision+vision, **не** DSH-exposed) | 4096 / 8192 / default (без `num_ctx`, env 262144) | resident, KV/размер `/api/ps`, load, TTFT, decide-латентность, валидность decision-схемы на golden (M3); default ctx фактический (`context_length` из `/api/ps`); [Г] README/План §5 (как утверждение README): d3.1-nano в Ollama идёт MLX-раннером и default просит 262144 — проверить | T-14 / M3-T02 | не измерено |
| D1b | `d3:4b` (decide_judge) | — | вне обязательного покрытия T-08; если M5 hot-set включает `decide_judge`, замерить так же отдельно ([Г]) | M5 | не измерено |
| E1–E4 | Ollama embeddings: `embeddinggemma-2:latest`, `embeddinggemma-biomed:latest`, `nomic-embed-text:latest`, `qwen3-embedding:0.6b` | 512 (batch 1/8/32) + high (8192 для embeddinggemma-2/biomed [П], 2048 nomic, 8192 qwen3-embedding [П]); native metadata — §6.1 | resident (size/size_vram/footprint), KV/размер vs ctx (slope), batch-латентность (p50/max), dim/L2-норма, детерминизм, качество на golden (cosine/recall) | T-14/M3-T02; фикстуры T-13 | не измерено |
| E5–E8 | LM Studio embeddings: `text-embedding-embeddinggemma-300m`, `text-embedding-mxbai-embed-large-v1`, `text-embedding-all-minilm-l6-v2-embedding`, `text-embedding-nomic-embed-text-v1.5` | 512 (batch 1/8/32) + native (2048/512/512/2048) | то же; альтернативы (в DSH не экспонируются); качество — если выбраны ролью | M3/M5 | не измерено |
| S6-HD | heavy+decision / heavy+embedding / heavy+sidecar | heavy (Muse или Qwen4, 262144) + `d3.1-nano` 4096 + `nomic-embed-text` + `qwen3-embedding:0.6b`; (оба heavy — если позволяет окно) | суммарные resident/пик, срабатывание stop-правил, латентность decide/embed при резидентной тяжёлой; «влезает/не влезает»; данные для A-04b | T-14 (`bench/m0-session1-*.json`) | не измерено |
| S6-AB | A→B switching | Muse↔Qwen4 (основная пара), при наличии окна — другие пары | `switch_s`, unload A/settle, load B, пик памяти, `/running` переходы, stop; явная выгрузка A до B (инвариант «одна тяжёлая»); неявное вытеснение llama-swap — [Г], не тестируется | M3-T03/окно | не измерено |
| S7-PL | Placement | llama.cpp `-ngl 0/99` (изолированная копия), Ollama `options.num_gpu` (0/частично/default), LM Studio `--gpu off|max|ratio` | поддерживаемость, resident/латентность по placement, «CPU не освобождает RAM»; матрица `docs/placement-matrix.md` | M3-T04 (Q8) | не измерено |
| S8-JIT | LM Studio load/JIT/TTL | JIT-запрос без load; явный load; `--ttl 30` изолированно; JIT-вытеснение на двух малых моделях | `load_s`, выбранный ctx, resident, TTL-момент выгрузки, вытесняет ли JIT уже загруженное; default TTL — [Г] | M3-T03/M2 | не измерено |
| S9-TTL | llama-swap TTL (`ttl:900`) | (a) прод-маршрут: load → warm → idle ≥900+30 с → unload; (b) копия/порт: `ttl:15`, `unloadTimeout:5` | момент исчезновения из `/running`, exit процесса, RAM возврат; прод `ttl:900` не меняется | M3-T03/окно (~17 мин на (a)) | не измерено |
| S10-FM | Fermion stop/PGID/RAM | neutrino-2: load → stop по ownership/PGID → reload → повтор ×2 | PID/PPID/PGID/start, stop_s, RAM freed, `/running` пуст, процесс исчез, повторяемость; лицензия/версия — T-15 | T-15 (`bench/fermion-stop-*.json`, `docs/fermion-stop.md`) | не измерено |
| S12-OS | Old-stack baseline (M3-T05) | все 19 DSH-exposed через старые маршруты + decision/embedding golden | chat tools/vision/reasoning, TTFT/prefill/decode/RSS, схемы/токены; `bench/old-stack-baseline-*.json` | M3-T05, **до behavior-changing работ** | не снято |

---

## 8. Сценарии (пошагово)

### S0 — Preflight/baseline (без загрузки)
`--dry-run` (exit 0), хэши, версии, состояния движков, `--baseline-swap-mib`, `free/pressure/swap`, `metal_budget`, пустые `/running`, `/api/ps`, `lms ps`; запись в session JSON `baseline{}`. Повтор после cleanup — `--dry-run` с `--max-swap-delta-mib 256` и `--min-free-mib <baseline_free-512>`.

### S1 — Тяжёлые (5), экспонированный маршрут + ёмкостная копия
Для каждой модели H1–H5:
1. **Экспонированный маршрут (:8080, прод-конфиг, KV-ёмкость фиксирована: 262144/131072):** идл-проверка; cold streaming-запрос с входом 4096 токенов (первая загрузка; для llama-swap загрузка — часть запроса); дождаться readiness (poll `/running` + `/health`; 0.25 с), снять `load_s`; phase-маркеры; сэмплы guard; записать `resident_load_mib` (процесс ребёнка llama-swap; `footprint -p PID -f bytes`, `ps -o rss=`), `engine_reported`; warm-повтор; затем входные длины 32768 и `ctx_candidate` (262144/131072 минус 512); после каждого — запись TTFT/prefill/decode/`prompt_tokens`; при первом превышении SLO — STOP, `limiting_factor`, bisection `contextWindow_slo` (для тяжёлых при фиксированной KV: по длине входа; для DSH `contextWindow` учитывать также KV-предел).
2. **Ёмкостная копия (только KV/resident vs configured ctx):** в том же окне (после очистки) поднять копию llama-swap на 127.0.0.1:8765 с одним ключом модели и `-c` = 4096, 32768, max по очереди; для 4 GGUF max=262144, для neutrino-2=131072; копия — в `run/measure/<run_id>/`, sha256/diff копии в артефакт; запускать при пустом прод-`/running` и 0 heavy-процессов; после каждого ctx — остановить только свой процесс/дождаться TTL копии; измерить `resident_load_mib(ctx)`; вычислить slope/KV (§3.3); сверить с engine-reported, где есть. Прод-`config/llama-swap.yaml` и `ttl:900` не изменяются. **Если окно не позволяет оба пункта — строка покрытия не закрыта** (частичный результат пишется как `partial`).
3. Capability-проба (vision для Muse/Inkling/Molmoweb2; text для всех; tools — по declared/факту), запись `declared/probed`.
4. Cleanup между моделями: выгрузить только свою модель (per-model endpoint, иначе `/api/models/unload` только при нашем `/running`, иначе TTL), проверить пусто; следующая тяжёлая — только после `heavy_process_count==0`.
Примечание: для `neutrino-2` stop-поведение отдельно проверяется в S10/T-15; здесь — обычная выгрузка по API llama-swap; если она не освобождает RAM/Fermion — строка H5 `partial` до T-15, Neutrino не экспонируется [Р].

### S2 — Ollama chat (8)
Для каждой O1–O8 и ctx ∈ {4096, 32768, native max}: preflight пусто; cold streaming `/api/chat` (options.num_ctx=ctx, num_predict=128, temperature=0, seed=0, keep_alive=10m) с входной фикстурой (target ctx−512); readiness — появление в `/api/ps`; снять `size`, `size_vram`, `context_length`, `expires_at`, PID/`footprint` runner; записать load/prefill/TTFT/decode (Ollama duration-поля); warm ×2; capability-пробы; очистка `ollama stop <tag>`; следующий ctx/модель — только после пустого `/api/ps`. KV/resident vs ctx — по `size` и `footprint`; при одинаковом `num_ctx`, применённом к серверу, проверить фактический `context_length` в `/api/ps` (Ollama может квантовать/округлять — записать фактическое). Модели O1/O4/O8 — max 131072; остальные — 262144 (§7.2).

### S3 — LM Studio chat (6)
Для каждой L1–L6 и ctx ∈ {4096, 32768, min(native, 262144)}: preflight `lms ps --json` `[]`; явная загрузка `lms load -y -c <ctx> --identifier <run>_<short>_<ctx> <key>` (или HTTP `/api/v1/models/load`), записать `load_s` (время до `lms ps`/`loaded_instances`); чат streaming `/v1/chat/completions` (model=identifier или key — зафиксировать, что принимает LM Studio), вход 4K/32K/max; TTFT/prefill/decode (usage; wall-clock метод, если движок не даёт таймингов); resident — новые engine-процессы LM Studio + `lms ps --json` все поля + `/api/v1/models` loaded_instances; capability-пробы; выгрузка `lms unload <identifier>`; проверить `lms ps --json` `[]` (и `loaded_instances` пусты). Nemotron: max-тест 262144, не 1048576. Для gpt-oss-20b (12.1 GB) — отдельно отметить риск давления памяти/stop; при STOP — зафиксировать порог и `not_fit` без «подгонки».

### S4 — d3.1-nano:latest (4096 / 8192 / default)
Через Ollama `/api/chat` (stream, `options.num_ctx` 4096/8192; для default — **без** `num_ctx`), `keep_alive=10m`; снять `/api/ps` (`size`, `size_vram`, `context_length` фактический; [Ф] env OLLAMA_CONTEXT_LENGTH=262144; README-гипотеза о MLX-раннере и ctx 262144 — проверить [Г]); resident/KV/load/TTFT; decision-запрос на golden-схеме (d3/tev1/clef — `decision.py` формат, M3; в T-14 допустима проверка валидности JSON/полей) с латентностью; сравнить resident при 4096/8192/default и зафиксировать разницу; очистка `ollama stop d3.1-nano:latest`.

### S5 — Embeddings (Ollama 4 + LM Studio 4)
Для каждой: preflight; загрузка/embed на 512 (batch 1/8/32) и high (8192/2048/8192/… по §7.4); `/api/ps` size/size_vram на каждом ctx (Ollama) или процесс+`lms ps` (LM Studio); batch-латентность p50/max; dim/L2/детерминизм; golden-качество (cosine к old-stack вектору/recall@5; old-stack вектор получается тем же API в том же окне до изменений); выгрузка; записать `quality_status`. LM Studio embeddings — кандидаты; в DSH не экспонируются, quality пишется для M5-выбора.

### S6 — heavy+decision/embedding, heavy+sidecar (T-14, обязательный evidence A-04b)
Предусловие: окно/«да», preflight пуст, T-14-карточка; выбрать heavy-кандидата (минимум один из Muse/Qwen4; протокол рекомендует оба, если окно позволяет). Шаги:
1. Загрузить heavy через экспонированный маршрут (262144), warm-запрос; снять `resident_load_mib`/peak; убедиться, что `/running` содержит только его.
2. При резидентном heavy (в пределах TTL 900): загрузить `d3.1-nano:latest` (Ollama, num_ctx=4096, keep_alive=10m), warm-decide-запрос; снять инкремент resident, `/api/ps`; записать `heavy+decision`.
3. Загрузить/выполнить embed `nomic-embed-text:latest` (роль embed_mem0) и `qwen3-embedding:0.6b` (embed_rag), num_ctx=512; снять инкременты; записать `heavy+embedding`, затем `heavy+decision+embedding`; проверить stop-правила guard после каждого шага; при срабатывании — STOP, cleanup, `not_fit` с конкретным порогом/значением. Reflex-like проба: decide+embed на фикстуре при резидентном heavy (без запуска governor daemon: прямые Ollama-запросы) — латентности.
4. Зафиксировать `sum_resident_mib`, `peak_system`, `free_mib`, `swap_delta`, `pressure` в каждой точке; вычислить остаток по формуле §9.
5. Cleanup: сначала sidecar (ollama stop), затем heavy (llama-swap unload/TTL); проверить пусто; cleanup proof. При STOP по памяти: только своя очистка; следующее окно — после cleanup и решения lead.
[Р] До завершённой T-14 и проверенного verifier/reviewer evidence: heavy+sidecar **fail-closed** — не допускается; A-04b не голосуется; T-14 может быть отложена с M0, но не позже голосования A-04b (План §5/§7).

### S7 — A→B (Muse↔Qwen4 и др.)
В окне: preflight; загрузить A (экспонированный маршрут 262144), warm-запрос; снять resident/peak; **явно** выгрузить A (per-model API llama-swap; если недоступно — `/api/models/unload` только при нашем `/running`, либо ожидание TTL с фиксацией; НЕ убивать чужие); дождаться `/running` пуст + heavy-процессы 0 + 30 с settle; записать `unload_A_s`, `unload_settle_s`, RAM returned; загрузить B, streaming-запрос; `switch_s` = конец последнего токена A → первый токен B; пик памяти по сэмплам; убедиться, что A не резидентен при B (одна тяжёлая). Аналогично B→A (round-trip). Не тестировать неявное «B вытесняет A» в прод-конфиге (нет groups; риск двух тяжёлых) — [Г] для M2/ADR с безопасной копией. Записать оба порядка и различия.

### S8 — LM Studio load/JIT/TTL
- JIT: при пустом `lms ps` отправить `/v1/chat/completions` без load; снять `load_s`, что загрузилось (`loaded_instances.config.context_length`), resident, выбранный ctx; сравнить с явным load; записать `jit=true`.
- Вытеснение: явно загрузить малую модель A (`tinygemma3`), затем JIT-запрос к B (`paddleocr-vl-1.5`) — зафиксировать, выгружен ли A и что делает LM Studio; если да — это baseline для политики governor «explicit load без JIT» (M3).
- TTL: изолированная загрузка `lms load --ttl 30 --identifier <...> -c <ctx> <key>`, затем idle; сэмплировать `lms ps`/loaded_instances; зафиксировать время выгрузки и освобождение памяти; default TTL (без `--ttl`) — [Г], проверить, если доступно в этом же окне (не оставлять модель висеть: выгрузить вручную).
- Очистка: `lms unload <identifier>` каждого своего инстанса; `lms ps --json` `[]`.

### S9 — llama-swap TTL (`ttl:900`)
(a) **Прод-маршрут (без изменения конфига):** выбрать одну модель (для скорости — `molmoweb2`/лёгкую; для тяжёлых — та же модель, что в S1; зафиксировать), загрузить через экспонированный маршрут, warm-запрос, зафиксировать `t_last_request_end`; не выгружать; guard-сэмплирование каждые 2 с; окно ≥ (900+30+30) с; зафиксировать моменты: `/running` изменился, heavy-процесс исчез, RAM вернулся к baseline; ожидаемо unload около `t_last_request_end + 900 + unloadTimeout(30)` [Ф — конфиг]; если модель исчезла раньше/позже — записать факт (не подгонять). (b) **Копия/порт:** копия конфига с `ttl:15`, `unloadTimeout:5` на :8765 с тем же набором флагов модели; тот же цикл; подтверждает семантику TTL без 15-минутного ожидания; прод `ttl:900` не менялся (проверить sha256!). Окно с (a) — отдельное/длинное, (b) — короткое; обе части для полного покрытия «TTL (ttl:900)» по DoD. Safety horizon (Ollama keep_alive=horizon, LM Studio explicit load, governor TTL) — M3/AC-11, здесь только baseline движка.

### S10 — Fermion stop/PGID/RAM (Neutrino-2; T-15 или M3)
В окне: preflight пуст; загрузить `neutrino-2` через llama-swap (экспонированный маршрут или копия); после readiness снять: PID процесса `fermion` (или его python-entry), PPID, **PGID**, `lstart`, `etime`, `rss`, `footprint`; `llama-swap /running`; RAM/free/swap/pressure. Остановка (только своё, ownership):
- вариант A (предпочтительно): API llama-swap на выгрузку этой модели (если v286 поддерживает per-model/`/api/models/unload` при нашем `/running`); замерить время до исчезновения процесса и RAM freed;
- вариант B (спайк T-15, если A не работает): убедиться, что PID принадлежит дереву llama-swap (`ppid == llama-swap PID`), PGID содержит только этот процесс/его потомков (`ps -g <pgid> -o pid,ppid,args`); `kill -TERM -<pgid>`; через 10 с при необходимости `kill -KILL -<pgid>`; **не** `pkill`/`killall` по имени; не трогать процессы других моделей/чужих; повторить цикл 2 раза (reload → stop). Записать `stop_method`, `pid/pgid`, `parent`, `stop_s`, `ram_freed_mib`, `process_gone`, `running_empty`, `repeat_results`. Проверить `/running` пуст, heavy-процессов 0, RAM/swap в пределах cleanup. Лицензия/версия — T-15. Если остановка не освобождает RAM или процесс остаётся — `failed`, Neutrino-2 не экспонируется [Р].
Команды остановки — мутирующие, но только в согласованном окне и только над своим процессом; guard их не выполняет.

### S11 — Placement (M3-T04, Q8)
| Движок | Опция (источник) | Значения для замера | Как | Ожидания/запись |
|---|---|---|---|---|
| llama.cpp | `-ngl` в конфиге (копия) | 99 (default прод), 0 (CPU) | изолированная копия llama-swap, один ключ, порт :8765; [П] ctx — 32768 (или max, зафиксировать) | поддержано; CPU не освобождает unified RAM — записать resident/латентность; «неподдерживаемое → auto/INVALID_PLACEMENT» |
| Ollama | `options.num_gpu` (запрос) | default, 0, частичное (напр. 10/20 слоёв — по факту поддержки) | `/api/chat`/`/api/embed` с `options.num_gpu` | поддержано/нет; влияние на `size_vram`/latency |
| LM Studio | `--gpu off|max|ratio` (`lms load --help` [Ф]) | default(auto), max, off, 0.5 | `lms load --gpu ...` + streaming-запрос | поддержано/нет; влияние на resident/latency |

Каждый вариант — отдельная загрузка, одна тяжёлая за раз, cleanup между. Матрица: `docs/placement-matrix.md` (M3-T04) + `bench/m3-placement-*.json`; неподдерживаемое значение → `auto` или типизированная ошибка `INVALID_PLACEMENT` (AC-30).

### S12 — Old-stack baseline (M3-T05; обязателен до behavior-changing работ)
[Р] Владелец tester; артефакт `bench/old-stack-baseline-<YYYYMMDD>.json` (+ сэмплы/таблица); снимается **до** любых поведенческих изменений (v2 governor/маршрута/провайдера), иначе baseline недействителен; если работы уже начаты — восстановить old stack из v1-freeze/бэкапа в отдельном окне и снять baseline там, зафиксировав отклонение; M3 не может закрыть AC-28/29 без baseline [Р].
Объём: все 19 DSH-exposed через **старые маршруты**: local-llamacpp 5 → `:8080/v1` (bridge→llama-swap), Ollama 8 → `:11434` (их фактический API, как у старого провайдера), LM Studio 6 → `:1234/v1`; для каждой — capability-пробы text/tools/vision/reasoning по declared, golden fixtures (запросы/схемы/токены/ответы), TTFT/prefill/decode, resident/RSS (по процессам/RSS как в baseline), контекстная сетка §7 (4K/32K/max; для тяжёлых — как в S1: вход на экспонированном маршруте; ёмкость KV для baseline — из прод-конфига), `contextWindow` старых строк (что реально отдаёт старый провайдер). Decision/embedding baseline: `d3.1-nano` decide и embedding-модели через те же старые API (Ollama /api/chat, /api/embed; формат decision — как в `decision.py`/golden T-13) для semantic parity; если DSH-уровень (bundled CLI/Desktop) без изменения прод-профиля недоступен — записать engine/route-level baseline и явный [Г]-gap по DSH-уровню, не выдавать за DSH-проверку. Same fixtures/seed/temp/max_tokens, что и в M3-T03; иначе сравнение недействительно. Всё — в окнах с «да», с guard/cleanup; baseline тоже подчиняется stop/cleanup. Сравнение (AC-29): TTFT/prefill/decode ≤ baseline×1.10 по конкретной модели или оформленное отступление; RSS ≤ прогноз+10%; semantic parity 100% (AC-28); числа — проектный допуск, пересматривается по замерам (План §6).

---

## 9. Как результаты питают admission и A-04b

**Инвариант fail-closed [Р]:** до появления измеренных `instance_cost_mib(ctx)` для конкретной пары (engine, model, ctx, placement) admission новых/неизмеренных загрузок не разрешает heavy+sidecar; до завершённой T-14 + проверенного evidence A-04b не голосуется (План §5/§7, AC-34). Непомеренная DSH-запись не экспонируется; если это ломает 19/один провайдер — пересмотр scope/S1/migration table отдельным решением, не тихий пропуск [Р].
**Входы из протокола (по каждой модели/ctx/placement):**
- `instance_cost_mib(ctx)` = `resident_load_mib(ctx)` (основной, из §3.3) + пометки `derived_weights/overhead/kv_slope/mmap`;
- `kv_bytes_per_token` (slope) и измеренные точки resident по ctx;
- `engine_reported` (Ollama `size`/`size_vram`, LM Studio/llama.cpp/ Fermion — что доступно; null + источник, если нет);
- `metal_budget_mib` (18186.2 MiB [Ф]) и `free_mib`/`available` baseline;
- `stop`-исходы (что не влезло/не прошло SLO) — как отрицательные evidence;
- латентности TTFT/prefill/decode и `contextWindow_slo` — для SLO/таймаутов DSH (M4) и выбора ctx.
**Формула допуска (План §3, MAJ-5/N-01) — протокол даёт для неё числа:** `non_llm_base` = RSS ОС/DSH/Electron/демонов движков/губернатора без памяти моделей; `own_protected` = память governor-owned instance под active/job или hot-set reservation; `own_warm_evictable` = warm без reservation; `own_resident = own_protected + own_warm_evictable`; `foreign_resident` = память внешних загрузок (один раз); `usable = min(RAM_physical − non_llm_base − margin_ram, METAL_limit − margin_metal)`; `available = usable − own_resident − foreign_resident`; `free_for_new = available + own_warm_evictable`; условие `incremental_new + reserved_new ≤ free_for_new`; стоимость нового instance = `weights_resident + KV(ctx,quant) + per-engine overhead` (в протоколе — `instance_cost_mib(ctx)`, с прозрачной разбивкой/пометками); **margins стартовые 2 GiB RAM / 1 GiB Metal до калибровки**; после загрузки фактические RSS/Metal сверяются с прогнозом; превышение прогноза >10% запрещает дальнейшие загрузки и требует reconcile (выгружать только своё evictable warm) [Р]. Пример числового unit-кейса (AC-34): usable=100, protected=20, warm=30, foreign=10 → free_for_new=70; 71 отклоняется.
**A-04a (правило, gate M0):** измеренный минимум sidecar (decision/embedding/память; reflex — отключён, историческая часть A-04a) резервируется, остальное — оппортунистически; при нехватке выбор (BUSY sidecar / меньше ctx / гибрид) — за пользователем [Р]. **A-04b (цифры, gate M5):** только после завершённой T-14 (d3.1-nano + embeddings + минимум один тяжёлый кандидат (Muse или Qwen4) + heavy+sidecar), проверенного verifier/reviewer evidence и голосования на gate M5; протокол S6/D1/E1–E4 даёт для этого данные. T-15 (Fermion) — окно или deferred до M3; до закрытия Neutrino-2 не экспонируется [Р].

> **Reflex/A-04a note (v0.5.2).** Reflex отключён (оба плагина; сообщение пользователя), не активный потребитель; упоминание reflex в A-04a — историческое. E1-H + T-08 / расширение guard для Strata/LiteRT остаются pending (см. Planned E1 extension выше); без них окна E1b/E1c не открывать.
**Как трактовать «не влезло»:** STOP/срабатывание порога → сценарий `aborted_by_stop`/`not_fit`; это evidence для A-04b (нужен меньший ctx/квант, BUSY sidecar или гибрид), а не основание молча снизить порог или пропустить строку. `contextWindow` в DSH-row = `contextWindow_slo` (минимум из SLO и памяти), не native/1M; `maxTokens` — отдельно, не 128K [Р].

---

## 10. Самокритика, pre-mortem, неоднозначности

**Pre-mortem: как провалить приёмку (и что в протоколе этому противостоит):**
1. *«Все 19 измерены», а тяжелые — только на входной длине при фиксированной KV, без 4K/32K-ёмкости.* → S1 требует оба замера; иначе строка `partial`. Требуется подтверждение трактовки на gate (§3.4) [Г].
2. *Замерили при уже загруженном чужом/предыдущем heavy.* → preflight exit 3, `--allow-loaded` запрещён для окон (флаг есть только для аварийного наблюдения), preflight-блокеры пишутся в артефакт.
3. *Stop не сработал, потому что порог «free RAM» считали по `memory_pressure` %.* → явное определение: `free_mib` = free+speculative из `vm_stat`; `memory_pressure` % — только fallback/diagnostic; текущий пример 83% vs 1475 MiB показывает разницу [Ф].
4. *TTFT включает load/queue или ретраи.* → отдельные `load_s`, `queue_s`, `ttft_s`; phase-маркеры; ретраи запрещены; DSH-дефолты 300 с/5 retry не применяются в замерах; effective row проверяет T-04a.
5. *KV-наклон посчитан по двум точкам с разным placement/квантом.* → одинаковые флаги/quant/placement на всех точках; фиксируем конфиг/копию/diff; линейность проверяется, piecewise без экстраполяции.
6. *Измерили «свободную» память как RSS llama-server с mmap-весами.* → пишем `phys_footprint` + `rss` + `file_backed_or_mmap` + engine-reported, не смешиваем; Qwen4 Engram lazy — отдельная пометка.
7. *TTL-вывод по укороченной копии выдан за прод-`ttl:900`.* → S9 (a) и (b) раздельно; sha256 прод-конфига до/после; копия помечена.
8. *Fermion «остановили» `pkill fermion` и убили чужое.* → S10: только проверенный PID/PGID-владелец; killpg только своей группы после проверки состава; чужие не убиваются; повторяемость ×2.
9. *Baseline old-stack снят после поведения-изменяющих правок.* → M3-T05 до; иначе недействителен; фиксируется блокер/переснятие с v1-freeze.
10. *A-04b «проголосовали» по одному удачному сценарию без T-14/evidence.* → fail-closed; T-14 обязательна; evidence проверяют verifier/reviewer; S6/D1/E1–E4 покрывают компоненты.
11. *Пропуски сэмплов/сбой сэмплера и «дырка» в пике.* → `sampling_gap`/`partial`; verifier проверяет max gap; молча не сглаживать.
12. *Скрыли провал/переписали артефакт при повторе.* → каждый run — новый файл; `--out` без append не перезаписывает; failed/partial сохраняются; сводная таблица показывает все попытки.
13. *Guard принял backend-хелпер LM Studio с именем `llama-server` за вторую тяжёлую модель и ложно остановил JIT-тест с двумя малыми моделями.* → guard атрибутирует heavy только дочерним llama-swap и путям моделей проекта; LM Studio/Ollama helper-бинари исключены (§3.6, §4).

**Открытые неоднозначности/неизвестные (владелец → задача):**
- [Г] Тяжёлые 4K/32K: ёмкость KV (копия) и/или длина входа — трактовка и объём окон (architect/lead → gate M0/M3; протокол требует оба замера).
- [Г] `recommendedMaxWorkingSetSize` 18186.2 MiB vs «≈18.2 GiB» в Плане/README: единицы/значение для admission (architect → gate; используем измеренное 18186.2 MiB).
- [Г] `vm.memory_pressure`=0 vs `kern.memorystatus_vm_pressure_level`: governor-детект pressure не работает на хосте; правка — M2/M6, не T-08.
- [Г] LM Studio `lms ps --json`/loaded_instances поля памяти и JIT-вытеснение не подтверждены до загрузки; записываем все поля/факты, не додумываем.
- [Г] llama-swap неявное вытеснение B→A без явной выгрузки (groups/exclusive) в прод-конфиге не тестируется; вопрос M2/ADR.
- [Г] embeddinggemma-2/biomed: `model_info` 262144/512 vs план «8K/768d»; выходная размерность/ctx — по факту `/api/embed`; cap для замера 8192 [П].
- [Г] DSH effective row/таймауты: значения Плана [Р], фактические — T-04a; до этого DSH-прогоны не проводятся.
- [Г] Порог free<1 GiB при idle ~1.3–1.5 GiB: окна требуют тихого хоста; калибровка порогов — только после первой сессии через checkpoint/ADR (План §6), не в ходе сессии.
- [Г] Golden fixtures/пороги качества и parity фиксируются T-13/M3-T03; в этом протоколе — требования [П], не результаты.
- [Г] d3:4b (decide_judge) не входит в обязательное покрытие T-08; при использовании роли в M5 — замерить отдельно.

**Что НЕ измерено сейчас (явно):** все живые значения §7 (resident/KV/prefill/TTFT/decode/contextWindow) для 19 записей, d3.1-nano, embeddings, heavy+sidecar, A→B, placement, LM Studio load/JIT/TTL, llama-swap TTL, Fermion stop, old-stack baseline; admission-числа и A-04b; DSH effective row. **В M0-T08 выполнялся только read-only dry-run guard** (exit 0, compile exit 0, состояние не изменилось). Живые окна — T-14 (d3.1-nano + embeddings + минимум один тяжёлый (Muse/Qwen4) + heavy+sidecar), T-15 (Fermion stop/PGID/RAM; окно или deferred до M3), M3-T03 (все 19 + parity), M3-T04 (placement), M3-T05 (old-stack baseline до behavior-changing работ) — каждое с отдельным «да», карточкой, guard, cleanup и verifier.

---

## 11. Соответствие DoD/AC и что воспроизводит verifier

| Требование T-08 / AC | Где в протоколе | Доказательство/статус |
|---|---|---|
| Все 19 DSH-exposed: 5 heavy (4K/32K/262K или 131K) + 8 Ollama + 6 LM Studio; resident/KV/prefill/TTFT/contextWindow | §7.1–7.3, §8 S1–S3, §3.3–3.4 | покрыто протоколом; живьём не измерено |
| d3.1-nano 4096/8192/default | §7.4 D1, §8 S4 | покрыто; не измерено |
| embeddings (resident, batch, quality) | §7.4 E1–E8, §8 S5, §3.5 | покрыто; не измерено |
| heavy+decision/embedding, heavy+sidecar | §7.4 S6-HD, §8 S6, §9 | покрыто; T-14 обязательна; fail-closed [Р] |
| A→B | §7.4 S6-AB, §8 S7 | покрыто; не измерено |
| placement | §7.4 S7-PL, §8 S11 | покрыто; M3-T04 |
| LM Studio load/JIT | §7.4 S8-JIT, §8 S8 | покрыто; не измерено |
| llama-swap TTL (ttl:900) | §7.4 S9-TTL, §8 S9 | покрыто; (a)+(b) |
| Fermion stop/PGID/RAM | §7.4 S10-FM, §8 S10 | покрыто; T-15/M3 |
| old-stack baseline M3-T05 (все 19, до behavior-changing работ) | §7.4 S12-OS, §8 S12, §9 | покрыто; не снято; baseline обязателен до M3 AC-28/29 [Р] |
| stop-условия (swap+1 GiB, free<1 GiB, pressure, load>600 с), сэмпл 2 с, RAM/swap/Metal/движки | §3.1–3.2, §4, §5.3 | определено; guard проверен dry-run [Ф] |
| окна/«да», cleanup-критерии, evidence/verifier | §5 | определено [Р]/[П] |
| failed/partial не скрываются | §5.5, §8 | правило [Р] |
| dry-run guard не меняет состояние | §4, артефакт | [Ф] exit 0, hashes/engine state unchanged, compile exit 0 |
| связь с admission/A-04b | §9 | определено; fail-closed до T-14/evidence [Р] |
| AC-11 TTL/keep_alive/horizon | S9, §8; M3 — safety horizon | baseline-часть покрыта; governor-часть — M3 |
| AC-27 cleanup после окна | §5.4 | `/running`,`/api/ps`,`lms ps` пусты; swap ≤ baseline+256 MiB; orphan нет |
| AC-28/29 semantic/perf parity + RSS | §8 S12, §9 | baseline артефакт `bench/old-stack-baseline-*.json`; допуск ×1.10 / RSS прогноз+10% [Р] |
| AC-30 placement | §8 S11 | матрица `docs/placement-matrix.md` |
| AC-34 admission unit-cases / fail-closed | §9 | числа из замеров; формула Плана |
| AC-36 Fermion/soak | §8 S10; soak — M6 | stop/PGID/RAM протокол; soak вне T-08 |

**Verifier обязан воспроизвести (минимум):**
1. `PYTHONPYCACHEPREFIX=/tmp/<dir> python3 -m py_compile scripts/measure_guard.py` → exit 0.
2. `python3 scripts/measure_guard.py --dry-run` → exit 0 на чистом idle-стенде; вывод содержит память/движки/`would_check`/`driver_enforced`/`mutations`.
3. `python3 scripts/measure_guard.py --dry-run --out /tmp/x` → exit 64, файл не создан; grep кода guard: нет POST/PUT/PATCH/DELETE, HTTP только GET (`method="GET"` — единственный HTTP-вызов), loopback-валидация, нет вызовов load/unload.
4. Сравнить sha256 `config/llama-swap.yaml`, plist-ов, профиля DSH, reflex-конфига и состояния `/running`, `/api/ps`, `lms ps --json`, heavy-процессов до/после — без изменений (артефакт `bench/measurement-guard-dryrun-2026-12-28.json`, `state_invariance.unchanged=true`).
5. Проверить по этому документу: все 19 строк §7.1–7.3 + extras §7.4 присутствуют; числовые stop-пороги и cleanup-критерии совпадают; T-14/T-15/M3-T05 и связь admission/A-04b отражены; нигде живое значение не выдано за измеренное.
6. Для живых окон (после их проведения): повторить cleanup-проверки, пересчитать `contextWindow_slo`/KV slope из сохранённых метрик, проверить cadence/дыры, полноту и подписать `verifier`-блок; независимый reviewer проверяет методологию и контрпримеры.

**Пути:** [docs/measurement-protocol.md](measurement-protocol.md); scripts/measure_guard.py; bench/measurement-guard-dryrun-2026-12-28.json. **Статус M0-T08:** протокол и read-only guard готовы к gate-ревью; живые замеры и baseline — отдельные окна/задачи (T-14, T-15, M3-T03, M3-T04, M3-T05).
