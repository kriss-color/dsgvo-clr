# Anleitung: dsgvo.clr in 15 Minuten aufsetzen

Von der omp-Installation bis zum laufenden Broker-Cleaner, der 24/7 arbeitet.
Alles läuft lokal, ohne Cloud, ohne Abo.

---

## 0. Voraussetzungen

| Was | Warum | Check |
|---|---|---|
| Linux (x86_64/arm64) | Daemon + OpenRC/setsid | `uname -m` |
| Python 3.10+ | Agent-Code | `python3 -V` |
| git | Skill installieren | `git --version` |
| omp | Host, der den Skill lädt | `omp --version` |
| Postfach | Versand + Empfang | siehe Schritt 3 |

Mindestens **eine** Postfach-Option:

- **Gmail** mit App-Passwort (kein Login-Passwort!) — `myaccount.google.com/apppasswords`
- **Atomic Mail** (JMAP, `mcp.atomicmail.ai`) — für Agenten-Postfächer
- Beides parallel: Atomic Mail als Primärweg, Gmail als Fallback (`FDB_SMTP_FALLBACK=1`)

---

## 1. omp installieren

omp ist der Host, der Skills beim Start entdeckt (`~/.omp/skills/<name>/SKILL.md`).
Installationsmethode nach deinem System (Paket/Installer deiner Distribution),
danach prüfen:

```bash
omp --version          # muss eine Version liefern
omp --help | head      # CLI erreichbar
```

Wichtig: Skills werden **beim Start** geladen. Nach jedem Installationsschritt
omp neu starten.

---

## 2. Skill einfügen

### Weg A — skills-hub (empfohlen)

```bash
npx @skills-hub-ai/cli install dsgvo-clr
```

Legt `SKILL.md` plus Dateien im omp-Skill-Verzeichnis ab.

### Weg B — Repo klonen

```bash
git clone https://github.com/kriss-color/dsgvo-clr ~/dsgvo-clr
mkdir -p ~/.omp/skills
ln -s ~/dsgvo-clr ~/.omp/skills/dsgvo-clr
```

Danach omp neu starten und prüfen:

```bash
omp skill list | grep -i dsgvo      # Skill muss auftauchen
```

Im Chat triggert er über die Beschreibung („GDPR data-broker removal", Synonym
`dsgvo.clr`) oder explizit mit `/skill:dsgvo-clr`.

---

## 3. Postfach einrichten

### Gmail (Fallback + Normalfall)

1. 2-Faktor-Authentifizierung aktivieren.
2. App-Passwort erzeugen (16 Zeichen, wird in 4er-Gruppen angezeigt).
3. Nur das **App-Passwort** verwenden — nie das Google-Login-Passwort.

### Atomic Mail (optional, primär)

Credentials liegen in `ATOMIC_MAIL_CREDENTIALS_DIR` (Default `~/.atomicmail-dsgvo`).
Der Session-Keeper hält die JMAP-Session per Proof-of-Work am Leben.

---

## 4. Konfiguration

Alles Persönliche kommt in `profiles/<name>.env`, **nicht** ins Repo.

```bash
cd ~/dsgvo-clr
cp .env.example .env
cp profiles/example.env profiles/kriss.env
chmod 600 .env profiles/*.env
```

`profiles/kriss.env`:

```ini
FDB_HOME=$HOME/.dsgvo
FDB_FROM=du@example.com
FDB_DAILY_LIMIT=150

FDB_SMTP_USER=du@example.com
FDB_SMTP_PASS=das-app-passwort
FDB_SMTP_FALLBACK=1

ATOMIC_MAIL_CREDENTIALS_DIR=$HOME/.atomicmail-dsgvo
FDB_CRED_DIRS=$HOME/.atomicmail-dsgvo

DSB_DRY_RUN=0
CLEANUP_DRY_RUN=1
```

Sicherheitsregel: `FDB_SMTP_PASS` und `DSGVO_API_KEY` gehören nur in diese Datei
(`chmod 600`), niemals in Skripte, Logs oder Commits.

---

## 5. Erster Lauf (Trockenübung)

```bash
export FDB_HOME=$HOME/.dsgvo
python3 fuck_data_brokers.py setup           # Name, E-Mail, Stadt, Region, Land
python3 fuck_data_brokers.py auto --limit 5  # erzeugt 5 .eml im Outbox
ls $FDB_HOME/outbox/                         # 5 Briefe müssen liegen
```

Erst wenn die Briefe inhaltlich stimmen, wird gesendet.

---

## 6. 24/7 starten

```bash
./launch-detached.sh
```

Startet detached (PPID 1, überlebt omp/Terminal/Reboot):

| Prozess | Log |
|---|---|
| API `127.0.0.1:8000` | `logs/api.log` |
| Autopilot pro Profil | `logs/autopilot-<name>.log` |
| Session-Keeper (Atomic Mail) | `logs/keeper.log` |

Status:

```bash
curl -s http://127.0.0.1:8000/status -H "x-api-key: $DSGVO_API_KEY"
tail -f logs/autopilot-kriss.log
```

### 6b. Container-Edition (dsgvo-clr, Alpine)

Gleiche Engine, aber als Container statt Bare-Metal — für NAS, Home-Server,
Kubernetes. Der Build-Kontext ist das Repo-Root, es gibt also nur eine Codebasis.

```bash
cp .env.example .env && chmod 600 .env    # DSGVO_API_KEY + Postfach
podman-compose -f compose.yaml up -d --build     # oder: docker compose up -d --build
curl -s localhost:8000/status -H "x-api-key: $DSGVO_API_KEY"
podman logs -f dsgvo-clr
```

| | dsgvo-clr | dsgvo-clr |
|---|---|---|
| Runtime | Host, `launch-detached.sh` | Alpine 3.21, uid 10001, `no-new-privileges` |
| State | `~/.dsgvo` | Volume `/data` |
| Innerer Prozess | API + Autopilot + Keeper | API + täglicher `auto --send --inbox` + Keeper |
| Update | `git pull` | Image neu bauen |

Wichtig: `/data` sichern (dort liegt `state.json` inkl. DSB-Beweisen).
`podman stop` fährt beide Kinder sauber über `TERM` herunter.

---

## 7. E-Mail-Limits: 150 raus, 150 rein pro Tag

Der Autopilot rechnet **pro Profil und Tag** in `state.json`:

| Größe | Default | Wo |
|---|---|---|
| Versandlimit | **150** | `FDB_DAILY_LIMIT` (`autopilot.py:23`) |
| Pacing | 1 Mail / ~130 s, Burst 5 → 120 s Pause | `autopilot.py` |
| Empfang | bis **150** Antworten/Tag werden gelesen & klassifiziert | `poller.py` |
| harte Gmail-Grenze | 500 Empfänger/Tag | Provider |

Verhalten am Limit:

- `Daily limit 150 already reached; not sending.` → Generierung und Versand
  stoppen bis 01:00 CET, keine Fehlversuche im Loop.
- Antworten über 150/Tag bleiben im Postfach und werden am Folgetag
  nachverarbeitet — nichts geht verloren.
- Mehrere Profile = mehrere Limits (150 je Profil), nicht 150 global.

---

## 8. Automatische Löschung

`cleanup_mail.py` läuft wöchentlich und löscht **nur** Broker-Post:

- Kriterium: Betreff enthält `req-` (die Referenz der Anfrage) **und** älter als
  `CLEANUP_KEEP_DAYS` (Default **7** Tage).
- **Ausnahme:** Mails zu `refused`-Fällen bleiben als DSB-Beweis erhalten.
- Private Mails werden nie angetastet.
- Erst mit `CLEANUP_DRY_RUN=1` testen, dann `0` setzen.

---

## 9. Eskalation zur DSB

Nach der **zweiten Weigerung** eines Brokers:

1. Final Notice mit 7-Tage-Frist.
2. Frist abgelaufen → Beschwerde nach Art. 77 DSGVO an `dsb@dsb.gv.at`
   (deutsch, mit Referenz und Verlauf).
3. Obergrenze **7 Beschwerden pro Person** (`MAX_DSB`), und nur bei Brokern, die
   plausibel Daten halten (`wants_details` / `wants_id`).

Testen: `DSB_DRY_RUN=1 python3 dsb_complaint.py`.

---

## 10. Betrieb & Troubleshooting

| Symptom | Ursache | Fix |
|---|---|---|
| Atomic Mail 401 / suspended | `.ai`-Postfächer fliegen unter Last raus | `FDB_SMTP_FALLBACK=1` |
| Gmail 429 | Tageslimit erreicht | Pause bis 01:00 CET, nichts tun |
| PoW-Timeout | Session-Keeper rechnet | läuft weiter; Difficulty 10 auf 2 Kernen ~50–75 %/180 s |
| DSB filt nicht | Frist oder Datenlage fehlt | `notice_due`, `wants_details`/`wants_id` prüfen |
| Skill taucht nicht auf | omp nicht neu gestartet | omp neu starten, `omp skill list` |

---

## 11. Härtung

- `chmod 600 .env profiles/*.env` — keine Secrets in Skripten.
- Repo ist öffentlich: `.gitignore` hält `.env`, `state.json`, `outbox/`, `logs/` draußen.
- Keine CAPTCHA-Umgehung, keine ID-Uploads — der Agent stoppt und meldet.
- Ein Profil = eine Person = ein State-Dir (`FDB_HOME`).
- Evidence (Antworten auf Weigerungen) nie löschen — DSB-Bedarf.

---

## 11b. Aktualisieren

`update.sh` macht alles in einem Schritt: `git pull`, dann Container-Image neu
bauen oder Daemon neu starten.

```bash
./update.sh
```

Logik: erkennt `compose.yaml` + `podman-compose`/`docker` → Rebuild,
sonst `launch-detached.sh` → Neustart. Danach Status prüfen:

```bash
curl -s localhost:8000/status -H "x-api-key: $DSGVO_API_KEY"
```

---

## 12. Deinstallation

```bash
for p in $(pgrep -f 'autopilot.py|uvicorn app:app'); do kill "$p"; done
rm ~/.omp/skills/dsgvo-clr          # bzw. npx @skills-hub-ai/cli uninstall dsgvo-clr
rm -rf ~/dsgvo-clr ~/.dsgvo           # optional: Code + State
```