# `workbook`: ricerca e ordine — design breve

Data: 04/12/2026 · Stato: da approvare · Branch: sopra `feat/v2` (non ancora unito)

## Perché

Il quaderno serve a **consultare**: hai studiato un'area (la ricerca multipla) e
torni su una parte (i filtri) per approfondirla. Dopo due giorni d'uso
(14 note, 3 progetti) trovarla è già scomodo:

- «filtri» e «filtro» danno risultati diversi: la ricerca confronta le parole
  alla lettera;
- il nome dell'argomento non conta: «ricerca multipla» non pesa la cartella
  `ricerca-multipla`;
- i risultati mescolano cose lontane (l'analogia della casa in
  `screening-aziende`, il `defaultScope` di Sequelize) e l'anteprima è la riga
  con la parola, non di cosa parla la nota;
- i tag li inventa ogni nota (`ricerca-con-sinonimi` ha `[ux, ricerca]`, le
  vicine `ricerca-multipla`), quindi non aiutano a capire la suddivisione;
- nella TUI tutte le note si somigliano: tipo e grado di comprensione non si
  vedono.

## Obiettivi

- Trovare una nozione con le parole che vengono in mente, senza indovinare la
  forma esatta.
- Capire di cosa parla una nota dalla lista dei risultati e dall'albero.
- Tag pochi e coerenti per progetto, riusati da `/learn`.
- Nella TUI, a colpo d'occhio: tipo della nota, cosa è da ripassare, i tag.

## Non obiettivi

- Una pagina che mette insieme tutto quello che sai su un argomento (deciso
  dall'utente: prima la pratica, poi si vede).
- Un indice di ricerca (SQLite FTS) o la ricerca semantica.
- Ripasso a intervalli.
- Riscrivere i tag delle note già scritte: si cambiano a mano con
  `workbook set` se servono.

## Anti-obiettivi

- Una ricerca così tollerante da riportare mezzo quaderno.
- Colori che in tema chiaro non si leggono.
- Un'interfaccia più complicata di oggi: resta semplice.

## Approcci considerati

- **A. Solo la ricerca** (forme delle parole, argomento, ordine, anteprima):
  costa poco, ma l'ordine degli argomenti resta com'è.
- **B. A più un ordine visibile** (tag coerenti, colori, filtro per tag):
  circa il doppio, tocca anche «capire la suddivisione».
- **C. Indice di ricerca vero** (SQLite FTS5): niente italiano, un indice da
  tenere allineato; eccessivo per poche decine di note. Scartato.

**Scelto dall'utente: B**, consegnato in due passi, ognuno provato sul
quaderno vero prima del successivo.

## Passo 1 — la ricerca

- **Forme della parola.** Una parola cercata di almeno 5 lettere vale per la
  sua radice: si toglie la vocale finale («filtri», «filtro» → «filtr») e
  trova ogni parola che inizia così («filtro», «filtri», «filtrare»,
  «filtrabile»). Sotto le 5 lettere resta il confronto di oggi, così «api» o
  «mr» non trovano tutto. *(scelta dell'AI)*
- **Trattini e spazi si equivalgono**: «ricerca multipla» trova
  `ricerca-multipla` e viceversa.
- **L'argomento conta** come i tag (2 punti); titolo, alias, ID e ticket
  restano a 3, il corpo a 1. Tutte le parole devono comparire, come oggi.
- **A parità di punteggio** vince la nota che nomina la parola più volte, poi
  la più recente. *(scelta dell'AI)*
- **L'anteprima** è la prima frase della prima sezione tra «In breve»,
  «Obiettivo» e «Cosa fa»; altrimenti la prima riga di testo. Nel JSON di
  `search` è il campo nuovo `summary`; `snippet` (la riga con la parola)
  resta. La TUI mostra `summary` nei risultati.

## Passo 2 — l'ordine visibile

- **`workbook tags --project <p> [--json]`**: i tag usati nel progetto, con
  quante note ciascuno, dal più usato.
- **`/learn`** prima di scrivere una nota legge `workbook tags` e
  `workbook topics` del progetto e riusa tag e argomenti esistenti; ne crea
  uno nuovo solo se nessuno va bene, e lo dice in una riga.
- **Colori nella TUI**, presi dalle variabili del tema di Textual, così
  valgono in tema chiaro e scuro: *(scelta dell'AI)*
  - tipo: concetto colore normale, pezzo «◆» nel colore primario del tema
    (non l'accento: nei temi di base di Textual ha lo stesso colore di
    `warning`, usato dai task `learning`), task nel colore del suo stato;
  - comprensione: una nota `base` più tenue di una `solid`;
  - stato del task: `learning` in evidenza, `ready` normale, `done` tenue con
    «✓»;
  - i tag come etichette colorate nell'intestazione della nota; il colore di
    un tag è sempre lo stesso.
- **Filtro per tag**: il tasto `t` apre l'elenco dei tag (con il conteggio);
  scelto un tag, l'albero mostra solo le sue note e in alto compare «filtro:
  `<tag>`». `t` di nuovo o Esc lo toglie. La guida e `?` lo descrivono.

## Vincoli

- Come v1 e v2: niente dipendenze nuove, testo per l'utente in italiano, JSON
  con un solo documento, test sugli invarianti.
- Le API di Textual (stili, variabili del tema) si verificano con Context7
  prima di usarle.
- La CLI resta compatibile: i campi JSON esistenti non cambiano.

## Lasciato a chi costruisce

Le vocali e le terminazioni esatte tolte per la radice (entro la regola delle
5 lettere), come si conta «nomina più volte», quali variabili del tema per
ogni colore, la forma dell'elenco dei tag nella TUI.
