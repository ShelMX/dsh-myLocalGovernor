# Qwen4 bake-off: журнал исполнения (runbook, 2026-12-29)

**Роль:** lead-оператор; запись фактических команд, окружения, отклонений от pre-registered протокола и остановок. **Не результаты** — результаты в `bench/qwen4-bakeoff/<config>/<run>/results.json`; итог — `docs/qwen4-bakeoff-report.md` (позже).
**Протокол:** [qwen4-bakeoff-plan-2026-12-28.md](qwen4-bakeoff-plan-2026-12-28.md); **набор:** [qwen4-test-suite-2026-12-29.md](qwen4-test-suite-2026-12-29.md).

## Разрешения и рамка
- Пользователь 2026-12-29: план v1.0.2 с правками утверждён → v1.1; AP-01/AP-02/AP-03 granted («скачивай и устанавливай»; окна E1 — по grant); AP-07 granted (`/Volumes/120`, 37 GiB); AP-09 снят как gate; AP-08 (финальный keep/remove) и AP-10 (reflex) открыты; удаление — только отдельным «да» (AP-04).
- Одна тяжёлая модель за раз; всё под `measure_guard.py --wrap`; harness ходит в целевой движок напрямую.

## Окружение (срез 2026-12-29)
- MacBook M4 Pro 24 GiB unified, Metal working set 17.76 GiB; macOS 26.5.2; диск `/` 127 GiB → (после загрузок E1b/E1c) см. install-evidence; `/Volumes/120` 37 GiB.
- llama-swap v286 :8081; bridge :8080 (DSH transport); Ollama :11434 loopback; LM Studio :1234; heavy на старте окон — 0.
- В фоне: DSH Desktop (этот чат), LM Studio app, Docker, Chrome; загрузка E1b/E1c installer'ом (~10 MiB/s, network-bound).
- **Отклонение D-1 (транспорт E1a):** harness ходит на llama-swap напрямую `http://127.0.0.1:8081/v1`, а не через bridge :8080. Причина: bridge — транспорт DSH (T-04a: WebP→PNG, upstream TIMEOUT=1800 с), он не относится к скорости модели и его 30-мин таймаут мог бы обрезать 262K prefill. Spring-семантика та же (llama-swap, model `qwen4-35b-a3b`). Записано в targets.json/отчёте.
- **Отклонение D-2 (уборка после guard STOP):** guard read-only и не выгружает модель; после каждого STOP lead выгружает свою модель `POST :8081/api/models/unload` (только при `/running` == наша модель) до следующей попытки. Это фиксируется в runbook.

## Поправки протокола (до результатов; из-за реального поведения машины)
Все поправки применены в guard и harness (одинаково), с self-test; полные тексты — в `docs/measurement-protocol.md` (A-13/A-14/A-15) и qwen4-протоколе.
- **A-13 (2026-12-29):** `free_mib` (Pages free+speculative) — диагностика; stop по `available_mib = free+speculative+inactive`. Причина: idle free 297–398 MiB < 1024 при available 8.7–8.9 GiB, pressure 1 — правило срабатывало до старта модели.
- **A-14:** `available`/`swap_delta`/fallback стопы — только после 3 подряд нарушений (2 с сэмпл); pressure стоп — только ≥4 (critical), level 2 (warning) пишется, но не стопит. Причина: нормальная загрузка E1a кратковременно даёт available 694→1369 MiB, pressure 2→1.
- **A-15:** пороги: `available < 512 MiB` (3 подряд), `swap_delta > 1536 MiB` (3 подряд); pressure ≥4; one-heavy/foreign — немедленно. Heavy-фильтр: зомби/`(ioreg)`/хелперы не считаются heavy. Причина: загрузка E1a oscillates 737→2778→888→971→758 MiB, swap +1161 MiB; ложный heavy `(ioreg)` 2.8 MiB в PGID llama-swap.
- **A-16:** пороги `available < 384 MiB` (3 подряд), `swap_delta > 3072 MiB` (3 подряд); pressure ≥4; + багфиксы harness v1.0.1 (unload считал собственную модель foreign; footprint парсил `B` как None → 0.0). Причина: run #5 стопнул harness на swap 1536.4 при здоровых сэмплах (available min 581, pressure ≤2, 5 задач сделано); baseline swap дрейфует (7945→6411 после unload).
- **A-17:** pressure ≥4 стопит только после 3 подряд сэмплов (как все memory-правила); level 2 — warning. Причина: run #6 — одиночный сэмпл p4 (available 615.6, swap +500.7) → следующий p1 (available 991.5, swap +896.1), модель загрузилась.
- **A-18 (2026-12-29, stability finding, не порог):** E1a в текущей конфигурации (llama-swap qwen4 с `--spec-type draft-mtp --spec-draft-n-max 2`) в run #7 получил **Metal OOM** (`IOGPUMetalError: Insufficient Memory`, `kIOGPUCommandBufferCallbackErrorOutOfMemory`, system log 14:47:12, llama-server[94790]) после 2 quality-задач: все последующие запросы — HTTP 500 Compute error; cold-циклы прошли (6.06/3.12 tok/s decode, fill 0.815 — калибровка не удалась из-за 500). Контрольный зонд того же сервера с теми же весами/262K/q8 KV, но **без MTP draft**: 4 задачи, 0 ошибок, decode ~47 tok/s, min available 811 MiB, pressure ≤2. **Решение lead (в рамках goal, до результатов challenger'ов):** baseline для bake-off — `e1a_nomtp` (тот же Qwen4/движок/контекст/KV, MTP draft выключен; прямой llama-server :18080, скрипты `scripts/e1a_nomtp_serve.sh`, `scripts/e1a_nomtp_window.sh`, цель в targets.json). E1a-as-is остаётся в evidence как failed (run #7). Финальная рекомендация по MTP — в отчёте; прод-конфиг llama-swap не менялся.
- **Важно:** пороги — защитные, не «цель». Ни одна поправка не меняет quality/speed/context-метрики и матрицу; все поправки датированы, с evidence, self-test guard 40/40, harness 25/25 (на момент записи).

## Фактические запуски E1a (текущая конфигурация; baseline)
Команда (каждый запуск; `BASE` = `sysctl vm.swapusage` used на старте):
```
python3 -u scripts/measure_guard.py --wrap --interval 2.0 --engine-profile llama_swap \
  --label e1a --out-dir bench/qwen4-bakeoff --baseline-swap-mib "$BASE" -- \
  python3 -u scripts/qwen4_bakeoff.py --target e1a --base-url http://127.0.0.1:8081/v1 \
  --out-root bench/qwen4-bakeoff
```
| # | лог | guard-лог | итог | причина |
|---|---|---|---|---|
| 1 | `logs/qwen4-e1a-2026-12-29.log` | — (STOP до `--wrap`) | STOP, exit 2 | A-13: free_ram 397.6 < 1024 (idle) |
| 2 | `logs/qwen4-e1a-2026-12-29b.log` | `bench/qwen4-bakeoff/guard-e1a-20261229T111621Z-65484.jsonl` | STOP, exit 2 | A-14: pressure ≥2 на загрузке (available 1636, swap +551) |
| 3 | `logs/qwen4-e1a-2026-12-29c.log` | `guard-e1a-20261229T112324Z-72249.jsonl` | STOP, exit 2 | A-14: available <1024 3 сэмпла (737→2778→888→971→758) + ложный heavy `(ioreg)` |
| 4 | `logs/qwen4-e1a-2026-12-29d.log` | `guard-e1a-20261229T113126Z-79178.jsonl` | STOP guard, exit 2 (~100 с, 1 задача) | A-15: swap_delta 1549/1597 > 1536 (3 сэмпла); available min 591.6; pressure 2 |
| 5 | `logs/qwen4-e1a-2026-12-29e.log` | guard-e1a-* (14:33–14:39) | aborted_by_stop (harness), exit 2, 5 задач (~6 мин) | A-16: harness swap_delta 1536.4 > 1536 (3 сэмпла); available min 581.3; pressure max 2; guard здоров; cleanup-баг (own model foreign) + footprint 0.0 |
| 6 | `logs/qwen4-e1a-2026-12-29f.log` | `guard-e1a-20261229T114217Z-92281.jsonl` | STOP guard, exit 2, 0 задач | A-17: одиночный pressure=4 (available 615.6, swap +500.7); следующий сэмпл p1, available 991.5, swap +896.1 |
| 7 | `logs/qwen4-e1a-2026-12-29g.log` | guard-e1a-* (14:44–14:51) | completed, exit 0, но quality невалидно: 2/32 ответов; warm/probes — Compute error; cold 2/2 прошли | **Metal OOM (E1a с MTP draft)** после 2 задач; затем 500 на всех запросах; cleanup OK |
| 8 | `logs/qwen4-e1a-nomtp-2026-12-29.log` | guard-e1a-nomtp-20261229T120158Z-12291.jsonl | STOP guard (swap_delta 3139 > 3072), exit 2, 13 задач | A-19: swap рос до +3,1 GiB при здоровых сэмплах (available 793–1016, pressure 2, 46 tok/s); порог поднят до 8192 |
| 9 | `logs/qwen4-e1a-nomtp-2026-12-29b.log` | guard-e1a-nomtp-* (15:09–15:29) | STOP guard (memory_pressure 4 × 3 сэмпла), exit 2, 19.5 мин | Quality 32/32 + warm perf 4K/32K/262K записаны; 262K warm: TTFT 630.3 s, decode 32.1/31.7/31.1 tok/s, prompt 245086, fill 0.939; затем critical pressure (available 356→380 при swap +7,9→10,8 GiB; phys_footprint llama-server 5,6→11,8 GiB) и стоп на первом длинном probe. **E1a не проходит полный 262K-прогон под guard.** |

**Примечание к #4/#5:** swap baseline после попыток вырос (6701→7945 MiB), macOS агрессивно свопит фоновые приложения; на #5 swap_delta ~+1.4–1.6 GiB, available min ~574 MiB, pressure 1–2 — проходит. Дальше — по факту; если сработает стоп, запись продолжится по A-16 (если понадобится) с evidence.

## E1a' (MTP off): что получено и чем дополнено
- Run `bench/qwen4-bakeoff/e1a_nomtp/20261229T150933-1fa2/` (остановлен guard на probes; status running, но quality + warm perf записаны): quality 20/22 deterministic + 10 rubric-ответов (ждут судью); калибровка en 1.17 / ru 2.0375; warm 4K: TTFT 7.0 s, decode 44.1/45.8/45.3 tok/s, prompt 2930, fill 0.954; 32K: TTFT 70.3 s, decode 42.4/43.6/43.4, prompt 29835, fill 0.940; 262K: TTFT 630.3 s, decode 32.1/31.7/31.1, prompt 245086, fill 0.939. 2-й и 3-й реп — попадание в prompt cache (TTFT 0.1–0.3 s) → для prefill использовать 1-й реп; см. отчёт.
- **Холодный старт E1a' (отдельное окно, `bench/qwen4-bakeoff/e1a_nomtp-cold-probe-2026-12-29.json`)**: 2 цикла, свежий llama-server :18080; cold_first_token 78.366 / 71.732 s (медиана **78.366 s**; load_ready 8.3/2.1 s — OS page cache тёплый), prompt 29835, fill 0.940, decode ~73 tok/s (completion/(total−ttft)). Guard: 0 стопов (max swap +803 MiB, min available 790.6 MiB). `scripts/e1a_cold_probe.py`.
- **Итог E1a:** полный прогон 3 конфигурации не завершён: as-is — Metal OOM; MTP-off — critical pressure на 262K probes. В матрице E1a оценивается по фактически полученным компонентам; 262K probes — не verified; cold — из отдельного окна. Решение/рекомендация — в отчёте, AP-08 за пользователем.

## E1b (Strata) — окно
- Preflight: install-evidence (SHA MATCH), prep rc=0 (66.5 s): `models/qwen4-gsq` 53.33 GiB; диск после prep 44.32 GiB; E1-H guard 46/46; `targets.json` e1b (lifecycle process; start `scripts/e1b_strata_serve.sh --serve` с E1_WINDOW_ACK=1, stop `--stop`); окно под `measure_guard --engine-profile strata --label e1b`; драйвер `scripts/e1b_window.sh`.
- Лог: `logs/qwen4-e1b-2026-12-29b.log` (первая попытка `logs/qwen4-e1b-2026-12-29.log` — guard v1.1.6 ложно посчитал wrapper+native за 2 heavy; исправлено A-20 / guard v1.1.7). Команда: `python3 scripts/measure_guard.py --wrap --interval 2.0 --engine-profile strata --label e1b --out-dir bench/qwen4-bakeoff --baseline-swap-mib <base> -- scripts/e1b_window.sh`; run `bench/qwen4-bakeoff/e1b/20261229T154555-ce27`.
- Ход: quality 32/32 (21/22 deterministic), warm 4K: TTFT 5.4 s, decode 70.3/70.6/72.7; 32K: TTFT 54.3 s, decode 60.7/69.7/65.8; 262K: TTFT 509.2 s, decode 60.0/63.0/61.8; prompt 245086, fill 0.939. Guard: available 726–2199 MiB, swap delta max ~3.5 GiB (>>8 GiB не доходило), pressure ≤2, heavy 1. Strata spill на SSD ~2–4 GiB.
- Пробы 262K: ~9 мин каждая (251 245 токенов, ~430–485 tok/s prefill, 16K reused); 4 пробы.
- **Итог E1b (run completed, exit 0, 16:41):** quality 21/22 deterministic + 10 rubric (ждут судью); warm 4K/32K/262K (см. выше); cold 2/2: cold_first_token median **35.9 s** (load 9.37/9.39 s), decode 65.8 tok/s; cleanup passed; reliability **80** (mandatory_no_errors false из-за 8 проваленных проб); peak (guard, native strata): RSS 13551.8 MiB, footprint **17288.0 MiB (16.88 GiB)**; swap delta max 3517.5 MiB, min available 726.7 MiB, pressure max 2; spill SSD ~3.8 GiB.
- **Проблема проб (A-21):** `max_tokens=32` обрезал ответы reasoning-модели посреди needle ('АРГОН-731', 'СИ', 'QUART'); 2/4 pass — артефакт. Исправление: probe_max_tokens=256; повтор E1b только фазы probes (`--phases probes`). Результат проб в run `20261229T154555-ce27` не считать финальным.
- **Проблема атрибуции памяти (A-21):** process_patterns e1b не матчил реальный argv `macos-arm64-metal4/bin/strata --serve` → harness peak 218 MiB (wrapper only). Исправлено в targets.json; для отчёта пик — из guard-лога (native), пометка.

## A-21 и E1b probes rerun
- A-21 (2026-12-29): `long_context.probe_max_tokens=256` (было 32; reasoning-модель обрезала needle); `--phases` (quality,calib,perf_warm,probes,perf_cold); targets e1b process_patterns исправлены (native `macos-arm64-metal4/bin/strata --serve`).
- Повтор E1b только пробы: `scripts/e1b_window.sh --phases probes` под guard `--engine-profile strata --label e1b-probes`; лог `logs/qwen4-e1b-probes-2026-12-29.log`; run `bench/qwen4-bakeoff/e1b/20261229T164537-00cd`; ожидается ~40 мин (4×262K). Статус — `completed_partial` (calib+probes), quality/warm/cold берутся из основного run `20261229T154555-ce27`.

## E1c (LiteRT) — предпроверка и окно
- Load test 2026-12-29 16:43–16:44 (временный `e1c_loadtest2.sh` под guard `--engine-profile litert`, лог `logs/e1c-loadtest2-2026-12-29.log`): HTTP /v1/models отвечает сразу (engine lazy); первый chat-запрос загрузил модель и вернул 200 за **54.8 s**; `/v1/models` id `qwen4-35b-a3b-q3`; guard видел heavy 1 (litert, RSS до ~13.0 GB), max swap delta ~919 MiB, pressure ≤2. Вывод: LiteRT-LM 0.21.0 принимает Qwen4 Q3 (ночной build не потребовался). Ответ на "Reply with one word: OK." имел `content: null` (reasoning/токены ушли в reasoning; для quality это учтёт судья).
- **Важно для холодного старта E1c:** `/v1/models` доступен до загрузки модели (lazy), поэтому ready_url=/v1/models не означает «модель загружена»; в process-lifecycle harness'а cold_first_token = load_s(до HTTP)+TTFT(включая загрузку) — фактически полный холодный путь; `load_s` будет мал. Отметить в отчёте. Warm-прогон: первый quality-запрос включает загрузку (~55 s), затем модель резидентна.
- Окно E1c: `scripts/e1c_window.sh` под guard `--engine-profile litert --label e1c --out-dir bench/qwen4-bakeoff --baseline-swap-mib <base>`; лог `logs/qwen4-e1c-2026-12-29.log`. targets e1c start_cmd неблокирующий (bash nohup), ready_contains `qwen4-35b-a3b-q3`.

## Артефакты (ожидаемые)
`bench/qwen4-bakeoff/e1a/<run-id>/{results.json, results.md, resources.jsonl, responses/, rubric-answers.jsonl}`, `blind-map.json`, `judge-pack-<ts>.json`, `verdicts-applied.json`, `summary-<ts>.json`; guard-логи `bench/qwen4-bakeoff/guard-e1a-*.jsonl`. **Актуальный run — по `ls -td bench/qwen4-bakeoff/e1a/*/ | head -1`.**
