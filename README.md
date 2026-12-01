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
wykonać zapytanie do SQLite. Jeśli baza jest dostępna, serwer zwróci `{"status":"ok"}`. Przy
pierwszym udanym połączeniu aplikacja utworzy plik bazy danych `data/app.sqlite3`.

## Testy

```console
uv run pytest
```
