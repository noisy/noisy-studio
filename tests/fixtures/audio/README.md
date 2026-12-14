# Capture samples

`lux-2.wav` is the project's [generated “on it!” demo line](../../../dashboard/src/components/marketing/crew-voice/README.md).
The PCM is pinned to keep the near-threshold case independent of the MP3 decoder on the test machine.
The tests only need the Python standard library to read it. To regenerate from the repository root:

```sh
ffmpeg -i dashboard/public/crew-voice/lux-2.mp3 -ac 1 -ar 16000 -c:a pcm_s16le -bitexact -map_metadata -1 tests/fixtures/audio/lux-2.wav
```
