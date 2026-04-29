# doc-agent

> AI 驱动的 Word 文档生成工具，通过大模型对话式生成、修改 Markdown 文档，一键导出为 Word (.docx)。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)

---

## ✨ 核心特性

- **对话式写作**：自然语言描述需求即可生成完整 Markdown 文档，支持流式输出实时查看。
- **智能增量修改**：基于两步法（章节定位 + 局部重写），只重写需要改的章节，不破坏其他内容。
- **Word 导出**：Markdown → `.docx` 一键转换，支持标题、正文、列表、表格、加粗等常见格式。
- **参考资料系统**：加载历史方案、政策文件（`.docx` / `.md` / `.txt`）作为写作参考，自动生成摘要并按关键词检索相关片段。
- **模板化生成**：指定已有 Word 模板，严格按照其章节骨架生成新文档。
- **联网搜索**：可选开启 DuckDuckGo 实时搜索，让生成内容更贴近当下信息。
- **OpenAI 兼容**：支持任意兼容 OpenAI Chat Completions 格式的大模型服务（OpenAI / DeepSeek / 魔搭 / 智谱 / Ollama 等）。

## 📸 快速预览

```text
╭─────────────── doc-agent ───────────────╮
│ doc-agent v0.1                          │
│ Model: gpt-4o-mini @ https://...        │
│ Search: OFF    Output: ./output         │
│ 输入需求生成文档，输入 /help 查看所有命令 │
╰─────────────────────────────────────────╯

> 写一份智慧城市信息化系统建设方案，包含项目背景、总体架构、实施计划

正在生成文档...
# 智慧城市信息化系统建设方案
## 一、项目背景
...

> 实施计划改为分四期实施，每期的时间节点和交付物写详细一些
正在分析需要修改的章节...
正在修改章节 3...

> /doc
已导出: output/智慧城市信息化系统建设方案_20260429_103000.docx
```

## 🚀 快速开始

### 1. 环境要求

- Python 3.10+
- 一个兼容 OpenAI 格式的大模型 API Key

### 2. 克隆并安装

```bash
git clone https://github.com/<your-username>/doc-agent.git
cd doc-agent

python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/Mac
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. 配置

复制配置模板并填入你的 API 信息：

```bash
cp config.yaml.example config.yaml
```

编辑 `config.yaml`：

```yaml
llm:
  base_url: "https://api.openai.com/v1"   # 或其他兼容服务
  api_key: "sk-your-key-here"
  model: "gpt-4o-mini"
```

> 💡 **推荐**：使用环境变量而不是写进配置文件，避免意外泄漏。
>
> ```bash
> # Windows (PowerShell)
> $env:DOC_AGENT_API_KEY = "sk-your-key-here"
> # Linux/Mac
> export DOC_AGENT_API_KEY=sk-your-key-here
> ```

### 4. 运行

```bash
python -m doc_agent
```

## 📖 命令速查

| 命令 | 说明 |
|---|---|
| `(直接输入文本)` | 生成新文档 / 修改现有文档 |
| `/doc` | 将当前文档导出为 `.docx` |
| `/new` | 开始新的文档会话 |
| `/load [路径]` | 加载已有 md 文档（不带参数则列出可选文件） |
| `/show` | 在终端预览当前文档 |
| `/outline` | 查看文档章节大纲 |
| `/search on\|off` | 开启 / 关闭联网搜索 |
| `/ref add <路径>` | 添加参考文档（`.docx` / `.md` / `.txt`） |
| `/ref list` | 查看已加载的参考文档 |
| `/ref remove <名称>` | 移除参考文档 |
| `/template <路径>` | 设置文档模板 |
| `/template clear` | 清除模板 |
| `/help` | 显示帮助 |
| `/exit` | 退出 |

完整使用说明见 [USAGE.md](./USAGE.md)。

## 🏗️ 项目结构

```
doc-agent/
├── config.yaml.example   # 配置模板
├── requirements.txt      # 依赖清单
├── doc_agent/            # 源代码
│   ├── __main__.py       # 程序入口
│   ├── cli.py            # 交互主循环 / 命令分发
│   ├── config.py         # 配置加载
│   ├── logger.py         # 日志系统
│   ├── llm.py            # 大模型客户端
│   ├── search.py         # 联网搜索
│   ├── prompts.py        # 提示词模板
│   ├── document.py       # 文档 AST 管理
│   ├── converter.py      # Markdown → Word
│   └── reference.py      # 参考资料管理
├── output/               # 生成的文档（运行时创建）
└── logs/                 # 运行日志（运行时创建）
```

## 🧠 设计思路

- **文档 AST**：将 Markdown 解析为章节树，每个章节有独立 ID，可被精准替换 / 新增 / 删除，避免全文重写导致的内容漂移。
- **两步法修改**：用户提出修改意见后，先让 LLM 返回 JSON 定位要改的章节，再逐章节重写，大幅降低 token 消耗、提升稳定性。
- **参考资料检索**：参考文档按章节分片 + 摘要，修改时根据关键词召回相关片段喂给模型，兼顾上下文相关性与 token 预算。

详见 [USAGE.md](./USAGE.md)。

## 🤝 贡献

欢迎 Issue 和 Pull Request！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/amazing`)
3. 提交改动 (`git commit -m 'feat: add amazing feature'`)
4. 推送分支 (`git push origin feature/amazing`)
5. 发起 Pull Request

## 📜 许可证

本项目基于 [MIT License](./LICENSE) 开源。

## 🙏 致谢

- [openai-python](https://github.com/openai/openai-python) — OpenAI 官方 SDK
- [python-docx](https://github.com/python-openxml/python-docx) — Word 文档生成
- [mistune](https://github.com/lepture/mistune) — Markdown 解析
- [rich](https://github.com/Textualize/rich) — 终端美化
- [duckduckgo-search](https://github.com/deedy5/duckduckgo_search) — 联网搜索
