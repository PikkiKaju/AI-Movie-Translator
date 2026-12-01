# Backend AI-Movie-Translator

Lokalny backend do generowania napisów do filmów dostosowanych do wybranego poziomu CEFR.

## Uruchamianie backendu

Zainstaluj uv (https://docs.astral.sh/uv/getting-started/installation/) i uruchom poniższe polecenia
w katalogu głównym repozytorium:

```console
uv sync --locked
uv run uvicorn ai_movie_translator.main:create_app --factory
```

Otwórz [endpoint `/api/health`](http://127.0.0.1:8000/api/health), aby sprawdzić, czy serwer może
wykonać zapytanie do SQLite. Jeśli baza jest dostępna, serwer zwróci `{"status":"ok"}`.
Aplikacja przygotowuje plik bazy danych `data/app.sqlite3` przy uruchomieniu.

## Przesyłanie i odtwarzanie filmów

Zainstaluj [FFmpeg](https://ffmpeg.org/download.html) i sprawdź dostępność `ffprobe` poleceniem
`ffprobe -version`. API przyjmuje pliki MP4 z obrazem H.264 i dźwiękiem AAC.

Po uruchomieniu backendu prześlij plik w polu `file`. W PowerShell użyj polecenia `curl.exe`.

```console
curl -F "file=@film.mp4" http://127.0.0.1:8000/api/media
```

Odpowiedź `201` zawiera identyfikator `media_id`, czas trwania w sekundach i `playback_url`.
Endpoint `GET /api/media/{media_id}` zwraca metadane filmu. Otwórz `playback_url` w przeglądarce
pod tym samym adresem serwera, aby odtworzyć film. Endpoint odtwarzania obsługuje nagłówek `Range`,
więc odtwarzacz może przewijać do wybranego miejsca. Pliki są zapisywane lokalnie w `data/videos/`.

## Upraszczanie napisów

Klient korzysta z endpointu Chat Completions. Wybierz model obsługujący odpowiedzi według schematu
JSON i ustaw parametr `provider`.

| Dostawca | `provider` | Domyślny `base_url` | `api_key` |
| --- | --- | --- | --- |
| LM Studio | `lm_studio` (domyślnie) | `http://127.0.0.1:1234/v1` | Opcjonalny |
| OpenAI | `openai` | `https://api.openai.com/v1` | Wymagany |
| OpenRouter | `openrouter` | `https://openrouter.ai/api/v1` | Wymagany |

W LM Studio uruchom lokalny serwer i załaduj model.

W przypadku OpenAI lub OpenRouter podaj odpowiedni `provider`, model i klucz w argumencie `api_key`.
Klucz możesz pobrać ze zmiennej środowiskowej `OPENAI_API_KEY` lub `OPENROUTER_API_KEY`.

Moduł `ai_movie_translator.simplifier` przyjmuje angielskie kwestie z czasami w sekundach,
poziomem źródłowym i wybranym poziomem docelowym. Przepisuje jedynie trudniejsze kwestie,
zachowując identyfikatory, czasy i kolejność. Klasyfikator sprawdza przeredagowany tekst.
Pole `above_target` wskazuje kwestie, które według klasyfikatora nadal przekraczają cel.

Poniższy przykład można uruchomić przez `uv run python przyklad.py` po zapisaniu go w pliku.
Stała ocena `A2` w tym przykładzie służy wyłącznie do sprawdzenia połączenia z LM Studio.

```python
import asyncio
from collections.abc import Sequence

from httpx2 import AsyncClient

from ai_movie_translator.llm_client import ChatCompletionsClient
from ai_movie_translator.simplifier import CEFRLevel, SourceCue, SubtitleSimplifier


async def classify(texts: Sequence[str]) -> list[CEFRLevel]:
    return [CEFRLevel.A2 for _ in texts]


async def main() -> None:
    cue = SourceCue(
        id=1,
        start=0.0,
        end=3.0,
        text="The departure was postponed due to unforeseen circumstances.",
        source_level=CEFRLevel.B2,
    )
    async with AsyncClient(timeout=60) as http:
        client = ChatCompletionsClient(http, model="identyfikator-modelu")
        result = await SubtitleSimplifier(client, classify).simplify([cue], CEFRLevel.A2)
        print(result[0].model_dump_json())


asyncio.run(main())
```
