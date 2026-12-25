# peBs Kontoauszüge

Alle Buchungen aus **Finanzguru-Exporten** dauerhaft in Home Assistant – mit automatisch erkannten Verträgen,
vielen Auswertungen, Gegenprüfungen, Diagrammen und Vorschlägen.

> **Start von Home Assistant (ab 1.43.3):** Neu eingelesen wird erst, wenn Home Assistant fertig gestartet ist – so hält das
> Einlesen den Start nicht auf. Ein paar Minuten danach ist alles aktuell.

## Was die Integration macht

- **Automatischer Import:** Ein Ordner in Synology Drive (WebDAV) wird regelmäßig geprüft. Liegt dort ein neuer
  Export (`…-Export-Alle_Buchungen.xlsx`), werden die Buchungen übernommen – ohne Doppelte, über beliebig viele
  Exporte hinweg. Ältere Buchungen bleiben gespeichert, auch wenn ein späterer Export kürzer ist.
- **Verträge automatisch anlegen:** Wiederkehrende Buchungen werden erkannt – zuerst an der Nummer im
  Verwendungszweck (Vertrags-, Versicherungs-, Kunden- oder Ratenplannummer, die in mehreren Buchungen steht; auch
  über verschiedene Exportformate hinweg, „neu (bisher: alt)“ setzt die Reihe fort), sonst über SEPA-Mandat bzw.
  Empfänger (bei PayPal der Händler), regelmäßigen Abstand (wöchentlich bis jährlich) und ähnliche Beträge. Jeder
  Vertrag hat Zyklus, Betrag, Jahressumme, nächste Buchung, Status (läuft, ausgeblieben, beendet) und
  Preisänderungen. Viele Versicherer ziehen alle Verträge über dasselbe Mandat ein (Sammelmandat): verschiedene
  Nummern bleiben verschiedene Verträge, ein neuer Betrag ist nur bei derselben Nummer (ohne Nummer: gleicher
  Gläubiger und gleiche Art) eine Preisänderung. Jährliche Beiträge mit wechselnder Höhe stehen samt Vorgeschichte in
  einem Vertrag. Schwankende Beträge (z. B. Telefonrechnung, Gehalt mit Sonderzahlungen) zählen als „variabel“.
  Heißen mehrere Verträge gleich, kommen Art und Nummer aus dem Verwendungszweck dazu. Verträge, die Finanzguru
  kennt, die eigene Erkennung aber nicht findet (z. B. jährlich, erst einmal gebucht), werden ergänzt.
  **Beendet (ab 1.24):** Eine ausgebliebene Zahlung steht unter „Nächste Zahlungen“ rot als „ausgeblieben“ – mit
  „Beendet“ erwartet die Integration ab der letzten Zahlung keine mehr (nicht mehr in nächsten Zahlungen, Prognose,
  Fixkosten und Kalender); kommt doch wieder eine, läuft der Vertrag weiter (Hinweis „Wieder abgebucht“). „Gekündigt
  zum“ begrenzt die erwarteten Zahlungen auf diesen Tag und beendet den Vertrag, wenn er erreicht ist; bucht es mehr
  als einen halben Zyklus danach weiter ab, kommt der Hinweis „Trotz Kündigung abgebucht“.
  **Abos über PayPal (ab 1.28):** Den Vertrag trägt die Zahlung beim Händler im PayPal-Konto – die Abbuchung von
  PayPal beim Girokonto und die „Automatische Aufladung“ im PayPal-Konto sind nur Gegenbuchungen derselben Zahlung
  und werden keine eigenen Verträge mehr (bisher stand ein Abo über PayPal oft zwei- oder dreimal unter „Nächste
  Zahlungen“). Der Vertrag merkt sich, von welchem Konto PayPal zuletzt abgebucht hat (`abbuchung_konto`, in der
  Karte „bezahlt über …“); die Prognose des Girokontos rechnet ihn dort ein. Fehlt im Export die Zahlung im
  PayPal-Konto, zählt die Abbuchung als Zahlung des Vertrags – auch wenn sie den Händler anders schreibt (ab 1.28.1:
  gleiches Wort und genau derselbe Betrag wie im PayPal-Konto); Raten für einen Einkauf mit PayPal (im PayPal-Konto
  nur die Aufladung) bleiben ein Vertrag beim Girokonto. Das SEPA-Mandat von PayPal gilt für alle Einkäufe
  (Sammelmandat – „PayPal“ im Text oder dasselbe Mandat wie solche Lastschriften): Dort zählt der Händler, das Mandat
  belegt keinen Vertrag. Ein Versicherer, der alle Verträge über ein Mandat einzieht, bleibt beim Mandat, auch wenn
  der Export die Verträge verschieden nennt (1.28.1). Ab 1.28.2 behält jeder Vertrag seine Kennung, auch wenn aus
  früheren Versionen mehrere Kennungen für dieselben Buchungen gemerkt sind – eigene Angaben und Antworten auf
  Hinweise hängen an ihr. **Zwei Abos beim selben Händler** bekommen jede Zahlung nach ihrem Takt, auch wenn bei einem
  eine fehlt. **Preiserhöhung bei Jahres- und Halbjahresabos ohne Nummer** (über 12 %, höchstens +50 % bzw. −33 %):
  Der Vertrag läuft mit dem neuen Betrag weiter, wenn die Zahlung im Takt liegt und beim Händler sonst nichts bezahlt
  wurde – bisher blieb die neue Zahlung ohne Vertrag, und der alte erwartete die schon bezahlte weiter. **„Noch nicht
  gebucht“:** Ist der Tag einer erwarteten Zahlung vorbei, steht sie aber noch nicht im Export, zeigt „Nächste
  Zahlungen“ sie orange mit „fällig …“ (Feld `nicht_gebucht` im Kalender) – als ausgeblieben gilt sie erst nach der
  Toleranz des Zyklus (monatlich gut eine Woche, jährlich gut ein Monat).
  **Zahlung im PayPal-Konto fehlt (ab 1.29):** Finanzguru führt Abbuchungen von PayPal beim Girokonto als Umbuchung
  ins PayPal-Konto. Steht dort aber nur die „Automatische Aufladung“ und keine Zahlung an den Händler, ist die
  Abbuchung der einzige Beleg des Einkaufs – sie zählt dann als Ausgabe (Kategorie von Finanzguru, Bestellungen und
  Google-Belege wie bei einer echten Zahlung, Verträge beim Girokonto). Umbuchung bleiben Raten und „Später bezahlen“
  (die Abbuchung nennt PayPal selbst), Geld ohne Händler (z. B. an Personen) und Abbuchungen, zu denen im PayPal-Konto
  eine Zahlung ohne eigene Abbuchung passt (gleicher Betrag oder derselbe Händler mit höchstens 5 % Unterschied, bis
  45 Tage vorher) – sonst zählte ein Einkauf doppelt. Eine eigene Angabe (Umbuchung ja/nein) geht vor. Lastschriften
  von PayPal erkennt die Integration auch ohne „PayPal“ im Text (Mandat von PayPal, „Ihr Einkauf bei …“); sie
  bekommen den Empfänger „PayPal (…)“. Der Tab „Prüfungen“ zählt beide Gruppen mit Summe und „Diese zeigen“.
- **Auswertungen:** Kontostand je Konto und gesamt, Einnahmen/Ausgaben/Sparen je Monat und Jahr, Sparquote,
  Fixkosten und frei verfügbares Geld, Kategorien mit Verlauf und Vergleich zum Schnitt, Händler, Wochentage,
  Ausgaben je Tag, Betragsstufen, Bargeld und Gebühren, Monatsauszüge mit laufendem Kontostand, Prognose des
  Girokontos für 90 Tage.
- **Gegenprüfungen und Vorschläge:** Lücken im Export (Kontostand passt nicht), doppelte Abbuchungen,
  Rücklastschriften, ausgebliebene Gehälter oder Beiträge, Preiserhöhungen, neue Abos, doppelte Verträge gleicher
  Art, kleine Abos, Bankgebühren und Dispo, knapper Kontostand, Notgroschen, Ausreißer und große Ausgaben,
  Erstattungen mit dem passenden Kauf, Abgleich mit den Verträgen von Finanzguru. **„Buchungen“ unter einem
  Hinweis** öffnet genau die Buchungen dazu: die Zahlungen des Vertrags, bei „Mehr als sonst“ die Kategorie im
  genannten Monat so gezählt wie im Hinweis (ohne Umbuchungen – Abbuchungen minus Gutschriften ergeben seinen
  Betrag), bei doppelten Abbuchungen und großen Ausgaben genau diese Buchungen, bei Rücklastschriften alle
  Zahlungen der Gegenpartei; ab 1.18 bei einer Lücke im Export die vorhandenen Buchungen des Kontos rund um die
  Lücke, bei „Im Minus“ die Buchungen des Kontos in den 30 Tagen bis zum tiefsten Stand, bei Bankgebühren alle
  Buchungen mit Entgelt oder Zinsen der 12 Monate (die Kachel „Entgelte und Zinsen“ ergibt den Betrag des Hinweises,
  bei Abhebungen zählt nur das Entgelt) und bei kleinen Abos und mehrfachen Verträgen die Zahlungen dieser Verträge
  im Jahr.
- **Buchungsliste:** Suche, Filter und Sortierung; **Einträge pro Seite** (10 bis 500) unten unter der Liste
  wählbar und mit „Als Standard speichern“ dauerhaft für alle Geräte festlegbar; Blättern auch zur ersten und
  letzten Seite. Ab 1.19.1 findet die Suche kurze Wörter (bis 4 Buchstaben) nur am Wortanfang – „ing“ findet die
  ING, aber nicht „Leasing“ oder einen Ort „…ingen“ im Verwendungszweck; längere Wörter auch in zusammengesetzten
  Wörtern, Zahlen überall, „*wort“ auch kurze mitten im Wort. Die Kacheln (Abbuchungen, Gutschriften, Saldo) und
  die Kategorien zählen jede Zahlung einmal: Umbuchungen zwischen eigenen Konten (z. B. die Aufladung, mit der PayPal
  eine Zahlung bezahlt) stehen in der Liste, zählen aber nicht mit – ihre Summe steht klein unter der Kachel; bei
  aufgeteilten Buchungen zählen die Teile statt des Originals. Ab 1.21 sind die Beträge farbig: Gutschriften grün,
  Abbuchungen ab 100 € orange und ab 1.000 € rot (auch im Auszug); ab 1.22 auch die anstehenden Zahlungen in der
  Übersicht („Nächste Zahlungen“, Kachel „Nächste Abbuchung“) und im Tab „Verträge“. Ab 1.23 sind Umbuchungen in
  der Liste zugeklappt („Aufklappen“ über der Liste zeigt sie); aufgeklappt und im Auszug stehen sie blass auf grauem
  Grund, der Betrag in Klammern ohne Farbe. Aus einem Hinweis, bei „Beide zeigen“ und den Zahlungen eines Vertrags
  stehen sie immer in der Liste. **Eigener Zeitraum (ab 1.30):** „Eigener Zeitraum …“ in der Zeitraum-Auswahl zeigt
  darunter Von und Bis (zuerst mit dem bisherigen Zeitraum bis heute) und wahlweise **Betrag mit ± Abweichung** (ohne
  Vorzeichen, z. B. 49,90 ± 5 → 44,90 € bis 54,90 €; ohne Abweichung genau der Betrag) und **Empfänger** (nur im
  Namen – Gegenpartei, eigener Name, bei PayPal der Händler –, nicht im Verwendungszweck; Vorschläge aus den häufigsten
  Namen). Leere Felder grenzen nichts ein.
- **Empfänger und Verwendungszweck** (ab 1.42): bei jeder Buchung der Empfänger fett in eigener Zeile, darunter farbig der
  Verwendungszweck, technische Nummern grau dahinter; fehlt er, steht das in Rot da.
- **Buchungstext gleich sichtbar** (ab 1.31): Unter Datum und Kategorie steht bei jeder Buchung der Originaltext aus
  dem Kontoauszug – Verwendungszweck bzw. Buchungstext (IBANs verdeckt), bei eigenem Namen mit dem Namen aus dem
  Export davor; zugeklappt auf höchstens zwei Zeilen, aufgeklappt ganz mit Kopier-Symbol. Bei Lastschriften stehen
  aufgeklappt Mandatsreferenz, Gläubiger-ID und End-to-End-Referenz darunter (Finanzguru liefert sie getrennt vom
  Verwendungszweck); „Kopieren“ und die CSV-Datei nehmen sie mit. Gilt auch im Auszug.
- **Auszug für alle Konten** (ab 1.37): Im Tab „Auszug“ steht in der Kontoauswahl oben „Alle Konten“ – alle Buchungen
  eines Monats in einer Liste, an jeder das Konto als Marke und der Stand dieses Kontos. Umbuchungen stehen darin,
  zählen in den Summen aber nicht.
- **PayPal-Belege aus dem Postfach** (ab 1.40): liest über den peBs Assistenten die Mails von PayPal und zeigt an der
  Buchung, wofür sie war – Händler, Artikel, Bestellnummer, Mitteilung, bei Raten und „Bezahlung nach 30 Tagen“ den offenen
  Rest und den Kauf dahinter. Alle 3 Stunden, „Jetzt holen“ im Tab „Import & Hilfe“. Für ein anderes PayPal-Konto
  müssen dessen Mails automatisch an dieses Postfach weitergeleitet werden.
- **Wofür war die Buchung?** (ab 1.43): Nennt die Bank nur Laden, Nummer oder nichts, sucht die Integration selbst – eigene
  Notiz, Belege (Google, Bestellliste, Bestellbestätigungen von Amazon, PayPal, GitHub, Kassenzettel, Rechnungen), Name,
  Vertrag, zuletzt die Kategorie – und zeigt das mit Quelle unter dem Empfänger. Sonst steht „Zweck unklar“ mit Grund da:
  Filter „nur Zweck unklar“, Übersicht je Empfänger im Tab „Prüfungen“ und je Monat ein Hinweis.
- **GitHub: wofür die Zahlung war** (ab 1.41): liest im selben Abruf die Mails „Payment Receipt“ von GitHub und zeigt den
  Posten an der Buchung (Sponsoring eines Projekts, Abo). Ohne Login bei GitHub. Zugeordnet über Datum und einen
  passenden Dollarkurs; fehlt die Mail eines Monats, gilt der gleiche Posten davor und danach („vermutlich“).
- **Anderes PayPal-Konto** (ab 1.38): Bucht neben dem PayPal-Konto aus dem Export noch ein zweites vom selben Bankkonto
  ab (z. B. das des Partners), schreibt Finanzguru dessen Zahlungen dem eigenen zu. Die Integration erkennt es am
  SEPA-Mandat (mindestens 10 Abbuchungen, höchstens 5 % passen zu Zahlungen im eigenen PayPal-Konto) und nennt als
  Empfänger „PayPal (anderes PayPal-Konto)“. Diese Abbuchungen zählen als
  Ausgabe, ab 1.39 auch ohne Händler (Geld an Personen, Raten). Namen dafür im Tab „Prüfungen“ (Dienst `pebs_kontoauszuege.paypal_konto`).
- **PayPal zählt einmal** (ab 1.20): Bezahlt PayPal mit der Kreditkarte oder per Lastschrift vom Girokonto, steht ein
  Einkauf zweimal im Export – als Zahlung im PayPal-Konto und als Abbuchung bei Karte oder Bank. Finanzguru markiert
  die Abbuchung meist als Umbuchung, aber nicht immer. Die Integration verbindet beide bei gleichem Betrag, höchstens
  drei Tage vor bis fünf Tage nach der Zahlung, wenn es dafür einen Beleg gibt: derselbe Google-Beleg an beiden,
  „PayPal“ im Text der Abbuchung (nicht „Zettle by PayPal“, ein Kartenleser im Laden), bei der Kreditkarte derselbe
  Händler oder – ab 1.28 – bei einer Abbuchung vom Girokonto, die Finanzguru als Umbuchung markiert hat, derselbe
  Händler (PayPal schreibt manchmal nur „…/. HÄNDLER, Ihr Einkauf bei HÄNDLER“). Vom Girokonto bucht PayPal erst
  nach der Zahlung ab: Eine Abbuchung vor der Zahlung kommt dort erst danach dran (ab 1.28 – sonst nahm sie bei zwei
  gleichen Zahlungen eine Woche auseinander die spätere). „Google“ allein genügt nur, wenn keine der beiden einen Google-Beleg hat und die Karte höchstens
  einen Tag neben der Zahlung bucht (ab 1.20.1). Die Abbuchung gilt dann als Umbuchung; gezählt wird die Zahlung im
  PayPal-Konto (Summen, Monate, Kategorien, Verträge). Eine Zahlung, die schon ihre Abbuchung hat, bekommt keine
  zweite. Trägt die Abbuchung den Google-Beleg einer PayPal-Zahlung, geht er an die Zahlung im PayPal-Konto. Beide
  Buchungen zeigen mit ⇄, wozu sie gehören; aufgeklappt „Beide zeigen“ und „Abbuchung doch mitzählen“ (Dienst
  `buchung` mit `umbuchung: false`, „Wieder automatisch“ setzt es zurück). Der Tab „Prüfungen“ zählt die Paare.
- **Umbenennen:** Jede Buchung kann eine eigene Überschrift bekommen – nur für sie oder für alle Buchungen
  derselben Gegenpartei, auch künftige. Der Name aus dem Export bleibt sichtbar und durchsuchbar; Verträge und
  Händler-Auswertung rechnen mit dem Original weiter.
- **Rechnungen an den Buchungen:** Der [peBs Assistent](https://github.com/bryce2071/peBs-Assistent) gleicht jede
  hochgeladene Rechnung mit den Buchungen ab und hängt sie an die passende Zahlung (Dienst `belege`). Die Buchung
  trägt dann hinter dem Namen „Rechnung“; aufgeklappt stehen Titel, Datum und Betrag der Rechnung – bei abweichendem
  Betrag auch die Differenz (z. B. Mahngebühr). Ein Tipp öffnet das Dokument im Assistenten, „Zuordnung lösen“ nimmt
  eine falsche Zuordnung wieder weg. In der Buchungsliste lässt sich nach „mit/ohne Rechnung“ filtern; Suche,
  „Kopieren“ und CSV nehmen die Rechnung mit.
- **Amazon & Co.: Kategorie aus der Bestellung** (mit [peBs Bestellliste](https://github.com/bryce2071/peBs-ha_orderlist)
  ab 1.12): Finanzguru kennt bei Amazon nur den Händler und gibt allen Käufen dieselbe Kategorie. Die Integration
  holt die Zeilen der Bestellliste (Dienst `bestellliste.bestellungen`) und ordnet jede Abbuchung und Erstattung
  von Amazon, eBay, Temu, AliExpress und Shein der passenden Bestellung zu – über die Bestellnummer im
  Verwendungszweck, sonst über Betrag und Datum (Artikel einer Bestellung, die zusammen genau den Betrag ergeben;
  bis 45 Tage nach der Bestellung, Erstattungen bis 150 Tage; mehrdeutige Fälle bleiben offen). PayPal-Umbuchungen
  derselben Zahlung bekommen dieselbe Bestellung. Die Kategorie kommt aus der Warengruppe (bei mehreren Artikeln
  die mit dem größten Betrag); Warengruppe → Kategorie ist im Tab „Kategorien“ einstellbar, auch mit Stichwörtern
  für einzelne Artikel (Dienst `warengruppe`). Reihenfolge: eigene Kategorie der Buchung → Bestellung → eigene
  Regel → Finanzguru → Stichwörter. Passt die Finanzguru-Kategorie eines Händlers bei den zugeordneten Buchungen
  meist nicht, gilt bei seinen übrigen Buchungen die allgemeine Kategorie „Shopping/Online & Handel“. Die letzte
  Zuordnung wird gespeichert und gilt weiter, wenn die Bestellliste einmal nicht erreichbar ist; ändert sich ihr
  Dashboard, rechnet die Integration nach 90 Sekunden neu.
- **Google Play, YouTube & Co.: was hinter einer Abbuchung steckt** (ab 1.17, mit dem
  [peBs Assistenten](https://github.com/bryce2071/peBs-Assistent) und seinem E-Mail-Postfach): Im Kontoauszug steht
  bei Zahlungen an Google nur „Google Play Store“ oder „Google Payment“. Die Integration holt alle 3 Stunden über den
  Dienst `pebs_assistent.postfach_lesen` die Belege von Google Play und die PayPal-Belege zu Zahlungen an Google – nur
  lesend, nur diese Absender, jede Mail einmal – und liest daraus Produkt, App, Entwickler, Art (Kauf, Abo, Verlängerung,
  Ende des Probeabos, Abo-Änderung, Kauf eines Familienmitglieds, Erstattung), Betrag, Zahlungsart, Bestellnummer und
  PayPal-Transaktionscode. Play- und PayPal-Beleg derselben Zahlung werden eins. Zugeordnet wird über Betrag und
  Datum (bei PayPal auch nur der Teil vom Bankkonto, wenn PayPal- oder Play-Guthaben den Rest zahlte; mehrdeutige
  Fälle bleiben offen), eine einzelne Abo-Zahlung ohne Beleg über ihre Serie und die Abbuchung bei Bank oder Karte
  zur selben PayPal-Zahlung gleich mit. Die Karte zeigt das Produkt unter dem Namen, aufgeklappt den Beleg mit Links
  zum selbst Nachsehen (Google Play, YouTube, Google-Zahlungscenter, PayPal, die Mail in Gmail); Abos werden je
  Produkt ein eigener Vertrag. Filter „Google mit/ohne Beleg“, Suche nach Produkt, Bestellnummer und Code; Stand,
  „Jetzt holen“ und „Wofür Google Geld bekam“ im Tab „Import & Hilfe“ (Dienst `google_holen`). Die Kategorie bleibt.
  **Ab 1.19 mit [peBs Google Play](https://github.com/bryce2071/peBs-google-play-import):** Ist diese Integration
  eingerichtet, liest nur noch sie das Postfach (alle Mails von Google Play – dazu Abos mit Status, Probeabos,
  Kündigungen und Hinweise in ihrer eigenen Karte). peBs Kontoauszüge übernimmt die Belege von dort (Dienst
  `pebs_google_play.kaeufe`), sobald es neue gibt, und ordnet sie wie gewohnt den Buchungen zu.
- **Kassenzettel (ab 1.26, mit [peBs Einkäufe](https://github.com/bryce2071/peBs-ha-einkaeufe)):** Liest Claude
  einen Kassenzettel (über den peBs Assistenten), holt diese Integration den Bon über den Dienst `pebs_einkaeufe.bons`
  und ordnet ihn der Kartenzahlung mit genau diesem Betrag zu (0–7 Tage nach dem Einkauf, am liebsten mit dem Laden im
  Text). Für die Auswertung zählt die Buchung dann nach den Kategorien der Artikel aufgeteilt – aus „Lebensmittel /
  Supermarkt“ werden z. B. „Lebensmittel / Obst & Gemüse“, „Lebensmittel / Getränke“ und „Drogerie / Koerperpflege“;
  die Summen bleiben gleich, Unlesbares bleibt in der Kategorie der Buchung, eine eigene Kategorie geht vor. In der
  Liste steht die Buchung mit Marke „Kassenzettel“, aufgeklappt Laden, Artikel und Aufteilung mit Sprung nach peBs
  Einkäufe; beim Filter nach Kategorie stehen die Teile („laut Kassenzettel“). Die Suche findet Artikel vom Bon, der
  Filter „nur mit Kassenzettel“ alle Buchungen mit Bon. Im Tab „Kategorien“ zeigt „Kassenzettel“ die Zuordnung,
  Kartenzahlungen ohne Buchung und was du bar bezahlt hast (Bargeld aufgeschlüsselt).
- **Markieren und kopieren:** Texte der Karte lassen sich markieren und kopieren (Home Assistant sperrt das sonst im
  Dashboard); „Kopieren“ übernimmt eine ganze Buchung, das Symbol neben dem Verwendungszweck nur diesen.
- **✕ zum Leeren:** Such- und Eingabefelder zeigen rechts ein ✕, sobald etwas drinsteht (Suchfelder immer, andere
  Felder beim Schreiben). Ein Tipp darauf leert das Feld – das Suchfeld, ohne dass die Tastatur aufgeht.
- **Animiertes Prüfen:** „Jetzt prüfen“ und „Alle Exporte neu einlesen“ drehen ihr ⟳ mit Lichtstreifen, bis die
  Arbeit fertig ist, und zeigen danach kurz „Geprüft“ bzw. „Eingelesen“ mit ✓ – oder rot den Grund.
- **Steuer:** Handwerkerleistungen, haushaltsnahe Dienstleistungen, Kinderbetreuung, Spenden (bis 300 € genügt der
  Kontoauszug), Krankheitskosten, Versicherungen und Bankentgelte je Jahr – mit Quelle und Stand.

### Claude antworten und abhaken lassen (ab 1.33)

Unter jedem Hinweis, jeder Buchung, jedem Vertrag und jeder Steuer-Art fragst du mit **Claude fragen** über den peBs Assistenten; die Antwort steht darunter. Unter der letzten Antwort steht **Antworten** – das Feld öffnet sich genau dort, deine Antwort geht als weitere Frage zum selben Eintrag, und Claude sieht dazu seine Antwort. Schreibst du bei einem offenen Hinweis, dass die Sache für dich erledigt oder in Ordnung ist („passt so“, „hab ich gesehen“), hakt Claude den Hinweis selbst ab – samt offenen Hinweisen derselben Art mit genau demselben Titel (z. B. zwei gleiche Abos, die beide teurer wurden). Unter der Antwort steht dann, was abgehakt wurde, mit **Rückgängig**; der Hinweis trägt die Marke „erledigt · von Claude“, und die Rückfrage gilt im peBs Assistenten als gelesen. Bei einer Frage oder Zweifeln hakt Claude nichts ab. Dafür braucht es peBs Assistent ab 1.68.0 (Dienst `eintrag_erledigt`, siehe unten). „Erledigt“, „Später“ und „Ignorieren“ wirken seit 1.33 sofort – ohne neue Auswertung. Mit der Zentrale im peBs Assistenten (peBs-Verbund) gilt das Abhaken durch Claude auch dort, wo dieselbe Sache steht.

## Wo der Export hingehört

1. Finanzguru-App → Startseite → Benutzer-Symbol oben rechts → **„Buchungen exportieren“** (Finanzguru PLUS).
2. Die Excel-Datei unverändert in einen Ordner in **Synology Drive** legen – am einfachsten in einen Ordner mit
   „finanzguru“ im Namen; den findet die Integration selbst. Ein fester Ordner lässt sich in den Optionen eintragen.
3. Fertig: Home Assistant prüft den Ordner (Standard alle 30 Minuten) und übernimmt neue Buchungen. Danach rechnen
   „peBs Strom & Wasser“ und „peBs Versicherungen & Verträge“ neu (abschaltbar).

**Mit dem [peBs Assistenten](https://github.com/bryce2071/peBs-Assistent):** Den Export einfach in dessen Import-Ordner
(„Eingang“, z. B. `00 Eingang`) legen. Der Assistent erkennt ihn nach etwa 5 Minuten, legt ihn in den Finanzguru-Ordner
und lässt ihn hier sofort einlesen – ohne Paperless und Claude. Die Karte zeigt dann den Eingang als Ablage (Tab
„Import & Hilfe“); der Finanzguru-Ordner bleibt die Ablage aller Exporte.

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
| `pebs_kontoauszuege.buchungen` | Buchungen suchen und filtern (auch `empfaenger`: Wörter nur im Namen – Gegenpartei, eigener Name, bei PayPal der Händler –, nicht im Verwendungszweck, ab 1.30; `beleg`: `mit`/`ohne` zugeordnete Rechnung, `bestellung`: `mit`/`ohne` zugeordnete Bestellung bei Amazon & Co. bzw. Google-Beleg, `google`/`google_ohne` nur Zahlungen an Google mit/ohne Beleg, `ids`: nur diese Buchungen, `vertraege`: nur Zahlungen dieser Verträge, `gebuehren`: nur Buchungen mit Bankentgelt oder Zinsen – die Antwort hat dann `summe_gebuehren`, `auswertung`: nur was in die Auswertung zählt – ohne Umbuchungen, Teile statt aufgeteiltem Original) – auch für andere Integrationen; `summe_aus`, `summe_ein`, `saldo` und `kategorien` zählen jede Zahlung einmal (ab 1.19.1 ohne Umbuchungen, deren Anzahl und Summe je Richtung in `umbuchungen`; ab 1.23 nimmt `umbuchungen: false` sie nur aus der Liste – Summen und `umbuchungen` rechnen weiter mit allen Treffern, `umbuchungen_ausgeblendet` sagt, wie viele fehlen; ein aufgeteiltes Original nicht, wenn Teile davon unter den Treffern sind); `suche`: kurze Wörter bis 4 Zeichen nur am Wortanfang, `*wort` überall; jede Buchung mit `bestellung` (Shop, Nummer, Datum, Artikel, Warengruppe, Kategorie), `google` (Produkt, Art, Artikel, App, Abo, Bestellnummer, PayPal-Code, Zahlungsart, Zuordnung), `google_ohne_beleg`, `kategorie_hinweis` und – ab 1.20 – `paar` (die andere Buchung derselben PayPal-Zahlung: `rolle` `abbuchung`/`zahlung`, `id`, `konto`, `datum`, `name`, `grund` `google`/`paypal`/`haendler`, `herkunft` `finanzguru`/`erkannt`/`eigen`, `tage`, `beide_zaehlen`) sowie `umbuchung_eigen` (Umbuchung selbst festgelegt); ab 1.26 `einkauf` (Filter `mit` = Buchungen mit Kassenzettel, `teile` = die Teile) und je Buchung `einkauf` (Bon aus peBs Einkäufe: `id`, `haendler`, `datum`, `summe`, `karte`, `artikel`, `teile`, `eigen`, `grund`, `dok`) bzw. bei Teilen `bon_teil` (`von`, `nr`, `anzahl`, `bon`, `haendler`) – Teile nur mit `auswertung`, `kategorie` oder `ids`; ab 1.31 je Buchung `mandatsreferenz`, `glaeubiger_id` und `eref` (End-to-End-Referenz), nur wenn vorhanden – `mandat` bleibt Ja/Nein |
| `pebs_kontoauszuege.paypal_holen` | PayPal-Belege jetzt aus dem Postfach holen (`neu`: alle neu lesen; `warten`: bis zu 25 s warten) |
| `pebs_kontoauszuege.google_holen` | Google-Belege jetzt aus dem Postfach holen (`neu`: alle neu lesen; `warten`: bis zu 25 s auf das Ergebnis warten, sonst läuft der Abruf im Hintergrund weiter) – mit peBs Google Play: dort neue Mails holen lassen und die Belege übernehmen |
| `pebs_kontoauszuege.auszug` | Monatsauszug eines Kontos; ohne `konto` (ab 1.37) alle Konten in einer Liste – je Buchung `konto` und `stand` dieses Kontos, `ein`/`aus`/`saldo` ohne Umbuchungen (Anzahl und Summe in `umbuchungen`), `anfang`/`ende` leer |
| `pebs_kontoauszuege.vertrag` | Vertrag umbenennen, einordnen, ignorieren, als beendet (`beendet`) oder gekündigt markieren |
| `pebs_kontoauszuege.buchung` | Name (Überschrift), Kategorie oder Notiz einer Buchung; `name_alle` für die ganze Gegenpartei; `umbuchung`: `true`/`false` legt selbst fest, ob sie als Umbuchung zählt (z. B. eine als PayPal-Abbuchung erkannte Buchung doch mitzählen), leer = wieder automatisch |
| `pebs_kontoauszuege.belege` | Für andere peBs-Integrationen: Rechnung bzw. Beleg an Buchungen hängen oder lösen (`eintraege`: `buchung`, `quelle`, `id`, `titel`, `art`, `datum`, `betrag`, `hinweis`, `entfernen`) – nur Anzeige und Suche |
| `pebs_kontoauszuege.regel` | Kategorie-Regel für einen Text |
| `pebs_kontoauszuege.warengruppe` | Amazon & Co.: Warengruppe der Bestellliste → Kategorie (`warengruppe`, `kategorie` Haupt/Unter oder leer = keine; mit `stichwoerter` nur für Artikel mit einem dieser Wörter; `loeschen` = wieder die Vorgabe) |
| `pebs_kontoauszuege.umbenennen` | Eigener Name für alle Buchungen einer Gegenpartei (oder mit `loeschen` entfernen) |
| `pebs_kontoauszuege.antwort` | Hinweis erledigen, ignorieren, später – ab 1.33 sofort, ohne neue Auswertung |
| `pebs_kontoauszuege.eintrag_erledigt` | Für den peBs Assistenten (ab 1.33): Claude hakt einen Hinweis ab, wenn du in deiner Rückfrage sagst, dass er für dich erledigt ist – `ziel` (`hinweis:<Kennung>`), `auftrag`, `grund` (deine Antwort, als Notiz am Hinweis), `antwort`; offene Hinweise derselben Art mit genau demselben Titel gehen mit. Mit `rueckgaengig` und `ziele` wieder öffnen, solange sie noch so stehen. Antwort `{ok, text, ziele}` |
| `pebs_kontoauszuege.einstellungen` | Ansicht der Karte dauerhaft speichern, z. B. `pro_seite` (Einträge pro Seite, 5–500) |

Nach jedem Import feuert das Ereignis `pebs_kontoauszuege_import` (Dateien, Zahl der neuen Buchungen, Stand).

## Datenschutz

Die Buchungen bleiben lokal in Home Assistant (`.storage`, nur für Home Assistant lesbar). IBANs werden nicht
übernommen – nur eine Prüfsumme, um eigene Konten und Gegenparteien wiederzuerkennen. Die Integration liest nur
(WebDAV PROPFIND/GET) und speichert keine Zugangsdaten. Diagnose-Daten enthalten keine Buchungstexte oder Beträge.
Aus dem Postfach liest sie nur über den peBs Assistenten und nur Belege von Google Play und PayPal zu Zahlungen an
Google; gespeichert werden daraus nur die Angaben zum Kauf (ohne Mailadressen und Kontonummern) und welche Mails schon
gelesen sind.

## Haftungsausschluss

Keine Steuer-, Rechts- oder Finanzberatung. Die Erkennung arbeitet mit Mustern und kann sich irren – Belege und
Bescheide sind maßgeblich.
