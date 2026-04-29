"""DuckDuckGo联网搜索封装"""

from duckduckgo_search import DDGS

from doc_agent.logger import get_logger

logger = get_logger("doc_agent.app")


def web_search(query: str, max_results: int = 5) -> str:
    """
    执行DuckDuckGo搜索，返回格式化的搜索结果文本。
    搜索失败不会抛异常，返回空字符串。
    """
    logger.info("搜索查询: %s", query)
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))

        if not results:
            logger.info("搜索结果: 0条")
            return ""

        logger.info("搜索结果: %d条", len(results))
        logger.debug("搜索结果详情: %s", results)

        # 格式化为文本
        lines = []
        for i, r in enumerate(results, 1):
            title = r.get("title", "")
            body = r.get("body", "")
            href = r.get("href", "")
            lines.append(f"[{i}] {title}\n    {body}\n    来源: {href}")

        return "\n\n".join(lines)

    except Exception as e:
        logger.error("搜索失败: %s: %s", type(e).__name__, e)
        return ""
