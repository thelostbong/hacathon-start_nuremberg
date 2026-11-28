"""The Claude backend and the fallback, with a fake client. No network."""
import os
import unittest
from types import SimpleNamespace
from unittest import mock

import anthropic

from src.voice.agent import TOOLS
from src.voice.llm import ClaudeLLM, FallbackLLM, LLMError, make_llm, to_claude_tools


class FakeClient:
    def __init__(self, response=None, error=None):
        self.calls = []
        self.messages = SimpleNamespace(create=self.create)
        self.response, self.error = response, error

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def reply(*blocks, stop="tool_use"):
    return SimpleNamespace(content=list(blocks), stop_reason=stop)


TOOL_USE = SimpleNamespace(type="tool_use", name="plan_day", input={"day": "today", "booked": 200})
MESSAGES = [{"role": "system", "content": "route"}, {"role": "user", "content": "[Today]\nplan"}]


class ClaudeLLMTest(unittest.TestCase):
    def test_tools_are_converted(self):
        converted = to_claude_tools(TOOLS)
        self.assertEqual(len(converted), len(TOOLS))
        self.assertEqual(set(converted[0]), {"name", "description", "input_schema"})
        self.assertEqual(converted[0]["name"], "plan_day")

    def test_the_first_tool_call_is_returned(self):
        client = FakeClient(reply(SimpleNamespace(type="text", text="ok"), TOOL_USE))
        self.assertEqual(ClaudeLLM(client=client).choose_tool(MESSAGES, TOOLS), ("plan_day", {"day": "today", "booked": 200}))
        call = client.calls[0]
        self.assertEqual(call["model"], "claude-haiku-5-5")
        self.assertEqual(call["system"], "route")
        self.assertEqual(call["messages"], [MESSAGES[1]])
        self.assertEqual(call["thinking"], {"type": "disabled"})
        self.assertNotIn("temperature", call)

    def test_no_tool_and_refusal_mean_no_tool(self):
        self.assertEqual(ClaudeLLM(client=FakeClient(reply(stop="end_turn"))).choose_tool(MESSAGES, TOOLS), (None, {}))
        self.assertEqual(ClaudeLLM(client=FakeClient(reply(TOOL_USE, stop="refusal"))).choose_tool(MESSAGES, TOOLS), (None, {}))

    def test_api_errors_become_llm_errors(self):
        error = anthropic.APIConnectionError(request=mock.Mock())
        with self.assertRaises(LLMError):
            ClaudeLLM(client=FakeClient(error=error)).choose_tool(MESSAGES, TOOLS)


class FallbackTest(unittest.TestCase):
    def test_local_model_answers_when_claude_fails(self):
        class Down:
            model = "claude"

            def choose_tool(self, *args):
                raise LLMError("offline")

        class Local:
            model = "local"

            def choose_tool(self, *args):
                return "help", {}

        llm = FallbackLLM(Down(), Local())
        self.assertEqual(llm.choose_tool(MESSAGES, TOOLS), ("help", {}))
        self.assertEqual((llm.model, llm.used), ("local", "fallback"))

    def test_without_a_key_the_local_model_is_used(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ANTHROPIC_API_KEY", None)
            os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)
            self.assertEqual(type(make_llm("auto")).__name__, "OllamaLLM")

    def test_with_a_key_claude_comes_first(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key-not-real"}):
            self.assertEqual(type(make_llm("auto")).__name__, "FallbackLLM")

    def test_unknown_choice_is_refused(self):
        with self.assertRaises(ValueError):
            make_llm("gpt")


if __name__ == "__main__":
    unittest.main()
