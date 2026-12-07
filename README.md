# peBs Kontoauszüge

Alle Buchungen aus **Finanzguru-Exporten** dauerhaft in Home Assistant – mit automatisch erkannten Verträgen,
vielen Auswertungen, Gegenprüfungen, Diagrammen und Vorschlägen.

## Was die Integration macht

- **Automatischer Import:** Ein Ordner in Synology Drive (WebDAV) wird regelmäßig geprüft. Liegt dort ein neuer
  Export (`…-Export-Alle_Buchungen.xlsx`), werden die Buchungen übernommen – ohne Doppelte, über beliebig viele
  Exporte hinweg. Ältere Buchungen bleiben gespeichert, auch wenn ein späterer Export kürzer ist.
- **Verträge automatisch anlegen:** Wiederkehrende Buchungen werden erkannt – über SEPA-Mandat, Empfänger
  (bei PayPal der Händler), regelmäßigen Abstand (wöchentlich bis jährlich) und ähnliche Beträge. Jeder Vertrag
  hat Zyklus, Betrag, Jahressumme, nächste Buchung, Status (läuft, ausgeblieben, beendet) und Preisänderungen.
  Schwankende Beträge (z. B. Telefonrechnung) zählen als „variabel“. Verträge, die Finanzguru kennt, die eigene
  Erkennung aber nicht findet (z. B. jährlich, erst einmal gebucht), werden ergänzt.
- **Auswertungen:** Kontostand je Konto und gesamt, Einnahmen/Ausgaben/Sparen je Monat und Jahr, Sparquote,
  Fixkosten und frei verfügbares Geld, Kategorien mit Verlauf und Vergleich zum Schnitt, Händler, Wochentage,
  Ausgaben je Tag, Betragsstufen, Bargeld und Gebühren, Monatsauszüge mit laufendem Kontostand, Prognose des
  Girokontos für 90 Tage.
- **Gegenprüfungen und Vorschläge:** Lücken im Export (Kontostand passt nicht), doppelte Abbuchungen,
  Rücklastschriften, ausgebliebene Gehälter oder Beiträge, Preiserhöhungen, neue Abos, doppelte Verträge gleicher
  Art, kleine Abos, Bankgebühren und Dispo, knapper Kontostand, Notgroschen, Ausreißer und große Ausgaben,
  Erstattungen mit dem passenden Kauf, Abgleich mit den Verträgen von Finanzguru.
- **Buchungsliste:** Suche, Filter und Sortierung; **Einträge pro Seite** (10 bis 500) unten unter der Liste
  wählbar und mit „Als Standard speichern“ dauerhaft für alle Geräte festlegbar; Blättern auch zur ersten und
  letzten Seite.
- **Steuer:** Handwerkerleistungen, haushaltsnahe Dienstleistungen, Kinderbetreuung, Spenden (bis 300 € genügt der
  Kontoauszug), Krankheitskosten, Versicherungen und Bankentgelte je Jahr – mit Quelle und Stand.

## Wo der Export hingehört

1. Finanzguru-App → Startseite → Benutzer-Symbol oben rechts → **„Buchungen exportieren“** (Finanzguru PLUS).
2. Die Excel-Datei unverändert in einen Ordner in **Synology Drive** legen – am einfachsten in einen Ordner mit
   „finanzguru“ im Namen; den findet die Integration selbst. Ein fester Ordner lässt sich in den Optionen eintragen.
3. Fertig: Home Assistant prüft den Ordner (Standard alle 30 Minuten) und übernimmt neue Buchungen. Danach rechnen
   „peBs Strom & Wasser“ und „peBs Versicherungen & Verträge“ neu (abschaltbar).

## Einrichtung

Voraussetzung ist die WebDAV-Integration mit Zugang zu Synology Drive. Dann *Einstellungen → Geräte & Dienste →
Integration hinzufügen → peBs Kontoauszüge*. Die Karte `custom:pebs-kontoauszuege-karte` wird automatisch geladen:

```yaml
type: custom:pebs-kontoauszuege-karte
titel: Kontoauszüge
```

## Entitäten

Sensoren für Kontostand (gesamt und je Konto), Einnahmen und Ausgaben im Monat, Fixkosten, frei verfügbares Geld,
Sparquote, laufende Verträge, nächste Abbuchung, offene Hinweise und den letzten Import; Kalender „Zahlungen“ mit
den erwarteten Buchungen; Knöpfe „Jetzt prüfen“ und „Alle Exporte neu einlesen“.

## Dienste

| Dienst | Zweck |
| --- | --- |
| `pebs_kontoauszuege.aktualisieren` | Ordner prüfen, neue Exporte übernehmen |
| `pebs_kontoauszuege.importieren` | Exporte (neu) einlesen |
| `pebs_kontoauszuege.daten` | Auswertung (für die Karte) |
| `pebs_kontoauszuege.buchungen` | Buchungen suchen und filtern – auch für andere Integrationen |
| `pebs_kontoauszuege.auszug` | Monatsauszug eines Kontos |
| `pebs_kontoauszuege.vertrag` | Vertrag umbenennen, einordnen, ignorieren, als gekündigt markieren |
| `pebs_kontoauszuege.buchung` | Kategorie oder Notiz einer Buchung |
| `pebs_kontoauszuege.regel` | Kategorie-Regel für einen Text |
| `pebs_kontoauszuege.antwort` | Hinweis erledigen, ignorieren, später |
| `pebs_kontoauszuege.einstellungen` | Ansicht der Karte dauerhaft speichern, z. B. `pro_seite` (Einträge pro Seite, 5–500) |

Nach jedem Import feuert das Ereignis `pebs_kontoauszuege_import` (Dateien, Zahl der neuen Buchungen, Stand).

## Datenschutz

Die Buchungen bleiben lokal in Home Assistant (`.storage`, nur für Home Assistant lesbar). IBANs werden nicht
übernommen – nur eine Prüfsumme, um eigene Konten und Gegenparteien wiederzuerkennen. Die Integration liest nur
(WebDAV PROPFIND/GET) und speichert keine Zugangsdaten. Diagnose-Daten enthalten keine Buchungstexte oder Beträge.

## Haftungsausschluss

Keine Steuer-, Rechts- oder Finanzberatung. Die Erkennung arbeitet mit Mustern und kann sich irren – Belege und
Bescheide sind maßgeblich.
