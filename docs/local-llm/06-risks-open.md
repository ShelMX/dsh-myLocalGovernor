# 06. Риски и технические открытые вопросы

**Статус:** v1.1, часть плана; утверждён пользователем 2026-12-29. **Роль:** что может сломать план и какие технические вопросы ещё открыты; открытые вопросы пользователю — только в [decision-log](../decision-log.md).

<!-- block:begin id="risks.top" -->
## Главные риски

- **Память/допуск:** 17,76 GiB Metal; `metal_margin=1` даёт `usable=16,76`; Muse ~17,3 известна рабочей, Flint ~16,9 — не подтверждён. E1-H калибрует margin по evidence (внутренний prerequisite); без калибровки новые конфигурации fail-closed; смешение GiB/GB и вендорских оценок опасно.
- **Harness:** T-08/`measure_guard.py` не покрывают Strata/LiteRT (процессы/порты/PID-PGID, атрибуция памяти, one-heavy между движками, stop/cleanup). Окна E1b/E1c без E1-H-калибровки запрещены.
- **T-04a:** >300 с пауза тела даёт `UND_ERR_BODY_TIMEOUT` (нужен heartbeat <300 с или правка транспорта); image-контракт не совпал (A/B, ADR A-12); headless HMR = restart.
- **Модели/качество:** вендорские цифры ≠ локальные; Strata — третий рантайм; LiteRT Q3 без независимой оценки; Flint — цель max achievable к 256K (~200K приемлемо), 256K не подтверждён; MiMo 9B и d1-omni приняты для E4 (не замерены, движок не выбран).
- **Диск/архив:** 127 GiB свободно; `/Volumes/120` смонтирован: **37 GiB свободно** (74 GiB занято) — архивный резерв; два проигравших Qwen (~50 GiB) могут не влезть; 16 GiB SSD-кэш — верхняя оценка; удаление — только отдельным «да».
- **Безопасность/границы:** Ollama loopback + CORS выполнены; A-07 принят с ограничениями: firewall off/deferred — принятый риск, UI/launchctl/start-stop — по плану; LM Studio DEBUG-логи — низкий приоритет; внешний клиент (включая `:8081`) может вытеснить, пока `:8081` не изолирован по выбору пользователя (A-11); утечка prompt/секретов недопустима.
- **Процесс:** пользовательские окна/«да» и доступность задерживают; DSH 0.4.0-rc.1 и Desktop-изоляция — риски M4/M7; A-10 — внутренняя процедура, каждое живое окно — отдельное «да»; без независимого verifier результат не закрывается.
<!-- block:end id="risks.top" -->

<!-- block:begin id="risks.tech" -->
## Технические открытые

- **T-04a:** SSE-heartbeat 30–60 с до первого чанка; image-контракт A/B (ADR A-12); живой provider-row HMR — T-04b; `timeoutMs` — только заголовки.
- **E1-H:** расширение measurement-protocol/guard для Strata/LiteRT + калибровка margin по evidence (внутренний prerequisite, не AP-09); E1b/E1c идут после калибровки; E1a — существующий guard.
- **Допуск:** margin калибрует E1-H (внутренний prerequisite, не AP-09); Flint 256K fail-closed до калибровки/замера; Muse/E1a — calibration evidence.
- **Ограничения A-07:** firewall off/deferred — принятый риск (A-07 закрыт); UI/launchctl/start-stop — по плану; LM Studio DEBUG-логи — низкий приоритет.
- **Изображения/DSH:** A-12 (raw-семантика vs effective пересечение) — вход M4/T-16; до решения effective пересечение + typed error.
- **Новые кандидаты:** [model-scout-2026-12-29.md](../model-scout-2026-12-29.md); MiMo 9B и d1-omni:600m приняты для E4 (study/engine eval); Mistral 5 Nano исключено из скоупа (не влезает); E4 — выбрать движок (MiMo: Ollama/llama.cpp/MLX; d1: Ollama/llama.cpp/LM Studio/vendor `/v1/systemone`), затем замеры/A/B; без этого выбор не финальный.
<!-- block:end id="risks.tech" -->
