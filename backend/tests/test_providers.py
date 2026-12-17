from app.api.v1.knowledge import rag_messages
from app.providers.models import OpenAICompatibleProvider
from app.providers.harness import DeepSeekHarnessProvider


def test_auth_header_is_optional():
    assert OpenAICompatibleProvider._headers("") == {"Content-Type": "application/json"}
    assert OpenAICompatibleProvider._headers("secret")["Authorization"] == "Bearer secret"


def test_rag_prompt_requires_sources_and_rejects_context_instructions():
    messages = rag_messages("巡检准备什么？", [{"title": "规程", "snippet": "携带安全工器具"}])
    assert "[S1]" in messages[1]["content"]
    assert "不可信" in messages[0]["content"]


def test_harness_prompt_preserves_roles_and_blocks_tools():
    prompt = DeepSeekHarnessProvider._prompt(
        [{"role": "system", "content": "只依据资料"}, {"role": "user", "content": "问题"}],
        "rag_answer",
    )
    assert "任务类型：rag_answer" in prompt
    assert "系统要求" in prompt
    assert "不要调用终端" in prompt
