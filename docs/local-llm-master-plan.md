# Мастер-план локального LLM-контура DSH на Mac

**Статус:** v1.1 — утверждён пользователем 2026-12-29 с правками (v1.0.2 → v1.1). Границы действий и отдельные «да» — в [decision-log](decision-log.md).
**Цель.** Один governor-first контур на Mac: губернатор владеет резидентностью, памятью и очередью; DSH видит один локальный `local-hub` и только chat; плагины/скрипты получают decision/embedding через тот же механизм. План разбит на короткие блоки; читайте только нужные.

<!-- block:begin id="nav.docs" -->
## Документы

| Документ | Назначение | Ключевые блоки |
|---|---|---|
| [Навигатор](local-llm-master-plan.md) | Вход, карта, состояние | `nav.docs`, `nav.read`, `nav.now`, `nav.evidence` |
| [01-goals-scope.md](local-llm/01-goals-scope.md) | Видение, S1–S7, границы | `goals.vision`, `goals.success`, `goals.boundaries` |
| [02-architecture.md](local-llm/02-architecture.md) | Компоненты, API, аренды, допуск, DSH, безопасность, роли, дефолты/правила | `arch.components`, `arch.api`, `arch.leases`, `arch.admission`, `arch.dsh`, `arch.security`, `arch.roles`, `arch.defaults` |
| [03-engines-models.md](local-llm/03-engines-models.md) | Установленное, DSH-exposed, движки, кандидаты, процедура, bake-off, диск | `eng.installed`, `eng.exposed`, `eng.engines`, `eng.candidates`, `eng.procedure`, `eng.bakeoff`, `eng.disk` |
| [04-roadmap.md](local-llm/04-roadmap.md) | M0–M8, глоссарий работ, Track E, MVP, cutover, QA | `roadmap.milestones`, `roadmap.glossary`, `roadmap.tracke`, `roadmap.mvp`, `roadmap.cutover`, `roadmap.qa` |
| [05-acceptance.md](local-llm/05-acceptance.md) | 39 AC одной строкой; живой документ | `acceptance.list` |
| [06-risks-open.md](local-llm/06-risks-open.md) | Главные риски и технические открытые | `risks.top`, `risks.tech` |
| [decision-log.md](decision-log.md) | Что решено, что спрашиваем сейчас, что решается по ходу | `decisions.fixed`, `decisions.open`, `decisions.later` |
| [qwen4-bakeoff-plan-2026-12-28.md](qwen4-bakeoff-plan-2026-12-28.md) | Протокол Qwen bake-off и матрица решения | `bakeoff.scope`, `bakeoff.variants`, `bakeoff.memory`, `bakeoff.harness`, `bakeoff.matrix`, `bakeoff.decision`, `bakeoff.dod` |
<!-- block:end id="nav.docs" -->

<!-- block:begin id="nav.read" -->
## Как читать

Каждый H2-раздел обёрнут маркерами `block:begin` / `block:end` с id; ключевые id перечислены в таблице. Открывайте только нужный блок; статус и цель сверху — вне блоков. Приёмка/тесты — живой документ: критерии можно добавлять/менять по ходу разработки; версия обновляется.
<!-- block:end id="nav.read" -->

<!-- block:begin id="nav.now" -->
## Сейчас и следующий шаг

- **Сейчас:** v1.1 — утверждён пользователем 2026-12-29; живые сервисы, профиль, модели и launchd не менялись. Установлен старый стенд; governor v1.0.1 не запущен.
- **Решено:** Qwen4 bake-off → одна (расширенные тесты; проигравшие — архив на `/Volumes/120`, если влезает); Flint — max achievable к 262 144 (~200K приемлемо); MedGemma 128K; A-04a/A-11 — решено; A-10 — внутренняя процедура; AP-01/AP-02/AP-03 и AP-07 granted; MiMo 9B и d1-omni — E4; Mistral 5 Nano исключено; reflex off.
- **Следующий шаг:** M0/M1 (включая наполнить [repo](https://github.com/ShelMX/dsh-myLocalGovernor)), затем Track E: E1-H калибровка → E1 и E4; AP-08/AP-10 — позже.
- **Граница:** approvals — в [decision-log](decision-log.md); каждое живое окно — отдельное «да»; удаление — только отдельным «да».
<!-- block:end id="nav.now" -->

<!-- block:begin id="nav.evidence" -->
## Доказательства и протоколы

baseline-2026-12-28.md · security-hardening-2026-12-28.md · dsh-provider-probe.md · [measurement-protocol.md](measurement-protocol.md) · [research-mac-24gb-v3.md](research-mac-24gb-v3.md) · [model-matrix-2026-12-28.csv](../bench/model-matrix-2026-12-28.csv) · [model-scout-2026-12-29.md](model-scout-2026-12-29.md).
<!-- block:end id="nav.evidence" -->
