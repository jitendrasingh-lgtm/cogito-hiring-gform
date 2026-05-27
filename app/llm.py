import os, tempfile
from groq import Groq

_client = None

def get_client():
    global _client
    if not _client:
        key = os.getenv("GROQ_API_KEY")
        if not key:
            return None
        _client = Groq(api_key=key)
    return _client

def chat(messages: list, system: str = None, json_mode: bool = False) -> str:
    """Single entry point for all LLM calls. Set LLM_MODEL env var to upgrade model."""
    client = get_client()
    if not client:
        print("[LLM] No GROQ_API_KEY — returning fallback")
        return '{"error": "no_api_key"}' if json_mode else "Main abhi available nahi hoon. Baad mein try karein."
    try:
        kwargs = {
            "model": os.getenv("LLM_MODEL", "llama-3.1-8b-instant"),
            "messages": ([{"role": "system", "content": system}] if system else []) + messages,
            "max_tokens": 1000,
            "temperature": 0.3,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        return get_client().chat.completions.create(**kwargs).choices[0].message.content
    except Exception as e:
        print(f"[LLM ERROR] {e}")
        return '{"error": "llm_failed"}' if json_mode else "Kuch problem aayi. Dobara try karein."

def transcribe(audio_bytes: bytes) -> str:
    """Transcribe audio via Groq Whisper. Forces Hindi to prevent hallucination in other languages."""
    client = get_client()
    if not client:
        return ""
    # Reject suspiciously small blobs (silence / no mic) — Whisper hallucinates on these
    if len(audio_bytes) < 2000:
        print(f"[TRANSCRIBE] Audio too small ({len(audio_bytes)} bytes) — skipping")
        return ""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as f:
        f.write(audio_bytes)
        tmp = f.name
    try:
        with open(tmp, "rb") as f:
            result = client.audio.transcriptions.create(
                file=("audio.webm", f),
                model="whisper-large-v3-turbo",
                language="hi",
                prompt="Hinglish interview. Hindi aur English mixed speech. BPO data entry job candidate.",
            )
        text = result.text.strip()
        print(f"[TRANSCRIBE] {len(audio_bytes)}b → '{text[:80]}'")
        return text
    except Exception as e:
        print(f"[TRANSCRIBE ERROR] {e}")
        return ""
    finally:
        import os as _os; _os.unlink(tmp)

# UPGRADE PATH (no other file changes needed):
# To use Claude Haiku: set LLM_MODEL=claude-haiku-3-5-20251001
# Then swap Groq client to Anthropic client in get_client() above
