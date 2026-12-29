# Документация dsh-myLocalGovernor

**Статус:** план / M0; план v1.1 утверждён пользователем 2026-12-29. Продукт ещё не реализован: здесь план, протоколы, исследование и тестовый набор, а не описание работающего кода.

## Карта документов

| Документ | Что внутри |
|---|---|
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | целевая архитектура governor-first контура, данные, почему так |
| [`CONFIG.md`](CONFIG.md) | целевые параметры: порты, память, TTL, токены, путь состояния, stop-правила |
| [`OPERATIONS.md`](OPERATIONS.md) | что можно делать сейчас, целевые операции, известные отказы, выпуски |
| [`local-llm-master-plan.md`](local-llm-master-plan.md) | навигатор плана v1.1: как читать, состояние, доказательства |
| [`local-llm/01-goals-scope.md`](local-llm/01-goals-scope.md) | видение, S1–S7, границы |
| [`local-llm/02-architecture.md`](local-llm/02-architecture.md) | компоненты, API, аренды, допуск, DSH, безопасность, роли, дефолты |
| [`local-llm/03-engines-models.md`](local-llm/03-engines-models.md) | установленное, движки, кандидаты, процедура, bake-off, диск |
| [`local-llm/04-roadmap.md`](local-llm/04-roadmap.md) | M0–M8, глоссарий работ, Track E, MVP, cutover, QA |
| [`local-llm/05-acceptance.md`](local-llm/05-acceptance.md) | 39 критериев приёмки (живой документ) |
| [`local-llm/06-risks-open.md`](local-llm/06-risks-open.md) | риски и технические открытые вопросы |
| [`decision-log.md`](decision-log.md) | что зафиксировано, что открыто, что решается по ходу |
| [`qwen4-bakeoff-plan-2026-12-28.md`](qwen4-bakeoff-plan-2026-12-28.md) | протокол Qwen4 bake-off v1.1: расширенные тесты, окна, матрица решения |
| [`qwen4-test-suite-2026-12-29.md`](qwen4-test-suite-2026-12-29.md) | спецификация тестового набора: 32 задачи, long-context и performance probes |
| [`measurement-protocol.md`](measurement-protocol.md) | протокол замеров v1.1.3: guard, окна, stop/cleanup, поправки A-13/A-14/A-15 |
| [`model-scout-2026-12-29.md`](model-scout-2026-12-29.md) | скаутинг кандидатов и Flint 256K |
| [`engine-eval-new-candidates-2026-12-29.md`](engine-eval-new-candidates-2026-12-29.md) | движки для MiMo-V2.6-Distill-Qwen-9B и d1-omni:600m (E4) |
| [`research-mac-24gb-v3.md`](research-mac-24gb-v3.md) | исследование моделей для Mac 24 ГБ и контекста ≥256K |

Артефакты измерений и тестов — в [`bench/`](../bench/model-matrix-2026-12-28.csv): матрица кандидатов, малые JSON-замеры, [`qwen4-suite/`](../bench/qwen4-suite/suite.json) (suite.json и targets.json) и механический [`selftest`](../bench/qwen4-bakeoff/selftest-2026-12-29.json). Harness — [`scripts/qwen4_bakeoff.py`](../scripts/qwen4_bakeoff.py), проверка suite — [`scripts/qwen4_suite_check.py`](../scripts/qwen4_suite_check.py).

## Редакция и происхождение

- В репозиторий импортирована каноническая версия плана v1.1, утверждённая пользователем 2026-12-29 (рабочий каталог проекта). Обновления плана приходят отдельной заменой этих файлов; они не редактируются в репозитории вручную.
- Канон языка — русский. README и протокол для агента переведены на английский, README — ещё и на китайский; `docs/` ведётся по-русски.
- План ссылается на внутренние артефакты воркспейса: `baseline-2026-12-28.md`, `security-hardening-2026-12-28.md`, `dsh-provider-probe.md`, `migration-table.md`, `execution-state-2026-12-29.md`, `plan-input-current-state.md`, `coordinator-playbook.md`, `research-mac-24gb.md`, `model-candidates-recovered.md`, `e1h-*` self-test/dry-run, dry-run guard, `scripts/measure_guard.py` и его тесты, install/launch-заметки. Эти файлы в публичный репозиторий не входят: ссылки на них заменены текстовыми упоминаниями, а техническое содержание, попавшее в план, сохранено.
- Не публикуются также результаты, ответы и guard-логи Qwen4 bake-off, `blind-map.json`, judge-пакеты, вердикты и сводки, внутренние отчёты ревью и перепроверки, сырые логи, бэкапы, локальные конфигурации, модели, окружения и секреты. Они перечислены в `.gitignore` и остаются в рабочем каталоге проекта.
