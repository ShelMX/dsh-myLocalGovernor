# CONFIG — dsh-myLocalGovernor

**Статус:** целевые параметры плана v1.1 (утверждён 2026-12-29) и протокола Qwen4 bake-off v1.2; M0, не реализовано.
**Назначение:** собрать в одном месте параметры, значения которых уже зафиксированы планом; подробности и открытые решения — в [главе 02](local-llm/02-architecture.md) и [журнале решений](decision-log.md).
**Обновлён:** 2026-12-29.

> Конфигурационного файла в репозитории пока нет, служба не запускается. Ниже — цель, а не работающие настройки. Значения, которых план ещё не зафиксировал, помечены «не определено планом».

## Порты и адреса

Все адреса — только `127.0.0.1`; наружу ничего не публикуется.

| Параметр | Значение по умолчанию (план) | Смысл |
|---|---|---|
| HTTP governor, dev | `127.0.0.1:8790` | фаза 0: кандидат работает при живом старом bridge `:8080` |
| HTTP governor, prod | `127.0.0.1:8080` | после cutover (M7); заменяет старый bridge |
| `llama-swap` | `127.0.0.1:8081` | существующий движок llama.cpp + Fermion-runner |
| Ollama | `127.0.0.1:11434` | лёгкие chat, decision, embeddings; loopback обязателен |
| LM Studio | `127.0.0.1:1234` | лёгкие/MLX/embedding; explicit load, без JIT |
| Unix-сокет | `~/.dsh/local-llm/daemon.sock` | legacy-операции, аренды, status/admin |

## Состояние и доступ

| Параметр | Значение по умолчанию (план) | Смысл |
|---|---|---|
| `state_dir` | `~/.dsh/local-llm/` | состояние, ledger, журналы; права `0700` |
| Права сокета и admin-токена | `0600` | только владелец |
| `LOCAL_HUB_CHAT_TOKEN` | значение из DSH credential store | chat-токен провайдера `local-hub`; в home patch, renderer и репозиторий не пишется |
| Лимит JSON-тела | 2 MiB | запросы больше лимита отклоняются |
| Лимиты изображений | не определено планом | открытое решение A/B (ADR A-12): raw-семантика против фактического пересечения; до решения — effective пересечение и типизированная ошибка, без тихого downscale |
| `expose_to_dsh` | по модели | в каталог DSH попадает только локальный chat с этим флагом |
| `role map` | одна карта у governor | клиент передаёт роль, governor выбирает модель/движок/placement |

## Допуск по памяти

| Параметр | Значение по умолчанию (план) | Смысл |
|---|---|---|
| Формула | `usable = min(RAM − non_llm_base − ram_margin, Metal − metal_margin)` | доступная память для governor |
| `ram_margin` | 2 GiB | стартовый запас RAM до калибровки |
| `metal_margin` | 0,5 GiB | калибровка E1-H 2026-12-29 (было 1 GiB): `usable_metal` 17,26 GiB; E1b 16,88 и Flint 16,90 входят, Muse 17,3 — calibration exception; откат к 1,0 при OOM/guard-стопе/footprint >17,26 |
| Metal-бюджет | 17,76 GiB (18186,2 MiB) | измеренное значение на целевом срезе 24 ГБ; не настройка |
| Одна тяжёлая модель | всегда | вторая тяжёлая модель/процесс — немедленный STOP |
| Проверка прогноза | +10 % после загрузки | превышение RSS/Metal → стоп загрузок и reconcile |
| Неизмеренные конфигурации | fail-closed | известные рабочие — только по записанному calibration exception |

## Таймауты, стриминг, TTL

| Параметр | Значение по умолчанию (план) | Смысл |
|---|---|---|
| `provider_idle_timeout_ms` | 2 700 000 | в provider-row DSH превращается в `streamIdleTimeoutMs` |
| `provider_total_timeout_ms` | 3 600 000 | превращается в `timeoutMs`; ограничивает заголовки, не весь стрим |
| `retryPolicy.mode` / `maxRetries` | `normal` / 0 | без автоматического повтора запроса |
| SSE-heartbeat | каждые 30–60 с до первого чанка | обходит паузу тела ~300 с в транспорте DSH (T-04a) |
| `engine_ttl` (llama-swap) | 900 с | TTL движка до M7; клиентский TTL governor не наследует |
| TTL аренд | не определено планом | задаёт governor; `warm` истекает по idle-времени, `job` — по renew/expiry |
| Допуск очереди | `BUSY`, `QUEUE_TIMEOUT`, `ENGINE_*`, `LEASE_*` | типизированные ошибки; `Retry-After` только для retryable |

## Политики v1.1

| Параметр | Значение по умолчанию (план) | Смысл |
|---|---|---|
| Резерв sidecar (A-04a) | на каждого потребителя; default — оппортунистически | резерв измеренного минимума decision/embedding/память можно включить конкретному потребителю; при нехватке выбор BUSY / меньше ctx / гибрид — за пользователем |
| Модель субагента (A-11) | та же, что у parent | override субагента разрешён как исключение (например, cloud parent + local subagents) |
| Внешний `:8081` | может вытеснять модель governor | изоляция порта — только по выбору пользователя; граница видима |
| Архив проигравших Qwen | `/Volumes/120`, если влезает (37 GiB свободно) | удаление — только отдельным «да» (AP-04) |

## Bake-off и stop-правила (протокол v1.2, поправки A-13…A-21)

Прогоны Qwen4 bake-off выполнены 2026-12-29; результаты и рекомендация E1b — в [`qwen4-bakeoff-report.md`](qwen4-bakeoff-report.md), решение AP-08 ожидает пользователя. Guard `scripts/measure_guard.py` остаётся внутренним артефактом проекта и в репозиторий не входит.

| Параметр | Значение | Смысл |
|---|---|---|
| Suite | `bench/qwen4-suite/suite.json` | 32 задачи (16 RU / 16 EN; 22 deterministic + 10 rubric); 4 long-context probe × 3 контекста; performance probes |
| Targets | `bench/qwen4-suite/targets.json` | три конфигурации Qwen4-35B-A3B: E1a текущая, E1b Strata, E1c LiteRT |
| Harness | `scripts/qwen4_bakeoff.py` | stdlib; только loopback по умолчанию; `--check-only`, `--dry-run`, `--self-test`, прогон и судейство |
| Проверка suite | `scripts/qwen4_suite_check.py` | схема, 32 задачи, баланс RU/EN, рубрики, probes, scoring |
| `available_mib` stop | `< 384 MiB`, 3 последовательных сэмпла (A-13/A-15/A-16/A-19) | `free_mib` — только диагностика |
| `swap_delta_mib` stop | `> 8192 MiB` от baseline окна, 3 последовательных (A-19) | обычный рост swap — снятие давления, не утечка; одиночное превышение записывается |
| `memory_pressure` | уровень ≥ 4 (critical) — STOP после 3 последовательных сэмплов (A-17); level 2/4 фиксируются | fallback `memfree_pct < 8%` — 3 последовательных |
| `stop_persistence` | 3 (min 1) | one-heavy, foreign-heavy и preflight — немедленно |
| `long_context.probe_max_tokens` | 256 (A-21; было 32) | reasoning-ответ на 32 токенах обрезал needle; записывается в results |
| `--phases` | `quality,calib,perf_warm,probes,perf_cold` (default all) | `--phases probes` перезапускает только калибровку и probes; `completed_partial` |
| Ожидаемые порты | Strata-Metal `:10101`, LiteRT-LM `:9379` (конфигурируются) | `--expected-port`/config; любой listening-порт PID фиксируется |
| Контексты | 4K / 32K / 262K обязательны; 512K / 1M exploratory | cold start на 32K × 2 цикла; только verified max context в scoring |

## Секреты

- Значения токенов, ключей и строк подключения в репозиторий не попадают; в примерах — только имена переменных и пути.
- chat-токен DSH хранится в credential store; admin-токен — отдельный файл `0600`; пути уточняются реализацией.
- `docs`, README и `bench/` не содержат реальных значений секретов; это проверяет `scripts/repo_secret_scan.py`.
