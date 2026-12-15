from ispy.backends import ollama_url_ok

def test_ollama_url_ok():
    for ok in ("http://localhost:11434", "http://127.0.0.1:11434/", "http://[::1]:11434", "https://gpu.example.com", "https://10.0.0.5:11434"):
        assert ollama_url_ok(ok), ok
    for bad in ("http://10.0.0.5:11434", "http://localhost.evil.com", "ftp://localhost", "localhost:11434", "http://127.0.0.1.evil.com"):
        assert not ollama_url_ok(bad), bad
