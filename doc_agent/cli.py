"""交互式REPL主循环 + 命令分发"""

import json
import sys
import re

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from doc_agent.config import AppConfig, load_config, _mask_api_key
from doc_agent.logger import setup_logging, get_logger
from doc_agent.llm import LLMClient
from doc_agent.search import web_search
from doc_agent.document import DocumentManager
from doc_agent.converter import convert_md_to_docx
from doc_agent.reference import ReferenceManager
from doc_agent import prompts

logger = get_logger("doc_agent.app")
console = Console()


class DocAgent:
    def __init__(self, config: AppConfig):
        self.config = config
        self.llm = LLMClient(config)
        self.doc = DocumentManager(config.output.directory)
        self.ref_mgr = ReferenceManager()
        self.search_enabled = config.search.enabled
        self.max_search_results = config.search.max_results

    def run(self) -> None:
        """启动交互式主循环"""
        self._print_banner()
        logger.info("doc-agent启动, model=%s, search=%s", self.config.llm.model, self.search_enabled)

        while True:
            try:
                user_input = input("\n> ").strip()
                if not user_input:
                    continue

                logger.info("用户输入: %s", user_input)

                if user_input.startswith("/"):
                    self._handle_command(user_input)
                else:
                    self._handle_requirement(user_input)

            except KeyboardInterrupt:
                console.print("\n[yellow]程序已终止[/yellow]")
                logger.info("用户通过Ctrl+C终止程序")
                break
            except EOFError:
                break

    def _print_banner(self) -> None:
        """打印欢迎横幅"""
        banner = (
            f"[bold]doc-agent v0.1[/bold]\n"
            f"Model: {self.config.llm.model} @ {self.config.llm.base_url}\n"
            f"Search: {'ON' if self.search_enabled else 'OFF'}    "
            f"Output: {self.config.output.directory}\n\n"
            f"输入需求生成文档，输入 /help 查看所有命令"
        )
        console.print(Panel(banner, title="doc-agent", border_style="blue"))

    # ===== 命令分发 =====

    def _handle_command(self, raw: str) -> None:
        """解析并分发命令"""
        parts = raw.split(maxsplit=1)
        cmd = parts[0].lower()
        args = parts[1].strip() if len(parts) > 1 else ""

        logger.info("命令识别: %s %s", cmd, args)

        try:
            if cmd == "/doc":
                self._cmd_doc()
            elif cmd == "/new":
                self._cmd_new()
            elif cmd == "/load":
                self._cmd_load(args)
            elif cmd == "/show":
                self._cmd_show()
            elif cmd == "/outline":
                self._cmd_outline()
            elif cmd == "/search":
                self._cmd_search(args)
            elif cmd == "/ref":
                self._cmd_ref(args)
            elif cmd == "/template":
                self._cmd_template(args)
            elif cmd == "/help":
                self._cmd_help()
            elif cmd in ("/exit", "/quit"):
                console.print("[dim]再见！[/dim]")
                logger.info("用户退出")
                sys.exit(0)
            else:
                console.print(f"[yellow]未知命令: {cmd}，输入 /help 查看帮助[/yellow]")
        except Exception as e:
            console.print(f"[red]命令执行出错: {e}[/red]")
            logger.error("命令执行异常: %s: %s", type(e).__name__, e)

    def _cmd_doc(self) -> None:
        """导出为DOCX"""
        if not self.doc.has_document():
            console.print("[yellow]没有活动文档，请先生成文档[/yellow]")
            return
        docx_path = convert_md_to_docx(self.doc.get_path())
        console.print(f"[green]已导出: {docx_path}[/green]")

    def _cmd_new(self) -> None:
        """开始新文档会话"""
        self.doc = DocumentManager(self.config.output.directory)
        console.print("[green]已开始新会话，之前的文档已保留在磁盘上[/green]")
        logger.info("用户开始新文档会话")

    def _cmd_load(self, args: str) -> None:
        """加载已有的md文档"""
        if args:
            # 直接指定文件路径
            try:
                self.doc.load_from_file(args)
                outline = self.doc.get_outline()
                console.print(f"[green]已加载: {self.doc.get_path()} ({self.doc.get_word_count()}字, {len(self.doc.sections)}个章节)[/green]")
                if outline:
                    console.print(f"[dim]{outline}[/dim]")
            except Exception as e:
                console.print(f"[red]加载失败: {e}[/red]")
        else:
            # 列出output目录中的md文件供选择
            files = self.doc.list_output_files()
            if not files:
                console.print("[yellow]output目录中没有md文件[/yellow]")
                return

            console.print("[bold]可加载的文档：[/bold]")
            for i, f in enumerate(files):
                size = f.stat().st_size
                from datetime import datetime
                mtime = datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                console.print(f"  [cyan]{i + 1}[/cyan]. {f.name}  ({size}字节, {mtime})")

            console.print("\n[dim]输入编号选择，或输入文件路径直接加载[/dim]")
            try:
                choice = input("选择> ").strip()
                if not choice:
                    return
                # 判断是编号还是路径
                if choice.isdigit():
                    idx = int(choice) - 1
                    if 0 <= idx < len(files):
                        self.doc.load_from_file(str(files[idx]))
                        outline = self.doc.get_outline()
                        console.print(f"[green]已加载: {self.doc.get_path()} ({self.doc.get_word_count()}字, {len(self.doc.sections)}个章节)[/green]")
                        if outline:
                            console.print(f"[dim]{outline}[/dim]")
                    else:
                        console.print("[yellow]无效编号[/yellow]")
                else:
                    self.doc.load_from_file(choice)
                    outline = self.doc.get_outline()
                    console.print(f"[green]已加载: {self.doc.get_path()} ({self.doc.get_word_count()}字, {len(self.doc.sections)}个章节)[/green]")
                    if outline:
                        console.print(f"[dim]{outline}[/dim]")
            except (KeyboardInterrupt, EOFError):
                console.print("[dim]取消加载[/dim]")

    def _cmd_show(self) -> None:
        """在终端显示当前文档"""
        if not self.doc.has_document():
            console.print("[yellow]没有活动文档[/yellow]")
            return
        content = self.doc.load()
        console.print(Markdown(content))

    def _cmd_outline(self) -> None:
        """显示文档大纲"""
        if not self.doc.has_document():
            console.print("[yellow]没有活动文档[/yellow]")
            return
        self.doc.load()
        outline = self.doc.get_outline()
        if outline:
            console.print(Panel(outline, title="文档大纲", border_style="cyan"))
        else:
            console.print("[yellow]文档没有标题结构[/yellow]")

    def _cmd_search(self, args: str) -> None:
        """开关联网搜索"""
        if args.lower() == "on":
            self.search_enabled = True
            console.print("[green]联网搜索已开启[/green]")
            logger.info("联网搜索: 开启")
        elif args.lower() == "off":
            self.search_enabled = False
            console.print("[green]联网搜索已关闭[/green]")
            logger.info("联网搜索: 关闭")
        else:
            status = "开启" if self.search_enabled else "关闭"
            console.print(f"当前搜索状态: {status}  (使用 /search on 或 /search off)")

    def _cmd_ref(self, args: str) -> None:
        """管理参考文档"""
        parts = args.split(maxsplit=1)
        sub = parts[0].lower() if parts else ""
        sub_args = parts[1].strip() if len(parts) > 1 else ""

        if sub == "add" and sub_args:
            try:
                ref = self.ref_mgr.add_reference(sub_args)
                console.print(f"[green]已加载参考文档: {ref.name} ({len(ref.sections)}个章节)[/green]")
                # 生成摘要
                console.print("[dim]正在生成文档摘要...[/dim]")
                msgs = prompts.build_summarize_prompt(ref.full_text, ref.name)
                summary = self.llm.chat(msgs, call_type="summarize", stream=False)
                self.ref_mgr.set_summary(ref.name, summary)
                console.print(f"[green]摘要生成完成[/green]")
            except Exception as e:
                console.print(f"[red]加载失败: {e}[/red]")

        elif sub == "list":
            refs = self.ref_mgr.list_references()
            if refs:
                for name in refs:
                    ref = self.ref_mgr.references[name]
                    has_summary = "有摘要" if ref.summary else "无摘要"
                    console.print(f"  - {name} ({len(ref.sections)}个章节, {has_summary})")
            else:
                console.print("[dim]没有加载任何参考文档[/dim]")

        elif sub == "remove" and sub_args:
            if self.ref_mgr.remove_reference(sub_args):
                console.print(f"[green]已移除: {sub_args}[/green]")
            else:
                console.print(f"[yellow]未找到: {sub_args}[/yellow]")
        else:
            console.print("用法: /ref add <文件路径> | /ref list | /ref remove <名称>")

    def _cmd_template(self, args: str) -> None:
        """管理模板"""
        if args.lower() == "clear":
            self.ref_mgr.clear_template()
            console.print("[green]模板已清除[/green]")
        elif args:
            try:
                tpl = self.ref_mgr.set_template(args)
                console.print(f"[green]已设置模板: {tpl.name}[/green]")
                console.print(f"[dim]模板结构:\n{tpl.skeleton}[/dim]")
            except Exception as e:
                console.print(f"[red]设置模板失败: {e}[/red]")
        else:
            if self.ref_mgr.template:
                console.print(f"当前模板: {self.ref_mgr.template.name}")
                console.print(f"[dim]{self.ref_mgr.template.skeleton}[/dim]")
            else:
                console.print("[dim]未设置模板 (使用 /template <文件路径> 设置)[/dim]")

    def _cmd_help(self) -> None:
        """显示帮助"""
        help_text = (
            "[bold]命令列表[/bold]\n\n"
            "  (输入文本)        生成新文档 / 修改现有文档\n"
            "  /doc              将当前文档导出为 .docx\n"
            "  /new              开始新文档会话\n"
            "  /load [路径]      加载已有md文档（无参数则列出可选文件）\n"
            "  /show             在终端显示当前文档\n"
            "  /outline          显示文档章节大纲\n"
            "  /search on|off    开启/关闭联网搜索\n"
            "  /ref add <路径>   添加参考文档(.docx/.md/.txt)\n"
            "  /ref list         查看已加载的参考文档\n"
            "  /ref remove <名>  移除参考文档\n"
            "  /template <路径>  设置文档模板\n"
            "  /template clear   清除模板\n"
            "  /help             显示此帮助\n"
            "  /exit             退出程序"
        )
        console.print(Panel(help_text, title="帮助", border_style="green"))

    # ===== 核心：需求处理 =====

    def _handle_requirement(self, user_input: str) -> None:
        """处理用户需求：生成或修改文档"""
        if self.doc.has_document():
            self._refine_document(user_input)
        else:
            self._generate_document(user_input)

    def _generate_document(self, requirement: str) -> None:
        """首次生成文档"""
        logger.info("当前模式: generate")

        # 联网搜索
        search_context = ""
        if self.search_enabled:
            console.print("[dim]正在联网搜索...[/dim]")
            search_context = web_search(requirement[:200], self.max_search_results)
            if search_context:
                console.print(f"[dim]已获取{search_context.count('[')//1}条搜索结果[/dim]")

        # 参考文档摘要
        ref_summaries = self.ref_mgr.get_all_summaries()

        # 构建prompt
        if self.ref_mgr.template:
            messages = prompts.build_generate_with_template_prompt(
                requirement=requirement,
                template_content=self.ref_mgr.template.full_content,
                search_context=search_context,
                ref_summaries=ref_summaries,
            )
        else:
            messages = prompts.build_generate_prompt(
                requirement=requirement,
                search_context=search_context,
                ref_summaries=ref_summaries,
            )

        # 调用LLM
        console.print("[bold cyan]正在生成文档...[/bold cyan]\n")
        response = self.llm.chat(messages, call_type="generate", stream=True)

        if not response.strip():
            console.print("[red]生成失败：模型返回为空[/red]")
            return

        # 清理响应（去除可能的```markdown包裹）
        content = self._clean_markdown_response(response)

        # 从内容提取标题作为文件名
        title = self._extract_title(content) or "document"
        self.doc.new_document(title)
        self.doc.save(content)

        word_count = self.doc.get_word_count()
        console.print(f"\n[green]已保存: {self.doc.get_path()} ({word_count}字)[/green]")
        console.print("[dim]输入修改意见继续完善，或 /doc 导出Word[/dim]")

    def _refine_document(self, user_instruction: str) -> None:
        """修改现有文档（两步法：定位 + 重写）"""
        logger.info("当前模式: refine, 活动文档: %s", self.doc.get_path())

        self.doc.load()
        outline = self.doc.get_outline()

        if not outline or len(self.doc.sections) <= 1:
            # 文档太简单，没有章节结构，直接整体重写
            self._refine_full_rewrite(user_instruction)
            return

        # 步骤1: 定位需要修改的章节
        console.print("[dim]正在分析需要修改的章节...[/dim]")
        locate_messages = prompts.build_locate_prompt(outline, user_instruction)
        locate_response = self.llm.chat(locate_messages, call_type="locate", stream=False)

        # 解析定位结果
        edit_plan = self._parse_locate_response(locate_response)
        if not edit_plan:
            console.print("[yellow]无法定位修改章节，将进行整体重写[/yellow]")
            self._refine_full_rewrite(user_instruction)
            return

        # 联网搜索
        search_context = ""
        if self.search_enabled:
            console.print("[dim]正在联网搜索...[/dim]")
            search_context = web_search(user_instruction[:200], self.max_search_results)

        # 步骤2: 逐章节重写
        for item in edit_plan:
            section_id = item["id"]
            action = item["action"]
            instruction = item["instruction"]

            # 从参考文档中检索相关片段
            keywords = self._extract_keywords(instruction)
            ref_fragments = self.ref_mgr.search_sections(keywords)

            if action == "modify":
                section_content = self.doc.get_section_content(section_id)
                if not section_content:
                    console.print(f"[yellow]章节 {section_id} 未找到，跳过[/yellow]")
                    continue

                console.print(f"[dim]正在修改章节 {section_id}...[/dim]")
                rewrite_messages = prompts.build_rewrite_prompt(
                    section_content=section_content,
                    instruction=instruction,
                    search_context=search_context,
                    ref_fragments=ref_fragments,
                )
                new_content = self.llm.chat(rewrite_messages, call_type="rewrite", stream=True)
                new_content = self._clean_markdown_response(new_content)

                if new_content.strip():
                    self.doc.replace_section(section_id, new_content)

            elif action == "add":
                console.print(f"[dim]正在新增章节（在 {section_id} 之后）...[/dim]")
                # 获取参考章节的标题
                after_title = ""
                for s in self.doc.sections:
                    if s.id == section_id:
                        after_title = s.title
                        break

                new_messages = prompts.build_new_section_prompt(
                    instruction=instruction,
                    after_section_title=after_title,
                    search_context=search_context,
                    ref_fragments=ref_fragments,
                )
                new_content = self.llm.chat(new_messages, call_type="rewrite", stream=True)
                new_content = self._clean_markdown_response(new_content)

                if new_content.strip():
                    self.doc.add_section_after(section_id, new_content)

            elif action == "delete":
                console.print(f"[dim]正在删除章节 {section_id}...[/dim]")
                self.doc.delete_section(section_id)

        word_count = self.doc.get_word_count()
        console.print(f"\n[green]文档已更新: {self.doc.get_path()} ({word_count}字)[/green]")

    def _refine_full_rewrite(self, user_instruction: str) -> None:
        """整体重写文档（文档无章节结构时使用）"""
        current_content = self.doc.markdown_text

        search_context = ""
        if self.search_enabled:
            console.print("[dim]正在联网搜索...[/dim]")
            search_context = web_search(user_instruction[:200], self.max_search_results)

        ref_fragments = ""
        keywords = self._extract_keywords(user_instruction)
        if keywords:
            ref_fragments = self.ref_mgr.search_sections(keywords)

        messages = prompts.build_rewrite_prompt(
            section_content=current_content,
            instruction=user_instruction,
            search_context=search_context,
            ref_fragments=ref_fragments,
        )

        console.print("[bold cyan]正在重新生成文档...[/bold cyan]\n")
        response = self.llm.chat(messages, call_type="rewrite", stream=True)
        content = self._clean_markdown_response(response)

        if content.strip():
            self.doc.save(content)
            word_count = self.doc.get_word_count()
            console.print(f"\n[green]文档已更新: {self.doc.get_path()} ({word_count}字)[/green]")
        else:
            console.print("[red]重写失败：模型返回为空[/red]")

    # ===== 工具方法 =====

    def _parse_locate_response(self, response: str) -> list[dict] | None:
        """解析LLM的章节定位JSON响应"""
        try:
            # 尝试提取JSON
            json_match = re.search(r'\{[\s\S]*\}', response)
            if not json_match:
                logger.error("定位响应中未找到JSON: %s", response[:200])
                return None

            data = json.loads(json_match.group())
            sections = data.get("sections", [])

            if not sections:
                return None

            # 验证格式
            result = []
            for item in sections:
                if "id" in item and "action" in item and "instruction" in item:
                    result.append({
                        "id": str(item["id"]),
                        "action": item["action"],
                        "instruction": item["instruction"],
                    })

            return result if result else None

        except (json.JSONDecodeError, KeyError) as e:
            logger.error("解析定位响应失败: %s, 响应: %s", e, response[:200])
            return None

    def _clean_markdown_response(self, response: str) -> str:
        """清理LLM响应中的markdown代码块包裹"""
        text = response.strip()
        # 去掉开头的```markdown和结尾的```
        if text.startswith("```markdown"):
            text = text[len("```markdown"):].strip()
        elif text.startswith("```md"):
            text = text[len("```md"):].strip()
        elif text.startswith("```"):
            text = text[3:].strip()

        if text.endswith("```"):
            text = text[:-3].strip()

        return text

    def _extract_title(self, content: str) -> str:
        """从Markdown内容中提取第一个标题作为文件名"""
        match = re.search(r'^#\s+(.+)$', content, re.MULTILINE)
        if match:
            return match.group(1).strip()
        # 取前20个字符
        first_line = content.split("\n")[0].strip()
        return first_line[:20] if first_line else ""

    def _extract_keywords(self, text: str) -> list[str]:
        """从文本中提取关键词（简单实现：取长度>=2的中文词或英文词）"""
        # 中文分词简化：按标点和空白切分，取长度>=2的片段
        segments = re.split(r'[，。、；：！？\s,.:;!?\'"()\[\]{}]+', text)
        keywords = [s.strip() for s in segments if len(s.strip()) >= 2]
        return keywords[:10]  # 最多10个


def main(config_path: str | None = None) -> None:
    """主入口函数"""
    config = load_config(config_path)
    setup_logging(config)

    logger.info("加载配置: %s", config_path or "(默认路径)")
    logger.info(
        "LLM配置: base_url=%s, model=%s, api_key=%s",
        config.llm.base_url, config.llm.model, _mask_api_key(config.llm.api_key),
    )

    if not config.llm.api_key:
        console.print("[red]错误: 未配置API Key[/red]")
        console.print("请在 config.yaml 中设置 llm.api_key，或设置环境变量 DOC_AGENT_API_KEY")
        sys.exit(1)

    agent = DocAgent(config)
    agent.run()
