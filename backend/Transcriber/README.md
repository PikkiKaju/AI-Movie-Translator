# Transcriber

Prosta lokalna transkrypcja angielskich plików MP3 z timestampami zdań.

## Wymagania

- Python 3.12
- FFmpeg 7 Shared
- WhisperX 3.8.6

Instalacja FFmpeg na Windowsie:

```powershell
winget install --id BtbN.FFmpeg.GPL.Shared.7.1 --exact
```

## Instalacja

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install whisperx
```

## Użycie

Przykład dla pliku uruchamianego obok `Transcriber.py`:

```python
from Transcriber import Transcriber

file = ... #path
transcriber = Transcriber()
audio = transcriber.load_audio(file)
transcription = transcriber.transcribe(audio, 8)

# transcriptionWithTimestamps = transcriber.add_word_timestamps(audio, transcription) # nie potrzebne

transcriber.save_result(transcription, "transcription.json")
```

Wynik zostanie zapisany w pliku `transcription.json`. Model zostanie pobrany automatycznie podczas pierwszego uruchomienia.

Przykład do aplikacji:

```python
# pierwsze uruchomienie - pobranie modelu lub załadowanie w przypadku kolejnych instalacji:
# pobranie modelu z internetu trwa: 2 minuty
# pierwsze uruchomienia trwa około 15 sekund (pobranie wag) + transkybcja
# każde kolejna transkybcja około 15 sekund dla minutowego fragmentu
transcriber = Transcriber()

# załadowanie audio

audio = transcriber.load_audio(file)

# transkrybcja(audio, chunkSize = 8) chunkSize = 8 (domyślnie) - ustawienie długości pojdeynczego audio w sekundach
transcription = transcriber.transcribe(audio, 8)
```

## struktua wyniku
```Json
[ ...
  {
  "text": String,
  "start": Float,
  "end": Float,
  "avg_logprob": Float32
  }, ...
]
```
