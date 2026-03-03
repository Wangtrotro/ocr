import base64
import io
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Union

import logging
import openai
from dotenv import load_dotenv

try:
    from google import genai
    from google.genai import types as genai_types
except ImportError:  # pragma: no cover - optional dependency
    genai = None
    genai_types = None
for _mod in ("utils.log", "common.log"):
    try:
        module = __import__(_mod, fromlist=["get_logger"])
        logger = module.get_logger(__name__)
        break
    except Exception:  # pragma: no cover - fallback logger
        logger = None
if logger is None:
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)
try:
    from PIL import Image as PILImage
except ImportError:  # pragma: no cover - optional dependency
    PILImage = None

DEFAULT_MAX_TOKENS = 12288
_DOTENV_LOADED = False


def _load_dotenv_once() -> None:
    global _DOTENV_LOADED
    if _DOTENV_LOADED:
        return
    dotenv_path = Path.cwd() / ".env"
    loaded = load_dotenv(dotenv_path=dotenv_path, override=False)
    if loaded:
        logger.info(f"已加载环境变量文件: {dotenv_path}")
    else:
        logger.info(f"未找到 .env 文件，继续使用系统环境变量: {dotenv_path}")
    _DOTENV_LOADED = True

def auto_max_tokens(model: str) -> int:
    if model.startswith("gemini"):
        if model == ModelNames.GEMINI_2_0_FLASH:
            return 8_192
        return 65_535
    elif model.startswith("claude"):
        return 64_000
    elif model.startswith("gpt"):
        return 32_768
    elif model.startswith("doubao"):
        if model == "doubao-seed-1-8-251215":
            return 64_000
        if model == "doubao-seed-2-0-lite-260215":
            return 128_000
        if model == "doubao-seed-2-0-mini-260215":
            return 128_000
        if model == "doubao-seed-2-0-pro-260215":
            return 128_000
        return 12_288    
    else:
        return DEFAULT_MAX_TOKENS
    
def doubao_think_extra_body(is_thinking: bool) -> dict:
    if is_thinking:
        return {"thinking": {"type": "enabled"}}
    else:
        return {"thinking": {"type": "disabled"}}

class RegionRestrictgedError(Exception):
    pass

class ProviderError(Exception):
    pass

class ProviderContentBlockedError(Exception):
    pass

class ModelNames:
    # 使用字符串常量替代Enum
    GEMINI_3_1_PRO = "gemini-3.1-pro-preview"
    GEMINI_2_5_PRO = "gemini-2.5-pro"
    GEMINI_2_5_FLASH = "gemini-2.5-flash"
    GEMINI_2_0_FLASH = "gemini-2.0-flash-001"
    CLAUDE_4_SONNET = "claude-sonnet-4"
    CLAUDE_3_7_SONNET = "claude-3.7-sonnet"
    CLAUDE_3_5_HAIKU = "claude-3.5-haiku"
    GPT_4_1 = "gpt-4.1"
    GPT_4_1_MINI = "gpt-4.1-mini"    
    DOUBAO_1_5 = "doubao-1-5-pro-32k-250115"
    DOUBAO_1_5_VISION = "doubao-1.5-vision-pro-250328"
    DOUBAO_1_6 = "doubao-seed-1-6-250615"
    DOUBAO_1_6_VISION = "doubao-seed-1-6-vision-250815"
    DOUBAO_1_6_THINKING = "doubao-seed-1-6-thinking-250615"    
    DOUBAO_1_6_251015 = "doubao-seed-1-6-251015"    
    DOUBAO_1_8_251215 = "doubao-seed-1-8-251215"
    DOUBAO_2_0_LITE_260215 = "doubao-seed-2-0-lite-260215"
    DOUBAO_2_0_MINI_260215 = "doubao-seed-2-0-mini-260215"
    DOUBAO_2_0_PRO_260215 = "doubao-seed-2-0-pro-260215"

    @staticmethod
    def to_open_router_name(model: str) -> str:
        if model.startswith("gemini"):
            if model == ModelNames.GEMINI_2_5_PRO:
                return "google/gemini-2.5-pro"
            elif model == ModelNames.GEMINI_2_5_FLASH:
                return "google/gemini-2.5-flash"
            else:
                return f"google/{model}"
        elif model.startswith("claude"):
            return f"anthropic/{model}"
        elif model.startswith("gpt"):
            return f"openai/{model}"
        elif model.startswith("doubao"):
            raise ValueError(f"OpenRouter不支持的模型: {model}")
        else:
            return model

def get_llm_client(model: str, vendor: str = None) -> "LLMMixin":
    _load_dotenv_once()
    if vendor is None:
        # 自动识别供应商，默认是openrouter
        if model.startswith("doubao"):
            vendor = "ark"
        else:
            vendor = "openrouter"
    if vendor == "google":
        if not os.getenv("GOOGLE_API_KEY"): 
            raise ValueError("GOOGLE_API_KEY环境变量未设置")
        return GoogleClient(model, api_key=os.getenv("GOOGLE_API_KEY"))
    elif vendor == "openrouter":
        if not os.getenv("OPENROUTER_API_KEY"):
            raise ValueError("OPENROUTER_API_KEY环境变量未设置")
        if not os.getenv("OPENROUTER_BASE_URL"):
            raise ValueError("OPENROUTER_BASE_URL环境变量未设置")
        model = ModelNames.to_open_router_name(model)
        return OpenAICompatibleClient(model, base_url=os.getenv("OPENROUTER_BASE_URL"), api_key=os.getenv("OPENROUTER_API_KEY"))
    elif vendor == "ark":
        if not os.getenv("ARK_API_KEY"):
            raise ValueError("ARK_API_KEY环境变量未设置")
        base_url = os.getenv("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3")
        return OpenAICompatibleClient(model, base_url=base_url, api_key=os.getenv("ARK_API_KEY"))
    else:
        raise ValueError(f"不支持的供应商: {vendor}, 需要是 `google` 或 `openrouter` 或 `ark`")

def _check_parts(parts: List[Union[PILImage.Image, str]]) -> bool:
    for part in parts:
        if isinstance(part, str):
            continue
        if PILImage and isinstance(part, PILImage.Image):
            continue
        return False
    return True

class BaseLLMClient(ABC):
    """基础LLM客户端，定义底层抽象接口"""
    
    @abstractmethod
    def _call_multi_parts_model(self, parts: List[Union[PILImage.Image, str]], max_tokens: int = DEFAULT_MAX_TOKENS) -> str:
        """底层多模态调用接口"""
        pass
    
    @abstractmethod
    async def _call_multi_parts_model_async(self, parts: List[Union[PILImage.Image, str]], max_tokens: int = DEFAULT_MAX_TOKENS) -> str:
        """底层多模态异步调用接口"""
        pass

class LLMMixin:
    """提供便捷方法的Mixin"""
    
    def call_text_model(self, prompt: str, max_tokens: int | None = None, extra_body: dict = {}) -> str:
        """调用文本模型"""
        return self._call_multi_parts_model([prompt], max_tokens, extra_body)
    
    async def call_text_model_async(self, prompt: str, max_tokens: int | None = None, extra_body: dict = {}) -> str:
        """异步调用文本模型"""
        return await self._call_multi_parts_model_async([prompt], max_tokens, extra_body)

    def call_image_model(self, image: PILImage.Image, prompt: str, max_tokens: int | None = None, extra_body: dict = {}) -> str:
        """调用图像模型"""
        return self._call_multi_parts_model([image, prompt], max_tokens, extra_body)
    
    async def call_image_model_async(self, image: PILImage.Image, prompt: str, max_tokens: int | None = None, extra_body: dict = {}) -> str:
        """异步调用图像模型"""
        return await self._call_multi_parts_model_async([image, prompt], max_tokens, extra_body)
    
    def call_multi_image_model(self, parts: List[Union[PILImage.Image, str]], prompt: str, max_tokens: int | None = None, extra_body: dict = {}) -> str:
        """调用多图像模型"""
        res = self._call_multi_parts_model([*parts, prompt], max_tokens, extra_body)
        if isinstance(res, dict):
            return res
        return {"content": res, "reasoning_content": None}

    async def call_multi_image_model_async(self, parts: List[Union[PILImage.Image, str]], prompt: str, max_tokens: int | None = None, extra_body: dict = {}) -> str:
        """异步调用多图像模型"""
        res = await self._call_multi_parts_model_async([*parts, prompt], max_tokens, extra_body)
        if isinstance(res, dict):
            return res
        return {"content": res, "reasoning_content": None}


async def retry_with_validator(
    call_coro,
    *,
    validator,
    preprocessor=lambda x: x,
    max_retries: int = 2,
):
    """对异步模型调用结果进行验证，不通过则按原请求重试。

    参数:
        call_coro: 可 await 的调用（无参），返回 str 或 dict。
        validator: 函数，入参 processed，返回 (is_valid: bool, reason: str)。
        preprocessor: 函数，对原始返回做处理，产出供 validator 校验的值。
        max_retries: 最大重试次数。
    返回:
        首次通过验证的原始结果；若始终失败，返回首次结果。
    """

    first_raw = await call_coro()
    processed = preprocessor(first_raw)
    ok, reason = validator(processed)
    if ok:
        return first_raw

    logger.warning(f"输出验证失败，将重试: {reason}")
    last_raw = first_raw
    for attempt in range(1, max_retries + 1):
        last_raw = await call_coro()
        processed = preprocessor(last_raw)
        ok, reason = validator(processed)
        if ok:
            logger.info(f"第{attempt}次重试验证通过")
            return last_raw
        logger.warning(f"第{attempt}次重试验证失败: {reason}")
    return first_raw

class OpenAICompatibleClient(BaseLLMClient, LLMMixin):
    def __init__(self, model: str, base_url: str, api_key: str):
        self.model = model
        self.base_url = base_url
        self.api_key = api_key

    def _make_parts(self, parts: List[Union[PILImage.Image, str]]) -> List[dict]:
        if not _check_parts(parts):
            raise ValueError("parts 中必须为 PILImage.Image 或 str, 输入类型为: `{}`".format([type(part) for part in parts]))
        content_parts = []
        for part in parts:
            if isinstance(part, PILImage.Image):
                content_parts.append({"type": "image_url", "image_url": {"url": self._image_to_mine_url(part)}})
            else:
                text = str(part).strip()
                # 允许直接传 http/https 图片 URL
                if text.startswith("http://") or text.startswith("https://"):
                    content_parts.append({"type": "image_url", "image_url": {"url": text}})
                else:
                    content_parts.append({"type": "text", "text": text})
        return content_parts
    
    def _call_multi_parts_model(self, parts: List[Union[PILImage.Image, str]], max_tokens: int = None, extra_body: dict = {}) -> str:
        max_tokens = max_tokens or auto_max_tokens(self.model)
        parts = self._make_parts(parts)
        client = openai.OpenAI(
            base_url=self.base_url,
            api_key=self.api_key
        )
        messages = [
            {"role": "user", "content": parts}
        ]
        logger.info(f"[sync] 调用模型 {self.model} @ {self.base_url} max_tokens={max_tokens} body={extra_body} messages={messages}")
        response = client.chat.completions.create(
            model=self.model,
            messages=messages,
            max_tokens=max_tokens,
            extra_body=extra_body
        )
        logger.info(f"[sync] 模型 {self.model} 完整响应: {response}")
        msg = response.choices[0].message
        reasoning = getattr(msg, "reasoning_content", None)
        return {"content": msg.content, "reasoning_content": reasoning}

    async def _call_multi_parts_model_async(self, parts: List[Union[PILImage.Image, str]], max_tokens: int = None, extra_body: dict = {}) -> str:
        max_tokens = max_tokens or auto_max_tokens(self.model)
        parts = self._make_parts(parts)
        try:
            client = openai.AsyncOpenAI(
                base_url=self.base_url,
                api_key=self.api_key
            )
            messages = [
                {"role": "user", "content": parts}
            ]
            logger.info(f"[async] 调用模型 {self.model} @ {self.base_url} max_tokens={max_tokens} body={extra_body} messages={messages}")
            response = await client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=max_tokens,
                extra_body=extra_body
            )
            finish_reason = response.choices[0].finish_reason
            if finish_reason == "stop":
                logger.info(f"[async] 模型 {self.model} 完整响应: {response}")
            elif finish_reason == "length":
                # length 视为可返回结果：保留响应并记录告警，避免整条记录进入 error
                logger.warning(
                    f"OpenAI模型返回 length，按正常结果返回: model={self.model}, "
                    f"finish_reason={finish_reason}, usage={getattr(response, 'usage', None)}"
                )
                logger.info(f"[async] 模型 {self.model} length 截断响应: {response}")
            else:
                logger.error(f"OpenAI模型非正常结束llm调用! 完成原因: {finish_reason}, prompt: {messages}")
                raise ProviderContentBlockedError(f"OpenAI模型非正常结束llm调用! 完成原因: {finish_reason}")
            msg = response.choices[0].message
            reasoning = getattr(msg, "reasoning_content", None)
            return {"content": msg.content, "reasoning_content": reasoning}
        except ProviderContentBlockedError:
            raise
        except Exception as e:
            logger.exception(
                f"调用模型 {self.model} 失败:\n"
                f"错误类型: {type(e).__name__}\n"
                f"错误信息: {str(e)}\n"
                f"Base URL: {self.base_url}\n"
                f"API Key: {self.api_key[:8]}...\n",                
            )
            raise

    def _image_to_mine_url(self, image: PILImage.Image) -> str:
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        image_bytes = buffer.getvalue()
        return f"data:image/png;base64,{base64.b64encode(image_bytes).decode('utf-8')}"

class GoogleClient(BaseLLMClient, LLMMixin):
    def __init__(self, model: str, api_key: str):
        if genai is None or genai_types is None:
            raise ImportError("缺少 google-genai 依赖，无法使用 Google 模型")
        self.model = model
        self.api_key = api_key
    
    def _call_multi_parts_model(self, parts: List[Union[PILImage.Image, str]], max_tokens: int = None, extra_body: dict = {}) -> str:
        if extra_body:
            logger.warning(f"Google模型不支持额外参数: {extra_body}")
        max_tokens = max_tokens or auto_max_tokens(self.model)
        if not _check_parts(parts):
            raise ValueError("parts 中必须为 PILImage.Image 或 str, 输入类型为: `{}`".format([type(part) for part in parts]))
        client = genai.Client(api_key=self.api_key)
        config = genai_types.GenerateContentConfig(
            max_output_tokens=max_tokens,
        )
        logger.info(f"[sync] 调用Google模型 {self.model} parts={parts}")
        iter_response = client.models.generate_content_stream(
            model=self.model,
            contents=parts,
            config=config,
        )
        text = ""
        for chunk in iter_response:
            if not chunk.candidates[0].content.parts:
                logger.info(f"Chunk is None: {chunk}")
                continue
            text += chunk.candidates[0].content.parts[0].text
        if chunk.candidates[0].finish_reason != genai_types.FinishReason.STOP:
            logger.warning(f"Google模型非正常结束llm调用! 完成原因: {chunk.candidates[0].finish_reason}")
        logger.info(f"[sync] Google模型 {self.model} 完整响应: {text}")
        return text
    
    async def _call_multi_parts_model_async(self, parts: List[Union[PILImage.Image, str]], max_tokens: int = None, extra_body: dict = {}) -> str:
        if extra_body:
            logger.warning(f"Google模型不支持额外参数: {extra_body}")
        max_tokens = max_tokens or auto_max_tokens(self.model)
        if not _check_parts(parts):
            raise ValueError("parts 中必须为 PILImage.Image 或 str, 输入类型为: `{}`".format([type(part) for part in parts]))
        try:
            client = genai.Client(api_key=self.api_key)
            config = genai_types.GenerateContentConfig(
                max_output_tokens=max_tokens,
            )
            logger.info(f"[async] 调用Google模型 {self.model} parts={parts}")
            iter_response = await client.aio.models.generate_content_stream(
                model=self.model,
                contents=parts,
                config=config,
            )
            text = ""
            async for chunk in iter_response:
                if not chunk or not chunk.candidates or not chunk.candidates[0].content or not chunk.candidates[0].content.parts:
                    logger.info(f"Chunk is None: {chunk}")
                    continue
                text += chunk.candidates[0].content.parts[0].text
            if chunk.candidates[0].finish_reason != genai_types.FinishReason.STOP:
                logger.error(f"Google模型非正常结束llm调用! 完成原因: {chunk.candidates[0].finish_reason}")
            logger.info(f"[async] Google模型 {self.model} 完整响应: {text}")
            return text
        except Exception as e:
            import traceback
            error_detail = traceback.format_exc()
            logger.error(
                f"调用Google模型 {self.model} 失败:\n"
                f"错误类型: {type(e).__name__}\n"
                f"错误信息: {str(e)}\n"
                f"API Key: {self.api_key[:8]}...\n"
                f"完整堆栈:\n{error_detail}"
            )
            raise
        
if __name__ == "__main__":
    import os

    from dotenv import load_dotenv

    # 加载环境变量
    load_dotenv('.env.prod')
    
    # 测试文本模型
    def test_text_model():
        try:
            client = get_llm_client(ModelNames.DOUBAO_1_6, vendor="ark")
            response = client.call_text_model("你好，请用一句话介绍自己。", extra_body=doubao_think_extra_body(True))
            print("模型响应:", response)
            
            client = get_llm_client(ModelNames.DOUBAO_1_6, vendor="ark")
            response = client.call_text_model("你好，请用一句话介绍自己。", extra_body=doubao_think_extra_body(False))
            print("模型响应:", response)
        except Exception as e:
            print(f"测试文本模型时出错: {e}")
    
    # 测试图像模型
    def test_image_model():
        try:
            # 加载测试图片
            image_path = "test_data/WX20250428-012324@2x.png"  # 请确保此路径存在
            if os.path.exists(image_path):
                image = PILImage.open(image_path)
                
                # 测试Google图像模型
                google_client = get_llm_client("gemini-pro-vision", "google")
                google_response = google_client.call_image_model(image, "这张图片里有什么?")
                print("Google图像模型响应:", google_response)
            else:
                print(f"测试图片不存在: {image_path}")
        except Exception as e:
            print(f"测试图像模型时出错: {e}")
    
    # 运行测试
    print("开始测试LLM客户端...")
    test_text_model()
    # test_image_model()
    print("测试完成。")
        
