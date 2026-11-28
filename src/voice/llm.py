"""Ollama chat with tool calling. The model only picks a tool and copies the manager's words.

Settings: VOICE_LLM_MODEL (default qwen2.5:7b), OLLAMA_HOST (default http://127.0.0.1:11434).
"""
import json
import os
import urllib.error
import urllib.request

DEFAULT_MODEL = "qwen2.5:7b"
DEFAULT_HOST = "http://127.0.0.1:11434"
TIMEOUT_SECONDS = 120  # the first call loads the model, which can take a minute


class LLMError(Exception):
    pass


class OllamaLLM:
    def __init__(self, model: str | None = None, host: str | None = None):
        self.model = model or os.environ.get("VOICE_LLM_MODEL", DEFAULT_MODEL)
        self.host = (host or os.environ.get("OLLAMA_HOST", DEFAULT_HOST)).rstrip("/")

    def choose_tool(self, messages: list[dict], tools: list[dict]) -> tuple[str | None, dict]:
        """Return (tool name, arguments), or (None, {}) when the model called no tool."""
        body = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "stream": False,
            "keep_alive": "30m",
            "options": {"temperature": 0, "num_ctx": 4096},
        }
        request = urllib.request.Request(
            f"{self.host}/api/chat",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                reply = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            raise LLMError(f"Ollama at {self.host} did not answer: {error}. Is `ollama serve` running?") from error
        calls = reply.get("message", {}).get("tool_calls") or []
        if not calls:
            return None, {}
        function = calls[0].get("function", {})
        arguments = function.get("arguments") or {}
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                arguments = {}
        return function.get("name"), arguments if isinstance(arguments, dict) else {}

    def warm_up(self) -> None:
        """Load the model into memory so the first question is fast."""
        body = {"model": self.model, "prompt": "", "keep_alive": "30m"}
        request = urllib.request.Request(
            f"{self.host}/api/generate", data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS).read()
        except (urllib.error.URLError, TimeoutError) as error:
            raise LLMError(f"Ollama at {self.host} did not answer: {error}. Is `ollama serve` running?") from error


CLAUDE_MODEL = "claude-haiku-5-5"
CLAUDE_TIMEOUT_SECONDS = 20.0


def to_claude_tools(tools: list[dict]) -> list[dict]:
    """Ollama-style function tools -> Anthropic tools."""
    return [{"name": tool["function"]["name"], "description": tool["function"]["description"],
             "input_schema": tool["function"]["parameters"]} for tool in tools]


class ClaudeLLM:
    """Claude Haiku 5.5 picks the tool. Credentials: ANTHROPIC_API_KEY, or a profile from `ant auth login`.

    Only the system prompt, the tool list, today's date and the manager's words are sent.
    Thinking is off and effort is low: choosing a tool needs no reasoning, and it is faster.
    """

    def __init__(self, model: str | None = None, client=None):
        import anthropic

        self.model = model or os.environ.get("VOICE_CLAUDE_MODEL", CLAUDE_MODEL)
        self._errors = anthropic
        self.client = client or anthropic.Anthropic(timeout=CLAUDE_TIMEOUT_SECONDS, max_retries=1)

    def choose_tool(self, messages: list[dict], tools: list[dict]) -> tuple[str | None, dict]:
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        chat = [m for m in messages if m["role"] != "system"]
        try:
            response = self.client.messages.create(
                model=self.model, max_tokens=512, system=system, messages=chat,
                tools=to_claude_tools(tools), thinking={"type": "disabled"},
                output_config={"effort": "low"},
            )
        except self._errors.APIError as error:  # connection, auth, rate limit and server errors
            raise LLMError(f"Claude did not answer: {error}") from error
        if response.stop_reason == "refusal":
            return None, {}
        for block in response.content:
            if block.type == "tool_use":
                return block.name, dict(block.input or {})
        return None, {}

    def warm_up(self) -> None:
        """Nothing to load; a cheap call shows early whether the key works."""
        try:
            self.client.messages.create(model=self.model, max_tokens=1, messages=[
                {"role": "user", "content": "ok"}], thinking={"type": "disabled"},
                output_config={"effort": "low"})
        except self._errors.APIError as error:
            raise LLMError(f"Claude did not answer: {error}") from error


class FallbackLLM:
    """Claude first; if it cannot be reached or the key is wrong, the local model answers instead."""

    def __init__(self, primary, fallback, log=None):
        self.primary, self.fallback, self.log = primary, fallback, log
        self.model = primary.model
        self.used = "primary"

    def choose_tool(self, messages, tools):
        try:
            result = self.primary.choose_tool(messages, tools)
            self.model, self.used = self.primary.model, "primary"
            return result
        except LLMError as error:
            print(f"Warning: {error} Using {self.fallback.model} instead.")
            self.model, self.used = self.fallback.model, "fallback"
            return self.fallback.choose_tool(messages, tools)

    def warm_up(self) -> None:
        try:
            self.primary.warm_up()
        except LLMError as error:
            print(f"Warning: {error} Using {self.fallback.model} instead.")
            self.fallback.warm_up()


def make_llm(choice: str | None = None):
    """VOICE_LLM = auto (Claude when a credential exists, with the local model as fallback),
    claude, or ollama."""
    choice = (choice or os.environ.get("VOICE_LLM", "auto")).lower()
    if choice == "ollama":
        return OllamaLLM()
    if choice == "claude":
        return ClaudeLLM()
    if choice != "auto":
        raise ValueError(f"VOICE_LLM must be auto, claude or ollama, got {choice!r}")
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return OllamaLLM()
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        return OllamaLLM()
    return FallbackLLM(ClaudeLLM(), OllamaLLM())
