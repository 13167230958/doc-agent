"""LLM客户端：OpenAI兼容API，支持流式输出，完整交互日志"""

import json
import time

from openai import OpenAI

from doc_agent.config import AppConfig, _mask_api_key
from doc_agent.logger import get_logger

logger = get_logger("doc_agent.app")
llm_logger = get_logger("doc_agent.llm")


class LLMClient:
    def __init__(self, config: AppConfig):
        self.config = config
        self.client = OpenAI(
            base_url=config.llm.base_url,
            api_key=config.llm.api_key,
        )
        self.model = config.llm.model
        self.temperature = config.llm.temperature
        self.max_tokens = config.llm.max_tokens
        logger.info(
            "LLM客户端初始化: model=%s, base_url=%s, api_key=%s",
            self.model,
            config.llm.base_url,
            _mask_api_key(config.llm.api_key),
        )

    def chat(
        self,
        messages: list[dict],
        call_type: str = "general",
        stream: bool = True,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """
        调用LLM并返回完整响应文本。

        Args:
            messages: OpenAI格式的messages数组
            call_type: 调用类型标识，用于日志（generate/locate/rewrite/summarize）
            stream: 是否流式输出到终端
            temperature: 覆盖默认温度
            max_tokens: 覆盖默认最大token数
        """
        temp = temperature if temperature is not None else self.temperature
        max_tok = max_tokens if max_tokens is not None else self.max_tokens

        # 记录LLM调用开始
        llm_logger.info("=" * 60)
        llm_logger.info("LLM调用开始 | 类型: %s", call_type)
        llm_logger.info("模型: %s, 温度: %s, max_tokens: %s", self.model, temp, max_tok)
        llm_logger.debug("完整messages数组: %s", json.dumps(messages, ensure_ascii=False, indent=2))

        start_time = time.time()
        full_response = ""

        try:
            if stream:
                response_stream = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=temp,
                    max_tokens=max_tok,
                    stream=True,
                )
                for chunk in response_stream:
                    if chunk.choices and chunk.choices[0].delta.content:
                        text = chunk.choices[0].delta.content
                        full_response += text
                        print(text, end="", flush=True)
                print()  # 换行

                duration = time.time() - start_time
                llm_logger.info("LLM调用完成 | 耗时: %.2fs", duration)
                llm_logger.info("响应长度: %d字符", len(full_response))
                llm_logger.debug("完整响应内容:\n%s", full_response)
            else:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=temp,
                    max_tokens=max_tok,
                    stream=False,
                )
                full_response = response.choices[0].message.content or ""
                duration = time.time() - start_time

                # 记录token用量
                usage = response.usage
                if usage:
                    llm_logger.info(
                        "LLM调用完成 | 耗时: %.2fs | Token用量: prompt=%d, completion=%d, total=%d",
                        duration,
                        usage.prompt_tokens,
                        usage.completion_tokens,
                        usage.total_tokens,
                    )
                else:
                    llm_logger.info("LLM调用完成 | 耗时: %.2fs", duration)
                llm_logger.debug("完整响应内容:\n%s", full_response)

            llm_logger.info("=" * 60)
            return full_response

        except Exception as e:
            duration = time.time() - start_time
            llm_logger.error("LLM调用失败 | 耗时: %.2fs | %s: %s", duration, type(e).__name__, e)
            logger.error("LLM调用失败: %s: %s", type(e).__name__, e)
            raise
