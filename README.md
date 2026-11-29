# SOK projekat — Vizualizacija grafova

Aplikacija za vizualizaciju struktura tipa grafa zasnovana na plugin arhitekturi: platforma
(jezgro), data source plugin-i koji grade graf iz izvora podataka, visualizer plugin-i koji graf
pretvaraju u HTML, i Django web aplikacija koja sve to spaja.

## Tim

| Član | Indeks | GitHub |
|---|---|---|
| Stefan Nalčić | SV64/2023 | [stefann124](https://github.com/stefann124) |
| Ivan Đuketić | SV37/2024 | [ican3332](https://github.com/ican3332) |

## Raspodela posla

Posao je podeljen na GitHub issue-e i svaki issue ima tačno jednog izvršioca. Svaki član radi po
jedan data source i jedan visualizer plugin, a jezgro i web aplikacija su podeljeni po
funkcionalnostima.

| Deo | Stefan Nalčić | Ivan Đuketić |
|---|---|---|
| `api` | model grafa | apstrakcije plugin-a, pravilo za naziv čvora, low-code visualizer API |
| `platform` | prepoznavanje plugin-a, `GraphExplorer` i sklapanje kroz DI | pretraga i filtriranje, workspace-i, CLI |
| plugin-i | `datasource_json`, `simple_visualizer` | `datasource_xml`, `block_visualizer` |
| `graph_explorer` | Django aplikacija, Main View, Bird View, smer grana, kontrole layout-a, tabovi workspace-a | Tree View, fokus na sva tri prikaza, traka za pretragu i filter, terminal |
| testovi | testovi pretrage i filtriranja | testovi komunikacije sa Stub plugin-ima |
| dokumentacija | primenjeni obrasci | dijagram klasa |

Testove za kontrolnu tačku (spec 3.6) svaki član piše nad delom koji je radio drugi, pa obojica
poznaju i kod koji nisu pisali.

## Arhitektura (komponente)

| Folder | Opis |
|---|---|
| `api/` | Biblioteka apstrakcija i model grafa (Node, Edge, Graph). |
| `platform/` | Jezgro: učitavanje plugin-a, prikazi, search/filter, workspace, CLI. |
| `datasource_json/` | Data source plugin — gradi graf iz proizvoljnog JSON dokumenta. |
| `datasource_xml/` | Data source plugin — gradi graf iz proizvoljnog XML dokumenta. |
| `simple_visualizer/` | Visualizer plugin — jednostavan prikaz. |
| `block_visualizer/` | Visualizer plugin — blok prikaz sa atributima. |
| `graph_explorer/` | Django web aplikacija koja koristi platformu i sve plugin-e. |

Sve komponente zavise samo od `api`-ja, a plugin-i i platforma se međusobno ne poznaju. Platforma
otkriva plugin-e preko `entry_points`, ne preko import-a, pa se plugin dodaje ili uklanja bez
ijedne izmene u platformi. Jezgro ne zavisi od web framework-a, pa bi isto radilo i pod Flask-om.

Komponente nastaju jedna po jedna, kroz issue-e i milestone-ove na GitHub-u:

| Milestone | Sadržaj |
|---|---|
| 1st checkpoint | model grafa, prepoznavanje plugin-a i komunikacija sa njima, pretraga i filtriranje, testovi (spec 3.6) |
| 2nd checkpoint | oba data source-a, oba visualizer-a, Django aplikacija sa Main, Tree i Bird View-om |
| Project submission | workspace tabovi, CLI, smer grana, preglednost velikih grafova, low-code visualizer API, dokumentacija |

Ovaj README se dopunjuje uz svaku funkcionalnost, u istom pull request-u.

## Instalacija

Kreiranje i aktivacija virtuelnog okruženja:

```shell
python3 -m venv venv
source venv/bin/activate        # Linux/macOS
# venv\Scripts\activate         # Windows
```

Instalacija zavisnosti i komponenti:

```shell
pip install -r requirements.txt
./install.sh
```

`install.sh` instalira komponente redom kojim zavise jedna od druge (`api` prvi, pa platforma, pa
plugin-i) i preskače one koje još ne postoje. Ručno, kad sve komponente postoje:

```shell
pip install ./api ./platform ./datasource_json ./datasource_xml ./simple_visualizer ./block_visualizer
```

## Pokretanje (Django)

```shell
./run.sh
```

Skripta reinstalira komponente, pri prvom pokretanju preuzme lokalnu kopiju D3.js-a (po spec 2.1.1
ne ide na git) i pokrene server na `http://127.0.0.1:8000/`. Ručno:

```shell
cd graph_explorer
python manage.py migrate
python manage.py runserver
```

> Django projekat se ne instalira kao komponenta, nego se pokreće preko `manage.py`. Njegov
> `pyproject.toml` postoji da deklariše zavisnosti (platforma i plugin-i), po specifikaciji.

## Plugin-i

Plugin je komponenta koja implementira jednu od apstrakcija iz `graph_explorer.api.services`.
Platforma radi samo sa apstrakcijama, pa ni ona ni plugin ne import-uju jedno drugo: oboje zavise
samo od `api`-ja.

| Apstrakcija | Metode | Šta plugin radi |
|---|---|---|
| `Plugin` | `name() -> str`, `identifier() -> str` | daje naziv koji vidi korisnik i identifikator po kom ga platforma bira, jedinstven među plugin-ima iste vrste |
| `DataSourcePlugin(Plugin)` | `get_parameters() -> List[str]`, `load(**kwargs) -> Graph` | navodi parametre koje korisnik unosi (putanja do fajla, API ključ) i od njih gradi graf |
| `VisualizerPlugin(Plugin)` | `visualize(graph, **kwargs) -> str` | vraća graf kao HTML string, koji platforma ugradi u stranicu |

Klasa kojoj fali neka od ovih metoda ne može da se instancira, pa se greška vidi čim platforma
napravi plugin, a ne tek kad ga korisnik izabere.

### Registracija

Plugin se ne navodi nigde u kodu platforme. Prijavljuje se u svom `pyproject.toml`, pod grupom
svoje vrste:

```toml
# data source plugin
[project.entry-points."graph_explorer.datasource"]
json = "graph_explorer.datasource.json.datasource:JsonDataSource"

# visualizer plugin
[project.entry-points."graph_explorer.visualizer"]
simple = "graph_explorer.visualizer.simple.visualizer:SimpleVisualizer"
```

Levo je ime ulazne tačke, desno putanja do klase (`modul:Klasa`). `PluginService` iz
`graph_explorer.platform.use_cases` pri pokretanju pronađe sve što je instalirano pod obe grupe
(`importlib.metadata.entry_points`), napravi po jedan objekat svake klase i čuva ga. Plugin se
dodaje sa `pip install`, a uklanja sa `pip uninstall`, bez ijedne izmene u platformi.

Učitavanje se prekida porukom koja imenuje plugin kad:

- ulazna tačka ne može da se učita ili klasa ne može da se instancira;
- klasa ne implementira apstrakciju svoje grupe (npr. visualizer prijavljen kao data source);
- dva plugin-a iste grupe imaju isti `identifier()`.

Kad nijedan plugin nije instaliran, to nije greška, nego su liste prazne. Nepoznat identifikator
daje `KeyError` sa spiskom dostupnih.

## Pretraga i filtriranje

Pretraga i filter sužavaju graf na **podgraf** (spec 2.1.2). Podgraf pravi platforma, u
`graph_explorer.platform.use_cases`, pa visualizer crta samo ono što je ostalo, a ne ceo graf sa
obojenim pogocima. Oba upita su klase iste apstrakcije `GraphQuery`, sa jednom operacijom
`apply(Graph) -> Graph` (Strategy).

| Upit | Zapis | Šta zadržava |
|---|---|---|
| `Search(text)` | proizvoljan tekst | čvorove kojima se tekst nalazi u **nazivu ili vrednosti** nekog atributa, bez razlike u veličini slova |
| `Filter(attribute, comparator, value)` | `<atribut> <komparator> <vrednost>`, čita ga `Filter.parse` | čvorove čiji atribut zadovoljava poređenje, komparatori `==` `!=` `>` `>=` `<` `<=` |

```text
type == Person        age >= 30        born > 1990-01-01        name == Novi Sad
```

- **Pretraga** ne gleda id čvora, samo njegove atribute. Prazan tekst se odbija.
- **Filter** poredi po **tipu atributa**, ne po tekstu: `postal_code > 9000` je numeričko poređenje,
  a `born > 1990-01-01` poređenje datuma. Vrednost koja nije tog tipa (`age > abc`) je greška za
  korisnika (`QueryError`) i poruka kaže koji tip se očekuje. Naziv atributa se piše tačno, sa
  velikim i malim slovima.
- Ceo i decimalni broj se čitaju isto, pa je `age > 30.5` ispravno i kad je `age` ceo broj. Ako
  atribut na različitim čvorovima ima različite tipove (u JSON-u su `2` i `1.68` ceo i decimalni
  broj), svaki čvor se poredi po svom tipu, a čvor čiji tip ne može da pročita vrednost se
  preskače. Greška je samo kad vrednost ne odgovara **nijednom** tipu tog atributa, i tad poruka
  nabraja sve.
- Upit se opisuje onako kako je napisan: `str(query)` daje `age >= 30` ili tekst pretrage, a
  `query.kind` je `search` ili `filter`. Tako se lanac primenjenih upita može prikazati korisniku.
- Razmaci oko komparatora nisu obavezni (`age>30`), a vrednost je sve posle komparatora, pa
  `name == Novi Sad` ne traži navodnike. Vrednost ne sme da počne sa `<`, `>` ili `=`, pa se
  `age >=` odbija umesto da se pročita kao `age > "="`.
- Atribut koji nema nijedan čvor daje prazan podgraf, a ne grešku. Tako lanac upita koji je bio
  ispravan ostaje ispravan i kad se ponovo izvrši.
- U lancu workspace-a tip vrednosti se proverava nad **učitanim** grafom, ne samo nad trenutnim.
  Posle `type == City` nijedan čvor nema `age`, ali je `age > abc` i dalje greška, jer dokument
  drži `age` kao broj. Obrnuto, vrednost koju dokument prihvata nikad nije greška: ako u
  trenutnom podgrafu nema čvora čiji tip je čita, rezultat je prazan. Zato uklanjanje upita iz
  lanca nikad ne pretvori neki od preostalih u grešku.
- Grana ostaje samo ako su **oba** njena kraja ostala (indukovani podgraf), a podgraf zadržava smer
  grafa. Posle upita je zato normalno da graf ima izolovane čvorove ili da se raspadne na delove.
- Upit ne menja graf nad kojim se primenjuje: podgraf drži kopije čvorova i grana. Zato se upiti
  mogu nadovezivati, svaki nad rezultatom prethodnog (G1 → G2 → G3 …).

## Sklapanje platforme

Aplikacija sa platformom radi preko jednog objekta, `GraphExplorer` iz
`graph_explorer.platform.composition`. On servise ne pravi sam, nego ih dobija kroz konstruktor
(`@inject`), a koliko kog servisa postoji odlučuje `PlatformModule` (dependency injection preko
biblioteke `injector`, po uzoru na `06-dependency-injection` sa vežbi):

```python
from injector import Injector
from graph_explorer.platform.composition import GraphExplorer, PlatformModule
from graph_explorer.platform.use_cases import Filter

explorer = Injector([PlatformModule()]).get(GraphExplorer)
explorer.start()                                # pronađe instalirane plugin-e
explorer.parameters_of("json")                  # parametri koje data source traži, npr. ["path"]
explorer.load("json", {"path": "graf.json"})    # graf ide u aktivni workspace
explorer.apply(Filter.parse("age > 30"))        # upit nad aktivnim workspace-om
html = explorer.render("simple")                # HTML trenutnog podgrafa
```

- `PlatformModule` vezuje `PluginService` i `WorkspaceService` kao singleton-e: jedan injector ima
  po jedan od njih, a dva injector-a daju dve nezavisne platforme, pa svaki test počinje od čiste.
  Same klase ne odlučuju koliko ih ima.
- `GraphExplorer` nema svoje stanje. Sve što radi, radi nad **aktivnim** workspace-om iz
  `WorkspaceService`-a, a pored toga daje `data_sources`, `visualizers` i `parameters_of`.
- `render` visualizer-u predaje **trenutni** graf, onaj posle primenjenih upita, a ne učitani. Kad
  workspace nema graf, vraća `None` i ne poziva plugin. Grešku plugin-a ne guta, jer kako se ona
  prikazuje odlučuje web sloj.
- Ništa od ovoga ne zavisi od web framework-a: platforma se sklapa i u običnoj skripti, a web
  aplikacija samo na startu napravi injector i drži jedan `GraphExplorer`.

## Testovi

Unit testovi su pisani sa `unittest`-om, po uzoru na `11-app/datasource-db/shop/db/test.py` sa
vežbi, i nalaze se u `platform/tests/`. Ne instaliraju se sa komponentom, nego rade nad
komponentama instaliranim u venv-u, isto kao aplikacija.

| Fajl | Šta proverava |
|---|---|
| `test_graph.py` | model grafa: jedan čvor po id-u, smer grafa i grana, tipovi vrednosti, brisanje čvora, jednakost grana, i da model drži svaku vrstu grafa iz spec 3.6 (povezan i nepovezan, cikličan i acikličan, usmeren i neusmeren) |
| `test_plugin_abstractions.py` | apstrakcije plugin-a: koje metode svaka zahteva, da klasa kojoj fali metoda ne može da se instancira, i da `api` ne import-uje ništa iz platforme ni iz plugin-a |
| `test_composition.py` | sklapanje platforme: servisi su singleton-i unutar jednog injector-a, dva injector-a ne dele ništa, platforma se sklapa bez web framework-a, i `GraphExplorer` radi samo nad aktivnim workspace-om |
| `test_plugin_communication.py` | komunikacija platforme sa plugin-ima preko Stub objekata oba tipa (spec 3.6): parametri koje data source traži stižu do `load`, a graf koji vrati ostaje u aktivnom workspace-u; visualizer dobija trenutni podgraf posle upita, ne učitani graf; plugin se bira po identifier-u, a nepoznat je `KeyError` sa spiskom dostupnih; plugin pogrešnog tipa i dva plugin-a sa istim identifier-om se odbijaju; greška plugin-a stiže do pozivaoca i ne menja workspace |
| `test_search.py` | pretraga: pogodak u nazivu ili vrednosti atributa bez obzira na veličinu slova, broj i datum kao tekst, id čvora i atributi grana se ne pretražuju, prazan upit se odbija |
| `test_filter.py` | filter: čitanje `<atribut> <komparator> <vrednost>` i odbijanje lošeg reda, prekinutog ili dupliranog komparatora; svih šest komparatora; poređenje po tipu atributa (broj, decimalni broj, datum, tekst, `true`/`false`), greška za vrednost pogrešnog tipa, prazan rezultat za atribut koji nema nijedan čvor |
| `test_subgraph.py` | rezultat upita je indukovani podgraf sa kopijama čvorova i grana, zadržava smer, ne menja graf nad kojim se primenjuje, i to važi na svakoj vrsti grafa iz `graphs.py` |
| `test_query_chain.py` | upiti jedan za drugim (G1 → G2 → G3): pretraga i filter u bilo kom redosledu, atribut koji je nestao sa svojim čvorovima, greška tipa posle upita koji su suzili graf, i vrednost koju dokument prihvata nije greška ni kad u podgrafu više nema njenog tipa |
| `test_workspace.py` | workspace: učitavanje, lanac upita, uklanjanje upita iz sredine, `reset`, `clear`, neuspeo upit ne menja stanje, nezavisni workspace-i i `WorkspaceService` |
| `graphs.py` | grafovi nad kojima testovi rade, napravljeni ručno |
| `plugin_stubs.py` | Stub plugin-i (`StubDataSource`, `StubVisualizer`) koji pamte šta im je platforma dala, plugin-i koji greše na po jedan način, i `assemble()` koji sklapa platformu kroz `PlatformModule` sa `entry_points` koji vode do tih klasa, pa testovima ne treba nijedan instaliran plugin |

```shell
./test.sh                                       # reinstalacija komponenti + svi testovi
./test.sh -v                                    # isto, uz ime svakog testa
python -m unittest discover -s platform/tests   # samo testovi, bez reinstalacije
```

Test označen sa `@unittest.expectedFailure` opisuje poznat bag i ima komentar koji ga imenuje.
Rezultat takvih testova unittest prijavljuje kao `expected failures=N`, i to se računa kao
prolaz. Ispravka baga skida dekorator, a test koji počne da prolazi dok je dekorator još tu
unittest prijavljuje kao neuspeh (`unexpected success`), pa dekorator ne može da ostane zaboravljen.

## Razvojne skripte

Posle svake izmene komponente potrebno ju je ponovo `pip install`-ovati da bi se promene videle u
`site-packages`. Taj ciklus pokrivaju skripte:

```shell
source venv/bin/activate
./run.sh          # clean + reinstall svih komponenti + runserver
./test.sh         # clean + reinstall svih komponenti + unit testovi
./install.sh      # samo clean + reinstall svih komponenti
./clean.sh        # samo čišćenje: deinstalacija komponenti + brisanje build/, dist/, *.egg-info/
```

Sve skripte zahtevaju aktivirano virtuelno okruženje.

> Napomena: `graph_explorer` je PEP 420 namespace paket koji dele sve komponente. Nijedna od njih
> ne sme da sadrži `graph_explorer/__init__.py` (podpaketi ispod njega ga zadržavaju).

## Način rada

Grane, issue-i, commit poruke i pull request-ovi prate pravila iz specifikacije (3.3). Opisani su u
[`CONTRIBUTING.md`](CONTRIBUTING.md).
