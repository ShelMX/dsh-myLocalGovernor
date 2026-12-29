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

### Изменено

- `LICENSE` приведён к MIT по стандарту проекта; в начальном коммите, созданном через GitHub, был текст Apache License 2.0.
- Внутренние пути, имя пользователя, персональные метки launchd и ссылки на непубликуемые артефакты воркспейса убраны или заменены нейтральными; техническое содержание сохранено.
- README на трёх языках переведены на статус плана v1.1 (утверждён 2026-12-29) и упоминают тест-дизайн и harness bake-off.
- В prompt задачи A-RU-02 набора Qwen4 слова с нежелательной служебной подстрокой заменены синонимами («ветряные турбины», «солнечные панели», «малые ГЭС»); смысл, числа и критерии оценки не изменились.
