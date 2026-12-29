# 03. Движки и модели

**Статус:** v1.1, часть плана; утверждён пользователем 2026-12-29. **Роль:** чем работаем сейчас, что можно добавить и как решается выбор.

<!-- block:begin id="eng.installed" -->
## Установлено сейчас (срез 28–29.12)

- **llama-swap :8081:** 5 моделей — Qwen4-35B-A3B, Inkling-2-Mini, Muse Glimmer 1.5, MolmoWeb2, Neutrino-2 (Fermion).
- **Ollama:** 15 локальных тегов + 5 cloud; cloud — отдельные, в `local-hub` не входят. **LM Studio:** 10 моделей (6 LLM + 4 embedding). **DSH Desktop:** 0.4.0-rc.1.
- **Muse Glimmer 1.5** — дефолт качества (независимый индекс 71,2, Q4); Qwen4 текущий — 24 GiB на диске, 262K q8 KV, ~19 tok/s.
- Диск: `/Volumes/120` смонтирован: **37 GiB свободно** (74 GiB занято); `/` — см. блок «Диск и память» (срез после загрузок); governor v1.0.1 не запущен (on-demand/idle-exit).
<!-- block:end id="eng.installed" -->

<!-- block:begin id="eng.exposed" -->
## DSH-exposed: 19 записей

- **llama-swap (5):** `qwen4-35b-a3b`, `inkling-2-mini`, `muse-glimmer-1.5`, `molmoweb2`, `neutrino-2`.
- **Ollama (8):** `medgemma2:latest`, `lfm3:latest`, `gemma4:12b`, `granite4.2:8b`, `minicpm-v4.6:latest`, `qwen3.5:2b`, `qwen3.5:0.8b`, `translategemma:4b`.
- **LM Studio (6):** `qwen/qwen3-4b-2507`, `paddleocr-vl-1.5`, `tinygemma3`, `google/gemma-4-e2b`, `openai/gpt-oss-20b`, `nvidia/nemotron-3-nano-4b`.

Полная таблица old route → новый `engine|model-key`, runner, роль: migration-table.md. Все 19 измеряются по T-08/M3-T03 до экспозиции; непомеренное не expose; `ollama-cloud` (12) вне миграции (AC-29/AC-38).
<!-- block:end id="eng.exposed" -->

<!-- block:begin id="eng.engines" -->
## Движки

| Движок / ключ | Статус | Роль | Ограничения / когда включать |
|---|---|---|---|
| `llamacpp` (runner `llamaswap`) | первая волна, основной | GGUF chat/vision/tools: Muse, Qwen4, Inkling, MolmoWeb2 | llama.cpp + llama-swap :8081; TTL движка 900 до M7; mmap/Engram/KV/MTP |
| `fermion` (runner `llamaswap`) | первая волна, сейчас | Neutrino-2 (131K, text) | stop/PGID/лицензия — T-15; нативный адаптер — M8 |
| `ollama` | первая волна | d3 decision, embeddings, лёгкие vision/chat | loopback `127.0.0.1:11434`; A-07 принят (firewall off/deferred; UI/start-stop по плану) |
| `lmstudio` | первая волна | лёгкие/MLX/embedding | API :1234; explicit load без JIT; DEBUG-логи — низкий приоритет |
| `strata` [П] | gated M8, кандидат | Qwen4 GSQ-RCO IQ3_XXS + Strata-Metal t1/t3 | сторонний рантайм; PLE-Q4/SSD-кэш 12–16 GiB для 512K/1M; AP-01/AP-02/AP-03 granted (скачивание/установка); включение/DSH — после spike, T-04a, адаптера |
| `litert` [П] | gated M8, кандидат | Qwen4 LiteRT Q3 (24,9 GB) | Google LiteRT-LM; 14,1 GiB GPU; 256K/1M; MTP пока нет; AP-01/AP-02/AP-03 granted (скачивание/установка); включение/DSH — после T-04a, адаптера |
| `mlx` | gated M8 | прямое MLX-исполнение | отдельная установка/лицензии; после spike/замера |
| нативный Fermion | gated M8 | Neutrino-2 и производные | лицензия/stop-API до v1/M3; адаптер после |
| rerank-адаптер | gated M8 | `qllama/bge-reranker-v2-m3:q4_k_m` | формат/golden — M8; completion-ответ не rerank |
| ComfyUI / diffusion | **вне scope** | — | каталог закрыт TCC; не движок чат-контура |
<!-- block:end id="eng.engines" -->

<!-- block:begin id="eng.candidates" -->
## Кандидаты

| Кандидат | Статус | Память / диск | Решение или причина |
|---|---|---|---|
| Qwen4-35B-A3B, UD-IQ2_S + Engram IQ4_NL lazy | установлена; E1a baseline | 24 GiB диск [Ф]; 262K q8 KV, ~19 tok/s [Ф] | текущая; участвует в bake-off; не апгрейд качества; независимый индекс E1a не измерен (GSQ IQ2_S 51,35 — другая сборка, ориентир) |
| Qwen4 GSQ-RCO IQ3_XXS + Strata-Metal t1/t3 | E1b; установлена (скачана) | 26,24 GiB файлов [Ф] + prepare/repack (trunk40/pack/experts) ~26–28 GiB [Г] + spill-кэш до 6 GiB на 256K (12–16 на 512K/1M) [Г]; @256K: 10,4 GB (≈9,7 GiB) arena + 1,51 GiB KV [Г] | сторонний рантайм; 93 tok/s @256K (другой M4 24GB), 1M 44,6 @40K, 512K NIAH 3/3 t3 [Г]; индекс 60,65 — ниже Muse; E1-H калибровка (внутренний prerequisite) |
| Qwen4 LiteRT Q3 | E1c; не установлена | 24,9 GB; 14,1 GiB GPU [Г] | Google LiteRT-LM; 256K/1M; вендор M5 Max 54,4 tok/s @256K; MTP нет; независимой оценки Q3 нет; E1-H калибровка (внутренний prerequisite) |
| **Flint v1.1 UD-Q2_K_XL** | приоритет 2 после E1; **цель — максимально достижимый контекст к 262 144; ~200K приемлемо** | 13,6 GiB; UD-Q2_K_XL+q4 KV ≈16,90 GiB [Г] (above usable 16,76; below Metal 17,76); alt UD-IQ2_XXS+q8 ≈17,05; нужен margin ≤0,86 GiB (Muse ~17,3 working → фактически ≤0,46) или calibration exception | coding-agent; 39,8B/2,5B active; индекс 29,55/36,15; E1-H калибровка (2026-12-29: margin 0,5 → usable 17,26; 16,90 входит по планированию [мемо](../e1h-metal-margin-calibration-2026-12-29.md)) + замер обязателен; **не утверждать fit/256K без замера**; без silent downscale/overclaim; keep/remove — AP-08; q4 KV quality caveat [Г] |
| MedGemma 2 26B-A4B Q3_K_XL + mmproj | приоритет 3 после E1 | 12,91+1,19 GB; ~15,8 GiB @256K q4 [Г] | 128K validated/256K stated; HAI-DEF gated; пользователь принимает 128K («попробовать можно»); не drop-in замена MedGemma 2 E4B 8B |
| **mimo-v2.6** (MiMo-V2.6-Distill-Qwen-9B; Ollama `mimo-v2.6:9b-q4_K_M`) | **принят для E4 (study/engine eval)** | 8,95B + 456M vision; 256K; MIT; 6,6 GB; ~11,6 GiB @256K q8 / ~15,5 GiB f16 [Г] | локальный; влезает; роль — лёгкий coding/agent/vision (кандидат, не дефолт); E4: определить оптимальный движок (Ollama vs llama.cpp/MLX и др.), замерить 4K/32K/256K, tool/vision smoke; fit не утверждать |
| **d1-omni:600m** | **принят для E4 (study/engine eval)** | 587M; 0,85 GB; ~1–1,2 GiB @4K [Г] | LiquidAI/d1-omni-600M; text/image/audio; LFM Open License v1.0; `/v1/systemone`; вендор DI 15,95 vs d3.1-nano 62,96 (разные версии); независимых нет; ctx HF 16 384 vs Ollama 125K; **дешёвый эксперимент, не дефолт**; E4: определить движок (Ollama/llama.cpp/LM Studio/vendor `/v1/systemone`) и A/B vs d3.1-nano/kev (JevBench + проектные fixtures; accuracy/ECE/Brier/latency/hot-set memory) |

**Исключено из скоупа:** Mistral 5 Nano — не влезает в 24 ГБ / ≥256K.

**Детали и источники:** [model-scout-2026-12-29.md](../model-scout-2026-12-29.md). Облачный `mimo-v2.6-flash` — ignored (вне локального плана).

**Ранее отвергнуто/не выбрано:** Bonsai 2.5 — не понравился пользователю; Gemma 4 26B-A4B — не выбран (слабое длинное извлечение); Gemma 4 31B / MedGemma Q4 — не влезают в 256K/на грани; Pestle — Mortar, 256K не валидирован; Qwen3.8-27B — JustFit требует macOS 27; Inkling 2 Mini — установлена, ниже по качеству, не апгрейд; Muse UD-Q4 — watch; Kimi Linear — 256K на грани; LingSante — серверная; LiTiL/OpenThai/BerryLM/Viridian — узкие/watch.
<!-- block:end id="eng.candidates" -->

<!-- block:begin id="eng.procedure" -->
## Процедура пополнения

1. **Роль → кандидат:** под конкретную задачу (chat heavy, coding-agent, медицина), не «вообще».
2. **Критерии:** контекст, лицензия, вес/память, скорость, независимое качество, совместимость с движком/DSH.
3. **Проверка:** карточка/paper/лицензия, источник и дата; вендорские цифры — [Г].
4. **Скачивание/установка:** отдельное явное «да» на каждый файл/рантайм (кроме granted AP-01/AP-02/AP-03 — Strata/LiteRT); discovery не экспонирует и не заменяет модель.
5. **Движок/адаптер:** новый движок — M8 gated (отдельное «да», адаптер, контракт, stop/cleanup, лицензия).
6. **Окно:** по measurement-protocol/guard; одна тяжёлая; baseline до/после; verifier; cleanup.
7. **Решение:** сравнение с текущим/дефолтом; без авто-замены; затем отдельное «да» на expose/архив/удаление. `/Volumes/120` смонтирован: 37 GiB свободно (74 GiB занято) — архив; проверить скорость чтения.
<!-- block:end id="eng.procedure" -->

<!-- block:begin id="eng.bakeoff" -->
## Qwen4 bake-off (кратко)

- Сравниваются **три конфигурации одной модели** Qwen4-35B-A3B: E1a текущая (UD-IQ2_S + Engram lazy, llama.cpp/llama-swap), E1b GSQ-RCO IQ3_XXS + Strata-Metal, E1c LiteRT Q3; это не новые семейства.
- Остаётся **ровно одна**; если новая не проходит/регрессирует — текущая. Решение — по pre-registered матрице из [протокола](../qwen4-bakeoff-plan-2026-12-28.md): tester/verifier recommend → lead signs → пользователь AP-08. Расширенные тесты — по протоколу: cold/warm, контекст, диск, ресурсы; RU+EN понимание/код/структурированные задачи/анализ.
- **4K/32K/262K обязательны**; 512K/1M — exploratory/claim-verification, только verified max context в scoring. **E1-H** (guard + калибровка margin по evidence) — внутренний prerequisite до E1b/E1c; AP-09 не gate; E1a может использовать существующий guard.
- Проигравшие — архив на `/Volumes/120`, если влезает; удаление — только отдельным «да».
- **Muse остаётся дефолтом**, пока пользователь не решит иначе; Qwen-победитель — отдельная конфигурация/роль, не тихая замена.
<!-- block:end id="eng.bakeoff" -->

<!-- block:begin id="eng.disk" -->
## Диск и память (кратко)

- **Срез 2026-12-29 (после prepare и прогона E1c, факт):** `/` **~25 GiB свободно** (44,32 после prepare; LiteRT-LM при загрузке создал ~14,5 GiB производного mldrift-кэша в `engines/litert/home`) [Ф]; текущий Qwen 24 GiB [Ф]; **E1b на диске 53,33 GiB** (26,27 веса + 27,06 repack: trunk40 15,05 + experts 12,11 + pack 1,89 GB) + spill 5,39 GiB (факт, бюджет 6) [Ф]; E1c 24,92 GiB + ~14,5 GiB кэш ≈ 39,4 GiB [Ф]. **Старая арифметика (42,2 / 67,1 / 94,8 GiB) не учитывала prepare и устарела.** Сейчас ~25 GiB — хватает на Flint (13,6 GiB), но не на Flint+MedGemma (27,7 GiB) без архива/удаления проигравших и/или производного кэша; удаление — только отдельным «да» (AP-04).
- `/Volumes/120`: **37 GiB свободно** (74 GiB занято) — архивный резерв; проигравший E1b с prepare (>37 GiB) целиком не влезет; E1a/E1c (~24–25 GiB) влезают по одному. Архивировать что влезает; **удаление — только отдельным явным «да»** (AP-04), хэши/квитанции фиксируются.
- **Flint 13,6 GiB + MedGemma 14,1 GiB** — после E1 и решения по победителю (AP-05/AP-06); место считать по факту после архива/удаления проигравших.
- Память: 17,76 GiB Metal; Muse/E1a — calibration evidence; `metal_margin` — стартовый default, не жёсткий потолок; новые конфигурации fail-closed до калибровки; Flint — max achievable к 262 144, fit не утверждать.
<!-- block:end id="eng.disk" -->
