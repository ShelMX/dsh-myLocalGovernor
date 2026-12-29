# E1-H: калибровка `metal_margin` по evidence (2026-12-29)

**Статус:** внутренняя рекомендация lead'а в рамках E1-H (AP-09 как пользовательский gate снят; решение техническое, не AP). **Связи:** [02-architecture](local-llm/02-architecture.md) `arch.admission` · [qwen4-bakeoff-report](qwen4-bakeoff-report.md) · [flint-262k-plan](flint-262k-plan-2026-12-29.md) · [measurement-protocol](measurement-protocol.md) (A-13…A-21) · guard-summary.

## Что калибруем
`usable = min(RAM_physical − non_llm_base − margin_ram, METAL_limit − margin_metal)`; `metal_margin` стартовал 1,0 GiB при `METAL_limit = 18186.2 MiB (17.76 GiB)` → `usable_metal = 16.76 GiB`. E1-H должен был дать evidence и рекомендацию (без пользовательского gate), чтобы не fail-closed'ить рабочие конфигурации и допустить Flint к 256K.

## Evidence (факт 2026-12-29)
| Конфигурация | Peak footprint (guard, native) | Что было | Вывод |
|---|---|---|---|
| E1b: Qwen4 GSQ IQ3_XXS + Strata t1, 262K | **17288.0 MiB = 16.88 GiB** (main: 1441 сэмпл; probes: 16726 MiB, 766 сэмплов) | 0 стоп-триггеров, pressure ≤2, min available 726.7 MiB, swap +3517.5 MiB; reliability 100; 262K verified | **рабочая конфигурация > 16.76 GiB** — дефолтный margin=1 её бы fail-closed'ил ошибочно |
| Muse Glimmer 1.5 30B, ~262K q8 | ~17.3 GiB [Ф/Г, план/research] | известна рабочей | нижняя граница допустимого ≈17.3 GiB |
| E1a′ (MTP off): Qwen4 IQ2_S + Engram lazy, 262K | 11.50 GiB | quality+warm perf прошли; STOP на 262K-пробах: `memory_pressure=4` ×3, available 356.5 MiB, swap +10.57 GiB | проблема E1a — **RAM/swap/pressure**, не Metal; 11.50 GiB по Metal прошло бы |
| E1c: LiteRT Q3 | 6.24–6.39 GiB | прерван по времени (prefill ~45 tok/s) | по памяти проходит с запасом |

**Оговорка:** guard измеряет `phys_footprint` процессов (unified CPU+GPU footprint), а не системный Metal working set; read-only API системного потребления Metal нет (только бюджет `recommendedMaxWorkingSetSize`). Поэтому калибровка — **эвристика допуска**; реальная защита — правила guard A-13…A-21 (available<384 MiB×3, swap>8 GiB×3, pressure≥4×3, one-heavy) и stop/cleanup.

## Рекомендация
- **`metal_margin = 0.5 GiB`** → `usable_metal = 17.76 − 0.5 = 17.26 GiB` (17676 MiB).
  - Допускает E1b (16.88) и Flint `UD-Q2_K_XL`+q4 KV (16.90) с запасом 0.36 GiB.
  - Muse 17.3 остаётся **calibration exception** (известная рабочая, на 0.04 GiB выше `usable_metal`); не удалять её из допуска.
  - Ниже 0.5 GiB не опускать без измеримого счётчика Metal: это подошло бы к 17.3 («Muse») слишком близко.
- **RAM-сторона без изменений** (margin_ram 2 GiB, non_llm_base, guard): по факту E1b RAM/swap — более тесное место (swap +3.5 GiB, available 727 MiB, pressure 2). Для Flint пороги те же; при срабатывании guard — стоп и лестница контекста (план Flint), без исключений «на веру».
- **Flint:** планировочный допуск 16.90 ≤ 17.26 → E2 может идти после AP-05 без отдельного gate; **замер обязателен**, заявления «256K работает» до него нет; q4 KV — компромисс качества.
- **Применение:** обновить `02-architecture` (пример/допуск), `03-engines` (Flint: калибровка), `04-roadmap`/`decision-log` (запись). Откат: при OOM/guard-стопе/выходе footprint >17.26 на новой конфигурации — вернуть margin=1.0 и fail-closed до нового evidence.

## Что это НЕ делает
- Не меняет прод-конфиг, DSH, launchd, llama-swap; не запускает модели; не скачивает Flint; не решает AP-08 (победитель Qwen — за пользователем).
- Не является измерением Metal: конкретное потребление Metal новой конфигурации по-прежнему проверяется только окном под guard.
