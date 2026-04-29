"""提示词模板：生成、定位、重写、摘要四类"""

# ===== 首次生成文档 =====

SYSTEM_GENERATE = """你是一个专业的技术文档撰写专家。请根据用户的需求，生成结构清晰、内容详实的Markdown格式文档。

要求：
1. 使用规范的Markdown语法，包含合适的标题层级
2. **重要：文档标题（项目名称）使用 # 符号，（例如：# 智慧城市建设方案）
3. **重要：除文档标题外，所有章节标题从 ## 开始（二级标题），不要使用 #（一级标题）。层级关系为：## 章节 → ### 子章节 → #### 子子章节**
4. 内容要专业、详实，有条理
5. 适当使用列表、表格等元素增强可读性
6. 只输出Markdown文档内容，不要添加任何额外的说明文字
7. 不要在文档外层包裹```markdown代码块"""

SYSTEM_GENERATE_WITH_TEMPLATE = """你是一个专业的技术文档撰写专家。请严格按照以下模板的章节结构生成文档。

模板结构：
{template_content}

要求：
1. 严格遵循模板的标题层级和章节顺序
2. **重要：文档标题（项目名称）使用 # 符号，（例如：# 智慧城市建设方案）**
3. **重要：除文档标题外，所有章节标题从 ## 开始（二级标题）。层级关系为：## 章节 → ### 子章节 → #### 子子章节**
4. 在每个章节中填充与用户需求相关的专业内容
5. 使用规范的Markdown语法
6. 只输出Markdown文档内容，不要添加任何额外的说明文字
7. 不要在文档外层包裹```markdown代码块"""


def build_generate_prompt(
    requirement: str,
    search_context: str = "",
    ref_summaries: str = "",
) -> list[dict]:
    """构建首次生成文档的messages"""
    messages = [{"role": "system", "content": SYSTEM_GENERATE}]

    user_parts = [f"请根据以下需求撰写文档：\n\n{requirement}"]

    if ref_summaries:
        user_parts.append(f"\n\n## 参考资料\n以下是相关参考文档的摘要，请在写作时参考：\n\n{ref_summaries}")

    if search_context:
        user_parts.append(f"\n\n## 联网搜索结果\n以下是相关的网络搜索结果，可作为写作参考：\n\n{search_context}")

    messages.append({"role": "user", "content": "".join(user_parts)})
    return messages


def build_generate_with_template_prompt(
    requirement: str,
    template_content: str,
    search_context: str = "",
    ref_summaries: str = "",
) -> list[dict]:
    """构建基于模板生成文档的messages"""
    system = SYSTEM_GENERATE_WITH_TEMPLATE.format(template_content=template_content)
    messages = [{"role": "system", "content": system}]

    user_parts = [f"请根据以下需求，按照模板结构撰写文档：\n\n{requirement}"]

    if ref_summaries:
        user_parts.append(f"\n\n## 参考资料\n以下是相关参考文档的摘要，请在写作时参考：\n\n{ref_summaries}")

    if search_context:
        user_parts.append(f"\n\n## 联网搜索结果\n以下是相关的网络搜索结果，可作为写作参考：\n\n{search_context}")

    messages.append({"role": "user", "content": "".join(user_parts)})
    return messages


# ===== 章节定位（修改时第一步）=====

SYSTEM_LOCATE = """你是一个文档编辑助手。根据用户的修改意见，分析需要修改文档的哪些章节。

请返回严格的JSON格式，不要包含任何其他文字：
{
  "sections": [
    {"id": "章节编号", "action": "modify或add或delete", "instruction": "具体的修改指令"}
  ]
}

action说明：
- modify: 修改现有章节内容
- add: 在指定章节后新增章节
- delete: 删除指定章节"""


def build_locate_prompt(outline: str, user_instruction: str) -> list[dict]:
    """构建章节定位的messages"""
    return [
        {"role": "system", "content": SYSTEM_LOCATE},
        {
            "role": "user",
            "content": f"以下是文档的章节大纲：\n\n{outline}\n\n用户的修改意见是：「{user_instruction}」\n\n请分析需要修改哪些章节，返回JSON格式。",
        },
    ]


# ===== 章节重写（修改时第二步）=====

SYSTEM_REWRITE = """你是一个专业的技术文档撰写专家。请根据修改指令，重写指定的文档章节。

要求：
1. 保持与原文档一致的写作风格和格式
2. 只输出修改后的章节内容（包含章节标题）
3. 使用规范的Markdown语法
4. 不要添加任何额外的说明文字
5. 不要在内容外层包裹```markdown代码块"""


def build_rewrite_prompt(
    section_content: str,
    instruction: str,
    search_context: str = "",
    ref_fragments: str = "",
) -> list[dict]:
    """构建章节重写的messages"""
    messages = [{"role": "system", "content": SYSTEM_REWRITE}]

    user_parts = [
        f"以下是需要修改的章节原文：\n\n{section_content}\n\n修改指令：{instruction}"
    ]

    if ref_fragments:
        user_parts.append(f"\n\n## 参考资料原文片段\n请参考以下内容：\n\n{ref_fragments}")

    if search_context:
        user_parts.append(f"\n\n## 联网搜索结果\n可参考以下搜索结果：\n\n{search_context}")

    user_parts.append("\n\n请输出重写后的完整章节内容（包含标题）。")

    messages.append({"role": "user", "content": "".join(user_parts)})
    return messages


def build_new_section_prompt(
    instruction: str,
    after_section_title: str = "",
    search_context: str = "",
    ref_fragments: str = "",
) -> list[dict]:
    """构建新增章节的messages"""
    messages = [{"role": "system", "content": SYSTEM_REWRITE}]

    user_parts = [f"请新增一个章节，要求如下：\n\n{instruction}"]

    if after_section_title:
        user_parts.append(f"\n\n该章节将插入在「{after_section_title}」之后，请保持层级和风格一致。")

    if ref_fragments:
        user_parts.append(f"\n\n## 参考资料原文片段\n请参考以下内容：\n\n{ref_fragments}")

    if search_context:
        user_parts.append(f"\n\n## 联网搜索结果\n可参考以下搜索结果：\n\n{search_context}")

    messages.append({"role": "user", "content": "".join(user_parts)})
    return messages


# ===== 参考文档摘要 =====

SYSTEM_SUMMARIZE = """请为以下文档生成结构化摘要。摘要应包含：
1. 文档主旨（1-2句话）
2. 关键要点（列表形式）
3. 各章节概要（每章1-2句话）

请直接输出摘要内容，不要添加额外说明。"""


def build_summarize_prompt(doc_text: str, doc_name: str) -> list[dict]:
    """构建参考文档摘要的messages"""
    return [
        {"role": "system", "content": SYSTEM_SUMMARIZE},
        {
            "role": "user",
            "content": f"请为文档「{doc_name}」生成摘要：\n\n{doc_text[:8000]}",
        },
    ]
