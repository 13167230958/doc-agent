"""日志系统：双文件日志（app.log + llm.log），支持轮转"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from doc_agent.config import AppConfig

# 全局标记，避免重复初始化
_initialized = False


def setup_logging(config: AppConfig) -> None:
    """初始化日志系统"""
    global _initialized
    if _initialized:
        return
    _initialized = True

    log_dir = Path(config.logging.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    max_bytes = config.logging.max_file_size_mb * 1024 * 1024
    backup_count = config.logging.backup_count
    file_level = getattr(logging, config.logging.file_level.upper(), logging.DEBUG)
    console_level = getattr(logging, config.logging.level.upper(), logging.INFO)

    # 日志格式
    file_fmt = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # --- 根记录器 doc_agent（app.log）---
    app_logger = logging.getLogger("doc_agent")
    app_logger.setLevel(logging.DEBUG)

    # 文件处理器 → app.log
    app_file_handler = RotatingFileHandler(
        log_dir / "app.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    app_file_handler.setLevel(file_level)
    app_file_handler.setFormatter(file_fmt)
    app_logger.addHandler(app_file_handler)

    # --- LLM 专用记录器 doc_agent.llm（llm.log）---
    llm_logger = logging.getLogger("doc_agent.llm")
    llm_logger.setLevel(logging.DEBUG)
    # 阻止LLM日志向上传播到app.log（避免大量prompt/response污染app日志）
    llm_logger.propagate = False

    llm_file_handler = RotatingFileHandler(
        log_dir / "llm.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    llm_file_handler.setLevel(file_level)
    llm_file_handler.setFormatter(file_fmt)
    llm_logger.addHandler(llm_file_handler)


def get_logger(name: str) -> logging.Logger:
    """获取指定模块的logger，name应以doc_agent开头"""
    return logging.getLogger(name)
