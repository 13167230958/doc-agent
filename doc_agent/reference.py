"""参考资料管理：加载、摘要生成、关键词检索"""

import re
from pathlib import Path
from dataclasses import dataclass, field

from docx import Document as DocxDocument

from doc_agent.logger import get_logger

logger = get_logger("doc_agent.app")


@dataclass
class RefSection:
    """参考文档的一个章节"""
    title: str
    content: str
    level: int = 0


@dataclass
class ReferenceDoc:
    """一个参考文档"""
    name: str
    file_path: str
    full_text: str
    sections: list[RefSection] = field(default_factory=list)
    summary: str = ""


@dataclass
class TemplateDoc:
    """模板文档"""
    name: str
    file_path: str
    full_content: str  # 完整模板内容（含结构和示例）
    skeleton: str  # 仅标题骨架


class ReferenceManager:
    def __init__(self):
        self.references: dict[str, ReferenceDoc] = {}
        self.template: TemplateDoc | None = None

    # ===== 参考文档管理 =====

    def add_reference(self, file_path: str) -> ReferenceDoc:
        """加载并解析参考文档"""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        ext = path.suffix.lower()
        if ext == ".docx":
            text, sections = self._parse_docx(path)
        elif ext in (".md", ".txt"):
            text, sections = self._parse_text(path)
        else:
            raise ValueError(f"不支持的文件格式: {ext}（支持 .docx / .md / .txt）")

        name = path.stem
        ref = ReferenceDoc(
            name=name,
            file_path=str(path.absolute()),
            full_text=text,
            sections=sections,
        )
        self.references[name] = ref

        logger.info(
            "加载参考文档: %s, 解析为%d个章节, %d字",
            file_path, len(sections), len(text),
        )
        logger.debug("参考文档全文: %s", text[:2000])
        return ref

    def remove_reference(self, name: str) -> bool:
        """移除参考文档"""
        if name in self.references:
            del self.references[name]
            logger.info("移除参考文档: %s", name)
            return True
        return False

    def list_references(self) -> list[str]:
        """列出所有参考文档名称"""
        return list(self.references.keys())

    def set_summary(self, name: str, summary: str) -> None:
        """设置参考文档的摘要（由LLM生成后调用）"""
        if name in self.references:
            self.references[name].summary = summary
            logger.info("生成摘要: %s, 摘要长度%d字", name, len(summary))
            logger.debug("摘要内容: %s", summary)

    def get_all_summaries(self) -> str:
        """获取所有参考文档的摘要，用于注入prompt"""
        parts = []
        for name, ref in self.references.items():
            if ref.summary:
                parts.append(f"### 参考文档：{name}\n{ref.summary}")
        return "\n\n".join(parts)

    def search_sections(self, keywords: list[str], max_results: int = 3) -> str:
        """按关键词在参考文档中检索相关章节原文"""
        if not keywords or not self.references:
            return ""

        logger.info("关键词检索: 关键词=%s", keywords)

        scored_sections: list[tuple[float, str, str]] = []

        for ref_name, ref in self.references.items():
            for section in ref.sections:
                score = 0.0
                for kw in keywords:
                    kw_lower = kw.lower()
                    # 标题匹配权重更高
                    if kw_lower in section.title.lower():
                        score += 3.0
                    # 内容匹配
                    count = section.content.lower().count(kw_lower)
                    score += min(count, 5) * 0.5

                if score > 0:
                    scored_sections.append((score, ref_name, f"**[{ref_name}] {section.title}**\n{section.content}"))

        # 按得分排序，取top-N
        scored_sections.sort(key=lambda x: x[0], reverse=True)
        top = scored_sections[:max_results]

        if top:
            matched = [f"{ref_name}:{s[:50]}" for _, ref_name, s in top]
            logger.info("关键词检索: 匹配章节=%s", matched)

        return "\n\n---\n\n".join(item[2] for item in top)

    # ===== 模板管理 =====

    def set_template(self, file_path: str) -> TemplateDoc:
        """设置文档模板"""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        ext = path.suffix.lower()
        if ext == ".docx":
            full_content, sections = self._parse_docx(path)
        elif ext in (".md", ".txt"):
            full_content, sections = self._parse_text(path)
        else:
            raise ValueError(f"不支持的文件格式: {ext}")

        # 提取标题骨架
        skeleton_lines = []
        for s in sections:
            prefix = "#" * max(s.level, 1)
            skeleton_lines.append(f"{prefix} {s.title}")

        self.template = TemplateDoc(
            name=path.stem,
            file_path=str(path.absolute()),
            full_content=full_content,
            skeleton="\n".join(skeleton_lines),
        )

        logger.info("设置模板: %s", file_path)
        return self.template

    def clear_template(self) -> None:
        """清除模板"""
        self.template = None
        logger.info("清除模板")

    # ===== 文件解析 =====

    def _parse_docx(self, path: Path) -> tuple[str, list[RefSection]]:
        """解析.docx文件，提取文本和章节结构"""
        try:
            doc = DocxDocument(str(path))
        except Exception as e:
            # 捕获 docx 文件解析错误，提供更友好的错误信息
            error_msg = str(e)
            if "NULL" in error_msg or "archive" in error_msg.lower():
                raise ValueError(f"无法解析文档 {path.name}：文件格式可能已损坏或不兼容。请尝试用 Word 打开后另存为新的 .docx 文件。") from e
            else:
                raise ValueError(f"无法解析文档 {path.name}: {error_msg}") from e
        sections: list[RefSection] = []
        full_lines: list[str] = []
        current_title = ""
        current_level = 0
        current_content_lines: list[str] = []

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            style_name = (para.style.name or "").lower()

            # 检测标题样式
            heading_level = 0
            if "heading" in style_name:
                # 提取标题级别，如 "Heading 1" -> 1
                for ch in style_name:
                    if ch.isdigit():
                        heading_level = int(ch)
                        break
                if heading_level == 0:
                    heading_level = 1

            if heading_level > 0:
                # 保存前一个章节
                if current_title:
                    sections.append(RefSection(
                        title=current_title,
                        content="\n".join(current_content_lines),
                        level=current_level,
                    ))
                current_title = text
                current_level = heading_level
                current_content_lines = []
                full_lines.append(f"{'#' * heading_level} {text}")
            else:
                current_content_lines.append(text)
                full_lines.append(text)

        # 保存最后一个章节
        if current_title:
            sections.append(RefSection(
                title=current_title,
                content="\n".join(current_content_lines),
                level=current_level,
            ))

        # 如果没有检测到任何标题，把整个文档作为一个section
        full_text = "\n\n".join(full_lines)
        if not sections:
            sections.append(RefSection(title=path.stem, content=full_text, level=1))

        return full_text, sections

    def _parse_text(self, path: Path) -> tuple[str, list[RefSection]]:
        """解析.md/.txt文件"""
        text = path.read_text(encoding="utf-8")
        sections: list[RefSection] = []
        current_title = ""
        current_level = 0
        current_lines: list[str] = []

        for line in text.split("\n"):
            heading_match = re.match(r"^(#{1,6})\s+(.+)$", line)
            if heading_match:
                # 保存前一个章节
                if current_title:
                    sections.append(RefSection(
                        title=current_title,
                        content="\n".join(current_lines),
                        level=current_level,
                    ))
                current_level = len(heading_match.group(1))
                current_title = heading_match.group(2).strip()
                current_lines = []
            else:
                current_lines.append(line)

        # 保存最后一个章节
        if current_title:
            sections.append(RefSection(
                title=current_title,
                content="\n".join(current_lines),
                level=current_level,
            ))

        if not sections:
            sections.append(RefSection(title=path.stem, content=text, level=1))

        return text, sections
