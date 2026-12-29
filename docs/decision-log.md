# Журнал решений (decision log)

**Статус:** v1.0.2, часть плана; ожидает утверждения. **Дата:** 2026-12-29. **Роль:** что уже решено, что спрашиваем сейчас, что решается по ходу. Вход — [навигатор](local-llm-master-plan.md).

<!-- block:begin id="decisions.fixed" -->
## Зафиксировано

- **Governor-first:** один владелец резидентности, памяти, placement, TTL и допуска локальных моделей; второй планировщик запрещён; DSH/плагин — тонкие клиенты.
- **Только локально:** губернатор и `local-hub` — локальный контур; **все облачные провайдеры — DeepSeek и Ollama Cloud — отдельные и в него не входят**. Ollama/LM Studio/llama-swap вне DSH автономны; foreign не убиваются.
- **Один плагин и входы:** `@local/local-models` v2 с тем же ID; launchd, один экземпляр; HTTP `/v1` + Unix-сокет; v1 заморожен до M7.
- **Движки:** `llamacpp` (runner `llamaswap`), `fermion` (runner `llamaswap`), `ollama`, `lmstudio`; gated M8 — `strata`, `litert`, `mlx`, native Fermion, rerank; ComfyUI вне scope (TCC).
- **Аренды/допуск:** `active/job/warm`; preempt только opt-in job, suspended auto-restore, warm evictable до TTL; TTL у governor; admission с `metal_margin`, Muse/E1a — calibration evidence; новые конфигурации fail-closed до AP-09; одна тяжёлая.
- **Qwen4 bake-off:** три конфигурации одной Qwen4 (текущая, GSQ+Strata, LiteRT); остаётся ровно одна; матрица/пороги/судья — в [протоколе](qwen4-bakeoff-plan-2026-12-28.md); победитель — AP-08; Muse остаётся дефолтом; без тихой замены.
- **Flint v1.1:** цель **262 144**; UD-Q2_K_XL+q4 ≈16,90 GiB [Г] (above usable 16,76; below Metal 17,76); alt UD-IQ2_XXS+q8 ≈17,05; нужен margin ≤0,86 GiB (Muse ~17,3 working → фактически ≤0,46) или explicit calibration exception; **не утверждать fit**; AP-09 + замер; 231K/192K/128K — только после failure и явного выбора, никогда silent downscale; q4 KV caveat [Г].
- **MedGemma 2 26B-A4B Q3 + mmproj:** 128K принят («попробовать можно»); HAI-DEF gated; не drop-in замена MedGemma 2 E4B 8B; приоритет 3 после E1.
- **Ollama:** loopback + CORS llama-swap выполнены; firewall/UI/launchctl/start-stop — открыты (A-07).
- **Reflex:** оба плагина отключены; не активный потребитель, исключён из M5; возврат — отдельное «да» AP-10 и тестовый контур.
- **Код и repo [Р]:** канон — в рабочем каталоге проекта (решение пользователя: сначала работать в локальном каталоге, отдельный репозиторий — позже); стандарт — внутренний стандарт оформления репозиториев; на момент v1.0.2 git не инициализирован. Открыто (A-03): имя/владение/видимость репозитория, разрешение на GitHub write-тест, когда `git init`.
- **Новые кандидаты — scout готов** ([model-scout](model-scout-2026-12-29.md)): рекомендации [П], **не утверждены** — MiMo 9B (P2 light после E1, замер), d1-omni (decision A/B vs d3.1-nano/kev), Mistral 5 Nano (NemoChonk; reject для 24 ГБ/≥256K, watch streaming); подтверждение — SCOUT-1.
- **Границы:** без отдельного «да» нельзя скачивать/удалять/архивировать модели, менять профиль/сервисы/launchd, запускать окна; discovery не экспонирует; auto-replace нет.
<!-- block:end id="decisions.fixed" -->

<!-- block:begin id="decisions.open" -->
## Открыто сейчас

| ID | Вопрос пользователю | Зависимость / ворота |
|---|---|---|
| **v1.0.2** | Утвердить план v1.0.2, включая проектные дефолты A-01/A-02/A-04a/A-05/A-06/A-09/A-10 (отдельные вопросы не нужны); A-11 — отдельный открытый вопрос (ниже) | старт M0/M1 |
| **A-11** | Политика субагентов и внешний llama-swap `:8081`: default субагент = та же модель, что parent; другая тяжёлая — только по решению пользователя; внешние прямые клиенты могут вытеснять; изолировать `:8081` — только если пользователь выберет | M6/M7; AC-12/AC-34; `arch.defaults` |
| **A-03** | Имя/владение/видимость репозитория + разрешение на GitHub write-тест + когда `git init` | git/канон; M1 |
| **A-07** | Firewall; UI/launchctl; право governor старт/стоп Ollama/LM Studio (bind/CORS уже сделаны) | M6/M7 |
| **AP-09** | Flint 262 144: изменить `metal_margin`/исключение (margin ≤0,86 GiB; Muse → фактически ≤0,46) или согласовать ближайший режим после замера; влияет на E1b/E1c | E1-H; E2 |
| **AP-01/AP-02/AP-03** | Скачивание/установка Strata и LiteRT; окна E1 | E1-H; AP-09 |
| **AP-07** | Архив/`/Volumes/120`, если нужен (сейчас не смонтирован; 37 GiB при монтировании [Г]) | E1 |
| **SCOUT-1** | Подтвердить рекомендации scout: MiMo 9B — кандидат P2 light (после E1, замер); d1-omni — A/B vs d3.1-nano/kev; Mistral 5 Nano (NemoChonk) — reject для 24 ГБ/≥256K, watch streaming | scout; [model-scout](model-scout-2026-12-29.md) |
<!-- block:end id="decisions.open" -->

<!-- block:begin id="decisions.later" -->
## Решается по ходу

| ID | Что | Когда / условие |
|---|---|---|
| AP-04 | Удаление/архивация проигравших Qwen | после решения E1; отдельное «да» |
| A-04b | Выбор hot-set/бюджета sidecar по цифрам | после T-14 evidence; M5 |
| AP-05 | Flint: скачивание/установка + окно | после E1; AP-09; отдельное «да» |
| AP-06 | MedGemma 26B: скачивание (HAI-DEF) + окно | после E1; отдельное «да» |
| AP-08 | Утверждение победителя Qwen | после отчёта E1, рекомендации tester/verifier и подписи lead |
| AP-10 | Reflex re-enable | только по запросу пользователя; изолированный тестовый контур |
| A-12 | Image-контракт: raw-семантика vs effective пересечение | M4/T-16; до решения effective пересечение + typed error |
<!-- block:end id="decisions.later" -->
