# 06. Риски и технические открытые вопросы

**Статус:** v1.0.2, часть плана; ожидает утверждения. **Роль:** что может сломать план и какие технические вопросы ещё открыты; открытые вопросы пользователю — только в [decision-log](../decision-log.md).

<!-- block:begin id="risks.top" -->
## Главные риски

- **Память/допуск:** 17,76 GiB Metal; `metal_margin=1` даёт `usable=16,76`; Muse ~17,3 известна рабочей, Flint ~16,9 — нет. Без калибровки margin новые конфигурации fail-closed; смешение GiB/GB и вендорских оценок опасно.
- **Harness:** T-08/`measure_guard.py` не покрывают Strata/LiteRT (процессы/порты/PID-PGID, атрибуция памяти, one-heavy между движками, stop/cleanup). Окна E1b/E1c без E1-H запрещены.
- **T-04a:** >300 с пауза тела даёт `UND_ERR_BODY_TIMEOUT` (нужен heartbeat <300 с или правка транспорта); image-контракт не совпал (A/B, ADR A-12); headless HMR = restart.
- **Модели/качество:** вендорские цифры ≠ локальные; Strata — третий рантайм; LiteRT Q3 без независимой оценки; Flint 256K не подтверждён; scout готов, но новые кандидаты не подтверждены пользователем и не замерены.
- **Диск/архив:** 127 GiB свободно; `/Volumes/120` не смонтирован (37 GiB при монтировании [Г]); 16 GiB SSD-кэш — верхняя оценка; удаление/архив — только отдельными «да».
- **Безопасность/границы:** Ollama loopback + CORS выполнены, но firewall/UI/start-stop открыты; внешний клиент (включая `:8081`) может вытеснить модель вне периметра governor (A-11); утечка prompt/секретов недопустима.
- **Процесс:** пользовательские окна/«да» и доступность задерживают; DSH 0.4.0-rc.1 и Desktop-изоляция — риски M4/M7; без независимого verifier результат не закрывается.
<!-- block:end id="risks.top" -->

<!-- block:begin id="risks.tech" -->
## Технические открытые

- **T-04a:** SSE-heartbeat 30–60 с до первого чанка; image-контракт A/B (ADR A-12); живой provider-row HMR — T-04b; `timeoutMs` — только заголовки.
- **E1-H:** расширение measurement-protocol/guard для Strata/LiteRT + evidence/рекомендация по margin; **без pass и AP-09** окна E1b/E1c не открывать; E1a — существующий guard.
- **Допуск:** margin/исключение меняет только пользователь через AP-09; Flint 256K fail-closed; Muse/E1a — calibration evidence.
- **A-07 remainder:** firewall; UI/launchctl; право governor старт/стоп Ollama/LM Studio. LM Studio логи — низкий приоритет.
- **Изображения/DSH:** A-12 (raw-семантика vs effective пересечение) — вход M4/T-16; до решения effective пересечение + typed error.
- **Новые кандидаты:** scout готов ([model-scout-2026-12-29.md](../model-scout-2026-12-29.md)); MiMo 9B — кандидат P2 light [П], d1-omni — A/B [П], Mistral 5 Nano — reject/watch [П]; не утверждены (SCOUT-1).
<!-- block:end id="risks.tech" -->
