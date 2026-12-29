# dsh-myLocalGovernor

面向 macOS 上 DSH 的 governor-first 本地 LLM 运行时：由单一所有者管理模型驻留、内存、放置、租约与 TTL。

[![ci](https://github.com/ShelMX/dsh-myLocalGovernor/actions/workflows/ci.yml/badge.svg)](https://github.com/ShelMX/dsh-myLocalGovernor/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/release/ShelMX/dsh-myLocalGovernor)](https://github.com/ShelMX/dsh-myLocalGovernor/releases)
[![license](https://img.shields.io/badge/license-MIT%20%2F%20CC%20BY%204.0-blue)](LICENSE)

[Русский](README.md) · [English](README.en.md) · 中文

**目录：** [状态与平台](#状态与平台) · [功能](#功能) · [架构图](#架构图) · [安装](#安装) · [配置](#配置) · [依赖](#依赖) · [安全](#安全) · [开发](#开发) · [发布](#发布) · [限制](#限制) · [许可证](#许可证)

> **注意：这不是可运行的软件。** 本仓库包含 M0 阶段的计划 v1.1（用户于 2026-12-29 批准）、协议、研究与测试集。governor 代码、插件、安装器与测试尚未编写；除特别说明外，下文描述的都是目标行为。

## 状态与平台

| 参数 | 值 |
|---|---|
| 状态 | 计划 / M0；计划 v1.1 已于 2026-12-29 由用户批准；尚无可用软件 |
| 操作系统 | macOS 14+（Apple Silicon）；目标参考为 24 GB 统一内存；文档检查在 macOS 26.5.2 上运行 |
| DSH | Desktop 0.4.0-rc.1（目标版本；M0 阶段不需要 DSH） |
| 运行时 | Python 3.12（计划；文档检查在 Python 3.11+ 上运行） |
| 数据 | 状态位于 `~/.dsh/local-llm/`；引擎为 llama-swap、Ollama 与 LM Studio；云提供商不在此范围内 |
| 端口 | 仅 `127.0.0.1`：governor 8790（开发）/ 8080（切换后），llama-swap 8081，Ollama 11434，LM Studio 1234 |
| 版本 | 尚无清单；版本号、标签与 `version-tag.yml` 仅在首次所有者验收后出现 |
| Qwen4 bake-off | 2026-12-29 完成：推荐 E1b（GSQ-RCO IQ3_XXS + Strata-Metal，262 144；Quality 96.61，Total 84.98）；AP-08 尚待决定；未在 DSH 中暴露 |

## 功能

以下是计划中的目标行为；在 M0 阶段，这些条目均未实现，也未验证：

| 功能 | 作用 | 限制 |
|---|---|---|
| DSH 中唯一的 `local-hub` | DSH 只看到一个本地 chat 提供商；只有带 `expose_to_dsh` 的模型进入目录 | 云提供商、decision 与 embedding 不进入 `local-hub` |
| `active` / `job` / `warm` 租约 | TTL、续租、幂等、`acquire_set`；仅对显式启用的 `job` 抢占；`suspended` 自动恢复 | 在 governor 范围内不中断 `active` |
| 内存准入 | `usable = min(RAM − base − margin, Metal − margin)`；一次只允许一个重型模型；加载后将预测与实际值对比 | 未测量的配置默认拒绝（fail-closed） |
| 角色与热集合 | 客户端请求角色；governor 选择模型、引擎与放置；回退时返回 `selected_model` | 热集合预留受保护，其余 `warm` 可被驱逐 |
| API 类型 | chat 走 HTTP `/v1`；decision、embedding 与 rerank 走 Unix socket | decision 与 embedding 不暴露给 DSH |
| 引擎适配器 | llama-swap（llama.cpp 与 Fermion-runner）、Ollama、LM Studio | Qwen4：推荐 E1b（Strata-Metal），AP-08 尚待决定；在 DSH 中暴露、MLX、原生 Fermion 与 rerank 属于 M8 门控 |
| 默认安全 | 仅 loopback 与 Unix socket；状态目录 `0700`，socket 与 admin 令牌 `0600`；chat/admin 令牌分离；JSON ≤ 2 MiB | 请求体、图像、请求头与密钥不会写入日志 |
| 可观测性 | `/health`、`/status`，记录租约与使用者的 JSONL 日志 | 不含请求体与令牌值 |
| 无停机迁移 | 旧 bridge 存活时进行两阶段切换；回滚只移除自己插入的条目 | 不会杀死外部客户端；外部加载仅展示 |

## 架构图

不适用：目前没有界面，也没有已实现的架构图。目标架构与数据流图见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)，细节见 [第 02 章](docs/local-llm/02-architecture.md)。

## 安装

不适用，因为产品处于计划/M0 阶段，尚不可安装：没有插件、服务、安装器或清单。`install.sh` 与安装检查最早在 M7 出现。

检查仓库本身（文档与密钥）：

```bash
git clone https://github.com/ShelMX/dsh-myLocalGovernor.git
cd dsh-myLocalGovernor
bash scripts/verify.sh   # 期望输出：verify: OK
```

给代理的完整协议见 [`AGENTS.md`](AGENTS.md)；目标参数见 [`docs/CONFIG.md`](docs/CONFIG.md)。

## 配置

以下是计划中的目标值；仓库中尚无配置文件。完整列表见 [`docs/CONFIG.md`](docs/CONFIG.md)。

| 参数 | 默认值（计划） | 含义 |
|---|---|---|
| governor HTTP | `127.0.0.1:8790`（开发），`127.0.0.1:8080`（切换后的生产） | 仅用于本地 chat 的 OpenAI 兼容 `/v1` |
| `llama-swap` | `127.0.0.1:8081` | 现有 llama.cpp/Fermion 引擎；governor 将其用作适配器 |
| `Ollama` / `LM Studio` | `127.0.0.1:11434` / `127.0.0.1:1234` | 附加引擎；必须使用 loopback |
| `metal_margin` / `ram_margin` | 1 GiB / 2 GiB | 准入的初始默认值；校准需要单独决定 |
| `state_dir` | `~/.dsh/local-llm/` | `daemon.sock`、账本与日志；权限 `0700` |
| `engine_ttl` | 900 秒 | M7 之前 llama-swap 引擎的 TTL；租约 TTL 归 governor 管理 |
| `LOCAL_HUB_CHAT_TOKEN` | 来自 DSH credential store 的值 | chat 令牌；不写入仓库或 home patch |
| `json_body_limit` | 2 MiB | 请求体上限；图像遵循尚未决定的 A/B 方案 |

## 依赖

计划阶段不适用：没有依赖清单，也没有可安装的产品。目标环境依赖 DSH Desktop 0.4.0-rc.1、Python 3.12、llama.cpp/llama-swap、Ollama 与 LM Studio；它们的角色与限制见 [第 03 章](docs/local-llm/03-engines-models.md)。新增依赖时记录最小已验证版本与许可证；产品不接受 AGPL 包。

## 安全

- 仓库中没有密钥；CI 运行 `scripts/repo_secret_scan.py`，一旦匹配即失败。
- 目标环境只监听 loopback 与 Unix socket；不对外开放端口。
- 状态目录 `~/.dsh/local-llm/` 权限为 `0700`；socket 与 admin 令牌为 `0600`；chat 令牌存放在 DSH credential store。
- chat 与 admin 令牌分离；无令牌、Origin 不匹配或非 loopback 的请求会被拒绝。
- 请求体、图像、请求头、令牌与提示词不会进入日志或账本。
- 不会杀死外部进程与加载；governor 将它们显示为 foreign。
- 漏洞请通过 GitHub 私有 security advisory 报告，不要提交公开 issue：见 [`SECURITY.md`](SECURITY.md)。

## 开发

```bash
python3 scripts/repo_secret_scan.py .   # OK: секретов не найдено
python3 scripts/check_docs.py .         # OK: docs checks passed
python3 scripts/qwen4_suite_check.py     # 套件检查：32 个任务
bash scripts/verify.sh                  # 以上全部：verify: OK
```

CI — [`.github/workflows/ci.yml`](.github/workflows/ci.yml)：密钥扫描、内部名称扫描、文档检查（必需文件、链接、计划块标记、语言切换）。发布前的门禁是仓库格式标准清单（§9，内部工作区文档）。代理操作流程见 [`AGENTS.md`](AGENTS.md)；文档地图见 [`docs/README.md`](docs/README.md)。Qwen4 bake-off 已完成：报告、verifier 备忘录与 runbook 见 `docs/`；推荐 E1b，AP-08 尚待决定；原始产物不入库。

## 发布

[`CHANGELOG.md`](CHANGELOG.md) 与 [Releases](https://github.com/ShelMX/dsh-myLocalGovernor/releases)。

尚无发布与标签：版本号、标签与 GitHub Release 仅在首次所有者验收后出现。在此之前，改动累积在 `[Unreleased]`。

## 限制

- 不是可运行的软件：产品尚未实现；仓库中只有文档、协议、测试集、harness 与 Qwen4 bake-off 报告，以及文档检查；没有安装器、插件或守护进程。
- 计划中的内存与速度数字是估算或个别历史观测，文中已标注；bake-off 实测结果见报告，AP-08 尚待决定。
- 目标平台是 24 GB Apple Silicon 上的 macOS 14+；Linux、Windows 与其他内存容量均未验证。
- 外部客户端（包括直接调用 llama-swap `:8081`）可以驱逐模型；`active` 保证仅适用于 governor 范围之内。
- 在 24 GB 上不承诺 1M 上下文、同时运行两个重型模型或未测量的热集合；未测量的配置在校准前一律拒绝。
- Strata-Metal/LiteRT-LM 在 DSH 中暴露、MLX、原生 Fermion 与 rerank 需要单独的 M8 决定；ComfyUI/diffusion 不在范围内。

## 许可证

MIT（代码）/ [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)（文档）。
全文见 [`LICENSE`](LICENSE)。
