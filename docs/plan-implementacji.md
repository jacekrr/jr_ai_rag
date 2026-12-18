# Plan implementacji

Lokalny asystent wiedzy technicznej: indeks dokumentów, wyszukiwanie wektorowe, odpowiedź z cytowaniem źródeł i prosty pomiar regresji jakości.

Ten dokument jest kontraktem na kolejne punkty pracy. Kod powstaje dopiero po zatwierdzeniu planu. Szczegóły bibliotek (nazwy metod, flagi CLI, identyfikatory instalatorów Windows) sprawdzamy w dokumentacji zainstalowanej wersji w momencie pisania kodu — nie wpisujemy tu „z pamięci” API, którego nie zweryfikujemy.

## 1. Cel i granice

Asystent odpowiada na pytania o lokalną dokumentację techniczną. Każda odpowiedź niesie:

- treść odpowiedzi,
- listę cytowań (plik, sekcja lub strona, identyfikator fragmentu, krótki fragment),
- flagę `insufficient_context`, gdy w dokumentacji nie ma podstawy do odpowiedzi,
- etykietę pewności oraz surowy wynik najlepszego trafienia z wyszukiwania.

Uruchomienie jest lokalne (Windows, proces Pythona). Ten sam proces HTTP da się wystawić za odwrotnym proxy: IIS z aplikacją .NET albo nginx/Apache z PHP. Proxy tylko przekazuje żądania. Logika RAG zostaje w Pythonie.

Świadomie poza zakresem:

- frameworki agentowe i pętle narzędzi,
- fine-tuning wag modelu,
- konto w chmurze, klucze API, wysyłanie dokumentów poza maszynę,
- automatyczne usuwanie całej kolekcji przy zmianie modelu (zamiast tego czytelny błąd).

Reguły projektu wspominają warstwę agenta. Definicja aplikacji każe jej unikać na start. Orkiestracja to jedna czytelna funkcja: wyszukaj, złóż prompt, wywołaj model, sprawdź schemat. Dzięki temu widać timeouty, tokeny kontekstu i błędy sieci bez debugowania obcego frameworka.

## 2. Decyzje, które porządkują kod

| Decyzja | Dlaczego |
| --- | --- |
| Osobne pakiety `ingestion`, `retrieval`, `generation`, `api` oraz mały pakiet `domain` | Zgodnie z opisem projektu. `domain` trzyma modele Pydantic, wyjątki i protokoły (`Protocol`), żeby warstwy nie importowały się nawzajem „w kółko”. |
| Wstrzykiwanie klienta embeddingów i bazy | Indeksowanie i wyszukiwanie liczą wektory tym samym modelem, ale retrieval nie importuje potoku indeksowania. Oba dostają obiekt spełniający protokół `Embedder`. Test podmienia go bez sieci. To jest wstrzykiwanie zależności: funkcja dostaje współpracownika z zewnątrz zamiast tworzyć go w środku. |
| Konfiguracja w `pydantic-settings` i pliku `.env` | Parametry modelu (`nazwa LLM`, model embeddingów, `temperature`, `top_k`, rozmiar fragmentu) nie są zaszyte w wywołaniach. W repozytorium jest tylko `.env.example`. |
| `uv` jako podstawowe środowisko, `venv` jako zapas | Opis projektu dopuszcza oba. `uv` daje jeden plik zależności i powtarzalną instalację. Skrypt instalacji użyje `venv` + `pip`, gdy `uv` nie ma na komputerze. |
| Ollama po HTTP, klient w jednym module | Zmiana endpointu embeddingów (nowsze `/api/embed` albo starsze `/api/embeddings`) dotyczy jednego pliku. Dokładną ścieżkę i kształt JSON potwierdzimy poleceniem do lokalnego Ollama w trakcie implementacji. |
| Qdrant jako baza wektorowa | Zgodne ze stosem. Testy jednostkowe nie wymagają działającego serwera: wyszukiwanie dostaje podręczoną implementację interfejsu. Testy integracyjne są osobno i domyślnie wyłączone. |
| Podział tekstu po znakach, z zachowaniem nagłówków Markdown | Tokenizer zależy od modelu. Liczenie znaków jest przewidywalne i łatwe do testu. Długość i zakładka (`overlap`) są parametrami, bo etap 4 polega na ich porównaniu. |
| Identyfikator fragmentu = UUIDv5 od stabilnego klucza | Klucz: ścieżka źródła, ścieżka nagłówków, numer fragmentu w sekcji, skrót treści. Ten sam plik po ponownym indeksowaniu dostaje te same identyfikatory. Qdrant przyjmuje UUID jako identyfikator punktu, więc nie trzeba osobnego schematu liczbowego. |
| Przed ponownym zapisem pliku usuwamy jego stare punkty | Sama aktualizacja po identyfikatorze nie usuwa fragmentów, które zniknęły po edycji. Filtr po `source_path`, potem zapis, utrzymuje indeks zgodny z plikiem. |
| Przy pustym wyszukiwaniu nie wołamy modelu | Brak kontekstu jest stanem aplikacji, nie „opinią” modelu. Mniej halucynacji i jasny test. |
| Cytowania buduje kod, nie model | Model dostaje numerowane źródła `[1]`, `[2]` i zwraca numery, których użył. Nieznane numery odrzucamy. Lista cytowań powstaje z fragmentów faktycznie pobranych z bazy. |
| Pewność jest heurystyką, obok niej jest surowy `top_score` | Etykieta `low` / `medium` / `high` wynika z flagi braku kontekstu i progu wyniku wyszukiwania. Sam model nie ocenia, na ile ma rację. Próg startuje w konfiguracji i da się go zmienić po pierwszym pomiarze na zestawie ewaluacyjnym. |
| Ewaluacja bez „sędziego-LLM” | Trafienie źródła, obecność wymaganych faktów (dopasowanie podciągu, bez wielkości liter) i zgodność flagi braku wiedzy są powtarzalne. Wynik nie zależy od nastroju drugiego modelu. |
| PDF przez `pypdf` | Mała biblioteka, numer strony jest w metadanych. Nazwy klas sprawdzimy w zainstalowanej wersji przy pisaniu loadera. |
| Markdown i TXT bez zewnętrznego splittera | Własna, krótka funkcja uczy mechaniki chunkingu. Nie chowamy jej w LangChain. |

Pytanie kontrolne przy chunkingu: jeśli nagłówek sekcji zostanie tylko w poprzednim fragmencie, model widzi akapit bez tytułu. Dlatego każdy fragment niesie ścieżkę nagłówków w metadanych i w tekście wysyłanym do modelu.

Pytanie kontrolne przy wyszukiwaniu: sam wynik wektorowy bywa wysoki dla luźno podobnego akapitu. Dlatego odpowiedź zawiera `top_score`, a próg `min_score` jest konfiguracją, nie stałą w kodzie wyszukiwania.

## 3. Stos i zależności

Środowisko: Python 3.11+.

Zależności produkcyjne (nazwy paczek; wersje dolne ustalimy przy `pyproject.toml`, bez upper-pinów „na oko”):

- `fastapi` — API HTTP,
- `uvicorn` — serwer ASGI (proces lokalny, który proxy może wskazać),
- `pydantic` v2 — kontrakty danych,
- `pydantic-settings` — konfiguracja ze środowiska,
- `qdrant-client` — zapis i zapytania do Qdrant,
- `httpx` — asynchroniczne wywołania Ollama z jawnym timeoutem,
- `pypdf` — odczyt PDF.

Zależności deweloperskie:

- `pytest`, `pytest-asyncio`,
- `httpx` (już wyżej; `TestClient` FastAPI go używa),
- `ruff` — lint i format.

Poza Pythonem, sprawdzane przez skrypt instalacji, a nie „cicho” doinstalowywane, jeśli brakuje instalatora:

- Ollama nasłuchująca domyślnie na `http://127.0.0.1:11434`,
- model czatu i model embeddingów wskazane w `.env`,
- Qdrant na `http://127.0.0.1:6333`.

Domyślne nazwy modeli w `.env.example` (użytkownik może je zmienić, skrypt ich nie wymyśla w kodzie aplikacji):

- czat: `llama3.1`
- embeddingi: `nomic-embed-text`

Jeśli tag nie istnieje w lokalnym `ollama list`, skrypt instalacji ma to zgłosić i zaproponować `ollama pull` dla wartości z `.env`. Nie zakładamy, że tag bez dopisku `:7b` / `:latest` jest zawsze poprawny — to sprawdzimy na maszynie w punkcie 3.

## 4. Struktura katalogów

```
src/
  domain/
    __init__.py
    models.py          # Document, Chunk, Citation, Answer
    protocols.py       # Embedder, VectorStore, ChatModel
    exceptions.py      # wyjątki domenowe
  config.py            # Settings (pydantic-settings)
  logging_setup.py     # konfiguracja modułu logging
  clients/
    __init__.py
    ollama.py          # HTTP: embeddingi i czat, jeden timeout
    qdrant_store.py    # implementacja protokołu VectorStore
  ingestion/
    __init__.py
    loaders.py         # md, txt, pdf → Document
    chunking.py        # Document → list[Chunk], identyfikatory
    pipeline.py        # złożenie: pliki → chunki → wektory → baza
  retrieval/
    __init__.py
    search.py          # pytanie → wektor → top_k, filtr metadanych
  generation/
    __init__.py
    prompts.py         # sam tekst promptu, bez wywołania sieci
    llm.py             # JSON, jedna ponowna próba, mapa błędów; HTTP jest w clients
    answer.py          # złożenie odpowiedzi i walidacja cytowań
  api/
    __init__.py
    app.py             # fabryka FastAPI, lifespan
    routes.py          # /health, /ingest, /query
    deps.py            # zależności FastAPI (ustawienia, klienci)
  cli.py               # ingest, query, eval z konsoli
evals/
  questions.yaml       # 15–25 pytań
  scoring.py           # czyste funkcje metryk
  run_eval.py          # uruchomienie zestawu i raport
tests/
  conftest.py
  test_chunking.py
  test_loaders.py
  test_answer.py
  test_scoring.py
  test_api.py
  test_ingestion_pipeline.py
data/
  sample_corpus/       # krótka, fikcyjna dokumentacja pod testy i ewaluację
scripts/
  install.ps1          # punkt 3 planu pracy
docs/
  projekt.txt
  plan-implementacji.md
  architektura.md      # punkt 5, powstanie przy dokumentacji
  uruchomienie.md      # punkt 6, instrukcja uruchomienia
.env.example
pyproject.toml
README.md              # krótki opis i odsyłacz do docs/uruchomienie.md
```

`cli.py` oraz `config.py` i `logging_setup.py` to moduły w `src/`, nie pakiety. W `pyproject.toml` wskażemy je jako `py-modules`, a katalogi z `__init__.py` jako pakiety. Punkt wejścia konsoli: `jr-rag`.

Katalog `data/sample_corpus/` to fikcyjna dokumentacja jednego systemu „Atlas”. Ewaluacja i testy wyszukiwania odnoszą się tylko do tych faktów:

| Plik | `doc_type` | Fakty, które wolno cytować |
| --- | --- | --- |
| `architektura.md` | `architecture` | Atlas składa się z API, workera i bazy Postgres. Ruch zewnętrzny wchodzi wyłącznie przez API. Worker czyta kolejkę `jobs`. |
| `wdrozenie.md` | `runbook` | Wdrożenie: migracja, potem restart API, na końcu worker. Wycofanie: poprzedni obraz API, worker zostaje do opróżnienia kolejki. Okno serwisowe: wtorek 22:00–23:00 czasu lokalnego. |
| `konwencje.md` | `conventions` | Logi w formacie JSON na stdout. Sekrety tylko ze zmiennych środowiskowych, nigdy w repozytorium. |
| `slownik.txt` | `glossary` | „Chunk” w tym korpusie oznacza fragment dokumentacji, nie rekord kolejki. |

Pytania spoza tej listy (na przykład hasło do bazy albo autor systemu) mają kończyć się flagą braku wiedzy. PDF nie wchodzi do korpusu ewaluacyjnego. Test loadera PDF używa niepoprawnych bajtów oraz, jeśli da się to zrobić krótko i stabilnie, jednego dokumentu zbudowanego w teście. Ewaluacja startowa opiera się na Markdownie i TXT, żeby wynik nie zależał od jakości parsera PDF.

## 5. Kontrakty danych

Wspólne modele w `src/domain/models.py` (Pydantic v2). Warstwa HTTP może używać tych samych modeli odpowiedzi, a osobnych modeli żądania w `api/routes.py`, jeśli ciało HTTP nie jest tożsame z modelem wewnętrznym.

`Document`

- `source_path` — ścieżka względem katalogu korpusu,
- `text`,
- `system` — nazwa systemu (z nagłówka YAML na początku pliku albo z konfiguracji katalogu),
- `doc_type` — np. `architecture`, `runbook`,
- `doc_date` — data dokumentu jako `date | None`,
- `pages` — opcjonalnie lista `(numer_strony, tekst)` dla PDF; dla Markdown puste.

`Chunk`

- `chunk_id` — UUID w postaci kanonicznej,
- `source_path`, `system`, `doc_type`, `doc_date`,
- `section` — ścieżka nagłówków albo `None`,
- `page` — numer strony albo `None`,
- `chunk_index` — numer fragmentu w obrębie sekcji,
- `text`.

`RetrievedChunk`

- pola `Chunk` potrzebne dalej plus `score: float`.

`Citation`

- `chunk_id`, `source_path`, `section`, `page`, `excerpt` (przycięty fragment, długość z konfiguracji).

`Answer`

- `answer: str`,
- `citations: list[Citation]`,
- `insufficient_context: bool`,
- `confidence: Literal["low", "medium", "high"]`,
- `top_score: float | None`.

Odpowiedź modelu, zanim powstanie `Answer`, to osobny wąski schemat, np. `LlmPayload`: `answer`, `used_source_numbers`, `insufficient_context`. Walidacja Pydantic odrzuca dodatkowe pola albo je ignoruje — wybierzemy `extra="ignore"`, żeby dopisek modelu nie wywracał odpowiedzi, a brak wymaganych pól kończył się błędem walidacji.

Protokoły w `domain` (strukturalne, bez klasy bazowej ABC, o ile wystarczy `Protocol`):

- `Embedder` — `async def embed(self, texts: Sequence[str]) -> list[list[float]]`
- `VectorStore` — podmiana punktów jednego pliku oraz wyszukiwanie `top_k` z filtrem metadanych
- `ChatModel` — jedno wywołanie czatu zwracające tekst JSON

Implementacje sieciowe są w `clients/`. Testy wstawiają obiekty w pamięci. Dzięki temu kontrakt „co potrafi współpracownik” jest jawny, a biblioteka Qdrant albo kształt JSON Ollama zostaje w jednym pliku.

Wyjątki domenowe (dziedziczą po jednym `AppError`):

- `ConfigurationError` — zła konfiguracja, zły rozmiar wektora względem kolekcji,
- `CorpusAccessError` — ścieżka poza katalogiem korpusu,
- `DocumentParseError` — plik nieczytelny,
- `EmbeddingError`, `VectorStoreError`, `LlmError` — awaria zależności,
- `LlmTimeoutError` — podklasa sytuacji przekroczonego czasu,
- `ResponseValidationError` — model nie zwrócił poprawnego JSON po jednej ponownej próbie.

Logika aplikacyjna używa `logging`. Na standardowe wyjście pisze tylko warstwa CLI, bo to jest interfejs użytkownika konsoli, nie log biblioteki.

## 6. Przepływ danych

### Indeksowanie

1. CLI albo `POST /ingest` dostaje ścieżkę pliku lub katalogu.
2. Ścieżka musi leżeć wewnątrz `CORPUS_ROOT` (po rozwiązaniu `..`). Inaczej `CorpusAccessError`.
3. Loader wybiera parser po rozszerzeniu: `.md`, `.txt`, `.pdf`. Inne rozszerzenia są pomijane z ostrzeżeniem w logu.
4. Opcjonalny blok na początku Markdowna (ogrodzony `---`) ustawia `system`, `doc_type`, `doc_date`. Czytamy tylko te trzy pola prostym parserem, bez biblioteki YAML. Brak bloku: wartości z żądania albo puste. Nieznane pola w bloku są ignorowane.
5. Chunker tnie tekst. Dla Markdowna najpierw sekcje po nagłówkach ATX (`#` … `######`), potem okno znakowe z zakładką wewnątrz sekcji. Dla TXT i PDF (strona po stronie) samo okno znakowe. Do każdego fragmentu dopisywana jest ścieżka nagłówków, także gdy fragment jest kontynuacją.
6. Embeddingi liczy Ollama, w paczkach o rozmiarze z konfiguracji, z timeoutem na żądanie.
7. Indexer usuwa punkty o tym `source_path`, potem robi upsert. Payload punktu = metadane chunka i tekst. Wektor = embedding.

Operacja jest idempotentna: drugi przebieg tego samego pliku nie dubluje punktów i nie zostawia usuniętych akapitów.

### Zapytanie

1. `POST /query` przyjmuje `question` oraz opcjonalny filtr (`system`, `doc_type`).
2. Puste lub białe pytanie → błąd walidacji HTTP 422, bez wywołania modelu.
3. Retrieval embeduje pytanie tym samym modelem co indeks i pobiera `top_k`.
4. Gdy lista jest pusta albo najlepszy wynik jest poniżej `min_score` (gdy próg jest ustawiony): zwracamy `insufficient_context=true`, `confidence="low"`, puste cytowania, stały komunikat że w dokumentacji nie znaleziono podstawy. Model językowy nie jest wołany.
5. W przeciwnym razie składamy prompt: instrukcja systemowa (tylko źródła, brak zgadywania, numery `[n]`) oraz pytanie i wycinki. Łączny tekst wycinków ograniczamy `max_context_chars`, odcinając najsłabsze trafienia i logując przycięcie.
6. Ollama zwraca JSON. Jedna ponowna próba, gdy Pydantic odrzuci payload. Druga porażka → `ResponseValidationError` i HTTP 502, bez zmyślonej odpowiedzi.
7. Numery źródeł mapujemy na pobrane fragmenty. Numer spoza listy ignorujemy. `insufficient_context` z modelu ustawiamy także wtedy, gdy fragmenty wróciły, ale model uznał je za niewystarczające — cytowania wtedy puste, żeby nie sugerować źródła nieudanej odpowiedzi.
8. Pewność: `low`, gdy brak kontekstu; `high`, gdy jest cytowanie i `top_score` ≥ `high_score`; w pozostałych przypadkach `medium`. Oba progi są w ustawieniach.

### Zdrowie

`GET /health` sprawdza Ollama i Qdrant z krótkim timeoutem. Odpowiedź mówi osobno o każdej zależności (`ok` / `unavailable`). Kod HTTP 200, gdy obie żyją, 503 gdy któraś nie odpowiada. Aplikacja wstaje nawet gdy Ollama chwilowo nie działa — błąd pojawia się przy operacji, która jej potrzebuje, z czytelnym wyjątkiem, nie ze śladem stosu nieobsłużonego klienta.

## 7. API i CLI

HTTP (FastAPI):

| Metoda | Ścieżka | Zachowanie |
| --- | --- | --- |
| `GET` | `/health` | Stan procesu oraz Ollama i Qdrant. |
| `POST` | `/ingest` | Ciało JSON: `paths` (lista ścieżek względem `CORPUS_ROOT` albo absolutnych wewnątrz niego), opcjonalnie domyślne `system` i `doc_type`. Wynik: liczba plików, liczba fragmentów, lista plików pominiętych z powodem. |
| `POST` | `/query` | Ciało: `question`, opcjonalnie `system`, `doc_type`, opcjonalne nadpisanie `top_k` w bezpiecznym zakresie (1–20). Wynik: `Answer`. |

Serwer: `uvicorn`, host i port z konfiguracji, domyślnie `127.0.0.1:8000`.

CLI (`jr-rag`):

- `jr-rag ingest <ścieżka>`
- `jr-rag query "<pytanie>" [--system ... --doc-type ...]`
- `jr-rag eval`
- `jr-rag serve`

Ścieżki I/O w API są `async`. Cięcie tekstu zostaje synchroniczne (czysta funkcja CPU). Odczyt plików z poziomu API idzie przez `asyncio.to_thread`, żeby nie blokować pętli na większym PDF. Klienci HTTP i Qdrant dostają timeout z `Settings`. Klient zamykamy w `lifespan` FastAPI (`contextlib` / async context manager).

Mapowanie błędów na HTTP:

| Wyjątek | Kod |
| --- | --- |
| walidacja Pydantic, puste pytanie | 422 |
| `CorpusAccessError`, zły typ ścieżki | 400 |
| brak pliku | 404 |
| `DocumentParseError` | 422 |
| `EmbeddingError`, `VectorStoreError`, `LlmError`, `ResponseValidationError` | 502 |
| `LlmTimeoutError` i timeout bazy | 504 |
| zależność niedostępna przy health | 503 |

## 8. Konfiguracja

Plik `.env.example` (wartości startowe, do zmiany bez edycji kodu):

```
CORPUS_ROOT=./data/sample_corpus
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_LLM_MODEL=llama3.1
OLLAMA_EMBED_MODEL=nomic-embed-text
QDRANT_URL=http://127.0.0.1:6333
QDRANT_COLLECTION=tech_docs
CHUNK_SIZE=1000
CHUNK_OVERLAP=150
TOP_K=5
TEMPERATURE=0
REQUEST_TIMEOUT_S=60
EMBED_BATCH_SIZE=16
MAX_CONTEXT_CHARS=6000
EXCERPT_CHARS=240
MIN_SCORE=
HIGH_SCORE=0.75
API_HOST=127.0.0.1
API_PORT=8000
LOG_LEVEL=INFO
```

`MIN_SCORE` puste oznacza „nie odcinaj po wyniku, tylko po pustej liście”. Po pierwszym przebiegu ewaluacji próg można wpisać świadomie. `HIGH_SCORE=0.75` jest progiem heurystyki pewności dla cosinusa; jeśli lokalny model embeddingów zwraca inną skalę, ewaluacja i pole `top_score` to pokażą i próg się poprawi w `.env`, nie w kodzie.

Rozmiar wektora nie jest wpisany na stałe. Przy tworzeniu kolekcji bierzemy długość pierwszego embeddingu. Gdy kolekcja już jest i długość się nie zgadza, rzucamy `ConfigurationError` z nazwą kolekcji i obu rozmiarów. Użytkownik podaje nową `QDRANT_COLLECTION` albo świadomie kasuje starą poza aplikacją.

## 9. Ewaluacja

`evals/questions.yaml`: 20 pytań (w zakresie 15–25). Każde pytanie:

- `id`,
- `question`,
- `expected_sources` — lista fragmentów ścieżki, które powinny pojawić się w pobranych chunkach (pusta, gdy wiedzy ma nie być),
- `expected_facts` — lista krótkich faktów, które odpowiedź ma zawierać,
- `expect_insufficient` — bool.

Zestaw dotyczy wyłącznie `data/sample_corpus/`, w tym kilka pytań spoza dokumentacji (oczekiwany brak wiedzy) i kilka pytań o konkretną procedurę (oczekiwane źródło i fakt).

`evals/scoring.py` nie woła sieci. `evals/run_eval.py` dla każdego pytania:

1. mierzy trafienie retrieval (czy któraś oczekiwana ścieżka jest wśród `top_k`),
2. woła pełną ścieżkę odpowiedzi,
3. sprawdza flagę `insufficient_context`,
4. dla pytań z wiedzą sprawdza, czy każdy fakt występuje w odpowiedzi.

Raport w konsoli: wynik per pytanie i trzy udziały (retrieval, flaga, fakty) oraz średni czas. Zapis `evals/last_report.json` jest lokalny; dopiszemy ten plik do `.gitignore`.

To jest narzędzie regresji po zmianie `CHUNK_SIZE`, `CHUNK_OVERLAP`, `TOP_K`, promptu albo modelu. Nie jest automatycznym „zaliczeniem” jakości języka — fakt musi być tak zapisany w korpusie, żeby dało się go znaleźć jako podciąg.

## 10. Testy

Uruchomienie zwykłe: `pytest` bez sieci.

| Test | Przypadek brzegowy |
| --- | --- |
| chunking | pusty tekst, tekst krótszy niż okno, nagłówki, zakładka, stabilność `chunk_id` po drugim wywołaniu, zmiana treści zmienia identyfikator |
| loadery | brak pliku, pusty plik, nieobsługiwane rozszerzenie, uszkodzony PDF (niepoprawne bajty) |
| ścieżka korpusu | `..` wychodzące poza `CORPUS_ROOT` |
| odpowiedź | puste retrieval nie woła LLM; numer źródła spoza listy znika; flaga braku wiedzy czyści cytowania |
| scoring | pytanie bez faktów, częściowe trafienie, zła flaga |
| API | `TestClient`: puste pytanie 422, `/health` z podrzuconymi klientami, `/query` ze sztucznym retrieverem |
| pipeline indeksowania | fałszywy embedder i fałszywa baza: dwa przebiegi, ten sam identyfikator, brak duplikatu, zniknięcie usuniętego akapitu |

Testy oznaczone `integration` (prawdziwa Ollama i Qdrant) nie wchodzą do domyślnego `pytest`. Uruchomienie opisze `docs/uruchomienie.md`.

Ruff: linia do 100 znaków, reguły `E`, `F`, `I`, `UP`. Format przez `ruff format`. Typy w sygnaturach wszędzie; `list` / `dict` w stylu 3.11, nie `typing.List`.

## 11. Skrypt instalacji (punkt 3, tu tylko zakres)

`scripts/install.ps1` jest idempotentny. Dla każdego składnika najpierw sprawdza, czy już jest, i pomija instalację, gdy jest.

Sprawdza i w razie braku instaluje albo podaje dokładny następny krok:

1. Python 3.11+ (`py -3.11` albo `python` na PATH). Brak → komunikat, bez cichego pobierania z nieznanego URL.
2. `uv`. Jest → `uv sync`. Nie ma → `python -m venv .venv` i `pip install -e ".[dev]"`.
3. Plik `.env`. Brak → kopia z `.env.example`. Jest → nie nadpisujemy.
4. Ollama: proces lub `GET` na bazowy URL. Identyfikator paczki `winget` sprawdzimy przy pisaniu skryptu, nie tutaj.
5. Modele z `.env`: `ollama list`. Brakujące → `ollama pull`, tylko gdy użytkownik nie poda przełącznika `-SkipModels`.
6. Qdrant: `GET` na URL zdrowia (ścieżkę potwierdzimy w dokumentacji wybranej wersji). Brak → jeśli jest Docker, skrypt może wystartować oficjalny kontener tylko gdy podano `-StartQdrant`. Bez flagi wypisuje polecenie i kończy z kodem różnym od zera, gdy baza jest wymagana. Nie instalujemy Docker Desktop po cichu.

Na końcu skrypt wypisuje, co było już obecne, co zainstalował i czego nie ruszył.

## 12. Dokumentacja, która powstanie później

Nie piszemy jej w tym punkcie. Planuje się dwa pliki:

- `docs/architektura.md` — przepływ, dlaczego takie warstwy, jak czytać modele i wyjątki, pytania kontrolne przy nowych pojęciach (embedding, upsert, próg wyniku).
- `docs/uruchomienie.md` — instalacja na drugiej maszynie Windows, konfiguracja parametrów, uruchomienie API i CLI, testy, ewaluacja, wystawienie za IIS albo serwerem PHP jako reverse proxy (koncepcja i przykładowe nagłówki, bez osobnego projektu .NET/PHP).

`README.md` w katalogu głównym zostaje krótkim opisem z odsyłaczem do `docs/uruchomienie.md`, żeby nie było dwóch rozbieżnych instrukcji.

## 13. Kolejność implementacji po zatwierdzeniu planu

Odpowiada etapom z `docs/projekt.txt` i punktom 2–6 ramowego planu pracy.

1. **Szkielet katalogów** (punkt pracy 2). Puste moduły z `__init__.py`, `pyproject.toml`, `.env.example`, test który tylko importuje pakiety. Bez logiki RAG.
2. **Fundament** (etap 1). `Settings`, logowanie, wyjątki, modele Pydantic, testy walidacji modeli.
3. **Indeks i wyszukiwanie** (etap 2). Loadery, chunking, identyfikatory, klient embeddingów, indexer, retrieval. Testy na fałszywej bazie i korpusie przykładowym. Na żywo, jeśli Ollama i Qdrant działają: jedno pytanie ręczne i sprawdzenie, czy wracają właściwe akapity, jeszcze bez modelu czatu.
4. **Odpowiedź i API** (etap 3). Prompt, klient LLM, składanie `Answer`, FastAPI, CLI. Testy cytowań i braku wiedzy.
5. **Ewaluacja** (etap 4). YAML, scoring, `jr-rag eval`. Jeden świadomy eksperyment opisany w dokumentacji: dwie wartości `CHUNK_SIZE` albo `TOP_K` i różnica udziałów w raporcie. Bez automatycznego dostrajania.
6. **Instalator Windows** (punkt pracy 3) może powstać zaraz po szkielecie i `pyproject.toml`, bo nie wymaga dokończonej logiki RAG. W ramowym planie jest przed implementacją — tak go zrobimy, o ile szkielet zależności już istnieje. Jeśli punkt 3 przyjdzie przed `pyproject.toml`, najpierw powstanie minimalny `pyproject.toml` potrzebny instalatorowi.
7. **Dokumentacja architektury i instrukcja uruchomienia** (punkty pracy 5 i 6) po działającym kodzie, żeby opisywały rzeczywiste polecenia, nie zamierzenia.

## 14. Kryteria ukończenia

- `pytest` przechodzi bez Ollama i Qdrant.
- `ruff check` i `ruff format --check` przechodzą.
- Przy działających usługach: ingest korpusu przykładowego, pytanie o fakt z korpusu zwraca cytowanie z właściwego pliku, pytanie spoza korpusu zwraca `insufficient_context=true` i puste cytowania.
- `jr-rag eval` drukuje raport dla 20 pytań.
- W kodzie nie ma kluczy, haseł ani `print` w modułach bibliotecznych.
- Ponowne zindeksowanie tego samego pliku nie zwiększa liczby punktów w kolekcji.
