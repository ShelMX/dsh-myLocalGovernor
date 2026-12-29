# 05. Приёмка (AC-01…AC-39)

**Статус:** v1.1, часть плана; утверждён пользователем 2026-12-29. **Роль:** 39 проверяемых критериев M1–M7.

<!-- block:begin id="acceptance.list" -->
## Критерии

**Правило:** каждый AC закрывается fake-тестом + артефактом; «окно» — живой прогон в согласованном окне; author не верифицирует свой результат.

**Living document:** план приёмки/тестов — живой; критерии можно добавлять/менять по ходу разработки, версия обновляется. Текущий набор — AC-01…AC-39.

| AC | Критерий |
|---|---|
| AC-01 | Legacy-ops (`local_llm.py`, door, plugin) блокирующие в прежней success/error-схеме, без `QUEUED`; owner из `legacy_owner_map`; пути/ID не меняются |
| AC-02 | `models`, `/v1/models`, `/status`, discovery не загружают/не выгружают; `/running`/`/api/ps`/`lms ps` не меняются |
| AC-03 | Один PID launchd; legacy-пути не спавнят второй демон; idle-exit нет; после kill -9 сервис восстанавливается |
| AC-04 | В `/v1/models`/`local-hub` только chat с `expose_to_dsh`; нет cloud, decision, embedding; один local provider после M7 |
| AC-05 | Active A не прерывается запросом B; B ждёт или получает типизированный BUSY/503 с `Retry-After` |
| AC-06 | A после завершения — `warm`; B может вытеснить A до TTL; A не auto-restore; B обслуживается; TTL — idle |
| AC-07 | `unload` снимает только своё; чужое/active не тронуто; `unload_all` без admin — отказ |
| AC-08 | Job renew/expiry/disconnect; preempt off — job жив; on — `suspended` с auto-restore; active не убивается |
| AC-09 | `acquire_set` при нехватке — атомарный отказ, ни одна модель не загружена частично |
| AC-10 | Тяжёлая chat + sidecar в измеренном бюджете или BUSY; статус показывает держателей и сумму |
| AC-11 | Warm выгружается по TTL/давлению; движок не выгружает раньше; клиентский `keep_alive` не пробрасывается |
| AC-12 | Effective DSH row (timeouts/retry); 305 с + heartbeat проходит, без heartbeat — TIMEOUT ~300 с; SSE/tools/vision; retry не повторяет prefill; subagent-тест по A-11 (решено): default — та же модель, что parent; override субагента разрешён как исключение (напр., cloud parent + local) |
| AC-13 | Home patch sync идемпотентен; чужие entries/`!!js` сохранены; дубль/сбой — abort+бэкап; HMR (где доступен)/reload |
| AC-14 | Без токена/чужой Origin/non-loopback отказ; права 0600/0700; body 2 MiB; image — effective/A/B; sentinel не в логах |
| AC-15 | kill -9/restart: active эфемерен, suspended auto-restore, warm не восстанавливается, orphan/foreign корректны; engine unavailable |
| AC-16 | Двухфазный cutover: фаза 0 до bridge switch; phase-0 stop; старый daemon/auto-spawn нейтрализованы; :8080→governor; bootstrap row/v2; rollback только свой insert |
| AC-17 | Две lease на модель: resident до последнего release+TTL; слот сериализует; `/status` показывает refcount |
| AC-18 | Job lease: renew/expiry/disconnect; повтор после рестарта без нового idempotency-key создаёт новый lease; утечек нет |
| AC-19 | Idempotency: тот же ключ — та же lease/ответ; второй загрузки/очереди нет; истёкший ключ по правилу |
| AC-20 | Рестарт governor: active/in-flight эфемерны; suspended persist/auto-restore; warm нет; resident сверен с движками/ledger; foreign не убит |
| AC-21 | Chat-токен из credential store без shell env; без/неверный ключ fail-closed; admin без токена — отказ; секрет не в home patch/logs/renderer |
| AC-22 | Effective row: timeout из конфига, retry, image по A/B (ADR A-12); per-model поля на каждом движке; compat/input/reasoning проверены |
| AC-23 | Home patch: DSH lock, text-splice, `!!js`/тема, дубль, Models read-only, откат; profile patch не изменён |
| AC-24 | Client-plugin UI в тестовом Desktop: страница/панель, HMR, статус, admin/launchd через Host; токен не в renderer; fallback |
| AC-25 | Plugin передаёт роль; fallback — `selected_model`/reason; `lane=mac`; reflex не тестируется; UB-таймауты |
| AC-26 | В role-списках/каталоге нет `opt*`, `qwen3.5-9b`, удалённых HF; check-скрипты зелёные или исключения оформлены |
| AC-27 | A-04b записан пользователем; hot-наборы измерены; после окна `/running`/`/api/ps`/`lms ps` пусты, swap ≤ baseline+256 MiB, orphan нет |
| AC-28 | Semantic parity: decision/embedding golden, chat tools/vision/reasoning; baseline old stack; форматы/схемы/токены/fixtures 100% |
| AC-29 | Все 19 DSH-exposed измерены; TTFT/prefill/decode ≤ baseline×1.10 или отступление; RSS ≤ прогноз+10%; непомеренное не expose |
| AC-30 | Placement-матрица: Ollama options, llama.cpp `-ngl`, LM Studio load options; неподдерживаемое → `INVALID_PLACEMENT`; CPU не освобождает RAM |
| AC-31 | Safety horizon: Ollama keep_alive, llama-swap TTL (копия/порт), LM Studio explicit load; governor выгружает по своему TTL; прод `ttl:900` не тронут |
| AC-32 | Права 0600/0700; body 2 MiB; image по A/B/effective; UI-confirm при active lease; типизированные ошибки |
| AC-33 | Sentinel промпта/изображения/Authorization/ключа/имени модели не в логах/трейсах/артефактах; токен не в renderer |
| AC-34 | Foreign считается один раз; reserved не удваивает protected/predicted; warm evictable; unit-кейсы (a)–(g) — `02-architecture.md` `arch.admission`, включая 17,76−margin=1 и Muse/Flint; внешний `:8081` может вытеснить, пока не изолирован по выбору пользователя (A-11) |
| AC-35 | Engine unavailable при acquire/mid-stream → `ENGINE_UNAVAILABLE`/503; UI-статус; после подъёма OK; orphan нет |
| AC-36 | Soak: длинный стрим/TTL/acquire-release; Fermion stop/PGID/RAM/лицензия; version pin/upgrade probe |
| AC-37 | Старые сессии/удалённые id — явная ошибка/404/409; auto-fallback на другую модель отсутствует |
| AC-38 | Migration table 19 записей (`03-engines-models.md` `eng.exposed`, migration-table.md): 5+8+6 сверены; old route дают ошибку; `ollama-cloud` работает; legacy-алиасы только scripts/door |
| AC-39 | Rollback-репетиция: home patch `absent`/created, bridge, старый чат; удалены только созданные entries; manifest совпадает |
<!-- block:end id="acceptance.list" -->
