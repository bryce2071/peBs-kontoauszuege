# Hinweise für Claude

## Versionsnummern und Releases

- Jede Änderung an `custom_components/` bekommt eine neue Versionsnummer `x.y.z`: Fehlerbehebung → z, neue Funktion → y, große Umstellung → x.
- Die Nummer steht an diesen Stellen und muss überall gleich sein (der Test `tests/test_paket.py` prüft das):
  - `custom_components/pebs_kontoauszuege/manifest.json` („version“)
  - `custom_components/pebs_kontoauszuege/const.py` (`VERSION`)
  - `custom_components/pebs_kontoauszuege/frontend/pebs-kontoauszuege-karte.js` (`VERSION`)
- Nach dem Push auf `main` legt die Action „Release“ (`.github/workflows/release.yml`) Tag und GitHub-Release mit dieser Nummer an (ohne „v“, z. B. `1.0.0`). Die Commit-Texte seit dem letzten Release werden zu den Release-Notes – deshalb als Betreff „x.y.z: Was ist neu“ und darunter kurz auf Deutsch, was sich ändert.
- Ohne neue Nummer gibt es kein Release, und der Marketplace in Home Assistant bietet kein Update an. Tags und Releases nicht von Hand anlegen oder verschieben.
- In Home Assistant installieren: warten, bis GitHub das Release zeigt (`git ls-remote --tags origin`), dann im Marketplace `update_information` und `download` für dieses Repo, danach Home Assistant neu starten.

## Datenschutz

- Das Repo ist öffentlich: keine echten Kontonummern, IBANs, Beträge, Namen, Händler aus echten Exporten oder Buchungstexte in Code, Tests oder Commits. Tests nutzen den erfundenen Haushalt in `tests/beispiel.py` (Musterstadt, Musterdorf).
- Die Integration liest nur (WebDAV PROPFIND/GET) und speichert keine Zugangsdaten. IBANs werden nie gespeichert, nur `finanzguru.kennung()` (Prüfsumme).
- Diagnose ohne Buchungstexte, Beträge, Kontonamen und Ordnerpfade.

## Aufbau

- Reine Logik ohne Home Assistant (testbar mit `python -m pytest tests`): `finanzguru.py` (Excel lesen – gleiche Datei wie in Strom & Wasser und Versicherungen, dort beim nächsten Release mitziehen), `buchungen.py` (zusammenführen ohne Doppelte, Suche, Monatsauszug, Kontostand-Kette), `kategorien.py` (Kategorie, Händler, Umbuchung, Steuer-Art), `bestellungen.py` (Abgleich mit peBs Bestellliste: Amazon & Co. → Bestellung → Kategorie aus der Warengruppe), `vertraege.py` (wiederkehrende Buchungen → Verträge), `auswertung.py` (Monate, Jahre, Kategorien, Konten, Prognose, Steuer, Erstattungen), `pruefungen.py` (Hinweise mit fester ID), `gesamt.py` (alles zusammen), `wissen.py` (Steuerwerte und Richtwerte mit Quelle und Stand), `hilfen.py`.
- Home-Assistant-Teil: `koordinator.py` (Ordner prüfen, Import, Speicher, Auswertung, Eingaben), `quellen.py` (WebDAV), `config_flow.py`, `sensor.py`, `button.py`, `calendar.py`, `diagnostics.py`, Karte in `frontend/`.
- Die Karte bekommt das Ergebnis von `gesamt.berechnen` über den Dienst `daten`; Buchungen holt sie seitenweise über `buchungen`. Neue Felder in der Karte mit `?.`/`ok()` absichern.
- Hinweise (`pruefungen.py`) mit `filter` (Felder wie im Dienst `buchungen`, z. B. `kategorie`, `konto`, `von`, `bis`,
  `auswertung`, `ids`, `vertraege`, `gebuehren`, `suche`) zeigen in der Karte „Buchungen“ (`_a_hinweisbuchungen`,
  Zeitraum „eigen“ aus `von`/`bis`, Marke „Hinweis: …“); Vertragshinweise nutzen `vertrag`. Ab 1.18 haben alle
  Hinweisarten, die auf Buchungen beruhen, einen; ohne bleiben nur prognose, notgroschen, giro_viel und die
  Export-Hinweise (Test `test_weitere_hinweise_mit_buchungen`). Eine neue Hinweisart mit Buchungen bekommt einen
  `filter`, der genau sie findet – bei Beträgen mit Test „Summe der Treffer = Betrag des Hinweises“.
- Eingang des peBs Assistenten: `ablage()` liest dessen Optionen (`import_ordner`, `ordner_beobachten`; `hilfen.assistent_eingang`) und zeigt den Ordner als Ablage – der Assistent legt erkannte Exporte in den Ordner aus `ablage.ordner` und ruft `importieren` auf. Ändern sich diese Optionen im Assistenten, hier mitziehen. Der Dienst `daten` liefert `status` und `ablage` live (nicht aus dem Ergebnis der letzten Auswertung).
- Finanzguru-Ordner ab 1.13.0 (`koordinator._ordner`): eingetragen; sonst aus peBs Ordnerstruktur (`ablageorte.py`,
  gleiche Datei in Versicherungen, Krankenkassenleistungen und Strom & Wasser – dort mitziehen; Thema
  `const.ORDNER_THEMEN`, gemeinsame Bereiche zuerst), aber nur dort, wo `quellen.finanzguru_in` einen Unterordner mit
  „finanzguru“ oder einen Export findet; sonst der gesuchte (`finanzguru_suchen`); gibt es nirgends einen, wird der
  Konten-Ordner die Ablage (`daten["ordner"]["quelle"] = "ordnerstruktur"`, in `ablage()` als `quelle`).
- Buchungstext (ab 1.31.0): `buchungen.kurz` gibt `mandatsreferenz`, `glaeubiger_id`, `eref` nur, wenn vorhanden
  (`sepa_angaben`: IBANs verdeckt, Platzhalter wie „NOTPROVIDED“ weg; `mandat` bleibt bool für andere Integrationen).
  Karte (ab 1.42.0): `_empfaengerZeile` (fett; bei PayPal `empfaenger` · für `paypal_fuer`, bei Eingang „Absender“) und
  darunter `_zweckZeile` (farbig, fehlt er: rot) – immer, auf- und zugeklappt; `zweckTeile` trennt technische Nummern ab
  (grau dahinter, nichts geht verloren), auch in den Details unter Hinweisen. `_sepaTeile` im Detail,
  in `_buchungText` (Kopieren) und als letzte drei CSV-Spalten. Test: `tests/test_buchungstext.py`.
- Claude hakt ab (ab 1.33.0, peBs Assistent ab 1.68.0): Dienst `eintrag_erledigt` (`koordinator.async_eintrag_erledigt`;
  ziel `hinweis:<id>`, auftrag, grund, antwort, rueckgaengig, ziele → ok, text, ziele) hakt den Hinweis und die offenen
  gleicher Art mit genau demselben Titel ab (`pruefungen.gleiche_offene`) – Antwort mit `von: "claude"` und `auftrag` in
  `daten["antworten"]`; zurückgenommen wird nur, solange `von`/`auftrag` passen. Antworten wirken ohne Auswertung
  (`_antworten_uebernehmen` → `pruefungen.antworten_neu_anwenden` unter `_sperre`, dazu `kennzahlen.hinweise_offen`,
  danach `SIGNAL_NEU` und `VERBUND_EREIGNIS` wie nach einer Auswertung; ohne Ergebnis `async_berechnen`) – auch der Dienst
  `antwort` und `verbund_status` (vorher wartete „Erledigt“ eine ganze Auswertung). Abhaken und Zurücknehmen durch Claude
  melden jeden geänderten Hinweis wie eigene Antworten an die Zentrale (`_verbund_melden`). Karte:
  `_hinweisWg` gibt offenen Hinweisen `erledigen` (domain, ziel, was) an den Baustein, Marke „erledigt · von Claude“
  (`_hinweisHtml`), Hilfe in „Wichtig zu wissen“ und im Tab „Prüfungen“. Baustein „Weitergeben“: Knopf „Antworten“ unter
  der letzten Antwort (`fragenFormular(karte, k, auf)`, das Feld steht in `fragenHtml` unter der Antwort, Dienst `frage`
  mit `antwort_auf`), `erledigen` an `frage`, `erledigtHtml`/`erledigtZurueck` – gleich in peBs Assistent 1.68.0 und seit
  20.12.2026 in allen peBs-Karten mit diesem Baustein (nur hier mit `erledigen`); Versicherungen (ab 1.26.0) und
  Hausanalyse (ab 1.18.0) haben eigene Rückfragen mit eigenem „Antworten“. Ändern sich Dienst, Felder oder Antwort, im Assistenten (`kern._eintrag_erledigen`)
  mitziehen. Test: `test_gleiche_offene_hinweise_und_antworten_ohne_auswertung`.
- Auszug für alle Konten (ab 1.37.0): `buchungen.auszug_alle` (Dienst `auszug` ohne `konto`, Antwort `konto` „“) – Zeilen je
  Konto aus `auszug`, nach Tag gemischt, `stand` = Stand des jeweiligen Kontos; Summen ohne Umbuchungen. Karte:
  `_auszugKonto` „“ = alle (null = noch nichts gewählt), Monate aus `_auszugMonate`, Konto als Marke
  (`_buchungZeile(b, mitStand, mitKonto)`). Test: `test_auszug_alle_konten`.
- Andere Integrationen nutzen `pebs_kontoauszuege.buchungen` (Suche, Zeitraum, Richtung, Betrag, `empfaenger`, `beleg`, `bestellung`, `ids`, `vertraege`, `gebuehren`, `auswertung`) mit `return_response`.
- Eigener Zeitraum (ab 1.30.0): In der Karte ist „Eigener Zeitraum …“ (`zeitraum: "eigen"`) immer wählbar; darunter
  `_eigenHtml` mit Von/Bis (vorbelegt aus `_zeitraumGrenzen` des bisherigen Zeitraums), Betrag ± Abweichung
  (`betragLesen`, deutsches Format → `min`/`max` mit halbem Cent Spiel, `_eigenFilter`) und Empfänger. Betrag und
  Empfänger gelten nur bei „eigen“ und bleiben bis „Filter zurücksetzen“ gemerkt. `empfaenger` im Dienst: Wörter wie
  `suchwoerter`, nur in `buchungen.empfaenger_text` (Gegenpartei, `_name_eigen`, `_name`, `_empfaenger`,
  `_paypal_fuer` – nicht der Zweck). Vorschläge: Teil `empfaenger_namen` von `daten` (`buchungen.empfaenger_namen`,
  häufigste zuerst, höchstens `EMPFAENGER_NAMEN_MAX`). Tests: `tests/test_suche.py`.
- Suche und Summen (ab 1.19.1, `buchungen.suchen`): `suchwoerter` – kurze Wörter (bis `KURZ_WORT` Zeichen, ohne
  Ziffern) nur am Wortanfang (davor kein Buchstabe; Ziffern trennen, weil Kartenzahlungen Wörter an Nummern kleben),
  `*wort` überall, lange Wörter und Zahlen wie früher überall bzw. ohne Leerzeichen. `summe_aus`/`summe_ein`/`saldo`/
  `kategorien` zählen jede Zahlung einmal: ohne Umbuchungen (Anzahl und Summe je Richtung in `umbuchungen`, die Karte
  zeigt sie unter den Kacheln) und ohne das aufgeteilte Original, wenn Teile davon (`original_id`) unter den Treffern
  sind. Tests: `tests/test_suche.py`.
- PayPal-Paare (ab 1.20, `paare.py`): Zahlung im PayPal-Konto ↔ Abbuchung bei Kreditkarte/Girokonto derselben Zahlung.
  `gesamt.vorbereiten` ruft `paare.erkennen` vor Bestellungen und Google (Belege: „PayPal“ im Text der Abbuchung,
  nicht Zettle; bei Kreditkarten derselbe Händler, Google-Wörter zählen nicht) und `paare.google_paare` danach
  (`_google.zuordnung == "paar"` mit derselben `beleg`-Kennung; trägt die Abbuchung selbst einen Beleg „PayPal“, geht
  er an die Zahlung im PayPal-Konto; ab 1.20.1 ohne Beleg auf beiden Seiten Google ↔ Google bei der Kreditkarte mit
  `GOOGLE_FENSTER`, läuft auch ohne Belege). Gleicher Betrag, `FENSTER` Tage von der Zahlung bis zur Abbuchung, eins zu eins;
  vorhandene Umbuchungen (Finanzguru) zuerst – eine Zahlung bekommt nur eine Abbuchung. Die Abbuchung wird `_umbuchung`
  (ohne `_google_vertrag`), beide bekommen `_paar` (rolle, id, konto, datum, name, grund, herkunft
  `finanzguru`/`erkannt`/`eigen`, tage, beide_zaehlen); eigene Angabe `anpassungen.buchungen[uid].umbuchung`
  (`_umbuchung_eigen`) geht vor. Karte: `_paarZeile`/`_paarHtml`, Tab „Prüfungen“ `pruefungen.paypal_paare`
  (`paare.uebersicht`). Tests: `tests/test_paare.py` (erfundene Daten). `google.py` bleibt unverändert (gleiche Datei
  wie in peBs Google Play).
- Empfänger bei PayPal (ab 1.27.0, `paare.empfaenger_setzen` am Ende der Paare in `gesamt.vorbereiten`): Abbuchungen bei
  Bank oder Karte mit „PayPal“ im Text oder als Abbuchung eines Paars bekommen `_empfaenger` „PayPal (<PayPal-Konto>)“
  und `_paypal_fuer` (Händler des Paars, sonst „Ihr Einkauf bei …“, sonst die Gegenpartei) – in `buchungen.kurz` als
  `empfaenger`/`paypal_fuer`. Ohne Paar bleibt die Abbuchung eine Ausgabe (keine Umbuchung). Der peBs Assistent zeigt
  den Empfänger bei möglichen Zahlungen – ändern sich die Felder, dort mitziehen. Karte: `_paarZeile`/`_paarHtml`.
- peBs Bestellliste (ab 1.14): `koordinator._bestellungen_holen` ruft vor jeder Auswertung `bestellliste.bestellungen`
  (Zeilen wie in deren Karte, Korrekturen eingerechnet); `bestellungen.py` ordnet Buchungen von Sammelhändlern
  (`SAMMELHAENDLER`) zu, `gesamt.bestellungen_anwenden` setzt die Kategorie (Quelle `bestellung`, nach `eigen`, vor
  `regel`) und `_bestellung`/`_kat_hinweis`. Die Zuordnung (mit `posten` je Artikel) liegt in `daten["bestellungen"]` und
  gilt weiter, wenn die Bestellliste nicht antwortet; `lovelace_updated` für deren Dashboards (`quelle`, `daten`) löst
  nach `BESTELL_NACHLAUF_S` eine neue Auswertung aus. Eigene Zuordnung Warengruppe → Kategorie: `anpassungen.warengruppen`
  (Dienst `warengruppe`). Ändern sich Felder oder Antwort von `bestellliste.bestellungen`, hier mitziehen.
- Belege anderer Integrationen: `pebs_kontoauszuege.belege` hängt Rechnungen an Buchungen (`anpassungen.buchungen[uid].belege`,
  in `buchungen.belege_setzen`) – ohne neue Auswertung, nur Anzeige und Suche. Der peBs Assistent ruft das nach seinem
  Zahlungsabgleich auf; „Zuordnung lösen“ in der Karte ruft dort `pebs_assistent.zahlung` (aktion `loesen`). Ändern sich
  Felder oder Antwort, im Assistenten (`kern.py`, Zahlungsabgleich) mitziehen. `zuruecksetzen` einer Buchung lässt die
  Belege stehen.
- Verträge (ab 1.16): `vertraege.nummern_zuordnen` erkennt Vertrags-/Kunden-/Ratenplannummern im Verwendungszweck
  (ohne SEPA-Felder, Telefon-, Bestell-, End-to-End-Nummern; „neu (bisher: alt)“ verbindet). Gruppen mit Nummer
  kommen vor Mandat/Gegenpartei, weil Versicherer oft alle Verträge über ein Sammelmandat einziehen; was in einer
  Nummer-Gruppe zu keinem Vertrag gehört, läuft wie früher über Mandat bzw. Gegenpartei. Nachfolger (Preissprung > 12 %)
  nur bei gleicher Signatur (Nummern) bzw. ohne Nummer bei gleicher Familie und Unterkategorie; Vorgeschichte und
  Fortsetzung je Nummer in `_verlaengern`; gleiche Namen bekommen Art + Nummer. Unter einer Kundennummer
  laufende Ratenpläne o. Ä. (weitere Nummer, parallel zu anderen Zahlungen) trennt `_teile_nach_unternummer` vor dem
  Clustern (1.16.1). Felder mit `_` gehen nicht in die
  Ausgabe (`gesamt.berechnen`). Tests: `tests/test_vertragsnummern.py` (erfundene Daten).
- Kennungen (`vertraege.ids_vergeben`, ab 1.28.2): Jede gemeinsame Buchung zählt für jede bekannte Kennung (frühere
  Versionen hinterließen mehrere Kennungen mit denselben Buchungen); bei Gleichstand gewinnt `zuletzt` (Stand der
  letzten Vergabe), dann die weiter vorn gemerkte (vorn stehen die Verträge des letzten Laufs). Eigene Angaben
  (`anpassungen.vertraege`) und Antworten auf Vertragshinweise hängen an der Kennung – sie darf nicht wandern.
  Test: `test_ids_bleiben_bei_mehreren_frueheren_kennungen`.
- Abos über PayPal (ab 1.28): `gesamt.berechnen` gibt `vertraege.erkennen` nur Buchungen ohne `paare.spiegel` (Abbuchung
  eines Paars, Umbuchung im PayPal-Konto) – den Vertrag trägt die Zahlung im PayPal-Konto; unverbundene Abbuchungen
  (Raten, fehlende Zahlung im PayPal-Konto) bleiben. `gesamt.abbuchungskonten` setzt `abbuchung_konto` bei Verträgen im
  PayPal-Konto (`paare.abbuchung_konto`); `auswertung.prognose` rechnet sie dort ein, `kalender_termine` gibt es als
  `ueber` weiter, dazu `nicht_gebucht` (Tag vor `stand`, Vertrag noch „aktiv“) – Karte `_terminZeile`.
  `gesamt.sammelmandate_markieren` setzt `_sammelmandat` (PayPal im Text oder dasselbe Mandat wie eine solche
  Lastschrift – nicht nach der Zahl der Namen: Versicherer ziehen alle Verträge über ein Mandat ein, und Finanzguru nennt
  sie je Vertrag verschieden, 1.28.1); `vertraege._mandat` ignoriert solche Mandate (Gruppe nach Händler, keine
  Glaubwürdigkeit, keine „Lastschrift“). `paare.haendler_angleichen` gibt Lastschriften von PayPal ohne Zahlung im
  PayPal-Konto (kein Paar, keine Umbuchung) den Händler von dort (`_vertrag_haendler`, gleiches Wort und genau derselbe
  Betrag), `vertraege._gruppenschluessel` nimmt ihn vor `_haendler` (1.28.1). `paare.erkennen`: Girokonto ohne „PayPal“ im Text nur als Umbuchung und mit demselben Händler; eine
  Abbuchung vor der Zahlung kommt beim Girokonto nach den anderen Kanten. `vertraege._ketten` ordnet nach dem Takt der
  Reihen (`_takt`, `_abweichung`), `vertraege._fortsetzen` hängt bei halb-/ganzjährlichen Verträgen ohne Nummer die
  übrigen Zahlungen der Gruppe im Takt an (Betrag innerhalb `FORTSETZUNG_FAKTOR`), aber nur, wenn danach keine übrig
  bleibt. Tests: `tests/test_paypal_vertraege.py` (erfundene Daten).
- Abbuchung ohne Zahlung im PayPal-Konto (ab 1.29.0, `paare.ausgaben_ohne_zahlung`, in `gesamt.vorbereiten` direkt nach
  `paare.erkennen`, vor Bestellungen und Google): Finanzguru-Umbuchung bei Bank/Karte, PayPal-Lastschrift
  (`paare._paypal_lastschrift`: „PayPal“ im Text, `_sammelmandat` oder „Ihr Einkauf bei“), ohne Paar, ohne eigene
  Angabe, Händler genannt (`_haendler_name` ohne PayPal) und im PayPal-Konto keine freie Zahlung (ohne `_paar`) mit
  gleichem Betrag bzw. gleichem Händlerwort und ≤ `AUSGABE_AEHNLICH` Abstand, `AUSGABE_NACHHER` Tage vor bis
  `AUSGABE_VORHER` Tage nach der Abbuchung → `_umbuchung` False und `_paypal_ausgabe` (fuer, aufladung, konto – die
  Aufladung mit demselben Betrag ±`AUFLADUNG_TAGE`). Sonst bleibt sie Umbuchung mit `_paypal_bleibt` (`grund` „paypal“:
  PayPal selbst/leer = Raten, „Später bezahlen“, Geld an Personen; „zahlung“ mit id, datum, name, betrag, konto).
  `verbinden` macht eine Abbuchung mit `_paypal_ausgabe` wieder zur Umbuchung (herkunft „finanzguru“). `empfaenger_setzen`
  nimmt ab 1.29 auch `_sammelmandat`/`_paypal_ausgabe`/`_paypal_bleibt` (Konto aus der Aufladung). In `buchungen.kurz`
  als `paypal_ausgabe`/`paypal_bleibt`, Übersicht in `paare.uebersicht` (`ausgabe`, `bleibt`, Summen, ids,
  `bleibt_gruende`). Karte: `_paarZeile`, `_ohnePaarHtml` (Knöpfe über `paarzaehlen` ja/nein/auto), `_paypalPaare`,
  `_a_paypalzeigen`. Tests: `tests/test_paypal_ausgaben.py` (erfundene Daten).
- Anderes PayPal-Konto (ab 1.38.0, `paare.fremde_mandate`, in `gesamt.vorbereiten` vor `paare.erkennen`): Mandat von
  PayPal ohne passende Zahlungen im PayPal-Konto des Exports (`FREMD_MIND`, `FREMD_PAARE`; nur neben einem eigenen
  Mandat, `EIGEN_PAARE`; ohne Mandat über „PP.1234“ im Zweck) → `_paypal_fremd` {mandat, name}. Solche Abbuchungen
  bekommen nie ein Paar und kein `_paypal_bleibt` „zahlung“; `_empfaenger` „PayPal (<Name> bzw. anderes
  PayPal-Konto)“. Sie zählen immer als Ausgabe (ab 1.39.0 auch ohne Händler,
  `_paypal_ausgabe.fuer` „“) und stehen in der Übersicht nur unter `fremd`. Namen: `anpassungen.paypal_konten` (Dienst `paypal_konto`). In
  `buchungen.kurz` als `paypal_fremd`, Übersicht `paypal_paare.fremd`, Karte `_paypalFremd`. Test:
  `tests/test_paypal_fremd.py` (erfundene Daten).
- PayPal-Belege (ab 1.40.0, `paypal_belege.py`): `lesen` (Mail → Beleg; Arten zahlung, karte, person, bestellt, eingang,
  erstattung, rate, spaeter, plan), `anwenden` in `gesamt.berechnen` nach `vorbereiten` – nur Anzeige und Suche, ändert
  weder Umbuchung noch Kategorie oder Verträge. Setzt `_paypal_beleg` (mit `kauf` bei Raten), `_paypal_ohne_beleg` und
  fehlendes `_paypal_fuer`. Belege mit anderem Namen in der Anrede gehören nur zu Abbuchungen mit `_paypal_fremd`.
  Abruf `koordinator._paypal_lauf` (eigener Speicher `daten["paypal"]`, auch neben peBs Google Play), Dienst
  `paypal_holen`, Teil `paypal` von `daten`; in `kurz` `paypal_beleg`/`paypal_ohne_beleg`. Karte: `_ppBelegZeile`,
  `_ppBelegHtml`, `_paypalBox`. Ändert sich das Lesen: `paypal_belege.LESER_VERSION` erhöhen. Test:
  `tests/test_paypal_belege.py` (erfundene Mails).
- Belege von GitHub (ab 1.41.0, `haendler_belege.py`): Mails „Payment Receipt“ kommen im Abruf der PayPal-Belege mit
  (`paypal_belege.SUCHE`) und liegen in `daten["paypal"]["belege"]` mit `art` „haendler“ (id „hb<uid>“); `gesamt.berechnen`
  trennt sie von den PayPal-Belegen. `anwenden` setzt `_haendler_beleg` (haendler, artikel, dollar, datum, nr,
  zuordnung „datum“/„paar“/„serie“), in `kurz` als `haendler_beleg` – nur Anzeige und Suche. Karte: `_hbText`,
  `_hbHtml`, Vorrang in `_ppBelegZeile`. Test: `tests/test_haendler_belege.py` (erfundene Mails).
- Amazon-Bestellbestätigungen (ab 1.43.0, `haendler_belege._amazon`/`_amazon_anwenden`): `bestellungen` [{nr, summe,
  posten [[Artikel, Preis]]}] je Mail; zugeordnet über die Bestellnummer im Verwendungszweck („nummer“), sonst Endbetrag
  („betrag“, `FENSTER_AMAZON`); was peBs Bestellliste zugeordnet hat (`_bestellung`), bleibt.
- Wofür war die Buchung (ab 1.43.0, `zweck.py`): `setzen` in `gesamt.berechnen` nach den Verträgen → `_zweck_fund` {art
  notiz|beleg|bank|name|vertrag|kategorie|umbuchung|unklar, text, quelle, grund}; Text „“ bei art „bank“ (dann zeigt die
  Karte den Verwendungszweck). `kurz` gibt `zweck_fund` über `zweck.fund` (Belege des Assistenten zählen ohne neue
  Auswertung). Filter `zweck: unklar`, Übersicht `pruefungen.zweck`, Hinweis `pruefungen.zweck_unklar` (je Monat, Kennung am
  Monat). Karte: `_zweckZeile`, `_zweckAbschnitt`. Neue Belegquelle: in `zweck._beleg` ergänzen. Tests:
  `tests/test_zweck.py`, `tests/test_haendler_belege.py`.
- Ende eines Vertrags (ab 1.24, `vertraege._ende_anwenden`, aus `anpassen` mit `stand`): `anpassungen.vertraege[id].beendet`
  = Tag der letzten Zahlung beim Markieren (Dienst `vertrag` mit `beendet: true` – den Tag setzt
  `koordinator.async_vertrag` aus dem letzten Ergebnis) → Status „beendet“, `naechste` None, `beendet_eigen`; eine
  spätere Zahlung hebt das auf (`beendet_aufgehoben`, Hinweis `wieder_gebucht`). `gekuendigt` setzt `ende` (Termine und
  Prognose nur bis dahin) und beendet ab dem Tag (bis `stand`); eine Zahlung später als `nachfrist` (halber Zyklus + 7
  Tage) → `weiter_nach_kuendigung`, Hinweis `nach_kuendigung`, kein `ende`. `kalender`-Einträge haben `ausgeblieben`
  (Vertrag überfällig, Tag vor heute); die Karte fasst sie je Vertrag zu einer Zeile zusammen (`_terminListe`,
  `_terminZeile`) mit Knopf „Beendet“, ebenso Hinweise in `BEENDEN_HINWEISE`. Tests: `tests/test_beendet.py`.
- Google-Belege (ab 1.17): `google.py` liest Belege von Google Play und PayPal (Zahlungen an Google) aus Mails,
  führt Play- und PayPal-Beleg derselben Zahlung zusammen (`zusammenfuehren`, mit Abo-Serien und Erstattungen) und
  ordnet sie Buchungen zu (`zuordnen`: Betrag/Datum, `serie`, `paar` = Gegenbuchung derselben Zahlung). Die Mails holt
  `koordinator._google_lauf` alle `GOOGLE_INTERVALL_H` Stunden über `pebs_assistent.postfach_lesen` (Felder `suche`,
  `absender`, `ab`, `bekannte`, `max`, `text_len`, `textart`; Antwort `ok`, `mails` [uid, datum, von, betreff, text],
  `ordner`) – ändert sich das im Assistenten, hier mitziehen. Gespeichert in `daten["google"]` (`belege` je id,
  `gelesen` uid → id). Ändert sich das Lesen der Mails: `google.LESER_VERSION` erhöhen – dann werden alle neu gelesen.
  `gesamt.google_anwenden` setzt `_google`, `_google_kandidat` und `_google_vertrag` (Verträge je Produkt); die Karte
  bekommt `daten["google"]` (Übersicht und `abruf`) und je Buchung `google`/`google_ohne_beleg`. Test-Mails in
  `tests/test_google.py` sind erfunden – keine echten Belege, Beträge, Daten oder Produktnamen übernehmen.
  Laufzeit: `zuordnen` prüft Buchungen ohne „Google“ im Text nur über den Index nach Betrag (Cent) und Datum – nie
  jede Buchung für jeden Beleg (10 000 Buchungen × 200 Belege kosteten auf dem Home Assistant Yellow eine Minute).
  Produkte hängen am Kurznamen der App (`_app_kurz`), weil Entwickler den Titel im Store ändern.
- peBs Google Play (ab 1.19, Repo peBs-google-play-import): `google.py` ist dort dieselbe Datei – Änderungen in beiden
  Repos gleich halten. Ist sie eingerichtet (`koordinator._play_da`: Dienst `pebs_google_play.kaeufe`), liest diese
  Integration das Postfach nicht mehr selbst: `_google_von_play` übernimmt alle Belege von dort (`kaeufe` mit `ab`,
  Antwort `ok`, `leser`, `stand`, `anzahl`, `belege`), beim Dienst `google_holen` erst `pebs_google_play.aktualisieren`
  (`warten`). Das Ereignis `pebs_google_play_neue_belege` löst die Übernahme aus. `daten["google"]["quelle"]` ist
  `google_play` bzw. `postfach`; ohne peBs Google Play läuft das eigene Lesen wie bisher (fängt von vorn an, gleiche
  Kennungen). Ändern sich Dienst oder Felder dort, hier mitziehen.
- Ändert sich das Lesen so, dass alte Ergebnisse falsch wären: `LESER_VERSION` in `const.py` erhöhen – dann werden alle Exporte neu eingelesen.
- peBs Einkäufe (ab 1.26.0, Repo peBs-ha-einkaeufe): `koordinator._einkaeufe_holen` ruft vor jeder Auswertung
  `pebs_einkaeufe.bons` (je Bon `id`, `haendler`, `woerter`, `datum`, `summe`, `karte`, `bar`, `gutschein`,
  `aufteilung` [{kategorie „Haupt/Unter“ oder „“ = Kategorie der Buchung, betrag}], `anzahl`, `artikel`, `mehr`, `dok`,
  `paperless_id`, `stimmt`); das Ereignis `pebs_einkaeufe_neu` löst nach `EINKAEUFE_NACHLAUF_S` eine neue Auswertung aus.
  `einkaeufe.zuordnen` (Kartenzahlung mit genau dem Kartenbetrag, `FENSTER` Tage, Laden im Text – sonst nur eindeutig
  und höchstens `FENSTER_OHNE_NAMEN` Tage; eins zu eins), `gesamt.einkaeufe_anwenden` (zuletzt in `vorbereiten`) setzt
  `_einkauf` (`einkaeufe.bon_kurz`, mit `teile` bzw. `eigen`) und hängt die Teile an: Kopien mit uid
  `<uid>:t<n>`, `split` „Teilbuchung“, `_echt` False, `_bon_teil` (von, nr, anzahl, bon, haendler), Kategorie-Quelle
  „kassenzettel“, centgenau (`einkaeufe.teile_berechnen`); die Buchung bekommt `_analyse` False und `_bon_aufgeteilt`.
  Eine eigene Kategorie (`eigen`) geht vor – dann kein Aufteilen. `buchungen._passt`: Teile nur mit `auswertung`
  oder `kategorie` (dann ohne die aufgeteilte Buchung) bzw. ausdrücklich mit `ids`; Filter `einkauf` (mit, teile);
  Artikel vom Bon in der Suche; Summen ohne aufgeteilte Buchung, wenn Teile darunter sind. Zuordnung in
  `daten["einkaeufe"]` (gilt weiter, wenn peBs Einkäufe nicht antwortet); Teil `einkaeufe` von `daten`
  (`zuordnung` Bon → Buchung für peBs Einkäufe, Übersicht mit Bargeld und Kartenzahlungen ohne Buchung). Karte:
  Marke „Kassenzettel“/„laut Kassenzettel“, `_einkaufHtml`, `_einkaufAbschnitt` (Tab Kategorien), Sprung
  `window.pebsEinkaeufe.oeffnen`; die Rechnung des Assistenten zum selben Kassenzettel wird nicht doppelt gezeigt
  (`_belegeOhneBon`). Ändern sich Dienst, Felder oder Antwort von peBs Einkäufe, hier mitziehen. Tests:
  `tests/test_einkaeufe.py` (erfundene Daten). peBs Kostenaufstellung (ab 1.7.0) liest `einkauf` und `bon_teil` der
  Buchungen (Kassenzettel und Beleg derselben Zahlung zählen dort einmal) und bildet `einkaeufe.teile_berechnen` nach
  (`logik._anteil_buchung`: Teil = Artikel seiner Kategorie, „“ = Kategorie der Buchung) – ändert sich das, dort mitziehen.
- Mitgliedsbeiträge, fremde Bestellungen, Kontowechsel (ab 1.32.0): `bestellungen.zuordnen` – eine Bestellnummer im
  Verwendungszweck (`AMAZON_NR`, auch digitale „D01-…“) gilt allein; fehlt sie in der Bestellliste, keine Zuordnung
  über Betrag und Datum (Parameter `unbekannt` bekommt uid → Nummer). `MITGLIEDSBEITRAG` („AMZNPrime“, „Amazon Prim*“)
  bekommt nie einen Artikel. `gesamt.bestellungen_anwenden` setzt `_bestellnr`, `_bestellnr_fremd`, `_beitrag`; gemerkt in
  `daten["bestellungen"]` (`unbekannt`, `ab` = erste Bestellung der Bestellliste). `vertraege.zweck_art` (Verwendungszweck
  ohne Wörter mit Ziffern) teilt bei Sammelhändlern die Gruppe (`…|za:<art>`, Familie bleibt) – Beitrag und Bestellungen
  über dasselbe Mandat vermischen sich nicht mehr. `_nachfolger_zusammen`: gleicher Preis (±1 %) = keine Preisänderung;
  anderes Konto bzw. andere Gruppe = `kontowechsel` [{datum, bis, von, nach, mandat}] am Vertrag; „online & handel“
  (allgemeine Kategorie der Sammelhändler) zählt in `_gleiche_art` als allgemein. Hinweis `kontowechsel` („Anderes
  Konto: …“ bzw. „Neues Lastschrift-Mandat: …“, 180 Tage) statt „Neu erkannt“. Tests: `tests/test_kontowechsel.py`.
- Einkäufe sind keine Verträge (ab 1.34.0): `vertraege._einkaeufe(reihe)` – je Zahlung eine andere Bestellnummer im
  Verwendungszweck (`_bestellnr`, kein `_beitrag`) mit Beträgen > 5 % auseinander, oder zugeordnete Bestellungen
  (`_bestellung`, je eine andere `nr`) ohne Artikel in mindestens der Hälfte davon → `_glaubwuerdig` False (vor dem
  Mandat) und kein Finanzguru-Vertrag (`_finanzguru_ergaenzen`). `_mandat` zählt bei Bestellungen (`_bestellnr` ohne
  `_beitrag`) nicht – Amazon zieht jeden Einkauf über dasselbe Mandat ein. Spar-Abo (derselbe Artikel) und Beiträge
  bleiben Verträge. Tests: `tests/test_einkaeufe_kein_vertrag.py`.
- Details unter Hinweisen (ab 1.32.0): `verbund.vertrag_extras` setzt am Vertrag `deutung` (Tabelle `verbund.DEUTUNG`:
  was ein Buchungstext bei Sammelhändlern/PayPal bedeutet), `zweck_letzter`, `bestellkonto` (je Gläubiger+Mandat:
  Bestellungen mit Nummer seit `ab` bekannt/unbekannt → eigenes oder vermutlich anderes Konto beim Händler).
  `buchungen.kurz` liefert `bestellnr`, `bestellnr_fremd`, `beitrag`, `deutung`. Karte: `_hinweisDetailsHtml`
  (Kurzzeile „Details: …“, aufgeklappt `_offen` „hd:<id>“, Buchungen lazy über `_hdLaden` mit `_hinweisFilter`).
  Sprung `?pebs_hinweis=<id>` (Tab Prüfungen, Details offen) und `?pebs_vertrag=<id>` (Buchungen des Vertrags).
- peBs-Verbund (ab 1.32.0, Zentrale im peBs Assistenten ab 1.69.0, Beschreibung dort in `docs/verbund.md`):
  `verbund.hinweis_bezuege` setzt je Hinweis `bezuege` („buchung:<uid>“, „vertrag:<id>“, „bestellnr:<Nr>“,
  schwach „haendler:…“, „konto:…“; ab 1.35.0 „vertragsnr:…“ aus `verbund.vertragsnummern_bezuege` – Nummern, die in
  mindestens der Hälfte der letzten sechs Zahlungen des Vertrags stehen; ab 1.36.0 „bestellnr:…“ des Google-Belegs ohne
  „..N“, `verbund.google_nr` – auch in `verbund.suchen`, gleich wie peBs Google Play ab 1.4.0) und `schluessel` (= `PebsWeitergeben.schluessel` mit Quelle „peBs Kontoauszüge“ und
  id „hinweis:<id>“, `verbund.wg_schluessel`). Dienste: `verbund_eintraege` (Hinweise mit `status`
  offen|erledigt|ignoriert|spaeter, `thema` = Art, `link` {karte, parameter}), `verbund_status` (aus der Zentrale – setzt
  die Antwort mit `verbund` {von, von_name, status, zeit}, meldet nicht zurück), `verbund_suchen` (`verbund.suchen`:
  Buchungen/Verträge zu Bezügen). Eigene Antworten meldet `koordinator._verbund_melden` an `pebs_assistent.verbund_status`;
  nach jeder Auswertung Ereignis `pebs_verbund_geaendert`. Karte: gemeinsamer Baustein `PebsVerbund` (gleich in allen
  peBs-Karten, nach „Weitergeben“) unter jedem Hinweis; Marke „erledigt in … am …“ aus `antwort.verbund`.

## Datum in der Karte

- Ab 1.36.1: Ein Datum ohne Jahr liest man als dieses Jahr. `datumK` zeigt „TT.MM.“ nur im laufenden Jahr, sonst
  `datum` (mit Jahr); Tage unter Diagrammen über `tageAchse` (alle „TT.MM.JJ“, sobald einer nicht aus diesem Jahr
  ist), `linien` ebenso, im `kalender` trägt der Januar das Jahr, wenn er über Neujahr geht. Neue Datumsanzeigen nie
  als „TT.MM.“ von Hand bauen. Marke beendeter Verträge: „beendet · zuletzt …“ (Tag der letzten Zahlung).
  `PebsWeitergeben.zeitText` (gemeinsamer Baustein) zeigt ältere Tage noch ohne Jahr – nur in allen Karten zusammen ändern.

## Position halten (gemeinsamer Baustein)

- `PebsPosition` steht vor den übrigen gemeinsamen Bausteinen und ist in allen peBs-Karten gleich (zuletzt aus peBs
  Kostenaufstellung 1.6.0) – Änderungen in allen Karten mitziehen. Eingebunden mit `PebsPosition.anbinden(this.shadowRoot)`
  direkt nach `attachShadow`: Was angetippt wurde, bleibt beim Neuzeichnen an seiner Stelle (verschwindet es, rückt das
  Nächste nach); ohne Tippen bleibt stehen, was oben im Bild ist. Eigenes Rollen, Mausrad, Tasten und eine Größenänderung
  des Bildes (Handy-Tastatur) beenden den Halt.
- Von selbst rollt die Karte nur über `PebsPosition.zeigen(el)`: nur so weit, dass der Anfang zu sehen ist
  (`{ ganz: true }`: das ganze Element, wenn es passt) – kein `scrollIntoView` mit `block: "start"`/`"center"`, nie von
  selbst ganz nach oben. `{ oben: true }` nur für Sprünge aus einer anderen Karte (Link mit Parameter).
- `_darstellen` ersetzt über `_inKarte` nur den Inhalt der `ha-card`, nie die `ha-card` selbst (ab 1.42.0): Eine neue
  `ha-card` (Lit) ist bis zum nächsten Microtask leer, die Seite rollt dann nach oben, und `PebsPosition` findet nichts zum
  Halten. `PebsPosition.tippen` nimmt ab 1.42.0 zuerst Elemente mit `data-…`/`id` und erst dann nur mit Klassen.
- `PebsPosition` ab 1.43.2: fängt `wurzel.innerHTML = …` ab und hält die Höhe der Karte, bis die neue `ha-card` ihren
  Inhalt zeigt (Lit zeichnet erst im nächsten Microtask – vorher rollte die Seite beim Tippen ganz nach oben); beim
  Tippen gelten zuerst Elemente mit `data-…`/`id`, dann erst Klassen. Gleich in allen peBs-Karten (seit 24.12.2026).

## Zeitgeber erst nach dem Start (ab 1.43.3, gemeinsamer Baustein)

- `nach_start.py` ist in allen peBs-Integrationen gleich (Änderungen überall mitziehen): `async_call_later` und
  `async_track_time_interval` von dort statt aus `homeassistant.helpers.event` nehmen – `tests/test_nach_start.py`
  prüft das. Die Zeit läuft erst ab dem fertigen Start. Grund: Home Assistant wartet am Ende des Starts auf alle
  angemeldeten Aufgaben, höchstens 5 Minuten; das Einlesen hielt den Start so lange auf.

## Zahlen vom Menü bis zum Eintrag (ab 1.44.0, Regel für alle peBs-Karten)

- Wunsch des Nutzers: Jede Zahl im Menü führt über Tab → Reiter der Karte → Bereich bis zum einzelnen Eintrag; auf jeder
  Ebene ergibt die Summe die Zahl darüber. Keine Zahl neben der Kartenüberschrift. Orange (`.g-zahl`) zählt im Menü mit,
  `.g-zahl.grau` ist nur eine Anzahl. Die Zahl links, am Tab und die Farben setzt „peBs Menü-Zahlen“
  (`www/peBs-menue-zahlen/peBs-menue-zahlen.js` in Home Assistant, Liste PUNKTE) – ändert sich hier, was zählt, dort mitziehen.
- Hier: `_tab_pruefungen` – `stufen` (Wichtig, Prüfen, Hinweise) mit `.g-summe` und `section.g-bereich`; die Zahl am Reiter
  bleibt `.tabs .zahl` (Summe = `sensor.pebs_kontoauszuege_hinweise`).
