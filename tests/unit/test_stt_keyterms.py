import httpx

from noisy_studio.listener import stt, stt_stream


class _Answer:
    status_code = httpx.codes.OK

    @staticmethod
    def json():
        return {"text": "Open the merge request for Kubernetes."}


def test_batch_recognition_sends_each_key_term_before_the_audio(monkeypatch):
    # Grok may ignore fields that come after the file, so the order matters.
    sent = {}

    def post(url, *, headers, files, data, timeout):
        sent["body"] = httpx.Request("POST", url, files=files, data=data).read().decode(errors="replace")
        return _Answer()

    monkeypatch.setattr(stt.httpx, "post", post)
    monkeypatch.setattr(stt.tts, "_api_key", lambda: "test-key")

    stt.transcribe(b"RIFF....", "en", ["merge request", "Kubernetes"])
    body = sent["body"]
    fields = [body.index('name="keyterm"\r\n\r\nmerge request'), body.index('name="keyterm"\r\n\r\nKubernetes'), body.index('name="file"')]

    assert fields == sorted(fields)


def test_live_recognition_asks_for_each_key_term_in_its_address(monkeypatch):
    opened = {}

    def connect(url, **_):
        opened["url"] = url
        raise OSError("stop here")

    monkeypatch.setattr(stt_stream, "connect", connect)
    monkeypatch.setattr(stt_stream.tts, "_api_key", lambda: "test-key")

    try:
        stt_stream.StreamingSession(16000, "pl", lambda _: None, keyterms=["merge request", "Acme & co"])
    except stt_stream.GrokStreamError:
        pass

    assert opened["url"].endswith("&language=pl&keyterm=merge+request&keyterm=Acme+%26+co")
