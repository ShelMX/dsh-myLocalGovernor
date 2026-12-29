# Документация dsh-myLocalGovernor

**Статус:** план / M0. Продукт ещё не реализован: здесь план, протоколы и исследование, а не описание работающего кода.

## Карта документов

| Документ | Что внутри |
|---|---|
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | целевая архитектура governor-first контура, данные, почему так |
| [`CONFIG.md`](CONFIG.md) | целевые параметры: порты, память, TTL, токены, путь состояния |
| [`OPERATIONS.md`](OPERATIONS.md) | что можно делать сейчас, целевые операции, известные отказы, выпуски |
| [`local-llm-master-plan.md`](local-llm-master-plan.md) | навигатор плана v1.0.2: как читать, состояние, доказательства |
| [`local-llm/01-goals-scope.md`](local-llm/01-goals-scope.md) | видение, S1–S7, границы |
| [`local-llm/02-architecture.md`](local-llm/02-architecture.md) | компоненты, API, аренды, допуск, DSH, безопасность, роли, дефолты |
| [`local-llm/03-engines-models.md`](local-llm/03-engines-models.md) | установленное, движки, кандидаты, процедура, bake-off, диск |
| [`local-llm/04-roadmap.md`](local-llm/04-roadmap.md) | M0–M8, глоссарий работ, Track E, MVP, cutover, QA |
| [`local-llm/05-acceptance.md`](local-llm/05-acceptance.md) | 39 критериев приёмки |
| [`local-llm/06-risks-open.md`](local-llm/06-risks-open.md) | риски и технические открытые вопросы |
| [`decision-log.md`](decision-log.md) | что зафиксировано, что открыто, что решается по ходу |
| [`qwen4-bakeoff-plan-2026-12-28.md`](qwen4-bakeoff-plan-2026-12-28.md) | протокол Qwen4 bake-off и матрица решения |
| [`measurement-protocol.md`](measurement-protocol.md) | протокол замеров M0-T08: guard, окна, stop/cleanup |
| [`model-scout-2026-12-29.md`](model-scout-2026-12-29.md) | скаутинг кандидатов и Flint 256K |
| [`research-mac-24gb-v3.md`](research-mac-24gb-v3.md) | исследование моделей для Mac 24 ГБ и контекста ≥256K |

Артефакты измерений — в [`bench/`](../bench/model-matrix-2026-12-28.csv): матрица кандидатов и малые JSON-замеры.

## Редакция и происхождение

- В репозиторий импортирована каноническая версия плана v1.0.2 от 2026-12-29 (рабочий каталог проекта). Обновления плана приходят отдельной заменой этих файлов; они не редактируются в репозитории вручную.
- Канон языка — русский. README и протокол для агента переведены на английский, README — ещё и на китайский; `docs/` ведётся по-русски.
- План ссылается на внутренние артефакты воркспейса: `baseline-2026-12-28.md`, `security-hardening-2026-12-28.md`, `dsh-provider-probe.md`, `migration-table.md`, `plan-input-current-state.md`, `coordinator-playbook.md`, `research-mac-24gb.md`, `model-candidates-recovered.md`, dry-run guard и `scripts/measure_guard.py`. Эти файлы в публичный репозиторий не входят: ссылки на них заменены текстовыми упоминаниями, а техническое содержание, попавшее в план, сохранено.
- Не публикуются также внутренние отчёты ревью и перепроверки, сырые логи, бэкапы, локальные конфигурации, модели, окружения и секреты. Они перечислены в `.gitignore` и остаются в рабочем каталоге проекта.
