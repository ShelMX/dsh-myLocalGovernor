# 02. Архитектура

**Статус:** v1.1, часть плана; утверждён пользователем 2026-12-29. **Роль:** как устроен governor-first контур.

<!-- block:begin id="arch.components" -->
## Компоненты и поток

- **Governor** (эволюция `daemon/local_llm_daemon.py`, Python): единственный владелец резидентности, памяти, placement и TTL; state/logs — `~/.dsh/local-llm/`; launchd `com.example.local-llm-governor` [П].
- **HTTP `/v1`** внутри governor: `/v1/models`, `/v1/chat/completions`, SSE; только chat и `expose_to_dsh`; loopback; dev :8790 → prod :8080 после bridge; llama-swap :8081 остаётся.
- **Unix-сокет** `~/.dsh/local-llm/daemon.sock` (`0700`/`0600`): legacy-ops + `lease.acquire/renew/release`, `acquire_set`, status/admin.
- **Lease scheduler**: очередь, RAM+Metal, hot-наборы, защита active/job, TTL; движковые таймеры — только safety net.
- **Каталог/роли**: реестр `engine|id` (api_kind, ctx, modalities, class, placement, TTL, expose), role map; DSH видит только chat-подмножество.
- **Адаптеры**: llama-swap (llama.cpp + Fermion-runner), Ollama, LM Studio; gated Strata/LiteRT/MLX — M8.
- **Плагин v2/UI**: тонкий клиент, admin через Host, статус/аренды/каталог; токен не в renderer.
- **Наблюдаемость**: `/health`, `/status`, JSONL без тел/секретов; `bench/` — исторические данные.

Поток: DSH → `local-hub` HTTP → governor → lease/admission → adapter → engine; плагин/CLI → socket; sync — Host под DSH lock; restart — reconcile.
<!-- block:end id="arch.components" -->

<!-- block:begin id="arch.api" -->
## API kinds

| api_kind | Вход | Потребители | В DSH-каталоге |
|---|---|---|---|
| chat | HTTP `/v1/chat/completions`; socket `run` | DSH-чат, плагины/скрипты | да, если `expose_to_dsh` |
| decision | socket `decide` | память, plugin tools; reflex отключён | нет |
| embedding | socket `embed` | память, RAG, поиск | нет |
| rerank | socket API; адаптер/формат — M8 gated | глубокий поиск | нет |
<!-- block:end id="arch.api" -->

<!-- block:begin id="arch.leases" -->
## Аренды, TTL, preempt

- **Instance**: `unloaded → loading → warm ⇄ busy → unloading → unloaded`; `suspended` — lease без резидентного instance; `error`.
- **Lease**: `requested → queued → granted | rejected | cancelled | expired`; job-lease может стать `suspended`.
- Modes: `active` — запрос/вызов до конца или обрыва; `job` — шаг с renew и TTL; `warm` — не защищает и может быть вытеснен до TTL при давлении, если не покрыт hot-set reservation; TTL — idle-время.
- Preempt — только opt-in для job; `suspended` сохраняется в ledger и **авто-восстанавливается** при ресурсах/валидной lease (включая рестарт); `warm` не auto-restore; active не убивается.
- Idempotency: `owner+idempotency_key` возвращает ту же lease; `acquire_set` атомарен. Legacy-ops остаются блокирующими в старой success/error-схеме (без `QUEUED`); `QUEUED`/poll — только версионированная API.
- Ошибки типизированы (`BUSY`, `QUEUE_TIMEOUT`, `ENGINE_*`, `LEASE_*`); `Retry-After` только для retryable; governor отвечает раньше DSH. Reconcile — по ledger и движкам; foreign не убивается.
<!-- block:end id="arch.leases" -->

<!-- block:begin id="arch.admission" -->
## Допуск и память

Формула: `usable = min(RAM − non_llm_base − margin_ram, Metal − margin_metal)`; `available = usable − own_resident − foreign_resident`; `free_for_new = available + own_warm_evictable`; допуск: `incremental_new + reserved_new ≤ free_for_new`. `own_resident = own_protected + own_warm_evictable`; `reserved_new` не покрывается foreign/warm; foreign учитывается один раз.

- **Metal измерен: 17,76 GiB (18186,2 MiB)**; RAM 24 ГБ. Margins: RAM 2 GiB (без изменений); `metal_margin` откалиброван E1-H 2026-12-29: **0,5 GiB** → `usable_metal = 17,26 GiB` ([мемо](../e1h-metal-margin-calibration-2026-12-29.md)); стартовый 1,0 GiB ошибочно fail-closed'ил E1b (16,88 GiB, работает).
- **Muse ~17,3 GiB @262K q8 [Г] известна рабочей [Ф]; E1a — тоже.** Это calibration evidence, поэтому `metal_margin` не должен отвергать известную рабочую конфигурацию.
- **E1-H калибрует `metal_margin` по evidence — внутренний prerequisite, не пользовательский gate (AP-09 снят).** Калибровка выполнена 2026-12-29: `metal_margin = 0,5 GiB` по evidence E1b 16,88 GiB / Muse 17,3 GiB / E1a 11,50 GiB; Flint Q2_K_XL+q4 (16,90) входит по планированию, замер обязателен (E2); новые конфигурации >17,26 GiB — fail-closed; известные рабочие — calibration exception.
- Числовой кейс: при старом `margin=1,0` → `16,76` (Muse 17,3 — exception, Flint 16,9 fail-closed); после калибровки `margin=0,5` → **`17,26`**: E1b 16,88 и Flint 16,90 входят, Muse 17,3 — calibration exception. CPU-placement освобождает Metal, но не RAM; одна тяжёлая модель; после загрузки RSS/Metal сверяются с прогнозом (+10% → стоп/reconcile).
- **Unit-кейсы (a)–(g):** (a) foreign входит в `available` один раз и не убивается; (b) hot-set-resident (reserved warm) входит в `own_protected`, не дублируется в `own_warm_evictable`/`reserved_new`; (c) граница: запрос ровно `free_for_new` проходит, `+1 GiB` — отказ; (d) превышение прогноза >10% после загрузки блокирует дальнейшие загрузки → стоп/reconcile; (e) нерезервированный `warm` вытесняется до TTL, reserved warm защищён; (f) `usable=100, protected=20, warm=30, foreign=10 → free_for_new=70`, 71 отклоняется; (g) при `margin=1` → `17,76 − 1 = 16,76` (Muse 17,3 — exception, Flint 16,9 fail-closed); после калибровки `margin=0,5` → `17,26`: E1b 16,88 и Flint 16,90 входят, >17,26 — fail-closed. Внешний `:8081` может вытеснить, пока не изолирован по выбору пользователя (A-11).
<!-- block:end id="arch.admission" -->

<!-- block:begin id="arch.dsh" -->
## DSH provider-row и T-04a

- Один видимый локальный провайдер `local-hub` (`insert` `llm-pi-ai-localhub`, `api: openai-completions`, `apiKeyEnv: LOCAL_HUB_CHAT_TOKEN`); в каталоге только локальный chat с `expose_to_dsh`; облака, decision и embedding — вне.
- Генератор: `provider_idle_timeout_ms`/`provider_total_timeout_ms` (не поля DSH) → `streamIdleTimeoutMs`/`timeoutMs`; стартовые 2700000/3600000; `retryPolicy.mode: normal`, `maxRetries: 0`; effective-значения проверяются.
- **T-04a [Ф]:** `timeoutMs` ограничивает заголовки, не весь стрим; при паузе тела >300 с — `UND_ERR_BODY_TIMEOUT` (~300 с). Нужен SSE-heartbeat governor (`: keepalive\n\n` каждые 30–60 с, заведомо <300 с) до первого чанка либо правка транспорта; >300 с без heartbeat не гарантируется.
- **Image-контракт не совпал:** DSH effective per-image ≈2,4 MiB при `requestImageBudgetCount=20`; 4×16 MiB base64 >64 MiB aggregate; JSON ≤2 MiB схемой не выражается. Решение A/B — **ADR A-12**, открыто; до него governor применяет фактическое эффективное пересечение и typed error, без тихого downscale.
- Headless HMR отключён: reload — на рестарте; живой provider-row HMR — только T-04b. Sync home patch — Host под DSH lock, text-splice с сохранением чужих entries/`!!js`; chat-токен — в DSH credential store, не в home patch/renderer.
- Детали: dsh-provider-probe.md, [measurement-protocol.md](../measurement-protocol.md). Не считать T-04a-блокеры закрытыми до отдельного evidence.
<!-- block:end id="arch.dsh" -->

<!-- block:begin id="arch.security" -->
## Безопасность по умолчанию

- Governor слушает только loopback/Unix; сокет `0600`, каталог `0700`; chat/admin-токены разделены (admin `0600`, chat — credential store); чужой Origin/не-loopback отклоняются; тела, изображения, заголовки и секреты не логируются.
- JSON ≤2 MiB; image-лимиты — по A/B (до решения effective пересечение); UI/admin и launchd — только через Host; при active lease — подтверждение; внешние движки не убиваются, foreign видимы.
- **Ollama loopback + CORS llama-swap выполнены** (security-hardening); A-07 принят с ограничениями: firewall off/deferred — принятый риск; UI/launchctl и право governor старт/стоп Ollama/LM Studio — по плану; LM Studio DEBUG-логи — низкий приоритет.
- Детали: security-hardening-2026-12-28.md, baseline-2026-12-28.md.
<!-- block:end id="arch.security" -->

<!-- block:begin id="arch.roles" -->
## Каталог, роли, hot-наборы

- Единственная role map у governor: роль → модель/движок/placement; клиент передаёт роль, не модель; fallback (если разрешён) возвращает `selected_model`/`reason`. `TASK_PREFERENCE` и role-списки мигрируют; это не второй источник.
- DSH-каталог: только локальный chat с `expose_to_dsh`; cloud (`ollama-cloud` и др.), decision и embedding вне. Модель без измерения SLO не экспонируется; удалённая модель — явная ошибка, не подмена.
- У каждого потребителя свой hot-набор; `warm` — evictable; hot-set reservation защищён. **Reflex: оба плагина отключены**, не активный потребитель, исключён из M5; возврат — отдельное «да» AP-10 и отдельный тестовый контур.
- Sync provider-row — только Host под DSH lock; UI показывает deployment-row read-only; точный механизм — ADR A-02, T-04a/T-16.
<!-- block:end id="arch.roles" -->

<!-- block:begin id="arch.defaults" -->
## Дефолты и правила (A-04a, A-11; A-10 — внутренняя процедура)

- **A-04a (резерв sidecar — настройка потребителя):** «резерв vs оппортунистически» задаётся **на каждого потребителя**, не глобально; default — оппортунистически; потребителю можно настроить резерв измеренного минимума sidecar (decision/embedding/память; reflex — лишь пример, не глобальная политика). При нехватке выбор BUSY / меньше ctx / гибрид — за пользователем. Цифры A-04b — после T-14 evidence (M5).
- **A-10 (внутренняя процедура тестирования, не вопрос пользователя и не ADR):** T-04a — bundled CLI + temp `DSH_HOME`; T-04b — Desktop только с изолированным `userData` и отдельным GUI-портом или в явно одобренном окне; `DSH_HOME` сам Desktop не изолирует; каждое живое окно — отдельное подтверждение.
- **A-11 (политика субагентов и внешний `:8081`) — решено пользователем:** default субагент использует ту же модель, что parent (несколько потоков на одной модели); override субагента разрешён как исключение (например, cloud parent + local subagents); внешние прямые клиенты llama-swap `:8081` могут вытеснять модели, маршрутизируемые governor, пока `:8081` не изолирован по выбору пользователя; изоляция — только если пользователь выберет. AC-12/AC-34 — по этой политике.
<!-- block:end id="arch.defaults" -->
