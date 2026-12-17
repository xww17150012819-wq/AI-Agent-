from app.core.config import settings
from app.providers.direct import OpenAICompatibleProvider
from app.providers.harness import DeepSeekHarnessProvider


model_provider = DeepSeekHarnessProvider() if settings.model_runtime == "harness" else OpenAICompatibleProvider()

__all__ = ["DeepSeekHarnessProvider", "OpenAICompatibleProvider", "model_provider"]
