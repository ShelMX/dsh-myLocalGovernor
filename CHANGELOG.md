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

### Изменено

- `LICENSE` приведён к MIT по стандарту проекта; в начальном коммите, созданном через GitHub, был текст Apache License 2.0.
- Внутренние пути, имя пользователя, персональные метки launchd и ссылки на непубликуемые артефакты воркспейса убраны или заменены нейтральными; техническое содержание сохранено.
