"""Answering backends. Each returns {question, answer, confidence, reason}."""
import base64, io, json, os, re, subprocess, tempfile
import requests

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
    fd, path = tempfile.mkstemp(suffix=".png")
    try:
        os.write(fd, _png(img)); os.close(fd)
        p = subprocess.run(["claude", "-p", f"Read the image file {path}. {PROMPT}",
                            "--model", cfg.get("cli_model", "haiku"),
                            "--allowedTools", "Read", "--output-format", "json"],
                           capture_output=True, text=True)
    except FileNotFoundError:
        raise SystemExit("ispy: 'claude' not found, install Claude Code")
    finally:
        os.unlink(path)
    if p.returncode:
        # Truncate error to prevent information leakage
        error_msg = str(p.stderr).strip()[:500] + "..." if len(str(p.stderr)) > 500 else str(p.stderr).strip()
        raise SystemExit(f"ispy: claude failed: {error_msg}")
    res = _json(json.loads(p.stdout)["result"])
    return sanitize_response(res)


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


def ollama(img, cfg):
    url = cfg.get("ollama_url", "http://localhost:11434") + "/api/generate"
    # Enforce HTTPS for remote Ollama instances to prevent man-in-the-middle attacks
    if not re.search(r'^https?://(localhost|127\.0\.0\.1|\[::1\]|\[fe80:.+\]):', url):
        raise SystemExit("ispy: remote ollama must use HTTPS or connect to localhost (set ollama_url in config)")
    if cfg.get("ollama_ocr"):
        text = subprocess.run(["tesseract", "-", "-"], input=_png(img), capture_output=True).stdout.decode()
        body = {"model": cfg.get("ollama_text_model", "qwen2.5:7b"), "prompt": f"Quiz text (OCR):\n{text}\n\n{PROMPT}"}
    else:
        body = {"model": cfg.get("ollama_model", "qwen2.5vl:7b"), "prompt": PROMPT,
                "images": [base64.b64encode(_png(img)).decode()]}
    # Use HTTPS for remote URLs and respect SSL verification setting
    verify_ssl = cfg.get("ollama_verify_ssl", True)
    cert_path = os.environ.get("SSL_CERT_FILE") or "/etc/ssl/cert.pem" if hasattr(os, 'environ') else None
    r = requests.post(url, json=body | {"stream": False, "format": "json"}, timeout=300, verify=verify_ssl)
    # Raise for HTTP errors but don't expose full response body
    if r.status_code < 200 or r.status_code >= 400:
        raise SystemExit(f"ispy: ollama returned status {r.status_code}")
    res = _json(r.json()["response"])
    return sanitize_response(res)


BACKENDS = {"claude-cli": claude_cli, "claude-api": claude_api, "ollama": ollama}
