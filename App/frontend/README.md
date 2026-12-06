# Frontend AI-Movie-Translator

Interfejs React do logowania, przeglądania biblioteki i odtwarzania filmów z napisami.

Uruchom oba backendy zgodnie z [instrukcją główną](../../README.md), a następnie wykonaj
poniższe polecenia w tym katalogu.

```console
npm ci
npm run dev -- --port 5173 --strictPort
```

Vite przekazuje żądania `/api` do Django pod adresem `http://127.0.0.1:8000`. Jeśli Django
działa pod innym adresem, ustaw zmienną `DJANGO_API_URL` przed uruchomieniem Vite lub zapisz ją
w lokalnym pliku `.env.development.local` w tym katalogu. Dla Django na porcie 8003 wpisz
`DJANGO_API_URL=http://127.0.0.1:8003`.

Do sprawdzenia kodu i zbudowania aplikacji użyj `npm run lint` oraz `npm run build`.
