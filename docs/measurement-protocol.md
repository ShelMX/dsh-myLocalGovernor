# Протокол замеров локального LLM-контура DSH (M0-T08)

**Статус:** [П] протокол готов к gate-ревью; живые замеры в M0-T08 **не выполнялись**. Документ описывает, что и как измерять в согласованных окнах T-14, T-15, M3-T03, M3-T04, M3-T05 и как результаты питают admission/A-04b.
**Версия протокола:** v1.1.3 (E1-H + Amendments A-13, A-14, A-15, 2026-12-29); v1.1.2 — A-14; v1.1.1 — A-13; v1.1.0 — E1-H; v1.0.0 — M0-T08 (2026-12-28). **Дата:** 2026-12-28; обновление E1-H: 2026-12-29; Amendments A-13, A-14, A-15: 2026-12-29. **Автор:** tester/architect (M0-T08; E1-H, A-13, A-14, A-15).
**Проект:** репозиторий `dsh-myLocalGovernor`. **Площадка:** MacBook M4 Pro (Mac16,8, 12 CPU), 24 ГБ unified memory, macOS 26.5.2 (build 25F84) [Ф, dry-run 2026-12-28 22:16 MSK].
**Связанные документы:** [мастер-план](local-llm-master-plan.md) (далее План): §3 (аренды/TTL/допуск), §5 (модели/24 ГБ/замеры), §6 (M3, тесты и замеры), §7 (M0-T08), Приложение A (AC-27…AC-31, AC-34, AC-36); план-вход: текущее состояние; [журнал решений](decision-log.md); плейбук.
**Артефакты M0-T08:** этот документ; read-only guard scripts/measure_guard.py; доказательство dry-run bench/measurement-guard-dryrun-2026-12-28.json. **Артефакты E1-H:** §12; self-test bench/e1h-self-test-2026-12-29.json; тесты scripts/tests/measure_guard_e1h_test.py.
**Теги:** [Ф] — проверенный факт; [Р] — зафиксированное решение/правило Плана; [Г] — гипотеза/требует проверки; [П] — предложение протокола (не факт и не решение пользователя).


---

## 1. Цель, границы и что НЕ измеряется сейчас

**Цель.** Один воспроизводимый протокол, по которому tester/verifier получает для **всех 19 DSH-exposed записей** (5 тяжёлых llama-swap + 8 Ollama + 6 LM Studio) и дополнительных сущностей (d3.1-nano:latest 4096/8192/default, embeddings, heavy+decision/embedding, heavy+sidecar, A→B, placement, LM Studio load/JIT, llama-swap TTL, Fermion stop/PGID/RAM, old-stack baseline M3-T05) сравнимые числа `resident/KV/prefill/TTFT/decode`/`contextWindow` и доказательства соблюдения stop/cleanup-правил. Результаты — вход M3-T03, допуска памяти (M2), A-04a/b (M5) и M4/M7 exposure-gate.

**В M0-T08 сделано только это:** написан протокол; написан и проверен read-only guard; выполнен `--dry-run` (односнимковый отчёт) и compile check; доказательство состояния — measurement-guard-dryrun-2026-12-28.json.

**В M0-T08 НЕ делалось [Ф]:** ни одной загрузки/выгрузки модели; ни одного изменения конфигов, launchd-сервисов, профиля DSH, home patch, reflex-конфига, весов/архивов; ни одного обращения за пределы loopback; governor daemon не запускался; T-14/T-15/M3-сессии не проводились. Все значения ниже — определения, команды и критерии, а не результаты замеров; в матрице покрытия статус всех живых строк — **не измерено**.

**Вне scope протокола:** изменение прод-профиля DSH и home patch, cutover, правка `config/llama-swap.yaml`, `ttl:900`, TTL/preempt-политик governor, установка/обновление движков, rerank (M8), MLX/native Fermion (M8), серверный лейн, UI-страница, ComfyUI (TCC). Strata-Metal и LiteRT-LM как gated-кандидаты теперь покрыты измерением/guard (E1-H, §12), но не экспонируются этим документом.

> **E1-H implemented — protocol v1.1.3 / guard 1.1.3 (2026-12-29).** Планировавшееся расширение выполнено: `scripts/measure_guard.py` теперь распознаёт llama.cpp runners, Fermion, **Strata-Metal** и **LiteRT-LM** (плюс существующие llama-swap/Ollama/LM Studio), собирает PID/PPID/PGID, RSS, `phys_footprint`, командную строку и TCP-listening порты по PID, атрибутирует память по движкам, считает heavy-юниты между всеми движками и отдельно помечает foreign-heavy процессы выше настраиваемого RSS-порога. `--wrap` получил надёжный cleanup всей дочерней process group (включая осиротевшие процессы после нормального выхода драйвера), `--engine-profile`, `--config`, `--label`, `--out-dir`, `--expected-port`; полный контракт, поля артефактов, известные ограничения и self-test — в **§12**. Self-test: bench/e1h-self-test-2026-12-29.json. **Stop-пороги (A-15):** swap +1536 MiB и **available <512 MiB (A-13/A-15; `free_mib` — диагностика)** — только 3 последовательных сэмпла (default `--stop-persistence 3`); **pressure ≥4 (critical) — немедленно; level 2 (warning) записывается, не останавливает**; driver load >600 s. **Heavy-детекция (A-15):** zombie/kernel/tiny helper'ы и `child_of`/PGID-совпадение сами по себе не heavy; нужен реальный engine executable/argv, ожидаемый порт движка или model path в argv (не-executable матчи требуют RSS ≥64 MiB). **E1-H не меняет `metal_margin`/admission** — только даёт evidence/рекомендацию; изменение чисел допуска требует явного отдельного решения и записи. По решению пользователя AP-09 больше не является пользовательским gate (максимально достижимый контекст — задача E1), но это не является молчаливым изменением admission/margin. Окна E1b/E1c — только после pass E1-H и отдельного «да» на окно.

> **Amendment A-13 — RAM stop rule (2026-12-29).** Stop-правило по RAM переведено с `free_mib = Pages free + speculative` на **`available_mib = free + speculative + inactive < 1024 MiB`** (rule name `available_ram`). `free_mib`/`free_only_mib` остаются только диагностикой. **Evidence:** idle-снимок 2026-12-29 (idle-снимок guard (2026-12-29)): `free_mib=296.8` (Pages free 55.0 + speculative ~242), `available_mib=8694.2`, `pressure_level=1/normal`, `memfree_pct=72%`, `swap_used=3410.12`, `swap_delta=0`, heavy=0; старый guard v1.1.0 (`free_ram`) немедленно возвращал `STOP_CONDITION_ALREADY_ACTIVE` до старта модели и блокировал E1a. `free_mib` на macOS не является стабильной мерой доступного запаса (inactive pages реклеймятся ОС); порог free<1 GiB был ошибочным stop-сигналом. **Back-compat:** `--min-available-mib` (default 1024) — предпочтительный флаг; `--min-free-mib` оставлен как deprecated alias и после A-13 применяется к **available**; в JSON добавлены `stop_rule_basis:"available_mib"`, `amendment:"A-13"`, `thresholds.min_available_mib`. Старые снимки guard ≤1.1.0 (например, baseline 2026-12-28 `free_mib≈1475`) — исторические: в них `free_ram` был старым правилом; сравнивать их stop-условия с v1.1.1 нельзя без учёта A-13. **На момент A-13 другие пороги не менялись** (swap +1024, pressure ≥2 тогда, fallback <8%, driver load >600 s); **A-14** позже изменил persistence и default pressure level (см. блок A-14 ниже). Self-test на момент A-13: 30/30, dry-run 2026-12-29 — exit 0; evidence bench/e1h-self-test-2026-12-29.json, bench/e1h-guard-dryrun-2026-12-29.json.

> **Amendment A-14 — stop persistence + pressure critical (2026-12-29).** **Evidence (guarded E1a load probe, qwen4-35b-a3b, llama-swap :8081):** idle sample `available_mib=10924.9`, `swap_delta=-24`, `pressure=1`, heavy=0; during load `available=694.1`, `swap_delta=+71.8`, `pressure=2` (transient); next `available=1369.2`, `swap_delta=+235.6`, `pressure=2`; steady after ~20 s `available=2144.6`, `free=257.2`, `wired=18209`, `compressed=1567`, `swap_used=7933` (baseline 7298 → delta ≈+635), `pressure=1`, llama-server RSS 13838.6 MiB / footprint 4369.7 MiB, `/running` ready; after unload pressure=1, available ≈17 GiB. Нормальная загрузка большой модели на 24 ГБ транзиентно проваливает available и поднимает давление до warning; одно-сэмпловое правило (даже с `--max-pressure-level 4`) остановило бы загрузку на `available_ram 694.1 < 1024`, хотя модель успешно загружается. **Semantics:** `available_ram` стоп — только когда `available_mib < 1024` **3 последовательных сэмпла** (default; `--stop-persistence N`, default 3, min 1); `swap_delta > 1024` — так же 3 последовательных; `memory_pressure` — threshold default **4 (critical)** и немедленно, уровень 2 (warning) записывается (`pressure_warning_samples`) и не останавливает; fallback `memfree_pct < 8%` при недоступном sysctl — 3 последовательных; одиночный провал/превышение записывается (`min_available_mib`, `available_dip_samples`, `swap_delta_breach_samples`, `pending_persistence`) и счётчики сбрасываются при восстановлении. One-heavy, foreign-heavy и preflight-блокеры — немедленно без persistence. **На момент A-14 значения порогов не менялись** (1024 MiB, 1024 MiB, 8%, driver load >600 s); изменены временная persistence и семантика pressure level (`--max-pressure-level` default 4). **A-15 позже изменил defaults: available=512 MiB, swap=1536 MiB; persistence=3 и pressure critical=4 сохранены.** Self-test на момент A-14: 36/36; dry-run idle 2026-12-29 — exit 0; evidence bench/e1h-self-test-2026-12-29.json, bench/e1h-guard-dryrun-a14-2026-12-29.json.

> **Amendment A-15 — load-safe defaults + heavy false-positive filter (2026-12-29).** **Evidence (full E1a guarded run, qwen4-35b-a3b, llama-swap :8081):** during normal load available oscillated `13338 → 5254 → 737 → 2778 → 888 → 971 → 758` MiB and stopped on 3 consecutive <1024 (`888, 971, 758`); pressure was 2 (warning), `swap_delta` 1161 MiB, model still loading; earlier probe showed steady state after load `available 2144–2606`, pressure 1. At cleanup, `one_heavy_processes` fired on a tiny transient/zombie `ioreg` (pid 72604, pgid 63792 = llama-swap's PGID, RSS 2.8 MiB, args `(ioreg)`, ports []) counted as a second llama_cpp unit; `swap_delta` 1161 also exceeded the old 1024 default. **Semantics:** `min_available_mib` default **512 MiB** (was 1024) — stop when `available_mib < 512` for 3 consecutive samples; normal load minimum was 694–737, so 512 leaves margin while pressure-critical and swap rules still protect. `max_swap_delta_mib` default **1536 MiB** (was 1024) — stop when `swap_delta > 1536` for 3 consecutive samples; normal load reached +1161 and 1536 matches the earlier `smoke_models` guard. Persistence (3) and pressure semantics (critical 4 immediate, warning 2 recorded) are unchanged from A-14; one-heavy/foreign-heavy/preflight remain immediate. **Heavy filter:** zombies/defunct/kernel threads (`ps stat` containing `Z`, args starting `(`, `kernel_task`/`launchd`/PID ≤1) are excluded; non-engine helper/transient commands (`ioreg`, `footprint`, `ps`, `pgrep`, `sysctl`, `vm_stat`, `curl`, `python`/`python3`, `sh`/`bash` wrappers, etc.) are excluded unless their argv actually names an engine; a `child_of`/llama-swap PGID relationship alone is **not** heavy. A process is heavy only with a real engine executable/argv match (`llama-server`, `fermion`, `strata`, `litert-lm`, etc.), an expected engine listening port, or a model path in argv; non-executable matches require RSS ≥64 MiB (`min_engine_rss_mib`). Real `llama-server` (even small RSS) and Strata/LiteRT detection still count. **Thresholds changed only as above; all other thresholds unchanged.** Self-test: 40/40; idle dry-run 2026-12-29 — exit 0; evidence bench/e1h-self-test-2026-12-29.json, bench/e1h-guard-dryrun-a15-2026-12-29.json.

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
| `free_mib` | `(Pages free + Pages speculative) × page_size` из `vm_stat` | **диагностика (A-13); НЕ stop-порог**; на macOS idle free может быть <1 GiB |
| `free_only_mib` | `Pages free × page_size` | диагностика (на macOS «free» почти всегда мал) |
| `available_mib` | `(Pages free + speculative + inactive) × page_size` | **stop-правило A-13/A-15: available RAM <512 MiB** (3 последовательных сэмпла); name `available_ram`; также вход интерпретации/допуска |
| `wired_mib`, `compressed_mib`, `purgeable_mib` | соответствующие строки `vm_stat` | диагностика; compressor-рост — вторичный признак |
| `swap_used_mib` | `sysctl -n vm.swapusage`, поле `used` (M/G → MiB) | baseline и `swap_delta_mib = used − baseline` |
| `swap_total_mib`, `swap_free_mib` | `vm.swapusage` `total`/`free` | диагностика |
| `pressure_level` | `sysctl -n kern.memorystatus_vm_pressure_level`: 1=normal, 2=warning, 4=critical | **stop-правило: уровень ≥4 (critical, immediate, default — A-14); уровень 2 (warning) записывается (`pressure_warning_samples`), не останавливает**; `pressure_name` для отчёта |
| `memfree_pct` | `memory_pressure -Q` → `System-wide memory free percentage` | только fallback-порог при недоступном sysctl (<8%, как в `smoke_models.py` [Ф]) и диагностика; **не** «свободная RAM» |
| `loadavg` | `os.getloadavg()` / `sysctl -n vm.loadavg` | только диагностика; **не путать** с «load/readiness >600 с» (это время готовности модели, п. 3.4) |

[Ф] На 2026-12-28 22:16 MSK (снимок в артефакте): `free_mib ≈ 1475`, `free_only ≈ 1240`, `available ≈ 10608`, `swap_used ≈ 4074 MiB` (total 5120), `pressure_level=1`, `memory_pressure` free% = 83. Это иллюстрирует, что `memory_pressure` free% и `vm_stat` free — разные величины; смешивать нельзя. Текущее `swap_used` — историческое (swap на macOS не обнуляется после прошлых нагрузок), поэтому stop-условие всегда **относительно baseline окна**, а не абсолютное.
[Ф] На 2026-12-29 idle-снимок (idle-снимок guard (2026-12-29)): `free_mib ≈ 296.8` (Pages free 55.0 + speculative ~242), `available_mib ≈ 8694.2` (free+spec+inactive), `pressure_level=1`, `memory_pressure` free% = 72, `swap_used ≈ 3410.12`, `swap_delta=0`, heavy=0. Старый guard на `free_mib <1024` останавливался сразу, без нагрузки; **A-13** перевёл stop на `available_mib`, **A-15** снизил default до 512 MiB (3 consecutive), поэтому такое idle-состояние окно не блокирует. Исторический baseline 2026-12-28 (`free_mib≈1475`) остаётся в старых артефактах; его нельзя использовать как доказательство, что `free_mib` — надёжный stop-сигнал.
[Ф] `sysctl -n vm.memory_pressure` на этом хосте возвращает `0` (не уровень), тогда как `kern.memorystatus_vm_pressure_level` = 1. Governor-код использует `vm.memory_pressure` — его поле `pressure` будет пустым/0; замеры и guard используют `kern.memorystatus_vm_pressure_level`. Это расхождение зафиксировано для lead/M2/M6 (правка governor вне scope T-08).

**Стартовые stop-условия (конфиг; по Плану §6 «уточняются после первой сессии»)** [Р]/[П]:
- `swap_delta_mib > 1536` (**A-15**; default `--max-swap-delta-mib 1536`) — STOP только после **3 последовательных** сэмплов (default `--stop-persistence 3`, A-14); одиночное превышение записывается (`pending_persistence`, `swap_delta_breach_samples`), но не останавливает; счётчик сбрасывается при восстановлении;
- `available_mib < 512` (available RAM = free + speculative + inactive; **A-15** default `--min-available-mib 512`, было 1024) — STOP только после **3 последовательных** сэмплов (A-14); одиночный провал записывается (`available_dip_samples`, `min_available_mib`), но не останавливает; rule name `available_ram`; `free_mib`/`free_only_mib` — только диагностика;
- `pressure_level ≥ 4` (critical; **default threshold, A-14**) — STOP **немедленно**; уровень 2 (warning) записывается (`pressure_warning_samples`, `max_pressure_level`), но **не** останавливает; если sysctl недоступен, fallback `memfree_pct < 8` — STOP после 3 последовательных сэмплов (A-14);
- `--stop-persistence N` (default 3, min 1) управляет только temporal persistence для available/swap/fallback; one-heavy, foreign-heavy и preflight-блокеры остаются немедленными;
- `load/readiness > 600 s` (время до готовности движка, таймер драйвера) — STOP сценария;
- больше одной тяжёлой модели/процесса (`llama-swap /running` >1 или >1 heavy-процесса: дочерние llama-swap / процессы с путями моделей проекта; backend-хелперы LM Studio/Ollama, даже если бинарь называется `llama-server`, heavy не считаются) — STOP (нарушение инварианта);
- абсолютный дедлайн до первого токена >2640 с; очередь+drain >600 с; загрузка >600 с; prefill >1440 с; idle после первого токена >300 с — STOP сценария (таймеры драйвера; проектные значения Плана §3, не измерения);
- истечение таймаута сценария/`--max-seconds`, OOM/системное убийство, падение движка, ошибка сэмплера, просьба пользователя — STOP и запись.
Пороги 1536 MiB (swap) / 512 MiB (available) и 8% (fallback) не «подкручиваются» в ходе сессии; persistence (default 3) и `--max-pressure-level` (default 4) фиксируются в артефактах; изменение после первой сессии — только через checkpoint/ADR с записью [Р].
[Ф] До A-13 на idle-хосте `free_mib` уже был ~1.4 GiB и метрика плавала на гигабайт от фоновой активности; 2026-12-29 idle `free_mib` упал до ~297 MiB и старый `--dry-run` немедленно возвращал STOP без нагрузки. **A-13** устраняет этот ложный STOP: порог считается по `available_mib` (2026-12-29 idle ≈8.7 GiB), а `free_mib` оставлен диагностикой. Это осознанный fail-safe: окна проводятся на тихой машине; если `--dry-run` возвращает exit 2 из-за start-блокеров или уже активных stop-правил (swap/pressure/available), сессия не стартует. При тяжёлой загрузке срабатывание порога — валидный результат («не влезает в бюджет»), а не повод молча поднять порог.
[Ф] **A-14 evidence (guarded E1a load probe 2026-12-29, qwen4-35b-a3b, llama-swap :8081):** idle `available=10924.9`, `swap_delta=-24`, `pressure=1`, heavy=0 → loading `available=694.1`, `swap_delta=+71.8`, `pressure=2` → `available=1369.2`, `swap_delta=+235.6`, `pressure=2` → steady (~20 s) `available=2144.6`, `free=257.2`, `wired=18209`, `compressed=1567`, `swap_used=7933` (baseline 7298, delta ≈+635), `pressure=1`, llama-server RSS 13838.6 MiB / footprint 4369.7 MiB, `/running` ready; after unload `pressure=1`, available ≈17 GiB. Обычная загрузка большой модели на 24 ГБ транзиентно проваливает available и поднимает давление до warning; одно-сэмпловое правило (даже с `--max-pressure-level 4`) остановило бы успешную загрузку на `available_ram 694.1`. Поэтому A-14 вводит persistence=3 для available/swap/fallback и делает warning не-стоповым, оставляя критический pressure=4 немедленным.
[Ф] **A-15 evidence (full guarded E1a run 2026-12-29):** during normal load available oscillated `13338 → 5254 → 737 → 2778 → 888 → 971 → 758` MiB; 3 consecutive `<1024` (`888, 971, 758`) stopped a load that succeeds (steady after load `available 2144–2606`, pressure 1). Default `available` lowered to **512 MiB** and `swap` raised to **1536 MiB** (load reached `swap_delta +1161`); persistence=3 and pressure critical=4 remain. At cleanup a zombie/transient `ioreg` (RSS 2.8 MiB, llama-swap PGID) was falsely counted as a second llama_cpp unit; A-15 excludes zombie/kernel/tiny helper processes and requires a real engine match (see §12.2/A-15 block).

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
- **Пик vs после загрузки.** В `scenario.memory` пишем и `resident_load_mib` (после загрузки/прогрева), и `peak_epoch_mib` (пик footprint за сценарий из guard-сэмплов + boundary-снимков). Для stop-правил используется системный available/swap/pressure (A-13/A-14/A-15), а не footprint; `free_mib` — диагностика.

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
| Процессы | `ps -axo pid=,ppid=,pgid=,rss=,etime=,args=`; `lsof -nP -iTCP -sTCP:LISTEN -Fpcn`; `footprint -p PID -f bytes` | heavy = дочерние процессы llama-swap (`llama-server`/`fermion serve`), процессы с путями моделей проекта (`/local-llm-mac/models/`, `fermion serve neutrino-2`), а с E1-H — распознанные процессы **Strata-Metal** и **LiteRT-LM** (имена/пути/порты, §12), плюс foreign-heavy выше RSS-порога; backend-хелперы LM Studio/Ollama не считаются heavy |
| Strata-Metal (default :10101) | процесс/порт через `ps`/`lsof`; отдельного стандартного read-only «loaded» endpoint не зафиксировано; при наличии — `GET /v1/models` вне guard | E1b; фактическое имя бинаря/порт подтверждаются установщиком и задаются в `--config`/`--expected-port`; §12 |
| LiteRT-LM (default :9379) | процесс/порт через `ps`/`lsof`; ожидаемые порты задаются в конфиге | E1c; `litert-lm 0.21.0 serve` по умолчанию `--port 9379` (установленный package `serve/module.py`); при другом порте launch — override `--expected-port`/config; любой listening-порт PID фиксируется всегда; §12 |

---

## 4. Прибор: `scripts/measure_guard.py`

**Назначение.** Read-only guard/сэмплер для окон: проверяет стартовые блокеры, снимает системную память/Metal/состояния движков/процессы каждые 2 с, применяет stop-правила, пишет JSONL, при `--wrap` останавливает только свою measurement-команду. **E1-H (v1.1.0; A-13 в v1.1.1; A-14 в v1.1.2; A-15 в v1.1.3):** добавлены распознавание Strata-Metal/LiteRT-LM, порты/PID-PGID, атрибуция RSS/footprint, foreign-heavy, one-heavy между всеми движками, `--config`/`--engine-profile`/`--label`/`--out-dir`/`--expected-port`, надёжный PGID-cleanup и поля JSONL; A-13 переводит RAM stop на available_mib; A-14 вводит persistence=3 для available/swap/fallback и pressure stop только на critical (4); A-15 меняет defaults (available 512, swap 1536) и фильтрует zombie/kernel/helper/child_of false positives. Старые поля и коды выхода сохранены. Полный контракт — **§12**.

**Режимы и коды выхода** (проверено 2026-12-28):

| Режим | Команда | Поведение | Exit |
|---|---|---|---|
| dry-run (по умолчанию) | `python3 scripts/measure_guard.py --dry-run` (или без флагов) | один снимок; печатает память/движки/список проверяемых правил; **не пишет файлы**, не делает POST, не грузит/не выгружает | 0 — нет активных stop-правил и start-блокеров; 2 — правило уже активно или старт заблокирован; 64 — ошибка CLI (в т.ч. `--out` с dry-run) |
| dry-run JSON | `python3 scripts/measure_guard.py --dry-run --json` | то же, машиночитаемый объект `schema=measure-guard-snapshot/v1` | те же |
| watch | `python3 scripts/measure_guard.py --watch --samples N` или `--duration S [--out file]` | сэмплит каждые 2.0 с (настраивается `--interval`, мин 0.5), печатает компактные строки; при stop — exit 2, событие `stop`; сам ничего не убивает/не выгружает; `--out` пишет JSONL (только новый файл, без `--append` — падает, если существует) | 0/2/3/64/130(Ctrl-C) |
| wrap (рекомендуется для окон) | `python3 scripts/measure_guard.py --wrap --interval 2.0 --baseline-swap-mib <pre> --out bench/<run>.samples.jsonl -- python3 <driver.py> ...` | драйвер запускается в собственной группе процессов (`start_new_session`), guard сэмплит; при stop/max-seconds шлёт SIGTERM только этой группе, через `--grace` (10 с) SIGKILL; движки не трогает; после завершения — финальный сэмпл | 0/2/3/64/124(max-seconds)/код ребёнка |
| preflight (внутри watch/wrap) | — | до старта: все движки достижимы, модели не загружены, heavy-процессов ≤1; иначе exit 3 (`PREFLIGHT_BLOCKED`) или 2 (`STOP_CONDITION_ALREADY_ACTIVE`) | 2/3 |

**Порог по умолчанию:** `--max-swap-delta-mib 1536` (**A-15**), `--min-available-mib 512` (**A-15**; было 1024; `--min-free-mib` — deprecated alias, применяется к available), `--max-pressure-level 4` (**A-14** default critical; 2 warning is recorded but does not stop), `--stop-persistence 3` (**A-14**), `--min-memfree-pct 8` (fallback), `--interval 2.0`. `--baseline-swap-mib` — **обязательно передавать в окне** (иначе baseline = swap на старте guard; для dry-run это даёт delta=0 и не заменяет pre-window baseline). `--dry-run` с `--baseline-swap-mib` проверяет stop-условия относительно него; для post-cleanup используется `--max-swap-delta-mib 256` (см. §5.4). **A-14/A-15:** одиночные превышения swap/available/fallback и warning pressure записываются, но не останавливают; stop наступает после `--stop-persistence` последовательных сэмплов (default 3) или немедленно при pressure ≥4 / one-heavy / foreign-heavy. **A-15** также меняет heavy-детекцию: zombie/kernel/tiny helper'ы и `child_of`/PGID-совпадение сами по себе не heavy (см. §12.2).

**Что guard проверяет (dry-run перечисляет это в `would_check`):** swap_delta >1536 MiB **3 последовательных** сэмпла; **available (free+speculative+inactive) <512 MiB — A-13/A-15, 3 последовательных**; `free_mib`/`free_only_mib` только диагностика; **pressure level ≥4 (critical) — немедленно; level 2 warning записывается, не стоп**; fallback <8% (при недоступном sysctl) — 3 последовательных; >1 heavy в `/running` или >1 heavy-процесса/юнита (llama-swap/Fermion/Strata/LiteRT/foreign; zombie/kernel/tiny helper'ы и `child_of`/PGID-only исключены — A-15) — немедленно; foreign-heavy — немедленно; стартовые блокеры (required-движки/bridge, уже загруженные модели, >1 heavy, foreign-heavy, target engine/port). **Не входит в guard (driver-enforced, перечислено в `driver_enforced`):** load/readiness >600 с, абсолютный дедлайн первого токена ≤2640 с, очередь/load/prefill/idle-таймауты сценария, TTFT/decode, phase-маркеры, bisection `contextWindow`, join сэмплов.

**Формат JSONL (`--out`, watch/wrap):** первая строка `{"type":"start","mode":"watch|wrap","guard_version":"1.1.3","amendment":"A-15","amendments":["A-13","A-14","A-15"],"stop_rule_basis":"available_mib","stop_persistence":3,"max_pressure_level":4,"timestamp","baseline_swap_mib","baseline_source","argv"|"child_cmd"}`, далее сэмплы `{"type":"sample","timestamp","monotonic_s","swap_used_mib","swap_delta_mib","free_mib","free_only_mib","available_mib","wired_mib","compressed_mib","pressure_level","pressure_name","memfree_pct","loadavg","llama_swap_running","ollama_loaded":[...],"lmstudio_loaded","heavy_process_count","stop_rule_basis":"available_mib","stop_persistence":3,"stop_state":{...},"triggers"}`, события `{"type":"stop"|"sampling_gap"|"interrupted"|"end"}`. `free_mib` — диагностика; stop по RAM — `triggers[].rule=="available_ram"` после 3 последовательных сэмплов `<512`; swap stop — 3 последовательных `>1536`; pressure warning=2 не stop; critical=4 stop сразу. При опоздании сэмплера >интервала пишется `sampling_gap{late_by_s}`; дыра >6 с помечает сценарий `partial` (если не объяснена в отчёте). В `wrap` дополнительно финальный сэмпл после остановки ребёнка.

**E1-H (v1.1.0; A-13 в v1.1.1; A-14 в v1.1.2; A-15 в v1.1.3):** `guard_version` стал `1.1.0`; в `start` добавлены `label`, `engine_profile`, `config{source,path,file_sha256,effective_sha256,config_version,foreign_heavy_min_rss_mib}`, `out`; в `sample` — `heavy_processes[]`, `heavy_units[]`, `foreign_heavy_processes[]`, `ignored_heavy_processes[]`, `engine_memory`, `engine_ports`, `port_checks`, `window`, `foreign_heavy_min_rss_mib`; в `wrap` — события `child_started`, `cleanup` (и `error` при сбое guard), финальный `end` с `peak` и `cleanup`. A-13 добавляет `amendment`, `stop_rule_basis` и trigger `available_ram` вместо `free_ram`. A-14 добавляет `amendments`, `stop_persistence`, `stop_state` (`dips`/`warning`/`breach` counts, streaks) и `pending_persistence` в dry-run; persisted-триггеры требуют 3 последовательных сэмпла, pressure level 2 не стоп, level 4 — немедленный стоп. A-15 меняет defaults (available 512, swap 1536) и heavy-фильтр (`stat`/zombie/kernel/helper exclusion, `model_path`/expected-port, `min_engine_rss_mib`). Старые поля не удалены; точный список полей — §12.6.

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
- **A-13 (2026-12-29):** после перевода RAM stop-правила на `available_mib` `python3 scripts/measure_guard.py --dry-run --json` → **exit 0**, `result: OK`, `start_blockers: []`, `would_stop_now: []` при `free_mib≈589.9` (<1024), `available_mib≈8901.1`, pressure=1, swap_delta=0, heavy=0. Артефакт: bench/e1h-guard-dryrun-2026-12-29.json. Старое доказательство 2026-12-28 относится к guard v1.0.0 с правилом `free_ram` и сохранено как историческое.
- **A-14 (2026-12-29):** idle dry-run `--dry-run --json` → **exit 0**, `result: OK`, `start_blockers: []`, `would_stop_now: []`, `pending_persistence: []`; `available_mib` ≈13.4 GiB (free ≈190 MiB — диагностика), pressure=1, heavy=0, thresholds `stop_persistence=3`, `max_pressure_level=4`. `/running=[]`, `/api/ps={"models":[]}` до/после. Артефакт: bench/e1h-guard-dryrun-a14-2026-12-29.json.
- **A-15 (2026-12-29):** idle dry-run `--dry-run --json` → **exit 0**, `result: OK`, `start_blockers: []`, `would_stop_now: []`, `pending_persistence: []`; `available_mib` ≈14.1 GiB, pressure=1, heavy=0, thresholds `min_available_mib=512`, `max_swap_delta_mib=1536`, `stop_persistence=3`, `max_pressure_level=4`. `/running=[]`, `/api/ps={"models":[]}` до/после. Артефакт: bench/e1h-guard-dryrun-a15-2026-12-29.json.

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
- **STOP** (любое из §3.1/§3.4): guard печатает `STOP` и (в `--wrap`) шлёт SIGTERM группе драйвера; драйвер прекращает слать запросы; оператор НЕ убивает движки/чужие процессы; фиксирует `stop{rule,observed,threshold,sample_ts,phase}`, `status=aborted_by_stop`; далее cleanup (ниже). После memory-STOP (available/swap/pressure) новые сценарии в этом окне не запускаются; новое окно — только после cleanup и решения lead. После не-памятного STOP (таймаут prefill/load, engine error, context too big) допускается максимум один повтор в том же окне, если состояние чистое; повтор и причина записываются. При OOM/убийстве ОС/падении движка — `status=failed_oom|failed_engine`, полный дамп доступных сэмплов/логов; не скрывать.
- Таймаут клиента драйвера: на сценарий выставлять по SLO (например, load ≤600, first-token ≤2640, total ≤3600); по истечении — STOP и запись, без автоматического retry.

### 5.4 Cleanup после окна (обязателен до закрытия; критерии [Р]/[П])

1. Выгрузить **только своё**: llama-swap — `POST /api/models/unload` с телом `{}` только если `/running` в точности равен нашим моделям (иначе per-model unload, если v286 его поддерживает, иначе ждать TTL и не трогать чужие); Ollama — `ollama stop <tag>` (или `keep_alive:0` для модели, которую мы загрузили); LM Studio — `lms unload <identifier>` (не `-a`). Команды и exit-коды записать.
2. Подождать завершения (llama-swap `unloadTimeout:30`; TTL 900 не ждать, если разрешена явная выгрузка своих; если per-model API недоступен — окно планируется с учётом до 15 мин ожидания). Убийство процесса — только по ownership (S10), с проверкой PID/PGID/родителя; никогда `pkill` по имени.
3. Проверить и записать: `GET :8081/running` = `{"running":[]}`; `GET :11434/api/ps` = `{"models":[]}`; `lms ps --json` = `[]`; heavy-процессов (в смысле guard: дочерние llama-swap/проектные модели/Strata/LiteRT, foreign) 0; нет наших HTTP-соединений/дочерних процессов-сирот; `swap_used ≤ baseline + 256 MiB` (AC-27/План §6); **`available_mib ≥ baseline_available − 512 MiB`** (допуск [П]/A-13; `free_mib` фиксируется как диагностика, не критерий); `pressure_level = 1` после ≥30 с покоя; `loadavg` вернулся к допороговому (информативно); хэши config/профиля/plist совпадают с pre-window; `df` не изменился существенно (если писались только логи).
4. Guard post-check: `python3 scripts/measure_guard.py --dry-run --stop-persistence 1 --baseline-swap-mib <pre> --max-swap-delta-mib 256 --min-available-mib <baseline_available-512>` → exit 0; приложить вывод/снимок. (Математически это проверяет swap ≤ baseline+256 и available ≥ baseline−512; `--min-free-mib` — deprecated alias для available; pressure/движки — как в dry-run. A-14: для односнимкового post-check используется `--stop-persistence 1`, чтобы одиночное остаточное превышение не было только `pending_persistence`; в живом окне default persistence=3. Альтернатива — `--watch --samples 3 --interval 2` с теми же порогами.)
5. Записать `cleanup` в session JSON: `{passed, unloaded[], commands[], checks{...}, post_snapshot{}, guard_post_exit, orphan_pids[], swap_delta_mib, available_delta_mib, free_delta_mib, config_hashes_equal, cleaned_at}`. Cleanup proof = этот блок + post-снимок + ссылка на артефакт. **Следующее окно запрещено, пока `cleanup.passed != true`**; при неудаче — `cleanup_failed`, блокер lead, разбор (не «спрятать»).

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
`--dry-run` (exit 0), хэши, версии, состояния движков, `--baseline-swap-mib`, `free/available/pressure/swap`, `metal_budget`, пустые `/running`, `/api/ps`, `lms ps`; запись в session JSON `baseline{}` (A-13/A-15: `available_mib` — stop-basis, `free_mib` — диагностика; A-14: `stop_persistence=3`, pressure stop level 4; A-15: defaults available 512/swap 1536). Повтор после cleanup — `--dry-run --stop-persistence 1` с `--max-swap-delta-mib 256` и `--min-available-mib <baseline_available-512>` (или deprecated `--min-free-mib` с тем же значением).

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
4. Зафиксировать `sum_resident_mib`, `peak_system`, `available_mib` (A-13 stop-basis), `free_mib` (диагностика), `swap_delta`, `pressure` в каждой точке; вычислить остаток по формуле §9.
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
- `metal_budget_mib` (18186.2 MiB [Ф]) и `available_mib` (A-13 stop-basis) / `free_mib` (диагностика) baseline;
- `stop`-исходы (что не влезло/не прошло SLO) — как отрицательные evidence;
- латентности TTFT/prefill/decode и `contextWindow_slo` — для SLO/таймаутов DSH (M4) и выбора ctx.
**Формула допуска (План §3, MAJ-5/N-01) — протокол даёт для неё числа:** `non_llm_base` = RSS ОС/DSH/Electron/демонов движков/губернатора без памяти моделей; `own_protected` = память governor-owned instance под active/job или hot-set reservation; `own_warm_evictable` = warm без reservation; `own_resident = own_protected + own_warm_evictable`; `foreign_resident` = память внешних загрузок (один раз); `usable = min(RAM_physical − non_llm_base − margin_ram, METAL_limit − margin_metal)`; `available = usable − own_resident − foreign_resident`; `free_for_new = available + own_warm_evictable`; условие `incremental_new + reserved_new ≤ free_for_new`; стоимость нового instance = `weights_resident + KV(ctx,quant) + per-engine overhead` (в протоколе — `instance_cost_mib(ctx)`, с прозрачной разбивкой/пометками); **margins стартовые 2 GiB RAM / 1 GiB Metal до калибровки**; после загрузки фактические RSS/Metal сверяются с прогнозом; превышение прогноза >10% запрещает дальнейшие загрузки и требует reconcile (выгружать только своё evictable warm) [Р]. Пример числового unit-кейса (AC-34): usable=100, protected=20, warm=30, foreign=10 → free_for_new=70; 71 отклоняется.
**A-04a (правило, gate M0):** измеренный минимум sidecar (decision/embedding/память; reflex — отключён, историческая часть A-04a) резервируется, остальное — оппортунистически; при нехватке выбор (BUSY sidecar / меньше ctx / гибрид) — за пользователем [Р]. **A-04b (цифры, gate M5):** только после завершённой T-14 (d3.1-nano + embeddings + минимум один тяжёлый кандидат (Muse или Qwen4) + heavy+sidecar), проверенного verifier/reviewer evidence и голосования на gate M5; протокол S6/D1/E1–E4 даёт для этого данные. T-15 (Fermion) — окно или deferred до M3; до закрытия Neutrino-2 не экспонируется [Р].

> **Reflex/A-04a note (v0.5.2; E1-H/A-13/A-14/A-15 update 2026-12-29).** Reflex отключён (оба плагина; сообщение пользователя), не активный потребитель; упоминание reflex в A-04a — историческое. E1-H выполнен (protocol v1.1.3 / guard 1.1.3, §12): guard/протокол покрывают Strata-Metal и LiteRT-LM; RAM stop — `available_mib` 512 с persistence=3 (A-13/A-14/A-15), swap stop — 1536, pressure stop — critical=4. Self-test — bench/e1h-self-test-2026-12-29.json. Окна E1b/E1c открываются только после pass E1-H и отдельного «да» на окно. По решению пользователя AP-09 больше не является пользовательским gate (максимально достижимый контекст — задача E1); E1-H при этом не меняет `metal_margin`/admission — только evidence/рекомендация, изменение чисел требует явной записи.
**Как трактовать «не влезло»:** STOP/срабатывание порога → сценарий `aborted_by_stop`/`not_fit`; это evidence для A-04b (нужен меньший ctx/квант, BUSY sidecar или гибрид), а не основание молча снизить порог или пропустить строку. `contextWindow` в DSH-row = `contextWindow_slo` (минимум из SLO и памяти), не native/1M; `maxTokens` — отдельно, не 128K [Р].

---

## 10. Самокритика, pre-mortem, неоднозначности

**Pre-mortem: как провалить приёмку (и что в протоколе этому противостоит):**
1. *«Все 19 измерены», а тяжелые — только на входной длине при фиксированной KV, без 4K/32K-ёмкости.* → S1 требует оба замера; иначе строка `partial`. Требуется подтверждение трактовки на gate (§3.4) [Г].
2. *Замерили при уже загруженном чужом/предыдущем heavy.* → preflight exit 3, `--allow-loaded` запрещён для окон (флаг есть только для аварийного наблюдения), preflight-блокеры пишутся в артефакт.
3. *Stop не сработал, потому что порог available RAM считали по `memory_pressure` %.* → явное определение A-13: stop-метрика — `available_mib = free + speculative + inactive` из `vm_stat`; `free_mib` (free+speculative) — диагностика; `memory_pressure` % — только fallback/diagnostic; пример 2026-12-28: 83% vs free 1475 MiB, 2026-12-29: 72% vs free 296.8 / available 8694.2 MiB показывает разницу [Ф].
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
14. *Guard остановил окно на idle-хосте из-за `free_mib <1 GiB` до старта модели (E1a, 2026-12-29).* → **A-13**: остановка по `available_mib` (free+speculative+inactive); `free_mib` — диагностика; dry-run проверен: свободно <1 GiB, available ≈8.7 GiB → exit 0.
15. *Guard принял zombie/tiny helper (ioreg, RSS 2.8 MiB, llama-swap PGID) за вторую тяжёлую модель и убил окно.* → **A-15**: zombie/defunct/kernel и non-engine helper'ы исключены; `child_of`/PGID сами по себе не heavy; требуются engine executable/argv, expected port или model path в argv (RSS ≥64 MiB для не-executable); self-test: zombie ioreg в llama-swap PGID → heavy_count=1, transient ioreg → 0, реальный llama-server → counted.

**Открытые неоднозначности/неизвестные (владелец → задача):**
- [Г] Тяжёлые 4K/32K: ёмкость KV (копия) и/или длина входа — трактовка и объём окон (architect/lead → gate M0/M3; протокол требует оба замера).
- [Г] `recommendedMaxWorkingSetSize` 18186.2 MiB vs «≈18.2 GiB» в Плане/README: единицы/значение для admission (architect → gate; используем измеренное 18186.2 MiB).
- [Г] `vm.memory_pressure`=0 vs `kern.memorystatus_vm_pressure_level`: governor-детект pressure не работает на хосте; правка — M2/M6, не T-08.
- [Г] LM Studio `lms ps --json`/loaded_instances поля памяти и JIT-вытеснение не подтверждены до загрузки; записываем все поля/факты, не додумываем.
- [Г] llama-swap неявное вытеснение B→A без явной выгрузки (groups/exclusive) в прод-конфиге не тестируется; вопрос M2/ADR.
- [Г] embeddinggemma-2/biomed: `model_info` 262144/512 vs план «8K/768d»; выходная размерность/ctx — по факту `/api/embed`; cap для замера 8192 [П].
- [Г] DSH effective row/таймауты: значения Плана [Р], фактические — T-04a; до этого DSH-прогоны не проводятся.
- [Р] **A-13 (2026-12-29):** RAM stop-порог считается по `available_mib <1024 MiB`, `free_mib` — диагностика; старое правило `free_ram` отменено. Значение порога 1024 MiB и остальные пороги (swap/pressure/load) не менялись; дальнейшая калибровка — только через checkpoint/ADR (План §6).
- [Р] **A-14 (2026-12-29):** available/swap/fallback stop требуют 3 последовательных сэмплов (`--stop-persistence`, default 3, min 1); pressure stop — default level 4 (critical, немедленно), level 2 warning записывается и не стоп; one-heavy/foreign/preflight — немедленно. Числовые пороги 1024/1024/8% и driver load >600 s не менялись; калибровка — только через checkpoint/ADR.
- [Р] **A-15 (2026-12-29):** defaults снижены/повышены по evidence нормальной загрузки: `min_available_mib=512`, `max_swap_delta_mib=1536` (persistence=3, pressure critical=4 сохранены); heavy-детекция требует реального engine match (executable/argv, expected port, model path + RSS ≥64 MiB для non-executable), zombie/kernel/tiny helpers и `child_of`/PGID-only исключены. Калибровка далее — только через checkpoint/ADR.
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
| stop-условия (swap>1536 MiB и available<512 MiB **[A-15, persistence=3]**, pressure critical=4 **[A-14]**, load>600 с), сэмпл 2 с, RAM/swap/Metal/движки | §3.1–3.2, §4, §5.3 | определено; guard проверен dry-run [Ф]; A-13/A-14/A-15 evidence 2026-12-29 |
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

---

## 12. E1-H — покрытие Strata-Metal и LiteRT-LM (implemented)

**Статус:** [Ф] реализовано 2026-12-29: protocol v1.1.3 (E1-H + Amendments A-13, A-14, A-15), guard `1.1.3`. Self-test: **40/40 passed** (см. §12.8 и bench/e1h-self-test-2026-12-29.json); dry-run после A-15 — exit 0, bench/e1h-guard-dryrun-a15-2026-12-29.json (A-14/B: bench/e1h-guard-dryrun-a14-2026-12-29.json, A-13: bench/e1h-guard-dryrun-2026-12-29.json). **Живые окна E1b/E1c не проводились**; реальные тяжёлые рантаймы в self-test не запускались. Фактические имена бинарей/лаунчеров и порты подтверждаются установщиком (installer evidence / launch notes); если они отличаются от дефолтов — переопределить через `--config` / `--expected-port`. Guard остаётся read-only по отношению к движкам/профилю/сервисам: только `ps`, `lsof`, `footprint`, `vm_stat`/`sysctl`, GET к loopback и сигналы **собственной** дочерней process group в `--wrap`.

### 12.1 Что покрыто

- **Детекция heavy-процессов:** llama.cpp runners (`llama-server`, `llama-cli`, project `llama.cpp`/`models` пути), Fermion (`fermion serve`, включая neutrino-2), **Strata-Metal** (`strata-metal*`, `strata`, `engines/strata*`, preset `qwen4-gsq-iq3xxs-metal`, `models/qwen4-gsq*`), **LiteRT-LM** (`litert-lm*`, `litert_lm`, `litert`, `engines/litert*`, `models/qwen4-litert*`), плюс существующие llama-swap children и Ollama/LM Studio.
- **Память/процессы:** для каждого heavy/foreign/daemon процесса — `pid`, `ppid`, `pgid`, `rss_mib`, `etime`, `args` (усечённо), `engine`, `match_reason`, `foreign`, TCP-listening `ports` (все порты этого PID, не только ожидаемые), `phys_footprint_mib` (macOS `footprint -p PID -f bytes`, если доступно). Сводка по движкам: `engine_memory` (process/unit count, сумма RSS и доступного footprint, PID/порты).
- **Порты:** `lsof -nP -iTCP -sTCP:LISTEN -Fpcn` (read-only); `port_checks` по ожидаемым портам сервисов; `engine_ports` по движкам; `listening_ports_by_pid`. Ожидаемые порты: llama-swap `8081`, bridge `8080`, Ollama `11434`, LM Studio `1234`, Strata default `10101` (подтверждено установленным preset `run.sh`), LiteRT default `9379` (`litert-lm 0.21.0 serve`). Любой listening-порт PID фиксируется всегда; ожидаемый порт — настраиваемый (config/`--expected-port`).
- **One-heavy между всеми движками:** heavy-юниты считаются по совместимым с прежней семантикой правилам; добавляются Strata/LiteRT и foreign-heavy выше порога. Второй heavy-юнит (включая foreign) — trigger `one_heavy_processes`; `llama-swap /running >1` по-прежнему trigger `one_heavy`; preflight блокирует `>1 heavy` и foreign-heavy (см. §12.3).
- **Guarded window:** `--wrap` запускает target-команду в собственной process group (`start_new_session`), сэмплит с `--interval` (default 2.0), применяет stop-пороги T-08 с **A-13/A-14/A-15** (swap >1536 и **available<512** — 3 последовательных сэмпла; `free_mib` диагностика; pressure ≥4 critical немедленно, level 2 warning записывается; foreign/one-heavy немедленно) и при stop/`--max-seconds`/`KeyboardInterrupt`/ошибке guard завершает **всю** группу (SIGTERM → `--grace` → SIGKILL). После нормального выхода дочерней команды guard также добивает оставшиеся процессы её группы (осиротевшие engine/worker) и записывает `cleanup`; новые движки, запущенные внутри окна, не остаются сиротами, если остались в группе.
- **Внешнее окно:** `--watch` — read-only монитор без владения процессами (оператор/драйвер сами останавливают и чистят движки). Он не убивает ничего.
- **Конфигурируемость:** имена/паттерны движков, expected ports, foreign-порог, whitelist/ignore и обязательность сервисов задаются JSON-конфигом; CLI-оверрайды — `--config`, `--expected-port`, `--foreign-heavy-min-rss-mib`.

### 12.2 Детекция и конфигурация

CLI (v1.1.3; старые флаги сохранены):

| Флаг | Назначение |
|---|---|
| `--config PATH` | JSON-конфиг; рекурсивно мержится с дефолтами (dict мержится, **списки заменяются**). Невалидный JSON/файл — exit 64 |
| `--engine-profile {auto,llama_swap,llama_cpp,strata,litert}` | цель окна для preflight-проверок; `auto` (default) — без target-специфичной проверки. Профиль не меняет stop-пороги и не является admission-решением |
| `--expected-port ENGINE=PORT` | override `services[ENGINE].expected_ports`; можно повторять; например `litert=10102` |
| `--foreign-heavy-min-rss-mib N` | override порога foreign-heavy (default 2048 MiB RSS) |
| `--label LABEL` | метка окна в `start`/`end` и в имени файла `--out-dir` |
| `--out-dir DIR` | писать JSONL в `DIR/guard-<label>-<UTC>-<pid>.jsonl` (watch/wrap only; dry-run запрещает) |
| `--out PATH` | прежний явный путь JSONL (watch/wrap only; `--append` как раньше) |
| `--min-available-mib N` | **A-13/A-15** stop-порог available RAM (`free+speculative+inactive`), default **512**; заменяет старый `--min-free-mib` |
| `--min-free-mib N` | deprecated alias для `--min-available-mib`; после A-13 применяется к available, не к free; при одновременном задании разных значений — exit 64 |
| `--max-swap-delta-mib N` | **A-15** stop-порог swap delta, default **1536**; 3 последовательных сэмпла (A-14) |
| `--stop-persistence N` | **A-14** число последовательных нарушений для available_ram/swap_delta/fallback (default 3, min 1); one-heavy/foreign/preflight всегда немедленно |
| `--max-pressure-level N` | **A-14** немедленный stop при `pressure_level >= N`; default 4 (critical); 2 (warning) записывается, но не останавливает |

Дефолтный конфиг (`DEFAULT_CONFIG` в `measure_guard.py`) содержит:

- `engines`: `strata`, `litert`, `fermion`, `llama_cpp`; поля `executable_names` (точные basenames), `executable_patterns` (regex по basename), `arg_patterns` (regex по полной командной строке — сильный engine/argv-сигнал), `model_path_patterns` (regex по model path в argv — слабый сигнал, требует RSS ≥64 MiB и non-interpreter), `exclude_patterns`, `count_mode` (`process` — каждый процесс; `pgid` — один юнит на `(engine, pgid)`), `heavy`. `child_of` больше не используется как достаточный признак (A-15).
- `min_engine_rss_mib` (default 64): floor RSS для не-executable матчей (engine-argv/model path/expected port); процессы с меньшим RSS не считаются heavy, если это не настоящее engine-имя (`llama-server`, `fermion`, `strata`, `litert-lm` и т.п.).
- `services`: `expected_ports`, `required` (для llama-swap/bridge/Ollama/LM Studio default `required=true` — прежняя семантика; Strata/LiteRT `required=false` — они не обязаны быть подняты до окна; E1b/E1c поднимают их внутри окна/драйвером).
- `daemons`: распознавание llama-swap/Ollama/LM Studio/bridge; `known_helper_patterns` — backend-хелперы LM Studio/Ollama не heavy (сохранённая семантика); `whitelist_patterns` — прочие заведомо не-модельные процессы; `ignore_executable_names`/`ignore_arg_patterns` — установщик/загрузчики/сборочные утилиты (`git`, `curl`, `hf download`, `uv pip`, `pip install`, `python -m venv`, `bash -c …`, `du` и т.п.) **никогда не считаются heavy/foreign** даже если в их командной строке есть имя движка/модели. Такие крупные (>foreign-порога) процессы, наоборот, попадают в `ignored_heavy_processes` как диагностика, но не в heavy-счётчик.
- `foreign_heavy_min_rss_mib` (default 2048), `foreign_count_mode` (default `pgid`).

Пример override (после установки подставить реальные имя/порт):

```json
{
  "foreign_heavy_min_rss_mib": 2048,
  "services": {
    "litert": {"expected_ports": [9379], "required": false}
  },
  "engines": {
    "strata": {"executable_names": ["strata-metal", "strata"]},
    "litert": {"executable_names": ["litert-lm", "litert_lm"]}
  }
}
```

Правила сопоставления (A-15): zombie/defunct/kernel threads (`ps stat` с `Z`, args, начинающиеся с `(`/`[`, `kernel_task`/`launchd`/PID ≤1) исключаются до классификации. Non-engine helper/transient команды (`ioreg`, `footprint`, `ps`, `pgrep`, `sysctl`, `vm_stat`, `curl`, `du`, …; `python`/`python3`, `sh`/`bash` wrappers) не heavy, если их argv не называет реальный engine. Daemon-процессы (llama-swap/Ollama/LM Studio/bridge) не heavy; heavy-движки проверяются в порядке `strata → litert → fermion → llama_cpp`. `child_of`/llama-swap PGID **сами по себе не heavy** (старое правило «любой child llama-swap — heavy» отменено A-15): llama-swap child считается heavy только если его executable/argv — реальный engine (`llama-server`, `fermion`, …), есть model path/expected port и RSS ≥64 MiB для non-executable. `llama_cpp` матчится по `llama-server`/`llama-cli` executable или `/local-llm-mac/llama.cpp/` arg, либо по `/local-llm-mac/models/` model path (RSS floor); LM Studio/Ollama helper-бинари с именем `llama-server` исключены (`exclude_patterns`, `known_helper_patterns`). Shell/launcher-процессы (`sh`, `bash`, `zsh`, `run.sh`, …) не heavy; heavy — реальный runtime. Python-скрипт движка (например, `python .../engines/strata/server.py` или `serve.server --engine strata`) матчится engine-specific `arg_patterns`, но только при RSS ≥64 MiB; generic `python` + model path без engine-argv не считается. Expected engine listening port (Strata 10101/LiteRT 9379) — самостоятельный сигнал для non-interpreter процесса с RSS ≥64 MiB. При `--wrap` direct-child драйвера с дочерними процессами не классифицируется по arg-ссылке на модели/движки, а реальные engine-дети классифицируются.

**Проверка E1b/E1c после установки:** фактический бинарь/лаунчер/venv-entry, порт и команда запуска фиксируются installer evidence. Если имя/путь не попадает в дефолтные regex — добавить в `executable_names`/`arg_patterns` или передать `--config`. Self-test покрывает detection по имени/пути/порту на синтетике и harmless-процессах, но не заменяет проверку на реальном установленном рантайме (живое окно).

### 12.3 One-heavy и foreign-heavy

- **heavy-юнит** = единица «одна тяжёлая модель/рантайм». Для llama_cpp/fermion/llama-swap children `count_mode=process` (два child llama-swap с разным PID считаются двумя даже в одном PGID — сохранено); для Strata/LiteRT `count_mode=pgid` (launcher + server + worker-процессы в одном PGID считаются одним юнитом). Два экземпляра в **разных** PGID — два юнита. Ограничение: два независимых экземпляра в одном PGID будут посчитаны одним; для строгого счёта можно выставить `count_mode: "process"` в config.
- `heavy_process_count` = число heavy-юнитов **включая foreign**. `heavy_processes[]` — процессы (PID), `heavy_units[]` — юниты с `pids`, `ports`, `rss_mib_sum`, `phys_footprint_mib_sum`. При несовпадении `len(heavy_processes)` и `heavy_process_count` (pgid-группировка) источник истины для one-heavy — `heavy_process_count`/`heavy_units`.
- **Foreign-heavy:** процесс не распознан как движок/daemon/known helper/whitelist/ignored-tool и его `rss_mib >= foreign_heavy_min_rss_mib` → `foreign_heavy_processes[]` (PID/PGID/RSS/footprint/ports/args) и тяжёлый юнит `engine=foreign`. Счётчик foreign включается в one-heavy; при 1 foreign + 1 известном heavy срабатывает `one_heavy_processes`. Отдельный trigger `foreign_heavy` срабатывает при любом foreign-heavy в окне (флаг/STOP), preflight блокирует `foreign_heavy_process_running` (кроме `--allow-loaded`; allow-loaded — только аварийное наблюдение, stop-триггеры при этом всё равно активны).
- **Preflight-блокеры (v1.1.3):** прежние `*_unavailable` (по `required_services`), `models_already_loaded`, `more_than_one_heavy_process`; новые — `foreign_heavy_process_running`, `target_engine_already_running` (если `--engine-profile strata|litert|llama_cpp|llama_swap` и уже есть heavy этого target-engine), `target_port_in_use` (для `strata`/`litert` если ожидаемый порт уже слушается). `--allow-loaded` обходит preflight-блокеры, но не отключает stop-триггеры (все preflight-блокеры немедленные, без persistence по A-14).
- **Stop-триггеры (A-15):** `swap_delta` (**>1536 MiB**, 3 последовательных сэмпла), **`available_ram` (<512 MiB, 3 последовательных; A-13/A-15)**, `memory_pressure` (**level ≥4 critical немедленно; level 2 warning записывается, не стоп**), `memory_pressure_pct_fallback` (<8% при отсутствии sysctl, 3 последовательных), `one_heavy` (llama-swap `/running` >1, немедленно), `one_heavy_processes` (немедленно; только реальные engine-юниты, A-15), `foreign_heavy` (немедленно). `free_ram` удалён; `free_mib`/`free_only_mib` — диагностика. **Defaults A-15: available 512, swap 1536; persistence=3 и pressure critical=4 сохранены; 8% fallback и driver load >600 s не менялись**; `load/readiness >600 s` остаётся driver-enforced.
- **Память по движкам:** `engine_memory[engine]` = `process_count`, `unit_count`, `rss_mib_sum`, `phys_footprint_mib_sum` (сумма доступных footprint; отсутствующие PID — в `phys_footprint_missing_pids`), `pids`, `ports`, `count_mode`. `phys_footprint_mib` для процесса может быть `null`, если `footprint` недоступен; это не ошибка guard, а честное отсутствие данных.

### 12.4 Порты

- `read_listening_ports()` — `lsof -nP -iTCP -sTCP:LISTEN -Fpcn`; результат `{pid: [ports]}`. Ошибка lsof не валит снимок: `ports_error` (в dry-run JSON), порты пустые.
- `port_checks[]`: по каждому сервису `{service, expected_ports, observed_ports, ok, required, owners[{port,pid,engine,command}]}`; `ok=null`, если `expected_ports=[]`; `owners` показывает фактического владельца порта и распознанный движок/daemon. Для Strata/LiteRT ожидаемые порты можно не задавать — тогда `observed_ports` по PID всё равно фиксируются в `engine_ports[engine].observed_ports` и `listening_ports_by_pid`.
- `engine_ports[engine]` = `{expected_ports, observed_ports, expected_observed, any_listening_port, expected_port_hit}`. Для llama_cpp/fermion ожидаемых портов нет (их эфемерные порты — «любой listening-порт PID»); llama-swap `8081` проверяется в `port_checks` как сервис.
- `listening_ports_by_pid` в dry-run JSON — только для heavy/foreign/daemon PID и владельцев ожидаемых портов (не весь `lsof`).

### 12.5 Запуск окон (CLI/API)

**Guard под `--wrap` (рекомендуется; harness/драйвер — target-команда):**

```bash
cd <каталог-репозитория>
python3 scripts/measure_guard.py --dry-run --engine-profile strata   # preflight-снимок; exit 0 на чистом стенде
python3 scripts/measure_guard.py --wrap --interval 2.0 \
  --baseline-swap-mib <pre-window swap used, MiB> \
  --engine-profile strata --label e1b-strata-2026-12-29 \
  --out-dir bench/qwen4-bakeoff/e1b \
  -- python3 scripts/qwen4_bakeoff.py --target e1b --out-root bench/qwen4-bakeoff
```

- `--wrap` preflight: target-engine/foreign/one-heavy/порты + старые проверки; при блокере exit 3 без запуска команды; при уже активном stop — exit 2.
- Драйвер/движок должны оставаться в process group, созданной guard (`start_new_session` у guard; **не** использовать свой `setsid`/`start_new_session`/launchd для движка, иначе guard не сможет его корректно убить). `run.sh start`/`stop_cmd`, запущенные harness как обычные дочерние процессы, наследуют группу.
- После stop guard убивает группу; сервисные движки вне группы (llama-swap :8081/Ollama/LM Studio) guard не трогает — их выгрузка/cleanup выполняются harness/оператором по §5.4, как и раньше. Guard никогда не выгружает модели и не шлёт POST.
- `--watch --samples N|--duration S` — монитор внешнего окна: пишет те же сэмплы/триггеры, но не управляет процессами. Для внешнего окна cleanup-владелец — оператор/harness; exit 2 при триггере.
- **Exit-коды** сохранены: 0/2/3/64/124/130 и код ребёнка; при `guard_error` в wrap — 3 после cleanup группы. `--dry-run` по-прежнему не пишет файлы и отклоняет `--out`/`--out-dir`/`--append` (exit 64).
- **Python API:** `measure_guard.main(argv)` (CLI), `take_snapshot(...)`, `classify_processes(...)`, `build_port_report(...)`, `run_wrap(args)`, `run_monitor(args)`; внешний harness может либо вызывать CLI через subprocess (рекомендуется), либо импортировать эти функции. Для CLI-вызова из harness добавлять `--label`, `--out-dir` и `--engine-profile`; читать JSONL-события `child_started`/`sample`/`stop`/`cleanup`/`end`.

### 12.6 Артефакты: точные поля JSONL/снимка (v1.1.3)

**`start` (watch/wrap):** `type`, `mode`, `guard_version` (`1.1.3`), `amendment` (`A-15`), `amendments` (`["A-13","A-14","A-15"]`), `stop_rule_basis` (`available_mib`), `stop_persistence` (default 3), `max_pressure_level` (default 4), `timestamp`, `label`, `engine_profile`, `config{source,path,file_sha256,effective_sha256,config_version,foreign_heavy_min_rss_mib}`, `baseline_swap_mib`, `baseline_source`, `out`; watch — `argv`; wrap — `child_pid:null`, `child_cmd`.

**`child_started` (wrap):** `type`, `timestamp`, `child_pid`, `child_pgid`, `child_cmd`.

**`sample`:** старые поля без изменений: `type`, `timestamp`, `monotonic_s`, `swap_used_mib`, `swap_delta_mib`, `free_mib`, `free_only_mib`, `available_mib`, `wired_mib`, `compressed_mib`, `pressure_level`, `pressure_name`, `memfree_pct`, `loadavg`, `llama_swap_running`, `ollama_loaded[{name,size_mib,size_vram_mib,context_length}]`, `lmstudio_loaded`, `heavy_process_count`, `stop_rule_basis` (`available_mib`; A-13), `stop_persistence`, `stop_state{...}`, `triggers`; E1-H добавляет: `heavy_processes[...]`, `heavy_units[...]`, `foreign_heavy_processes[...]`, `ignored_heavy_processes[...]`, `foreign_heavy_min_rss_mib`, `engine_memory{...}`, `engine_ports{...}`, `port_checks[...]`, `window{...}`. `heavy_process_count` = число heavy-юнитов включая foreign. A-13: stop по RAM = `triggers[].rule=="available_ram"`, `observed_mib` — available. **A-14 `stop_state`:** `samples`, `stop_persistence`, `max_pressure_level_threshold`, `min_available_mib` (минимум за окно), `max_swap_delta_mib`, `max_pressure_level`, `available_dip_samples`, `swap_delta_breach_samples`, `fallback_breach_samples`, `pressure_warning_samples`, `pressure_critical_samples`, `streaks{available_ram,swap_delta,memory_pressure_pct_fallback}`, `pending_rules[]`, `note`. Persisted-триггеры содержат `consecutive_samples`/`required_samples`; pressure critical триггер `memory_pressure` — немедленный (`basis:"immediate"`).

**`stop`:** `type`, `timestamp`, `triggers[]` (или `reason:"max_seconds"`, `max_seconds`).

**`cleanup`:** `type`, `timestamp`, `reason` (`stop_rule|max_seconds|interrupted|child_exit|guard_error`), `pgid`, `child_rc`, `cleanup{pgid,grace_s,term_sent,kill_sent,orphans_cleaned,members_before[{pid,ppid,pgid,rss_mib,args}],members_after[],child_rc,cleaned}`. `cleaned=true` означает, что direct child завершён и `members_after=[]` (группа пуста).

**`end`:** `type`, `timestamp`, `samples`, `stopped`, `reason` (wrap при stop), `child_rc`, `label`, `engine_profile`, `peak{samples,max_swap_delta_mib,min_available_mib,min_free_mib,stop_rule_basis,max_pressure_level,max_heavy_process_count,max_foreign_heavy_count,max_rss_mib_by_engine,max_phys_footprint_mib_by_engine,max_heavy_unit,note}`, `stop_state{...}` (A-14; те же поля, что в sample), `out`; watch не содержит `child_*`/`cleanup`. `peak` считается по guard-сэмплам (суб-интервальные пики могут быть пропущены); `min_free_mib` — диагностика, stop-basis — `min_available_mib`; `pressure_warning_samples` в `stop_state` — счётчик warning-сэмплов, не основание для stop.

**`error` (wrap):** `type`, `timestamp`, `error`, `samples` — при внутренней ошибке guard; после него всё равно пишется `cleanup` и группа убивается.

**Dry-run JSON (снимок, `schema=measure-guard-snapshot/v1`):** помимо старых полей (`host`, `memory`, `loadavg`, `metal`, `engines` с llama-swap/Ollama/LM Studio/bridge, `baseline`, `thresholds`, `allow_loaded`, `would_check`, `driver_enforced`, `start_blockers`, `would_stop_now`, `mutations`, `result`) содержит: `engines.heavy_processes[]` (обогащённые поля процесса, включая `stat`), `heavy_process_count`, `heavy_units[]`, `heavy_launcher_wrappers[]`, `foreign_heavy_processes[]`, `ignored_heavy_processes[]`, `engine_memory`, `engine_ports`, `port_checks`, `listening_ports_by_pid{pid:[ports]}`, `ports_error`, `daemon_processes[]` (с `daemon`, `ports`, `engine`, `match_reason`); top-level `window{label,engine_profile,target_engine}`, `required_services{...}`, `foreign_heavy_min_rss_mib`, `amendment:"A-15"`, `amendments:["A-13","A-14","A-15"]`, `stop_rule_basis:"available_mib"`, `stop_persistence`, `pending_persistence[]`, `stop_state{...}`, `e1h{schema:"e1h-guard/v1",config{...},attribution{source,per_process_metal,rss_note},limitations[]}`. `thresholds` содержит `min_available_mib` (default 512, A-15), deprecated alias `min_free_mib` (то же значение), `max_swap_delta_mib` (default 1536, A-15), `stop_rule_basis:"available_mib"`, `stop_persistence` (default 3), `max_pressure_level` (default 4). `would_stop_now[]` — только немедленные или уже набравшие persistence триггеры; одиночные нарушения видны в `pending_persistence[]` (с `consecutive_samples`/`required_samples`). Прежние поля не удалялись; `schema` намеренно оставлен `measure-guard-snapshot/v1` (аддитивное расширение), версия guard — `1.1.3`.

### 12.7 Cleanup/PGID (новое поведение `--wrap`)

1. Guard запускает target-команду с `start_new_session=True`; `child_pid = child_pgid`.
2. На stop-rule/`--max-seconds`/`KeyboardInterrupt`/исключении guard вызывает `_terminate_group`: SIGTERM всей группе → ожидание до `--grace` (default 10 с), проверяя `ps`-состав группы, не только direct child → SIGKILL при остатке → ожидание до 5 с; записывает `term_sent`, `kill_sent`, `members_before/after`, `cleaned`, `orphans_cleaned`.
3. После **нормального** выхода target-команды guard также вызывает `_terminate_group` для её PGID: если в группе остались engine/worker-процессы (например, harness завершился, не остановив движок), они получают SIGTERM/SIGKILL и `cleanup.reason="child_exit"`, `orphans_cleaned=true`. Это закрывает E1b/E1c-риск «harness упал/завершился, движок остался резидентно».
4. Guard не сигналит чужие группы: только `child.pid` (PGID, созданный им самим). Сервисные движки вне группы (llama-swap/Ollama/LM Studio) не убиваются; их выгрузка — §5.4. Движок, который сам сделал `setsid`/daemonize/launchd, в группу не входит — guard его не убьёт; harness обязан остановить его своим `stop_cmd`/API и доказать cleanup (`/running`, `/api/ps`, `lms ps`, PID/PGID, RAM/swap). Это ограничение задокументировано и намеренно (не убиваем чужое).
5. После cleanup guard снимает финальный read-only сэмпл (не входит в `samples`/`peak`), затем `end` с `cleanup` и `peak`. Внешний post-window cleanup proof по §5.4 всё ещё обязателен (RAM/swap/pressure/сервисы/конфиг-хэши); guard фиксирует только свою группу и системные сэмплы.

### 12.8 Self-test

Команда (без реальных тяжёлых моделей/движков, без изменения сервисов/профиля/launchd):

```bash
python3 scripts/tests/measure_guard_e1h_test.py \
  --evidence bench/e1h-self-test-2026-12-29.json
```

Покрытие (40 тестов, [Ф] 40/40 passed, 0 failed/errors/skipped; см. артефакт): detection llama-swap child/Fermion (no regression); LM Studio/Ollama helpers не heavy; Strata по executable pattern/пути/модели; LiteRT по имени/модулю/пути; dedupe launcher+worker по PGID; два llama-swap child в одном PGID остаются двумя; foreign-heavy + whitelist/ignore; installer-утилиты (`hf download`, `git clone`, `uv pip`, `bash -c`, `du`, venv, custom `--url` downloader) не heavy; merge кастомного config; CLI override порта/порога; невалидный regex не роняет guard; one-heavy между движками и known+foreign; foreign-alone blocks/trigger; target-engine/target-port preflight; stop-пороги и границы (swap/available/pressure/fallback); **A-13: idle-like free 300+spec100+inactive8000 → available 8400 не стопает; available 400 → `available_ram` STOP; free_mib 10 не стопает**; **A-14: transient available dip 694→1369 не стоп (A-15: выше нового порога 512); 3 consecutive <512 → STOP; pressure warning 2 (single/5 persistent) не стоп; pressure critical 4 → немедленный STOP; swap 1600 один сэмпл → не стоп, 3 consecutive → STOP; persistence counter reset; `--stop-persistence` default 3/min 1; `--max-pressure-level` default 4; watch transient dip и 3-sample swap stop**; **A-15: zombie `(ioreg)` в llama-swap PGID → heavy_count=1; transient ioreg child llama-swap → 0; small non-engine model path и generic python model path → 0; real llama-server даже с RSS 5 MiB → counted; два реальных engine → one-heavy; defaults available 512 / swap 1536**; deprecated `--min-free-mib` и новый `--min-available-mib`; поля compact-сэмпла; порты expected/any-PID; sampling/peak без сервисов (preflight замокан); stop-rule wrap убивает PGID и внука; normal-exit wrap добивает осиротевшую группу; no-op cleanup; out-dir/dry-run запрет записи; реальный harmless symlink-процесс `strata-metal`; реальный loopback-listener и `lsof` PID→порт. Артефакт: bench/e1h-self-test-2026-12-29.json; dry-run A-15: bench/e1h-guard-dryrun-a15-2026-12-29.json.

### 12.9 Ограничения и что НЕ измеряется / не меняется

- **Per-process Metal/GPU memory недоступна** на macOS через публичный read-only API. Guard фиксирует только `metal` device budget (`recommendedMaxWorkingSetSize`), а потребление оценивает по RSS/`phys_footprint` процессов + системным swap/free/pressure. `powermetrics` требует прав и не используется. Нельзя утверждать, что RSS = GPU-память; Metal-арена/GPU-аллокации движка могут отличаться от RSS/footprint; для E1b/E1c это известный пробел evidence, а не измеренная величина.
- **RSS на unified memory** включает разделяемые страницы и mmap-веса; `phys_footprint` — другой метод. PLE/SSD-кэш Strata-Metal (10,7 GiB PLE, 12–16 GiB SSD cache для 512K/1M) и LiteRT n-грамм-таблица, читаемая с диска, **не атрибутируются** полностью ни RSS, ни footprint; размер SSD-кэша guard не измеряет. Для E1b/E1c писать RSS+footprint отдельно и не смешивать с вендорскими GPU-числами; `file_backed_or_mmap` — отдельной пометкой (vmmap/engine-reported), если доступно.
- **Новые движки не опрашиваются по HTTP**: guard не делает новых HTTP-вызовов к Strata/LiteRT (нет подтверждённого стандартного read-only loaded endpoint). Их состояние — процесс/порт/имя/путь; readiness/loaded проверяет harness/драйвер. Если движок отдаёт `/v1/models`/`/health`, это можно снять вне guard (GET, loopback) и приложить.
- **Foreign-порог — политика детекции**, не admission/stop-порог. Default 2048 MiB RSS может пропустить foreign-модель меньше порога или пометить крупное немодельное приложение; для тихого окна запускать на пустом хосте, расширять `whitelist_patterns`/`ignore_*`/`--foreign-heavy-min-rss-mib` осознанно и записывать. Крупные ignored-tool процессы видны в `ignored_heavy_processes`, но не считаются heavy.
- **Паттерны могут не покрыть фактический бинарь/лаунчер** (например, Python-entry LiteRT или переименованный Strata-билд): после установки подтвердить installer evidence и при отличии добавить в config; неизвестный тяжёлый процесс выше порога поймается как foreign. **A-15:** `child_of`/PGID llama-swap больше не достаточный признак heavy; нужен реальный engine executable/argv, expected port или model path в argv (RSS ≥64 MiB для non-executable), иначе zombie/tiny helper может дать ложный one-heavy.
- **PGID-дедуп Strata/LiteRT:** два независимых экземпляра в одном PGID считаются одним юнитом; при необходимости `count_mode:"process"`. Launcher/worker в одном PGID — один юнит.
- **Wrapper/daemon:** движок, ушедший в отдельную сессию/launchd, guard не убьёт и не удержит; harness должен сам остановить его и доказать cleanup. Guard может гарантировать cleanup только своей дочерней process group.
- **Пики:** `peak` — по сэмплам с `interval_s` (2 с); суб-интервальные пики памяти/swap могут быть пропущены. `load/readiness >600 s` — таймер драйвера; guard его не измеряет.
- **Admission/metal_margin не изменяются E1-H.** `metal_margin` (стартовый default 1 GiB), формула admission, fail-closed для новых конфигураций и известные calibration exceptions остаются как в Плане/архитектуре. E1-H даёт только evidence/рекомендацию; изменение margin/исключения требует отдельного явного решения/записи (по решению пользователя AP-09 больше не пользовательский gate; максимально достижимый контекст — задача E1). Stop-пороги T-08 с учётом **A-13/A-14/A-15**: RAM stop-basis — `available_mib <512 MiB` 3 последовательных сэмпла (free — диагностика); swap >1536 MiB 3 последовательных; pressure critical=4 немедленно, warning=2 записывается; driver load >600 s; fallback 8%; никаких тихих изменений admission-чисел нет.
- **Что E1b/E1c ещё нужно от установщика:** подтвердить (1) точные имена бинарей/лаунчеров/venv-entry Strata-Metal и LiteRT-LM и пути (`engines/strata*`, `engines/litert*`; на 2026-12-29 в каталоге установки видны Strata `bin/strata` и LiteRT `venv/bin/litert-lm`), (2) фактические listening-порты (Strata default 10101 подтверждён preset; LiteRT default 9379 по installed `litert-lm 0.21.0`; если launch использует другой — `--expected-port`/config), (3) команды start/stop/cleanup и readiness URL, (4) поведение процесса (остаётся ли в PGID, не daemonize ли, кто владелец PID/PGID; Strata `run.sh start` использует `nohup … & disown`, но не создаёт новую сессию — при запуске из harness внутри guard-группы сервер остаётся в ней), (5) версию/лицензию и пути SSD/PLE-кэша для дискового учёта. До подтверждения guard использует дефолтные regex/порты и помечает unknown как foreign; живые окна E1b/E1c — только после pass E1-H и отдельного «да».

**Итог E1-H + A-13 + A-14 + A-15:** [Ф] guard v1.1.3 и протокол v1.1.3 покрывают Strata-Metal/LiteRT-LM для E1b/E1c на уровне процессов/портов/PID-PGID/RSS-footprint/one-heavy/stop/cleanup; RAM stop — `available_mib <512` 3 последовательных сэмпла (A-13/A-15); pressure critical=4 немедленно, warning=2 записывается; swap stop — >1536 3 последовательных; heavy detection excludes zombie/kernel/tiny helpers and child_of/PGID-only (A-15); self-test 40/40; dry-run 2026-12-29 — exit 0; живые окна и реальные измерения не выполнялись; per-process Metal и SSD/PLE-кэш остаются вне гарантий guard и должны трактоваться как ограничения evidence.
