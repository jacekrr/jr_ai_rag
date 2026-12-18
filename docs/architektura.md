# Architektura

Asystent nie „wie” dokumentacji. Najpierw znajduje w niej fragmenty, potem układa z nich odpowiedź. Gdy fragmentów nie ma, mówi o tym wprost i nie woła modelu.

## Dlaczego kilka katalogów

Każdy katalog robi jedną rzecz i oddaje wynik następnemu:

| Katalog | Robi | Nie robi |
| --- | --- | --- |
| `ingestion` | Czyta plik, tnie tekst, zapisuje wektory | Nie odpowiada na pytania |
| `retrieval` | Zamienia pytanie na wektor i bierze `top_k` fragmentów | Nie pisze odpowiedzi |
| `generation` | Składa prompt i cytowania | Nie czyta plików z dysku |
| `api` i `cli` | HTTP albo konsola | Nie znają wzoru na identyfikator fragmentu |
| `domain` | Wspólne modele, błędy i protokoły | Nie woła sieci |
| `clients` | HTTP do Ollama i Qdrant | Nie decyduje, co jest dobrą odpowiedzią |

Dzięki temu test podmienia bazę i model na zwykły obiekt w pamięci. W Pythonie taką umowę opisuje `Protocol` w `domain/protocols.py`: wystarczy, że obiekt ma metodę `embed` albo `search`. Nie trzeba dziedziczyć po klasie bazowej. Funkcja dostaje współpracownika z zewnątrz (`answer_question(..., embedder=..., store=..., chat=...)`). To jest wstrzykiwanie zależności: test wstawia fałszywą Ollamę, a kod odpowiedzi się nie zmienia.

`async` jest tylko tam, gdzie czekamy na sieć albo dysk. Cięcie tekstu zostaje zwykłą funkcją, bo da się je sprawdzić bez serwera.

## Dwa przebiegi

```mermaid
flowchart LR
    plik[Plik md txt pdf] --> fragmenty[Fragmenty z nagłówkiem]
    fragmenty --> wektor[Embedding]
    wektor --> qdrant[Qdrant]
    pytanie[Pytanie] --> szukaj[Te same embeddingi]
    qdrant --> szukaj
    szukaj --> odpowiedz[Odpowiedź i cytowania]
```

Indeksowanie (`ingestion/pipeline.py`): ścieżka musi leżeć w `CORPUS_ROOT`. Plik staje się modelem `Document`, potem listą `Chunk`. Ollama liczy wektor każdego fragmentu. Qdrant najpierw usuwa stare punkty tego pliku, potem zapisuje nowe. Drugi przebieg tego samego pliku nie dokłada duplikatów. To jest upsert: „zapisz ten identyfikator, a jeśli już jest, podmień go”.

Pytanie (`generation/answer.py`): retrieval bierze szerszą pulę sąsiadów, a potem zostawia `top_k`. Fragment ze wspólnym rdzeniem słowa z pytania, na przykład „baza” i „bazy”, wchodzi wyżej, gdy same wyniki wektora są bardzo blisko siebie. Pusta lista albo wynik poniżej `MIN_SCORE` kończy się komunikatem, że w dokumentacji nie ma podstawy. Model wtedy nie startuje. W przeciwnym razie dostaje ponumerowane wycinki i ma zwrócić JSON. Kod zamienia numery na `Citation`. Numer spoza listy jest ignorowany. Potem sprawdza słowa odpowiedzi w tekście cytowanych fragmentów. Słowa pospolite, takie jak „jest” i „oraz”, pomija. Co najmniej trzy czwarte pozostałych słów musi stać w cytacie w tej samej formie. Jedno dodatkowe słowo w zdaniu wziętym ze źródła odpowiedzi nie kasuje. Krótka odpowiedź oparta na słowie, którego w cytacie nie ma, wraca jako brak podstawy i nie jest pokazywana.

## Trzy pojęcia

### Fragment

Długi plik nie wchodzi do modelu w całości. Markdown jest cięty najpierw po nagłówkach (`#`, `##`, …), a potem na okna znaków o długości `CHUNK_SIZE` z zakładką `CHUNK_OVERLAP`. Ścieżka nagłówków jest dopisywana do każdego okna. Inaczej drugie okno widzi sam akapit i nie wie, o jakim rozdziale mówi.

Identyfikator fragmentu to UUIDv5 ze ścieżki, sekcji, numeru i skrótu treści. Ta sama treść daje ten sam identyfikator. Zmieniony akapit dostaje nowy. Sam numer kolejny by nie wystarczył: po edycji akapity się przesuwają.

Pytanie kontrolne: jeśli w bazie zostaną punkty usuniętego akapitu, odpowiedź może zacytować zdanie, którego w pliku już nie ma. Dlatego przed zapisem kasujemy punkty o tym `source_path`.

### Embedding

Embedding to lista liczb opisująca tekst. Podobne zdania leżą blisko siebie w tej przestrzeni. Pytanie i dokumenty muszą używać tego samego modelu (`OLLAMA_EMBED_MODEL`). Inny model ma inne liczby i inną długość wektora. Gdy długość nie zgadza się z kolekcją Qdrant, program zgłasza `ConfigurationError` i nie kasuje starej kolekcji. Nową nazwę wpisuje się w `QDRANT_COLLECTION`.

Pytanie kontrolne: wynik `0.75` nie jest prawdopodobieństwem „75% racji”. To odległość w przestrzeni wybranego modelu. Inny model da inną skalę.

### Próg i pewność

`top_score` to surowy wynik najlepszego fragmentu. `MIN_SCORE` puste oznacza: nie odcinaj po wyniku, tylko po pustej liście. `HIGH_SCORE` zamienia wynik na etykietę `low` / `medium` / `high`. Etykieta jest heurystyką w kodzie, nie samooceną modelu.

`confidence=high` wymaga cytowania i wyniku co najmniej `HIGH_SCORE`. Brak podstawy daje zawsze `low`.

Pytanie kontrolne: luźno podobny akapit potrafi dostać wysoki wynik. Dlatego odpowiedź niesie i etykietę, i `top_score`. Próg zmienia się w `.env`, nie w funkcji wyszukiwania.

## Modele i błędy

Modele Pydantic w `domain/models.py` są kontraktem. `Document` to plik po odczycie. `Chunk` to fragment do bazy. `RetrievedChunk` dokłada `score`. `Answer` to to, co widzi użytkownik: treść, cytowania, flaga `insufficient_context`, pewność i `top_score`.

`LlmPayload` jest węższy: sam JSON modelu (`answer`, `used_source_numbers`, `insufficient_context`). Dodatkowe pola modelu są ignorowane. Brak wymaganego pola odrzuca odpowiedź. Jest wtedy jedna ponowna próba, a druga porażka to `ResponseValidationError`, nie zmyślona odpowiedź.

Wyjątki w `domain/exceptions.py` dziedziczą po `AppError`. Rdzeń programu nie zna kodów HTTP. Dopiero `api/routes.py` zamienia je na liczby: zła ścieżka to 400, brak pliku to 404, awaria Ollama lub Qdrant to 502, przekroczony czas to 504. Komunikat wyjątku jest tym, co wraca w polu `detail`.

## Jeden pomiar

`evals/questions.yaml` ma 20 pytań o korpusie „Atlas”. Skrypt nie prosi drugiego modelu o ocenę. Sprawdza trzy rzeczy: czy oczekiwany plik jest wśród pobranych fragmentów, czy flaga braku wiedzy się zgadza i czy wymagane fakty są podciągiem odpowiedzi.

Dwa przebiegi na tym samym indeksie, różniące się tylko `TOP_K`:

| `TOP_K` | Trafienie pliku | Flaga braku wiedzy | Fakty w odpowiedzi |
| --- | --- | --- | --- |
| 5 | 95% | 95% | 73% |
| 2 | 90% | 100% | 60% |

Trafienie pliku zależy od wyszukiwania, więc spadek z 95% do 90% jest skutkiem mniejszej liczby fragmentów. Flaga i fakty zależą też od sformułowania modelu w danym przebiegu. Mniejszy kontekst zabrał część faktów. To jest powód, dla którego ewaluacja istnieje: po zmianie `CHUNK_SIZE`, `TOP_K` albo promptu widać, co się pogorszyło, zanim uzna się zmianę za lepszą.
