# Changelog

Формат: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
версии: [SemVer](https://semver.org/spec/v2.0.0.html). Правила — стандарт оформления репозиториев (§8, внутренний документ воркспейса).

Номер, тег и GitHub Release появляются только после первой приёмки владельцем. До этого все правки копятся в `[Unreleased]`; `[Unreleased]` существует всегда.

## [Unreleased]

### Добавлено

- Каркас репозитория: README на русском, английском и китайском; `AGENTS.md` и `AGENTS.en.md`; `SECURITY.md` и `SECURITY.en.md`; `CHANGELOG.md`; `LICENSE`; `docs/`; `.gitignore`; `.editorconfig`; `.gitattributes`.
- Импорт плана v1.0.2: навигатор и главы 01–06, журнал решений, протокол Qwen4 bake-off, протокол замеров M0-T08, скаутинг моделей и исследование Mac 24 ГБ в публикуюмой редакции.
- Артефакты исследования: матрица кандидатов `bench/model-matrix-2026-12-28.csv`, замеры `context-sweep.json`, `llm-smoke.json`, `medgemma2-e4b-engine-2026-12-28.json`.
- Документы стандарта продукта: `docs/README.md`, `docs/ARCHITECTURE.md`, `docs/CONFIG.md`, `docs/OPERATIONS.md`.
- Проверки: `scripts/repo_secret_scan.py` (сканер секретов), `scripts/check_docs.py` (обязательные файлы, ссылки, маркеры блоков плана, переключатель языков, внутренние имена), `scripts/verify.sh`.
- CI `.github/workflows/ci.yml`: сканер секретов, синтаксис Python и проверка документации.
- Импорт плана v1.1 (утверждён пользователем 2026-12-29): главы 01–06 и журнал решений; A-04a — настройка потребителя, A-10 — внутренняя процедура, A-11 решено, MiMo 9B и d1-omni — E4, Mistral 5 Nano исключён, `/Volumes/120` смонтирован, AP-01/AP-02/AP-03/AP-07 granted, AP-09 снят, приёмка — живой документ.
- Qwen4 bake-off v1.1: протокол, спецификация тестового набора (32 задачи, long-context и performance probes), `bench/qwen4-suite/suite.json` и `targets.json`, harness `scripts/qwen4_bakeoff.py`, проверка `scripts/qwen4_suite_check.py`, механический selftest. Результатов качества и ответов прогонов в репозитории нет.
- Протокол замеров v1.1.3: E1-H и поправки A-13/A-14/A-15 (available RAM <512 MiB и swap >1536 MiB — 3 сэмпла, pressure critical — сразу, warning пишется, фильтр ложных heavy-процессов).
- Документ `docs/engine-eval-new-candidates-2026-12-29.md`: движки для MiMo-V2.6-Distill-Qwen-9B и d1-omni:600m (E4).
- `scripts/verify.sh` и CI дополнительно проверяют Qwen4 suite; `.gitignore` закрывает результаты bake-off, ответы, judge-пакеты и guard-логи.
- Результаты Qwen4 bake-off (2026-12-29): отчёт `docs/qwen4-bakeoff-report.md`, мемо независимой проверки `docs/qwen4-bakeoff-verification-2026-12-29.md` (CONFIRMED WITH CAVEATS) и runbook `docs/qwen4-bakeoff-runbook-2026-12-29.md`. Рекомендация — **E1b** (GSQ-RCO IQ3_XXS + Strata-Metal, 262 144): Quality 96.61, Speed 74.65, verified 262 144, peak 16.88 GiB, reliability 100, Total 84.98; E1a as-is — Metal OOM, E1a' (MTP off) — STOP по памяти на 262K-пробах, E1c — прервана (медленный prefill). **AP-08 ожидает решения пользователя**; файлы не удалялись и не переносились, прод-конфиг/DSH не менялись, Muse остаётся дефолтом.
- Протокол Qwen4 bake-off v1.2 (2026-12-29): поправки A-13…A-21, финальные stop-пороги available <384 MiB и swap_delta >8192 MiB (3 последовательных сэмпла), pressure ≥4 — 3 сэмпла; `long_context.probe_max_tokens=256`; `--phases`; обновлённые блоки `bakeoff.*`.
- Harness `scripts/qwen4_bakeoff.py` v1.0.2 (A-21), обновлённые `bench/qwen4-suite/suite.json` и `targets.json` (относительные пути lifecycle), `scripts/qwen4_report_matrix.py`, экспериментальные скрипты E1a' (MTP off), E1b и E1c; обновлён механический selftest.
- `.gitignore` и `.github/workflows/ci.yml` расширены: результаты bake-off и guard-логи не публикуются; CI проверяет синтаксис новых Python/Shell-скриптов.
- План E2 `docs/flint-262k-plan-2026-12-29.md`: Flint v1.1 к 262 144 (UD-Q2_K_XL + q4 KV ≈16,90 GiB, лестница контекста после замера, preflight llama.cpp fd36a77 с `LLM_ARCH_FLINT`); загрузка и окно требуют AP-05.
- Мемо калибровки E1-H `docs/e1h-metal-margin-calibration-2026-12-29.md`: `metal_margin = 0,5 GiB` → `usable_metal` **17,26 GiB**; evidence — E1b 16,88 GiB (guard), Muse ~17,3 GiB (calibration exception), E1a′ 11,50 GiB; Flint 16,90 GiB входит по планированию, замер обязателен; откат к 1,0 GiB при OOM/guard-стопе/footprint >17,26.

### Изменено

- `LICENSE` приведён к MIT по стандарту проекта; в начальном коммите, созданном через GitHub, был текст Apache License 2.0.
- Внутренние пути, имя пользователя, персональные метки launchd и ссылки на непубликуемые артефакты воркспейса убраны или заменены нейтральными; техническое содержание сохранено.
- README на трёх языках переведены на статус плана v1.1 (утверждён 2026-12-29) и упоминают тест-дизайн и harness bake-off.
- В prompt задачи A-RU-02 набора Qwen4 слова с нежелательной служебной подстрокой заменены синонимами («ветряные турбины», «солнечные панели», «малые ГЭС»); смысл, числа и критерии оценки не изменились.
- README, `docs/README.md`, `ARCHITECTURE.md`, `CONFIG.md`, `OPERATIONS.md` и журнал решений отражают результат bake-off: рекомендация E1b, ожидание AP-08, отсутствие экспозиции в DSH и обновлённые stop-правила.
- Уточнены фактические данные по диску: LiteRT-LM создал ~14,5 GiB производного mldrift-кэша (weight/program/vision) в `engines/litert/home`; E1c на диске ≈39,4 GiB, `/` ≈25 GiB свободно, spill E1b — 5,39 GiB. Обновлены отчёт bake-off, `03-engines-models`, `04-roadmap` (результаты E1 и указатель на план E2).
- `02-architecture`, `03-engines-models`, `04-roadmap` и журнал решений обновлены по калибровке `metal_margin`; `ARCHITECTURE.md` и `CONFIG.md` приведены к новым значениям допуска.
