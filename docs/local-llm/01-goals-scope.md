# 01. Цели и границы

**Статус:** v1.1, часть плана; утверждён пользователем 2026-12-29. **Роль:** зачем существует контур и что считается успехом.

<!-- block:begin id="goals.vision" -->
## Видение

Локальные модели на Mac — общий управляемый ресурс DSH. Один губернатор владеет резидентностью, памятью, размещением и очерёдностью. DSH видит один локальный `local-hub` и только chat; плагины и скрипты получают decision/embedding через тот же механизм; пользователь видит, кто держит модель и почему запрос ждёт или отклонён.
<!-- block:end id="goals.vision" -->

<!-- block:begin id="goals.success" -->
## Успех (S1–S7)

- **S1. DSH:** Desktop 0.4.0-rc.1 имеет один локальный провайдер `local-hub`; streaming, tool calls, reasoning и image работают там, где модель их заявляет. В `local-hub` попадает только локальный chat с `expose_to_dsh`; **все облачные провайдеры — DeepSeek и Ollama Cloud — остаются отдельными и НЕ входят в governor/local-hub**.
- **S2. Плагины и скрипты:** `local_llm_run|models|decide|unload`, socket-op `embed`, Host-service, `scripts/local_llm.py`, `local_model_door.py` работают через ядро; legacy-ops сохранены; `unload` снимает только своё; общие `_evict_others`/unload-all удалены.
- **S3. Аренды:** `active/job/warm`, `acquire_set`, TTL, приоритеты, hot-наборы, opt-in `suspended`+restore и типизированный отказ; active не прерывается в периметре governor; внешние клиенты могут вытеснить — граница видна; foreign не убиваются.
- **S4. Память:** есть замеренная таблица resident/RAM/Metal/ctx; тяжёлая модель и sidecar укладываются в бюджет или получают BUSY/ограничение контекста; нет OOM и неуправляемого swap.
- **S5. Безопасность:** loopback/`0600`–`0700`, chat/admin-токены разделены, chat-токен в DSH credential store, чужой Origin отклонён, JSON ≤2 MiB, image-лимиты — по A/B (T-04a/ADR A-12; до решения фактическое эффективное пересечение), секреты и тела не в логах; Ollama loopback + CORS llama-swap выполнены; A-07 принят с ограничениями: firewall off/deferred — принятый риск, UI/launchctl/start-stop — по плану; LM Studio DEBUG-логи — низкий приоритет.
- **S6. Миграция:** фаза 0 на :8790 при живом bridge :8080 подписана до switch; bridge выключен после; старые route удалены после приёмки и отдельного «да»; backup/manifest и проверенный rollback; Ollama/LM Studio и внешние клиенты работают.
- **S7. Эксплуатация:** один launchd-экземпляр; UI показывает статус/аренды/потребителей и управляет только службой governor; артефакты, тесты и документация актуальны; канонический код — в [ShelMX/dsh-myLocalGovernor](https://github.com/ShelMX/dsh-myLocalGovernor) (наполняется).
<!-- block:end id="goals.success" -->

<!-- block:begin id="goals.boundaries" -->
## Границы

- Губернатор — только локальный контур; облачные провайдеры (DeepSeek, Ollama Cloud), серверный лейн и их модели в него не входят.
- Ollama, LM Studio и llama-swap вне DSH остаются автономными; governor показывает foreign, но не убивает.
- ComfyUI/diffusion вне scope (TCC). Gated-движки (Strata-Metal, LiteRT-LM, MLX, native Fermion, rerank) — только после замера, адаптера, отдельного «да» и закрытия T-04a.
- Гарантия «active не прерывается» действует в периметре governor; внешний клиент может вытеснить модель.
- 24 ГБ: одна тяжёлая модель и sidecar только в измеренном бюджете; 1M/две тяжёлые/неизмеренные hot-наборы не обещаются.
<!-- block:end id="goals.boundaries" -->
