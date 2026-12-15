"""Answering backends. Each returns {question, answer, confidence, reason}."""
import base64, io, json, re, subprocess
import requests
from urllib.parse import urlparse

PROMPT = ("The image shows a quiz question. Read it and answer it. Reply with ONLY a JSON object: "
          '{"question": str, "options": [str] (the possible answers shown, empty if none), "answer": str, "confidence": number 0-1, "reason": str (one short sentence)}. '
          "For multiple choice, answer with the option text (and letter if present).")
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["question", "options", "answer", "confidence", "reason"],
          "properties": {"question": {"type": "string"},
                         "options": {"type": "array", "items": {"type": "string"}}, "answer": {"type": "string"},
                         "confidence": {"type": "number"}, "reason": {"type": "string"}}}


def _json(text):
    """Pull the JSON object out of a model reply (tolerates code fences / chatter)."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1:
        raise SystemExit(f"ispy: backend gave no JSON: {text[:200]}")
    d = json.loads(text[start:end + 1])
    return {"question": str(d.get("question", "")), "options": [str(o) for o in d.get("options") or []],
            "answer": str(d.get("answer", "")),
            "confidence": float(d.get("confidence", 0)), "reason": str(d.get("reason", ""))}


def sanitize_response(res):
    """Remove any HTML/JavaScript/script tags that could be injected from model output."""
    if res:
        for key in ("answer", "reason"):
            if key in res:
                # Strip script tags and event handlers
                clean_val = re.sub(r'<script\b[^>]*>.*?</script>', '', str(res[key]), flags=re.IGNORECASE | re.DOTALL)
                clean_val = re.sub(r'on\w+\s*=\s*["\']?[^"\'>]+', '', clean_val, flags=re.IGNORECASE)
                res[key] = clean_val
    return res


def _png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def claude_cli(img, cfg):
    # Image goes in on stdin and Claude Code's tools, MCP servers, skills, plugins and default
    # system prompt are switched off: ~1k tokens and ~2 s per question instead of ~60k and ~6 s.
    msg = {"type": "user", "message": {"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(_png(img)).decode()}},
        {"type": "text", "text": PROMPT}]}}
    try:
        p = subprocess.run(["claude", "-p", "--model", cfg.get("cli_model", "haiku"),
                            "--system-prompt", "You answer quiz questions from screenshots.",
                            "--tools", "", "--strict-mcp-config", "--disable-slash-commands", "--setting-sources", "",
                            "--no-session-persistence", "--input-format", "stream-json",
                            "--output-format", "stream-json", "--verbose"],
                           input=json.dumps(msg), capture_output=True, text=True)
    except FileNotFoundError:
        raise SystemExit("ispy: 'claude' not found, install Claude Code")
    events = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
    result = next((e for e in events if e.get("type") == "result"), None)
    if p.returncode or not result or result.get("is_error"):
        # Truncate error to prevent information leakage
        err = (p.stderr.strip() or str((result or {}).get("result", "")))[:500]
        raise SystemExit(f"ispy: claude failed: {err}")
    return sanitize_response(_json(result["result"]))


def claude_api(img, cfg):
    try:
        import anthropic
    except ImportError:
        raise SystemExit("ispy: install the extra: pip install 'ispy[api]'")
    r = anthropic.Anthropic().messages.create(
        model=cfg.get("model", "claude-opus-5-5"), max_tokens=16000,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.b64encode(_png(img)).decode()}},
            {"type": "text", "text": PROMPT}]}])
    if r.stop_reason == "refusal":
        raise SystemExit("ispy: model refused")
    return _json(next(b.text for b in r.content if b.type == "text"))


def ollama_url_ok(url):
    """HTTPS anywhere; plain HTTP only to this machine, so screenshots never cross the network unencrypted."""
    u = urlparse(url)
    return u.scheme == "https" or (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1", "::1"))


def ollama(img, cfg):
    url = cfg.get("ollama_url", "http://localhost:11434")
    if not ollama_url_ok(url):
        raise SystemExit("ispy: remote ollama must use HTTPS; plain HTTP only for localhost (set ollama_url in config)")
    url = url.rstrip("/") + "/api/generate"
    if cfg.get("ollama_ocr"):
        text = subprocess.run(["tesseract", "-", "-"], input=_png(img), capture_output=True).stdout.decode()
        body = {"model": cfg.get("ollama_text_model", "qwen2.5:7b"), "prompt": f"Quiz text (OCR):\n{text}\n\n{PROMPT}"}
    else:
        body = {"model": cfg.get("ollama_model", "qwen2.5vl:7b"), "prompt": PROMPT,
                "images": [base64.b64encode(_png(img)).decode()]}
    # Use HTTPS for remote URLs and respect SSL verification setting
    verify_ssl = cfg.get("ollama_verify_ssl", True)
    r = requests.post(url, json=body | {"stream": False, "format": "json"}, timeout=300, verify=verify_ssl)
    # Raise for HTTP errors but don't expose full response body
    if r.status_code < 200 or r.status_code >= 400:
        raise SystemExit(f"ispy: ollama returned status {r.status_code}")
    res = _json(r.json()["response"])
    return sanitize_response(res)


BACKENDS = {"claude-cli": claude_cli, "claude-api": claude_api, "ollama": ollama}
