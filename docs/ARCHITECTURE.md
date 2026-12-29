# ARCHITECTURE — dsh-myLocalGovernor

**Статус:** целевая архитектура; план v1.1 утверждён 2026-12-29; Qwen4 bake-off выполнен (рекомендация E1b, AP-08 ожидает решения); M0, не реализовано.
**Назначение:** показать шов governor-first контура, данные и причины решения; подробности и открытые вопросы — в [главе 02](local-llm/02-architecture.md).
**Обновлён:** 2026-12-29.

## Шов

Целевой поток: DSH → `local-hub` HTTP → governor → lease/admission → adapter → engine. Плагин и CLI говорят с governor через Unix-сокет. Облачные провайдеры (DeepSeek, Ollama Cloud) и серверный лейн в контур не входят.

```mermaid
flowchart LR
  DSH["DSH Desktop<br/>один провайдер local-hub"] -->|"HTTP /v1 + SSE<br/>только local chat"| GOV["Governor<br/>HTTP /v1 + Unix socket"]
  PLUGIN["Плагин v2 и CLI"] -->|"socket: run / decide / embed"| GOV
  GOV --> SCHED["Lease scheduler<br/>active / job / warm, TTL, admission, hot-set"]
  SCHED --> AD["Адаптеры движков"]
  AD --> LS["llama-swap :8081<br/>llama.cpp + Fermion-runner"]
  AD --> OL["Ollama :11434"]
  AD --> LMS["LM Studio :1234"]
```

- **Governor** — единственный владелец резидентности, памяти, placement и TTL. Целевой рантайм — Python; состояние и журналы — `~/.dsh/local-llm/`.
- **HTTP `/v1`** (OpenAI-совместимый) отдаёт только локальный chat с `expose_to_dsh`; decision, embedding и rerank доступны только через сокет.
- **Unix-сокет** `~/.dsh/local-llm/daemon.sock` (`0600`, каталог `0700`): legacy-операции, аренды, status и admin.
- **Lease scheduler** — очередь, RAM и Metal, горячие наборы, защита `active`/`job`, TTL; таймеры движков — только страховка.
- **Каталог и роли** — реестр `engine|id` и одна карта ролей у governor; клиент передаёт роль, а не модель.
- **Адаптеры** — llama-swap (llama.cpp + Fermion-runner), Ollama, LM Studio. Qwen4 bake-off выполнен: рекомендован **E1b** (GSQ-RCO IQ3_XXS + Strata-Metal, 262 144); AP-08 ожидает решения, E1b в DSH не экспонирован. Strata-Metal/LiteRT-LM — gated-кандидаты; экспозиция в DSH, MLX, нативный Fermion и rerank — gated M8.

## Данные

| Данные | Где | Владелец |
|---|---|---|
| Состояние, ledger аренд, журнал | `~/.dsh/local-llm/` (`0700`) | governor |
| Сокет `daemon.sock`, сокет и admin-токен | `~/.dsh/local-llm/` (`0600`) | governor |
| chat-токен DSH | DSH credential store | DSH; governor проверяет |
| Реестр ролей и движков | целевой `config/local-models.json` (в репозитории его пока нет) | человек; governor читает |
| Исторические замеры | `bench/` | репозиторий; governor их не читает |
| Веса и кэши моделей | вне репозитория (`.gitignore`) | движки и человек |

Тела запросов, изображения, заголовки, токены и промпты в журнал не пишутся. Формат ledger и JSONL — предмет реализации M1–M2; сейчас описаны только инварианты в [главе 02](local-llm/02-architecture.md).

## Почему так

- **Один владелец.** Резидентность, память, placement, TTL и допуск принадлежат governor; второй планировщик запрещён. DSH и плагин — тонкие клиенты. Альтернатива с планированием в каждом клиенте даёт гонки за память и OOM.
- **Один `local-hub`.** DSH видит единственный локальный chat-провайдер; облака остаются отдельными. Decision и embedding не попадают в каталог DSH, чтобы не смешивать роли.
- **Допуск fail-closed.** `usable = min(RAM − non_llm_base − ram_margin, Metal − metal_margin)`; одна тяжёлая модель. E1-H откалибровал `metal_margin = 0,5 GiB` → `usable_metal` 17,26 GiB (E1b 16,88 и Flint 16,90 входят по планированию; Muse 17,3 — calibration exception; E1a′ 11,50); новые конфигурации >17,26 GiB — fail-closed. Замер обязателен; откат к margin 1,0 при OOM/guard-стопе/footprint >17,26. Изменение чисел допуска — только по evidence и явному решению.
- **Аренды, а не `keep_alive`.** `active` не прерывается в периметре governor; `job` может быть приостановлен только opt-in и авто-восстанавливается; `warm` вытесняется по TTL и давлению. Внешний прямой вызов llama-swap `:8081` может вытеснить модель, пока порт не изолирован по выбору пользователя (A-11, решено).
- **Субагенты (A-11).** По умолчанию субагент использует ту же модель, что parent (несколько потоков на одной модели); override субагента разрешён как исключение, например cloud parent + local subagents.
- **Резерв sidecar — настройка потребителя (A-04a).** Default — оппортунистически; резерв измеренного минимума sidecar (decision/embedding/память) можно включить конкретному потребителю; при нехватке выбор BUSY / меньше ctx / гибрид — за пользователем.
- **Чужие загрузки не убиваются.** Governor показывает foreign и считает его в доступной памяти, но не выгружает.
- **Безопасность по умолчанию.** Только loopback и Unix-сокет; раздельные chat/admin-токены; чужой Origin и не-loopback отклоняются; лимит JSON 2 MiB.
- **DSH-часть — отдельное свидетельство.** Целевой provider-row `local-hub` (`api: openai-completions`, `apiKeyEnv: LOCAL_HUB_CHAT_TOKEN`), таймауты и SSE-heartbeat 30–60 с до первого чанка. Пока T-04a не закрыт, DSH-совместимость считается непроверенной.

## Сейчас не реализовано

Нет governor, плагина, сокета, HTTP `/v1`, адаптеров, UI, тестов кода и установщика. Нет версии и манифеста; `version-tag.yml` появится вместе с ними. Qwen4 bake-off выполнен 2026-12-29: E1b — единственная конфигурация, прошедшая все гейты (Quality 96.61, Speed 74.65, verified 262 144, peak 16.88 GiB, Total 84.98); рекомендация lead, AP-08 ожидает решения пользователя. Сырые артефакты прогонов в репозиторий не входят. Решения — в [журнале решений](decision-log.md), дорожная карта — в [главе 04](local-llm/04-roadmap.md).
