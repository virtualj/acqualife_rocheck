# Acqualife RO-Check per Home Assistant

Custom integration locale per **Home Assistant 2025/2026+** per monitorare e gestire il depuratore a osmosi inversa **Acqualife Premium Evolution 130** (e modelli compatibili) tramite il suo webserver HTTP locale (ESP).

> **Sicurezza prima di tutto**: l'integrazione è 100% locale (`local_polling`), **non accede mai** alla pagina `/wifi` e **non invia né memorizza mai la password** di sblocco di `/settings`.

---

## Modelli compatibili

- **Acqualife Premium Evolution 130** *(testato)*

*(Altri modelli della linea Acqualife dotati della stessa interfaccia web locale RO-Check dovrebbero essere compatibili, ma non sono ancora stati testati.)*

---

## Funzionalità principali

- **Monitoraggio completo** di stato macchina, qualità acqua (TDS `ppm` / `uS/cm`), capacità e durata residua del filtro, ore motore, avvii, contatori allarmi, segnale WiFi, stato rete, uptime CPU, riavvii, elenco allarmi e registri.
- **Totale litri erogati stimato**: sensore cumulativo persistente (`RestoreSensor`, `L`, `TOTAL_INCREASING`) basato sul tempo in cui lo stato macchina è `ATTIVO` e sulla portata nominale (`FR` da `/settings` se sbloccata, altrimenti dal modello es. `EVOLUTION 130` → `130 L/h`).
- **Gestione intelligente allarme allagamento (Acknowledge)**: poiché `/alarms` sul depuratore è un registro storico senza pulsante di reset, il pulsante **Riconosci allarme** archivia in modo persistente lo stato attuale. L'allarme torna automaticamente `on` se aumenta il contatore `ALLAGAMENTI`, se compare una nuova voce in `/alarms` o se lo stato macchina live segnala allagamento.
- **Gestione passiva di `/settings`**: se il pannello impostazioni sul dispositivo è bloccato, l'integrazione non genera errori e imposta semplicemente le entità di configurazione su `unavailable`; quando sblocchi `/settings` dal browser del depuratore, diventano automaticamente disponibili.
- **Scrittura sicura**: ogni modifica su `/settings` rilegge prima lo stato attuale di tutti i campi, aggiorna solo il parametro cambiato (rispettando inclusione/esclusione delle checkbox) e invia la richiesta con `salva=salva`.
- **Richieste sequenziali** con timeout di 10s e lock asincrono per non sovraccaricare il webserver ESP.
- **Dashboard Lovelace pronta all'uso** in stile dark-glass (`dashboards/acqualife_rocheck.yaml`).

---

## Entità esposte

| Piattaforma | Entità principali | Note |
| --- | --- | --- |
| `sensor` | Stato macchina, Qualità acqua (TDS), Capacità filtro residua (`%`), Giorni filtro residui (`d`), **Totale litri erogati** (`L`), Tempo CPU, Tempo motore (`h`), Partenze >2s / <2s, Conteggi allarmi (allagamenti, qualità, 15m, pressione ingresso), Numero reset filtro, Riavvii, Qualità segnale WiFi (`%` + `ssid`), Stato rete, Ultimo allarme, Ultimo registro | Unità TDS dinamica (`ppm` / `uS/cm`). Liste complete negli attributi di Ultimo allarme e Ultimo registro. |
| `binary_sensor` | Allarme allagamento (`moisture`), Modalità impostazioni attiva (`diagnostic`) | L'allarme allagamento supporta l'acknowledge persistente. `settings_unlocked` espone l'attributo `settings_url`. |
| `number` | Calibrazione TDS (`TARAQS`, `-20..20`), Soglia blocco qualità TDS (`TpermQ`, `0..999`) | `TARAQS` sempre disponibile; `TpermQ` solo se `/settings` è sbloccata. |
| `switch` | Mostra qualità (`VpermQ`), Blocco qualità (`BpermQ`), Mostra capacità filtro (`Vfcap`), Blocco filtro (`Bf`), Mostra durata filtro (`Vfdays`), Blocco 15 minuti (`B15`), Abilita logo (`Ulogo`) | Categoria `config`, attivi solo se `/settings` è sbloccata. |
| `select` | Unità qualità (`tds`), Capacità filtro (`Fcap`), Durata filtro (`Fdays`) | Categoria `config`, attivi solo se `/settings` è sbloccata. |
| `button` | Sincronizza (`GET /sync?SYNC=1`), Riconosci allarme | `Riconosci allarme` archivia lo storico allagamenti fino a un nuovo evento. |

---

## Installazione tramite HACS (consigliata)

1. Apri **HACS** in Home Assistant.
2. Vai su **Integrazioni** → menu **⋮** (in alto a destra) → **Repository personalizzati**.
3. Incolla l'URL del tuo repository GitHub (es. `https://github.com/<tuo-utente>/acqualife_rocheck`).
4. Seleziona categoria **Integrazione** e premi **Aggiungi**.
5. Cerca **Acqualife RO-Check** in HACS e premi **Scarica**.
6. **Riavvia Home Assistant**.

### Installazione manuale (alternativa)

1. Copia la cartella `custom_components/acqualife_rocheck/` dentro `/config/custom_components/acqualife_rocheck/`.
2. Riavvia Home Assistant.

---

## Configurazione

1. Vai in **Impostazioni → Dispositivi e servizi → + Aggiungi integrazione**.
2. Cerca **Acqualife RO-Check**.
3. Inserisci:
   - **Host o indirizzo IP** locale del depuratore (es. `192.168.1.50`).
   - **Intervallo di aggiornamento** in secondi (predefinito `300`, minimo `30`).
4. Il numero **Seriale** letto dalla pagina `/` viene usato come `unique_id` del dispositivo.
5. L'intervallo di polling è modificabile in qualsiasi momento da **Configura** (Options Flow).

> **Consiglio importante (IP fisso)**: per evitare che l'integrazione smetta di funzionare in seguito a un cambio di indirizzo IP, imposta una **prenotazione DHCP** (DHCP reservation) sul tuo router per il depuratore, oppure configura un **IP statico** direttamente nelle impostazioni di rete del dispositivo.

---

## Abilitare la dashboard Lovelace

Il file [`dashboards/acqualife_rocheck.yaml`](dashboards/acqualife_rocheck.yaml) contiene una vista moderna in formato `sections`.

### Prerequisiti frontend (da HACS → Frontend)
- **Mushroom** (`custom:mushroom-template-card`, `custom:mushroom-number-card`)
- **card-mod** (per le barre di progresso reali CSS e lo stile dark-glass)

### Passaggi per importarla
1. Vai in **Impostazioni → Plance → + Aggiungi plancia** (scegli *Nuova plancia da zero*, es. `Acqualife`).
2. Apri la plancia appena creata → icona **matita** (in alto a destra) → menu **⋮** → **Editor di configurazione RAW**.
3. Sostituisci tutto il contenuto con il contenuto del file [`dashboards/acqualife_rocheck.yaml`](dashboards/acqualife_rocheck.yaml).
4. **Verifica gli `entity_id` e l'URL locale**: il file di esempio usa il prefisso `cucina_acqualife_ro_check_...` e `http://192.168.255.77/settings`; sostituiscili con il prefisso assegnato da Home Assistant al tuo dispositivo (in base all'area/nome) e con l'IP del tuo depuratore.
5. Premi **Salva** e ricarica la pagina (`Ctrl+F5`).

> **App Android / iOS**: se vedi *"Errore di configurazione"* sulle card Mushroom, vai nell'app in **Impostazioni → App companion → Risoluzione dei problemi → Reimposta cache frontend**, chiudi e riapri l'app.

---

## Automazione opzionale: refresh rapido con sensore esterno

Se hai un sensore o una pompa esterna collegata al depuratore e vuoi aggiornare istantaneamente lo stato di Acqualife senza attendere il ciclo di polling di 5 minuti:

```yaml
alias: Acqualife - Refresh su attivazione pompa
mode: restart
triggers:
  - trigger: state
    entity_id: sensor.la_tua_pompa_stato
    not_from:
      - unknown
      - unavailable
    not_to:
      - unknown
      - unavailable
actions:
  - delay: "00:00:02"
  - action: homeassistant.update_entity
    target:
      entity_id: sensor.acqualife_ro_check_stato_macchina
```

---

## Test di sviluppo

```bash
pip install pytest beautifulsoup4 aiohttp pyyaml
pytest -v tests/test_parser.py
```
