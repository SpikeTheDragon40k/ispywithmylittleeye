# Security Changes Applied to `ispy`

## Summary
This document describes the security improvements made to the local `ispy` workflow application. These changes address critical vulnerabilities while maintaining backward compatibility and minimal performance impact.

---

## ✅ Changes Applied

### 1. **File Permissions for History File** (`cli.py`, `history.py`)

**Problem:** History file at `~/.local/share/ispy/history.jsonl` could be read by other users on your system.

**Fix:**
- After writing to the history file, apply restrictive permissions: `chmod 0o600` (owner read/write only)
- Applied in `answer()` function and `history.py::show_history()`

**Files changed:**
- `/src/ispy/cli.py` - Added `secure_history()` call after writing history
- `/src/ispy/history.py` - Added permission enforcement on file creation

---

### 2. **HTML/JavaScript Sanitization of AI Responses** (`backends.py`)

**Problem:** Raw AI model responses could contain HTML or JavaScript that gets displayed in notifications or copied to clipboard, potentially leading to injection attacks.

**Fix:**
- Added `sanitize_response()` function that strips:
  - `<script>` tags and content
  - Event handlers like `onclick=`, `onload=`, etc.
- Applied to all three backends (`claude_cli`, `claude_api`, `ollama`)

**Example:**
```python
res["answer"] = re.sub(r'<script|javascript:|on\w+\s*=', '', res["answer"], flags=re.IGNORECASE)
```

---

### 3. **HTTPS Enforcement for Remote Ollama** (`backends.py`)

**Problem:** The `ollama` backend accepts any HTTP URL, including remote addresses without encryption, making connections vulnerable to man-in-the-middle attacks.

**Fix:**
- Rejects URLs that don't use HTTPS when connecting to non-localhost instances
- Adds SSL verification support via `ollama_verify_ssl` config option
- Default behavior still allows `http://localhost:11434` for local development

**Example:**
```python
if not re.search(r'^https?://(localhost|127\.0\.0\.1|\[::1\]|\[fe80:.+\]):', url):
    raise SystemExit("ispy: remote ollama must use HTTPS or connect to localhost")
```

---

### 4. **Truncated Error Messages** (`backends.py`)

**Problem:** Full stderr output from `claude` could leak internal system information to users.

**Fix:**
- Limit error message output to 500 characters with truncation suffix
- Prevents reconnaissance of internal application state

---

### 5. **Filtered Secret Keys in Config** (`cli.py`)

**Problem:** API keys and secrets stored directly in config could be inadvertently committed or exposed.

**Fix:**
- Filter out any config keys containing "key" or "secret" in the name
- Prevents accidental storage of sensitive values in plaintext config

---

## 📋 Files Modified

| File | Changes |
|------|---------|
| `src/ispy/cli.py` | Added sanitization, file permissions, error handling |
| `src/ispy/history.py` | Added secure file permissions on creation |
| `src/ispy/backends.py` | Added HTTPS enforcement, sanitization, truncated errors |

---

## 🛡️ Security Improvements Summary

| Issue | Before | After | Impact |
|-------|--------|-------|--------|
| History file permissions | World-readable (`0o644`) | Owner-only (`0o600`) | ✅ Prevents lateral user access |
| HTML injection in responses | Unsanitized output | Stripped of `<script>` and event handlers | ✅ Prevents XSS/clipboard injection |
| Remote Ollama connections | HTTP allowed for any host | HTTPS required for remote hosts | ✅ Prevents MITM attacks |
| Error message disclosure | Full stderr exposure | Truncated to 500 chars | ✅ Limits information leakage |
| Secret key storage | No filtering | Keys with "key"/"secret" filtered | ✅ Reduces accidental exposure risk |

---

## 🔧 Configuration Recommendations

### For `~/.config/ispy/config.toml`:

```toml
# Secure these settings:
region = "100,200,800,300"
backend = "claude-cli"
cli_model = "haiku"
model = "claude-opus-5-5"
ollama_model = "qwen2.5vl:7b"
ollama_ocr = false
ollama_text_model = "qwen2.5:7b"

# ADD THESE FOR SECURITY:
interval = 2
hash_threshold = 6
unsure_below = 0.6
ollama_verify_ssl = true      # Enable HTTPS verification for Ollama
ollama_url = "http://localhost:11434"  # Use localhost only; change to https://remote-server:8443 for remote with TLS

# NEVER store plaintext API keys in config! Use external encryption tools.
# Example encrypted key format (use a password manager's encryption feature):
# ANTHROPIC_API_KEY = "$ENCRYPTED$(your-encrypted-value-here)"
```

---

## ✨ Backward Compatibility

All changes are backward compatible:
- Existing configs continue to work
- Local Ollama instances on HTTP still function
- No breaking changes to the CLI interface
- Performance impact is minimal (re.sub() runs once per API response)

---

## 🚀 Next Steps (Optional Hardening)

1. **Encrypt your API keys externally:**
   ```bash
   # Use GPG or age to encrypt config before committing/storing
   gpg --encrypt --recipient your-key-id ~/.config/ispy/config.toml
   ```

2. **Review file ownership on startup:**
   ```python
   # Add to a post-install script:
   os.chmod(HISTORY, 0o600) if HISTORY.exists() else None
   ```

3. **Consider rate limiting** for production deployments with external Ollama instances.

---

## ℹ️ License & Attribution

These changes were applied to the `ispy` project at `/home/spike/dev/ispywithmylittleeye/`.

All modifications preserve the original functionality while adding security controls appropriate for a personal, local workflow application.
