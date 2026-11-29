# Desk Dashboard

Ein altes Android-Smartphone wird zum kontextabhängigen Touch-Panel neben der
Tastatur. Je nachdem, was gerade am Computer im Vordergrund ist, zeigt das
Handy grosse Knöpfe mit den passenden Aktionen an. Beispiel: Ist GitHub offen,
erscheinen die zuletzt aktualisierten Repos. Ein Tipp auf einen Knopf öffnet die
Seite direkt im Browser auf dem Computer.

```
┌──────────────────────────┐  aktives Fenster   ┌──────────────┐  WebSocket   ┌───────────────┐
│ Browser-Extension        │ ──── + URL ──────▶ │  Agent (PC)  │ ◀──────────▶ │ Android-App   │
│ (meldet aktive Tab-URL)  │                    │  config.yaml │   Screens /  │ (Kotlin,      │
└──────────────────────────┘                    │  Provider    │   Tastendruck│  Compose)     │
                                                └──────────────┘              └───────────────┘
```

| Teil | Ordner | Aufgabe |
|---|---|---|
| **Android-App** | `app/` | Zeigt die Kacheln, schickt Tastendrücke. Vollbild, Display bleibt an, verbindet sich automatisch neu. |
| **Agent** | `agent/` | Erkennt das aktive Fenster, wertet `config.yaml` aus, holt Daten (z. B. GitHub) und führt Aktionen aus. |
| **Browser-Extension** | `browser-extension/` | Meldet dem Agent die URL des aktiven Tabs (Chrome, Edge, Brave, Firefox). |

Die gesamte Logik liegt im Agent. Für neue Screens oder Knöpfe änderst du nur
die YAML-Datei. Die App musst du dafür nie neu installieren, und nach dem
Speichern aktualisiert sich das Handy sofort.

## Einrichtung

Benötigt werden [uv](https://docs.astral.sh/uv/) und [just](https://github.com/casey/just).
uv installiert bei Bedarf auch das passende Python. Mit `just` siehst du alle Recipes.

```bash
just setup            # Tools prüfen, Agent installieren (uv), .env mit Token anlegen, Config kopieren
```

`just setup` legt Folgendes an:

- `agent/.venv`: die Abhängigkeiten des Agents, festgehalten in `agent/uv.lock`
- `.env`: mit einem zufälligen `DESKDASH_TOKEN`. Dort trägst du auch `GITHUB_TOKEN=…` ein. `just` lädt die Datei automatisch.
- `~/.config/deskdash/config.yaml`: eine Kopie der Beispiel-Config (eine bestehende wird nicht überschrieben)

Im Alltag:

```bash
just agent            # Agent starten, die Config wird beim Speichern neu geladen
just install          # APK bauen, aufs per USB verbundene Handy installieren und starten
just apk-download     # ohne Android SDK: die von CI gebaute APK holen (benötigt gh)
just usb              # Agent-Port über USB tunneln → in der App 127.0.0.1 eintragen
just phone-setup      # Handy bleibt am Ladekabel dauerhaft wach
just fake-url https://github.com/mnboos/android-dashboard   # Screen ohne Browser testen
just status           # was erkennt der Agent gerade?
just check-config     # Config prüfen, ohne den Agent zu starten
just extension        # Browser-Extension als .zip/.xpi packen
just test             # alle Tests
just agent-install-tool   # optional: `deskdash` als globales Kommando (uv tool)
```

Beim Start zeigt der Agent die Adresse an, die du im Handy eintragen musst
(z. B. `192.168.1.20:8765`). Mit `just status` siehst du, welchen Kontext der
Agent gerade erkennt.

### 1. Aktives Fenster erkennen

| System | Benötigt |
|---|---|
| Windows | nichts zusätzlich |
| macOS | Bedienungshilfen-Berechtigung für das Terminal (für Fenstertitel) |
| Linux X11 | `xdotool` |
| Linux Wayland | Hyprland (`hyprctl`) oder Sway (`swaymsg`). Bei GNOME/KDE funktioniert nur die Browser-Extension. |

### 2. Browser-Extension

- **Chrome/Edge/Brave:** `chrome://extensions` öffnen, *Entwicklermodus* einschalten, *Entpackte Erweiterung laden* wählen und den Ordner `browser-extension/` angeben.
- **Firefox:** `about:debugging#/runtime/this-firefox` öffnen, *Temporäres Add-on laden* wählen und `browser-extension/manifest.json` angeben. Danach unter `about:addons` → Desk Dashboard → *Berechtigungen* den Zugriff auf `localhost` erlauben.
- Wenn der Agent nicht auf Port 8765 läuft, stellst du den Port in den Optionen der Extension um.

### 3. App auf dem Handy

Jeder Push baut die APK automatisch. Du findest sie unter **Actions → Build → Artefakt
`desk-dashboard-apk`**. Lade sie aufs Handy und installiere sie (Installation aus
unbekannten Quellen muss erlaubt sein). Die App läuft ab Android 5.0.

Du kannst auch selbst bauen (JDK 17 und Android SDK nötig, oder Android Studio):
`just build` erzeugt `app/build/outputs/apk/release/app-release.apk`, und
`just install` installiert die APK zusätzlich per `adb`.

Wenn ADB mehrere Android-Geräte anzeigt, fragt `just` einmal nach
dem Standardgerät. Die Auswahl gilt für alle ADB-Befehle dieses Checkouts.
Mit `just device-default` kannst du sie ändern. Der Befehl fragt auch dann nach,
wenn ADB nur ein Gerät anzeigt. Ist das gespeicherte Gerät
getrennt, verbinde es wieder oder wähle ein anderes Standardgerät.

Beim ersten Start fragt die App nach der IP des Computers, dem Port und dem Token.

**Bedienung**

| Geste | Wirkung |
|---|---|
| Kachel antippen | führt die Aktion auf dem Computer aus |
| *Refresh* antippen | Daten neu laden |
| ⚙ antippen | Verbindungseinstellungen |
| Nach links oder rechts wischen | bei mehreren Kachelseiten die Seite wechseln |
| Menü *Screens* oben | einen Screen anpinnen oder mit *Auto* wieder dem Kontext folgen |

Tipp für den Dauerbetrieb: Ladekabel dran, in den Entwickleroptionen *Aktiv
lassen* einschalten und die App per *Bildschirm fixieren* (App-Pinning) im
Vordergrund halten.

## Konfiguration

Die Datei `agent/config.example.yaml` ist ausführlich kommentiert. Das Prinzip:

```yaml
screens:                         # von oben nach unten, der erste Treffer gewinnt
  - id: github-repo
    title: "{owner}/{repo}"
    when:                        # Regex (Gross-/Kleinschreibung egal) auf app, title, url
      url: 'github\.com/(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)'   # Gruppen → {owner}, {repo}
    columns: 1
    tiles:
      - source: github.search
        params: { query: "repo:{owner}/{repo} is:pr is:open", limit: 100 }
        limit: null
        tile:
          label: "PR #{number} {title}"
          sublabel: "{user} · {updated_ago}"
          color: "#1f6feb"
          action: { open: "{html_url}" }
        empty: { label: No open pull requests }
      - source: github.search
        params: { query: "repo:{owner}/{repo} is:issue is:open", limit: 100 }
        limit: null
        tile:
          label: "Issue #{number} {title}"
          sublabel: "{user} · {updated_ago}"
          action: { open: "{html_url}" }
        empty: { label: No open issues }

  - id: github
    when: { url: 'github\.com' }
    tiles:
      - source: github.repos     # eine Kachel pro Eintrag
        limit: 6
        tile:
          label: "{name}"
          badge: "{committed_ago}"
          sublabel: "{visibility}"
          action: { open: "{html_url}" }

  - id: code
    when:                        # Liste = eine der Bedingungen reicht
      - app: '^code$'
      - app: 'idea|pycharm'
    tiles: [ ... ]

  - id: home                     # ohne `when` → Fallback, gehört ans Ende
    tiles: [ ... ]
```

**Kachel-Felder:** `icon` (Emoji), `label`, `sublabel`, `color` (`#RRGGBB`),
`badge`, `span` (Spalten), `when` (Kachel nur unter dieser Bedingung zeigen),
`action`.

**Aktionen:**

| Aktion | Wirkung |
|---|---|
| `open: <url>` | URL im Standardbrowser des Computers öffnen |
| `run: <befehl>` | Shell-Befehl ausführen |
| `http: { url, method, json }` | Webhook aufrufen (z. B. Home Assistant) |
| `screen: <id>` | Screen am Handy anpinnen |
| `[ ... ]` | mehrere Aktionen nacheinander |

**Datenquellen (`source`):**

| Quelle | Inhalt | Felder |
|---|---|---|
| `github.repos` | eigene Repos, neuester Commit auf dem Standardbranch zuerst (`sort: committed\|pushed\|updated\|full_name`) | `name full_name owner description html_url language stars open_issues visibility pushed_ago updated_ago`, bei `sort: committed` zusätzlich `committed_ago` |
| `github.starred` | Repos mit Stern | dieselben Felder ausser `committed_ago` |
| `github.search` | Issue-/PR-Suche, z. B. `query: "is:pr is:open review-requested:@me"` | `title number repo repo_name html_url user comments kind updated_ago` |
| `github.notifications` | ungelesene Benachrichtigungen | `title type reason repo repo_name html_url updated_ago` |
| `command` | beliebiger Befehl, der eine JSON-Liste ausgibt: `params: { run: "..." }` | die Keys des JSON |

Neben den Feldern sind in Vorlagen immer `{app}`, `{title}` und `{url}` sowie
die Regex-Gruppen aus `when` verfügbar. Mit `empty:` legst du eine Kachel fest,
die erscheint, wenn eine Quelle keine Einträge liefert.

**Eigene Quellen in Python** schreibst du als Plugin und trägst sie unter
`plugins:` ein. Ein Beispiel findest du in `agent/examples/plugin_example.py`:

```python
from deskdash.providers import provider

@provider("jira.my_issues")
async def my_issues(params, settings, session):   # settings = providers.jira aus der Config
    async with session.get(...) as r:
        return [{"key": i["key"], "summary": ...} for i in (await r.json())["issues"]]
```

## Sicherheit

Kacheln können mit `run:` Befehle auf deinem Computer ausführen. Setze deshalb
`server.token`. Das Handy kann nur Kacheln auslösen, die in deiner Config
stehen, aber nie beliebige Befehle schicken. Den `/context`-Endpunkt nimmt der
Agent nur von `localhost` an.

## Entwicklung

```bash
just agent-test       # Agent-Tests (pytest via uv)
just app-test         # App-Tests
just ci               # alles wie in CI, inkl. Release-APK
```

Das Protokoll zwischen Agent und App ist bewusst einfach gehalten:

```jsonc
// Agent → App
{"type":"screen","id":"github","title":"GitHub","subtitle":"","columns":3,"rev":4,"pinned":false,
 "tiles":[{"id":"0.1","icon":"📦","label":"android-dashboard","sublabel":"2h ago","span":1,"enabled":true}],
 "screens":[{"id":"github","title":"GitHub","icon":"🐙"}]}
// App → Agent
{"type":"press","tile":"0.1","rev":4}
{"type":"pin","screen":"github"}        // null = automatisch
{"type":"refresh"}
```
