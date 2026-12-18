# Uruchomienie

Asystent to jeden proces Pythona. Rozmawia z Ollamą (model i embeddingi) oraz z Qdrantem (baza wektorów). Testy jednostkowe nie potrzebują żadnego z tych serwerów.

Polecenia poniżej zakładają katalog repozytorium i PowerShell. Gdy na komputerze jest `uv`, uruchamiaj przez `uv run`. Wtedy używane jest lokalne środowisko `.venv`.

## Co przygotować na maszynie

Skrypt instalacyjny niczego nie zgaduje po cichu:

| Składnik | Kto go wnosi |
| --- | --- |
| Python 3.11 lub nowszy na PATH | ręcznie, z [python.org](https://www.python.org/downloads/). Zaznacz dodanie do PATH. Skrypt szuka `python`, potem `py -3.12` i `py -3.11`. |
| `uv` | zalecane. Gdy go nie ma, skrypt tworzy `.venv` i woła `pip install -e ".[dev]"`. |
| Ollama i modele z `.env` | skrypt, przez `winget` (`Ollama.Ollama`), jeśli serwer na `OLLAMA_BASE_URL` nie odpowiada i adres jest lokalny. Potem `ollama pull`. |
| Qdrant | osobno. Skrypt go nie stawia, dopóki nie podasz `-StartQdrant`. Dockera nie instaluje. |
| Docker Desktop | ręcznie, tylko gdy Qdrant ma iść w kontenerze. Na Windows silnik zwykle wymaga WSL2. Gdy `docker` jest na PATH, a demon milczy, najpierw uruchom Docker Desktop. |

Druga maszyna dostaje to samo: Python, klon repozytorium, ten skrypt. Plik `.env` powstaje jako kopia `.env.example` tylko wtedy, gdy jeszcze go nie ma. Istniejącego skrypt nie nadpisuje.

## Instalacja

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

Przydatne przełączniki:

- `-SkipModels` — nie woła `ollama pull`. Modele zostają takie, jakie już są.
- `-StartQdrant` — gdy lokalny Qdrant milczy, a Docker działa, uruchamia kontener `jr-ai-rag-qdrant` (obraz `qdrant/qdrant`, porty 6333 i 6334, nazwany wolumen na dane).

Na końcu skrypt wypisuje cztery listy: co już było, co uzupełnił, czego nie ruszał i co zostało do zrobienia. Kod wyjścia 1 oznacza, że coś z ostatniej listy blokuje pracę. Pełny opis: `Get-Help .\scripts\install.ps1 -Full`.

Sprawdzenie serwisów po instalacji:

- Ollama: w przeglądarce `http://127.0.0.1:11434` zwraca informację, że serwer działa.
- Qdrant: `http://127.0.0.1:6333/healthz` zwraca potwierdzenie healthz.

Sam skrypt można puścić drugi raz. Przy zgodnym środowisku niczego nie instaluje od nowa.

## Parametry

Wszystko, co da się zmienić bez edycji kodu, jest w `.env`. Program czyta ten plik z bieżącego katalogu. Zmienna środowiska ma pierwszeństwo przed plikiem, więc jednorazowe porównanie da się zrobić tak:

```powershell
$env:TOP_K = "2"
uv run jr-rag eval
Remove-Item Env:TOP_K
```

| Parametr | Domyślnie | Po co |
| --- | --- | --- |
| `CORPUS_ROOT` | `./data/sample_corpus` | Katalog, poza który indeksowanie nie wyjdzie. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Adres Ollama. |
| `OLLAMA_LLM_MODEL` | `llama3.1` | Model odpowiedzi. |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Model wektorów. Pytanie i dokumenty muszą używać tego samego. |
| `QDRANT_URL` | `http://127.0.0.1:6333` | Adres Qdrant. |
| `QDRANT_COLLECTION` | `tech_docs` | Nazwa kolekcji. |
| `CHUNK_SIZE` | `1000` | Długość okna w znakach. |
| `CHUNK_OVERLAP` | `150` | Zakładka okien. Musi być mniejsza niż `CHUNK_SIZE`. |
| `TOP_K` | `5` | Ile fragmentów trafia do odpowiedzi. |
| `MIN_SCORE` | puste | Puste: nie odcinaj po wyniku, tylko po pustej liście. Liczba: słabsze trafienie kończy się brakiem podstawy. |
| `HIGH_SCORE` | `0.75` | Od tego wyniku i przy cytowaniu etykieta pewności to `high`. |
| `TEMPERATURE` | `0` | Losowość modelu. Zero trzyma odpowiedź bliżej źródeł. |
| `REQUEST_TIMEOUT_S` | `60` | Limit czasu jednego wywołania Ollama albo Qdrant. |
| `EMBED_BATCH_SIZE` | `16` | Ile fragmentów na jedno żądanie embeddingów. |
| `MAX_CONTEXT_CHARS` | `6000` | Limit znaków wkładanych do promptu. Słabsze trafienia odpadają. |
| `EXCERPT_CHARS` | `240` | Długość urywka w cytowaniu. |
| `API_HOST` | `127.0.0.1` | Adres nasłuchu. Domyślnie tylko ten komputer. |
| `API_PORT` | `8000` | Port HTTP. |
| `LOG_LEVEL` | `INFO` | Poziom logów (`logging`). |

Po zmianie `CHUNK_SIZE`, `CHUNK_OVERLAP` albo modelu embeddingów trzeba zindeksować korpus ponownie. Stare punkty znikają dopiero przy zapisie danego pliku. Gdy nowy model ma inną długość wektora niż kolekcja, program zgłasza błąd konfiguracji i kolekcji nie kasuje. Wtedy ustaw inną `QDRANT_COLLECTION` i zindeksuj od nowa.

## Indeks, pytanie, ewaluacja, serwer

Ścieżka indeksowania jest liczona od `CORPUS_ROOT`. Przy domyślnym korpusie przykładowym cały katalog to `.`, a nie `data/sample_corpus` (to szukałoby drugiego takiego folderu w środku).

```powershell
uv run jr-rag ingest .
uv run jr-rag query "Z jakiej bazy korzysta Atlas?"
uv run jr-rag eval
uv run jr-rag serve
```

`ingest` wypisuje liczbę plików, fragmentów i pominiętych. Drugi przebieg tych samych plików podmienia punkty, nie dokłada duplikatów. `--system` i `--doc-type` ustawiają metadane, gdy plik Markdown nie ma ich w bloku `---` na początku.

`query` wypisuje treść, flagę `insufficient_context`, etykietę pewności, `top_score` i cytowania (plik, sekcja albo strona, identyfikator fragmentu). Te same przełączniki `--system` i `--doc-type` zawężają wyszukiwanie. Puste oznacza brak filtra.

Pierwsze pytanie po starcie Ollama bywa wolniejsze: model wchodzi do pamięci. Kolejne są krótsze.

`eval` zadaje pytania z `evals/questions.yaml` i zapisuje `evals/last_report.json` (ten plik nie wchodzi do gita). Na końcu są trzy udziały: trafienie pliku, zgodność flagi braku wiedzy, fakty w treści odpowiedzi. Ewaluacja woła prawdziwą Ollamę i Qdrant, więc korpus musi być już zindeksowany.

`serve` trzyma proces na `API_HOST`:`API_PORT`.

Bez `uv` te same polecenia idą przez `.venv\Scripts\jr-rag.exe`.

## Inna dokumentacja

Nowe pliki mogą leżeć w `data/sample_corpus` albo w innym katalogu wskazanym przez `CORPUS_ROOT`. Samo skopiowanie nic nie zmienia w odpowiedziach: Qdrant trzyma poprzedni indeks, dopóki nie uruchomisz indeksowania.

Dopuszczalne rozszerzenia to `.md`, `.txt` i `.pdf`. Inne są pomijane, tak samo jak pliki, których nazwa zaczyna się od kropki.

- **`.md`** — UTF-8. Nagłówki `#` dzielą tekst na sekcje. Opcjonalny blok między `---` na początku pliku może podać `system`, `doc_type` i `doc_date` (`RRRR-MM-DD`). Pozostałe pola z bloku są ignorowane.
- **`.txt`** — UTF-8, bez bloku metadanych i bez podziału po nagłówkach.
- **`.pdf`** — plik z warstwą tekstu. Program czyta go strona po stronie. Skan bez tekstu daje pusty dokument.

Ścieżka musi leżeć wewnątrz `CORPUS_ROOT`. Przy domyślnym katalogu cały korpus to nadal `uv run jr-rag ingest .`

1. Włóż pliki do katalogu korpusu albo zmień `CORPUS_ROOT` w `.env`.
2. Ustaw nową `QDRANT_COLLECTION`, na przykład `moje_dokumenty`. Indeks kasuje stare punkty tylko dla pliku, który właśnie zapisuje. Plik usunięty albo o innej nazwie zostałby w poprzedniej kolekcji i mógłby wracać w odpowiedziach.
3. Uruchom `uv run jr-rag ingest .`
4. Gdy `jr-rag serve` już działał, zatrzymaj go i uruchom ponownie, żeby wczytał nowy `.env`.

Potem pytanie idzie tak samo: `uv run jr-rag query` albo **POST /query** na stronie `/docs`. `jr-rag eval` zostaw przy korpusie Atlasa. Pytania w `evals/questions.yaml` sprawdzają tamte pliki, nie nową dokumentację.

## API

Serwer wystawia trzy ścieżki.

`GET /health` zwraca 200, gdy Ollama i Qdrant odpowiadają, inaczej 503. W treści widać stan każdego z nich osobno (`ok` albo `unavailable`).

`POST /ingest` przyjmuje `paths` (lista, co najmniej jeden element) oraz opcjonalnie `system` i `doc_type`.

`POST /query` przyjmuje `question` (niepuste) oraz opcjonalnie `system`, `doc_type` i `top_k` (1–20). Brak `top_k` bierze wartość z `.env`.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ingest -Method Post -ContentType "application/json" -Body '{"paths":["."]}'
Invoke-RestMethod http://127.0.0.1:8000/query -Method Post -ContentType "application/json" -Body '{"question":"Z jakiej bazy korzysta Atlas?"}'
```

Błąd wraca jako JSON z polem `detail`. Puste pytanie to 422, ścieżka poza korpusem to 400, brak pliku to 404, awaria Ollama albo Qdrant to 502, przekroczony czas to 504.

## Testy

```powershell
uv run pytest
uv run ruff check src tests evals
```

`pytest` używa fałszywej bazy i fałszywego modelu. Ollama i Qdrant mogą być wyłączone. Konfiguracja pomija testy oznaczone `integration`. W tym repozytorium takich testów nie ma: żywy przebieg jest osobno, przez `jr-rag query` i `jr-rag eval`.

Bez `uv`: `.venv\Scripts\pytest.exe` i `.venv\Scripts\ruff.exe check src tests evals`.

## Wystawienie na zewnątrz

Aplikacja .NET albo PHP nie jest potrzebna. Proces `jr-rag serve` zostaje na `127.0.0.1:8000`, a serwer WWW na tej samej maszynie przekazuje do niego żądania. Logika odpowiedzi zostaje w Pythonie.

Proxy powinno mieć limit czasu co najmniej taki jak `REQUEST_TIMEOUT_S`, bo pytanie czeka na model. `GET /health` nadaje się jako sprawdzenie, czy oba serwisy żyją.

Nginx:

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_read_timeout 60s;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

Apache z włączonym `mod_proxy`:

```apache
ProxyPreserveHost On
ProxyPass / http://127.0.0.1:8000/
ProxyPassReverse / http://127.0.0.1:8000/
ProxyTimeout 60
```

IIS robi to samo przez URL Rewrite i Application Request Routing: reguła przekazuje ścieżkę na `http://127.0.0.1:8000`. Aplikacja Pythona tych nagłówków nie czyta. Wystarcza, że proxy dowiezie `GET` i `POST` do trzech ścieżek powyżej.

## Uruchomienie w przeglądarce
Najpierw w katalogu repozytorium uruchom serwer:

uv run jr-rag serve

Potem w przeglądarce:

1. Otwórz http://127.0.0.1:8000/docs.
2. Rozwiń POST /query i kliknij Try it out.
3. W polu treści wklej:
{
  "question": "Z jakiej bazy korzysta Atlas?"
}
4. Kliknij Execute.