# doc-agent 使用指南

AI驱动的Word文档生成工具，通过大模型自动生成、修改Markdown文档并导出为Word。

## 一、环境准备

### 1. 进入项目目录

```bash
cd /path/to/doc-agent
```

### 2. 激活虚拟环境

```bash
# Windows
.venv\Scripts\activate

# Linux/Mac
source .venv/bin/activate
```

### 3. 安装依赖（首次使用）

```bash
pip install -r requirements.txt
```

## 二、配置

编辑 `config.yaml`，填写你的大模型API信息：

```yaml
llm:
  base_url: "https://your-api-url/v1"   # OpenAI兼容API地址
  api_key: "sk-your-key-here"           # API密钥
  model: "your-model-name"              # 模型名称
  temperature: 0.7
  max_tokens: 4096
```

也可以通过环境变量配置（优先级更高）：

```bash
# Windows
set DOC_AGENT_API_KEY=sk-your-key-here
set DOC_AGENT_BASE_URL=https://your-api-url/v1
set DOC_AGENT_MODEL=your-model-name

# Linux/Mac
export DOC_AGENT_API_KEY=sk-your-key-here
export DOC_AGENT_BASE_URL=https://your-api-url/v1
export DOC_AGENT_MODEL=your-model-name
```

## 三、启动程序

```bash
python -m doc_agent
```

启动后会看到欢迎界面，显示当前模型和搜索状态。

## 四、使用流程

### 步骤1：生成文档

直接输入你的需求，例如：

```
> 写一份智慧城市信息化系统三期建设方案，包含项目背景、建设目标、总体架构、实施计划
```

程序会调用大模型流式生成Markdown文档，并自动保存到 `output/` 目录。

### 步骤2：修改文档

对生成的文档不满意的部分，继续输入修改意见：

```
> 在总体架构部分增加数据库分片策略的说明
> 实施计划部分改为分四期实施，每期的时间节点和交付物写详细一些
> 项目背景需要引用国家十四五规划相关政策
```

系统会自动定位需要修改的章节，只重写相关部分，不影响其他章节。

### 步骤3：导出Word文档

满意后，使用 `/doc` 命令导出：

```
> /doc
```

Word文件会保存在与Markdown文件相同的目录下（`output/`）。

## 五、全部命令

| 命令 | 说明 |
|---|---|
| `(直接输入文本)` | 生成新文档或修改现有文档 |
| `/doc` | 将当前Markdown导出为Word(.docx) |
| `/new` | 开始新的文档会话 |
| `/load [路径]` | 加载已有md文档（无参数则列出可选文件） |
| `/show` | 在终端预览当前文档 |
| `/outline` | 查看文档章节大纲 |
| `/search on` | 开启联网搜索（DuckDuckGo） |
| `/search off` | 关闭联网搜索 |
| `/ref add <文件路径>` | 添加参考文档（支持.docx/.md/.txt） |
| `/ref list` | 查看已加载的参考文档列表 |
| `/ref remove <名称>` | 移除参考文档 |
| `/template <文件路径>` | 设置文档模板，按模板结构生成 |
| `/template clear` | 清除模板 |
| `/help` | 显示帮助信息 |
| `/exit` | 退出程序 |

## 六、高级功能

### 加载历史文档

退出程序后重新进入，可以通过 `/load` 命令加载之前生成的文档继续编辑：

```
> /load
```

系统会列出 `output/` 目录中所有md文件（按修改时间倒序），输入编号即可加载。

也可以直接指定文件路径：

```
> /load output/智慧城市建设方案_20250417_143000.md
```

加载后可以继续输入修改意见、使用 `/doc` 导出等操作。

### 联网搜索

开启后，生成或修改文档时会先搜索互联网获取最新信息作为参考：

```
> /search on
> 添加2025年最新的云计算市场数据
```

### 参考文档

加载政策文件、历史方案等作为写作参考：

```
> /ref add D:\docs\一期建设方案.docx
> /ref add D:\docs\国家十四五数字经济规划.docx
> /ref list
```

加载后系统会自动生成摘要，后续生成和修改文档时会参考这些内容。

### 文档模板

按指定模板的结构生成文档：

```
> /template D:\templates\建设方案模板.docx
> 根据XX项目需求写一份建设方案
```

系统会严格按照模板的章节结构来生成内容。

## 七、日志

运行日志保存在 `logs/` 目录下：

- `logs/app.log` — 应用运行日志（操作记录、错误信息）
- `logs/llm.log` — 大模型交互日志（完整的prompt、response、耗时、token用量）

日志可用于调试和回溯文档生成过程。

## 八、项目结构

```
doc-agent/
├── config.yaml           # 配置文件
├── requirements.txt      # 依赖清单
├── doc_agent/            # 源代码
│   ├── __main__.py       # 程序入口
│   ├── cli.py            # 交互主循环
│   ├── config.py         # 配置加载
│   ├── logger.py         # 日志系统
│   ├── llm.py            # 大模型客户端
│   ├── search.py         # 联网搜索
│   ├── prompts.py        # 提示词模板
│   ├── document.py       # 文档AST管理
│   ├── converter.py      # Markdown→Word转换
│   └── reference.py      # 参考资料管理
├── output/               # 生成的文档
└── logs/                 # 运行日志
```
