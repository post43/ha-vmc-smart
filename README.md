# VMC Smart 3.2.0

Integrazione sperimentale per Home Assistant. Regola due ventole tramite entità già presenti in Home Assistant. Nessuna credenziale aggiuntiva. Nessun recuperatore modellato.

[Apri in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=post43&repository=ha-vmc-smart&category=integration)

## Installazione

1. In HACS apri il menu ⋮ e scegli Repository personalizzati. Aggiungi https://github.com/post43/ha-vmc-smart come Integrazione. Cerca VMC Smart, scarica e riavvia Home Assistant.
2. In Impostazioni → Dispositivi e servizi → Aggiungi integrazione seleziona VMC Smart. Disabilita prima ogni altro automatismo che comanda le stesse ventole.
3. Inserisci il volume in m³, la portata nominale per singola ventola in m³/h e il valore ACH desiderato. I valori iniziali sono esempi. Per ciascun ramo scegli fan, number con livelli 1–10 (ammesso anche minimo 0), select con opzioni ON/OFF, temperatura in °C e umidità relativa in %. Estrazione misura l’interno, immissione l’esterno.
4. Apri il dispositivo creato. Al primo avvio il programma Monitor legge i dati senza inviare comandi e la ventola virtuale risulta non disponibile. Per la dashboard aggiungi le entità desiderate dalla pagina dispositivo. La procedura guidata è disponibile in italiano e inglese. I nomi delle entità sono in italiano.

## Prima prova

Verifica sul posto che il livello si possa impostare prima dell'accensione, che ON mantenga il valore e OFF arresti ciascun motore. Controlla le sonde a ventole ferme. Imposta il livello manuale e la correzione prima di selezionare Manuale. Controlla entrambe le unità, poi prova Spenta. Monitor interrompe la gestione lasciando invariato lo stato fisico. Il programma selezionato viene ripristinato al riavvio. La ventola virtuale passa ad Automatica o Spenta. Le impostazioni persistono sul sistema locale.

## Regolazione

- Automatica usa il minimo fuori fascia e il livello diurno entro i limiti in fascia. Orari uguali coprono la giornata. Il massimo si attiva dopo 3 minuti con UR interna oltre obiettivo +3 punti, vantaggio interno superiore a 1 g/m³ e scarto entro 6 °C. Rientro dopo 5 minuti. Senza letture valide resta il programma orario dopo il ritardo.
- Calendario considera estate da maggio a settembre. Se abiliti Free cooling e la stagione è Estate, vale anche la richiesta per temperatura interna sopra soglia ed esterna almeno 2 °C inferiore ma almeno 18 °C, senza aumento di umidità assoluta.
- Base applica il minimo. Manuale usa il valore dedicato. La correzione si somma alla sola immissione entro 1–10 e può superare il limite automatico. Boost impone 10 su entrambi i rami per 15 minuti nei programmi attivi. Monitor e Spenta annullano il boost.
- ACH è indipendente da orari, correzione e clima. Ogni ramo usa il primo livello che raggiunge volume × ACH. Taratura a zero significa portata nominale × livello / 10. Sostituisci i punti con portate misurate crescenti in m³/h in Monitor. Obiettivo irraggiungibile o curva decrescente sospendono la regolazione ACH senza fermare le ventole.
- Ricambi stimati da portata immessa / volume. Dispersione sensibile stimata in W = 0,34 × portata immessa × differenza positiva fra temperatura interna ed esterna. Energia termica e ore giornaliere integrate a campione, con possibili lacune in caso di riavvio o dati assenti. Nessuna misura di consumo elettrico.

## Limiti

Controllo ogni 20 secondi. Il sensore Stato riporta errori o conferme software. Modalità native diverse da ON/OFF sospendono i comandi inclusa la richiesta di spegnimento. Dopo tre tentativi senza conferma verifica localmente e torna in Monitor prima di riprovare. Un guasto può lasciare attiva una sola unità. Nessun interblocco fisico o controllo di pressione. Usa i comandi locali per arresti urgenti. Le stime non attestano portata, bilanciamento o conformità dell'impianto. Non usare come unico controllo di sicurezza.

Test della logica con `python test_engine.py`. Verificare sempre la compatibilità dei dispositivi sul posto.

### Stato motore dalla versione 3.0.1

OFF sul selettore indica arresto anche se la ventola logica rimane accesa e conserva il livello. La stima di marcia richiede ON sul selettore e fan acceso. Negli altri casi lo stato è indeterminato. Le ore e l'energia precedenti restano nello storico. I totali giornalieri ripartono a mezzanotte.

### Scheda 1.1
La [scheda VMC Smart](https://github.com/post43/vmc-smart-card) legge fan_level dalle due portate (0 da ferma, 1–10 in marcia, sconosciuto se indeterminato) e boost_end_epoch dallo switch Boost (secondi Unix). I livelli provengono dai regolatori, senza misura dei giri.

## 3.1.0 · Estrattore indipendente

Aggiungi una nuova voce VMC Smart da Dispositivi e servizi. Scegli Solo estrazione e assegna un nome univoco. Seleziona ventola, regolatore numerico con livelli 1–10, selettore ON/OFF, temperatura in °C e umidità relativa in %. Il doppio flusso esistente conserva le proprie impostazioni. Non riutilizzare gli attuatori di altre zone.

La nuova zona parte in Monitor. Verifica fisicamente che OFF arresti la ventola e ON mantenga il livello scelto. Manuale usa il valore impostato. Base usa il livello base. Orario applica il livello in fascia tra inizio incluso e fine esclusa, e Base fuori fascia. Orari uguali coprono la giornata. Boost richiede il livello 10 per 15 minuti nei programmi attivi. Spenta richiede OFF. Monitor non modifica lo stato fisico. La ventola virtuale accesa richiama Manuale. Nessuna stima di ACH, portata o dispersione per la sola estrazione. Controlla l'effetto sulle pressioni e il percorso di reintegro aria prima di usare le zone insieme.

## 3.2.0 · Regolazione della sola estrazione

Le zone esistenti conservano il programma. In Monitor configurare volume complessivo e portata nominale totale nel dispositivo. I valori iniziali pari a zero disabilitano le stime. Se l'estrattore serve più locali la stima aggregata non misura la ripartizione tra le bocchette e non quantifica l'aria esterna. Il ramo singolo usa esclusivamente la sonda locale.

- ACH richiede entrambi i dati e seleziona il primo livello sufficiente. A parametri mancanti o fuori scala sospende i nuovi comandi mantenendo lo stato fisico. Taratura a zero significa stima lineare.
- Orario e programmi climatici usano la fascia nei giorni attivi. Fuori fascia o nei giorni esclusi vale Base. Per fasce notturne conta il giorno di inizio. Le richieste climatiche valgono anche fuori fascia.
- Automatica usa la maggiore richiesta fra temperatura e umidità relativa. Temperatura e Umidità regolano un solo parametro. Ogni grado o tre punti percentuali di eccesso richiedono due livelli aggiuntivi, entro il massimo automatico. Aumento dopo due minuti stabili, riduzione dopo cinque. Se manca un dato resta l'altro criterio valido o il livello orario dopo il ritardo. Nessun confronto con l'aria di reintegro. Verificare che aumentare l'estrazione sia opportuno.
- Intermittente ripete fase accesa al livello in fascia e fase OFF, indipendentemente da giorni e orari. Parte dalla fase accesa e conserva il riferimento al riavvio. Boost ha precedenza nei programmi attivi. Non usare le pause se è richiesta ventilazione continua.
