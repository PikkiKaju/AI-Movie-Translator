# Backend AI-Movie-Translator

Lokalny backend do generowania napisów do filmów dostosowanych do wybranego poziomu CEFR.

## Uruchamianie całej aplikacji

React korzysta z Django do logowania, obsługi biblioteki i zapisywania postępu oglądania. Django
przekazuje żądania pobierania filmów i generowania napisów do FastAPI. Oba serwery używają osobnych
baz SQLite. Pełny tryb korzysta z WhisperX, CEFR-BERT i modelu LLM do upraszczania napisów.
Django tworzy lokalną bazę `App/backend/db.local.sqlite3`. Ścieżkę można ustawić przez
`DJANGO_DB_PATH`.

Uruchom trzy procesy w oddzielnych terminalach.

1. W katalogu głównym skonfiguruj `.env` według `.env.example`. Uruchom serwer LM Studio
   z modelem podanym w `LLM_MODEL` oraz FastAPI na porcie 8002. Polecenie korzysta z Pythona 3.11.

   ```console
   uv run --locked --env-file .env --extra whisperx --extra cefr-bert uvicorn ai_movie_translator.main:create_app --factory --port 8002
   ```

   Przy każdym ponownym uruchomieniu użyj opcji `--env-file .env`, aby wczytać ustawienia
   modeli. Bez tych ustawień FastAPI generuje napisy testowe. Wcześniejsze wpisy w bibliotece
   wskazują na zadania utworzone przed zmianą trybu.

2. W katalogu `App/backend` wykonaj migracje i uruchom Django przez ASGI na porcie 8000.

   ```console
   uv run --no-project --python 3.12 --with-requirements requirements.txt python manage.py migrate
   uv run --no-project --python 3.12 --with-requirements requirements.txt uvicorn config.asgi:application --port 8000 --ws none
   ```

   Opcja `--ws none` wyłącza obsługę WebSocket w Uvicorn. Napisy korzystają z SSE przez HTTP,
   więc nadal są przesyłane na bieżąco.

3. W katalogu `App/frontend` uruchom aplikację React.

   ```console
   npm ci
   npm run dev -- --port 5173 --strictPort
   ```

Otwórz [aplikację](http://localhost:5173), załóż konto i dodaj plik MP4 lub link YouTube. Po
przygotowaniu filmu widok biblioteki uruchamia zadanie napisów. Django zapisuje powiązania filmu
i zadania z kontem, a odtwarzacz odbiera napisy przez SSE. Wymagania FFmpeg i środowiska JavaScript
opisano w kolejnych sekcjach.

W ustawieniach odtwarzacza wybierz napisy uproszczone, oryginalną transkrypcję, oba teksty
lub wyłącz napisy. Dla wcześniejszych filmów tekst oryginalny jest dostępny, jeśli zapisana
transkrypcja pozwala odtworzyć te same kwestie.

Usunięcie filmu z biblioteki usuwa wpis użytkownika. Plik i wyniki przetwarzania pozostają w danych
FastAPI.

Jeśli port 8000 jest zajęty, uruchom Django na innym porcie i ustaw zmienną `DJANGO_API_URL`
w terminalu uruchamiającym Vite. Gdy zmienisz port FastAPI, ustaw `PROCESSING_API_URL` dla Django.

## Uruchamianie backendu

Zainstaluj uv (https://docs.astral.sh/uv/getting-started/installation/) i uruchom poniższe polecenia
w katalogu głównym repozytorium, aby uruchomić tryb z adapterami testowymi:

```console
uv sync --locked
uv run uvicorn ai_movie_translator.main:create_app --factory --port 8002
```

Otwórz [endpoint `/api/health`](http://127.0.0.1:8002/api/health), aby sprawdzić, czy serwer może
wykonać zapytanie do SQLite. Jeśli baza jest dostępna, serwer zwróci `{"status":"ok"}`.
Aplikacja przygotowuje plik bazy danych `data/app.sqlite3` przy uruchomieniu.

## Transkrypcja przez WhisperX

Z katalogu głównego uruchom FastAPI z dodatkiem `whisperx`. Poniższe polecenia włączają
transkrypcję, a klasyfikacja CEFR i upraszczanie korzystają z adapterów testowych.

Linux i macOS:

```bash
CAPTION_TRANSCRIBER=whisperx uv run --locked --extra whisperx uvicorn ai_movie_translator.main:create_app --factory --port 8002
```

Windows (PowerShell):

```powershell
$env:CAPTION_TRANSCRIBER = "whisperx"
uv run --locked --extra whisperx uvicorn ai_movie_translator.main:create_app --factory --port 8002
```

WhisperX ładuje angielski model `base.en` na CPU przy pierwszej transkrypcji. Pierwsze
uruchomienie może pobrać wagi modelu. Zmienna `WHISPERX_MODEL` pozwala wybrać inny model,
np. `small.en`, lub wskazać katalog z zapisanym modelem. Na Windowsie zainstaluj wersję FFmpeg
z bibliotekami współdzielonymi (wydanie „shared”) i dodaj jej katalog `bin` do `PATH`.
Pakiety PyTorch wymagane przez ten dodatek są dostępne dla Windows x64 i macOS na Apple Silicon.

Aby sprawdzić transkrypcję w aplikacji, dodaj film ponownie i wybierz C2. Na tym poziomie
odtwarzacz pokaże rozpoznany tekst. Wcześniejszy wpis w bibliotece nadal wskazuje na poprzednie
zadanie. Nowa transkrypcja jest zapisywana osobno od testowej i może posłużyć do wygenerowania
napisów na innym poziomie.

## Klasyfikacja przez CEFR-BERT

Kod klasyfikatora, przykład uruchomienia i notatnik treningowy są w katalogu
`backend/cefr_classifier`.

Ustaw `CEFR_MODEL_ID` w pliku `.env` zgodnie z plikiem `.env.example`. Wartością może być
identyfikator modelu Hugging Face albo ścieżka do lokalnego modelu z etykietami od A1 do C2.
W przypadku modelu zespołu `Azymut/cefr-bert` ustaw także `HF_TOKEN` z konta mającego dostęp
do plików modelu. Jeśli serwer zwraca HTTP 403, sprawdź dostęp na stronie modelu.
Do sprawdzenia połączenia modułów można jawnie wybrać model publiczny
`hafidev/bert-base-uncased-cefr-text-classification-beta-v1` jako `CEFR_MODEL_ID`.

Aby włączyć WhisperX i CEFR-BERT, uruchom FastAPI z katalogu głównego:

```bash
CAPTION_TRANSCRIBER=whisperx CAPTION_CLASSIFIER=cefr-bert uv run --locked --env-file .env --extra whisperx --extra cefr-bert uvicorn ai_movie_translator.main:create_app --factory --port 8002
```

W PowerShell ustaw zmienne przed uruchomieniem:

```powershell
$env:CAPTION_TRANSCRIBER = "whisperx"
$env:CAPTION_CLASSIFIER = "cefr-bert"
uv run --locked --env-file .env --extra whisperx --extra cefr-bert uvicorn ai_movie_translator.main:create_app --factory --port 8002
```

CEFR-BERT ocenia tekst źródłowy i przepisane kwestie. Aby sprawdzić samą klasyfikację, ustaw
`CAPTION_TRANSCRIBER=mock` i `CAPTION_SIMPLIFIER=mock` oraz pomiń dodatek `whisperx`.
Zmiana klasyfikatora tworzy osobne zadania napisów i wykorzystuje zapisane transkrypcje,
jeśli model transkrypcji się nie zmienił.

## Przesyłanie i odtwarzanie filmów

Zainstaluj [FFmpeg](https://ffmpeg.org/download.html) i sprawdź dostępność `ffprobe` poleceniem
`ffprobe -version`. API przyjmuje pliki MP4 z obrazem H.264 i dźwiękiem AAC.

Po uruchomieniu backendu prześlij plik w polu `file`. W PowerShell użyj polecenia `curl.exe`.

```console
curl -F "file=@film.mp4" http://127.0.0.1:8002/api/media
```

Odpowiedź `201` zawiera identyfikator `media_id`, czas trwania w sekundach i `playback_url`.
Endpoint `GET /api/media/{media_id}` zwraca metadane filmu. Otwórz `playback_url` w przeglądarce
pod tym samym adresem serwera, aby odtworzyć film. Endpoint odtwarzania obsługuje nagłówek `Range`,
więc odtwarzacz może przewijać do wybranego miejsca. Pliki są zapisywane lokalnie w `data/videos/`.

## Dodawanie filmów z YouTube z yt-dlp

Endpoint `POST /api/media/from-url` przyjmuje link HTTPS do pojedynczego filmu, w tym YouTube
Shorts i skrócone linki `youtu.be`. Podstaw identyfikator filmu w miejscu `VIDEO_ID`.

```console
curl -H "Content-Type: application/json" -d '{"url":"https://www.youtube.com/watch?v=VIDEO_ID"}' http://127.0.0.1:8002/api/media/from-url
```

Odpowiedź `202` zawiera `media_id` i stan `queued`. Sprawdzaj `GET /api/media/{media_id}`.
Stan `downloading` oznacza pobieranie lub przygotowywanie MP4, `ready` zawiera `playback_url`
i czas trwania, a `failed` zawiera opis błędu w polu `error`. Po uzyskaniu stanu `ready`
możesz odtwarzać film i utworzyć zadanie napisów tak samo jak dla przesłanego pliku MP4.

## Joby generowania napisów i strumień SSE

Do procesowania audio potrzebny jest `ffmpeg` - sprawdź, czy masz go zainstalowanego przez 
`ffmpeg -version`, jeśli nie - zainstaluj. 
Backend wycina z filmu 45-sekundowe fragmenty audio z dodatkowym marginesem do 3 sekund po obu stronach. 

Po przesłaniu filmu podstaw jego `media_id` w poniższym adresie i utwórz zadanie.

```console
curl -H "Content-Type: application/json" -d '{"target_cefr":"A2"}' http://127.0.0.1:8002/api/media/MEDIA_ID/jobs
```

Odpowiedź `202` zawiera identyfikator `job_id`. Domyślny język to `en`.

- `GET /api/jobs/{job_id}` zwraca stan zadania, `ready_through` i liczbę kwestii powyżej celu.
  `ready_through` to czas filmu w sekundach, do którego napisy są gotowe. Zwiększa się również
  po przetworzeniu fragmentów bez dialogu.
- `GET /api/jobs/{job_id}/events` przesyła zdarzenia SSE. Pole `type` przyjmuje wartość
  `subtitle_chunk`, `processing_complete` lub `processing_failed`. Każda paczka `subtitle_chunk`
  ma identyfikator SSE, numer `sequence`, `ready_through` i tablicę `cues` z czasami względem filmu.
  Pole `text` zawiera wersję uproszczoną, a `original_text` zawiera tekst przed uproszczeniem,
  jeśli oryginalna kwestia jest dostępna.
- Po wznowieniu połączenia nagłówek `Last-Event-ID` wskazuje ostatnią odebraną paczkę. Przeglądarka
  ustawia go przy ponownym połączeniu przez `EventSource`. Zamknij `EventSource` po zdarzeniu
  końcowym. W terminalu strumień można podejrzeć poleceniem `curl -N` z adresem endpointu zdarzeń.
- Wybór kolejnego poziomu CEFR dla tego samego filmu wykorzystuje zapisane fragmenty transkrypcji.
  Po błędzie lub przerwaniu przetwarzania utwórz nowe zadanie dla tego samego filmu i poziomu.

## Upraszczanie napisów

Klient korzysta z endpointu Chat Completions. Wybierz model obsługujący odpowiedzi według schematu
JSON. Przy uruchamianiu aplikacji ustaw `CAPTION_SIMPLIFIER=llm`, `LLM_PROVIDER`
i `LLM_MODEL` w pliku `.env`. Przy zmianie modelu zastąp dotychczasowy wpis `LLM_MODEL`.
Zmiana modelu lub adresu usługi tworzy nowe zadanie napisów z wykorzystaniem zapisanej transkrypcji.

| Dostawca | `LLM_PROVIDER` | Domyślny `LLM_BASE_URL` | `LLM_API_KEY` |
| --- | --- | --- | --- |
| LM Studio | `lm_studio` (domyślnie) | `http://127.0.0.1:1234/v1` | Opcjonalny |
| OpenAI | `openai` | `https://api.openai.com/v1` | Wymagany |
| OpenRouter | `openrouter` | `https://openrouter.ai/api/v1` | Wymagany |

W LM Studio uruchom lokalny serwer i załaduj model.

W przypadku OpenAI lub OpenRouter ustaw identyfikator modelu i klucz danego dostawcy w `.env`.

Moduł `text_simplifier.simplifier` przyjmuje angielskie kwestie z czasami w sekundach,
poziomem źródłowym i wybranym poziomem docelowym. Przepisuje jedynie trudniejsze kwestie,
zachowując identyfikatory, czasy i kolejność. Klasyfikator sprawdza przeredagowany tekst.
Pole `above_target` wskazuje kwestie, które według klasyfikatora nadal przekraczają cel.

Poniższy przykład można uruchomić przez `uv run python przyklad.py` po zapisaniu go w pliku.
Stała ocena `A2` w tym przykładzie służy wyłącznie do sprawdzenia połączenia z LM Studio.

```python
import asyncio
from collections.abc import Sequence

from httpx2 import AsyncClient

from text_simplifier.llm_client import ChatCompletionsClient
from text_simplifier.simplifier import CEFRLevel, SourceCue, SubtitleSimplifier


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
