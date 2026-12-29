# 04. Дорожная карта

**Статус:** v1.1, часть плана; утверждён пользователем 2026-12-29. **Роль:** порядок работ, ворота и глоссарий ID; без WBS-таблиц.

<!-- block:begin id="roadmap.milestones" -->
## Вехи M0–M8

| Веха | Цель | DoD / выход | Зависит |
|---|---|---|---|
| **M0** | Решения, baseline, изоляция, протокол замеров, QA | Baseline/версии/диски; v1-freeze + backup + restore-drill; T-04a/T-04b; T-08 protocol; T-16 home-patch probe; QA-gate; repo populated (git); прод-профиль не изменён | — |
| **M1** | Каркас governor в dev: launchd, single-instance, legacy socket/ops, `/health`, `/status`, `/v1/models` (chat-only), fake SSE | Один PID из launchd; нет автоспавна в v2/dev; старые ops; SSE+status/models/ping не блокируют друг друга (lease-concurrency — M2); contract/QA | M0 |
| **M2** | Lease/TTL-планировщик: instance/lease, acquire_set, idempotency, queue/aging, suspend/restore, unload, admission | Fake-тесты состояний/переходов; active не убивается; warm вытесняется до TTL; suspended auto-restore; multi-lease/idempotency; `/status` держатели; старые тесты переклассифицированы | M1 |
| **M3** | Inference API и адаптеры: llama-swap (llama.cpp+Fermion), Ollama, LM Studio; chat/decision/embedding; placement; TTL | Fixtures/parity; live smoke в окнах; все 19 DSH-exposed записей измерены по T-08/M3-T03; T-15 (Fermion stop/PGID/лицензия) до экспозиции Neutrino; baseline старого стека до изменений; `contextWindow` из SLO; непомеренное не expose | M1, M2 |
| **M4** | DSH integration: bundled CLI 0.4.0-rc.1 + temp `DSH_HOME`, sync Host/T-16, token store, plugin v2/UI; Desktop probe T-04b | Effective row (timeouts/retry/image A/B); 305 с + heartbeat проходит, без heartbeat — TIMEOUT; SSE/tools/vision; T-16 home-patch probe; токен из credential store; UI; rollback; прод не изменён | M1, M3 |
| **M5** | Роли, hot-наборы, миграция активных потребителей; role map; sidecar; A-04b по цифрам; reflex отключён | Sidecar/heavy в бюджете или BUSY; `lane=mac`; check-скрипты; role-списки без удалённых; hot-set замеры; A-04b только после T-14 evidence; reflex не тестируется (возврат AP-10) | M2, M3 |
| **M6** | Надёжность/безопасность: threat model, токены, лимиты, sentinel, kill -9, foreign, soak, version/upgrade | Тесты доступа/лимитов/сентинелов; foreign не убит; orphan нет; soak; security review до M7; версии pin | M1–M3 |
| **M7** | Двухфазный cutover, приёмка, документация, rollback | Фаза 0 :8790 при bridge :8080 подписана; phase-0 stop; старый daemon/auto-spawn нейтрализованы; bridge off → governor :8080 → bootstrap row/v2; один local provider; rollback только свой insert; отчёт | M4–M6 |
| **M8** | Gated-движки: Strata-Metal/LiteRT-LM/MLX/native Fermion/rerank; ComfyUI вне scope | По каждому: отдельное «да», spike, адаптер, контрактные тесты, память/лицензия; T-04a (heartbeat/image/HMR) закрыт до DSH-экспозиции; v1 не блокирует | M3, M0, T-04a |
<!-- block:end id="roadmap.milestones" -->

<!-- block:begin id="roadmap.glossary" -->
## Глоссарий работ (ID → что → владелец → артефакт/DoD)

| ID | Что | Владелец | Артефакт / DoD |
|---|---|---|---|
| **T-04a** | Provider-row probe на bundled CLI 0.4.0-rc.1 + temp `DSH_HOME`: effective-поля, SSE >300 с + heartbeat, tools/vision, HMR/reload | researcher/tester | dsh-provider-probe.md + bench JSON; 305 с+heartbeat проходит, без heartbeat — TIMEOUT; image A/B — A-12; headless HMR = рестарт |
| **T-04b** | Desktop client-plugin probe: только в согласованном окне с отдельным «да», изолированный `userData` + отдельный GUI-порт или проверенный способ; HMR/provider-row, статус через Host; `DSH_HOME` сам Desktop не изолирует | implementer/researcher | `docs/dsh-ui-probe.md` + bench JSON; прод-Desktop/профиль не затронуты; HMR/статус; cleanup; иначе blocker/fallback |
| **T-08** | Measurement protocol/guard: stop-условия, сэмпл 2 с, RAM/swap/Metal, окна/cleanup; покрытие всех 19 + d3.1-nano + embeddings + heavy+sidecar | tester/architect | [measurement-protocol.md](../measurement-protocol.md) + dry-run guard; dry-run не меняет состояние; E1-H расширяет под Strata/LiteRT |
| **T-14** | Живая замерная сессия: d3.1-nano + embeddings + ≥1 тяжёлый кандидат + heavy+sidecar; evidence проверяет verifier/reviewer | tester | `bench/m0-session1-*.json`, `docs/measurement-session1.md`; окно/«да»; cleanup; evidence до A-04b/gate M5 |
| **T-15** | Fermion stop/PGID/RAM + лицензия: Neutrino-2 через llama-swap runner, остановка по владению, повтор | tester | `bench/fermion-stop-*.json`, `docs/fermion-stop.md`; процесс исчезает, RAM свободна, `/running` пуст; лицензия; или deferred до M3 — до этого Neutrino не expose |
| **T-16** | Home-patch write/token probe: DSH config API/`<file>.lock`, text-splice (чужие entries/`!!js`), дубль `local-hub`, read-only Models, credential store | implementer/researcher | `bench/homepatch-probe-2026-12-28.json`, `docs/homepatch-sync-contract.md`; секрет не в home patch/логах; effective token без shell env; иначе blocker |
| **M3-T03** | Замеры всех 19 DSH-exposed (5 heavy + 14 chat) + parity fixtures; baseline старого стека до изменений | tester | `docs/acceptance/m3.md`, `bench/m3-*.json`; все 19 измерены по T-08; непомеренное не expose; AC-29/AC-38 |
<!-- block:end id="roadmap.glossary" -->

<!-- block:begin id="roadmap.tracke" -->
## Track E: модели после/вне ядра

| ID | Задача | Владелец | Выход / ворота |
|---|---|---|---|
| **E1-H** | Guard/протокол для Strata/LiteRT + калибровка `metal_margin` по evidence (внутренний prerequisite, не AP-09) | tester/QA | Self-test, процессы/порты/PID-PGID, атрибуция RSS/Metal, one-heavy, stop/cleanup; E1b/E1c идут после E1-H-калибровки; E1a — существующий guard |
| **E1** | Qwen4 bake-off трёх конфигураций; оставить одну | tester/QA | AP-01/AP-02/AP-03 granted (окна E1 — выполнены/идут по grant; A-10 — для DSH Desktop-окон); E1-H калибровка (не AP-09); матрица/расширенные тесты (cold/warm, контекст, диск, ресурсы; RU+EN понимание/код/структурированные/анализ) — [протокол](../qwen4-bakeoff-plan-2026-12-28.md); проигравшие — архив на `/Volumes/120` (37 GiB свободно; два Qwen ~50 GiB могут не влезть), если влезает, без удаления; победитель — AP-08; E1a baseline **Результаты 2026-12-29:** [отчёт](../qwen4-bakeoff-report.md) — E1b прошёл все гейты (Total 84.98), E1a нестабильна по памяти (Metal OOM / critical pressure), E1c прервана (медленный prefill); рекомендация lead — **E1b**; AP-08 за пользователем. |
| **E2** | Flint v1.1: цель — максимально достижимый контекст к **262 144** (~200K приемлемо); UD-Q2_K_XL+q4 ≈16,90 GiB; alt UD-IQ2_XXS+q8 ≈17,05 | tester/QA | После E1; AP-05; E1-H калибровка (не AP-09; margin ≤0,86 GiB, Muse ~17,3 → фактически ≤0,46); замер; отчёт о достигнутом; **не утверждать fit/256K без замера**; без silent downscale; keep/remove — AP-08; q4 KV caveat [Г] План: [flint-262k-plan-2026-12-29.md](../flint-262k-plan-2026-12-29.md) — A: UD-Q2_K_XL+q4 KV (16,90 GiB), лестница после замера; preflight: llama.cpp fd36a77 содержит LLM_ARCH_FLINT; калибровка E1-H: margin 0,5 → usable 17,26 GiB ([мемо](../e1h-metal-margin-calibration-2026-12-29.md)). |
| **E3** | MedGemma 2 26B-A4B Q3 + mmproj | tester/QA | После E1; AP-06; HAI-DEF gated; **128K принят**; 256K не требовать; не drop-in замена 8B |
| **E4** | Оценка движка + study: MiMo 9B (Ollama vs llama.cpp/MLX и др.) + замер; d1-omni:600m (Ollama/llama.cpp/LM Studio/vendor `/v1/systemone`) + A/B | researcher → tester | SCOUT-1 решён: MiMo 9B и d1-omni приняты для study/engine eval; [model-scout](../model-scout-2026-12-29.md); без скачивания/окон до отдельного «да»; MiMo после E1; d1 A/B vs d3.1-nano/kev (JevBench + проектные fixtures); дешёвый эксперимент, не дефолт |
<!-- block:end id="roadmap.tracke" -->

<!-- block:begin id="roadmap.mvp" -->
## MVP-1a / MVP-1b

- **MVP-1a — вертикальный срез transport/catalog/lease:** M0 + M1 + M2-минимум (active/warm, release/TTL, без preempt/hot-наборов) + M3-минимум (llama-swap adapter) + M4-минимум (bundled CLI/temp `DSH_HOME`, provider-row, минимальный UI при успешном T-04b). Не является приёмкой TTL-владения, admission, S5, ролей; без prod cutover.
- **MVP-1b — первая тяжёлая chat-модель в окне:** Muse или Qwen4; выбор — отдельное «да»; влияет на окно, не на архитектуру. До окна — baseline/guard/cleanup.
<!-- block:end id="roadmap.mvp" -->

<!-- block:begin id="roadmap.cutover" -->
## Cutover и rollback

1. **Фаза 0:** governor-кандидат на :8790 при живом bridge :8080; замеры/приёмка; подпись lead+reviewer (и пользователь для решения).
2. **Фаза 1 (окно):** остановить phase-0; с бэкапом нейтрализовать live v1 auto-spawn/отключить v1 Host; остановить старый daemon, проверить PID/сокет; остановить bridge; `lsof :8080`; governor :8080; `/health`.
3. **Bootstrap:** one-time `local-hub dsh sync --apply` под тем же DSH lock до загрузки v2 Host; затем Host/UI; один `local-hub`; старые сессии — явная ошибка; внешние клиенты живы.
4. **Rollback:** удалить только свой insert (не перезаписывать home patch); вернуть bridge/чат; бэкапы/manifest сохранены; репетиция на копии.
<!-- block:end id="roadmap.cutover" -->

<!-- block:begin id="roadmap.qa" -->
## Тесты и QA

- [measurement-protocol.md](../measurement-protocol.md) — T-08, guard, stop/cleanup, окна; QA-каркас/матрица AC — артефакты M0 (`docs/test-architecture.md`, `docs/ac-matrix.md`, планируются).
- 39 AC на v1.1 — [05-acceptance.md](05-acceptance.md) (живой документ: AC можно добавлять/менять); каждый закрывается fake-тестом + артефактом; «окно» — live-прогон. Verifier/reviewer независимы; author не верифицирует свой результат.
- Живые загрузки — только в согласованном окне; одна тяжёлая; cleanup proof; секреты/тела не логируются.
<!-- block:end id="roadmap.qa" -->
