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
jedan data source plugin, oba visualizer plugin-a radi Stefan, a jezgro i web aplikacija su
podeljeni po funkcionalnostima.

| Deo | Stefan Nalčić | Ivan Đuketić |
|---|---|---|
| `api` | model grafa, pravilo za naziv čvora, full control za visualizer plugin-e | apstrakcije plugin-a, low-code visualizer API |
| `platform` | prepoznavanje plugin-a, `GraphExplorer` i sklapanje kroz DI | pretraga i filtriranje, workspace-i, CLI |
| plugin-i | `datasource_json`, `simple_visualizer`, `block_visualizer` | `datasource_xml`, prelazak `simple_visualizer`-a na low-code API |
| `graph_explorer` | Django aplikacija, Main View, Bird View, smer grana, kontrole layout-a, semantički zum, tabovi workspace-a | Tree View, fokus na sva tri prikaza, traka za pretragu i filter, terminal |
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
curl -L -o graph_explorer/webapp/static/d3.v7.min.js https://d3js.org/d3.v7.min.js   # samo prvi put
cd graph_explorer
python manage.py migrate
python manage.py runserver
```

> Django projekat se ne instalira kao komponenta, nego se pokreće preko `manage.py`. Njegov
> `pyproject.toml` postoji da deklariše zavisnosti (platforma i plugin-i), po specifikaciji.

Na stranici se bira instalirani data source plugin, unose parametri koje on traži
(`get_parameters()`, za JSON je to `file_path`, npr. `datasource_json/data/registry_cyclic.json`
sa punom putanjom) i učitava graf u aktivni workspace. Graf se crta na Main View-u, kroz izabrani
visualizer plugin (v. "Main View"), a pored njega su Bird View i graf kao uvučen tekst. Prikazi
zauzimaju visinu koja je u prozoru ostala, pa se vide svi istovremeno (spec 2.1.1).

- **Sklapanje.** `WebAppConfig.ready()` (`webapp/apps.py`) je jedino mesto gde se platforma
  sklapa: napravi injector iz `PlatformModule`, uzme jedan `GraphExplorer` i pokrene ga, pa se
  plugin-i pronalaze jednom, na startu. View-ovi do platforme dolaze samo preko `explorer()` u
  `webapp/views.py` i u njima nema logike koju bi platforma mogla da drži.
- **Akcije.** Učitavanje i brisanje grafa i izbor visualizer-a su POST forme sa CSRF token-om,
  posle kojih sledi redirect na stranicu, pa osvežavanje stranice ne ponavlja akciju. Izuzetak je
  `/layout`, koji pamti podešavanje rasporeda i ne vraća stranicu (v. "Kontrole rasporeda"). GET na
  `/load`, `/clear`, `/visualizer` i `/layout` samo vraća na stranicu.
- **Greške.** Ono što data source odbije (putanja do fajla koji ne postoji, neispravan dokument,
  referenca na nepostojeći id) prikazuje se na stranici kao `<vrsta>: <poruka>`, a ne kao greška
  servera. Graf koji je bio učitan ostaje, a ukucana putanja ostaje u polju da se ispravi.
- **Tekst grafa.** Pravi ga `GraphTextView` iz platforme: čvor, ispod njega atributi, pa grane
  (`<labela> -> <čvor>`, kod neusmerene grane `--`). Graf nije stablo, pa se svaki čvor razvije
  jednom, a svaki kasniji dolazak do njega ispiše kao `(already shown)`. Tako cikličan graf ima
  kraj, a ciklusi se i dalje vide. Koren je najpovezaniji čvor, a čvorovi do kojih se od njega ne
  stiže dolaze posle, pod naslovom koji kaže koliko ih je.
- **Imena.** Paket podešavanja je `config`, a aplikacija `webapp`. Ne smeju se zvati
  `graph_explorer`, `api`, `platform` ni `datasource`, jer su to delovi deljenog namespace paketa
  i aplikacija sa tim imenom bi ga zaklonila.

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
# data source plugin (datasource_json/pyproject.toml)
[project.entry-points."graph_explorer.datasource"]
datasource_json = "graph_explorer.datasource.json.datasource:JsonDataSource"

# visualizer plugin (simple_visualizer/pyproject.toml)
[project.entry-points."graph_explorer.visualizer"]
simple_visualizer = "graph_explorer.visualizer.simple.visualizer:SimpleVisualizer"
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

### Naziv čvora

Visualizer na čvoru ispisuje nešto što ga određuje (spec 2.3.1), a dokument iz kog je čvor nastao
vidi prvi put. Zato je pravilo za naziv na jednom mestu, u `api`-ju od kog svaki visualizer već
zavisi, pa isti čvor ima isti naziv u svakom od njih:

```python
from graph_explorer.api.services import NodeLabeller

labeller = NodeLabeller(graph, max_length=24)   # jednom pročita ceo graf
labeller.label(node)                            # naziv jednog čvora
```

Naziv je prvo što postoji od ovoga:

1. atribut `name`, `label` ili `title`, tim redom;
2. tekstualni atribut čije se vrednosti **najviše razlikuju** od čvora do čvora: broj različitih
   vrednosti kroz broj čvorova koji taj atribut imaju, najmanje 0.5. Kad se dva atributa
   razlikuju jednako, važi onaj koji je u dokumentu prvi. `type`, `kind` i `category` se ne
   gledaju, jer kažu koje je vrste čvor, a ne koji je;
3. id čvora, koji je uvek jedinstven.

U demo podacima gradovi, firme i ljudi imaju `name`. Adrese ga nemaju, pa ih imenuje `street` (135
različitih vrednosti na 140 adresa). Koren dokumenta ima samo `type` i datum, pa mu ostaje id.

Razlike se mere nad grafom koji visualizer dobije, a to je podgraf posle primenjenih upita. Kad
upit ostavi samo jedan čvor, svi njegovi atributi se razlikuju jednako. Adresa i tada zadržava
ulicu, jer se njen `type` ne gleda, ali čvor koji ispred ulice ima npr. `status` bio bi nazvan po
njemu. Atribut `name` od upita ne zavisi.

Broj, datum i `true`/`false` nikad nisu naziv, ni kad su različiti na svakom čvoru. Tekst u više
redova postaje naziv u jednom redu. Naziv duži od `max_length` se skraćuje i završava sa `…`. Tu
dužinu visualizer sme da promeni. Simple i Block je ne menjaju, pa se čvor u oba zove isto.

## Data source plugin-i

Data source plugin parsira **proizvoljan** dokument svog formata, ne jedan unapred zadat oblik, i
gradi **usmeren** graf. Graf je cikličan kad dokument ima reference (spec 2.2).

### JSON (`datasource_json`)

| Parametar | Obavezan | Podrazumevano | Značenje |
|---|---|---|---|
| `file_path` | da | | putanja do JSON fajla |
| `id_key` | ne | `@id` | ključ kojim objekat navodi svoj id |
| `ref_key` | ne | `@ref` | ključ kojim objekat pokazuje na drugi objekat |

Platforma od korisnika traži samo `file_path` (`get_parameters()`). `id_key` i `ref_key` su
opciona podešavanja semantike reference (spec 2.2), za dokument koji je izražava drugim ključevima.
Ako se pošalju prazni, važe podrazumevani.

| JSON | Graf |
|---|---|
| objekat `{}` | čvor sa id-em iz `@id`, a objekat bez njega dobija generisan id |
| skalar (`"a"`, `1`, `1.5`, `true`) | atribut čvora, sa tipom iz dokumenta |
| ugnježden objekat, niz objekata | čvor, i grana sa labelom = ključ |
| string jednak nečijem `@id`, sam ili u nizu | grana do tog čvora |
| `{"@ref": "<id>"}` | grana do tog čvora, bez novog čvora |
| niz skalara | jedan spojen atribut (`"sr, en"`), a niz od jednog elementa zadržava tip |
| `null` | preskače se |

- **Reference.** JSON nema pojam reference, pa plugin uvodi svoju semantiku: objekat navodi id sa
  `@id`, a drugi na njega pokazuju stringom jednakim tom id-u ili objektom `{"@ref": "<id>"}`.
  Reference se razrešavaju u drugom prolazu, pa smeju da pokažu i unapred, na objekat koji je
  kasnije u dokumentu. String koji ne odgovara nijednom `@id`-u ostaje običan atribut.
- **Tipovi.** Brojevi i `true`/`false` stižu tipizovani iz JSON-a. JSON nema datum, pa se string u
  ISO obliku (`1990-03-14`) čita kao `date`. Zato `born < 2000-01-01` poredi datume, a ne tekst.
  Ostali tekst ostaje `str`.
- **Grana** vodi od objekta ka objektu koji on sadrži ili na koji pokazuje, i nosi atribut
  `label` sa ključem pod kojim je taj objekat ili referenca zapisan.
- **Redosled.** Atributi i grane čvora prate redosled ključeva u dokumentu, iako se string (koji
  može biti referenca) razrešava tek u drugom prolazu.
- **Dva objekta sa istim `@id`-om** ostaju dva čvora (drugi dobija sufiks), jer bi ih spajanje
  izgubilo jedan. Referenca na takav id je greška, jer ne imenuje jedan čvor.
- **Bilo koji ispravan JSON** daje graf: niz na korenu daje čvor za svaki objekat, niz u nizu se
  čita kao ravan (i na korenu i u objektu), a dokument bez ijednog objekta (`[]`, `42`, `"tekst"`)
  daje prazan graf.
- **Greške** kažu šta nije u redu: fali `file_path`, fajl ne postoji, fajl nije ispravan JSON
  (poruka navodi fajl i mesto greške), ili `@ref` pokazuje na id koji ne postoji. Fajl se čita kao
  UTF-8, sa ili bez BOM-a.

Demo podaci su u `datasource_json/data/`, za prikaz acikličnog i cikličnog grafa (spec 2.2):

| Fajl | Sadržaj |
|---|---|
| `registry_acyclic.json` | 306 čvorova, 305 grana: stablo (registar → gradovi, firme, ljudi → adrese), bez ciklusa |
| `registry_cyclic.json` | isti čvorovi, 1021 grana: isti podaci uz reference unazad |

Ciklusi u `registry_cyclic.json` su namerni i različitog oblika: osoba → adresa → `owner` nazad do
te osobe, osoba → `employer` → firma → `employees` nazad do osoba, lanci preko `friend`, i
`person_0` koji je sam sebi `mentor` (petlja). Dokumenti se generišu skriptom sa fiksnim seed-om,
pa ponovno pokretanje daje iste fajlove:

```shell
python datasource_json/tools/generate_data.py
```

## Visualizer plugin-i

Visualizer plugin od grafa pravi string sa SVG oznakama (spec 2.3). On određuje kako graf
**izgleda**, a ne gde se šta nalazi: u oznakama nema koordinata, jer čvorove raspoređuje platforma.
Zato je raspored isti za svaki visualizer, a dizajn je u plugin-u.

### Ugovor o oznakama

Platforma graf čita nazad iz oznaka, pa ih svaki visualizer piše na isti način:

| Oznaka | Atributi | Značenje |
|---|---|---|
| `<g class="links">`, pa `<g class="nodes">` | | tim redom, da se čvorovi crtaju preko grana |
| `<path class="link">`, po jedna za svaku granu | `data-source`, `data-target` | id-evi krajeva |
| | `data-directed` | `true` ili `false`: da li grana dobija strelicu |
| | `data-details` | tekst koji se prikazuje na prelazu mišem |
| `<g class="node">`, po jedna za svaki čvor | `data-id`, `data-label` | id i naziv čvora |
| | `data-details` | tekst koji se prikazuje na prelazu mišem |
| | `data-width`, `data-height` | pravougaonik u koji raspored ne pušta druge čvorove |
| element klase `node-shape`, tačno jedan i direktno u svakom čvoru | | oblik čvora, nacrtan oko koordinatnog početka. Na njegovoj ivici se završava strelica, a iz daljine je on sve što se od čvora vidi |

- Grana nema `d`, a čvor nema `transform`: njih računa platforma.
- Nema `<svg>`, `<style>` ni `<script>`, jer je sav statički sadržaj u platformi. Plugin sme da ima
  samo jinja2 template od kog pravi string.
- Šta je u čvoru pored `node-shape`, stvar je plugin-a: SVG, ili HTML u `<foreignObject>`.
- Vrednosti dolaze iz korisnikovog dokumenta, pa moraju biti escape-ovane. Inače bi `<` pokvario
  crtež, a `<script>` iz dokumenta bi se izvršio na stranici.

Ugovor proverava `platform/tests/test_markup_contract.py`, nad **svakim** visualizer-om koji je
instaliran. Nov plugin je time proveren čim se instalira, bez ijednog novog testa.

### Simple (`simple_visualizer`)

Čvor je krug sa jednim nazivom ispod (spec 2.3.1). Naziv bira `NodeLabeller` (v. "Naziv čvora"), a
id i svi atributi su u `data-details`. Kod grane su tu njeni atributi i krajevi, sa nazivom i id-em
(`Ana (p1) -> Novi Sad (c1)`, kod neusmerene `--`), jer id koji je napravio data source sam ne
govori ništa.

Jinja2 template se instalira u `templates/` virtuelnog okruženja (`[tool.setuptools.data-files]`) i
odatle se čita preko `sys.prefix`, kao u `11-app` sa vežbi. Taj folder dele sve komponente, pa ime
fajla nosi ime plugin-a: `simple-visualizer.html`.

### Block (`block_visualizer`)

Čvor je pravougaonik sa nazivom i, ispod linije, svojim atributima, po jedan u redu
(spec 2.3.2). Naziv, detalji i grane su isti kao u Simple-u, pa se izborom drugog visualizer-a
menja samo izgled čvora. Plugin je dodat bez ijedne izmene u platformi i u `main_view.js`.

- **Vrednost je ispisana po svom tipu.** Broj, datum, `true`/`false` i tekst imaju svaki svoju boju,
  pa se datum `1990-03-14` razlikuje od teksta `"1990-03-14"`. To je i razlika po kojoj ih filter
  poredi. Plugin samo navede tip (`data-type`), a boje su u CSS-u platforme.
- **Blok je velik koliko i ono što na njemu piše**, i tu veličinu dobija raspored. Tekst može da
  izmeri samo pregledač, pa je na bloku font fiksne širine: u njemu je širina reda poznata unapred,
  iz broja znakova. Visine i veličine slova su zato na dva mesta, u `style.css` i u plugin-u, a test
  web aplikacije proverava da su iste.
- **Ograničenje.** Na bloku je najviše 12 redova od po 32 znaka, da jedan čvor sa sto atributa ne
  pokrije graf. Kad ih ima više, poslednji red kaže koliko ih fali (`+29 more`). Predugačak red
  se skraćuje tako da ostane i deo naziva i deo vrednosti. Na prelazu mišem se vidi sve.
- **Tekst je HTML** (`<foreignObject>`), a ne SVG `<text>`. SVG tekst pregledač ponovo raspoređuje
  na svaki pomeraj, a ovde je to preko hiljadu redova. Na demo grafu je sa SVG tekstom prevlačenje
  bloka išlo na 12 slika u sekundi, a sa HTML-om na 54.

## Main View

Main View je centralno platno (spec 2.1.1). String koji vrati visualizer ugradi se u stranicu, a
`webapp/static/main_view.js` ga preko D3 v7 rasporedi i učini interaktivnim. Skripta graf čita
**samo iz oznaka** (v. "Ugovor o oznakama") i ne zna koji ih je plugin napravio, pa radi isto sa
svakim visualizer-om.

| Radnja | Šta se dešava |
|---|---|
| točkić ili dupli klik | zum, ka tački na kojoj je miš |
| prevlačenje platna | pomera se pogled |
| prevlačenje čvora | čvor prati miš, a njegovi susedi idu za njim. Pušten čvor se ne zakucava, nego se vraća u raspored |
| miš na čvoru ili grani | prikazuju se njihovi detalji (`data-details`), a grana se i istakne |
| dugme **Fit to view** | ceo graf je ponovo u okviru platna |
| klizači ispod platna | graf se raširi ili skupi (v. "Kontrole rasporeda") |

- **Izbor visualizer-a** je pored naslova. Dok se ništa ne izabere, crta Simple
  (`DEFAULT_VISUALIZER` u `webapp/views.py`), a bez njega bilo koji instaliran. "Prvi instaliran" ne
  bi bio isti na svakom računaru. Izbor se pamti u sesiji, jer je to način na koji neko voli da gleda
  graf, a ne osobina grafa, pa važi i za sledeći učitan graf. Promena crta isti graf u drugom stilu.
  Visualizer koji padne ostavlja stranicu bez svog crteža, ali sa porukom o grešci i sa svime
  ostalim, pa može da se izabere drugi.
- **Raspored** računa `d3.forceSimulation`. Grane privlače svoje krajeve, čvorovi se međusobno
  odbijaju, a svaki je blago privučen sredini, pa se delovi nepovezanog grafa ne udaljavaju jedan
  od drugog. Sudaranje čuva pravougaonik svakog čvora (`data-width`, `data-height`), i za krugove i
  za blokove. Raspored se izračuna do kraja **pre** prvog crtanja, pa se graf odmah čita. Isti graf
  posle osvežavanja stranice stoji isto.
- **Veličina.** Raspored demo grafa (306 čvorova, 1021 grana) traje oko 0.9 s, a grafa od 1000
  čvorova i 3500 grana oko 2 s.
- **Grana pod mišem.** Na umanjenom grafu grana je tanja od piksela i u nju se ne može pogoditi, pa
  se računa najbliža grana, ako je dovoljno blizu. Za krivu se računa rastojanje do same krive, pa se
  od dve grane između ista dva čvora istakne ona na koju je pokazano.
- **Smer grane.** Usmerena grana se završava strelicom koja vrhom dodiruje ivicu ciljnog čvora, a
  neusmerena je obična linija. Visualizer samo navede smer (`data-directed`), a strelicu daje
  platforma: `<marker>` je u `index.html`, a pravilo ko je dobija u `style.css`. Ivica se meri na
  onome što je visualizer nacrtao (`node-shape`), kao pravougaonik sa zaobljenim ćoškovima, zajedno
  sa debljinom linije. Krug je isto to, samo sa ćoškovima do sredine, pa jedan račun važi i za krug i
  za blok. Svaki drugi oblik se meri kao pravougaonik oko njega.
- **Istaknuta grana** dobija i istaknutu strelicu, koja je na ekranu duga najmanje 11 piksela. Tako se
  na prelazu mišem smer vidi i kad je graf toliko umanjen da se ostale strelice ne vide.
- **Grane između ista dva čvora** se ne preklapaju (spec 2.1.1). Grana koja je sama u svom paru je
  prava linija, a ona koja par deli je kriva, savijena desno od svog smera. `A->B` i `B->A` idu u
  suprotnim smerovima, pa se istim pravilom savijaju na suprotne strane. Druga grana u istom smeru
  savija se dvaput više. Strelica krive gleda u sredinu ciljnog čvora i staje na njegovu ivicu, a
  kriva se ispravlja dovoljno rano da cela strelica ostane van čvora, i kad mali blok stoji uz veliki.
- **Petlja** (grana od čvora do njega samog) ide oko gornjeg desnog ćoška svog čvora, a svaka
  sledeća oko prethodne. Ne raste sa čvorom, pa i na velikom bloku ostaje mala i uz njega.
- **Neusmeren graf.** `A--B` i `B--A` su u njemu ista grana (kao `Edge.__eq__` u modelu), pa se crta
  jedna linija, a na prelazu mišem se vide detalji obe.

### Prikaz iz daljine

Veliki graf ceo stane na platno tek toliko umanjen da je tekst na čvorovima visok nekoliko piksela.
Ne može da se pročita, a prekriva ono zbog čega se graf gleda iz daljine: njegovu strukturu. Zato se
ispod zuma 0.6 (`TEXT_MIN_SCALE` u `main_view.js`), gde bi slova bila manja od 6 piksela, od čvora crta
**samo oblik**. Kad se pogled približi, tekst se vraća, a mali graf ga ima odmah. Tako rade i alati
graf baza, npr. Neo4j Browser (spec 2.4), a zove se semantički zum.

- **Iz daljine sve i dalje radi**: detalji na prelazu mišem, klik i prevlačenje čvora.
- **Važi za svaki visualizer.** U `style.css` se sakriva sve što je u čvoru osim `node-shape`, bez
  ijedne klase iz plugin-a. Čvor čiji je oblik klase `node-box` (beo, jer se na njemu piše) iz daljine
  dobija boju, jer bi se prazna bela kutija slabo videla.
- **Okvir grafa se ne menja.** Tekst je sakriven sa `visibility`, a ne sa `display`, pa i dalje ima
  svoju veličinu i graf se uklapa u platno isto, video se tekst ili ne.
- **Bird View** crta samo oblike uvek, i kad je Main View uvećan. On isti crtež prikazuje preko
  `<use>`, a do te kopije CSS selektor spolja ne dopire. Zato se tekst uključuje CSS svojstvom
  `--node-text`, koje se u kopiju nasleđuje sa mesta na kom ona stoji.
- **Prati događaj** `main-view:zoom`, a ne ugrađeni zum, pa radi i kad ga skripta zameni svojim.

### Kontrole rasporeda

Graf mora da ostane pregledan bez obzira na veličinu (spec 2.4). Razmaci koji odgovaraju grafu od
trista krugova pretesni su za hiljadu blokova, pa ih korisnik menja klizačima ispod Main View-a:

| Klizač | Sila (D3) | Podrazumevano | Opseg |
|---|---|---|---|
| **edge length** | `forceLink`: dužina kojoj grana teži | 90 | 10 – 600 |
| **repulsion** | `forceManyBody`: koliko se čvorovi međusobno odbijaju | 260 | 20 – 3000 |
| **padding** | `forceCollide`: prazan prostor oko čvora | 6 | 0 – 60 |

- **Kad se klizač pusti**, raspored se računa ponovo, bez osvežavanja stranice, i graf se uklopi u
  platno, a Bird View ga prati. Dok se klizač pomera menja se samo broj pored njega: raspored grafa
  od 1000 čvorova traje oko 2 s, pa bi klizač zastajkivao. Dok se raspored računa piše
  *laying out…*.
- **Isti brojevi uvek daju isti raspored.** Računa se od početka, a ne od mesta na kojima su čvorovi
  trenutno. Zato osvežavanje stranice ne pomera ništa, a dugme **Defaults** vraća baš onaj raspored
  sa kojim se graf otvorio, i kad su čvorovi u međuvremenu prevlačeni.
- **Izbor se pamti u sesiji**, kao i izbor visualizer-a: važi posle svake akcije na stranici, za
  sledeći graf, za sve workspace-ove i za oba visualizer-a. Pamti se samo ono što je korisnik
  promenio. Podešavanje koje nije dirao prati podrazumevanu vrednost, a **Defaults** briše izbor.
- **Podela posla.** Podrazumevane vrednosti, opsezi i provera vrednosti su u platformi
  (`LayoutSettings` u `use_cases/layout.py`) i ne zavise od web framework-a. Stranica vrednosti koje
  važe upiše na platno (`data-distance`, `data-repulsion`, `data-padding`), i to je jedino mesto sa
  kog ih `main_view.js` čita. `layout_controls.js` ne raspoređuje ništa: javi šta je promenjeno
  događajem `layout:change` i to pošalje na `POST /layout` (odgovor je 204, ili 400 sa razlogom).

Primer: na grafu od 1000 čvorova i 3500 grana nekoliko blokova se na podrazumevanim vrednostima
preklapa. Sa vrednostima 300 / 1500 / 20 graf je oko dva puta širi i nijedan čvor ne stoji preko
drugog, ni kao krug ni kao blok.

### Događaji i ponašanja

Ostali delovi stranice prate Main View preko događaja na `document`, a ne preko njegovog koda
(Observer):

| Događaj | Kada | `event.detail` |
|---|---|---|
| `main-view:layout` | čvorovi su na svojim mestima: na početku, kad se raspored smiri posle prevlačenja, i kad se izračuna po drugim podešavanjima | |
| `main-view:zoom` | vidi se drugi deo grafa: pogled je pomeren ili zumiran, ili je platno promenilo veličinu | `x`, `y` i `k` pogleda, `width` i `height` platna |
| `main-view:ready` | graf je nacrtan i sva ponašanja su postavljena | |
| `graph:select` | kliknut je čvor | `id` čvora |

Dva događaja Main View i sluša, i ne zna ko ih šalje: na `main-view:show` dovodi tačku grafa
`{x, y}` u sredinu platna, a na `layout:change` raspoređuje graf ponovo, po novim vrednostima za
`{distance, repulsion, padding}` ili samo za neke od njih.

Svako ponašanje je zaseban handler sa imenom, pa skripta može da skine ili zameni jedno, a da
ostala rade dalje: `.zoom` i `.tooltip` su na platnu (`#main-view`), a `.drag` i `click.select` na
svakom čvoru (`.node`).

```js
document.addEventListener("main-view:ready", () => {
    const nodes = d3.selectAll("#main-view .node");
    nodes.on(".drag", null);                                          // bez prevlačenja čvorova
    nodes.on("click.select", (event, node) => console.log(node.id));  // svoj klik umesto ugrađenog
});
```

## Bird View

Bird View prikazuje ceo graf, ma koliko Main View bio uvećan, i pravougaonik oko dela koji se na
Main View-u vidi (spec 2.1.1). Sve je u `webapp/static/bird_view.js`.

- **Graf se ne crta i ne raspoređuje drugi put.** Stranica preko `<use href="#drawing">` još jednom
  prikazuje crtež sa Main View-a. Zato izgleda kako ga je visualizer nacrtao, a čvor koji se tamo
  prevlači pomera se i ovde. Od čvora se vidi samo oblik, jer bi tekst bio presitan za čitanje.
- **Pravougaonik.** Main View tačku grafa `p` crta na mestu `k * p + (x, y)`. Čitano unazad, na
  platnu se vidi deo grafa od tačke `(-x / k, -y / k)`, veličine `width / k` puta `height / k`. Kad
  se pogled umanji (`zoom out`), `k` je manje, vidi se veći deo grafa, pa je i pravougaonik veći. Kad
  se uveća, pravougaonik je manji. Rečenica u specifikaciji kaže obrnuto, ali bi tada pravougaonik
  prestao da pokazuje ono što se vidi, a na njenoj skici pokazuje baš to.
- **Razmera** je ona u kojoj i graf i pravougaonik staju celi. Kad je pogled odvučen od grafa, tako
  se vidi na kojoj je strani graf.
- **Kretanje po grafu.** Prevlačenje pravougaonika, ili klik pored njega, pokazuje to mesto na Main
  View-u. Bird View pogled ne pomera sam, nego to traži događajem `main-view:show`.

Bird View zna samo za događaje Main View-a, a ne i za njegov kod, pa ih prati isto i kad pogled ili
čvorove pomera neko drugi.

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
explorer.parameters_of("datasource_json")       # parametri koje data source traži: ["file_path"]
explorer.load("datasource_json",                # graf ide u aktivni workspace
              {"file_path": "datasource_json/data/registry_cyclic.json"})
explorer.apply(Filter.parse("age > 30"))        # upit nad aktivnim workspace-om
html = explorer.render("simple_visualizer")     # HTML trenutnog podgrafa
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
vežbi. Testovi platforme su u `platform/tests/`, testovi plugin-a u `tests/` foldera tog
plugin-a, a testovi web aplikacije u `graph_explorer/webapp/tests.py` (Django-ov `TestCase`). Ne
instaliraju se sa komponentom, nego rade nad komponentama instaliranim u venv-u, isto kao
aplikacija.

| Fajl | Šta proverava |
|---|---|
| `test_graph.py` | model grafa: jedan čvor po id-u, smer grafa i grana, tipovi vrednosti, brisanje čvora, jednakost grana, i da model drži svaku vrstu grafa iz spec 3.6 (povezan i nepovezan, cikličan i acikličan, usmeren i neusmeren) |
| `test_plugin_abstractions.py` | apstrakcije plugin-a: koje metode svaka zahteva, da klasa kojoj fali metoda ne može da se instancira, i da `api` ne import-uje ništa iz platforme ni iz plugin-a |
| `test_node_labeller.py` | naziv čvora (`NodeLabeller`): redosled `name`, `label`, `title`, izbor atributa čije se vrednosti najviše razlikuju i prag od 0.5, `type`, `kind` i `category` nikad nisu naziv, čvor koji filter ostavi samog zadržava naziv, broj, datum i `true`/`false` nikad nisu naziv, id kad ništa ne razlikuje čvor, skraćivanje na `max_length` i odbijanje dužine koja nema smisla |
| `test_composition.py` | sklapanje platforme: servisi su singleton-i unutar jednog injector-a, dva injector-a ne dele ništa, platforma se sklapa bez web framework-a, i `GraphExplorer` radi samo nad aktivnim workspace-om |
| `test_plugin_communication.py` | komunikacija platforme sa plugin-ima preko Stub objekata oba tipa (spec 3.6): parametri koje data source traži stižu do `load`, a graf koji vrati ostaje u aktivnom workspace-u; visualizer dobija trenutni podgraf posle upita, ne učitani graf; plugin se bira po identifier-u, a nepoznat je `KeyError` sa spiskom dostupnih; plugin pogrešnog tipa i dva plugin-a sa istim identifier-om se odbijaju; greška plugin-a stiže do pozivaoca i ne menja workspace |
| `test_search.py` | pretraga: pogodak u nazivu ili vrednosti atributa bez obzira na veličinu slova, broj i datum kao tekst, id čvora i atributi grana se ne pretražuju, prazan upit se odbija |
| `test_filter.py` | filter: čitanje `<atribut> <komparator> <vrednost>` i odbijanje lošeg reda, prekinutog ili dupliranog komparatora; svih šest komparatora; poređenje po tipu atributa (broj, decimalni broj, datum, tekst, `true`/`false`), greška za vrednost pogrešnog tipa, prazan rezultat za atribut koji nema nijedan čvor |
| `test_subgraph.py` | rezultat upita je indukovani podgraf sa kopijama čvorova i grana, zadržava smer, ne menja graf nad kojim se primenjuje, i to važi na svakoj vrsti grafa iz `graphs.py` |
| `test_query_chain.py` | upiti jedan za drugim (G1 → G2 → G3): pretraga i filter u bilo kom redosledu, atribut koji je nestao sa svojim čvorovima, greška tipa posle upita koji su suzili graf, i vrednost koju dokument prihvata nije greška ni kad u podgrafu više nema njenog tipa |
| `test_workspace.py` | workspace: učitavanje, lanac upita, uklanjanje upita iz sredine, `reset`, `clear`, neuspeo upit ne menja stanje, nezavisni workspace-i i `WorkspaceService` |
| `test_text_view.py` | tekst grafa (`GraphTextView`): atributi i grane sa labelom, izbor korena i čvorovi do kojih se od njega ne stiže, ciklus i petlja kao `(already shown)`, svaki čvor razvijen tačno jednom na svakoj vrsti grafa iz `graphs.py`, neusmerena grana iz oba kraja ali ne nazad, i dugačak lanac bez udaranja u granicu rekurzije |
| `test_markup_contract.py` | ugovor o oznakama (tabela gore) nad svakim **instaliranim** visualizer-om: redosled grupa, svaka grana i svaki čvor tačno jednom sa svojim atributima, i grane koje dele oba kraja svaka sa svojim detaljima, jedan `node-shape` po čvoru, direktno u njemu i oko koordinatnog početka, bez koordinata i statičkog sadržaja. Crta sve vrste grafa iz `graphs.py`, prazan graf, cikličan graf od 250 čvorova, graf sa više grana između ista dva čvora i graf čije vrednosti pokušavaju da ubace svoje oznake |
| `test_layout.py` | podešavanja rasporeda (`LayoutSettings`): podrazumevane vrednosti su položaji svojih klizača, izbor menja samo svoje podešavanje, vrednost van opsega ili koja nije ceo broj se odbija i tad se ne menja ništa, a zapamćena vrednost koja više nije dozvoljena se odbacuje |
| `graphs.py` | grafovi nad kojima testovi rade, napravljeni ručno |
| `markup.py` | čita oznake kao pregledač, da testovi pitaju za elemente i atribute a ne za tekst template-a |
| `plugin_stubs.py` | Stub plugin-i (`StubDataSource`, `StubVisualizer`) koji pamte šta im je platforma dala, plugin-i koji greše na po jedan način, i `assemble()` koji sklapa platformu kroz `PlatformModule` sa `entry_points` koji vode do tih klasa, pa testovima komunikacije ne treba nijedan instaliran plugin |
| `datasource_json/tests/test_json_parser.py` | JSON parser: objekat, skalar, ugnježden objekat, niz i `null` (tabela gore), tipovi i datumi, reference stringom i sa `@ref` (i unapred, i na sebe), promenjeni `id_key`/`ref_key`, isti id na dva objekta, oba primera iz specifikacije (2.2 i 2.3.1), i dokumenti neobičnog oblika koji daju graf umesto greške |
| `datasource_json/tests/test_json_datasource.py` | JSON plugin: platforma ga pronalazi kroz `entry_points` i učitava graf kroz njega, filter poredi tipove koje je plugin dao, čitanje fajla (UTF-8, BOM, opcioni ključevi), poruka za svaku grešku, i demo podaci (više od 200 čvorova, jedan acikličan, jedan cikličan, isti kao što ih skripta generiše, adrese imenovane ulicom, a gradovi, firme i ljudi atributom `name`) |
| `datasource_json/tests/graph_checks.py` | pomoćne funkcije: grane po id-evima krajeva, čvor po atributu, i da li graf ima ciklus |
| `simple_visualizer/tests/test_simple_visualizer.py` | simple visualizer: platforma ga pronalazi kroz `entry_points` i njime crta trenutni podgraf, čvor je krug sa jednim nazivom ispod, naziv je onaj koji daje `NodeLabeller`, detalji čvora i grane, veličina pravougaonika, template na svom mestu u okruženju i greška kad ga nema |
| `block_visualizer/tests/test_block_visualizer.py` | block visualizer: platforma ga pronalazi kroz `entry_points` i njime crta trenutni podgraf, na bloku su naziv i svi atributi, svaki sa tipom svoje vrednosti (datum nije tekst koji isto piše), čvor bez atributa, više atributa nego redova, predugačak naziv ili vrednost, blok je velik koliko i njegov tekst (i za znakove koji zauzimaju dva mesta ili nijedno), detalji grane, i template na svom mestu u okruženju |
| `graph_explorer/webapp/tests.py` | web aplikacija kroz Django-ov test klijent: plugin-i pronađeni na startu su na stranici, forma traži parametre data source-a, učitan dokument se prikazuje (i cikličan, svaki čvor tačno jednom), svaka greška učitavanja je poruka na stranici a ne 500, neuspeh ostavlja prethodni graf, brisanje grafa, GET ne menja ništa, i forme nose CSRF token koji ih propušta. Za prikaze: na Main View-u je crtež izabranog visualizer-a nad trenutnim podgrafom, Bird View pokazuje na isti crtež i ne ponavlja ga, svi prikazi su na stranici istovremeno, strelice iz `style.css` postoje na stranici, a u crtežu visualizer-a ih nema, izbor visualizer-a ostaje u sesiji i važi za sledeći graf, bez izbora crta Simple kojim god redom plugin-i bili instalirani, svaki instaliran visualizer o grafu kaže isto (nazivi, detalji, grane), veličine teksta u CSS-u su one sa kojima računa block, tekst čvorova se iz daljine sakriva pravilom koje ne imenuje nijednu klasu plugin-a, visualizer koji padne ne ruši stranicu, a vrednost iz dokumenta ostaje tekst. Za kontrole rasporeda: promena se pamti bez nove stranice, sledeća stranica nosi te vrednosti na platnu i na klizačima, posle upita, za sledeći graf, za svaki visualizer i svaki workspace, pogrešna vrednost se odbija sa razlogom, a **Defaults** briše izbor. Testovi ne izvršavaju JavaScript, pa ponašanje iz `main_view.js`, `bird_view.js` i `layout_controls.js` ovde nije pokriveno |

```shell
./test.sh                                              # reinstalacija komponenti + svi testovi
./test.sh -v                                           # isto, uz ime svakog testa
python -m unittest discover -s platform/tests          # samo testovi platforme, bez reinstalacije
python -m unittest discover -s datasource_json/tests   # samo testovi JSON plugin-a
python -m unittest discover -s simple_visualizer/tests # samo testovi simple visualizer-a
python -m unittest discover -s block_visualizer/tests  # samo testovi block visualizer-a
(cd graph_explorer && python manage.py test webapp)    # samo testovi web aplikacije
```

`test.sh` pokreće svaki folder sa testovima u posebnom procesu, jer testovi import-uju pomoćne
module iz svog foldera po imenu, a na kraju testove web aplikacije kroz `manage.py test`. Pokreće
se sve, a rezultat je neuspeh ako padne bilo šta. Argumenti (`-v`) idu samo unittest-u, jer ih
Django-ov runner čita drugačije.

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
