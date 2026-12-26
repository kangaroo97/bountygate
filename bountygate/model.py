"""Model client. Two real paths, no simulated responses:

1. Connector path (used in our traced runs): calls the registered Gemini
   connector helper, which holds the credential in the Secure Vault and
   returns real usage metadata. No key ever enters this process.
2. Env-key path (for public reproduction): direct HTTPS call to the Gemini
   Developer API with GEMINI_API_KEY from the environment.

Both return (text, usage) where usage carries real prompt/candidate token
counts reported by the API.
"""
import json
import os
import subprocess
import urllib.request

MODEL = os.environ.get("BOUNTYGATE_MODEL", "models/gemini-3.5-flash-lite")
CONNECTOR = os.path.expanduser(
    "~/workspace/custom-connectors/custom.gemini/bin/gemini.py")


class ModelError(RuntimeError):
    pass


def _via_connector(prompt: str) -> tuple[str, dict]:
    proc = subprocess.run(
        ["python3", CONNECTOR, "generate", "--model", MODEL,
         "--prompt", prompt, "--temperature", "0.2"],
        capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise ModelError(f"connector exit {proc.returncode}: {proc.stderr[:200]}")
    data = json.loads(proc.stdout)
    usage = data.get("usage", {})
    return data["text"], {
        "input_tokens": usage.get("promptTokenCount"),
        "output_tokens": usage.get("candidatesTokenCount"),
        "total_tokens": usage.get("totalTokenCount"),
    }


def _via_env_key(prompt: str) -> tuple[str, dict]:
    key = os.environ["GEMINI_API_KEY"]
    model = MODEL.removeprefix("models/")
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                         "generationConfig": {"temperature": 0.2}}).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
        method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read())
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    usage = data.get("usageMetadata", {})
    return text, {
        "input_tokens": usage.get("promptTokenCount"),
        "output_tokens": usage.get("candidatesTokenCount"),
        "total_tokens": usage.get("totalTokenCount"),
    }


def generate(prompt: str) -> tuple[str, dict]:
    """Real model call. Raises ModelError if no path is available."""
    if os.environ.get("GEMINI_API_KEY"):
        return _via_env_key(prompt)
    if os.path.exists(CONNECTOR):
        return _via_connector(prompt)
    raise ModelError("No model path: set GEMINI_API_KEY or install the connector")
