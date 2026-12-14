# Krypto-Spielgeld-Bot

Ein Bot, der jede Stunde mit **1.000 € Spielgeld** Bitcoin und Ethereum handelt. Es wird **nie echtes Geld** bewegt.
Er läuft kostenlos über GitHub Actions, auch wenn Handy und PC aus sind.

- **Anzeige-App:** https://botlife67.github.io/krypto-bot/ (in Safari öffnen → Teilen → Zum Home-Bildschirm)
- **Strategie:** Trendfolge. Steigt der 20-Stunden-Durchschnitt über den 50-Stunden-Durchschnitt, kauft der Bot, fällt er darunter, verkauft er. 0,26 % Gebühr pro Trade.
- **Vergleich:** Die App zeigt immer, was „einfach nur halten“ gebracht hätte. Nur wenn der Bot das über Monate schlägt, taugt die Strategie etwas.

## Bedienung
- **Sofort laufen lassen:** Actions → Spielgeld-Bot → Run workflow
- **Pausieren:** Actions → Spielgeld-Bot → ··· → Disable workflow
- **Neu starten mit 1.000 €:** Datei `docs/data.json` löschen
- **Einstellungen:** oben in `bot.py` (Startkapital, Coins, Durchschnitte)
- **Push-Nachrichten:** App „ntfy“, Thema ist als Secret `NTFY_TOPIC` hinterlegt (nicht öffentlich)

## Wenn etwas nicht klappt
Roter Haken bei Actions mit `permission`/`403`: Settings → Actions → General → **Read and write permissions** → Save.
