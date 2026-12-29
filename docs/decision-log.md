# Журнал решений (decision log)

**Статус:** v1.1 — утверждён пользователем 2026-12-29 с правками (v1.0.2 → v1.1). **Дата:** 2026-12-29. **Роль:** что уже решено, что спрашиваем сейчас, что решается по ходу. Вход — [навигатор](local-llm-master-plan.md).

<!-- block:begin id="decisions.fixed" -->
## Зафиксировано

- **Утверждено пользователем 2026-12-29:** v1.0.2 с правками → v1.1 («с учетом всех замечаний утверждаю»); AP-01/AP-02/AP-03 granted (живые окна E1 — по A-10), AP-07 granted (архив `/Volumes/120`); A-03/A-07/A-11/SCOUT-1 закрыты; A-04a — дизайн-дефолт; A-10 — внутренняя процедура; AP-09 снят как gate.
- **Governor-first:** один владелец резидентности, памяти, placement, TTL и допуска локальных моделей; второй планировщик запрещён; DSH/плагин — тонкие клиенты.
- **Только локально:** губернатор и `local-hub` — локальный контур; **все облачные провайдеры — DeepSeek и Ollama Cloud — отдельные и в него не входят**. Ollama/LM Studio/llama-swap вне DSH автономны; foreign не убиваются.
- **Один плагин и входы:** `@local/local-models` v2 с тем же ID; launchd, один экземпляр; HTTP `/v1` + Unix-сокет; v1 заморожен до M7.
- **Движки:** `llamacpp` (runner `llamaswap`), `fermion` (runner `llamaswap`), `ollama`, `lmstudio`; gated M8 — `strata`, `litert`, `mlx`, native Fermion, rerank; ComfyUI вне scope (TCC).
- **Аренды/допуск:** `active/job/warm`; preempt только opt-in job, suspended auto-restore, warm evictable до TTL; TTL у governor; admission с `metal_margin`, Muse/E1a — calibration evidence; новые конфигурации fail-closed до калибровки E1-H; одна тяжёлая.
- **E1-H калибровка `metal_margin` (2026-12-29, внутреннее, не AP):** `metal_margin = 0,5 GiB` → `usable_metal = 17,26 GiB`; evidence: E1b peak footprint 16,88 GiB (guard, 17288 MiB; 0 стопов, reliability 100), Muse ~17,3 GiB известна рабочей (calibration exception), E1a′ 11,50 GiB; Flint Q2_K_XL+q4 (16,90) входит по планированию (замер обязателен); новые >17,26 — fail-closed. Откат при OOM/guard-стопе/footprint>17,26. [Мемо](e1h-metal-margin-calibration-2026-12-29.md).
- **Qwen4 bake-off — результаты 2026-12-29:** [отчёт](qwen4-bakeoff-report.md). E1b (GSQ-RCO IQ3_XXS + Strata-Metal t1) — единственная конфигурация, прошедшая все гейты: Quality 96.61, Speed 74.65, verified 262K, peak 16.88 GiB, reliability 100, Total 84.98; E1a as-is — Metal OOM, E1a' (MTP off) — critical pressure на 262K-пробах; E1c — прервана (prefill ~45 tok/s), quality 90.62. **Рекомендация lead: оставить E1b.** AP-08 (пользователь) не получен; файлы не удалялись/не переносились; прод-конфиг/llama-swap не менялись; Muse — дефолт.
- **Qwen4 bake-off:** три конфигурации одной Qwen4 (текущая, GSQ+Strata, LiteRT); остаётся ровно одна; матрица/пороги/судья и расширенные тесты (cold/warm, контекст, диск, ресурсы; RU+EN понимание/код/структурированные/анализ) — в [протоколе](qwen4-bakeoff-plan-2026-12-28.md); проигравшие — архив на `/Volumes/120`, если влезает; удаление — только отдельным «да»; победитель — AP-08; Muse остаётся дефолтом; без тихой замены.
- **Flint v1.1:** цель — максимально достижимый контекст к **262 144** (~200K приемлемо); UD-Q2_K_XL+q4 ≈16,90 GiB [Г] (above usable 16,76; below Metal 17,76); alt UD-IQ2_XXS+q8 ≈17,05; нужен margin ≤0,86 GiB (Muse ~17,3 working → фактически ≤0,46) или calibration exception; E1-H калибрует margin (внутренний prerequisite, не AP-09); замер и отчёт о достигнутом; **не утверждать fit/256K**; без silent downscale/overclaim; keep/remove — AP-08; q4 KV caveat [Г].
- **MedGemma 2 26B-A4B Q3 + mmproj:** 128K принят («попробовать можно»); HAI-DEF gated; не drop-in замена MedGemma 2 E4B 8B; приоритет 3 после E1.
- **A-04a — дизайн-дефолт (не открытый вопрос):** резерв vs оппортунистический режим — **настройка каждого потребителя**, не глобальная политика; default — оппортунистически; резерв измеренного минимума sidecar (decision/embedding/память) настраивается потребителю; reflex — лишь пример; при нехватке выбор BUSY / меньше ctx / гибрид — за пользователем; цифры A-04b — после T-14 evidence (M5).
- **A-10 — внутренняя процедура тестирования (не вопрос пользователя и не ADR):** T-04a — bundled CLI + temp `DSH_HOME`; T-04b — Desktop только с изолированным `userData` и отдельным GUI-портом или в явно одобренном окне; `DSH_HOME` сам Desktop не изолирует; каждое живое окно — отдельное подтверждение.
- **A-11 — решено пользователем:** default субагент использует ту же модель, что parent (несколько потоков на одной модели); override субагента разрешён как исключение (например, cloud parent + local subagents); внешние прямые клиенты llama-swap `:8081` могут вытеснять модели governor, пока `:8081` не изолирован по выбору пользователя; изоляция — только если пользователь выберет; AC-12/AC-34 — по этой политике.
- **Ollama/A-07:** loopback + CORS llama-swap выполнены; A-07 принят с ограничениями: firewall off/deferred — принятый риск; UI/launchctl/start-stop — по плану; LM Studio DEBUG-логи — низкий приоритет.
- **Reflex:** оба плагина отключены; не активный потребитель, исключён из M5; возврат — отдельное «да» AP-10 и тестовый контур.
- **Код и repo [Р]:** канон — в рабочем каталоге проекта; публичный репозиторий: [ShelMX/dsh-myLocalGovernor](https://github.com/ShelMX/dsh-myLocalGovernor); A-03 (имя/видимость) закрыт; стандарт — внутренний стандарт оформления репозиториев.
- **Новые кандидаты — SCOUT-1 решён:** MiMo 9B и d1-omni:600m приняты для E4 (study/engine evaluation); Mistral 5 Nano исключено из скоупа (не влезает); E4 — определить оптимальный движок (MiMo: Ollama/llama.cpp/MLX; d1: Ollama/llama.cpp/LM Studio/vendor `/v1/systemone`, A/B vs d3.1-nano/kev); без скачивания/окон до отдельного «да»; [model-scout](model-scout-2026-12-29.md).
- **Диск/архив:** `/Volumes/120` смонтирован: **37 GiB свободно** (74 GiB занято) — архивный резерв; два проигравших Qwen (~50 GiB) могут не влезть; архив — когда влезает; **удаление — только отдельным «да»**; AP-07 granted.
- **Living document:** план приёмки/тестов — живой: критерии можно добавлять/менять по ходу разработки; версии обновляются.
- **Границы:** AP-01/AP-02/AP-03 granted (живые окна E1 — по A-10); AP-07 granted для архива на `/Volumes/120`; удаление моделей, изменение профиля/сервисов/launchd — только отдельным «да»; discovery не экспонирует; auto-replace нет.
<!-- block:end id="decisions.fixed" -->

<!-- block:begin id="decisions.open" -->
## Открыто сейчас

- Открытых пользовательских вопросов на сейчас нет; v1.1 утверждён; AP-08, AP-10 и остальные approvals — в «Решается по ходу».
<!-- block:end id="decisions.open" -->

<!-- block:begin id="decisions.later" -->
## Решается по ходу

| ID | Что | Когда / условие |
|---|---|---|
| AP-04 | Удаление проигравших Qwen (архив — на `/Volumes/120`, если влезает; без удаления) | после E1; отдельное «да» на удаление |
| A-04b | Выбор hot-set/бюджета sidecar по цифрам (per-consumer) | после T-14 evidence; M5 |
| AP-05 | Flint: скачивание/установка + окно | после E1; отдельное «да» |
| AP-06 | MedGemma 26B: скачивание (HAI-DEF) + окно | после E1; отдельное «да» |
| AP-08 | Финальный выбор победителя Qwen и keep/remove Flint/новых кандидатов | после отчётов/замеров/проверки verifier; рекомендация lead — **E1b**; решение за пользователем |
| AP-10 | Reflex re-enable | только по запросу пользователя; изолированный тестовый контур |
| A-12 | Image-контракт: raw-семантика vs effective пересечение | M4/T-16; до решения effective пересечение + typed error |
<!-- block:end id="decisions.later" -->
