<img width="80" alt="VMC Smart" src="https://raw.githubusercontent.com/post43/ha-vmc-smart/main/custom_components/vmc_smart/brand/icon.png">

# VMC Smart 4.2.0

Integrazione sperimentale per Home Assistant. Regola due ventole tramite entità già presenti in Home Assistant. Nessuna credenziale aggiuntiva. Nessun recuperatore modellato.

[Apri in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=post43&repository=ha-vmc-smart&category=integration)

## Diagnostica della sede

Clima Smart 0.8.0 raccoglie gli eventi in RAM. In Clima Smart Card 1.6.0 apri **Diagnostica** in alto con un account amministratore e attiva **Diagnostica sede**. Il comando è generale e parte spento a ogni riavvio. Chiudendo il pannello interrompi la visualizzazione in diretta. Portando l’interruttore su OFF, dopo conferma, interrompi la raccolta e cancelli gli eventi di tutte le zone. Anche il riavvio e la rimozione dell’ultima zona svuotano lo storico.

Il registro conserva gli ultimi 200 eventi complessivi, con i più recenti in alto. Mostra le richieste di comando locali e, con VMC Smart 3.15.0, quelle della VMC. Separa i tentativi dai cambi di stato osservati. Riporta le variazioni di modalità, obiettivo, temperatura, attività e stato della regolazione. Usa le entità disponibili per potenza, energia, compressore e dati TCL del dispositivo. Nessun sondaggio cloud aggiuntivo. Uno stato riportato dal cloud non dimostra l’avvio fisico del compressore.

Le segnalazioni evidenziano passaggi da spento ad acceso nello stesso gruppo entro 5 secondi, oppure tre avvii a intervalli simili da 5 minuti a 2 ore con tolleranza di 60 secondi. Sono indizi e non modificano la regolazione. L’orario è quello del browser.

## Priorità dello split con Clima Smart

Clima Smart è facoltativo. Con **Controllo split** attivo VMC Smart conserva la priorità anche fuori fascia. Spegnendo esplicitamente l’interruttore si autorizza Clima Smart a subentrare sullo stesso split, se abilitato. Se era già spento, invia switch.turn_off all’interruttore. Un errore non equivale a una cessione. Riattiva l’interruttore per riprendere la gestione VMC.

Le richieste temporanee di Clima Smart possono rinviare un avvio per potenza o conflitto sul dual. Non spengono uno split in funzione e non modificano la ventilazione.

## Gestione Auto con Clima Smart 0.5.0

Con la gestione condivisa attiva e la nuova opzione Auto abilitata, la VMC può passare dalla modalità auto dello split al caldo o freddo stagionale quando serve. Richiede i permessi di avvio e setpoint, una fascia valida e una richiesta di coordinamento recente. I limiti di potenza e i conflitti di gruppo possono rinviare la transizione. In assenza di Clima Smart, Auto resta protetta.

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

## 3.3.0 · Gestione delle zone

Dopo il riavvio aprire Impostazioni → Dispositivi e servizi → VMC Smart → Configura per la singola zona. Tutti i collegamenti sono facoltativi. Verificare le associazioni e i livelli prima di passare ad Automatica. I valori iniziali sono esempi configurabili, senza valore di prescrizione tecnica.

### Programma e priorità

- I giorni attivi seguono la fascia comune. Con Orari distinti ogni giorno ha un proprio inizio e fine. Alla prima attivazione viene copiata la fascia comune. Orari uguali coprono la giornata. Il turno oltre mezzanotte continua il giorno seguente. Un giorno disattivato usa Base salvo eventuale turno precedente e richieste automatiche. Valido in Automatica per entrambe le zone e per Orario e i programmi climatici della sola estrazione.
- In Automatica un sensore binario attivo porta almeno al livello diurno, entro il massimo. Il mantenimento configurabile parte dall'ultimo segnale. Alla fine si torna alla logica oraria, senza spegnimento forzato.
- Quando almeno uno split dichiara riscaldamento, raffrescamento, preriscaldamento o deumidificazione, Risparmio clima limita l'aumento climatico al livello programmato o di presenza. Non invia comandi agli split. L'opzione è inizialmente disattivata. Se manca hvac_action nessun risparmio viene applicato per quello split.
- La CO₂ in ppm alla soglia configurata richiede il massimo automatico con precedenza sul risparmio. Rientro sotto soglia meno 100 ppm. Il Boost resta prioritario. Nessuna modifica a Manuale, ACH, Monitor o Spenta. In assenza di dati si torna alle richieste valide. La presenza di CO₂ elevata non dimostra l'efficacia dell'estrazione con aria di reintegro interna.
- Il massimo automatico limita anche le richieste di presenza e CO₂. L'eventuale correzione di immissione si applica al livello finale. Non affidare funzioni di sicurezza ai sensori software o alle notifiche.

### Avvisi e manutenzione

Scegli un servizio notify.mobile_app del telefono registrato nell'app Companion, oppure none. La notifica contiene il nome della zona e il tipo di avviso. Le notifiche persistenti locali sono attive di default. Ritardo di 120 secondi per dati mancanti, stati incoerenti e comandi senza conferma, cinque minuti per CO₂ alta. Un solo avviso per evento persistente. I comandi e gli stati Tuya non misurano il flusso reale.

Imposta separatamente le ore tra pulizie e tra controlli del filtro secondo il manuale del dispositivo. Zero disattiva il promemoria. Ogni zona conta un'ora se almeno un motore risulta acceso per un'ora. Il conteggio parte dall'aggiornamento. Usa i pulsanti dopo l'intervento per azzerare il relativo contatore.

### Energia

Seleziona solo misuratori di potenza distinti in W o kW. La somma viene integrata per ottenere kWh elettrici. Non includere lo stesso carico due volte. Un misuratore mancante interrompe il campionamento del totale. La perdita sensibile stimata in riscaldamento è separata dai consumi elettrici. Per un estrattore singolo serve anche la sonda di temperatura dell'aria di reintegro in °C, insieme a una portata configurata.

I nuovi totali coprono giorno, mese e anno civili locali dal primo campione valido dopo l'aggiornamento. Niente ricostruzione retroattiva. L'intervallo normale è di 20 secondi. Le lacune oltre due minuti vengono omesse. Un periodo con lacune è parziale. Se si cambiano i misuratori, i valori già accumulati restano nel periodo. Le stime non sostituiscono misure strumentali.

## Controllo opzionale dello split • 3.4.0

Solo per zone a doppio flusso. In Configura scegli un singolo split comandabile in °C. La lista dei climatizzatori monitorati non concede permessi. Tutti gli interruttori di controllo partono spenti. Scegli obiettivi inverno/estate (21/26 °C iniziali), stagione, giorni e orari. Abilita i permessi desiderati, poi Controllo split.

- Avvio richiede anche Setpoint. In Automatica o ACH, con conferma software VMC, in fascia e con scarto di almeno 0,5 °C dalla sonda interna, avvia heat in inverno o cool in estate. Regola il setpoint dopo la conferma della modalità.
- Setpoint può modificare anche uno split già acceso nella modalità stagionale. Le altre modalità restano invariate.
- Per impostazione predefinita, arresto fuori fascia solo se avviato dalla VMC e ancora sotto il suo controllo. Passare in Monitor o disabilitare il controllo lascia lo split nello stato corrente.
- Presenza può estendere la fascia. Risparmio estivo aumenta l’obiettivo di 1 °C con free cooling abilitato, aria esterna di almeno 18 °C e almeno 2 °C più fresca, con umidità assoluta non superiore a quella interna.
- Un cambio esterno di modalità o obiettivo rilevato da Home Assistant, fuori dalle conferme attese, sospende la gestione per 60 minuti configurabili e revoca l’arresto automatico per quel ciclo. Un telecomando senza ritorno di stato non è rilevabile.
- Controllare Stato split. Dopo un errore o mancata conferma verificare l’apparecchio prima di riabilitare. I comandi dipendono dalla disponibilità di Home Assistant e dei dispositivi.

## Modificare le entità di una zona • 3.5.0

In Impostazioni → Dispositivi e servizi → VMC Smart apri il menu ⋮ della voce della zona e scegli Riconfigura. Sostituisci solo le entità interessate. Per ogni flusso sono disponibili ventola, velocità, modalità, temperatura e umidità. Le zone di sola estrazione mostrano solo il primo gruppo. Configura mantiene le opzioni per gli ingressi facoltativi e il climatizzatore.

Prima di scollegare gli attuatori verifica lo stato dei vecchi dispositivi, che non vengono spenti. Una modifica effettiva conserva gli identificativi della zona, gli orari e le tarature, torna in Monitor e annulla Boost e controllo automatico dello split. Controlla che le letture e le tarature corrispondano al nuovo hardware prima di riselezionare il programma e riabilitare lo split.

## Sonde combinate • 3.6.0

Nelle zone a doppio flusso il sensore Temperatura interno diventa la stima combinata dalla data di aggiornamento. Temperatura aspirazione conserva il dato del condotto. La sonda dello split usa current_temperature in °C dello split selezionato nelle opzioni, anche senza permesso di comando. Se una sonda manca viene usata l’altra. In assenza di entrambe la temperatura è sconosciuta. Umidità assoluta e rugiada usano sempre la coppia originale di ogni condotto.

Il peso dell’aspirazione è 10% a ventola ferma o incerta, 30% in avvio e 60% dopo 3 minuti consecutivi di funzionamento segnalato. Il tempo si azzera al riavvio. I pesi e la stabilizzazione si regolano in Clima. Sono ipotesi iniziali, il flusso è dedotto dagli stati software. La temperatura di immissione resta quella del condotto. Fino alla stabilizzazione dell’immissione restano sospesi l’aumento di ventilazione per ragioni climatiche e il risparmio estivo dello split.

Con aspirazione ferma o in avvio e scarto oltre soglia si usa solo lo split. A flusso stabile la VMC usa i pesi configurati durante la verifica. Dopo 10 minuti continuativi oltre soglia (entrambi regolabili) segnala lo scarto e usa la sola aspirazione stabile. Se lo scarto residuo supera il doppio della soglia, la regolazione termica viene sospesa subito a flusso stabile. Il ricambio programmato e gli arresti autorizzati restano disponibili.

La VMC apprende lo scarto tipico split meno aspirazione per modalità dopo almeno sei letture a distanza di cinque minuti, entro soglia e a flusso stabile. La mediana delle ultime 24 letture, limitata a ±1,5 °C e a metà soglia, serve solo per verificare lo scarto. Le temperature misurate restano invariate. Se manca la lettura dello split configurato e il condotto non è stabile, la regolazione attende il flusso stabile.

## Icona della plancia

Con VMC Smart Card 1.6.1 caricata, scegli `vmcsmart:fan` come icona della plancia in Impostazioni → Plance. Come alternativa sempre disponibile usa `mdi:fan`.

## Orari dello split • 3.7.0

Nelle zone a doppio flusso in Automatica o ACH, Profilo split sceglie quando regolare la temperatura. I permessi di controllo, la pausa manuale e le protezioni restano attivi. La programmazione delle ventole resta indipendente.

- Sincronizzata (predefinita) segue la settimana VMC. Per impostazione predefinita a fine fascia può spegnere lo split solo con permesso di arresto e se avviato dalla VMC.
- Continua 24h mantiene gli obiettivi ordinari tutti i giorni. La presenza non è richiesta.
- Ridotta fuori fascia usa 17 °C in inverno e 29 °C in estate, modificabili. Il valore invernale non può superare quello ordinario e il valore estivo non può scendere sotto quello ordinario. La gestione rimane attiva anche nei giorni esclusi dal programma.

Anticipo split (0–180 minuti, inizialmente 0) estende gli obiettivi ordinari prima dell’apertura nei profili Sincronizzata e Ridotta. Se abilitata, la presenza estende la fascia ordinaria. Fascia split indica il periodo previsto, Obiettivo split il valore richiesto quando la regolazione è applicabile. Stato split mostra eventuali sospensioni. Il raggiungimento della temperatura entro l’apertura dipende dall’impianto.

## Termostato virtuale split • 3.11.0

Nel dispositivo VMC a doppio flusso attiva **Termostato virtuale split** per consentire anche lo spegnimento a temperatura raggiunta con margine. Di default è spento. **Isteresi split** regola il margine per lato da 0,3 a 3 °C. Con obiettivo 21 °C e margine 0,5 °C in inverno avvia a 20,5 °C o meno e spegne a 21,5 °C o più. In estate le soglie sono invertite. Fra le soglie mantiene lo stato e continua a regolare il setpoint se autorizzato.

Si usa la temperatura interna elaborata da VMC Smart. In fascia attiva il termostato può spegnere anche uno split già acceso nella modalità stagionale dopo la pausa manuale. Abilita Controllo split, Avvio split, Arresto split e Setpoint split per il ciclo completo. Restano validi gli orari, i blocchi di Clima Smart sugli avvii, la verifica delle sonde e i 5 minuti fra comandi di accensione e spegnimento. Fuori fascia restano le regole del profilo. Disattivando il termostato torna la logica precedente senza forzare la riaccensione.

## Forza spegnimento fuori fascia

Con VMC Smart 3.12.0 e VMC Smart Card 1.9.0 apri **Clima → Termostato virtuale → Forza spegnimento fuori fascia**. L’opzione è spenta di default. Con profilo Sincronizzata, controllo automatico, termostato virtuale e arresto attivi, la VMC può spegnere lo split anche se avviato da altri. Se è già fuori fascia, può spegnerlo subito. Restano valide la pausa manuale, la protezione di 5 minuti tra comandi, le modalità protette e la verifica della stagione. La presenza autorizzata e l’anticipo estendono la fascia. Continua 24h e Ridotta mantengono le rispettive regole. Disattivare la forzatura non riaccende lo split.

## Ripresa della regolazione

Con VMC Smart 3.13.0 e VMC Smart Card 1.10.0, durante la pausa manuale apri **Clima → Autorizzazione VMC → Riprendi automazione**. Il pulsante termina la pausa e rivaluta subito la fascia e la temperatura. Lo split può accendersi o spegnersi secondo le regole attive. I permessi, le protezioni e l’intervallo tra comandi restano validi.

Lo stato split mostra negli attributi la scadenza e la variazione rilevata (modalità o temperatura impostata). La variazione non identifica chi ha inviato il comando. Un valore di temperatura temporaneamente assente e la sua prima lettura valida a modalità invariata non avviano una pausa.

## Auto caldo/freddo · VMC Smart 3.14.0 e Card 1.11.0

In **Clima → Termostato virtuale** abilita Auto caldo/freddo per il singolo split. La funzione è disattivata all’installazione. Richiede controllo automatico, termostato virtuale, avvio, arresto e setpoint per un ciclo completo. Se disattivi Auto, torna la scelta stagionale. La funzione usa le modalità heat e cool dello split.

Gli obiettivi Inverno ed Estate definiscono la zona di comfort. Con 21–26 °C e isteresi di 0,5 °C il riscaldamento parte a 20,5 °C o meno e si ferma a 21 °C. Il raffrescamento parte a 26,5 °C o più e si ferma a 26 °C. I comandi rispettano la pausa manuale e l’intervallo di cinque minuti. Per invertire il ciclo occorrono almeno dieci minuti dallo spegnimento rilevato. Con Ridotta si usano i limiti ridotti fuori orario. Sincronizzata conserva le regole di arresto fuori fascia.

La stagione attiva comunica il ciclo richiesto a Clima Smart. Per i dual configura entrambe le unità nello stesso gruppo di Clima Smart e abilita la zona. Se lo split è registrato in Clima Smart, Auto attende un consenso aggiornato per la direzione richiesta e verifica le altre unità del gruppo prima di partire. Senza una zona associata non può riconoscere un dual. Con Free cooling e Risparmio estivo abilitati, in fascia ordinaria e con aria esterna favorevole, la VMC concede un ulteriore grado di margine prima di avviare il compressore in raffrescamento.

## Ricambio rapido · 3.16.0

Nella VMC a doppio flusso lo switch **Ricambio rapido** porta entrambe le ventole al livello 10 fino al 99% stimato, per un massimo di 60 minuti. La card 1.12.0 mostra il tempo per un volume e i tempi al 95% e 99%. A riposo indica i tempi di un nuovo ciclo alla portata attuale. Durante il ciclo indica il residuo. La percentuale finale rimane visibile fino al ciclo successivo o al riavvio.

Il programma rimane selezionato e torna a regolare le ventole alla fine o all'annullamento. Un cambio di programma o un Boost interrompe il ciclo. Monitor lascia le ventole nello stato corrente. Per avviare serve un programma attivo senza Boost. Il ciclo si interrompe anche al riavvio, con dati mancanti, con intervalli oltre 60 secondi o errori dei comandi. Verificare le ventole in caso di anomalie.

La stima integra nel tempo il minore dei due flussi stimati diviso per il volume. Usa le curve configurate o la proporzione lineare nominale. La frazione rinnovata è 1 − exp(−ricambi accumulati). Il calcolo presuppone aria esterna pulita, miscelazione ideale e assenza di nuove emissioni. Il livello riportato non misura la portata. Nessuna certificazione di sicurezza o sanificazione.

## Profili · 4.0.0

Il gestore è facoltativo e inizialmente disattivato. Si applica alla VMC doppio flusso. In VMC Smart Card 2.0.0 un amministratore può scegliere **Profili**, preparare le regole e premere **Usa regole**. Per avviare serve un programma di base diverso da Monitor e Spenta. L'estrattore singolo conserva il funzionamento precedente.

- I sette modelli iniziali non contengono orari né sensori. Verifica i valori prima di attivarli. Sono esempi operativi e non requisiti sanitari.
- **Attiva** prevale sugli orari fino alla scadenza, a **Usa regole** o alla disattivazione. Durata zero lascia la selezione diretta attiva senza scadenza. **Disattiva** ripristina la configurazione di base. Anche salvare l'elenco, selezionare un programma tradizionale o modificare direttamente un parametro gestito (livelli, ACH, umidità, temperature e programma dello split) disattiva le regole.
- Fino a 32 profili, 14 fasce locali per profilo, una condizione facoltativa sullo stato di un'entità. Fasce in alternativa fra loro, condizione in aggiunta alle fasce. Le fasce notturne appartengono al giorno di inizio. Ore uguali coprono la giornata. Senza fasce si può usare solo la condizione. Senza entrambe serve un'attivazione esplicita o una sequenza. Verifica ogni 20 secondi circa. Vince la priorità numerica maggiore, a parità il primo in elenco. Una regola scaduta deve tornare falsa prima di ripetersi.
- A fine durata o fine condizione, il successore è una selezione diretta. Lascia libero il successore per rivalutare le regole. Le catene circolari vengono rifiutate. I dati sconosciuti non contano come fine visita. Annullare un ricambio non avvia il successore.
- Il profilo Ricambio usa il ciclo al 99% stimato, indipendentemente dal campo durata. Intermittente alterna marcia e pausa, con precedenza a Boost e all'allarme CO₂ configurato. Automatica usa il livello del profilo come livello in fascia. ACH usa il primo livello sufficiente su ciascun ramo. Restano valide le tarature e la correzione di immissione dei programmi esistenti.
- Lo split richiede il controllo già abilitato e i relativi permessi. **Eredita** conserva la logica ordinaria del programma scelto. **Comfort** e **Ridotta** usano direttamente le temperature indicate nel profilo. **Pausa** sospende i comandi e non ordina lo spegnimento né trasferisce il controllo a Clima Smart. Le protezioni manuali rimangono valide.
- I dati restano nel salvataggio locale della zona. Il riavvio conserva il profilo e la sua eventuale scadenza, interrompendo un ricambio in corso. La riconfigurazione degli abbinamenti con nuova revisione torna a Monitor. Gli attributi profiles e profile_entry dello switch Ricambio rapido alimentano la card. Le regole sono visibili agli utenti con accesso all'entità. Evita informazioni personali nei nomi.
- L'azione vmc_smart.profiles controlla la revisione per evitare di sovrascrivere modifiche simultanee. Richiede entry_id e revision (attributi profile_entry e profiles.rev), action uguale ad auto, select, disable o save, profile per select e items completo per save.

## Obiettivo e stima ACH · 4.0.1

Per il doppio flusso la capacità configurata è il minimo delle due portate di livello 10 diviso per il volume servito. Il massimo impostabile è arrotondato per difetto al decimo, entro 50 ACH. Anche per la sola estrazione si usa la capacità configurata del relativo ramo. Il limite viene ricalcolato dopo modifiche al volume o alle portate. Se la curva scende da un livello al successivo, correggere la taratura in Monitor prima di impostare ACH.

Ogni ramo seleziona il primo livello che raggiunge la portata richiesta. L'obiettivo è quindi una soglia minima. Il sensore Ricambi stimati ora usa la portata minore dei due rami, come Ricambio rapido. Si tratta di una stima del flusso bilanciato. I valori storici precedenti erano basati sulla sola immissione. La gestione termica continua a considerare la portata di immissione.

Un valore di taratura nullo usa la quota lineare della portata nominale. Per calibrare, verificare il volume netto servito e rilevare per ciascun livello stabile la somma delle portate delle bocchette della zona in m³/h, separatamente per immissione ed estrazione. Inserire i valori nella rispettiva curva. Non sommare i due rami. Le perdite di carico e altre diramazioni possono ridurre il flusso disponibile rispetto al nominale. I vecchi obiettivi fuori scala devono essere corretti esplicitamente, anche nei profili.

## Profili di taratura · 4.1.0

Nella card 2.3.0 apri **Taratura → Profili di taratura**. Questi profili descrivono l'impianto a doppio flusso e sono indipendenti dai profili che regolano le attività della zona. Le copie sono salvate in Home Assistant per singola VMC, con un limite complessivo di 24. I nomi sono visibili agli utenti con accesso allo switch Ricambio rapido. Il servizio vmc_smart.calibration richiede i permessi di amministratore.

- **Configurazione iniziale** conserva portata, volume e 20 punti al primo caricamento. La versione precedente non salvava la geometria in Home Assistant. Puoi importarla creando una copia con i dati già presenti nel browser.
- **FA150 · nominale** propone 689 m³/h per ramo secondo la [tabella Brogachy](https://www.brogachy.com/product/36.html), il volume della prima configurazione e 20 punti a zero, quindi una stima lineare. La geometria dimostrativa include due tratti da 4,5 m, diametro interno ipotizzato 118,6 mm, due curve per ramo e filtro in immissione. Controlla questi dati sul tuo impianto. La portata nominale non determina la portata effettiva nelle tubazioni.
- **Salva copia in HA** crea una taratura senza comandare le ventole. Le curve devono essere non decrescenti, considerando anche la stima lineare dei punti a zero. La geometria, i coefficienti K e la presenza del filtro servono alla simulazione. Pressioni temporanee e letture del misuratore non vengono salvate automaticamente.
- **Applica profilo** aggiorna insieme volume, portata e punti per entrambi i rami. Il programma corrente ricalcola i livelli. Non applicare durante Boost o Ricambio rapido. I profili operativi abilitati devono avere obiettivi ACH compatibili. Il software conserva i valori precedenti in una copia automatica se non sono già disponibili e se c'è spazio.
- Una modifica diretta alle entità di taratura rende i valori correnti personalizzati. Nessun profilo salvato viene sovrascritto. Le due tarature iniziali e quella attiva non sono eliminabili.

## Taratura unificata · 4.2.0

Usa VMC Smart Card 2.4.0. I profili possono includere il modello di simulazione e l'origine di ciascuna portata. Quelli salvati con versioni precedenti rimangono utilizzabili. La scheda calcola la bozza. Solo l'applicazione esplicita di un profilo salvato modifica la regolazione. L'integrazione valida i dati e controlla che entrambe le curve siano non decrescenti. Le portate simulate, se applicate, influenzano la selezione dei livelli e il tempo di ricambio tanto quanto i punti manuali. Sono ipotesi e non attestano prestazioni reali.

Il modello di prova usa una curva parabolica di pressione statica con velocità relativa s = livello/10. Per ogni ramo individua per bisezione la portata Q alla quale P0 × [s² − (Q/Qlibera)²] uguaglia la somma delle perdite lungo i tratti rettilinei, dei raccordi e del filtro. Il modello considera tubi lisci, raccordi riferiti alla velocità della rispettiva sezione e una perdita filtro proporzionale al quadrato della portata. Non include interazioni tra i rami, perdite dell'involucro o curve reali di regolazione del motore. I coefficienti dell'esempio non sono dati di prova del produttore. Verificare sempre i valori con misure sull'impianto prima di usarli per decisioni sanitarie.


## Opzioni split per profilo · 4.3.0

Con VMC Smart 4.3.0 e VMC Smart Card 2.6.0 apri Clima e scegli **Opzioni split per profilo** come amministratore. Usa il predefinito VMC oppure togli la spunta per salvare impostazioni indipendenti per un profilo. La scelta del profilo in questa finestra serve solo per modificarlo.

Ventola, alette verticali e orizzontali, preset e opzioni come Health dipendono dalle entità disponibili in Home Assistant per quel dispositivo. **Non modificare** lascia il valore attuale, anche se proviene dal profilo precedente. Evita preset che cambiano la temperatura se vuoi preservare il setpoint.

Il salvataggio non invia comandi diretti. Durante la regolazione in caldo o freddo, il gestore attivo invia al massimo una modifica per ciclo dopo la stabilizzazione del setpoint. Le impostazioni già inviate non vengono forzate a ogni lettura. VMC Smart mantiene la priorità quando controlla lo split. Nessun aggiornamento del firmware è richiesto.
