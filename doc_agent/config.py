"""配置加载模块：支持YAML配置文件 + 环境变量覆盖"""

import os
from pathlib import Path
from dataclasses import dataclass, field

import yaml


@dataclass
class LLMConfig:
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4o"
    temperature: float = 0.7
    max_tokens: int = 4096


@dataclass
class SearchConfig:
    enabled: bool = False
    max_results: int = 5


@dataclass
class OutputConfig:
    directory: str = "./output"


@dataclass
class LoggingConfig:
    level: str = "INFO"
    file_level: str = "DEBUG"
    log_dir: str = "./logs"
    max_file_size_mb: int = 10
    backup_count: int = 5


@dataclass
class AppConfig:
    llm: LLMConfig = field(default_factory=LLMConfig)
    search: SearchConfig = field(default_factory=SearchConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


def _mask_api_key(key: str) -> str:
    """对api_key进行脱敏处理，仅显示前4位"""
    if not key or len(key) <= 4:
        return "****"
    return key[:4] + "****"


def load_config(config_path: str | None = None) -> AppConfig:
    """加载配置，优先级：环境变量 > YAML文件 > 默认值"""
    config = AppConfig()

    # 确定配置文件路径
    if config_path is None:
        # 从项目根目录查找
        project_root = Path(__file__).parent.parent
        config_path = str(project_root / "config.yaml")

    # 从YAML文件加载
    config_file = Path(config_path)
    if config_file.exists():
        with open(config_file, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}

        # LLM配置
        llm_raw = raw.get("llm", {})
        if llm_raw:
            for key in ("base_url", "api_key", "model"):
                if key in llm_raw and llm_raw[key]:
                    setattr(config.llm, key, str(llm_raw[key]))
            if "temperature" in llm_raw:
                config.llm.temperature = float(llm_raw["temperature"])
            if "max_tokens" in llm_raw:
                config.llm.max_tokens = int(llm_raw["max_tokens"])

        # 搜索配置
        search_raw = raw.get("search", {})
        if search_raw:
            if "enabled" in search_raw:
                config.search.enabled = bool(search_raw["enabled"])
            if "max_results" in search_raw:
                config.search.max_results = int(search_raw["max_results"])

        # 输出配置
        output_raw = raw.get("output", {})
        if output_raw and "directory" in output_raw:
            config.output.directory = str(output_raw["directory"])

        # 日志配置
        logging_raw = raw.get("logging", {})
        if logging_raw:
            for key in ("level", "file_level", "log_dir"):
                if key in logging_raw and logging_raw[key]:
                    setattr(config.logging, key, str(logging_raw[key]))
            if "max_file_size_mb" in logging_raw:
                config.logging.max_file_size_mb = int(logging_raw["max_file_size_mb"])
            if "backup_count" in logging_raw:
                config.logging.backup_count = int(logging_raw["backup_count"])

    # 环境变量覆盖（最高优先级）
    env_api_key = os.environ.get("DOC_AGENT_API_KEY")
    if env_api_key:
        config.llm.api_key = env_api_key

    env_base_url = os.environ.get("DOC_AGENT_BASE_URL")
    if env_base_url:
        config.llm.base_url = env_base_url

    env_model = os.environ.get("DOC_AGENT_MODEL")
    if env_model:
        config.llm.model = env_model

    # 确保输出目录和日志目录存在
    Path(config.output.directory).mkdir(parents=True, exist_ok=True)
    Path(config.logging.log_dir).mkdir(parents=True, exist_ok=True)

    return config
