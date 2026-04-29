"""文档状态管理：AST解析、章节切分、合并、渲染回Markdown"""

import re
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field

import mistune

from doc_agent.logger import get_logger

logger = get_logger("doc_agent.app")

# 创建AST解析器
_md_parser = mistune.create_markdown(renderer='ast', plugins=['table', 'strikethrough'])


@dataclass
class Section:
    """文档的一个章节"""
    id: str  # 编号如 "1", "1.1", "2"
    level: int  # 标题级别 1-6
    title: str  # 标题文本
    ast_nodes: list  # 该章节包含的AST节点（含标题节点本身）


class DocumentManager:
    def __init__(self, output_dir: str = "./output"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.current_file: Path | None = None
        self.markdown_text: str = ""
        self.sections: list[Section] = []

    def new_document(self, title: str) -> Path:
        """创建新文档，返回文件路径"""
        safe_name = re.sub(r'[\\/:*?"<>|]', '_', title)[:50].strip('_') or "document"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{safe_name}_{timestamp}.md"
        self.current_file = self.output_dir / filename
        self.markdown_text = ""
        self.sections = []
        logger.info("新建文档: %s", self.current_file)
        return self.current_file

    def save(self, content: str) -> None:
        """保存Markdown内容到文件，并更新内部状态"""
        if self.current_file is None:
            raise RuntimeError("没有活动文档，请先创建文档")

        self.markdown_text = content
        self.current_file.write_text(content, encoding="utf-8")
        self._parse_sections()

        word_count = len(content)
        logger.info("保存文档: %s, %d字", self.current_file, word_count)

    def load(self) -> str:
        """从磁盘重新加载当前文档"""
        if self.current_file is None or not self.current_file.exists():
            raise RuntimeError("没有活动文档")
        self.markdown_text = self.current_file.read_text(encoding="utf-8")
        self._parse_sections()
        return self.markdown_text

    def load_from_file(self, file_path: str) -> str:
        """从指定的md文件加载为当前活动文档"""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")
        if path.suffix.lower() != ".md":
            raise ValueError(f"仅支持加载 .md 文件，当前: {path.suffix}")

        self.current_file = path
        self.markdown_text = path.read_text(encoding="utf-8")
        self._parse_sections()

        logger.info("加载已有文档: %s, %d字, %d个章节", path, len(self.markdown_text), len(self.sections))
        return self.markdown_text

    def list_output_files(self) -> list[Path]:
        """列出output目录下所有md文件，按修改时间倒序"""
        files = list(self.output_dir.glob("*.md"))
        files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return files

    def get_path(self) -> Path | None:
        return self.current_file

    def has_document(self) -> bool:
        return self.current_file is not None and self.current_file.exists()

    def get_word_count(self) -> int:
        return len(self.markdown_text)

    # ===== 章节管理 =====

    def _parse_sections(self) -> None:
        """将当前Markdown解析为AST并切分章节"""
        if not self.markdown_text.strip():
            self.sections = []
            return

        ast_nodes = _md_parser(self.markdown_text)
        self.sections = self._split_sections(ast_nodes)

        logger.info(
            "AST解析完成: %d个节点, %d个章节",
            len(ast_nodes), len(self.sections),
        )
        logger.debug("文档大纲:\n%s", self.get_outline())

    def _split_sections(self, ast_nodes: list) -> list[Section]:
        """按标题边界将AST节点切分为章节列表"""
        sections: list[Section] = []
        # 用于生成层级编号的计数器
        counters: dict[int, int] = {}  # level -> count
        # 前言部分（标题之前的内容）
        preamble_nodes: list = []

        for node in ast_nodes:
            if isinstance(node, dict) and node.get("type") == "heading":
                level = node.get("attrs", {}).get("level", 1)
                title = self._extract_text(node.get("children", []))

                # 更新计数器
                counters[level] = counters.get(level, 0) + 1
                # 重置所有更深层级的计数器
                for lv in list(counters.keys()):
                    if lv > level:
                        del counters[lv]

                # 生成编号
                section_id = self._generate_section_id(level, counters)

                sections.append(Section(
                    id=section_id,
                    level=level,
                    title=title,
                    ast_nodes=[node],
                ))
            else:
                if sections:
                    # 追加到最后一个章节
                    sections[-1].ast_nodes.append(node)
                else:
                    preamble_nodes.append(node)

        # 如果有前言内容（标题之前），作为特殊章节
        if preamble_nodes:
            sections.insert(0, Section(
                id="0",
                level=0,
                title="(前言)",
                ast_nodes=preamble_nodes,
            ))

        return sections

    def _generate_section_id(self, level: int, counters: dict[int, int]) -> str:
        """根据层级计数器生成章节编号，如 1, 1.1, 1.2, 2"""
        parts = []
        for lv in range(1, level + 1):
            parts.append(str(counters.get(lv, 1)))
        return ".".join(parts)

    def _extract_text(self, children: list) -> str:
        """从AST子节点中提取纯文本"""
        texts = []
        for child in children:
            if isinstance(child, dict):
                if "raw" in child:
                    texts.append(child["raw"])
                elif "children" in child:
                    texts.append(self._extract_text(child["children"]))
                elif "text" in child:
                    texts.append(child["text"])
        return "".join(texts)

    def get_outline(self) -> str:
        """获取文档大纲（带编号的标题列表）"""
        lines = []
        for s in self.sections:
            if s.id == "0":
                continue
            indent = "  " * (s.level - 1)
            lines.append(f"{indent}{s.id} {s.title}")
        return "\n".join(lines)

    def get_section_content(self, section_id: str) -> str:
        """获取指定章节的Markdown内容"""
        for s in self.sections:
            if s.id == section_id:
                return self._render_nodes(s.ast_nodes)
        return ""

    def replace_section(self, section_id: str, new_markdown: str) -> None:
        """替换指定章节的内容"""
        new_ast = _md_parser(new_markdown)

        for i, s in enumerate(self.sections):
            if s.id == section_id:
                # 从新AST中提取章节信息
                new_sections = self._split_sections(new_ast)
                if new_sections:
                    # 保持原始编号
                    new_sections[0].id = section_id
                    new_sections[0].level = s.level
                    self.sections[i] = new_sections[0]
                    # 如果新内容包含多个章节（新增了子章节），追加
                    if len(new_sections) > 1:
                        for j, ns in enumerate(new_sections[1:], 1):
                            self.sections.insert(i + j, ns)
                else:
                    # 新内容没有标题，保留原标题，替换内容节点
                    s.ast_nodes = s.ast_nodes[:1] + new_ast  # 保留标题节点

                logger.info("章节替换: 替换章节%s", section_id)
                break

        # 重新生成Markdown并保存
        self._rebuild_and_save()

    def add_section_after(self, after_section_id: str, new_markdown: str) -> None:
        """在指定章节后插入新章节"""
        new_ast = _md_parser(new_markdown)
        new_sections = self._split_sections(new_ast)

        insert_idx = None
        for i, s in enumerate(self.sections):
            if s.id == after_section_id:
                # 找到该章节后的位置（跳过其子章节）
                insert_idx = i + 1
                while insert_idx < len(self.sections) and self.sections[insert_idx].level > s.level:
                    insert_idx += 1
                break

        if insert_idx is not None and new_sections:
            for j, ns in enumerate(new_sections):
                self.sections.insert(insert_idx + j, ns)
            logger.info("新增章节: 在%s后插入%d个章节", after_section_id, len(new_sections))
            self._rebuild_and_save()

    def delete_section(self, section_id: str) -> None:
        """删除指定章节（含其子章节）"""
        delete_start = None
        delete_end = None
        target_level = None

        for i, s in enumerate(self.sections):
            if s.id == section_id:
                delete_start = i
                target_level = s.level
                delete_end = i + 1
                # 包含子章节
                while delete_end < len(self.sections) and self.sections[delete_end].level > target_level:
                    delete_end += 1
                break

        if delete_start is not None:
            deleted = self.sections[delete_start:delete_end]
            del self.sections[delete_start:delete_end]
            logger.info("删除章节: %s（含%d个子章节）", section_id, len(deleted) - 1)
            self._rebuild_and_save()

    def _rebuild_and_save(self) -> None:
        """从sections重新生成Markdown并保存"""
        all_nodes = []
        for s in self.sections:
            all_nodes.extend(s.ast_nodes)

        self.markdown_text = self._render_nodes(all_nodes)
        if self.current_file:
            self.current_file.write_text(self.markdown_text, encoding="utf-8")

        # 重新编号
        self._renumber_sections()

    def _renumber_sections(self) -> None:
        """重新计算章节编号"""
        counters: dict[int, int] = {}
        for s in self.sections:
            if s.id == "0":
                continue
            level = s.level
            counters[level] = counters.get(level, 0) + 1
            for lv in list(counters.keys()):
                if lv > level:
                    del counters[lv]
            s.id = self._generate_section_id(level, counters)

    # ===== AST → Markdown 渲染 =====

    def _render_nodes(self, nodes: list) -> str:
        """将AST节点列表渲染为Markdown文本"""
        parts = []
        for node in nodes:
            rendered = self._render_node(node)
            if rendered:
                parts.append(rendered)
        return "\n\n".join(parts)

    def _render_node(self, node) -> str:
        """渲染单个AST节点为Markdown"""
        if not isinstance(node, dict):
            return str(node) if node else ""

        node_type = node.get("type", "")

        if node_type == "heading":
            level = node.get("attrs", {}).get("level", 1)
            text = self._render_inline(node.get("children", []))
            return f"{'#' * level} {text}"

        elif node_type == "paragraph":
            return self._render_inline(node.get("children", []))

        elif node_type == "block_code":
            info = node.get("attrs", {}).get("info", "") or ""
            raw = node.get("raw", "")
            if not raw and node.get("children"):
                raw = self._render_inline(node["children"])
            return f"```{info}\n{raw}\n```"

        elif node_type == "list":
            return self._render_list(node)

        elif node_type == "table":
            return self._render_table(node)

        elif node_type == "thematic_break":
            return "---"

        elif node_type == "block_quote":
            children = node.get("children", [])
            inner = self._render_nodes(children)
            lines = inner.split("\n")
            return "\n".join(f"> {line}" for line in lines)

        elif node_type == "block_html":
            return node.get("raw", "")

        else:
            # 未知节点类型，尝试渲染子节点
            children = node.get("children", [])
            if children:
                return self._render_nodes(children)
            raw = node.get("raw", "")
            return raw

    def _render_inline(self, children: list) -> str:
        """渲染内联元素为Markdown文本"""
        parts = []
        for child in children:
            if not isinstance(child, dict):
                parts.append(str(child) if child else "")
                continue

            child_type = child.get("type", "")

            if child_type in ("text", "raw_text"):
                parts.append(child.get("raw", child.get("text", "")))

            elif child_type == "strong":
                inner = self._render_inline(child.get("children", []))
                parts.append(f"**{inner}**")

            elif child_type == "emphasis":
                inner = self._render_inline(child.get("children", []))
                parts.append(f"*{inner}*")

            elif child_type == "codespan":
                raw = child.get("raw", child.get("text", ""))
                parts.append(f"`{raw}`")

            elif child_type == "link":
                text = self._render_inline(child.get("children", []))
                url = child.get("attrs", {}).get("url", "")
                parts.append(f"[{text}]({url})")

            elif child_type == "image":
                alt = child.get("attrs", {}).get("alt", "")
                src = child.get("attrs", {}).get("src", "")
                parts.append(f"![{alt}]({src})")

            elif child_type == "linebreak":
                parts.append("  \n")

            elif child_type == "softbreak":
                parts.append("\n")

            elif child_type == "block_code":
                # 有时候inline里嵌套block_code
                parts.append(self._render_node(child))

            else:
                raw = child.get("raw", child.get("text", ""))
                if raw:
                    parts.append(raw)
                elif child.get("children"):
                    parts.append(self._render_inline(child["children"]))

        return "".join(parts)

    def _render_list(self, node: dict) -> str:
        """渲染列表节点"""
        attrs = node.get("attrs", {})
        ordered = attrs.get("ordered", False)
        items = node.get("children", [])
        lines = []

        for i, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            children = item.get("children", [])
            # 列表项可能包含多个子节点（段落、嵌套列表等）
            item_parts = []
            for child in children:
                if isinstance(child, dict) and child.get("type") == "list":
                    # 嵌套列表
                    nested = self._render_list(child)
                    nested_lines = nested.split("\n")
                    item_parts.append("\n".join("  " + l for l in nested_lines))
                elif isinstance(child, dict) and child.get("type") == "paragraph":
                    item_parts.append(self._render_inline(child.get("children", [])))
                else:
                    rendered = self._render_node(child)
                    if rendered:
                        item_parts.append(rendered)

            prefix = f"{i + 1}. " if ordered else "- "
            content = "\n".join(item_parts)
            if content:
                first_line, *rest = content.split("\n")
                lines.append(f"{prefix}{first_line}")
                for r in rest:
                    lines.append(f"  {r}" if r.strip() else "")

        return "\n".join(lines)

    def _render_table(self, node: dict) -> str:
        """渲染表格节点（适配mistune v3 AST结构）"""
        children = node.get("children", [])
        if not children:
            return ""

        rows = []
        for child in children:
            if not isinstance(child, dict):
                continue
            child_type = child.get("type", "")

            if child_type == "table_head":
                # table_head直接包含table_cell（不经过table_row包裹）
                head_cells = []
                for cell_node in child.get("children", []):
                    if isinstance(cell_node, dict) and cell_node.get("type") == "table_cell":
                        head_cells.append(self._render_inline(cell_node.get("children", [])))
                if head_cells:
                    rows.append(head_cells)

            elif child_type == "table_body":
                # table_body > table_row > table_cell
                for row_node in child.get("children", []):
                    if isinstance(row_node, dict) and row_node.get("type") == "table_row":
                        cells = []
                        for cell_node in row_node.get("children", []):
                            if isinstance(cell_node, dict) and cell_node.get("type") == "table_cell":
                                cells.append(self._render_inline(cell_node.get("children", [])))
                        if cells:
                            rows.append(cells)

        if not rows:
            return ""

        # 构建Markdown表格
        lines = []
        # 表头
        lines.append("| " + " | ".join(rows[0]) + " |")
        lines.append("| " + " | ".join("---" for _ in rows[0]) + " |")
        # 数据行
        for row in rows[1:]:
            # 确保列数一致
            while len(row) < len(rows[0]):
                row.append("")
            lines.append("| " + " | ".join(row) + " |")

        return "\n".join(lines)
