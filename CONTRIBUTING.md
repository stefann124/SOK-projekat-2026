# Način rada (Git i GitHub)

Repozitorijum prati pravila iz specifikacije projekta (3.3–3.5). Ocenjuje se i proces, ne samo kod,
pa ih se oba člana tima drže doslovno.

## Jezik

Sve što je na gitu i GitHub-u piše se na **engleskom**: commit poruke, nazivi grana, naslovi i
opisi issue-a i pull request-ova, milestone-ovi i labele. Kod, komentari i dokumentacija u
repozitorijumu (`README.md`, `docs/`) ostaju na srpskom.

## Issue-i i milestone-ovi

- Tri milestone-a: **1st checkpoint**, **2nd checkpoint**, **Project submission**. Milestone sadrži
  issue-e koji se rade do njegovog roka, a cilj je 100% završenosti do tog roka.
- Jedan issue je jedna atomična funkcionalnost i ima **jednog izvršioca** (assignee).
- Issue-i za tekući milestone postoje unapred. Nov posao prvo dobija issue, pa tek onda granu.
- Svaki issue nosi **jednu labelu tipa i jednu labelu komponente**:

| Tip | Kada |
|---|---|
| `feature` | nova funkcionalnost (`feature-*` grana) |
| `bug` | greška u postojećoj funkcionalnosti (`bugfix-*` grana) |
| `enhancement` | poboljšanje već spojene funkcionalnosti |
| `refactor` | refaktorisanje, primena obrazaca (spec 3.2) |
| `documentation` | README, dijagram klasa, uputstva (spec 3.4, 3.5) |
| `setup` | okruženje, skripte, `requirements.txt`, `.gitignore`, workflow-i u `.github/workflows/` |
| `test` | automatski testovi (`unittest`, Stub plugin-i) |

| Komponenta | Folder |
|---|---|
| `api` | `api/` |
| `platform` | `platform/` |
| `datasource` | `datasource_json/`, `datasource_xml/` |
| `visualizer` | `simple_visualizer/`, `block_visualizer/` |
| `web` | `graph_explorer/` |

## Grane (Trunk Based Development)

- **`main`** je jedina integraciona grana i kod na njoj uvek radi. Na nju se ne komituje direktno,
  sve ide preko pull request-a.
- **Nova funkcionalnost:** grana `feature-<naziv>`, tačno jedna po issue-u, napravljena iz
  ažuriranog `main`-a.
- **Bug u već završenoj funkcionalnosti:** ponovo se otvori **postojeći** issue (ne pravi se nov) i
  pravi se grana `bugfix-<naziv>`.
- **Sitna izmena (ne bug) posle spajanja:** stara feature grana se ne koristi ponovo, jer bi u nju
  morao da se spoji `main`. Pravi se nova grana istog naziva sa sufiksom `-enhancement`, npr.
  `feature-main-view-enhancement`.
- Ako issue zavisi od drugog (piše u opisu issue-a), grana se pravi tek kad je zavisnost spojena u
  `main`.

## Commit poruke

- **Svaka počinje sa `#<broj-issue-a>`**, npr. `#10 Add JSON data source plugin`.
- Zaboravljen broj se ispravlja sa `git rebase` pre push-a.

## Pull request

1. `git checkout main && git pull`, pa `git checkout -b feature-<naziv>`.
2. Commit-ovi sa `#<id>`, pa `git push -u origin feature-<naziv>`.
3. PR ka `main`-u, naslov `#<id> <šta radi>`. Telo počinje sa `Closes #<id>` (šablon se popuni sam).
4. Pre spajanja: `./test.sh` prolazi posle čiste reinstalacije, a aplikacija se pokreće sa
   `./run.sh`.
5. Spajanje je **Squash and merge**, sa porukom `#<id> <šta radi>`. Tako commit na `main`-u počinje
   brojem issue-a. Obična merge poruka (`Merge pull request #N from ...`) ne počinje brojem issue-a i
   krši pravilo.
6. Issue se zatvara sam, preko `Closes #<id>`.
7. Posle spajanja drugi član proba funkcionalnost na `main`-u. Ako nađe problem, ponovo otvara isti
   issue (v. bugfix).

Spojene grane se mogu obrisati radi preglednosti (spec 3.3).

## Obaveštenja na Discord-u

Kad se issue zatvori, ručno ili preko `Closes #<id>`, workflow
`.github/workflows/discord-issue-closed.yml` javlja to na Discord: link na issue, ko ga je
zatvorio, izvršilac i milestone. Ostale promene issue-a (otvaranje, izmena, labele, izvršilac) ne
šalju ništa. URL webhook-a je tajna repozitorijuma `DISCORD_WEBHOOK` i ne upisuje se u kod. Ako
poruka ne stigne, razlog se vidi na kartici **Actions**.

## Lokalni razvoj

- `venv` ne ide na git, ide `requirements.txt`. Lokalna kopija D3.js-a takođe ne ide na git.
- Posle izmene komponente ona mora ponovo da se instalira: `./install.sh`, `./test.sh` ili `./run.sh`
  (v. README).
