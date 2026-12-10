# TUI: solo tastiera e modifica come vim — design breve

Data: 04/12/2026 · Stato: approvato dall'utente il 04/12/2026 · Branch: sopra `feat/v2`

## Perché

Oggi alcune cose della TUI si fanno solo col mouse: scorrere dentro una nota
vuole la rotella. E per modificare una nota `e` apre l'editor esterno (vim),
fuori dal quaderno. L'utente vuole fare tutto da tastiera e modificare dentro
`workbook`, con i tasti di vim.

## Cosa fa

**Navigare**

- `Invio` su una nota dell'albero → **lettura**: il cursore va nella nota
  mostrata formattata. Si scorre con `j`/`k` o le frecce, `spazio`/`b` di una
  pagina, `g`/`G` all'inizio e alla fine. `Esc` torna all'albero, dov'era.
- Una riga di stato in basso dice la modalità: `ALBERO`, `LETTURA`, `NORMALE`,
  `INSERIMENTO`.

**Modificare**

- Dalla lettura `i` apre la nota come testo grezzo (intestazione compresa,
  come con `e`) in **inserimento**.
- `Esc` → **normale**: `h j k l`, `w b`, `0 $`, `gg G`; `i a o` per tornare a
  scrivere; `x`, `dd`, `u`.
- `:` apre la riga dei comandi: `:w` salva, `:q` torna alla lettura, `:wq`
  salva ed esce, `:q!` esce scartando. Con modifiche non salvate `:q` non esce
  e lo dice.
- Mentre si modifica, i tasti della TUI (`q`, `t`, `/`, `n`…) non fanno nulla.
- **Protezione**: se la nota cambia sul disco durante la modifica (per esempio
  `/learn` aggiunge un giro da un'altra sessione), `:w` si ferma e avvisa;
  `:w!` sovrascrive.
- `e` resta: apre l'editor esterno.

## Approcci considerati

- **Editor interno con i tasti di vim sopra il `TextArea` di Textual**: niente
  dipendenze nuove. **Scelto.**
- vim vero dentro la TUI con un terminale incorporato: dipendenza nuova e
  fragile. Scartato.
- Solo lo scroll da tastiera: non risponde alla seconda richiesta. Scartato.

## Vincoli

- Nessuna dipendenza nuova (niente evidenziazione della sintassi, che vuole
  `textual[syntax]`).
- Il salvataggio scrive il file così com'è, come un editor: è la scrittura
  dell'utente, non dell'AI. Dopo il salvataggio la nota si rilegge e gli
  avvisi (intestazione rotta) si vedono come oggi.
- Mentre si modifica, il controllo periodico dei file non ricarica il testo
  della nota aperta.
- API di Textual verificate con Context7 prima dell'uso.

## Lasciato a chi costruisce

Come si mostra la riga dei comandi, i testi dei messaggi, i tasti di vim in
più che costano poco (entro quelli elencati non si toglie niente).
