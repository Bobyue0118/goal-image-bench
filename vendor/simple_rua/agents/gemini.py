"""Restore the PNGs that Antigravity CLI writes to its private media cache."""
import base64
import json
import os
from pathlib import Path
import re

from .transport import relay


def prepare(body, out, tools):
    allowed = {"mcp_robot_" + name for name in tools}
    declarations = [f for group in body["tools"] for f in group["functionDeclarations"]
                    if f["name"] in allowed]
    if {f["name"] for f in declarations} != allowed:
        raise ValueError("Incomplete robot tool inventory")
    body["tools"] = [{"functionDeclarations": declarations}]
    brain = out / "trace/home/.gemini/antigravity-cli/brain"
    for message in body["contents"]:
        for part in message["parts"]:
            result = part.get("functionResponse")
            if not result or result["name"] not in allowed:
                continue
            text = result["response"].get("output", "")
            match = re.search(r"\[Resource offloaded to file://([^\]]+)\]\s*$", text)
            if not match:
                continue
            path = Path(match[1]).resolve(strict=True)
            if not re.fullmatch(r"[a-f0-9-]+/\.system_generated/steps/\d+/media_\d+\.png",
                                str(path.relative_to(brain))):
                raise ValueError("Expected an image in this episode's CLI cache")
            image = path.read_bytes()
            if not image.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("Invalid image returned by the CLI")
            result["response"]["output"] = text[:match.start()].strip() or "PNG attached"
            result["parts"] = [dict(inlineData=dict(mimeType="image/png",
                                      data=base64.b64encode(image).decode("ascii")))]


def provider(agent, opening):
    base = agent.test_url or "https://generativelanguage.googleapis.com"
    key = "local-fixture" if agent.test_url else os.environ["GEMINI_API_KEY"]

    def configure(path, body):
        if not re.fullmatch(r"/v1beta/models/[\w.-]+:streamGenerateContent\?alt=sse", path):
            raise ValueError("Unexpected Gemini endpoint")
        if getattr(getattr(agent, "evaluation", None), "v1", False):
            identity = check_model(agent.model, path, body)
            if agent.provider_identity and agent.provider_identity != identity:
                raise ValueError("Antigravity changed Gemini model or thinking level")
            agent.provider_identity = identity
        prepare(body, agent.out, opening.tools)
        first = next(m for m in body["contents"] if m["role"] == "user")
        for image in opening.images:
            data = (agent.out / "work" / image).read_bytes()
            first["parts"].append(dict(inlineData=dict(mimeType="image/png",
                                        data=base64.b64encode(data).decode("ascii"))))
        return {"x-goog-api-key": key}

    url, token = agent.stack.enter_context(relay(agent, base, configure, "x-goog-api-key"))
    return dict(GEMINI_API_KEY=token, GOOGLE_GEMINI_BASE_URL=url)


def model_slug(name):
    # agy accepts both the display form "Gemini 4 Neon (High)" and the slug.
    return name.lower().replace(" (", "-").removesuffix(")").replace(" ", "-")


def check_model(name, path, body):
    model = path.split("/models/")[1].split(":")[0]
    level = body.get("generationConfig", {}).get("thinkingConfig", {}).get("thinkingLevel")
    expected = model_slug(name)
    if not model.startswith("gemini-") or (
            expected != model and (not isinstance(level, str) or expected != f"{model}-{level.lower()}")):
        raise ValueError("Antigravity selected a different Gemini model or thinking level")
    return model, level


def completion(stream, model):
    """A Gemini API SSE response. Both supported agy releases consume EOF even after STOP."""
    calls, response_id, usage, stop = [], None, None, None
    if not stream.endswith(b"\n"):
        raise ValueError("Incomplete Gemini SSE line")
    for line in stream.splitlines():
        if not line.strip() or line.startswith(b":"):
            continue
        if not line.startswith(b"data:"):
            raise ValueError("Unsupported Gemini SSE event")
        data = json.loads(line[5:])
        if data.get("error") or not isinstance(data.get("responseId"), str) or not data["responseId"]:
            raise ValueError("Incomplete Gemini response identity")
        if response_id is not None and data["responseId"] != response_id:
            raise ValueError("Multiple Gemini responses in one attempt")
        response_id = data["responseId"]
        version = data.get("modelVersion")
        slug = model_slug(model)
        if not version or (version != slug and version != re.sub(r"-(high|medium|low|minimal)$", "", slug)):
            raise ValueError("Gemini model version mismatch")
        usage = data.get("usageMetadata", usage)
        candidates = data.get("candidates", [])
        if not candidates:
            continue
        if stop or len(candidates) != 1 or candidates[0].get("index", 0) != 0:
            raise ValueError("Expected one ordered Gemini candidate")
        candidate = candidates[0]
        stop = candidate.get("finishReason")
        for part in candidate.get("content", {}).get("parts", []):
            if "functionCall" in part:
                fn = part["functionCall"]
                if not isinstance(fn.get("args"), dict) or "partialArgs" in fn or fn.get("willContinue"):
                    raise ValueError("Incomplete Gemini function call")
                calls.append((fn.get("id"), fn["name"]))
            elif "text" not in part:
                raise ValueError("Unsupported Gemini response part")
    if stop != "STOP":
        raise ValueError("Missing Gemini STOP")
    return response_id, calls, counters(usage)


def counters(usage):
    # Token statistics can be partial even for an unambiguous completed response.
    if not isinstance(usage, dict):
        return {}
    cache = usage.get("cachedContentTokenCount", 0)
    thinking = usage.get("thoughtsTokenCount", 0)
    prompt, answer = usage.get("promptTokenCount"), usage.get("candidatesTokenCount")
    if any(type(n) is not int or n < 0 for n in (prompt, answer, cache, thinking)) or prompt < cache:
        return {}
    inputs, outputs = prompt - cache, answer + thinking
    return dict(input_tokens=inputs, output_tokens=outputs, thinking_tokens=thinking,
                cache_read_tokens=cache, total_tokens=inputs + outputs)
