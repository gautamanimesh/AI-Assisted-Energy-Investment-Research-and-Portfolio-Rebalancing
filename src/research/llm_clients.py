"""Provider-neutral LLM clients for the research agents.

Each client has one method, ``answer(prompt) -> str``, which returns the reply as
JSON text, plus ``provider`` and ``model_id``. Agents never rely on a provider's
own parsing: they validate the returned text against their pydantic schema
themselves, so switching provider changes nothing downstream.

Sampling: every call is a fresh, independent request. Unless a temperature is
configured, the provider's default sampling is used, which is random, so repeated
answers differ. Claude models no longer accept a temperature (API version
2026-10-21), so the Anthropic client refuses one rather than drop it silently.

Pick the model by its documented training-data cutoff first (PROJECT_LOG entry 38).
"""
import os

PROVIDERS = ("gemini", "anthropic")


class ModelRefusal(RuntimeError):
    """The model declined to answer; the sample is recorded as rejected."""


class IncompleteAnswer(RuntimeError):
    """The reply was cut off or had no text; the sample is recorded as rejected."""


class WrongModel(RuntimeError):
    """The reply came from a model other than the pinned one; the sample is rejected."""


def make_client(provider, model_id, schema, *, temperature=None, effort=None, max_tokens=16000):
    if provider == "gemini":
        return GeminiClient(model_id, schema, temperature=temperature)
    if provider == "anthropic":
        return AnthropicClient(model_id, schema, temperature=temperature, effort=effort, max_tokens=max_tokens)
    raise ValueError(f"Unknown provider {provider!r}; expected one of {PROVIDERS}")


class GeminiClient:
    """Google Gemini through google-genai (the route event_agent.py uses)."""

    provider = "gemini"

    def __init__(self, model_id, schema, *, temperature=None, api_key=None, client=None):
        from google.genai import types  # pip install google-genai
        self.model_id, self.schema, self.temperature, self.types = model_id, schema, temperature, types
        if client is None:
            from google import genai
            key = api_key or os.getenv("GEMINI_API_KEY")
            if not key:
                raise RuntimeError("GEMINI_API_KEY is not set. Put it in .env (git-ignored), never in a tracked file.")
            client = genai.Client(api_key=key)
        self.client = client

    def answer(self, prompt):
        # The JSON-schema field, not the pydantic class: the class form failed on real Gemini calls (2026-12-01 run).
        config = self.types.GenerateContentConfig(response_mime_type="application/json",
                                                  response_json_schema=self.schema.model_json_schema(),
                                                  temperature=self.temperature)
        response = self.client.models.generate_content(model=self.model_id, contents=prompt, config=config)
        version = getattr(response, "model_version", None)
        if version != self.model_id:  # as for Claude: a different model has a different training cutoff
            raise WrongModel(f"answered by {version!r}, not the pinned {self.model_id}")
        if not response.text:
            raise IncompleteAnswer("reply has no text")
        return response.text


class AnthropicClient:
    """Claude through the official anthropic SDK, with structured JSON output.

    - The schema is the agent's own pydantic model, converted by the SDK's
      ``transform_schema`` (what ``messages.parse`` uses). The request goes through
      ``messages.create``, so the stop reason can be checked before the text is read.
    - No server-side model fallbacks: a fallback would answer with a different
      model, with a different training cutoff, and break the pinned-model rule. A
      refusal is recorded as a rejected sample instead.
    - The reply must come from the pinned model, or it is rejected.
    - Credentials: the zero-argument client reads ANTHROPIC_API_KEY (e.g. from
      .env), ANTHROPIC_AUTH_TOKEN, or an ``ant auth login`` profile.
    """

    provider = "anthropic"

    def __init__(self, model_id, schema, *, temperature=None, effort=None, max_tokens=16000, client=None):
        if temperature is not None:
            raise ValueError("Claude models do not accept a temperature (API version 2026-10-21). Set temperature: null; "
                             "default sampling already varies between calls.")
        import anthropic
        self.model_id, self.max_tokens = model_id, max_tokens
        self.output_config = {"format": {"type": "json_schema",
                                         "schema": anthropic.transform_schema(schema.model_json_schema())}}
        if effort:
            self.output_config["effort"] = effort  # Opus 4.5 and the 4.6+ models; not Sonnet 4.5 or Haiku 4.5
        self.client = client or anthropic.Anthropic()

    def answer(self, prompt):
        response = self.client.messages.create(model=self.model_id, max_tokens=self.max_tokens,
                                               messages=[{"role": "user", "content": prompt}],
                                               output_config=self.output_config)
        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            raise ModelRefusal(f"model declined (category: {getattr(details, 'category', None)})")
        if response.stop_reason == "max_tokens":
            raise IncompleteAnswer(f"reply cut off at max_tokens={self.max_tokens}")
        if response.model != self.model_id:
            raise WrongModel(f"answered by {response.model}, not the pinned {self.model_id}")
        text = next((block.text for block in response.content if block.type == "text"), None)
        if text is None:
            raise IncompleteAnswer("reply has no text block")
        return text
