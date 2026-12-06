# AI-Movie-Translator

Aplikacja odtwarza pliki MP4 i filmy z YouTube z angielskimi napisami uproszczonymi
do wybranego poziomu CEFR.

## Uruchomienie aplikacji

Potrzebujesz `uv`, Node.js z npm i FFmpeg z poleceniami `ffmpeg` oraz `ffprobe`.
W katalogu głównym utwórz plik `.env` na podstawie `.env.example`
i uzupełnij `HF_TOKEN` z konta mającego dostęp do `Azymut/cefr-bert`.

Otwórz trzy terminale w katalogu głównym repozytorium.

### Podłączenie do LLM

W pliku `.env` wybierz dostawcę i ustaw identyfikator modelu. Użyj modelu, który obsługuje odpowiedzi
według schematu JSON.

```dotenv
CAPTION_SIMPLIFIER=llm
LLM_PROVIDER=openrouter # lm_studio, openai lub openrouter
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=identyfikator-dostawcy/identyfikator-modelu
LLM_API_KEY=klucz_api
```

### 1. FastAPI

```console
uv run --locked --env-file .env --extra whisperx --extra cefr-bert uvicorn ai_movie_translator.main:create_app --factory --port 8002
```

### 2. Django

```console
cd App/backend
uv run --no-project --python 3.12 --with-requirements requirements.txt python manage.py migrate
uv run --no-project --python 3.12 --with-requirements requirements.txt uvicorn config.asgi:application --port 8003 --ws none
```

Migracje wykonaj przy pierwszym uruchomieniu i po zmianach schematu bazy.

### 3. React

W katalogu `App/frontend` utwórz plik `.env.development.local` z:

```dotenv
DJANGO_API_URL=http://127.0.0.1:8003
```

a potem w terminalu:

```console
cd App/frontend
npm ci
npm run dev -- --port 5173 --strictPort
```

`npm ci` uruchom przy pierwszej instalacji lub po zmianie zależności.

Otwórz `http://localhost:5173`, załóż konto lub zaloguj się i dodaj MP4 albo link do YouTube. 
W ustawieniach odtwarzacza można wybrać napisy uproszczone, oryginalne, lub obie wersje jednocześnie.
