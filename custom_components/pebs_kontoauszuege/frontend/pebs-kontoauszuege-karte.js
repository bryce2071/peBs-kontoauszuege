/*
 * peBs Kontoauszüge – Karte für Home Assistant
 *
 * type: custom:pebs-kontoauszuege-karte
 * titel: Kontoauszüge            # optional
 * tab: uebersicht                # optional: Start-Tab (uebersicht, buchungen, auszug, vertraege, kategorien,
 *                                #           analysen, pruefungen, steuer, import)
 *
 * Alle Daten kommen von der Integration „peBs Kontoauszüge“ (Dienste pebs_kontoauszuege.daten, .buchungen,
 * .auszug). Quelle: peBs (MIT-Lizenz)
 */
(() => {
  const TAG = "pebs-kontoauszuege-karte";
  const VERSION = "1.44.0";
  if (customElements.get(TAG)) return;
  const DOMAIN = "pebs_kontoauszuege";
  const HERKUNFT = "peBs Kontoauszüge";

  const GRUEN = "var(--success-color, #43a047)";
  const ROT = "var(--error-color, #e53935)";
  const ORANGE = "#ef6c00"; // dunkler als --warning-color, damit Beträge auf Weiß lesbar bleiben
  const BLAU = "#1e88e5";
  const GRAU = "var(--secondary-text-color, #777)";
  const FARBEN = ["#1e88e5", "#e53935", "#43a047", "#fb8c00", "#8e24aa", "#00acc1", "#fdd835", "#6d4c41", "#d81b60",
    "#3949ab", "#7cb342", "#5e35b1", "#00897b", "#f4511e", "#757575"];
  const TABS = [
    ["uebersicht", "Übersicht", "mdi:view-dashboard-outline"],
    ["buchungen", "Buchungen", "mdi:format-list-bulleted"],
    ["auszug", "Auszug", "mdi:file-document-outline"],
    ["vertraege", "Verträge", "mdi:file-sign"],
    ["kategorien", "Kategorien", "mdi:chart-donut"],
    ["analysen", "Analysen", "mdi:chart-box-outline"],
    ["pruefungen", "Prüfungen", "mdi:shield-check-outline"],
    ["steuer", "Steuer", "mdi:calculator-variant-outline"],
    ["import", "Import & Hilfe", "mdi:file-import-outline"],
  ];
  const STEUER_NAMEN = {
    handwerker: "Handwerkerleistungen", haushaltsnah: "Haushaltsnahe Dienstleistungen",
    kinderbetreuung: "Kinderbetreuung", spende: "Spenden", krankheit: "Krankheitskosten",
    kirchensteuer: "Kirchensteuer", versicherung: "Versicherungsbeiträge", kontofuehrung: "Bankentgelte",
  };
  const ZEITRAUM_NAMEN = { monat: "Laufender Monat", vormonat: "Vormonat", "12m": "12 Monate", jahr: "Dieses Jahr",
    vorjahr: "Vorjahr" };

  // ------------------------------------------------------------------ Hilfen
  const ok = (v) => typeof v === "number" && Number.isFinite(v);
  /* Verwendungszweck ohne technische Nummern (ab 1.42): { text, technik } – text „“ = es gibt keinen. Weggeworfen wird
     nichts: Zahlungsnummer von PayPal, Terminal- und Kartendaten der Kartenzahlung, wiederholte Referenz stehen in technik. */
  const zweckTeile = (b) => {
    let text = String(b?.zweck || "").replace(/\s+/g, " ").trim();
    const technik = [];
    const weg = (muster) => {
      text = text.replace(muster, (t) => {
        technik.push(t.trim());
        return " ";
      }).replace(/\s+/g, " ").trim();
    };
    if (/Ihr Einkauf bei/i.test(text)) weg(/^\d{8,}(?:\/[\w.]*)*[\s.,/]*/);
    weg(/(?<=\d{1,2}:\d{2}(?::\d{2})? Uhr) [\d/]{6,}.*$/);
    if (b?.eref && text !== b.eref && text.endsWith(` ${b.eref}`)) {
      technik.push(b.eref);
      text = text.slice(0, -b.eref.length).trim();
    }
    const rest = text.replace(/\bPP\.\d+\.PP\b/g, "").replace(/Ihr Einkauf bei\s*[.,/]*$/i, "");
    const leer = !/[\p{L}\d]/u.test(rest) || /^(not ?provided|nicht angegeben|keine angabe|keine|none)$/i.test(rest.trim());
    if (leer && text) technik.push(text);
    return { text: leer ? "" : text, technik: technik.join(" ") };
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const nf = {};
  const zahlF = (v, d = 0) => {
    if (!ok(v)) return "–";
    const k = String(d);
    nf[k] = nf[k] || new Intl.NumberFormat("de-DE", { minimumFractionDigits: d, maximumFractionDigits: d });
    return nf[k].format(v).replace("-", "−");
  };
  const eur = (v, d) => (ok(v) ? `${zahlF(v, d ?? (Math.abs(v) >= 1000 ? 0 : 2))} €` : "–");
  const eurVz = (v, d) => (ok(v) ? `${v > 0 ? "+" : v < 0 ? "−" : "±"}${eur(Math.abs(v), d)}` : "–");
  const eurK = (v) => (!ok(v) ? "–" : Math.abs(v) >= 10000 ? `${zahlF(v / 1000, 0)} T€` : Math.abs(v) >= 1000 ? `${zahlF(v / 1000, 1)} T€` : `${zahlF(v, 0)} €`);
  const pct = (v, d = 0) => (ok(v) ? `${zahlF(v * 100, d)} %` : "–");
  const datum = (iso) => (iso ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}` : "–");
  // Kurz ohne Jahr nur im laufenden Jahr: ein Datum ohne Jahr liest man als dieses Jahr (ab 1.36.1, vorher immer ohne)
  const datumK = (iso) => (!iso ? "–" : iso.slice(0, 4) === String(new Date().getFullYear()) ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}.` : datum(iso));
  // Tage unter einem Diagramm: alle aus diesem Jahr „TT.MM.“, sonst alle mit Jahr „TT.MM.JJ“ (ab 1.36.1)
  const tageAchse = (isos) => {
    const jahr = String(new Date().getFullYear());
    const mitJahr = isos.some((iso) => iso && iso.slice(0, 4) !== jahr);
    return isos.map((iso) => (iso ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${mitJahr ? iso.slice(2, 4) : ""}` : "–"));
  };
  // Rechnung bzw. Beleg, den eine andere peBs-Integration (peBs Assistent) einer Buchung zugeordnet hat
  const belegArt = (x) => (/rechnung|mahnung|zahlungserinnerung/i.test(x?.art || "") || !x?.art ? "Rechnung" : String(x.art));
  const belegText = (x) => [`${x.art || "Rechnung"} „${x.titel || "ohne Titel"}“`, x.datum ? `vom ${datum(x.datum)}` : "", ok(x.betrag) ? `über ${eur(x.betrag, 2)}` : "", x.hinweis ? `– ${x.hinweis}` : ""].filter(Boolean).join(" ");
  // Google-Belege aus dem Postfach (Google Play, PayPal): Art, Rhythmus, Symbol und wo man selbst nachsieht
  // Hinweise zu einem Vertrag, unter denen „Beendet“ steht (Dienst vertrag mit beendet: true) – Art → Text des Knopfs
  const BEENDEN_HINWEISE = { ausgeblieben: "Beendet", weg: "Beendet", wieder_gebucht: "Trotzdem beendet" };
  const GOOGLE_ART = { kauf: "Kauf", abo: "Abo abgeschlossen", verlaengerung: "Abo verlängert", probe_ende: "Probeabo beendet – erste Zahlung", aenderung: "Abo geändert (anteiliger Betrag)", familie: "Kauf eines Familienmitglieds", zahlung: "Zahlung", karte: "Zahlung mit der PayPal Card", rueckzahlung: "Erstattung" };
  const RHYTHMUS = { Woche: "wöchentlich", Monat: "monatlich", Quartal: "vierteljährlich", Jahr: "jährlich" };
  const googleYoutube = (g) => /youtube/i.test(`${g?.produkt || ""} ${g?.haendler || ""}`);
  const googleSymbol = (g) => (googleYoutube(g) ? "mdi:youtube" : g?.quelle === "play" || g?.haendler === "Google Play" ? "mdi:google-play" : "mdi:google");
  const googleKurz = (g) => (g.art === "rueckzahlung" ? "Erstattung" : g.art === "familie" ? `gekauft von ${g.kaeufer || "der Familie"}` : g.abo ? `Abo ${RHYTHMUS[g.abo] || g.abo}` : g.art === "kauf" ? "Kauf" : "");
  // [Text, Adresse]: Bestellverlauf und Abos bei Google Play bzw. YouTube, Google-Zahlungscenter, PayPal, die Mail selbst
  const googleLinks = (g, b) => {
    const links = [];
    const yt = googleYoutube(g);
    if (!g || g.quelle === "play" || g.haendler === "Google Play") links.push(["Google Play: Bestellverlauf", "https://play.google.com/store/account/orderhistory"]);
    if (!g || g.abo) links.push(yt ? ["YouTube: Käufe und Mitgliedschaften", "https://www.youtube.com/paid_memberships"] : ["Google Play: Abos", "https://play.google.com/store/account/subscriptions"]);
    links.push(["Google-Zahlungscenter", "https://payments.google.com/"]);
    if (g?.code || /paypal/i.test(`${b?.konto || ""} ${b?.zweck || ""}`) || /\bPP\.\d/.test(b?.zweck || "")) links.push(["PayPal: Aktivitäten", "https://www.paypal.com/myaccount/activities/"]);
    const such = g?.nr || g?.code;
    if (such) links.push(["Beleg im Postfach (Gmail)", `https://mail.google.com/mail/#search/${encodeURIComponent(`"${such}"`)}`]);
    return links;
  };
  const linkListe = (links) => links.map(([t, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(t)}</a>`).join(" · ");
  const MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
  const MONATE_L = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
  const monatK = (m) => (m ? `${MONATE[Number(m.slice(5, 7)) - 1]} ${m.slice(2, 4)}` : "–");
  const monatL = (m) => (m ? `${MONATE_L[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}` : "–");
  const zeit = (iso) => (iso ? `${datum(iso.slice(0, 10))} ${iso.slice(11, 16)}` : "–");
  const farbeFuer = (() => {
    const m = new Map();
    return (name) => {
      if (!m.has(name)) m.set(name, FARBEN[m.size % FARBEN.length]);
      return m.get(name);
    };
  })();
  const plusTage = (iso, n) => {
    const d = new Date(`${iso}T12:00:00`);
    d.setDate(d.getDate() + n);
    return d.toISOString().slice(0, 10);
  };
  // Zeitraum „eigen“ (aus einem Hinweis) als Text: ganzer Monat → „November 2026“, sonst „01.11.2026 – 15.11.2026“
  const zeitraumText = (von, bis) => {
    if (von && bis && von.slice(8) === "01" && von.slice(0, 7) === bis.slice(0, 7) && plusTage(bis, 1).slice(8) === "01") return monatL(von.slice(0, 7));
    if (von && bis) return von === bis ? datum(von) : `${datum(von)} – ${datum(bis)}`;
    return von ? `ab ${datum(von)}` : `bis ${datum(bis)}`;
  };
  // Heutiges Datum (Ortszeit) als JJJJ-MM-TT
  const heuteIso = () => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  };
  // Betrag aus einem Eingabefeld (ab 1.30): „49,90“, „1.234,56“, „49.9“, „−23,09 €“ → Zahl ohne Vorzeichen;
  // leer → null, nicht lesbar → NaN
  const betragLesen = (s) => {
    let t = String(s ?? "").replace(/[\s€]/g, "").replace(/^[+\-−]/, "");
    if (!t) return null;
    if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
    else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, ""); // 1.500 = tausendfünfhundert
    return /^(\d+(\.\d*)?|\.\d+)$/.test(t) ? Number(t) : NaN;
  };
  // Felder unter „Eigener Zeitraum“ (ab 1.30); Betrag, Abweichung und Empfänger suchen schon beim Tippen
  const EIGEN_FELDER = ["von", "bis", "betrag", "abweichung", "empfaenger"];
  const EIGEN_TIPPEN = ["betrag", "abweichung", "empfaenger"];
  const vz = (v) => (ok(v) ? (v > 0 ? "plus" : v < 0 ? "minus" : "") : "");
  // Farbe des Betrags einer Buchung (ab 1.21): Gutschrift grün, Abbuchung ab 100 € orange, ab 1.000 € rot
  const ABBUCHUNG_ORANGE = 100;
  const ABBUCHUNG_ROT = 1000;
  const betragFarbe = (v) => {
    if (!ok(v) || v === 0) return "";
    if (v > 0) return "plus";
    const cent = Math.round(-v * 100);
    return cent >= ABBUCHUNG_ROT * 100 ? "minus" : cent >= ABBUCHUNG_ORANGE * 100 ? "orange" : "";
  };
  // Anstehende Zahlung eines Vertrags (ab 1.22): Betrag ist ohne Vorzeichen, die Richtung steht in „richtung“
  const terminFarbe = (t) => (t && ok(t.betrag) ? betragFarbe(t.richtung === "einnahme" ? Math.abs(t.betrag) : -Math.abs(t.betrag)) : "");

  // ------------------------------------------------------------------ Diagramme (SVG, Tooltips über data-tip)
  function skala(min, max, n = 4) {
    if (!ok(min) || !ok(max)) return { lo: 0, hi: 1, ticks: [0, 1] };
    if (min === max) {
      const d = Math.abs(min) * 0.1 || 1;
      min -= d;
      max += d;
    }
    const roh = (max - min) / n;
    const mag = 10 ** Math.floor(Math.log10(roh));
    const norm = roh / mag;
    const step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
    const lo = Math.floor(min / step) * step;
    const hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Number(v.toFixed(8)));
    return { lo, hi, ticks };
  }

  /** Säulen: labels[], gruppen [{name, farbe, werte[]}], gestapelt, linie {name, farbe, werte[]} */
  function saeulen(o) {
    const B = Math.max(260, o.breite);
    const H = o.hoehe || 200;
    const n = o.labels.length;
    if (!n) return `<div class="leer">Noch keine Daten</div>`;
    const yFmt = o.yFmt || eurK;
    let min = 0;
    let max = 0;
    for (let i = 0; i < n; i++) {
      if (o.gestapelt) {
        let pos = 0;
        let neg = 0;
        for (const g of o.gruppen) {
          const v = g.werte[i] || 0;
          if (v >= 0) pos += v;
          else neg += v;
        }
        max = Math.max(max, pos);
        min = Math.min(min, neg);
      } else {
        for (const g of o.gruppen) {
          const v = g.werte[i];
          if (ok(v)) {
            max = Math.max(max, v);
            min = Math.min(min, v);
          }
        }
      }
      if (o.linie && ok(o.linie.werte[i])) {
        max = Math.max(max, o.linie.werte[i]);
        min = Math.min(min, o.linie.werte[i]);
      }
    }
    const sk = skala(min, max, H < 170 ? 3 : 4);
    const L = Math.max(36, Math.max(...sk.ticks.map((t) => yFmt(t).length)) * 6.2 + 8);
    const R = 6;
    const T = 8;
    const U = 20;
    const Y = (v) => T + (1 - (v - sk.lo) / (sk.hi - sk.lo)) * (H - T - U);
    const slot = (B - L - R) / n;
    const anzahl = o.gestapelt ? 1 : o.gruppen.length;
    const bw = Math.max(2, Math.min(34, (slot * 0.74) / anzahl));
    let s = `<svg class="dia" width="${B}" height="${H}" viewBox="0 0 ${B} ${H}">`;
    for (const t of sk.ticks) {
      s += `<line x1="${L}" x2="${B - R}" y1="${Y(t).toFixed(1)}" y2="${Y(t).toFixed(1)}" class="gitter"/>`;
      s += `<text x="${L - 5}" y="${(Y(t) + 3.5).toFixed(1)}" class="achse" text-anchor="end">${esc(yFmt(t))}</text>`;
    }
    s += `<line x1="${L}" x2="${B - R}" y1="${Y(0).toFixed(1)}" y2="${Y(0).toFixed(1)}" class="null"/>`;
    // Platz je Beschriftung: mindestens 44 px, längere (z. B. „29.01.25“) mehr, damit sie sich nicht überlappen (ab 1.36.1)
    const platz = Math.max(44, Math.max(...o.labels.map((l) => String(l).length)) * 5.8 + 6);
    const jedes = Math.max(1, Math.ceil(n / Math.max(1, Math.floor((B - L - R) / platz))));
    for (let i = 0; i < n; i++) {
      const x0 = L + slot * i + (slot - bw * anzahl) / 2;
      let pos = 0;
      let neg = 0;
      const tipZeilen = [];
      o.gruppen.forEach((g, gi) => {
        const v = g.werte[i];
        if (!ok(v) || v === 0) return;
        tipZeilen.push(`${g.name}: ${(o.tipFmt || eur)(v)}`);
        let y1;
        let y2;
        if (o.gestapelt) {
          if (v >= 0) {
            y1 = Y(pos + v);
            y2 = Y(pos);
            pos += v;
          } else {
            y1 = Y(neg);
            y2 = Y(neg + v);
            neg += v;
          }
        } else {
          y1 = Y(Math.max(v, 0));
          y2 = Y(Math.min(v, 0));
        }
        const x = o.gestapelt ? x0 : x0 + gi * bw;
        s += `<rect x="${x.toFixed(1)}" y="${y1.toFixed(1)}" width="${(bw - (o.gestapelt ? 0 : 1)).toFixed(1)}" height="${Math.max(1, y2 - y1).toFixed(1)}" rx="2" style="fill:${g.farbe}${o.blass && o.blass(i) ? ";opacity:.45" : ""}"/>`;
      });
      if (o.linie && ok(o.linie.werte[i])) tipZeilen.push(`${o.linie.name}: ${(o.tipFmt || eur)(o.linie.werte[i])}`);
      s += `<rect x="${(L + slot * i).toFixed(1)}" y="${T}" width="${slot.toFixed(1)}" height="${H - T - U}" fill="transparent" data-tip="${esc(`<b>${o.tipLabel ? o.tipLabel(i) : o.labels[i]}</b><br>${tipZeilen.join("<br>")}`)}"/>`;
      if (i % jedes === 0) s += `<text x="${(L + slot * i + slot / 2).toFixed(1)}" y="${H - 5}" class="achse" text-anchor="middle">${esc(o.labels[i])}</text>`;
    }
    if (o.linie) {
      let d = "";
      o.linie.werte.forEach((v, i) => {
        if (!ok(v)) return;
        d += `${d ? "L" : "M"}${(L + slot * i + slot / 2).toFixed(1)},${Y(v).toFixed(1)}`;
      });
      s += `<path d="${d}" fill="none" style="stroke:${o.linie.farbe};stroke-width:2;pointer-events:none"/>`;
      o.linie.werte.forEach((v, i) => {
        if (ok(v)) s += `<circle cx="${(L + slot * i + slot / 2).toFixed(1)}" cy="${Y(v).toFixed(1)}" r="2.6" style="fill:${o.linie.farbe};pointer-events:none"/>`;
      });
    }
    return `${s}</svg>`;
  }

  /** Linien über Datum: reihen [{name, farbe, punkte:[[iso, wert]], dicke, strich, flaeche}], hlinien [{v, farbe, text}] */
  function linien(o) {
    const B = Math.max(260, o.breite);
    const H = o.hoehe || 200;
    const alle = o.reihen.flatMap((r) => r.punkte.filter((p) => ok(p[1])));
    if (alle.length < 2) return `<div class="leer">Noch zu wenig Daten</div>`;
    const t = (iso) => new Date(`${iso.slice(0, 10)}T12:00:00`).getTime();
    let tmin = Infinity;
    let tmax = -Infinity;
    let vmin = Infinity;
    let vmax = -Infinity;
    for (const [d, v] of alle) {
      const x = t(d);
      tmin = Math.min(tmin, x);
      tmax = Math.max(tmax, x);
      vmin = Math.min(vmin, v);
      vmax = Math.max(vmax, v);
    }
    for (const h of o.hlinien || []) {
      if (ok(h.v)) {
        vmin = Math.min(vmin, h.v);
        vmax = Math.max(vmax, h.v);
      }
    }
    if (o.abNull) vmin = Math.min(0, vmin);
    if (tmax <= tmin) tmax = tmin + 1;
    const yFmt = o.yFmt || eurK;
    const sk = skala(vmin, vmax, H < 170 ? 3 : 4);
    const L = Math.max(36, Math.max(...sk.ticks.map((x) => yFmt(x).length)) * 6.2 + 8);
    const R = 8;
    const T = 8;
    const U = 20;
    const X = (x) => L + ((x - tmin) / (tmax - tmin)) * (B - L - R);
    const Y = (v) => T + (1 - (v - sk.lo) / (sk.hi - sk.lo)) * (H - T - U);
    let s = `<svg class="dia" width="${B}" height="${H}" viewBox="0 0 ${B} ${H}">`;
    for (const v of sk.ticks) {
      s += `<line x1="${L}" x2="${B - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" class="gitter"/>`;
      s += `<text x="${L - 5}" y="${(Y(v) + 3.5).toFixed(1)}" class="achse" text-anchor="end">${esc(yFmt(v))}</text>`;
    }
    if (sk.lo < 0 && sk.hi > 0) s += `<line x1="${L}" x2="${B - R}" y1="${Y(0).toFixed(1)}" y2="${Y(0).toFixed(1)}" class="null"/>`;
    const nX = Math.max(2, Math.min(6, Math.floor((B - L - R) / 80)));
    const spanne = tmax - tmin;
    // Tage mit Jahr, sobald ein Teil nicht in diesem Jahr liegt (z. B. Prognose über Neujahr) – ab 1.36.1
    const jahrJetzt = new Date().getFullYear();
    const mitJahr = new Date(tmin).getFullYear() !== jahrJetzt || new Date(tmax).getFullYear() !== jahrJetzt;
    for (let i = 0; i <= nX; i++) {
      const x = tmin + (spanne * i) / nX;
      const d = new Date(x);
      const txt = spanne > 120 * 864e5 ? `${MONATE[d.getMonth()]} ${String(d.getFullYear()).slice(2)}` : `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${mitJahr ? String(d.getFullYear()).slice(2) : ""}`;
      s += `<text x="${X(x).toFixed(1)}" y="${H - 5}" class="achse" text-anchor="${i === 0 ? "start" : i === nX ? "end" : "middle"}">${txt}</text>`;
    }
    for (const h of o.hlinien || []) {
      if (!ok(h.v)) continue;
      s += `<line x1="${L}" x2="${B - R}" y1="${Y(h.v).toFixed(1)}" y2="${Y(h.v).toFixed(1)}" style="stroke:${h.farbe};stroke-width:1.3;stroke-dasharray:5 4"/>`;
      if (h.text) s += `<text x="${B - R - 3}" y="${(Y(h.v) - 4).toFixed(1)}" class="hlabel" text-anchor="end" style="fill:${h.farbe}">${esc(h.text)}</text>`;
    }
    for (const r of o.reihen) {
      const p = r.punkte.filter((q) => ok(q[1]));
      if (p.length < 1) continue;
      const d = p.map((q, i) => `${i ? "L" : "M"}${X(t(q[0])).toFixed(1)},${Y(q[1]).toFixed(1)}`).join("");
      if (r.flaeche) {
        const basis = Y(Math.max(sk.lo, 0));
        s += `<path d="${d}L${X(t(p[p.length - 1][0])).toFixed(1)},${basis.toFixed(1)}L${X(t(p[0][0])).toFixed(1)},${basis.toFixed(1)}Z" style="fill:${r.farbe};opacity:.12"/>`;
      }
      s += `<path d="${d}" fill="none" style="stroke:${r.farbe};stroke-width:${r.dicke || 2}${r.strich ? `;stroke-dasharray:${r.strich}` : ""}"/>`;
    }
    for (const m of o.marker || []) {
      if (!ok(m.v)) continue;
      s += `<circle cx="${X(t(m.d)).toFixed(1)}" cy="${Y(m.v).toFixed(1)}" r="4.5" style="fill:${m.farbe || ROT};stroke:var(--card-background-color,#fff);stroke-width:1.5" data-tip="${esc(m.tip || "")}"/>`;
    }
    // Tooltip-Streifen entlang der ersten Reihe
    const basis = o.reihen[0].punkte.filter((q) => ok(q[1]));
    const schritt = Math.max(1, Math.ceil(basis.length / 140));
    for (let i = 0; i < basis.length; i += schritt) {
      const x = X(t(basis[i][0]));
      const xn = i + schritt < basis.length ? X(t(basis[i + schritt][0])) : B - R;
      const xv = i > 0 ? X(t(basis[Math.max(0, i - schritt)][0])) : L;
      const links = (xv + x) / 2;
      const rechts = (x + xn) / 2;
      const zeilen = o.reihen
        .map((r) => {
          const p = r.punkte.find((q) => q[0] === basis[i][0]);
          return p && ok(p[1]) ? `<i style="background:${r.farbe}"></i>${esc(r.name)}: ${(o.tipFmt || eur)(p[1])}` : "";
        })
        .filter(Boolean)
        .join("<br>");
      s += `<rect x="${(i === 0 ? L : links).toFixed(1)}" y="${T}" width="${Math.max(1, rechts - (i === 0 ? L : links)).toFixed(1)}" height="${H - T - U}" fill="transparent" data-tip="${esc(`<b>${datum(basis[i][0])}</b><br>${zeilen}`)}"/>`;
    }
    return `${s}</svg>`;
  }

  /** Ring: teile [{label, wert, farbe}] */
  function ring(teile, groesse, oben, unten) {
    const S = groesse;
    const r = S / 2 - 4;
    const dicke = Math.max(14, S * 0.17);
    const summe = teile.reduce((a, x) => a + Math.max(0, x.wert), 0);
    const rr = r - dicke / 2;
    let s = `<svg class="ring" width="${S}" height="${S}" viewBox="0 0 ${S} ${S}"><circle cx="${S / 2}" cy="${S / 2}" r="${rr}" fill="none" style="stroke:var(--divider-color)" stroke-width="${dicke}"/>`;
    let start = -Math.PI / 2;
    for (const x of teile) {
      if (!(x.wert > 0) || !(summe > 0)) continue;
      const anteil = x.wert / summe;
      const ende = start + anteil * 2 * Math.PI;
      const tip = esc(`<b>${esc(x.label)}</b><br>${eur(x.wert)} · ${pct(anteil)}`);
      if (anteil > 0.999) {
        s += `<circle cx="${S / 2}" cy="${S / 2}" r="${rr}" fill="none" style="stroke:${x.farbe}" stroke-width="${dicke}" data-tip="${tip}"/>`;
      } else {
        const x1 = S / 2 + rr * Math.cos(start);
        const y1 = S / 2 + rr * Math.sin(start);
        const x2 = S / 2 + rr * Math.cos(ende - 0.012);
        const y2 = S / 2 + rr * Math.sin(ende - 0.012);
        s += `<path d="M${x1.toFixed(2)},${y1.toFixed(2)}A${rr},${rr} 0 ${ende - start > Math.PI ? 1 : 0} 1 ${x2.toFixed(2)},${y2.toFixed(2)}" fill="none" style="stroke:${x.farbe}" stroke-width="${dicke}" data-tip="${tip}"/>`;
      }
      start = ende;
    }
    s += `<text x="${S / 2}" y="${S / 2 - 1}" text-anchor="middle" class="ringGross">${esc(oben)}</text><text x="${S / 2}" y="${S / 2 + 15}" text-anchor="middle" class="ringKlein">${esc(unten)}</text></svg>`;
    return s;
  }

  /** Waagrechte Balken als HTML: [{label, wert, farbe, text, tip, klick}] */
  function hbalken(liste, opt = {}) {
    if (!liste.length) return `<div class="leer">Keine Daten</div>`;
    const max = Math.max(...liste.map((x) => Math.abs(x.wert || 0)), 1e-9);
    return `<div class="hb">${liste
      .map(
        (x) => `<div class="hbz${x.klick ? " klickbar" : ""}" ${x.klick ? `data-aktion="${esc(x.klick)}"` : ""} data-tip="${esc(x.tip || `<b>${esc(x.label)}</b><br>${eur(x.wert)}`)}">
          <div class="hbl">${esc(x.label)}</div>
          <div class="hbb"><div style="width:${((Math.abs(x.wert || 0) / max) * 100).toFixed(1)}%;background:${x.farbe || BLAU}"></div></div>
          <div class="hbw">${x.text ?? (opt.fmt || eur)(x.wert)}</div></div>`
      )
      .join("")}</div>`;
  }

  /** Kalender-Ansicht der Ausgaben je Tag (Wochen als Spalten) */
  function kalender(tage, von, bis, breite) {
    const werte = new Map(tage);
    const start = new Date(`${von}T12:00:00`);
    start.setDate(start.getDate() - ((start.getDay() + 6) % 7));
    const ende = new Date(`${bis}T12:00:00`);
    const wochen = Math.ceil((ende - start) / (7 * 864e5)) + 1;
    const z = Math.max(6, Math.min(14, Math.floor((breite - 30) / wochen) - 2));
    const max = Math.max(...tage.map((x) => x[1]), 1);
    const W = 26 + wochen * (z + 2);
    const H = 16 + 7 * (z + 2);
    let s = `<svg class="dia" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`;
    ["Mo", "", "Mi", "", "Fr", "", "So"].forEach((t, i) => {
      if (t) s += `<text x="0" y="${16 + i * (z + 2) + z - 2}" class="achse">${t}</text>`;
    });
    const d = new Date(start);
    let letzterMonat = -1;
    for (let w = 0; w < wochen; w++) {
      for (let wt = 0; wt < 7; wt++) {
        const iso = d.toISOString().slice(0, 10);
        if (iso >= von && iso <= bis) {
          const v = werte.get(iso) || 0;
          const st = v > 0 ? 0.15 + 0.85 * Math.sqrt(v / max) : 0;
          s += `<rect x="${26 + w * (z + 2)}" y="${16 + wt * (z + 2)}" width="${z}" height="${z}" rx="2" style="fill:${v > 0 ? `rgba(229,57,53,${st.toFixed(2)})` : "var(--divider-color)"}" data-tip="${esc(`<b>${datum(iso)}</b><br>${v > 0 ? eur(v) : "keine Ausgaben"}`)}"/>`;
          if (wt === 0 && d.getMonth() !== letzterMonat) {
            letzterMonat = d.getMonth();
            // Geht der Kalender über Neujahr, trägt der Januar das Jahr (ab 1.36.1)
            const jahrDran = letzterMonat === 0 && String(von).slice(0, 4) !== String(bis).slice(0, 4);
            s += `<text x="${26 + w * (z + 2)}" y="10" class="achse">${MONATE[letzterMonat]}${jahrDran ? ` ${String(d.getFullYear()).slice(2)}` : ""}</text>`;
          }
        }
        d.setDate(d.getDate() + 1);
      }
    }
    return `${s}</svg>`;
  }

  function spark(punkte, farbe = BLAU, B = 90, H = 24) {
    const w = punkte.map((p) => p[1]).filter(ok);
    if (w.length < 2) return "";
    const min = Math.min(...w);
    const max = Math.max(...w);
    const X = (i) => 2 + (i / (w.length - 1)) * (B - 4);
    const Y = (v) => (max === min ? H / 2 : 2 + (1 - (v - min) / (max - min)) * (H - 4));
    return `<svg width="${B}" height="${H}" class="spark"><path d="${w.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join("")}" fill="none" style="stroke:${farbe};stroke-width:1.6"/></svg>`;
  }

  // ------------------------------------------------------------------ Stil
  const STIL = `
    :host { display:block; }
    ha-card { overflow:hidden; position:relative; }
    .kopf { display:flex; align-items:center; gap:10px; padding:14px 16px 4px; }
    .kopf .t { font-size:1.2rem; font-weight:600; flex:1; }
    .kopf .stand { font-size:.8rem; color:var(--secondary-text-color); text-align:right; }
    .tabs { display:flex; gap:4px; overflow-x:auto; padding:6px 12px 8px; scrollbar-width:none; border-bottom:1px solid var(--divider-color); }
    .tabs::-webkit-scrollbar { display:none; }
    .tabs button { flex:none; display:flex; align-items:center; gap:5px; border:0; background:transparent; color:var(--secondary-text-color); padding:7px 10px; border-radius:18px; cursor:pointer; font:inherit; font-size:.88rem; }
    .tabs button.an { background:var(--primary-color); color:var(--text-primary-color, #fff); }
    .tabs ha-icon { --mdc-icon-size:18px; }
    .tabs .zahl { background:${ROT}; color:#fff; border-radius:9px; font-size:.7rem; padding:0 5px; }
    .inhalt { padding:12px 16px 16px; }
    .kpis { display:grid; grid-template-columns:repeat(auto-fill, minmax(min(150px, 46%), 1fr)); gap:8px; margin-bottom:12px; }
    .kpi { background:var(--secondary-background-color, rgba(127,127,127,.08)); border-radius:12px; padding:9px 11px; min-width:0; }
    .kpi .l { font-size:.76rem; color:var(--secondary-text-color); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; display:flex; gap:4px; align-items:center; }
    .kpi .l ha-icon { --mdc-icon-size:15px; color:var(--primary-color); }
    .kpi .w { font-size:1.15rem; font-weight:700; margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-variant-numeric:tabular-nums; }
    .kpi .s { font-size:.75rem; color:var(--secondary-text-color); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
    .plus { color:${GRUEN}; } .minus { color:${ROT}; }
    h3 { font-size:.98rem; margin:18px 0 6px; display:flex; align-items:center; gap:6px; }
    h3 .r { margin-left:auto; font-size:.8rem; font-weight:400; color:var(--secondary-text-color); }
    .box { background:var(--secondary-background-color, rgba(127,127,127,.06)); border-radius:12px; padding:10px 12px; margin:8px 0; }
    .grid2 { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(320px, 100%), 1fr)); gap:12px; }
    .dia text.achse, .dia .achse { font-size:10px; fill:var(--secondary-text-color); }
    .dia .gitter { stroke:var(--divider-color); stroke-width:1; }
    .dia .null { stroke:var(--secondary-text-color); stroke-width:1; opacity:.5; }
    .dia .hlabel { font-size:10px; font-weight:600; }
    .ring .ringGross { font-size:14px; font-weight:700; fill:var(--primary-text-color); }
    .ring .ringKlein { font-size:10px; fill:var(--secondary-text-color); }
    .chart { width:100%; overflow:hidden; }
    .leg { display:flex; flex-wrap:wrap; gap:4px 12px; font-size:.78rem; color:var(--secondary-text-color); margin:4px 0; }
    .leg i, .tip i, .pebs-mk-inhalt i { display:inline-block; width:9px; height:9px; border-radius:2px; margin-right:4px; vertical-align:middle; }
    .ringbox { display:flex; gap:14px; align-items:center; flex-wrap:wrap; }
    .ringbox .liste { flex:1; min-width:200px; }
    .hb { display:flex; flex-direction:column; gap:5px; }
    .hbz { display:grid; grid-template-columns:minmax(80px, 34%) 1fr auto; gap:8px; align-items:center; font-size:.84rem; }
    .hbz.klickbar { cursor:pointer; }
    .hbl { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .hbb { background:var(--divider-color); border-radius:4px; height:10px; overflow:hidden; }
    .hbb div { height:100%; border-radius:4px; }
    .hbw { font-variant-numeric:tabular-nums; text-align:right; white-space:nowrap; }
    .zeile { display:grid; grid-template-columns:1fr auto; gap:2px 10px; padding:8px 2px; border-bottom:1px solid var(--divider-color); align-items:center; }
    .zeile.klickbar { cursor:pointer; }
    .zeile .n { font-weight:600; font-size:.9rem; overflow:hidden; text-overflow:ellipsis; }
    .zeile .u { font-size:.78rem; color:var(--secondary-text-color); overflow:hidden; text-overflow:ellipsis; }
    .zeile .b { text-align:right; font-weight:600; font-variant-numeric:tabular-nums; white-space:nowrap; }
    .zeile .b.orange, .kpi .w.orange { color:${ORANGE}; }
    .zeile.umb { background:rgba(127,127,127,.10); margin:0 -6px; padding-left:8px; padding-right:8px; }
    .zeile.umb > :not(.det) { opacity:.6; }
    .zeile .b.umbb { color:var(--secondary-text-color); font-weight:500; }
    .umbleiste { display:flex; align-items:center; gap:8px; width:100%; margin:8px 0 2px; padding:7px 10px; border:0; border-radius:10px; cursor:pointer;
      font:inherit; font-size:.84rem; text-align:left; background:rgba(127,127,127,.10); color:var(--secondary-text-color); }
    .umbleiste:hover { background:rgba(127,127,127,.16); }
    .umbleiste ha-icon { --mdc-icon-size:18px; flex:none; }
    .umbleiste .t { flex:1; min-width:0; }
    .umbleiste .r { display:flex; align-items:center; gap:2px; color:var(--primary-color); font-weight:500; white-space:nowrap; }
    .zeile .bu { text-align:right; font-size:.76rem; color:var(--secondary-text-color); white-space:nowrap; }
    .zeile .u.zt { display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; white-space:normal; word-break:break-word; margin-top:1px; }
    .zeile .u.zt.ganz { display:block; }
    .zeile .u.bankt { font-size:.72rem; display:-webkit-box; -webkit-line-clamp:1; -webkit-box-orient:vertical; overflow:hidden; white-space:normal; word-break:break-all; }
    .zeile .u.bankt.ganz { display:block; word-break:break-word; }
    .zeile .u.zt, .h-details .h-text { font-size:.84rem; font-weight:500; color:var(--info-color, #039be5); color:color-mix(in srgb, var(--info-color, #039be5) 70%, var(--primary-text-color, #212121)); }
    .zeile .u.zt.fehlt, .h-details .h-text.fehlt { color:${ROT}; }
    .zeile .u .technik, .h-details .technik { font-size:.72rem; font-weight:400; color:var(--secondary-text-color); }
    .zeile .u.emp { margin-top:2px; } .zeile .u.emp b { font-size:.86rem; font-weight:700; color:var(--primary-text-color); }
    .zeile .det .sepa { word-break:break-word; }
    .zeile .det { grid-column:1/-1; font-size:.82rem; background:var(--secondary-background-color, rgba(127,127,127,.06)); border-radius:10px; padding:8px 10px; margin-top:4px; cursor:default; }
    /* Home Assistant sperrt im Dashboard das Markieren (hui-root: user-select:none) – Texte der Karte wieder markierbar */
    ha-card { -webkit-user-select:text; user-select:text; -webkit-touch-callout:default; }
    .tabs, button, select, label, summary, .chips, .seiten, .tip { -webkit-user-select:none; user-select:none; }
    .zeile .n ha-icon.eigen { --mdc-icon-size:14px; color:var(--secondary-text-color); margin-left:4px; vertical-align:-2px; }
    button.kopie { flex:none; border:0; background:transparent; color:var(--secondary-text-color); padding:2px 4px; margin:-2px 0; border-radius:8px; cursor:pointer; line-height:0; }
    button.kopie ha-icon { --mdc-icon-size:18px; }
    button.kopie:hover { color:var(--primary-color); }
    .knoepfe button ha-icon { --mdc-icon-size:15px; vertical-align:-3px; }
    .knoepfe button.kopiert, button.kopie.kopiert { color:${GRUEN}; }
    label.haken { display:block; margin:4px 0; }
    .marke { display:inline-block; font-size:.68rem; font-weight:600; padding:1px 6px; border-radius:8px; margin-left:4px; vertical-align:middle; background:rgba(30,136,229,.15); color:${BLAU}; }
    .marke.konto { background:var(--primary-color); color:var(--text-primary-color, #fff); }
    .marke.rot { background:rgba(229,57,53,.15); color:${ROT}; } .marke.gruen { background:rgba(67,160,71,.15); color:${GRUEN}; }
    .marke.grau { background:rgba(127,127,127,.15); color:var(--secondary-text-color); } .marke.orange { background:rgba(251,140,0,.15); color:#fb8c00; }
    .u.best { display:flex; align-items:center; gap:4px; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
    .u.best ha-icon, .bestellung ha-icon, .hinweis-kat ha-icon, .bestellbox .n ha-icon { --mdc-icon-size:14px; vertical-align:-2px; flex:none; }
    .bestellung { margin:6px 0; padding:6px 8px; border-left:3px solid ${BLAU}; border-radius:6px; background:rgba(30,136,229,.06); }
    .bestellung ul { margin:4px 0 4px 18px; padding:0; }
    .bestellung table.teile { width:auto; margin:4px 0; font-size:.85rem; } .bestellung table.teile td { padding:1px 10px 1px 0; }
    .bestellung table.teile td.r { text-align:right; } .bestellung .rot { color:${ROT}; }
    .bestellbox { padding:0 10px; } .bestellbox h4 { margin:12px 0 4px; font-size:.86rem; }
    .u.best.grau { font-style:italic; opacity:.85; }
    .googlebox { border-left-color:#34a853; background:rgba(52,168,83,.07); }
    .paarbox { border-left-color:#8e24aa; background:rgba(142,36,170,.06); } .paarbox .knoepfe button { font-size:.75rem; padding:2px 9px; }
    .googlebox ul { margin:4px 0 4px 18px; padding:0; } .googlebox a, .googlelinks a { color:var(--primary-color); }
    .googlebox button.kopie { margin:-4px 0 -4px 2px; vertical-align:middle; }
    .googletab tr.klickbar { cursor:pointer; } .googletab ha-icon { --mdc-icon-size:14px; vertical-align:-2px; }
    .wgzeile .u { white-space:normal; } .wgregel { margin-top:2px; } .wgregel button.k { padding:1px 8px; font-size:.72rem; }
    .wgfeld { display:flex; gap:4px; align-items:center; flex-wrap:wrap; justify-content:flex-end; }
    .wgfeld input { font:inherit; font-size:.82rem; padding:5px 8px; border-radius:10px; border:1px solid var(--divider-color); background:var(--card-background-color); color:var(--primary-text-color); width:min(240px, 52vw); box-sizing:border-box; }
    .beleg { display:flex; gap:8px; align-items:flex-start; margin:6px 0; padding:6px 8px; border-radius:8px; background:rgba(67,160,71,.08); font-size:.85rem; }
    .beleg ha-icon { --mdc-icon-size:18px; color:${GRUEN}; flex:none; margin-top:1px; }
    .beleg a { color:var(--primary-color); } .beleg .klein { margin-top:2px; }
    button.link { background:none; border:none; padding:0; font:inherit; color:var(--primary-color); cursor:pointer; text-decoration:underline; }
    .hinweis { border-left:4px solid ${BLAU}; padding:8px 10px; margin:8px 0; border-radius:8px; background:var(--secondary-background-color, rgba(127,127,127,.06)); }
    .hinweis.hoch { border-color:${ROT}; } .hinweis.mittel { border-color:#fb8c00; } .hinweis.zu { opacity:.55; }
    .g-zahl { display: inline-flex; align-items: center; justify-content: center; box-sizing: border-box; min-width: 20px; height: 20px; padding: 0 6px; border-radius: 10px; font-size: 12px; font-weight: 600; line-height: 1; letter-spacing: 0; flex: none; background: var(--accent-color, #ff9800); color: var(--text-accent-color, #fff); }
      .g-zahl.grau { background: color-mix(in srgb, var(--secondary-text-color, #727272) 20%, transparent); color: var(--primary-text-color, #212121); }
      .g-summe { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; margin: 10px 0; font-size: 14px; } .g-gesamt { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; } .g-plus { color: var(--secondary-text-color); }
      .g-chip { display: inline-flex; align-items: center; gap: 6px; font: inherit; font-size: 13px; cursor: pointer; color: var(--primary-text-color); background: color-mix(in srgb, var(--f, var(--primary-color)) 13%, var(--card-background-color, #fff)); border: 1px solid color-mix(in srgb, var(--f, var(--primary-color)) 40%, transparent); border-radius: 18px; padding: 5px 10px; }
      .g-chip ha-icon { --mdc-icon-size: 18px; color: var(--f, var(--primary-color)); }
      .g-bereich { background: color-mix(in srgb, var(--f, var(--primary-color)) 13%, var(--card-background-color, #fff)); border: 1px solid color-mix(in srgb, var(--f, var(--primary-color)) 40%, transparent); border-left: 6px solid var(--f, var(--primary-color)); border-radius: 12px; padding: 10px 12px; margin: 18px 0; }
      .g-bereich > h3, .g-bereich > h4 { display: flex; align-items: center; gap: 8px; font-size: 16px; margin: 0 0 8px; } .g-bereich > h3 ha-icon, .g-bereich > h4 ha-icon { --mdc-icon-size: 21px; color: var(--f, var(--primary-color)); flex: none; }
    .g-bereich > .hinweis { background:var(--card-background-color, #fff); }
    .hinweis .ht { font-weight:600; font-size:.9rem; }
    .hinweis .hx { font-size:.84rem; margin:3px 0; }
    .h-details { margin:6px 0 0; font-size:.84rem; }
    .h-details .h-dkopf { display:flex; align-items:flex-start; gap:6px; padding:5px 8px; border-radius:8px; cursor:pointer; border:1px solid var(--divider-color); background:var(--card-background-color); }
    .h-details .h-dkopf ha-icon { --mdc-icon-size:18px; flex:none; color:var(--primary-color); }
    .h-details .h-dkopf span { flex:1; min-width:0; overflow-wrap:anywhere; }
    .h-details .h-dinhalt { margin:6px 0 0 10px; padding-left:10px; border-left:2px solid var(--divider-color); display:flex; flex-direction:column; gap:6px; }
    .h-details .h-fakten { display:grid; grid-template-columns:minmax(110px, max-content) 1fr; gap:3px 10px; }
    .h-details .h-fakten > div:nth-child(odd) { color:var(--secondary-text-color); }
    .h-details .h-fakten > div { overflow-wrap:anywhere; }
    .h-details .h-buchung { padding:5px 0; border-top:1px dashed var(--divider-color); }
    .h-details .h-buchung .h-text { overflow-wrap:anywhere; margin:2px 0; }
    .h-details .h-buchung .warn { color:#fb8c00; }
    @media (max-width: 520px) { .h-details .h-fakten { grid-template-columns:1fr; } .h-details .h-fakten > div:nth-child(odd) { margin-top:4px; } }
    .knoepfe { display:flex; gap:6px; flex-wrap:wrap; margin-top:4px; }
    button.k, .knoepfe button { font:inherit; font-size:.8rem; border:1px solid var(--divider-color); background:var(--card-background-color); color:var(--primary-text-color); border-radius:14px; padding:4px 10px; cursor:pointer; }
    button.k.haupt { background:var(--primary-color); color:var(--text-primary-color, #fff); border-color:var(--primary-color); }
    .filter { display:grid; grid-template-columns:repeat(auto-fill, minmax(min(150px, 46%), 1fr)); gap:6px; margin-bottom:8px; }
    .filter input, .filter select, .feld input, .feld select, .feld textarea { font:inherit; font-size:.86rem; padding:7px 9px; border-radius:10px; border:1px solid var(--divider-color); background:var(--card-background-color); color:var(--primary-text-color); width:100%; box-sizing:border-box; }
    .suche { grid-column:1/-1; }
    .eigen { margin:0 0 8px; padding:8px 10px; }
    .eigenfelder { display:flex; flex-wrap:wrap; gap:6px 8px; }
    .eigenfelder > div { flex:1 1 140px; min-width:0; }
    .eigenfelder > div.breit { flex:3 1 220px; }
    .eigenfelder label { font-size:.74rem; color:var(--secondary-text-color); display:block; margin-bottom:2px; }
    .eigen input { font:inherit; font-size:.86rem; padding:7px 9px; min-height:36px; border-radius:10px; border:1px solid var(--divider-color); background:var(--card-background-color); color:var(--primary-text-color); width:100%; box-sizing:border-box; }
    .eigen input.falsch { border-color:${ROT}; }
    .eigeninfo { margin-top:6px; }
    .feld { display:grid; grid-template-columns:repeat(auto-fill, minmax(min(180px, 100%), 1fr)); gap:6px; margin:6px 0; }
    .feld label { font-size:.74rem; color:var(--secondary-text-color); display:block; margin-bottom:2px; }
    .chips { display:flex; gap:5px; flex-wrap:wrap; margin:6px 0; }
    .chips button { font:inherit; font-size:.78rem; border:1px solid var(--divider-color); background:transparent; color:var(--primary-text-color); border-radius:14px; padding:3px 10px; cursor:pointer; }
    .chips button.an { background:var(--primary-color); border-color:var(--primary-color); color:var(--text-primary-color, #fff); }
    table { width:100%; border-collapse:collapse; font-size:.84rem; }
    th, td { padding:6px 4px; border-bottom:1px solid var(--divider-color); text-align:left; vertical-align:top; }
    th { font-size:.74rem; color:var(--secondary-text-color); font-weight:600; }
    td.z, th.z { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
    .klein { font-size:.78rem; color:var(--secondary-text-color); }
    .leer { color:var(--secondary-text-color); font-size:.86rem; padding:10px 0; text-align:center; }
    .ablage { border:2px dashed var(--primary-color); border-radius:12px; padding:10px 12px; margin:8px 0; }
    .ablage .pfad { font-weight:700; font-size:1rem; margin:4px 0; word-break:break-word; }
    .tip { position:absolute; z-index:5; pointer-events:none; background:var(--card-background-color, #fff); color:var(--primary-text-color); border:1px solid var(--divider-color); border-radius:8px; padding:6px 8px; font-size:.78rem; box-shadow:0 2px 8px rgba(0,0,0,.18); max-width:260px; display:none; }
    .seiten { display:flex; flex-wrap:wrap; gap:6px; align-items:center; justify-content:center; margin:8px 0; font-size:.84rem; }
    .seiten .k ha-icon { --mdc-icon-size:16px; vertical-align:-3px; }
    .proseite { display:inline-flex; align-items:center; gap:6px; }
    .proseite select { font:inherit; font-size:.84rem; padding:4px 8px; border-radius:10px; border:1px solid var(--divider-color); background:var(--card-background-color); color:var(--primary-text-color); }
    .seiten .gespeichert { color:${GRUEN}; font-weight:600; }
    .lade { padding:24px; text-align:center; color:var(--secondary-text-color); }
    .fehler { padding:16px; color:${ROT}; }
    a { color:var(--primary-color); }
    details.pebs-hilfe { border:1px dashed var(--divider-color); border-radius:10px; padding:6px 10px; margin:6px 0 8px; }
    details.pebs-hilfe > summary { cursor:pointer; list-style:none; display:flex; gap:6px; align-items:center; color:var(--primary-color); font-size:.86rem; font-weight:500; }
    details.pebs-hilfe > summary::-webkit-details-marker { display:none; }
    details.pebs-hilfe > summary ha-icon { --mdc-icon-size:18px; flex:none; }
    details.pebs-hilfe .pebs-hilfe-pfeil { margin-left:auto; transition:transform .2s; }
    details.pebs-hilfe[open] .pebs-hilfe-pfeil { transform:rotate(180deg); }
    .pebs-hilfe-text { font-size:.84rem; line-height:1.45; padding-top:6px; color:var(--primary-text-color); }
    .pebs-hilfe-text ul { margin:0; padding-left:18px; display:flex; flex-direction:column; gap:5px; }
    .pebs-hilfe-text li > ul { margin-top:4px; gap:3px; }
    .pebs-hilfe-text p { margin:6px 0 0; } .pebs-hilfe-text b { font-weight:600; }
  `;

  const PRO_SEITE_AUSWAHL = [10, 25, 50, 100, 200, 500];
  const PRO_SEITE_STANDARD = 50;

  // ------------------------------------------------------------------ Position halten (gleich in allen peBs-Karten)
  // Was man antippt, bleibt beim Neuzeichnen der Karte genau an seiner Stelle auf dem Bildschirm – auch wenn sie kurz
  // nachlädt (solange hält die Karte ihre Höhe). Verschwindet es (z. B. ein erledigter Eintrag), rückt das Nächste an
  // seine Stelle. Zeichnet die Karte ohne Tippen neu (neue Daten), bleibt stehen, was oben im Bild ist. Rollt man selbst
  // (Wischen, Mausrad, Tasten), tippt man außerhalb der Karte oder ändert sich die Größe des Bildes (Tastatur auf dem
  // Handy), hält der Baustein nichts mehr fest; Elemente in einem Fenster über der Seite hält er nie. Von selbst rollt
  // eine Karte nie mehr ganz nach oben: PebsPosition.zeigen(el) bringt Aufgeklapptes nur so weit ins Bild, dass sein
  // Anfang zu sehen ist ({ ganz: true }: das ganze Element, wenn es passt); nur Sprünge aus einer anderen Karte dürfen
  // mit { oben: true } an den oberen Rand. Erkannt werden Elemente am Merkmal (data-…, id, name, for, href; sonst Tag und
  // Klassen) und ihrer Nummer darunter – so übersteht der Halt das Neuzeichnen (innerHTML).
  // Einbinden: PebsPosition.anbinden(this.shadowRoot) direkt nach attachShadow; mehrfaches Anbinden schadet nicht.
  class PebsPosition {
    static anbinden(wurzel) {
      if (!wurzel || typeof MutationObserver === "undefined" || typeof wurzel.addEventListener !== "function") return null;
      let p = PebsPosition.gebunden.get(wurzel);
      if (!p) {
        try {
          p = new PebsPosition(wurzel);
        } catch (_e) {
          return null; // Tests ohne echtes DOM: ohne Halt
        }
        PebsPosition.gebunden.set(wurzel, p);
      }
      return p;
    }

    // Element ins Bild bringen, ohne zu springen: nur wenn sein Anfang nicht zu sehen ist, und nur so weit wie nötig.
    static zeigen(el, { oben = false, ganz = false, glatt = true } = {}) {
      if (!el?.isConnected || typeof el.getBoundingClientRect !== "function") return;
      for (const w of [el.shadowRoot, el.getRootNode?.()]) {
        const p = w && PebsPosition.gebunden.get(w);
        if (!p) continue;
        p.loslassen(); // die Karte will selbst dorthin – nichts mehr festhalten …
        p.frei = Date.now() + 1200; // … auch nicht beim gleich folgenden Neuzeichnen
      }
      const r = el.getBoundingClientRect();
      if (!r.height && !r.width) return;
      const kopf = PebsPosition.kopf(el);
      const hoehe = window.innerHeight || document.documentElement.clientHeight || 0;
      let dy = 0;
      if (oben || r.top < kopf) dy = r.top - kopf - 8;
      else {
        // so viel vom Anfang soll zu sehen sein: ein Drittel des Bildes – mit ganz das ganze Element, wenn es passt
        const passt = ganz && r.height <= hoehe - kopf - 16;
        const anfang = passt ? r.height : Math.min(r.height, Math.max(80, (hoehe - kopf) * 0.33));
        if (r.top + anfang > hoehe) dy = Math.min(r.top + anfang - hoehe + 8, r.top - kopf - 8);
      }
      if (Math.abs(dy) >= 1) PebsPosition.rollen(el, dy, glatt);
    }

    // Unterkante der Kopfleiste von Home Assistant (Titel und Tabs) – darunter beginnt das Sichtbare
    static kopf(start) {
      let n = start;
      for (let i = 0; i < 40 && n; i += 1) {
        const host = n.getRootNode?.()?.host;
        if (!host) break;
        if (host.localName === "hui-root") {
          const r = host.shadowRoot?.querySelector(".header")?.getBoundingClientRect();
          if (r) return r.height > 0 ? Math.max(0, r.bottom) : 0;
          break;
        }
        n = host;
      }
      try {
        const h = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--header-height"));
        return Number.isFinite(h) && h > 0 ? h : 56;
      } catch (_e) {
        return 56;
      }
    }

    // Der Bereich, in dem die Karte rollt (in Home Assistant meist die ganze Seite)
    static rollbar(start) {
      for (let n = start; n;) {
        n = n.assignedSlot || n.parentElement || n.parentNode?.host || null;
        if (!n || n === document.body || n === document.documentElement) break;
        let oy = "";
        try {
          oy = getComputedStyle(n).overflowY;
        } catch (_e) {
          oy = "";
        }
        if (["auto", "scroll", "overlay"].includes(oy) && n.scrollHeight > n.clientHeight + 1) return n;
      }
      return document.scrollingElement || document.documentElement;
    }

    // Rollen; gibt den Bereich zurück und wie weit er sich (sofort) bewegt hat
    static rollen(start, dy, glatt = false) {
      const s = PebsPosition.rollbar(start);
      const vorher = s.scrollTop;
      let ruhig = false;
      try {
        ruhig = matchMedia("(prefers-reduced-motion: reduce)").matches;
      } catch (_e) {
        ruhig = false;
      }
      try {
        s.scrollBy({ top: dy, behavior: glatt && !ruhig ? "smooth" : "instant" });
      } catch (_e) {
        s.scrollTop += dy;
      }
      return { s, bewegt: s.scrollTop - vorher };
    }

    // Merkmal eines Elements, das das Neuzeichnen übersteht (leer: keins)
    static merkmal(el) {
      if (!el || el.nodeType !== 1 || !el.attributes) return "";
      const teile = [];
      for (const a of el.attributes) {
        const stark = (a.name.startsWith("data-") && !a.name.startsWith("data-pebs")) ||
          ["id", "name", "for", "href"].includes(a.name);
        if (stark && a.value.length <= 300) teile.push(`[${a.name}="${window.CSS.escape(a.value)}"]`);
      }
      if (teile.length) return el.localName + teile.join("");
      const klassen = [...(el.classList || [])].filter((k) => !/^(auf|zu|offen|aktiv|an|aus|busy|laeuft|neu|gewaehlt|markiert)$/.test(k));
      return klassen.length ? el.localName + klassen.map((k) => `.${window.CSS.escape(k)}`).join("") : "";
    }

    static global() {
      if (PebsPosition.angemeldet) return;
      PebsPosition.angemeldet = true;
      const nutzer = () => {
        const t = Date.now();
        for (const p of PebsPosition.alle) {
          if (!p.wurzel.host?.isConnected) PebsPosition.alle.delete(p); // kommt beim nächsten Tippen wieder dazu
          p.bewegt = t;
          p.loslassen();
        }
      };
      let startY = null;
      window.addEventListener("wheel", nutzer, { passive: true, capture: true });
      window.addEventListener("touchstart", (ev) => { startY = ev.touches?.[0]?.clientY ?? null; }, { passive: true, capture: true });
      window.addEventListener("touchmove", (ev) => {
        const y = ev.touches?.[0]?.clientY;
        if (startY === null || y === undefined || Math.abs(y - startY) > 10) nutzer(); // kleines Zittern beim Tippen zählt nicht
      }, { passive: true, capture: true });
      window.addEventListener("keydown", (ev) => {
        const t = ev.composedPath?.()[0];
        if (t && (t.isContentEditable || ["input", "textarea", "select"].includes(t.localName))) return;
        if (["PageDown", "PageUp", "ArrowDown", "ArrowUp", "Home", "End", " "].includes(ev.key)) nutzer();
      }, true);
      // Ein Tipp außerhalb einer Karte (auch auf die Bildlaufleiste) beendet ihren Halt
      window.addEventListener("pointerdown", (ev) => {
        const pfad = ev.composedPath?.() || [];
        for (const p of PebsPosition.alle) if (!pfad.includes(p.wurzel)) p.loslassen();
      }, { passive: true, capture: true });
      // Tastatur auf dem Handy, Drehen, anderes Fenster: das Bild ändert sich – der Browser rollt dann selbst
      window.addEventListener("resize", nutzer, { passive: true });
      window.visualViewport?.addEventListener("resize", nutzer, { passive: true });
    }

    constructor(wurzel) {
      this.wurzel = wurzel;
      this.halt = null; // nach dem Tippen: { kette, seit, ende, max, hoehe }
      this.oben = null; // ohne Tippen: was oben im Bild ist
      this.bewegt = 0;
      this.gerollt = 0;
      this.min = null;
      this.box = null;
      this.uhr = null;
      this.bild = 0;
      this.frei = 0; // bis dahin hält der Baustein nichts fest (die Karte rollt selbst, zeigen)
      const merken = (ev) => this.tippen(ev);
      wurzel.addEventListener("pointerdown", merken, true);
      wurzel.addEventListener("click", merken, true);
      wurzel.addEventListener("change", merken, true);
      wurzel.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") merken(ev); }, true);
      PebsPosition.global();
      this.zeichnenAbfangen();
      this.beob = new MutationObserver(() => this.neu());
      this.beob.observe(wurzel, { childList: true, subtree: true });
    }

    // Zeichnet die Karte alles neu (wurzel.innerHTML = …), ist die neue ha-card einen Moment lang leer. Der Browser
    // rollte dann ganz nach oben. Deshalb vorher die Höhe festhalten; neu() gibt sie wieder frei.
    zeichnenAbfangen() {
      const art = typeof ShadowRoot === "undefined" ? null : Object.getOwnPropertyDescriptor(ShadowRoot.prototype, "innerHTML")
        || Object.getOwnPropertyDescriptor(window.Element?.prototype || {}, "innerHTML");
      if (!art?.set || !(this.wurzel instanceof ShadowRoot)) return;
      const p = this;
      Object.defineProperty(this.wurzel, "innerHTML", {
        configurable: true,
        get() { return art.get.call(this); },
        set(html) {
          const host = this.host;
          if (!p.min && host?.isConnected && host.style) {
            const h = host.getBoundingClientRect().height;
            if (h && PebsPosition.rollbar(host).scrollTop >= 1) {
              p.min = { alt: host.style.minHeight };
              host.style.minHeight = `${Math.round(h)}px`;
            }
          }
          art.set.call(this, html);
        },
      });
    }

    // Die neue ha-card, solange sie ihren Inhalt noch nicht zeigt (Lit zeichnet erst im nächsten Schritt)
    unfertig() {
      const k = this.wurzel.querySelector("ha-card");
      return k?.shadowRoot && !k.shadowRoot.querySelector("slot") ? k : null;
    }

    tippen(ev) {
      const jetzt = Date.now();
      if (ev.type !== "pointerdown" && this.halt && jetzt - this.halt.seit < 800) return; // schon gemerkt
      const host = this.wurzel.host;
      if (!host?.isConnected) return;
      const pfad = ev.composedPath?.() || [];
      const ziel = pfad.find((n) => n?.nodeType === 1 && n.getRootNode?.() === this.wurzel);
      const kette = [];
      for (let el = ziel; el && kette.length < 8; el = el.parentElement) {
        const k = this.eintrag(el);
        if (k) kette.push(k);
      }
      // Eindeutige Merkmale (data-…, id) zuerst: Klassen allein treffen nach dem Aufklappen leicht die nächste Zeile
      kette.sort((a, b) => b.sel.includes("[") - a.sel.includes("["));
      const oben = this.obenFinden();
      if (oben) kette.push(oben); // zur Not: was oben im Bild ist
      if (!kette.length) return;
      PebsPosition.alle.add(this);
      this.anschliessen();
      this.mindestEnde();
      this.halt = { kette, seit: jetzt, ende: jetzt + PebsPosition.FENSTER, max: jetzt + PebsPosition.MAX,
        hoehe: host.getBoundingClientRect().height || 0 };
      this.wecker();
    }

    eintrag(el) {
      const sel = PebsPosition.merkmal(el);
      if (!sel) return null;
      const r = el.getBoundingClientRect();
      if (!r.height && !r.width) return null;
      return { sel, nr: this.nummer(el, sel), top: r.top, danach: this.nachbar(el, "nextElementSibling"),
        davor: this.nachbar(el, "previousElementSibling") };
    }

    nachbar(el, richtung) {
      let n = el[richtung];
      for (let i = 0; n && i < 6; i += 1, n = n[richtung]) {
        const sel = PebsPosition.merkmal(n);
        const r = n.getBoundingClientRect();
        if (sel && (r.height || r.width)) return { sel, nr: this.nummer(n, sel), top: r.top };
      }
      return null;
    }

    nummer(el, sel) {
      try {
        return Math.max(0, [...this.wurzel.querySelectorAll(sel)].indexOf(el));
      } catch (_e) {
        return 0;
      }
    }

    finden(sel, nr) {
      try {
        return this.wurzel.querySelectorAll(sel)[nr] || null;
      } catch (_e) {
        return null;
      }
    }

    // Nach dem Neuzeichnen (MutationObserver – noch vor dem nächsten Bild)
    neu(versuch = 0) {
      const jetzt = Date.now();
      if (this.halt && jetzt > this.halt.ende) this.loslassen(false);
      const host = this.wurzel.host;
      if (!host?.isConnected) {
        this.mindestEnde();
        return;
      }
      const karte = versuch < 5 ? this.unfertig() : null;
      if (karte) { // erst messen, wenn die ha-card fertig ist – noch vor dem nächsten Bild, notfalls im nächsten
        const weiter = () => this.neu(versuch + 1);
        if (versuch < 4) Promise.resolve(karte.updateComplete).then(weiter, weiter);
        else requestAnimationFrame(weiter);
        return;
      }
      PebsPosition.alle.add(this);
      this.anschliessen(); // ab jetzt merkt sich der Baustein beim Rollen, was oben im Bild ist
      if (jetzt < this.frei) {
        // die Karte rollt gerade selbst (zeigen) – nichts festhalten
      } else if (this.halt) {
        this.halt.ende = Math.min(this.halt.max, Math.max(this.halt.ende, jetzt + PebsPosition.NACHLAUF));
        this.mindestHalten(); // erst die Höhe halten, dann messen – sonst rollt der Browser schon nach oben
        if (this.halten(this.halt.kette, true)) this.mindestEnde();
        this.wecker();
      } else if (this.oben && jetzt - this.bewegt > 400 && jetzt - this.gerollt > 200) {
        this.halten([this.oben], false); // nicht, während die Seite noch rollt (Schwung nach dem Wischen)
      }
      if (!this.halt) this.mindestEnde();
      this.oben = this.obenFinden();
    }

    halten(kette, tipp) {
      for (const k of kette) {
        let el = this.finden(k.sel, k.nr);
        let soll = k.top;
        if (!el && k.danach) el = this.finden(k.danach.sel, k.danach.nr); // das Nächste rückt an die Stelle
        if (!el && k.davor) {
          el = this.finden(k.davor.sel, k.davor.nr);
          soll = k.davor.top;
        }
        if (!el) continue;
        const r = el.getBoundingClientRect();
        if (!r.height && !r.width) continue;
        const dy = r.top - soll;
        if (Math.abs(dy) < 1) return true;
        const { s, bewegt } = PebsPosition.rollen(this.wurzel.host, dy, false);
        if (Math.abs(bewegt) >= 1 && Math.abs(el.getBoundingClientRect().top - r.top) < 0.5) {
          // bleibt beim Rollen stehen (z. B. in einem Fenster über der Seite): zurück, das Nächste versuchen
          try {
            s.scrollBy({ top: -bewegt, behavior: "instant" });
          } catch (_e) {
            s.scrollTop -= bewegt;
          }
          continue;
        }
        return true;
      }
      return !tipp;
    }

    // Was oben im Bild ist (nur wenn die Karte oben aus dem Bild ragt)
    obenFinden() {
      const host = this.wurzel.host;
      if (!host?.isConnected || typeof this.wurzel.elementFromPoint !== "function") return null;
      const kopf = PebsPosition.kopf(host);
      const h = host.getBoundingClientRect();
      if (h.top >= kopf || h.bottom <= kopf + 20) return null;
      const x = Math.min(Math.max(h.left + h.width / 2, 1), (window.innerWidth || 1) - 1);
      let el = this.wurzel.elementFromPoint(x, kopf + 12);
      for (; el && el.getRootNode?.() === this.wurzel; el = el.parentElement) {
        const k = this.eintrag(el);
        if (k) return k;
      }
      return null;
    }

    anschliessen() {
      const s = PebsPosition.rollbar(this.wurzel.host);
      if (s === this.box) return;
      const auf = s === document.scrollingElement || s === document.documentElement ? window : s;
      if (this.box) (this.box === document.scrollingElement || this.box === document.documentElement ? window : this.box)
        .removeEventListener("scroll", this.beimRollen);
      this.beimRollen = this.beimRollen || (() => {
        this.gerollt = Date.now();
        if (this.bild) return;
        this.bild = requestAnimationFrame(() => {
          this.bild = 0;
          if (!this.halt) this.oben = this.obenFinden();
        });
      });
      auf.addEventListener("scroll", this.beimRollen, { passive: true });
      this.box = s;
    }

    mindestHalten() {
      const host = this.wurzel.host;
      if (this.min || !host?.style || !this.halt?.hoehe) return;
      this.min = { alt: host.style.minHeight };
      host.style.minHeight = `${Math.round(this.halt.hoehe)}px`;
    }

    mindestEnde() {
      const host = this.wurzel.host;
      if (!this.min) return;
      if (host?.style) host.style.minHeight = this.min.alt;
      this.min = null;
    }

    wecker() {
      clearTimeout(this.uhr);
      const h = this.halt;
      if (!h) return;
      this.uhr = setTimeout(() => {
        if (this.halt === h && Date.now() >= h.ende) this.loslassen();
        else if (this.halt === h) this.wecker();
      }, Math.max(50, h.ende - Date.now() + 20));
    }

    loslassen(freigeben = true) {
      this.halt = null;
      clearTimeout(this.uhr);
      if (freigeben) this.mindestEnde();
    }
  }
  PebsPosition.gebunden = new WeakMap();
  PebsPosition.alle = new Set();
  PebsPosition.angemeldet = false;
  PebsPosition.FENSTER = 2500; // so lange nach dem Tippen hält der Baustein fest …
  PebsPosition.NACHLAUF = 1500; // … und nach jedem Neuzeichnen noch so lange (die Antwort des Diensts kommt später) …
  PebsPosition.MAX = 10000; // … höchstens aber so lange

  // ------------------------------------------------------------------ Rückmeldung beim Speichern (gleich in allen peBs-Karten)
  // Der gedrückte Knopf blinkt „Wird gespeichert …“, danach steht dort „✓ Gespeichert“ oder „✗ Nicht gespeichert“ mit dem
  // Grund darunter. Der Zustand hängt am Merkmal des Knopfs (Aktion, Formular, Kennung, Beschriftung) und übersteht so
  // das Neuzeichnen der Karte. arbeit() meldet: false = nicht gespeichert, Text = nicht gespeichert mit Grund,
  // Fehler werfen = nicht gespeichert mit Fehlertext, null = abgebrochen bzw. Rückfrage (keine Anzeige),
  // alles andere = gespeichert.
  class PebsSpeichern {
    constructor(wurzel) {
      this.wurzel = wurzel;
      this.stand = null;
      this.geaendert = new Set();
      try {
        const blatt = new CSSStyleSheet();
        blatt.replaceSync(PebsSpeichern.STIL);
        wurzel.adoptedStyleSheets = [...wurzel.adoptedStyleSheets, blatt];
      } catch (e) {
        /* ohne eigenen Stil: nur der Text am Knopf wechselt */
      }
      this.beobachter = typeof MutationObserver === "undefined" ? null : new MutationObserver(() => this.anwenden());
    }

    static merkmal(knopf) {
      const attr = (el) => [...el.attributes]
        .filter((a) => /^(data-|id$|name$|value$|type$)/.test(a.name))
        .map((a) => `${a.name}=${a.value}`).join(",");
      const teile = [`${knopf.tagName}[${attr(knopf)}]`];
      const form = knopf.closest("form");
      if (form) {
        teile.push(`form[${attr(form)}]`);
        form.querySelectorAll('input[type="hidden"]').forEach((i) => teile.push(`${i.name}=${i.value}`));
      }
      for (let el = knopf.parentElement; el; el = el.parentElement) {
        const d = el.dataset || {};
        if (el !== form && (d.id || d.key || d.uid)) {
          teile.push(`${el.tagName}[${d.id || ""},${d.key || ""},${d.uid || ""}]`);
          break;
        }
      }
      teile.push(knopf._pebsSp ? knopf._pebsSp.text : (knopf.textContent || "").trim());
      return teile.join("|");
    }

    // arbeit ausführen und den Stand am Knopf zeigen; texte: {laeuft, ok, fehler} ersetzt die Standardtexte
    async speichern(knopf, arbeit, texte = {}) {
      if (!knopf || !knopf.isConnected) return arbeit();
      const merkmal = PebsSpeichern.merkmal(knopf);
      if (this.stand && this.stand.merkmal === merkmal && this.stand.phase === "laeuft") return undefined; // läuft schon
      this.beenden();
      const s = {
        merkmal, phase: "laeuft", grund: "",
        texte: { laeuft: "Wird gespeichert …", ok: "✓ Gespeichert", fehler: "✗ Nicht gespeichert", ...texte },
      };
      this.stand = s;
      this.anwenden();
      const beginn = Date.now();
      let ergebnis;
      let grund = "";
      try {
        ergebnis = await arbeit();
      } catch (e) {
        ergebnis = false;
        grund = String(e?.message || e || "");
      }
      if (ergebnis === null && !grund) {
        if (this.stand === s) this.beenden();
        return null;
      }
      if (typeof ergebnis === "string") grund = ergebnis;
      const ok = ergebnis !== false && typeof ergebnis !== "string" && !grund;
      const rest = 450 - (Date.now() - beginn); // „Wird gespeichert …“ kurz sichtbar lassen
      if (rest > 0) await new Promise((fertig) => setTimeout(fertig, rest));
      if (this.stand !== s) return ergebnis;
      s.phase = ok ? "ok" : "fehler";
      s.grund = ok ? "" : grund;
      this.anwenden();
      clearTimeout(this.uhr);
      this.uhr = setTimeout(() => {
        if (this.stand === s) this.beenden();
      }, ok ? 2500 : 6000);
      return ergebnis;
    }

    anwenden() {
      const s = this.stand;
      if (!s || !this.wurzel) return;
      this.beobachter?.disconnect();
      try {
        for (const k of this.wurzel.querySelectorAll("button")) {
          const merk = k._pebsSp ? k._pebsSp.merkmal : PebsSpeichern.merkmal(k);
          if (merk === s.merkmal) this.zeigen(k, s);
        }
      } finally {
        this.beobachter?.observe(this.wurzel, { childList: true, subtree: true });
      }
    }

    zeigen(k, s) {
      if (!k._pebsSp) {
        k._pebsSp = { merkmal: s.merkmal, html: k.innerHTML, text: (k.textContent || "").trim(), phase: "" };
        this.geaendert.add(k);
      }
      if (k._pebsSp.phase === s.phase) return;
      k._pebsSp.phase = s.phase;
      k.classList.remove("pebs-sp-laeuft", "pebs-sp-ok", "pebs-sp-fehler");
      k.classList.add(`pebs-sp-${s.phase}`);
      k.textContent = s.texte[s.phase];
      if (s.phase === "laeuft") k.setAttribute("aria-busy", "true");
      else k.removeAttribute("aria-busy");
      // Liegt der Knopf nach dem Neuzeichnen in einem zugeklappten Bereich, steht der Stand an dessen Überschrift
      let zu = null;
      for (let el = k.parentElement; el && el !== this.wurzel; el = el.parentElement) {
        if (el.tagName === "DETAILS" && !el.open) zu = el;
      }
      const ueberschrift = zu && zu.querySelector(":scope > summary");
      k._pebsSpMarke?.remove();
      k._pebsSpMarke = null;
      if (ueberschrift) {
        const m = document.createElement("span");
        m.className = `pebs-sp-marke pebs-sp-${s.phase}`;
        m.textContent = s.texte[s.phase];
        ueberschrift.appendChild(m);
        k._pebsSpMarke = m;
      }
      k._pebsSpGrund?.remove();
      if (s.phase === "fehler" && s.grund) {
        const g = document.createElement("span");
        g.className = "pebs-sp-grund";
        g.setAttribute("role", "alert");
        g.textContent = s.grund;
        if (k.parentElement) k.parentElement.appendChild(g); // unter die Knopfreihe, nicht zwischen die Knöpfe
        else k.insertAdjacentElement("afterend", g);
        k._pebsSpGrund = g;
      }
    }

    beenden() {
      clearTimeout(this.uhr);
      this.stand = null;
      this.beobachter?.disconnect();
      for (const k of this.geaendert) {
        k._pebsSpGrund?.remove();
        k._pebsSpMarke?.remove();
        if (k.isConnected && k._pebsSp) {
          k.innerHTML = k._pebsSp.html;
          k.classList.remove("pebs-sp-laeuft", "pebs-sp-ok", "pebs-sp-fehler");
          k.removeAttribute("aria-busy");
        }
        delete k._pebsSp;
        delete k._pebsSpGrund;
        delete k._pebsSpMarke;
      }
      this.geaendert.clear();
    }
  }
  PebsSpeichern.STIL = `
    .pebs-sp-laeuft { pointer-events:none; cursor:progress; animation:pebs-sp-blinken .9s ease-in-out infinite; }
    .pebs-sp-ok { background:var(--success-color, #43a047) !important; border-color:var(--success-color, #43a047) !important; color:#fff !important; }
    .pebs-sp-fehler { background:var(--error-color, #db4437) !important; border-color:var(--error-color, #db4437) !important; color:#fff !important; }
    .pebs-sp-marke { display:inline-block; margin-left:8px; padding:1px 8px; border-radius:10px; font-size:.78rem; font-weight:600; vertical-align:middle; }
    .pebs-sp-grund { display:block; flex-basis:100%; margin-top:4px; color:var(--error-color, #db4437); font-size:.8rem; line-height:1.3; }
    @keyframes pebs-sp-blinken { 50% { opacity:.35; } }
    @media (prefers-reduced-motion: reduce) { .pebs-sp-laeuft { animation:none; opacity:.6; } }
  `;

  // ------------------------------------------------------------------ Animierter Aktualisieren-Knopf (gleich in allen peBs-Karten)
  // Knöpfe, die Daten neu holen, tragen data-pebs-ak. Gedrückt dreht sich das ⟳, ein Lichtstreifen läuft über den Knopf und
  // dort steht „Wird aktualisiert …“; danach steht kurz „Aktualisiert“ mit ✓ (grün) oder „Nicht aktualisiert“ (rot, Grund
  // darunter). Läuft eine Aktualisierung im Hintergrund (Zeitplan, anderes Gerät), setzt die Karte data-pebs-ak="laeuft" –
  // dann dreht sich der Knopf ebenso (ohne ✓ am Ende). Der Zustand hängt am Merkmal des Knopfs (Aktion,
  // Kennung, Beschriftung) und übersteht das Neuzeichnen der Karte; die Drehung läuft dabei ohne Sprung weiter. Eigene
  // Texte: data-pebs-ak-text="Wird eingelesen …|Eingelesen|Nicht eingelesen" am Knopf oder optionen beim Drücken.
  // Einbinden: PebsAktualisieren.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
  // Drücken: PebsAktualisieren.anbinden(wurzel).aktualisieren(knopf, arbeit, optionen). arbeit() meldet: false = nicht
  // aktualisiert, Text = nicht aktualisiert mit Grund, Fehler werfen = nicht aktualisiert mit Fehlertext, null = abgebrochen
  // (keine Anzeige), alles andere = aktualisiert. optionen: { laeuft, ok, fehler } ersetzt die Texte; warten (ms, Standard
  // 15 s): so lange weiterdrehen, wie die Karte den Knopf danach noch als laufend zeigt.
  class PebsAktualisieren {
    static anbinden(wurzel) {
      if (!wurzel) return null;
      let a = PebsAktualisieren.gebunden.get(wurzel);
      if (!a) {
        a = new PebsAktualisieren(wurzel);
        PebsAktualisieren.gebunden.set(wurzel, a);
      }
      return a;
    }

    constructor(wurzel) {
      this.wurzel = wurzel;
      this.staende = new Map(); // Merkmal → { phase, beginn, texte, grund }
      this.extern = new Map(); // Merkmal → Beginn einer Aktualisierung, die die Karte als laufend zeigt
      this.geaendert = new Set();
      try {
        const blatt = new CSSStyleSheet();
        blatt.replaceSync(PebsAktualisieren.STIL);
        wurzel.adoptedStyleSheets = [...wurzel.adoptedStyleSheets, blatt];
      } catch (e) {
        /* ohne eigenen Stil: nur Symbol und Text wechseln */
      }
      this.beobachter = typeof MutationObserver === "undefined" ? null : new MutationObserver(() => this.anwenden());
      this.anwenden();
    }

    static merkmal(knopf) {
      if (knopf._pebsAk) return knopf._pebsAk.merkmal;
      const attr = (el) => [...el.attributes]
        .filter((a) => /^(data-|id$|name$|value$|type$)/.test(a.name) && !a.name.startsWith("data-pebs-"))
        .map((a) => `${a.name}=${a.value}`).join(",");
      const teile = [`${knopf.tagName}[${attr(knopf)}]`];
      for (let el = knopf.parentElement; el; el = el.parentElement) {
        const d = el.dataset || {};
        if (d.id || d.key || d.uid) {
          teile.push(`${el.tagName}[${d.id || ""},${d.key || ""},${d.uid || ""}]`);
          break;
        }
      }
      teile.push((knopf.textContent || "").trim());
      return teile.join("|");
    }

    static texte(knopf, s) {
      const [laeuft, ok, fehler] = String(knopf.getAttribute("data-pebs-ak-text") || "").split("|");
      const eigen = Object.fromEntries(Object.entries({ laeuft, ok, fehler }).filter(([, t]) => t));
      return { ...PebsAktualisieren.TEXTE, ...eigen, ...(s ? s.texte : {}) };
    }

    // Zeigt die Karte den Knopf (nach dem Neuzeichnen) als laufend?
    laeuftExtern(merkmal) {
      if (typeof this.wurzel.querySelectorAll !== "function") return false;
      return [...this.wurzel.querySelectorAll('[data-pebs-ak="laeuft"]')].some((k) => PebsAktualisieren.merkmal(k) === merkmal);
    }

    // arbeit ausführen und den Stand am Knopf zeigen
    async aktualisieren(knopf, arbeit, optionen = {}) {
      if (!knopf || !knopf.isConnected) return arbeit();
      if (!knopf.hasAttribute("data-pebs-ak")) knopf.setAttribute("data-pebs-ak", "");
      const merkmal = PebsAktualisieren.merkmal(knopf);
      const alt = this.staende.get(merkmal);
      if (alt && alt.phase === "laeuft") return undefined; // läuft schon
      clearTimeout(alt?.uhr);
      const { warten = 15000, ...texte } = optionen || {};
      const s = { merkmal, phase: "laeuft", beginn: this.extern.get(merkmal) ?? Date.now(), grund: "", texte };
      this.staende.set(merkmal, s);
      this.anwenden();
      const start = Date.now();
      let ergebnis;
      let grund = "";
      try {
        ergebnis = await arbeit();
      } catch (e) {
        ergebnis = false;
        grund = String(e?.message || e || "");
      }
      if (ergebnis === null && !grund) {
        if (this.staende.get(merkmal) === s) this.loesen(merkmal);
        return null;
      }
      if (typeof ergebnis === "string") grund = ergebnis;
      const ok = ergebnis !== false && typeof ergebnis !== "string" && !grund;
      const rest = 1000 - (Date.now() - start); // mindestens eine Umdrehung – man sieht, dass der Druck ankam
      if (rest > 0) await new Promise((fertig) => setTimeout(fertig, rest));
      // Zeigt die Karte noch „läuft“ (Arbeit im Hintergrund), weiterdrehen, bis sie fertig meldet
      const bis = Date.now() + warten;
      while (ok && this.staende.get(merkmal) === s && Date.now() < bis && this.laeuftExtern(merkmal)) {
        await new Promise((fertig) => setTimeout(fertig, 250));
      }
      if (this.staende.get(merkmal) !== s) return ergebnis;
      this.extern.delete(merkmal); // das ✓ kommt von hier, nicht noch einmal vom Ende im Hintergrund
      s.phase = ok ? "ok" : "fehler";
      s.grund = ok ? "" : grund;
      this.anwenden();
      s.uhr = setTimeout(() => {
        if (this.staende.get(merkmal) === s) this.loesen(merkmal);
      }, ok ? 2200 : 6000);
      return ergebnis;
    }

    loesen(merkmal) {
      clearTimeout(this.staende.get(merkmal)?.uhr);
      this.staende.delete(merkmal);
      this.anwenden();
    }

    anwenden() {
      if (!this.wurzel || typeof this.wurzel.querySelectorAll !== "function") return;
      this.beobachter?.disconnect();
      try {
        const jetzt = Date.now();
        const knoepfe = [...this.wurzel.querySelectorAll("[data-pebs-ak]")];
        const gesehen = new Map(); // Merkmal → läuft laut Karte
        for (const k of knoepfe) {
          const m = PebsAktualisieren.merkmal(k);
          gesehen.set(m, gesehen.get(m) || k.getAttribute("data-pebs-ak") === "laeuft");
        }
        // Lauf im Hintergrund zu Ende (oder Knopf nicht mehr zu sehen): einfach wieder normal – das ✓ gibt es nur nach dem Drücken
        for (const m of this.extern.keys()) {
          if (!gesehen.get(m)) this.extern.delete(m);
        }
        for (const [m, laeuft] of gesehen) {
          if (laeuft && !this.extern.has(m)) this.extern.set(m, this.staende.get(m)?.beginn ?? jetzt);
        }
        for (const k of this.geaendert) {
          if (!k.isConnected) {
            k._pebsAkGrund?.remove();
            this.geaendert.delete(k);
          }
        }
        for (const k of knoepfe) {
          const m = PebsAktualisieren.merkmal(k);
          const s = this.staende.get(m);
          const phase = s ? s.phase : this.extern.has(m) ? "laeuft" : "";
          this.zeigen(k, phase, s, s?.beginn ?? this.extern.get(m) ?? jetzt);
        }
      } finally {
        this.beobachter?.observe(this.wurzel, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-pebs-ak"] });
      }
    }

    zeigen(k, phase, s, beginn) {
      if (!phase) {
        if (k._pebsAk) this.zuruecksetzen(k);
        return;
      }
      const grund = phase === "fehler" && s ? s.grund : "";
      if (!k._pebsAk) {
        k._pebsAk = {
          merkmal: PebsAktualisieren.merkmal(k), html: k.innerHTML, phase: "", grund: "",
          titel: k.getAttribute("title"), aria: k.getAttribute("aria-label"),
        };
        this.geaendert.add(k);
      }
      if (k._pebsAk.phase === phase && k._pebsAk.grund === grund) return;
      if (phase === "laeuft" && k._pebsAk.phase !== "laeuft") {
        k.style.setProperty("--pebs-ak-phase", `-${(Date.now() - beginn) % 1000}ms`); // Drehung ohne Sprung fortsetzen
      }
      k._pebsAk.phase = phase;
      k._pebsAk.grund = grund;
      const texte = PebsAktualisieren.texte(k, s);
      const vorlage = document.createElement("template");
      vorlage.innerHTML = k._pebsAk.html;
      const inhalt = vorlage.content;
      const symbol = { laeuft: "mdi:refresh", ok: "mdi:check", fehler: "mdi:alert-circle-outline" }[phase];
      let ikon = inhalt.querySelector("ha-icon");
      if (!ikon) {
        ikon = document.createElement("ha-icon");
        const anderes = inhalt.querySelector("ha-svg-icon, svg");
        if (anderes) anderes.replaceWith(ikon);
        else inhalt.prepend(ikon);
      }
      ikon.setAttribute("icon", symbol);
      ikon.classList.add("pebs-ak-ikon");
      // Beschriftung: der erste Text außerhalb des Symbols bekommt den neuen Text (Leerzeichen davor und danach bleiben),
      // weitere Texte werden leer
      let beschriftet = false;
      const gang = document.createTreeWalker(inhalt, NodeFilter.SHOW_TEXT);
      for (let t = gang.nextNode(); t; t = gang.nextNode()) {
        if (ikon.contains(t) || !t.nodeValue.trim()) continue;
        const [, vor, , nach] = t.nodeValue.match(/^(\s*)([\s\S]*?)(\s*)$/);
        t.nodeValue = beschriftet ? "" : vor + texte[phase] + nach;
        beschriftet = true;
      }
      k.replaceChildren(inhalt);
      k.classList.remove("pebs-ak-laeuft", "pebs-ak-ok", "pebs-ak-fehler");
      k.classList.add(`pebs-ak-${phase}`);
      k.classList.toggle("pebs-ak-rund", !beschriftet);
      if (phase === "laeuft") k.setAttribute("aria-busy", "true");
      else k.removeAttribute("aria-busy");
      const titel = grund ? `${texte[phase]}: ${grund}` : texte[phase];
      k.setAttribute("title", titel);
      if (!beschriftet) k.setAttribute("aria-label", titel);
      k._pebsAkGrund?.remove();
      k._pebsAkGrund = null;
      if (grund && beschriftet) {
        const g = document.createElement("span");
        g.className = "pebs-ak-grund";
        g.setAttribute("role", "alert");
        g.textContent = grund;
        if (k.parentElement) k.parentElement.appendChild(g); // unter die Knopfreihe, nicht zwischen die Knöpfe
        else k.insertAdjacentElement("afterend", g);
        k._pebsAkGrund = g;
      }
    }

    zuruecksetzen(k) {
      const a = k._pebsAk;
      k._pebsAkGrund?.remove();
      k.innerHTML = a.html;
      k.classList.remove("pebs-ak-laeuft", "pebs-ak-ok", "pebs-ak-fehler", "pebs-ak-rund");
      k.removeAttribute("aria-busy");
      k.style.removeProperty("--pebs-ak-phase");
      if (a.titel === null) k.removeAttribute("title");
      else k.setAttribute("title", a.titel);
      if (a.aria === null) k.removeAttribute("aria-label");
      else k.setAttribute("aria-label", a.aria);
      delete k._pebsAk;
      delete k._pebsAkGrund;
      this.geaendert.delete(k);
    }
  }
  PebsAktualisieren.gebunden = new WeakMap();
  PebsAktualisieren.TEXTE = { laeuft: "Wird aktualisiert …", ok: "Aktualisiert", fehler: "Nicht aktualisiert" };
  PebsAktualisieren.STIL = `
    [data-pebs-ak] { transition:transform .12s ease, background-color .25s ease, border-color .25s ease, color .25s ease; }
    [data-pebs-ak]:active { transform:scale(.94); }
    [data-pebs-ak] ha-icon { display:inline-flex; transition:transform .45s ease; }
    @media (hover: hover) {
      [data-pebs-ak]:not(.pebs-ak-laeuft, .pebs-ak-ok, .pebs-ak-fehler, :disabled):hover ha-icon { transform:rotate(180deg); }
    }
    .pebs-ak-laeuft, .pebs-ak-ok, .pebs-ak-fehler { position:relative; overflow:hidden; opacity:1 !important; }
    .pebs-ak-laeuft { pointer-events:none; cursor:progress; }
    .pebs-ak-laeuft .pebs-ak-ikon { animation:pebs-ak-drehen 1s linear infinite; animation-delay:var(--pebs-ak-phase, 0ms); }
    .pebs-ak-laeuft:not(.pebs-ak-rund)::after {
      content:""; position:absolute; inset:0; border-radius:inherit; pointer-events:none;
      background:linear-gradient(105deg, transparent 30%, rgba(255,255,255,.5) 50%, transparent 70%) no-repeat;
      background:linear-gradient(105deg, transparent 30%, color-mix(in srgb, currentColor 40%, transparent) 50%, transparent 70%) no-repeat;
      background-size:250% 100%; animation:pebs-ak-streifen 1.4s ease-in-out infinite;
    }
    .pebs-ak-laeuft.pebs-ak-rund { color:var(--primary-color, #03a9f4) !important; animation:pebs-ak-puls 1.2s ease-out infinite; }
    .pebs-ak-ok { background:var(--success-color, #43a047) !important; border-color:var(--success-color, #43a047) !important; color:#fff !important; }
    .pebs-ak-fehler { background:var(--error-color, #db4437) !important; border-color:var(--error-color, #db4437) !important; color:#fff !important;
      animation:pebs-ak-wackeln .45s ease-in-out; }
    .pebs-ak-ok .pebs-ak-ikon { animation:pebs-ak-hupf .5s cubic-bezier(.3, 1.6, .5, 1) both; }
    .pebs-ak-grund { display:block; flex-basis:100%; margin-top:4px; color:var(--error-color, #db4437); font-size:.8rem; line-height:1.3; }
    @keyframes pebs-ak-drehen { to { transform:rotate(360deg); } }
    @keyframes pebs-ak-streifen { from { background-position:130% 0; } to { background-position:-30% 0; } }
    @keyframes pebs-ak-puls {
      from { box-shadow:0 0 0 0 rgba(3, 169, 244, .45); box-shadow:0 0 0 0 color-mix(in srgb, var(--primary-color, #03a9f4) 45%, transparent); }
      to { box-shadow:0 0 0 10px rgba(3, 169, 244, 0); box-shadow:0 0 0 10px color-mix(in srgb, var(--primary-color, #03a9f4) 0%, transparent); }
    }
    @keyframes pebs-ak-hupf { from { transform:scale(.2) rotate(-120deg); opacity:0; } to { transform:none; opacity:1; } }
    @keyframes pebs-ak-wackeln { 20%, 60% { transform:translateX(-3px); } 40%, 80% { transform:translateX(3px); } }
    @media (prefers-reduced-motion: reduce) {
      .pebs-ak-laeuft .pebs-ak-ikon { animation-duration:2.5s; }
      .pebs-ak-laeuft::after, .pebs-ak-laeuft.pebs-ak-rund, .pebs-ak-ok .pebs-ak-ikon, .pebs-ak-fehler { animation:none; }
    }
  `;
  // ------------------------------------------------------------------ Ende „Animierter Aktualisieren-Knopf“

  // ------------------------------------------------------------------ ✕ zum Leeren (gleich in allen peBs-Karten)
  // Jedes Eingabe- und Suchfeld (Text, Zahl, Suche, E-Mail, Telefon, Passwort, mehrzeilig) zeigt rechts ein ✕, sobald etwas
  // drinsteht: in Suchfeldern immer, in den anderen Feldern, solange man darin schreibt (am Rechner auch beim Darüberfahren).
  // Ein Tipp aufs ✕ leert das Feld und meldet das der Karte wie getippt: „input“ sofort, „change“ beim Verlassen des Felds –
  // oder sofort, wenn das Feld nicht ausgewählt war. Ein Suchfeld, das nicht ausgewählt war, wird dabei nicht ausgewählt
  // (am Handy geht keine Tastatur auf). Strg+Z direkt danach holt den Text zurück. Am Aufbau der Karte ändert sich nichts:
  // Das ✕ ist ein Hintergrundbild im Feld, ein Tipp in seinen Bereich wird abgefangen. Ohne ✕ bleiben Datum und Uhrzeit,
  // schreibgeschützte Felder und Felder mit data-pebs-x="aus" (z. B. mit eigenem Knopf zum Leeren).
  // Einbinden: PebsLeeren.anbinden(shadowRoot) – auch für Fenster mit eigener Wurzel; mehrfaches Anbinden schadet nicht.
  class PebsLeeren {
    static anbinden(wurzel) {
      if (!wurzel) return null;
      let l = PebsLeeren.gebunden.get(wurzel);
      if (!l) {
        l = new PebsLeeren(wurzel);
        PebsLeeren.gebunden.set(wurzel, l);
      }
      return l;
    }

    constructor(wurzel) {
      this.wurzel = wurzel;
      this.treffer = null;
      this.ueber = null;
      try {
        const blatt = new CSSStyleSheet();
        blatt.replaceSync(PebsLeeren.stil());
        wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), blatt];
      } catch (e) {
        return; // ältere Browser oder Tests ohne echtes DOM: ohne ✕
      }
      if (typeof wurzel.addEventListener !== "function") return;
      this.markieren(wurzel);
      if (typeof MutationObserver !== "undefined") {
        new MutationObserver((liste) => {
          for (const m of liste) for (const n of m.addedNodes) if (n.nodeType === 1) this.markieren(n);
        }).observe(wurzel, { childList: true, subtree: true });
      }
      const an = (art, f) => wurzel.addEventListener(art, f, true);
      an("pointerdown", (e) => this.runter(e));
      an("mousedown", (e) => {
        if (this.treffer && this.treffer.el === e.target) e.preventDefault(); // Fokus und Einfügemarke bleiben, wo sie sind
      });
      an("click", (e) => this.klick(e));
      an("pointerover", (e) => {
        if (e.pointerType === "mouse") this.breite(e.target);
      });
      an("pointermove", (e) => this.zeiger(e));
      an("pointerout", (e) => {
        if (e.target === this.ueber) this.zeiger(null);
      });
      an("focusin", (e) => this.breite(e.target));
      an("focusout", (e) => this.verlassen(e.target));
      an("input", (e) => {
        if (e.isTrusted && e.target) delete e.target._pebsLeerAlt; // danach selbst getippt: Strg+Z wie gewohnt
        if (e.target && e.target.localName === "textarea") this.breite(e.target); // Rollbalken kann dazukommen
      });
      an("change", (e) => {
        if (e.target) delete e.target._pebsLeerOffen;
      });
      an("keydown", (e) => this.taste(e));
    }

    static feld(el) {
      if (!el || el.nodeType !== 1) return false;
      if (el.localName === "textarea") return true;
      return el.localName === "input" && PebsLeeren.TYPEN.includes(el.type);
    }

    static suche(el) {
      if (el.type === "search" || el.getAttribute("role") === "searchbox") return true;
      const d = el.dataset ? Object.values(el.dataset) : [];
      const text = [el.name, el.getAttribute("class"), el.getAttribute("aria-label"), el.getAttribute("placeholder"), ...d].join(" ");
      return /such|search|filter/i.test(text);
    }

    // Felder kennzeichnen; ohne Platzhalter bekommen sie einen leeren, damit :placeholder-shown „leer“ anzeigt
    markieren(knoten) {
      const liste = PebsLeeren.feld(knoten) ? [knoten] : knoten.querySelectorAll ? knoten.querySelectorAll("input, textarea") : [];
      for (const el of liste) {
        if (!PebsLeeren.feld(el) || el.hasAttribute("data-pebs-x")) continue;
        const suche = PebsLeeren.suche(el);
        el.setAttribute("data-pebs-x", suche ? "suche" : "");
        if (!(el.getAttribute("placeholder") || "").trim()) el.setAttribute("placeholder", " ");
        if (suche && el.isConnected) this.breite(el);
      }
    }

    aktiv(el) {
      const a = el && el.getAttribute("data-pebs-x");
      return a !== null && a !== undefined && a !== "aus";
    }

    // Schmale Felder bekommen ein kleineres ✕; in mehrzeiligen Feldern rückt es links neben den Rollbalken
    breite(el) {
      if (!PebsLeeren.feld(el) || !this.aktiv(el)) return;
      if (el.localName === "textarea") {
        const st = getComputedStyle(el);
        const rb = el.offsetWidth - el.clientWidth - (parseFloat(st.borderLeftWidth) || 0) - (parseFloat(st.borderRightWidth) || 0);
        const neu = rb > 0 ? `${rb}px` : "";
        if (el.style.getPropertyValue("--pebs-x-rb") !== neu) {
          if (neu) el.style.setProperty("--pebs-x-rb", neu);
          else el.style.removeProperty("--pebs-x-rb");
        }
        return;
      }
      const w = el.offsetWidth;
      if (w) el.toggleAttribute("data-pebs-x-eng", w < 110);
    }

    leer(el) {
      try {
        return el.matches(":placeholder-shown");
      } catch (e) {
        return !el.value;
      }
    }

    // Ist das ✕ gerade zu sehen?
    sichtbar(el, e) {
      if (!this.aktiv(el) || el.readOnly || el.disabled || this.leer(el)) return false;
      if (el.getAttribute("data-pebs-x") === "suche" || this.wurzel.activeElement === el) return true;
      if (!e || e.pointerType !== "mouse") return false;
      try {
        return matchMedia("(any-hover: hover)").matches;
      } catch (x) {
        return true;
      }
    }

    // Liegt der Zeiger auf dem ✕? Rechts im Feld, bei mehrzeiligen Feldern oben rechts
    imX(el, e) {
      const r = el.getBoundingClientRect();
      if (!r.width) return false;
      const st = getComputedStyle(el);
      const rechts = el.localName === "textarea" // mehrzeilig: links vom Rollbalken
        ? r.left + (parseFloat(st.borderLeftWidth) || 0) + el.clientWidth
        : r.right - (parseFloat(st.borderRightWidth) || 0);
      const breite = el.hasAttribute("data-pebs-x-eng") ? 26 : 34;
      if (e.clientX < rechts - breite || e.clientX > rechts + 1) return false;
      if (el.localName === "textarea") return e.clientY <= r.top + (parseFloat(st.borderTopWidth) || 0) + 34;
      return true;
    }

    runter(e) {
      this.treffer = null;
      const el = e.target;
      if (e.button || !PebsLeeren.feld(el) || !this.sichtbar(el, e) || !this.imX(el, e)) return;
      this.treffer = { el, fokus: this.wurzel.activeElement === el, zeit: Date.now() };
    }

    klick(e) {
      const t = this.treffer;
      this.treffer = null;
      if (!t || t.el !== e.target || e.button || Date.now() - t.zeit > 2500 || !this.imX(t.el, e)) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      this.leeren(t.el, t.fokus);
    }

    leeren(el, fokus) {
      el._pebsLeerAlt = el.value;
      el.value = "";
      this.melden(el, fokus);
      if (fokus && !el.isConnected) this.wiederfinden(el); // die Karte hat das Feld neu gezeichnet: dort weiterschreiben
    }

    // input sofort; change beim Verlassen des Felds wie beim Tippen – oder sofort, wenn es nicht ausgewählt ist
    melden(el, fokus) {
      let ereignis;
      try {
        ereignis = new InputEvent("input", { bubbles: true, composed: true, inputType: "deleteContentBackward" });
      } catch (x) {
        ereignis = new Event("input", { bubbles: true, composed: true });
      }
      el.dispatchEvent(ereignis);
      if (fokus && el.isConnected && this.wurzel.activeElement === el) el._pebsLeerOffen = true;
      else el.dispatchEvent(new Event("change", { bubbles: true }));
    }

    verlassen(el) {
      if (!el || !el._pebsLeerOffen) return;
      delete el._pebsLeerOffen;
      el.dispatchEvent(new Event("change", { bubbles: true }));
    }

    wiederfinden(alt) {
      const merkmal = (el) => [el.localName, el.type, el.name, el.getAttribute("class"),
        ...[...el.attributes].filter((a) => a.name.startsWith("data-") && !a.name.startsWith("data-pebs-x")).map((a) => `${a.name}=${a.value}`)].join("|");
      const m = merkmal(alt);
      const gleich = [...this.wurzel.querySelectorAll("input, textarea")].filter((el) => merkmal(el) === m);
      if (gleich.length === 1) {
        try {
          gleich[0].focus({ preventScroll: true });
        } catch (x) {
          /* nichts */
        }
      }
    }

    // Strg+Z gleich nach dem Leeren holt den Text zurück
    taste(e) {
      const el = e.target;
      if (!el || el._pebsLeerAlt === undefined || el.value !== "") return;
      if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || String(e.key).toLowerCase() !== "z") return;
      e.preventDefault();
      const alt = el._pebsLeerAlt;
      delete el._pebsLeerAlt;
      el.value = alt;
      const offen = el._pebsLeerOffen;
      delete el._pebsLeerOffen;
      el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
      if (!offen) el.dispatchEvent(new Event("change", { bubbles: true })); // war das Leeren schon gemeldet, auch das Zurückholen
    }

    // Maus über dem ✕: Hand als Zeiger, ✕ dunkler
    zeiger(e) {
      const el = e && e.pointerType === "mouse" && PebsLeeren.feld(e.target) && this.sichtbar(e.target, e) && this.imX(e.target, e)
        ? e.target : null;
      if (el === this.ueber) return;
      if (this.ueber) this.ueber.removeAttribute("data-pebs-x-ueber");
      this.ueber = el;
      if (el) el.setAttribute("data-pebs-x-ueber", "");
    }

    static stil() {
      const bild = (deckung) => `url("data:image/svg+xml,${encodeURIComponent(
        `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><circle cx='12' cy='12' r='10' fill='#7a7a7a' fill-opacity='${deckung}'/>`
        + "<path d='M8.2 8.2l7.6 7.6M15.8 8.2l-7.6 7.6' stroke='#fff' stroke-width='2.2' stroke-linecap='round'/></svg>")}")`;
      const v = '[data-pebs-x]:not([data-pebs-x="aus"]):not(:placeholder-shown):read-write';
      const zu = (z) => [`${v}:is(:focus, [data-pebs-x="suche"])${z}`];
      const ueber = (z) => [`${v}:hover${z}`];
      const regel = (sel, inhalt) => `${sel.join(", ")} { ${inhalt} }`;
      const an = `padding-right:30px !important; background-image:${bild(0.6)} !important; background-repeat:no-repeat !important;
        background-size:18px 18px !important; background-position:right 7px center !important; background-origin:padding-box !important;`;
      const eng = "padding-right:24px !important; background-size:15px 15px !important; background-position:right 5px center !important;";
      const oben = "background-position:right calc(7px + var(--pebs-x-rb, 0px)) top 7px !important;";
      const ohneDreher = "-webkit-appearance:none; appearance:none; margin:0;";
      return `
        ${regel(zu(""), an)}
        ${regel(zu("[data-pebs-x-eng]"), eng)}
        ${regel(zu("").map((s) => `textarea${s}`), oben)}
        ${regel(zu("[data-pebs-x-eng]").map((s) => `input[type="number"]${s}::-webkit-inner-spin-button`), ohneDreher)}
        @media (any-hover: hover) {
          ${regel(ueber(""), an)}
          ${regel(ueber("[data-pebs-x-eng]"), eng)}
          ${regel(ueber("").map((s) => `textarea${s}`), oben)}
          ${regel(ueber("[data-pebs-x-eng]").map((s) => `input[type="number"]${s}::-webkit-inner-spin-button`), ohneDreher)}
          ${v}[data-pebs-x-ueber] { cursor:pointer !important; background-image:${bild(0.9)} !important; }
        }
        textarea[data-pebs-x]:not([data-pebs-x="aus"]):read-write { padding-right:30px !important; }
        input[type="search"][data-pebs-x]:not([data-pebs-x="aus"])::-webkit-search-cancel-button { -webkit-appearance:none; appearance:none; display:none; }
      `;
    }
  }
  PebsLeeren.TYPEN = ["text", "search", "number", "email", "url", "tel", "password"];
  PebsLeeren.gebunden = new WeakMap();
  // ------------------------------------------------------------------ Ende „✕ zum Leeren“

  // ------------------------------------------------------------------ Markieren und kopieren (gleich in allen peBs-Karten)
  // Home Assistant sperrt im Dashboard das Markieren (hui-root: user-select:none). Der Baustein macht Texte und Zahlen der
  // Karte wieder markierbar (am Handy lange drücken, am Rechner ziehen oder doppelklicken); Knöpfe, Reiter und Schalter
  // bleiben ausgenommen. Solange etwas markiert oder ein Zettel offen ist, hält halten() das Neuzeichnen an und holt es
  // danach nach. Der Klick am Ende einer Markierung löst nichts aus. In Diagrammen öffnet ein Tipp auf einen Teil mit
  // data-tip (HTML) oder SVG-<title> einen Zettel mit den Werten: Er bleibt stehen, bis woanders getippt wird, lässt sich
  // markieren und kopiert mit „Kopieren“ alles. zeigen(html|{text}, ereignis, element[, behaelter]) öffnet ihn auch für eigene Tooltips.
  // Optionen: nurIn = nur diese Teile markierbar, tips = eigene Tooltips der Karte (bei offenem Zettel ausgeblendet),
  // aktionen = weitere Teile, die selbst etwas tun (dort kein Zettel), titel = auch der Hinweistext (title) von HTML-Teilen.
  class PebsMarkieren {
    constructor(wurzel, optionen = {}) {
      this.wurzel = wurzel;
      this.opt = optionen;
      this.wartet = new Map(); // aufgeschobenes Neuzeichnen, je Aufruf nur das letzte
      this.zettelEl = null;
      this.tippsBlatt = null;
      try {
        const blatt = new CSSStyleSheet();
        blatt.replaceSync(PebsMarkieren.stil(optionen));
        const neu = [blatt];
        if (optionen.tips) {
          this.tippsBlatt = new CSSStyleSheet();
          this.tippsBlatt.replaceSync(`${optionen.tips} { visibility:hidden !important; }`);
          this.tippsBlatt.disabled = true;
          neu.push(this.tippsBlatt);
        }
        wurzel.adoptedStyleSheets = [...(wurzel.adoptedStyleSheets || []), ...neu];
      } catch (e) {
        /* ältere Browser: ohne eigenen Stil */
      }
      if (!wurzel || typeof wurzel.addEventListener !== "function") return; // ohne echtes DOM (Tests)
      wurzel.addEventListener("pointerdown", (e) => this._runter(e), true);
      wurzel.addEventListener("click", (e) => this._klickVorher(e), true);
      wurzel.addEventListener("click", (e) => this._klickNachher(e));
      PebsMarkieren.global();
    }

    static stil(o) {
      return `${o.nurIn || ":host"} { -webkit-user-select:text; user-select:text; -webkit-touch-callout:default; }
      ${PebsMarkieren.NICHT_MARKIERBAR} { -webkit-user-select:none; user-select:none; }
      input, textarea, [contenteditable]:not([contenteditable="false"]) { -webkit-user-select:text; user-select:text; }
      .pebs-mk-zettel { position:absolute; z-index:30; box-sizing:border-box; min-width:130px; max-width:min(300px, calc(100% - 8px));
        padding:8px 10px 6px; border-radius:10px; border:1px solid var(--divider-color, #ddd); text-align:left; white-space:normal;
        background:var(--card-background-color, var(--ha-card-background, #fff)); color:var(--primary-text-color, #212121);
        box-shadow:0 4px 14px rgba(0,0,0,.22); font-size:.82rem; line-height:1.4; font-weight:normal; letter-spacing:normal;
        -webkit-user-select:text; user-select:text; pointer-events:auto; cursor:auto; }
      .pebs-mk-inhalt { overflow-wrap:anywhere; }
      .pebs-mk-inhalt.pebs-mk-text { white-space:pre-line; }
      .pebs-mk-leiste { display:flex; justify-content:flex-end; gap:6px; margin-top:6px; }
      .pebs-mk-zettel button { all:unset; display:inline-flex; align-items:center; box-sizing:border-box; padding:3px 10px; min-height:26px;
        border-radius:13px; border:1px solid var(--divider-color, #ddd); font:inherit; font-size:.78rem; line-height:1.2;
        color:var(--primary-color, #03a9f4); background:transparent; cursor:pointer; -webkit-user-select:none; user-select:none; }
      .pebs-mk-zettel button:focus-visible { outline:2px solid var(--primary-color, #03a9f4); outline-offset:1px; }
      .pebs-mk-zettel button.pebs-mk-zu { color:var(--secondary-text-color, #727272); }`;
    }

    // Markierter Text in dieser Karte?
    markiert() {
      let s = null;
      try {
        s = this.wurzel.getSelection ? this.wurzel.getSelection() : document.getSelection();
      } catch (e) {
        s = null;
      }
      if (!s || s.isCollapsed || !s.rangeCount || !String(s).trim()) return false;
      const drin = (n) => !!n && (n === this.wurzel.host || this.wurzel.contains(n));
      if (drin(s.anchorNode) || drin(s.focusNode)) return true;
      try {
        const r = s.getComposedRanges ? s.getComposedRanges({ shadowRoots: [this.wurzel] })[0] : null;
        return !!r && (drin(r.startContainer) || drin(r.endContainer));
      } catch (e) {
        return false;
      }
    }

    belegt() {
      if (this.zettelEl && !this.zettelEl.isConnected) this.zettelZu(false);
      return !!this.zettelEl || this.markiert();
    }

    // Am Anfang des Neuzeichnens: if (this._mk.halten(() => this._render())) return; – später kommt jeder Aufruf einmal dran
    halten(weiter) {
      if (!this.belegt()) return false;
      const k = String(weiter);
      this.wartet.delete(k);
      this.wartet.set(k, weiter);
      PebsMarkieren.wartende.add(this);
      return true;
    }

    nachholen() {
      if (PebsMarkieren.unten || this.belegt()) return;
      PebsMarkieren.wartende.delete(this);
      const alle = [...this.wartet.values()];
      this.wartet.clear();
      alle.forEach((f) => {
        try {
          f();
        } catch (e) {
          console.error(e);
        }
      });
    }

    // Knopf antippen beendet die Markierung, damit er wirkt; in Text tippen erledigt der Browser selbst
    _runter(e) {
      if (e.button || !this.markiert()) return;
      let weg = !!this.opt.nurIn;
      for (const el of e.composedPath()) {
        if (el === this.wurzel) break;
        if (!el || el.nodeType !== 1) continue;
        if (el.matches(PebsMarkieren.STEUERUNG)) {
          weg = true;
          break;
        }
        const st = getComputedStyle(el);
        const us = st.userSelect || st.webkitUserSelect;
        if (us && us !== "auto") {
          weg = us === "none";
          break;
        }
      }
      if (weg) {
        try {
          document.getSelection().removeAllRanges();
        } catch (e2) {
          /* nichts */
        }
      }
    }

    // Ende einer Markierung (ziehen, doppelt oder dreifach klicken): nicht auf- und zuklappen oder auswählen
    _klickVorher(e) {
      if (e.button || !this.markiert()) return;
      let zusammenfassung = false;
      for (const el of e.composedPath()) {
        if (el === this.wurzel) break;
        if (!el || el.nodeType !== 1) continue;
        if (el.matches(PebsMarkieren.STEUERUNG)) return;
        if (el.localName === "summary") zusammenfassung = true;
      }
      e.stopImmediatePropagation();
      e.stopPropagation();
      if (zusammenfassung) e.preventDefault();
    }

    _klickNachher(e) {
      if (e.button || this.markiert()) return;
      let quelle = null;
      for (const el of e.composedPath()) {
        if (el === this.wurzel) break;
        if (!el || el.nodeType !== 1) continue;
        if (el.classList.contains("pebs-mk-zettel") || el.matches(PebsMarkieren.AKTION)) return;
        if (this.opt.aktionen && el.matches(this.opt.aktionen)) return;
        if (!quelle) quelle = PebsMarkieren.quelle(el, this.opt.titel);
      }
      if (!quelle) return;
      // erst nach den Klick-Handlern der Karte: zeichnet sie dabei neu, war es eine Aktion – dann kein Zettel
      const pfad = e.composedPath();
      const ort = { clientX: e.clientX, clientY: e.clientY, composedPath: () => pfad };
      setTimeout(() => {
        if (quelle.el.isConnected && !this.markiert()) {
          this.zeigen(quelle.html != null ? quelle.html : { text: quelle.text }, ort, quelle.el);
        }
      }, 0);
    }

    static quelle(el, mitTitel) {
      const tip = el.getAttribute("data-tip");
      if (tip && tip.trim()) return { el, html: tip };
      if (typeof SVGElement !== "undefined" && el instanceof SVGElement) {
        const t = [...el.children].find((k) => k.localName === "title");
        const text = t ? t.textContent.trim() : "";
        if (text) return { el, text };
      }
      const titel = mitTitel ? (el.getAttribute("title") || "").trim() : "";
      return titel ? { el, text: titel } : null;
    }

    // Zettel mit den Werten (html: Text mit HTML der Karte, sonst { text }); behaelter: wohin (auch die Wurzel selbst)
    zeigen(inhaltWert, ereignis, el, behaelter) {
      this.zettelZu(false);
      const pfad = ereignis && ereignis.composedPath ? ereignis.composedPath() : [];
      // Kind ohne eigenes Schatten-DOM (dort würde der Zettel nicht gezeigt), sonst die Wurzel selbst
      const ohne = (x) => x && x.nodeType === 1 && !x.shadowRoot && !/^(style|link|script|template)$/.test(x.localName);
      behaelter = behaelter
        || pfad.find((x) => x && x.localName === "ha-card" && this.wurzel.contains(x))
        || (el && el.closest && el.closest("ha-card"))
        || this.wurzel.querySelector("ha-card")
        || [...this.wurzel.children].find(ohne)
        || this.wurzel;
      const mass = behaelter.host || behaelter; // an der Wurzel selbst: an der Karte messen
      const z = document.createElement("div");
      z.className = "pebs-mk-zettel";
      z.setAttribute("role", "dialog");
      z.setAttribute("aria-label", "Werte");
      z.innerHTML = '<div class="pebs-mk-inhalt"></div><div class="pebs-mk-leiste">'
        + '<button type="button" class="pebs-mk-kopieren">Kopieren</button>'
        + '<button type="button" class="pebs-mk-zu" title="Schließen" aria-label="Schließen">✕</button></div>';
      const inhalt = z.firstElementChild;
      if (typeof inhaltWert === "string") inhalt.innerHTML = inhaltWert;
      else {
        inhalt.textContent = (inhaltWert && inhaltWert.text) || "";
        inhalt.classList.add("pebs-mk-text");
      }
      z.querySelector(".pebs-mk-kopieren").addEventListener("click", async (ev) => {
        ev.stopPropagation();
        const k = ev.currentTarget;
        const ok = await PebsMarkieren.kopieren(inhalt.innerText.trim());
        k.textContent = ok ? "✓ Kopiert" : "✗ Nicht kopiert";
        clearTimeout(k._uhr);
        k._uhr = setTimeout(() => { k.textContent = "Kopieren"; }, 1800);
      });
      z.querySelector(".pebs-mk-zu").addEventListener("click", (ev) => {
        ev.stopPropagation();
        this.zettelZu();
      });
      if (getComputedStyle(mass).position === "static") mass.style.position = "relative";
      behaelter.appendChild(z);
      this.zettelEl = z;
      PebsMarkieren.offen.add(this);
      if (this.tippsBlatt) this.tippsBlatt.disabled = false;
      this._legen(z, mass, ereignis, el);
    }

    _legen(z, b, e, el) {
      const er = el && el.getBoundingClientRect ? el.getBoundingClientRect() : b.getBoundingClientRect();
      const x = e && e.clientX ? e.clientX : er.left + er.width / 2;
      const y = e && e.clientY ? e.clientY : er.top + er.height / 2;
      const br = b.getBoundingClientRect();
      const ox = br.left + b.clientLeft;
      const oy = br.top + b.clientTop;
      const zb = z.offsetWidth;
      const zh = z.offsetHeight;
      const bb = b.clientWidth;
      const bh = b.clientHeight;
      const links = Math.max(4, Math.min(x - ox - zb / 2, bb - zb - 4));
      let oben = y - oy + 16;
      if (oben + zh > bh - 4 && y - oy - zh - 16 >= 4) oben = y - oy - zh - 16;
      const st = getComputedStyle(b);
      const schneidet = st.overflowX !== "visible" || st.overflowY !== "visible";
      if (schneidet && (oben + zh > bh - 2 || oben < 2 || zb > bb - 8)) {
        // Karte zu klein und schneidet ab: über allem am Bildschirm festmachen
        z.style.position = "fixed";
        const fl = Math.max(4, Math.min(x - zb / 2, window.innerWidth - zb - 4));
        const fo = y + 16 + zh > window.innerHeight - 4 ? Math.max(4, y - zh - 16) : y + 16;
        z.style.left = `${fl}px`;
        z.style.top = `${fo}px`;
        const ist = z.getBoundingClientRect(); // ein Vorfahr mit transform verschiebt „fixed“ – ausgleichen
        z.style.left = `${2 * fl - ist.left}px`;
        z.style.top = `${2 * fo - ist.top}px`;
        return;
      }
      z.style.left = `${links}px`;
      z.style.top = `${oben}px`;
    }

    zettelZu(nachholen = true) {
      if (this.zettelEl) this.zettelEl.remove();
      this.zettelEl = null;
      PebsMarkieren.offen.delete(this);
      if (this.tippsBlatt) this.tippsBlatt.disabled = true;
      if (nachholen) PebsMarkieren.spaeter();
    }

    static async kopieren(text) {
      try {
        if (navigator.clipboard && window.isSecureContext) {
          await navigator.clipboard.writeText(text);
          return true;
        }
      } catch (e) {
        /* weiter mit dem alten Weg */
      }
      const feld = document.createElement("textarea");
      feld.value = text;
      feld.setAttribute("readonly", "");
      feld.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;";
      document.body.appendChild(feld);
      feld.select();
      let ok = false;
      try {
        ok = document.execCommand("copy");
      } catch (e) {
        ok = false;
      }
      feld.remove();
      return ok;
    }

    static spaeter(ms = 150) {
      clearTimeout(PebsMarkieren.uhr);
      PebsMarkieren.uhr = setTimeout(() => [...PebsMarkieren.wartende].forEach((m) => m.nachholen()), ms);
    }

    static global() {
      if (PebsMarkieren.bereit || typeof document === "undefined" || typeof document.addEventListener !== "function") return;
      PebsMarkieren.bereit = true;
      document.addEventListener("selectionchange", () => PebsMarkieren.spaeter());
      window.addEventListener("pointerdown", (e) => {
        PebsMarkieren.unten = true;
        const pfad = e.composedPath();
        [...PebsMarkieren.offen].forEach((m) => {
          if (!pfad.includes(m.zettelEl)) m.zettelZu();
        });
        // Tipp außerhalb einer wartenden Karte beendet deren Markierung – wo nichts markierbar ist, hebt der Browser
        // sie sonst nicht auf und die Karte bliebe angehalten
        if (!e.button) {
          [...PebsMarkieren.wartende].forEach((m) => {
            if (!pfad.includes(m.wurzel.host) && m.markiert()) {
              try {
                document.getSelection().removeAllRanges();
              } catch (e2) {
                /* nichts */
              }
            }
          });
        }
      }, true);
      const hoch = () => {
        PebsMarkieren.unten = false;
        PebsMarkieren.spaeter(300);
      };
      window.addEventListener("pointerup", hoch, true);
      window.addEventListener("pointercancel", hoch, true);
      window.addEventListener("keydown", (e) => {
        if (e.key === "Escape") [...PebsMarkieren.offen].forEach((m) => m.zettelZu());
      }, true);
    }
  }
  PebsMarkieren.wartende = new Set();
  PebsMarkieren.offen = new Set();
  PebsMarkieren.unten = false;
  PebsMarkieren.LEER = { halten: () => false, zeigen() {}, zettelZu() {}, markiert: () => false };
  PebsMarkieren.STEUERUNG = "button, a[href], input, select, textarea, label, option, [role=tab], [role=link], [role=menuitem], "
    + "[role=option], [role=checkbox], [role=switch], [role=slider], [contenteditable]:not([contenteditable=false]), ha-icon-button, "
    + "ha-button, mwc-button, ha-switch, ha-checkbox, ha-radio, ha-select, ha-textfield, ha-slider, ha-formfield";
  PebsMarkieren.AKTION = `${PebsMarkieren.STEUERUNG}, summary, [role=button], [data-aktion], [data-action], [data-a], [data-tab], [data-pick], [onclick]`;
  PebsMarkieren.NICHT_MARKIERBAR = "button, label, select, option, [role=tab], [role=switch], [role=checkbox], [draggable=true], "
    + "ha-icon, ha-svg-icon, ha-state-icon, ha-icon-button, ha-button, mwc-button, ha-switch, ha-checkbox, ha-radio, ha-slider, ha-select";
  // ------------------------------------------------------------------ Ende „Markieren und kopieren“

  // ------------------------------------------------------------------ Weitergeben (gleich in allen peBs-Karten)
  // Unter jeder Einschätzung und jedem Eintrag – Befunden, Hinweisen, Empfehlungen, Fristen, Buchungen, Antworten von
  // Claude … – stehen vier Knöpfe: „Kopieren“ legt Titel und Text in die Zwischenablage (auch ohne HTTPS). „Teilen“ schickt
  // sie an eine App: in der Android-App von Home Assistant über die Android-Auswahl „Teilen mit …“ (ein intent:-Link, den
  // die App an Android weiterreicht), im Browser mit HTTPS über die Teilen-Funktion des Systems, sonst wird kopiert.
  // „Als Aufgabe“ öffnet das Formular „Neue Aufgabe“ von peBs Familienaufgaben vorausgefüllt über der Seite (ohne
  // Familienaufgaben fehlt der Knopf). „Claude fragen“ schickt eine Frage samt Text des Eintrags an den peBs Assistenten
  // (Dienst frage); dieselbe Claude-Aufgabe, die dort die Dokumente auswertet, beantwortet sie. Frage, Stand und Antwort
  // stehen danach unter dem Eintrag (Websocket pebs_assistent/fragen) – die Antwort wieder mit Kopieren, Teilen, Als
  // Aufgabe. Unter der letzten Antwort steht „Antworten“: Das Feld öffnet sich genau dort, die Antwort geht mit
  // antwort_auf als weitere Frage zum selben Eintrag (Assistent ab 1.68.0). Mit erledigen = { domain, ziel, was } – nur
  // bei Einträgen, die sich abhaken lassen, z. B. offenen Hinweisen – darf Claude den Eintrag abhaken, wenn die Frage
  // sagt, dass er erledigt ist: Der Assistent ruft dann <domain>.eintrag_erledigt auf (ziel, auftrag, grund, antwort →
  // ok, text, ziele); das Ergebnis steht unter der Antwort, mit „Rückgängig“ (Dienst auftrag, aktion erledigt_zurueck).
  // Angelegte Aufgaben merkt sich peBs Familienaufgaben (ab 1.13.0, Feld „verweis“ = Schlüssel des Eintrags,
  // Dienst verweise): Unter dem Eintrag steht dann auf jedem Gerät „Als Aufgabe angelegt: …“ mit Link, erledigte mit
  // „erledigt“, gelöschte nicht mehr (bei älteren Fassungen nur auf dem Gerät, das sie angelegt hat).
  // Karte: PebsWeitergeben.knoepfe(this, { id, titel, text, quelle, tags, aufgabe, notiz, kopieren, betreff, frist,
  // geplant, fragen, dom }[, { klasse, kompakt }]) gibt die Leiste als HTML zurück – id = fester Schlüssel des Eintrags
  // (sonst der Titel), quelle = Name der Integration, aufgabe = Titel der Aufgabe (sonst titel), notiz = Notiz der Aufgabe
  // (sonst Titel, Text und Herkunft), kopieren = nur dieser Text beim Kopieren, frist bzw. geplant = Frist bzw. Termin der
  // Aufgabe (JJJJ-MM-TT; vergangene Daten bleiben leer), fragen: false = ohne „Claude fragen“ (z. B. wo die Karte eigene
  // Rückfragen hat), dom: true bzw. ein CSS-Selektor = den Text erst beim Tippen aus dem umgebenden Bereich lesen (was
  // dort zu sehen ist, ohne Knöpfe und Eingabefelder) – für Abschnitte, deren Text sich schwer zusammensetzen lässt.
  // Klicks und Eingaben fängt der Baustein selbst an this.shadowRoot ab, in der Erfassungsphase – so klappt ein
  // umgebender Klick-Bereich nichts auf oder zu. PebsWeitergeben.text(...teile) setzt Zeilen ohne leere Teile zusammen.
  class PebsWeitergeben {
    static knoepfe(karte, e, opt = {}) {
      if (!karte || !e || !(e.titel || e.text)) return "";
      const k = PebsWeitergeben.schluessel(e);
      PebsWeitergeben.ablegen(karte, k, e);
      PebsWeitergeben.binden(karte);
      if (!PebsWeitergeben.karten) PebsWeitergeben.karten = new Set();
      PebsWeitergeben.karten.add(karte);
      PebsWeitergeben.verweiseLaden(karte);
      const esc = PebsWeitergeben.esc;
      const knopf = (art, icon, text, hinweis) => `<button type="button" class="pebs-wg-knopf" data-pebs-wg="${art}" data-pebs-wg-k="${k}" title="${esc(hinweis)}"><ha-icon icon="${icon}"></ha-icon><span>${text}</span></button>`;
      const fragen = PebsWeitergeben.fragenDa(karte, e);
      if (fragen) PebsWeitergeben.fragenLaden(karte, e.quelle);
      const klassen = ["pebs-wg", opt.klasse || "", opt.kompakt ? "pebs-wg-kompakt" : ""].filter(Boolean).join(" ");
      return `<div class="${esc(klassen)}" data-pebs-wg-leiste="${k}">`
        + knopf("kopieren", "mdi:content-copy", "Kopieren", "Text in die Zwischenablage kopieren")
        + knopf("teilen", "mdi:share-variant", "Teilen", "An eine App senden, z. B. WhatsApp oder E-Mail")
        + (PebsWeitergeben.aufgabenDa(karte) ? knopf("aufgabe", "mdi:clipboard-plus-outline", "Als Aufgabe", "Als Aufgabe in peBs Familienaufgaben anlegen – das Formular öffnet sich vorausgefüllt") : "")
        + (fragen ? knopf("fragen", "mdi:chat-question-outline", "Claude fragen", "Frage zu diesem Eintrag an Claude – die Antwort erscheint hier") : "")
        + `<div class="pebs-wg-unten" data-pebs-wg-unten="${k}">${PebsWeitergeben.untenHtml(karte, k, e)}</div></div>`;
    }

    // Zeilen zusammensetzen: leere Teile fallen weg, Listen werden aufgelöst
    static text(...teile) {
      return teile.flat(3).map((t) => (t === null || t === undefined || t === false ? "" : String(t).trim())).filter(Boolean).join("\n");
    }

    static schluessel(e) {
      const s = `${e.quelle || ""}|${e.id || e.titel || e.text || ""}`;
      let h = 0x811c9dc5;
      for (let i = 0; i < s.length; i += 1) {
        h ^= s.charCodeAt(i);
        h = Math.imul(h, 0x01000193) >>> 0;
      }
      return `w${h.toString(36)}`;
    }

    static ablegen(karte, k, e) {
      if (!karte.__pebsWg) karte.__pebsWg = new Map();
      const m = karte.__pebsWg;
      m.delete(k);
      m.set(k, e);
      if (m.size > 800) [...m.keys()].slice(0, 400).forEach((alt) => m.delete(alt));
    }

    static binden(karte) {
      const w = karte.shadowRoot;
      if (!w || typeof w.addEventListener !== "function") return;
      if (!w.__pebsWgBlatt) {
        try {
          w.__pebsWgBlatt = new CSSStyleSheet();
          w.__pebsWgBlatt.replaceSync(PebsWeitergeben.STIL);
        } catch (x) {
          w.__pebsWgBlatt = "ohne"; // ältere Browser: ohne eigenen Stil
        }
      }
      // Setzt eine Karte ihre Stile später neu, den eigenen wieder dazunehmen
      if (w.__pebsWgBlatt !== "ohne" && Array.isArray(w.adoptedStyleSheets) && !w.adoptedStyleSheets.includes(w.__pebsWgBlatt)) {
        try {
          w.adoptedStyleSheets = [...w.adoptedStyleSheets, w.__pebsWgBlatt];
        } catch (x) {
          /* ohne eigenen Stil */
        }
      }
      if (w.__pebsWgAn) return;
      w.__pebsWgAn = true;
      w.addEventListener("click", (ev) => {
        const el = ev.target && ev.target.closest ? ev.target.closest("[data-pebs-wg]") : null;
        if (el) {
          ev.preventDefault();
          ev.stopPropagation();
          PebsWeitergeben.klick(karte, el);
        } else if (ev.target && ev.target.closest && ev.target.closest(".pebs-wg-form")) {
          ev.stopPropagation(); // Tipp ins Frage-Feld: nichts auf- oder zuklappen
        }
      }, true);
      // Eingaben im Frage-Feld merken (übersteht das Neuzeichnen der Karte) und nicht an die Karte weitergeben
      const eingabe = (ev) => {
        const el = ev.target;
        if (!el || !el.dataset || !el.dataset.pebsWgFeld) return;
        ev.stopPropagation();
        const f = karte.__pebsWgFrage;
        if (f) f[el.dataset.pebsWgFeld] = el.value;
        PebsWeitergeben.schreibmarke(karte, el);
      };
      w.addEventListener("input", eingabe, true);
      w.addEventListener("change", eingabe, true);
      w.addEventListener("keydown", (ev) => {
        if (ev.target && ev.target.dataset && ev.target.dataset.pebsWgFeld) ev.stopPropagation();
      }, true);
      ["focusin", "keyup", "pointerup"].forEach((art) => w.addEventListener(art, (ev) => PebsWeitergeben.schreibmarke(karte, ev.target), true));
      // Verlässt man das Frage-Feld selbst (es ist danach noch da), bleibt es beim Neuzeichnen unausgewählt
      w.addEventListener("focusout", (ev) => {
        const el = ev.target;
        if (!el || !el.dataset || el.dataset.pebsWgFeld !== "text") return;
        setTimeout(() => {
          const f = karte.__pebsWgFrage;
          if (f && el.isConnected && w.activeElement !== el) f.tippt = 0;
        }, 0);
      }, true);
      // Zeichnet die Karte neu, während im Frage-Feld getippt wird: Feld wieder auswählen, Schreibmarke an dieselbe Stelle
      if (!w.__pebsWgBeobachter && typeof MutationObserver === "function") {
        w.__pebsWgBeobachter = new MutationObserver(() => {
          const f = karte.__pebsWgFrage;
          if (!f || !f.tippt || Date.now() - f.tippt > 300000) return;
          const feld = w.querySelector(`[data-pebs-wg-unten="${f.k}"] textarea`);
          if (!feld || w.activeElement === feld || (w.activeElement && w.activeElement !== feld)) return;
          const pos = Math.min(typeof f.pos === "number" ? f.pos : feld.value.length, feld.value.length);
          try {
            feld.focus({ preventScroll: true }); // löst „focusin“ aus und würde die Stelle überschreiben – daher vorher gemerkt
            feld.setSelectionRange(pos, pos);
            f.pos = pos;
          } catch (x) {
            /* Feld nicht auswählbar */
          }
        });
        w.__pebsWgBeobachter.observe(w, { childList: true, subtree: true });
      }
    }

    // Merkt, dass im Frage-Feld getippt wird, und wo die Schreibmarke steht
    static schreibmarke(karte, el) {
      if (!el || !el.dataset || el.dataset.pebsWgFeld !== "text") return;
      const f = karte.__pebsWgFrage;
      if (!f) return;
      f.tippt = Date.now();
      if (typeof el.selectionStart === "number") f.pos = el.selectionStart;
    }

    static async klick(karte, el) {
      const art = el.dataset.pebsWg;
      if (art === "oeffnen") {
        PebsWeitergeben.navigieren(el.getAttribute("href"));
        return;
      }
      if (el.disabled) return;
      const k = el.dataset.pebsWgK;
      const e = karte.__pebsWg && karte.__pebsWg.get(k);
      if (art === "frage-weg") {
        await PebsWeitergeben.frageWeg(karte, el);
        return;
      }
      if (art === "erledigt-zurueck") {
        await PebsWeitergeben.erledigtZurueck(karte, el);
        return;
      }
      if (!e) return;
      if (e.dom) {
        e.text = PebsWeitergeben.bereichText(el, e);
        if (e.text.startsWith(`${e.titel}\n`)) e.text = e.text.slice(e.titel.length + 1);
      }
      if (art === "kopieren") {
        const ok = await PebsWeitergeben.kopieren(PebsWeitergeben.kopierText(e));
        PebsWeitergeben.meldung(karte, el, ok ? "Kopiert" : "Kopieren ging nicht", ok);
      } else if (art === "teilen") {
        await PebsWeitergeben.teilen(karte, el, e);
      } else if (art === "aufgabe") {
        await PebsWeitergeben.alsAufgabe(karte, el, e, k);
      } else if (art === "fragen") {
        PebsWeitergeben.fragenFormular(karte, k);
      } else if (art === "antworten") {
        PebsWeitergeben.fragenFormular(karte, k, el.dataset.pebsWgQ || "");
      } else if (art === "fragen-zu") {
        karte.__pebsWgFrage = null;
        PebsWeitergeben.aktualisieren(karte, k);
      } else if (art === "senden") {
        await PebsWeitergeben.fragenSenden(karte, el, e, k);
      }
    }

    // Sichtbarer Text des Bereichs um die Leiste (ohne Knöpfe, Felder, Symbole und Erklärungen)
    static bereichText(el, e) {
      const leiste = el && el.closest ? el.closest("[data-pebs-wg-leiste]") : null;
      if (!leiste) return e.text || "";
      const wurzel = (typeof e.dom === "string" && leiste.closest(e.dom)) || leiste.parentElement;
      return PebsWeitergeben.domText(wurzel);
    }

    static domText(wurzel) {
      if (!wurzel) return "";
      const BLOCK = /^(DIV|P|LI|TR|H[1-6]|SECTION|TABLE|THEAD|TBODY|UL|OL|DL|DT|DD|DETAILS|SUMMARY|FIGURE|ARTICLE|HEADER|FOOTER|BLOCKQUOTE|PRE|HA-CARD)$/;
      const WEG = /^(BUTTON|SELECT|OPTION|INPUT|TEXTAREA|SCRIPT|STYLE|SVG|HA-ICON|DATALIST|TEMPLATE|CANVAS|IMG)$/;
      // Anzeigeart laut Stil: Ausgeblendetes fällt weg; Kästchen in der Zeile (Chips, Marken) bekommen Abstand
      const anzeige = (n) => {
        try {
          return typeof getComputedStyle === "function" && n.isConnected ? getComputedStyle(n).display || "" : "";
        } catch (_) {
          return "";
        }
      };
      let aus = "";
      const gehe = (n) => {
        if (n.nodeType === 3) {
          aus += n.nodeValue.replace(/\s+/g, " ");
          return;
        }
        if (n.nodeType !== 1) return;
        const t = String(n.tagName).toUpperCase();
        const kl = n.classList;
        if (WEG.test(t) || (kl && (kl.contains("pebs-wg") || kl.contains("pebs-hilfe") || kl.contains("pebs-mk-zettel")))) return;
        if (t === "BR") {
          aus += "\n";
          return;
        }
        const d = n === wurzel ? "" : anzeige(n);
        if (d === "none") return;
        const block = BLOCK.test(t);
        const kaestchen = !block && d !== "" && d !== "inline" && d !== "contents" && !/^table-/.test(d);
        if (block) aus += "\n";
        else if (kaestchen) aus += " ";
        if (t === "DETAILS" && !n.open) {
          const kopf = [...n.children].find((c) => String(c.tagName).toUpperCase() === "SUMMARY");
          if (kopf) gehe(kopf);
          aus += "\n";
          return;
        }
        n.childNodes.forEach(gehe);
        if (t === "TH") aus += ": ";
        else if (t === "TD") aus += "  ";
        if (block) aus += "\n";
        else if (kaestchen) aus += " ";
      };
      gehe(wurzel);
      return aus.split("\n").map((z) => z.replace(/[ \t]+/g, " ").trim()).filter(Boolean).join("\n");
    }

    static kopierText(e) {
      if (e.kopieren !== undefined && e.kopieren !== null) return String(e.kopieren);
      return [e.titel, e.text].map((x) => String(x || "").trim()).filter(Boolean).join("\n\n");
    }

    static teilText(e) {
      const teile = [e.titel, e.text].map((x) => String(x || "").trim()).filter(Boolean);
      if (e.quelle) teile.push(`– aus ${e.quelle} (Home Assistant)`);
      return teile.join("\n\n");
    }

    static kuerzen(t, n) {
      const x = String(t || "").trim();
      return x.length <= n ? x : `${x.slice(0, n - 1).trimEnd()}…`;
    }

    // Zwischenablage – ohne HTTPS (lokale Adresse, VPN) gibt es navigator.clipboard nicht, dann über ein Textfeld
    static async kopieren(text) {
      try {
        if (navigator.clipboard && window.isSecureContext) {
          await navigator.clipboard.writeText(text);
          return true;
        }
      } catch (x) {
        /* weiter mit dem alten Weg */
      }
      const feld = document.createElement("textarea");
      feld.value = text;
      feld.setAttribute("readonly", "");
      feld.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;";
      document.body.appendChild(feld);
      feld.select();
      try {
        feld.setSelectionRange(0, text.length);
      } catch (x) {
        /* nicht überall nötig */
      }
      let ok = false;
      try {
        ok = document.execCommand("copy");
      } catch (x) {
        ok = false;
      }
      feld.remove();
      return ok;
    }

    // Android-App von Home Assistant (WebView mit der Schnittstelle „externalApp“)
    static androidApp() {
      const ua = (typeof navigator !== "undefined" && navigator.userAgent) || "";
      return !!window.externalApp || (/Android/i.test(ua) && /Home ?Assistant\//i.test(ua));
    }

    // Die WebView der Android-App kennt navigator.share nicht – dort öffnet ein intent:-Link die Auswahl „Teilen mit …“
    static async teilen(karte, el, e) {
      const titel = e.betreff || e.titel || "";
      const text = PebsWeitergeben.teilText(e);
      if (PebsWeitergeben.androidApp()) {
        const k = encodeURIComponent;
        window.location.href = `intent:#Intent;action=android.intent.action.SEND;type=text/plain;S.android.intent.extra.SUBJECT=${k(titel)};S.android.intent.extra.TEXT=${k(text)};end`;
        return;
      }
      if (navigator.share) {
        try {
          await navigator.share({ title: titel, text });
          return;
        } catch (err) {
          if (err && err.name === "AbortError") return; // Auswahl geschlossen
        }
      }
      const ok = await PebsWeitergeben.kopieren(text);
      PebsWeitergeben.meldung(karte, el, ok ? "Kopiert – in der App einfügen" : "Teilen geht hier nicht", ok);
    }

    static aufgabenDa(karte) {
      const h = karte && karte._hass;
      return !!((h && h.services && h.services.familienaufgaben)
        || (typeof customElements !== "undefined" && customElements.get(PebsWeitergeben.FA_KARTE)));
    }

    // Sprunglink zur Aufgabe auf der Seite mit der Karte von peBs Familienaufgaben (Option „Link“ der Integration)
    static faLink(hass, id) {
      const st = (hass && hass.states) || {};
      let s = st["sensor.familienaufgaben"];
      if (!s) {
        const n = Object.keys(st).find((x) => x.startsWith("sensor.familienaufgaben") && "in_planung" in ((st[x] && st[x].attributes) || {}));
        s = n ? st[n] : null;
      }
      const basis = (s && s.attributes && s.attributes.link) || "/familienaufgaben";
      return `${basis}${basis.includes("?") ? "&" : "?"}aufgabe=${encodeURIComponent(id)}`;
    }

    // Formular von peBs Familienaufgaben vorausgefüllt über dieser Seite (ab Familienaufgaben 1.10.0); ältere Fassungen
    // legen nach Rückfrage direkt an. Abbrechen, Schließen oder die Zurück-Taste legen nichts an.
    static async alsAufgabe(karte, el, e, k) {
      const hass = karte._hass;
      const vorlage = {
        titel: PebsWeitergeben.kuerzen(String(e.aufgabe || e.titel || e.text || "").replace(/\s+/g, " "), 120),
        notiz: PebsWeitergeben.kuerzen(e.notiz || PebsWeitergeben.teilText(e), 5000),
        tags: Array.isArray(e.tags) ? e.tags : e.tags ? [e.tags] : [],
        quelle: e.quelle || "",
        verweis: k,
      };
      const tag = (x) => (/^\d{4}-\d{2}-\d{2}$/.test(String(x || "")) ? String(x) : "");
      if (tag(e.frist)) vorlage.frist = tag(e.frist);
      if (tag(e.geplant)) vorlage.geplant = tag(e.geplant);
      const K = typeof customElements !== "undefined" ? customElements.get(PebsWeitergeben.FA_KARTE) : null;
      let r = null;
      el.disabled = true;
      try {
        if (K && typeof K.neueAufgabe === "function") {
          r = await K.neueAufgabe(hass, vorlage); // null = abgebrochen
        } else if (hass && hass.services && hass.services.familienaufgaben && hass.services.familienaufgaben.speichern) {
          // eslint-disable-next-line no-alert
          if (!confirm(`Aufgabe „${vorlage.titel}“ in peBs Familienaufgaben anlegen?`)) return;
          const aufgabe = { titel: vorlage.titel, notiz: vorlage.notiz, tags: vorlage.tags, verweis: k };
          if (vorlage.frist && vorlage.frist >= PebsWeitergeben.heute()) aufgabe.frist = vorlage.frist;
          if (vorlage.geplant && vorlage.geplant >= PebsWeitergeben.heute()) aufgabe.geplant = vorlage.geplant;
          const w = await hass.callWS({ type: "call_service", domain: "familienaufgaben", service: "speichern", service_data: { aufgabe }, return_response: true });
          const a = (w && w.response) || {};
          if (!a.ok || !a.aufgabe) throw new Error(a.fehler || "Speichern ging nicht.");
          r = { id: a.aufgabe.id, titel: a.aufgabe.titel };
          PebsWeitergeben.meldung(karte, el, "Aufgabe angelegt", true);
        } else {
          PebsWeitergeben.meldung(karte, el, "peBs Familienaufgaben fehlt", false);
        }
      } catch (err) {
        PebsWeitergeben.meldung(karte, el, `Ging nicht: ${(err && err.message) || err}`, false);
      } finally {
        el.disabled = false;
      }
      if (r && r.id) {
        const mitVerweis = !!(hass && hass.services && hass.services.familienaufgaben && hass.services.familienaufgaben.verweise);
        PebsWeitergeben.merken(k, { id: r.id, titel: r.titel || vorlage.titel, link: r.link || PebsWeitergeben.faLink(hass, r.id), verweis: mitVerweis });
        PebsWeitergeben.aktualisieren(karte, k);
        PebsWeitergeben.verweiseLaden(karte, true);
      }
    }

    static heute() {
      const d = new Date();
      return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    }

    // Angelegte Aufgaben aus peBs Familienaufgaben (ab 1.13.0): Verweis → { id, titel, status, link } – für alle Karten
    // der Seite zusammen, höchstens einmal je Minute (sofort = nach dem Anlegen); ohne den Dienst bleibt es beim Gerät
    static async verweiseLaden(karte, sofort = false) {
      const hass = karte && karte._hass;
      if (!hass || !hass.services || !hass.services.familienaufgaben || !hass.services.familienaufgaben.verweise) return;
      if (typeof hass.callWS !== "function") return;
      const s = PebsWeitergeben.server || (PebsWeitergeben.server = { zeit: 0, laeuft: null, liste: null });
      if (s.laeuft) {
        if (!sofort) return;
        await s.laeuft;
      }
      if (!sofort && Date.now() - s.zeit < 60000) return;
      const start = Date.now();
      s.zeit = start;
      s.laeuft = (async () => {
        try {
          const w = await hass.callWS({ type: "call_service", domain: "familienaufgaben", service: "verweise", service_data: {}, return_response: true });
          const v = w && w.response && w.response.verweise;
          if (v && typeof v === "object") {
            s.liste = v;
            s.stand = start;
          }
        } catch (x) {
          /* ohne Liste: nur, was dieses Gerät sich gemerkt hat */
        }
      })();
      await s.laeuft;
      s.laeuft = null;
      for (const kk of [...(PebsWeitergeben.karten || [])]) {
        if (!kk.isConnected) PebsWeitergeben.karten.delete(kk);
        else if (kk.shadowRoot && typeof kk.shadowRoot.querySelectorAll === "function") {
          kk.shadowRoot.querySelectorAll("[data-pebs-wg-unten]").forEach((u) => PebsWeitergeben.angelegtZeigen(kk, u.dataset.pebsWgUnten));
        }
      }
    }

    // Aufgabe zu einem Eintrag: aus peBs Familienaufgaben (jedes Gerät), sonst was sich dieses Gerät gemerkt hat
    static angelegt(k) {
      const liste = PebsWeitergeben.server && PebsWeitergeben.server.liste;
      const a = liste && liste[k];
      if (a && a.id) return { id: a.id, titel: a.titel, link: a.link, erledigt: a.status === "erledigt" };
      const g = PebsWeitergeben.gemerkt()[k] || null;
      // mit Verweis angelegt, laut der Liste (geholt nach dem Anlegen) aber nicht mehr da: inzwischen gelöscht
      if (g && (g.verweis || g.server) && liste && (PebsWeitergeben.server.stand || 0) > (g.zeit || 0)) return null;
      return g;
    }

    static angelegtHtml(k) {
      const a = PebsWeitergeben.angelegt(k);
      if (!a || !a.link) return "";
      const esc = PebsWeitergeben.esc;
      return `<span class="pebs-wg-angelegt"><ha-icon icon="mdi:clipboard-check-outline"></ha-icon><span>Als Aufgabe angelegt: <a href="${esc(a.link)}" data-pebs-wg="oeffnen" title="In peBs Familienaufgaben öffnen">${esc(a.titel || "öffnen")}</a>${a.erledigt ? " · erledigt" : ""}</span></span>`;
    }

    // Nur den Hinweis „Als Aufgabe angelegt“ unter einer Leiste erneuern (das Frage-Feld bleibt, wie es ist)
    static angelegtZeigen(karte, k) {
      const w = karte.shadowRoot;
      if (!w || typeof w.querySelectorAll !== "function") return;
      const neu = PebsWeitergeben.angelegtHtml(k);
      w.querySelectorAll(`[data-pebs-wg-unten="${k}"]`).forEach((u) => {
        const alt = u.querySelector(".pebs-wg-angelegt");
        if ((alt ? alt.outerHTML : "") === neu) return;
        if (alt) alt.remove();
        if (neu) u.insertAdjacentHTML("afterbegin", neu);
      });
    }

    // Angelegte Aufgaben je Eintrag auf diesem Gerät (Browser bzw. App) – peBs Familienaufgaben gleicht den Speicher ab,
    // daher nach 20 Sekunden neu lesen
    static gemerkt() {
      if (!PebsWeitergeben.liste || Date.now() - (PebsWeitergeben.listeZeit || 0) > 20000) {
        PebsWeitergeben.listeZeit = Date.now();
        let d = {};
        try {
          d = JSON.parse(window.localStorage.getItem(PebsWeitergeben.SPEICHER) || "{}") || {};
        } catch (x) {
          d = {};
        }
        PebsWeitergeben.liste = d && typeof d === "object" ? d : {};
      }
      return PebsWeitergeben.liste;
    }

    static merken(k, a) {
      PebsWeitergeben.liste = null; // andere Karten haben vielleicht inzwischen etwas gemerkt
      const d = PebsWeitergeben.gemerkt();
      d[k] = { ...a, zeit: Date.now() };
      const alle = Object.entries(d);
      if (alle.length > 300) alle.sort((x, y) => (x[1].zeit || 0) - (y[1].zeit || 0)).slice(0, alle.length - 300).forEach(([n]) => delete d[n]);
      try {
        window.localStorage.setItem(PebsWeitergeben.SPEICHER, JSON.stringify(d));
      } catch (x) {
        /* ohne Speicher nur bis zum Neuladen */
      }
    }

    // Unter den Knöpfen: angelegte Aufgabe, Hinweis nach dem Senden, Frage-Feld, Fragen mit Antworten
    static untenHtml(karte, k, e) {
      const esc = PebsWeitergeben.esc;
      let html = PebsWeitergeben.angelegtHtml(k);
      if (!e || e.fragen === false) return html;
      const h = PebsWeitergeben.hinweise.get(k);
      if (h && Date.now() - h.zeit < 120000) html += `<div class="pebs-wg-klein">${esc(h.text)}</div>`;
      const f = karte.__pebsWgFrage;
      if (f && f.k === k && !f.auf) html += PebsWeitergeben.formularHtml(f, k, e); // „Antworten“: unter der Antwort
      return html + PebsWeitergeben.fragenHtml(karte, k, e);
    }

    // Nach einer Änderung nur die Teile unter den Knöpfen neu zeichnen (die Karte selbst bleibt, wie sie ist)
    static aktualisieren(karte, k) {
      const w = karte.shadowRoot;
      if (!w || typeof w.querySelectorAll !== "function") return;
      const e = karte.__pebsWg && karte.__pebsWg.get(k);
      w.querySelectorAll(`[data-pebs-wg-unten="${k}"]`).forEach((u) => {
        u.innerHTML = PebsWeitergeben.untenHtml(karte, k, e);
      });
    }

    // ---- Claude fragen (über den peBs Assistenten)

    static fragenDa(karte, e) {
      if (!e || e.fragen === false || !e.quelle) return false;
      const h = karte && karte._hass;
      if (!(h && h.services && h.services.pebs_assistent && h.services.pebs_assistent.frage)) return false;
      const c = PebsWeitergeben.fragenCache.get(e.quelle);
      return !(c && c.darf === false);
    }

    static fragenLaden(karte, herkunft, jetzt = false) {
      const hass = karte && karte._hass;
      if (!hass || typeof hass.callWS !== "function") return Promise.resolve();
      let c = PebsWeitergeben.fragenCache.get(herkunft);
      if (!c) {
        c = { zeit: 0, liste: [], darf: true, laedt: null, karten: new Set() };
        PebsWeitergeben.fragenCache.set(herkunft, c);
      }
      c.karten.add(karte);
      if (c.laedt) return c.laedt;
      if (!jetzt && Date.now() - c.zeit < 120000) return Promise.resolve();
      c.laedt = hass.callWS({ type: "pebs_assistent/fragen", herkunft }).then((r) => {
        c.liste = (r && r.fragen) || [];
        c.sofort = !!(r && r.sofort);
        c.naechster = (r && r.naechster_lauf) || "";
        c.darf = true;
      }).catch((err) => {
        if (err && (err.code === "unauthorized" || /unauthori/i.test(String(err.message || err.code || "")))) c.darf = false;
      }).finally(() => {
        c.zeit = Date.now();
        c.laedt = null;
        [...c.karten].forEach((kt) => {
          if (kt.isConnected === false) {
            c.karten.delete(kt);
            return;
          }
          (kt.__pebsWg ? [...kt.__pebsWg.entries()] : []).forEach(([k, e]) => {
            if (e.quelle === herkunft) PebsWeitergeben.aktualisieren(kt, k);
          });
        });
        // Offene Fragen: in einer Minute wieder nachsehen
        clearTimeout(c.uhr);
        if (c.karten.size && c.liste.some((f) => (f.auftraege || []).some((x) => PebsWeitergeben.OFFEN.includes(x.status)))) {
          c.uhr = setTimeout(() => {
            const kt = [...c.karten].find((x) => x.isConnected !== false);
            if (kt) PebsWeitergeben.fragenLaden(kt, herkunft, true);
          }, 60000);
        }
      });
      return c.laedt;
    }

    // auf = Kennung der Antwort von Claude, auf die man antwortet („Antworten“) – das Feld steht dann unter ihr
    static fragenFormular(karte, k, auf = "") {
      const alt = karte.__pebsWgFrage;
      karte.__pebsWgFrage = alt && alt.k === k && (alt.auf || "") === auf ? null : { k, text: "", wann: "sofort", auf };
      if (alt && alt.k !== k) PebsWeitergeben.aktualisieren(karte, alt.k);
      PebsWeitergeben.aktualisieren(karte, k);
      if (karte.__pebsWgFrage) {
        const feld = karte.shadowRoot && karte.shadowRoot.querySelector(`[data-pebs-wg-unten="${k}"] textarea`);
        if (feld) feld.focus();
      }
    }

    static formularHtml(f, k, e) {
      const esc = PebsWeitergeben.esc;
      const c = PebsWeitergeben.fragenCache.get(e.quelle) || {};
      const optionen = [["sofort", c.sofort === false ? "Sofort (ohne Token: beim nächsten Lauf)" : "Sofort"], ["stunden:1", "In 1 Stunde"],
        ["stunden:3", "In 3 Stunden"], ["morgen", "Morgen früh"], ["lauf", "Mit dem nächsten Lauf"]];
      const platz = f.auf ? "Deine Antwort – z. B. „Passt so, ist für mich in Ordnung“"
        : "Frage an Claude zu diesem Eintrag – z. B. „Was ist das?“ oder „Was soll ich tun?“";
      const abhaken = e.erledigen ? " Schreibst du, dass die Sache für dich erledigt oder in Ordnung ist, hakt Claude den Eintrag selbst ab – mit „Rückgängig“ darunter." : "";
      return `<div class="pebs-wg-form${f.auf ? " pebs-wg-antwort" : ""}"><textarea data-pebs-wg-feld="text" rows="2" placeholder="${esc(platz)}">${esc(f.text || "")}</textarea>`
        + `<div class="pebs-wg-zeile"><select data-pebs-wg-feld="wann">${optionen.map(([w, t]) => `<option value="${w}"${w === f.wann ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`
        + `<button type="button" class="pebs-wg-knopf" data-pebs-wg="senden" data-pebs-wg-k="${k}"><ha-icon icon="mdi:send"></ha-icon><span>Senden</span></button>`
        + `<button type="button" class="pebs-wg-knopf pebs-wg-leise" data-pebs-wg="fragen-zu" data-pebs-wg-k="${k}"><span>Abbrechen</span></button></div>`
        + `<div class="pebs-wg-klein">${f.auf ? "Claude sieht dazu seine Antwort darüber und den Text dieses Eintrags." : "Claude bekommt dazu den Text dieses Eintrags (wie bei „Kopieren“) und kann in peBs Kontoauszüge und Paperless nachsehen – nur lesend."}${abhaken} Beantwortet wird über die Claude-Aufgabe des peBs Assistenten.</div></div>`;
    }

    static async fragenSenden(karte, el, e, k) {
      const f = karte.__pebsWgFrage || {};
      const feld = karte.shadowRoot && karte.shadowRoot.querySelector(`[data-pebs-wg-unten="${k}"] textarea`);
      const text = String((feld && feld.value) || f.text || "").trim();
      if (!text) {
        PebsWeitergeben.meldung(karte, el, "Bitte eine Frage eingeben", false);
        return;
      }
      const [wann, stunden] = String(f.wann || "sofort").split(":");
      if (e.dom) e.text = PebsWeitergeben.bereichText(el, e);
      el.disabled = true;
      try {
        const r = await karte._hass.callWS({
          type: "call_service", domain: "pebs_assistent", service: "frage", return_response: true,
          service_data: {
            herkunft: e.quelle, schluessel: k, titel: PebsWeitergeben.kuerzen(e.titel || "", 160),
            kontext: PebsWeitergeben.kuerzen([e.titel, e.text].filter(Boolean).join("\n\n"), 4000), text, wann,
            ...(stunden ? { stunden: Number(stunden) } : {}), pfad: `${window.location.pathname}${window.location.search}`.slice(0, 300),
            ...(f.auf ? { antwort_auf: f.auf } : {}), ...(e.erledigen ? { erledigen: e.erledigen } : {}),
          },
        });
        const a = (r && r.response) || {};
        if (!a.ok) throw new Error(a.fehler || "Senden ging nicht.");
        karte.__pebsWgFrage = null;
        PebsWeitergeben.hinweise.set(k, { text: a.hinweis || "Gesendet.", zeit: Date.now() });
        PebsWeitergeben.aktualisieren(karte, k);
        await PebsWeitergeben.fragenLaden(karte, e.quelle, true);
      } catch (err) {
        PebsWeitergeben.meldung(karte, el, `Ging nicht: ${(err && err.message) || err}`, false);
      } finally {
        el.disabled = false;
      }
    }

    static zeitText(iso) {
      if (!iso) return "";
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return "";
      const heute = new Date();
      const uhr = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
      if (d.toDateString() === heute.toDateString()) return `heute ${uhr}`;
      const morgen = new Date(heute.getTime() + 86400000);
      if (d.toDateString() === morgen.toDateString()) return `morgen ${uhr}`;
      return `${d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" })} ${uhr}`;
    }

    static fragenHtml(karte, k, e) {
      const c = PebsWeitergeben.fragenCache.get(e.quelle);
      const f = c && (c.liste || []).find((x) => x.schluessel === k);
      if (!f || !(f.auftraege || []).length) return "";
      const esc = PebsWeitergeben.esc;
      const zt = PebsWeitergeben.zeitText;
      const lauf = `beim nächsten Lauf${c.naechster ? ` (${zt(c.naechster)})` : ""}`;
      const liste = f.auftraege.slice(-5);
      const offenesFeld = karte.__pebsWgFrage && karte.__pebsWgFrage.k === k ? karte.__pebsWgFrage : null;
      return liste.map((x, i) => {
        const stand = {
          geplant: `geplant für ${zt(x.faellig)}`,
          faellig: x.wann === "lauf" || !c.sofort ? `kommt ${lauf} dran` : "Claude wird gestartet …",
          laeuft: `Claude arbeitet daran${x.gestartet ? ` (seit ${zt(x.gestartet)})` : ""}`,
          beantwortet: `beantwortet ${zt(x.beantwortet)}`,
          abgebrochen: "abgebrochen",
          fehler: x.fehler || "nicht beantwortet",
        }[x.status] || x.status;
        const neu = x.status === "beantwortet" && (!x.gelesen || PebsWeitergeben.neuGezeigt.has(x.id));
        if (x.status === "beantwortet" && !x.gelesen && !PebsWeitergeben.neuGezeigt.has(x.id)) {
          PebsWeitergeben.neuGezeigt.add(x.id);
          karte._hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "auftrag", service_data: { aktion: "gelesen", auftrag: x.id } }).catch(() => {});
        }
        const offen = PebsWeitergeben.OFFEN.includes(x.status);
        let html = `<div class="pebs-wg-auftrag${neu ? " pebs-wg-neu" : ""}"><div class="pebs-wg-q"><ha-icon icon="mdi:account-question-outline"></ha-icon><div><div class="pebs-wg-text">${esc(x.text)}</div><div class="pebs-wg-klein">${esc(stand)}${neu ? " · <b>neu</b>" : ""}</div></div></div>`;
        if (x.antwort) {
          const quellen = (x.quellen || []).map((q) => q.titel || (q.paperless_id ? `Paperless #${q.paperless_id}` : "")).filter(Boolean);
          const wg = PebsWeitergeben.knoepfe(karte, {
            id: `antwort:${x.id}`, titel: `Antwort von Claude: ${e.titel || ""}`, fragen: false, quelle: e.quelle, tags: e.tags,
            aufgabe: `${e.titel || ""}: ${String(x.text || "").split("\n")[0]}`, kopieren: x.antwort,
            text: [`Frage (${zt(x.erstellt)}):\n${x.text}`, `Antwort von Claude (${zt(x.beantwortet)}):\n${x.antwort}`, x.erledigt && x.erledigt.ok && !x.erledigt.zurueck ? `Von Claude abgehakt: ${x.erledigt.text}` : "", quellen.length ? `Quellen:\n${quellen.map((q) => `• ${q}`).join("\n")}` : "", `Zum Eintrag:\n${e.text || ""}`].filter(Boolean).join("\n\n"),
          }, { kompakt: true });
          html += `<div class="pebs-wg-a"><ha-icon icon="mdi:robot-outline"></ha-icon><div><div class="pebs-wg-text">${esc(x.antwort)}</div>${quellen.length ? `<div class="pebs-wg-klein">Quellen: ${esc(quellen.join(" · "))}</div>` : ""}${PebsWeitergeben.erledigtHtml(k, x)}${wg}</div></div>`;
        }
        // „Antworten“ nur unter der letzten Antwort – das Feld öffnet sich direkt darunter
        const antworten = i === liste.length - 1 && x.status === "beantwortet" ? `<button type="button" class="pebs-wg-knopf" data-pebs-wg="antworten" data-pebs-wg-k="${k}" data-pebs-wg-q="${esc(x.id)}" title="Claude auf diese Antwort antworten – direkt hier"><ha-icon icon="mdi:reply-outline"></ha-icon><span>Antworten</span></button>` : "";
        html += `<div class="pebs-wg-zeile">${antworten}<button type="button" class="pebs-wg-knopf pebs-wg-leise" data-pebs-wg="frage-weg" data-pebs-wg-k="${k}" data-pebs-wg-q="${esc(x.id)}" data-pebs-wg-aktion="${offen ? "abbrechen" : "entfernen"}"><span>${offen ? "Abbrechen" : "Entfernen"}</span></button></div>`;
        if (offenesFeld && offenesFeld.auf === x.id) html += PebsWeitergeben.formularHtml(offenesFeld, k, e);
        return `${html}</div>`;
      }).join("");
    }

    static async frageWeg(karte, el) {
      const k = el.dataset.pebsWgK;
      const e = karte.__pebsWg && karte.__pebsWg.get(k);
      el.disabled = true;
      try {
        await karte._hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "auftrag", return_response: true, service_data: { aktion: el.dataset.pebsWgAktion, auftrag: el.dataset.pebsWgQ } });
      } catch (err) {
        PebsWeitergeben.meldung(karte, el, `Ging nicht: ${(err && err.message) || err}`, false);
      }
      if (e) await PebsWeitergeben.fragenLaden(karte, e.quelle, true);
    }

    // Ab Assistent 1.68.0: Claude hat den Eintrag abgehakt (bzw. es ging nicht, bzw. es ist zurückgenommen)
    static erledigtHtml(k, x) {
      const r = x && x.erledigt;
      if (!r || !r.text) return "";
      const esc = PebsWeitergeben.esc;
      const zt = PebsWeitergeben.zeitText;
      if (r.zurueck) return `<div class="pebs-wg-erl pebs-wg-erl-zurueck"><ha-icon icon="mdi:undo-variant"></ha-icon><span>${esc(r.zurueck_text || "Abhaken zurückgenommen")} · ${esc(zt(r.zurueck))}</span></div>`;
      if (!r.ok) return `<div class="pebs-wg-erl pebs-wg-erl-fehler"><ha-icon icon="mdi:alert-circle-outline"></ha-icon><span>Nicht abgehakt: ${esc(r.text)}</span></div>`;
      return `<div class="pebs-wg-erl"><ha-icon icon="mdi:check-circle-outline"></ha-icon><span>${esc(String(r.text).replace(/\.\s*$/, ""))} – von Claude${r.zeit ? `, ${esc(zt(r.zeit))}` : ""}</span>`
        + `<button type="button" class="pebs-wg-knopf pebs-wg-leise" data-pebs-wg="erledigt-zurueck" data-pebs-wg-k="${k}" data-pebs-wg-q="${esc(x.id)}" title="Den Eintrag wieder öffnen"><ha-icon icon="mdi:undo-variant"></ha-icon><span>Rückgängig</span></button></div>`;
    }

    static async erledigtZurueck(karte, el) {
      const k = el.dataset.pebsWgK;
      const e = karte.__pebsWg && karte.__pebsWg.get(k);
      el.disabled = true;
      try {
        const r = await karte._hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "auftrag", return_response: true, service_data: { aktion: "erledigt_zurueck", auftrag: el.dataset.pebsWgQ } });
        const a = (r && r.response) || {};
        if (!a.ok) throw new Error(a.fehler || "Zurücknehmen ging nicht.");
        PebsWeitergeben.hinweise.set(k, { text: a.text || "Zurückgenommen.", zeit: Date.now() });
      } catch (err) {
        PebsWeitergeben.meldung(karte, el, `Ging nicht: ${(err && err.message) || err}`, false);
      } finally {
        el.disabled = false;
      }
      if (e) await PebsWeitergeben.fragenLaden(karte, e.quelle, true);
    }

    // Kurze Rückmeldung am Knopf (ist er inzwischen neu gezeichnet, am neuen)
    static meldung(karte, el, text, ok = true) {
      const w = karte.shadowRoot;
      if (el && !el.isConnected && w && typeof w.querySelector === "function") {
        el = w.querySelector(`[data-pebs-wg="${el.dataset.pebsWg}"][data-pebs-wg-k="${el.dataset.pebsWgK}"]`) || el;
      }
      if (!el || !el.isConnected) return;
      if (el.__pebsWgVorher === undefined) el.__pebsWgVorher = el.innerHTML;
      el.innerHTML = `<ha-icon icon="${ok ? "mdi:check" : "mdi:alert-circle-outline"}"></ha-icon><span>${PebsWeitergeben.esc(text)}</span>`;
      el.classList.toggle("pebs-wg-ok", !!ok);
      el.classList.toggle("pebs-wg-fehler", !ok);
      clearTimeout(el.__pebsWgUhr);
      el.__pebsWgUhr = setTimeout(() => {
        el.innerHTML = el.__pebsWgVorher;
        el.__pebsWgVorher = undefined;
        el.classList.remove("pebs-wg-ok", "pebs-wg-fehler");
      }, 2500);
    }

    static navigieren(pfad) {
      if (!pfad) return;
      if (/^https?:/i.test(pfad)) {
        window.open(pfad, "_blank", "noopener");
        return;
      }
      window.history.pushState(null, "", pfad);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    }

    static esc(s) {
      return String(s === null || s === undefined ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    }
  }
  PebsWeitergeben.FA_KARTE = "familienaufgaben-karte";
  PebsWeitergeben.SPEICHER = "pebs-weitergeben-aufgaben";
  PebsWeitergeben.OFFEN = ["geplant", "faellig", "laeuft"];
  PebsWeitergeben.liste = null;
  PebsWeitergeben.fragenCache = new Map(); // Herkunft → { zeit, liste, darf, sofort, naechster, laedt, karten, uhr }
  PebsWeitergeben.hinweise = new Map(); // Schlüssel → Hinweis nach dem Senden
  PebsWeitergeben.neuGezeigt = new Set(); // Antworten, die beim Zeigen neu waren (bleiben bis zum Neuladen markiert)
  PebsWeitergeben.STIL = `.pebs-wg { display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin:8px 0 2px; }
    .pebs-wg .pebs-wg-knopf.pebs-wg-knopf { all:unset; box-sizing:border-box; display:inline-flex; align-items:center; gap:5px; min-height:30px;
      padding:4px 12px; margin:0; border-radius:16px; border:1px solid var(--divider-color, #ddd); font:inherit; font-size:.85rem; line-height:1.2;
      white-space:nowrap; color:var(--primary-color, #03a9f4); background:transparent; cursor:pointer; -webkit-user-select:none; user-select:none; }
    .pebs-wg .pebs-wg-knopf.pebs-wg-knopf ha-icon { --mdc-icon-size:18px; width:18px; height:18px; display:inline-flex; flex:none; margin:0; color:inherit; }
    .pebs-wg .pebs-wg-knopf.pebs-wg-knopf:hover { background:rgba(var(--rgb-primary-color, 3, 169, 244), .08); }
    .pebs-wg .pebs-wg-knopf.pebs-wg-knopf:focus-visible { outline:2px solid var(--primary-color, #03a9f4); outline-offset:1px; }
    .pebs-wg .pebs-wg-knopf.pebs-wg-knopf[disabled] { opacity:.55; cursor:progress; }
    .pebs-wg .pebs-wg-knopf.pebs-wg-knopf.pebs-wg-ok { color:var(--success-color, #43a047); border-color:currentColor; }
    .pebs-wg .pebs-wg-knopf.pebs-wg-knopf.pebs-wg-fehler { color:var(--error-color, #db4437); border-color:currentColor; white-space:normal; }
    .pebs-wg .pebs-wg-knopf.pebs-wg-knopf.pebs-wg-leise { color:var(--secondary-text-color, #727272); }
    .pebs-wg.pebs-wg-kompakt { margin:6px 0 0; gap:4px; }
    .pebs-wg.pebs-wg-kompakt .pebs-wg-knopf.pebs-wg-knopf { min-height:26px; padding:2px 9px; font-size:.78rem; }
    .pebs-wg.pebs-wg-kompakt .pebs-wg-knopf.pebs-wg-knopf ha-icon { --mdc-icon-size:16px; width:16px; height:16px; }
    .pebs-wg .pebs-wg-unten { flex-basis:100%; min-width:0; display:flex; flex-direction:column; gap:6px; }
    .pebs-wg .pebs-wg-unten:empty { display:none; }
    .pebs-wg .pebs-wg-angelegt { display:flex; align-items:center; gap:6px; font-size:.82rem; color:var(--secondary-text-color, #727272); }
    .pebs-wg .pebs-wg-angelegt ha-icon { --mdc-icon-size:16px; width:16px; height:16px; display:inline-flex; flex:none; margin:0; color:var(--success-color, #43a047); }
    .pebs-wg .pebs-wg-angelegt a { color:var(--primary-color, #03a9f4); cursor:pointer; text-decoration:none; }
    .pebs-wg .pebs-wg-klein { font-size:.78rem; line-height:1.35; color:var(--secondary-text-color, #727272); }
    .pebs-wg .pebs-wg-form { display:flex; flex-direction:column; gap:6px; padding:8px; border:1px solid var(--divider-color, #ddd); border-radius:10px; }
    .pebs-wg .pebs-wg-form textarea { box-sizing:border-box; width:100%; min-height:54px; resize:vertical; margin:0; font:inherit; font-size:.9rem;
      padding:6px 8px; border-radius:8px; border:1px solid var(--divider-color, #ddd); background:var(--card-background-color, #fff); color:var(--primary-text-color, #212121); }
    .pebs-wg .pebs-wg-form select { box-sizing:border-box; max-width:100%; margin:0; font:inherit; font-size:.85rem; padding:4px 6px; border-radius:8px;
      border:1px solid var(--divider-color, #ddd); background:var(--card-background-color, #fff); color:var(--primary-text-color, #212121); }
    .pebs-wg .pebs-wg-zeile { display:flex; flex-wrap:wrap; align-items:center; gap:6px; }
    .pebs-wg .pebs-wg-auftrag { border:1px solid var(--divider-color, #ddd); border-radius:10px; padding:6px 10px; font-size:.88rem; line-height:1.4; }
    .pebs-wg .pebs-wg-auftrag.pebs-wg-neu { border-color:var(--success-color, #43a047); }
    .pebs-wg .pebs-wg-q, .pebs-wg .pebs-wg-a { display:flex; align-items:flex-start; gap:8px; }
    .pebs-wg .pebs-wg-q > div, .pebs-wg .pebs-wg-a > div { min-width:0; flex:1; }
    .pebs-wg .pebs-wg-a { margin-top:6px; padding-top:6px; border-top:1px dashed var(--divider-color, #ddd); }
    .pebs-wg .pebs-wg-q > ha-icon, .pebs-wg .pebs-wg-a > ha-icon { --mdc-icon-size:18px; width:18px; height:18px; display:inline-flex; flex:none; margin:1px 0 0; color:var(--secondary-text-color, #727272); }
    .pebs-wg .pebs-wg-a > ha-icon { color:var(--primary-color, #03a9f4); }
    .pebs-wg .pebs-wg-text { white-space:pre-line; overflow-wrap:anywhere; }
    .pebs-wg .pebs-wg-auftrag .pebs-wg-zeile { margin-top:4px; }
    .pebs-wg .pebs-wg-auftrag .pebs-wg-form.pebs-wg-antwort { margin-top:6px; }
    .pebs-wg .pebs-wg-erl { display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-top:6px; padding:4px 8px; border-radius:8px;
      font-size:.85rem; line-height:1.35; background:rgba(67, 160, 71, .1); }
    .pebs-wg .pebs-wg-erl > span { flex:1; min-width:160px; overflow-wrap:anywhere; }
    .pebs-wg .pebs-wg-erl > ha-icon { --mdc-icon-size:18px; width:18px; height:18px; display:inline-flex; flex:none; margin:0; color:var(--success-color, #43a047); }
    .pebs-wg .pebs-wg-erl.pebs-wg-erl-fehler { background:rgba(219, 68, 55, .08); }
    .pebs-wg .pebs-wg-erl.pebs-wg-erl-fehler > ha-icon { color:var(--error-color, #db4437); }
    .pebs-wg .pebs-wg-erl.pebs-wg-erl-zurueck { background:transparent; padding-left:0; color:var(--secondary-text-color, #727272); }
    .pebs-wg .pebs-wg-erl.pebs-wg-erl-zurueck > ha-icon { color:inherit; }
    @media print { .pebs-wg { display:none !important; } }`;
  // ------------------------------------------------------------------ Ende „Weitergeben“

  // ------------------------------------------------------------------ Verbund (gleich in allen peBs-Karten)
  // peBs-Verbund: Unter jedem Eintrag (Meldung, Hinweis, Aufgabe, Frage …) steht eingeklappt eine Kurzzeile „Dazu in
  // anderen Integrationen: …“ – was die Zentrale im peBs Assistenten (Dienst zusammenhang, ab Assistent 1.69.0) zu
  // diesem Eintrag in den anderen peBs-Integrationen findet: dieselbe Sache dort (mit Stand), Buchungen, Bestellungen,
  // Dokumente, Mails, Claude-Fragen und Aufgaben. Antippen klappt alles auf, „Öffnen“ springt zum Eintrag. Wurde
  // dieselbe Sache woanders erledigt, steht darunter „Erledigt in … am …“. Ohne die Zentrale fehlt die Zeile; findet
  // sie nichts, auch.
  // Karte: PebsVerbund.html(karte, { herkunft, id, schluessel, bezuege }) gibt die Zeile als HTML zurück – herkunft =
  // Domain der Integration, id = Kennung des Eintrags dort, schluessel = Schlüssel aus „Weitergeben“
  // (PebsWeitergeben.schluessel, daran hängen Claude-Fragen und Aufgaben), bezuege = Liste „art:wert“ (buchung:…,
  // vertrag:…, bestellnr:…, vertragsnr:…, paperless:…, mail:…; Beschreibung in docs/verbund.md im Repo
  // peBs-Assistent). Die Kurzzeilen aller gezeigten Einträge holt der Baustein gesammelt mit einem Aufruf kurz nach
  // dem Zeichnen (gemerkt PebsVerbund.MERKEN_MS), das Aufgeklappte beim Antippen. Er zeichnet nur seine eigene Zeile
  // neu – die Karte muss dafür nichts tun. Klicks fängt er an this.shadowRoot ab (Erfassungsphase).
  class PebsVerbund {
    static html(karte, e) {
      if (!karte || !e || !e.herkunft || !e.id || !PebsVerbund.da(karte)) return "";
      const k = PebsVerbund.schluessel(e);
      PebsVerbund.eintraege.set(k, {
        herkunft: String(e.herkunft), id: String(e.id), schluessel: e.schluessel ? String(e.schluessel) : "",
        bezuege: (Array.isArray(e.bezuege) ? e.bezuege : []).map(String).slice(0, 80),
      });
      PebsVerbund.binden(karte);
      PebsVerbund.planen(karte, k);
      return `<div class="pebs-vb" data-pebs-vb="${k}">${PebsVerbund.zeile(k)}</div>`;
    }

    static da(karte) {
      const s = karte && karte._hass && karte._hass.services;
      return !!(s && s.pebs_assistent && s.pebs_assistent.zusammenhang);
    }

    static schluessel(e) {
      const s = `${e.herkunft}|${e.id}`;
      let h = 0x811c9dc5;
      for (let i = 0; i < s.length; i += 1) {
        h ^= s.charCodeAt(i);
        h = Math.imul(h, 0x01000193) >>> 0;
      }
      return `v${h.toString(36)}`;
    }

    // Kurzzeile (zugeklappt) bzw. alles (aufgeklappt)
    static zeile(k) {
      const esc = PebsVerbund.esc;
      const r = PebsVerbund.cache.get(k);
      if (!r || !r.daten) return "";
      const d = r.daten;
      const erledigt = d.erledigt && d.erledigt.text
        ? `<div class="pebs-vb-erledigt"><ha-icon icon="mdi:check-circle-outline"></ha-icon><span>${esc(d.erledigt.text)}</span></div>` : "";
      if (!d.anzahl) return erledigt;
      const auf = PebsVerbund.offen.has(k);
      const kopf = `<div class="pebs-vb-kopf" data-pebs-vb-auf="${k}" role="button" tabindex="0" title="${auf ? "Zuklappen" : "Alles zeigen, was die anderen peBs-Integrationen dazu wissen"}">`
        + `<ha-icon icon="mdi:link-variant"></ha-icon><span><b>Dazu in anderen Integrationen:</b> ${esc(d.kurz || `${d.anzahl} Treffer`)}</span>`
        + `<ha-icon class="pebs-vb-pfeil" icon="mdi:chevron-${auf ? "up" : "down"}"></ha-icon></div>`;
      return kopf + erledigt + (auf ? `<div class="pebs-vb-inhalt">${PebsVerbund.voll(k)}</div>` : "");
    }

    static voll(k) {
      const esc = PebsVerbund.esc;
      const r = PebsVerbund.cache.get(k);
      const v = r && r.voll;
      if (!v) return `<div class="pebs-vb-klein">${r && r.vollFehler ? esc(r.vollFehler) : "Wird geladen …"}</div>`;
      const gruppen = v.gruppen || [];
      if (!gruppen.length) return `<div class="pebs-vb-klein">Nichts mehr gefunden.</div>`;
      return gruppen.map((g) => `<div class="pebs-vb-gruppe"><div class="pebs-vb-gname">${g.icon ? `<ha-icon icon="${esc(g.icon)}"></ha-icon>` : ""}${esc(g.name || g.domain || "")}</div>`
        + (g.treffer || []).map((t) => {
          const stand = t.status_text ? `<span class="pebs-vb-stand${t.status && t.status !== "offen" ? " zu" : ""}">${esc(t.status_text)}</span>` : "";
          const link = t.link && t.link.pfad ? `<a href="#" data-pebs-vb-link="${esc(t.link.pfad)}" title="Dort öffnen">Öffnen</a>` : "";
          return `<div class="pebs-vb-treffer"><div class="pebs-vb-titel">${esc(t.titel || "")}${stand}${link}</div>${t.text ? `<div class="pebs-vb-text">${esc(t.text)}</div>` : ""}</div>`;
        }).join("") + "</div>").join("");
    }

    // Kurzzeilen gesammelt holen: alle Einträge der Karte ohne frische Antwort mit einem Aufruf
    static planen(karte, k) {
      const r = PebsVerbund.cache.get(k);
      if (r && (r.laedt || Date.now() - r.zeit < PebsVerbund.MERKEN_MS)) return;
      PebsVerbund.wartend.add(k);
      PebsVerbund.karteZuletzt = karte;
      clearTimeout(PebsVerbund.uhr);
      PebsVerbund.uhr = setTimeout(() => PebsVerbund.laden(), 80);
    }

    static async laden() {
      const karte = PebsVerbund.karteZuletzt;
      const hass = karte && karte._hass;
      const keys = [...PebsVerbund.wartend].slice(0, 120);
      PebsVerbund.wartend.clear();
      if (!hass || typeof hass.callWS !== "function" || !keys.length) return;
      const liste = keys.map((k) => ({ ref: k, ...PebsVerbund.eintraege.get(k) })).filter((e) => e.herkunft);
      keys.forEach((k) => PebsVerbund.cache.set(k, { ...(PebsVerbund.cache.get(k) || {}), laedt: true, zeit: Date.now() }));
      let antwort = null;
      try {
        const w = await hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "zusammenhang", service_data: { eintraege: liste }, return_response: true });
        antwort = (w && w.response && w.response.eintraege) || {};
      } catch (x) {
        antwort = {};
      }
      keys.forEach((k) => {
        const alt = PebsVerbund.cache.get(k) || {};
        PebsVerbund.cache.set(k, { ...alt, laedt: false, zeit: Date.now(), daten: antwort[k] || { anzahl: 0 }, voll: alt.voll && antwort[k] ? alt.voll : null });
        PebsVerbund.zeichnen(k);
      });
    }

    static async vollLaden(karte, k) {
      const hass = karte && karte._hass;
      const e = PebsVerbund.eintraege.get(k);
      if (!hass || !e) return;
      try {
        const w = await hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "zusammenhang", service_data: { eintraege: [{ ref: k, ...e }], voll: true }, return_response: true });
        const d = w && w.response && w.response.eintraege && w.response.eintraege[k];
        const alt = PebsVerbund.cache.get(k) || {};
        PebsVerbund.cache.set(k, { ...alt, daten: d || alt.daten, voll: d || { gruppen: [] }, vollFehler: "", zeit: Date.now() });
      } catch (x) {
        const alt = PebsVerbund.cache.get(k) || {};
        PebsVerbund.cache.set(k, { ...alt, vollFehler: `Nicht geladen: ${x.message || x}` });
      }
      PebsVerbund.zeichnen(k);
    }

    // nur die eigene Zeile neu zeichnen – in allen Karten, die sie zeigen
    static zeichnen(k) {
      for (const karte of PebsVerbund.karten) {
        const w = karte.shadowRoot;
        if (!w || typeof w.querySelectorAll !== "function") continue;
        w.querySelectorAll(`[data-pebs-vb="${k}"]`).forEach((el) => { el.innerHTML = PebsVerbund.zeile(k); });
      }
    }

    static binden(karte) {
      PebsVerbund.karten.add(karte);
      const w = karte.shadowRoot;
      if (!w || typeof w.addEventListener !== "function") return;
      if (!w.__pebsVbBlatt) {
        try {
          w.__pebsVbBlatt = new CSSStyleSheet();
          w.__pebsVbBlatt.replaceSync(PebsVerbund.STIL);
        } catch (x) {
          w.__pebsVbBlatt = "ohne";
        }
      }
      if (w.__pebsVbBlatt !== "ohne" && Array.isArray(w.adoptedStyleSheets) && !w.adoptedStyleSheets.includes(w.__pebsVbBlatt)) {
        try {
          w.adoptedStyleSheets = [...w.adoptedStyleSheets, w.__pebsVbBlatt];
        } catch (x) {
          /* ohne eigenen Stil */
        }
      }
      if (w.__pebsVbAn) return;
      w.__pebsVbAn = true;
      const handeln = (ev) => {
        const t = ev.target && ev.target.closest ? ev.target : null;
        if (!t) return;
        const link = t.closest("[data-pebs-vb-link]");
        const auf = link ? null : t.closest("[data-pebs-vb-auf]");
        if (!link && !auf) return;
        if (ev.type === "keydown" && ev.key !== "Enter" && ev.key !== " ") return;
        ev.preventDefault();
        ev.stopPropagation();
        if (link) {
          PebsVerbund.navigieren(link.dataset.pebsVbLink);
          return;
        }
        const k = auf.dataset.pebsVbAuf;
        if (PebsVerbund.offen.has(k)) PebsVerbund.offen.delete(k);
        else {
          PebsVerbund.offen.add(k);
          const r = PebsVerbund.cache.get(k);
          if (!r || !r.voll) PebsVerbund.vollLaden(karte, k);
        }
        PebsVerbund.zeichnen(k);
      };
      w.addEventListener("click", handeln, true);
      w.addEventListener("keydown", handeln, true);
    }

    static navigieren(pfad) {
      if (!pfad) return;
      window.history.pushState(null, "", pfad);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    }

    // nach einer eigenen Antwort (Erledigt, Ignorieren …): Kurzzeilen neu holen
    static vergessen() {
      PebsVerbund.cache.clear();
    }

    static esc(s) {
      return String(s === null || s === undefined ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    }
  }
  PebsVerbund.MERKEN_MS = 120000;
  PebsVerbund.eintraege = new Map(); // Schlüssel → { herkunft, id, schluessel, bezuege }
  PebsVerbund.cache = new Map(); // Schlüssel → { zeit, laedt, daten, voll, vollFehler }
  PebsVerbund.offen = new Set();
  PebsVerbund.wartend = new Set();
  PebsVerbund.karten = new Set();
  PebsVerbund.karteZuletzt = null;
  PebsVerbund.uhr = null;
  PebsVerbund.STIL = `.pebs-vb { margin:6px 0 0; font-size:.85rem; line-height:1.35; }
    .pebs-vb:empty { display:none; }
    .pebs-vb .pebs-vb-kopf { display:flex; align-items:flex-start; gap:6px; padding:5px 8px; border-radius:8px; cursor:pointer;
      border:1px dashed var(--divider-color, #ddd); color:var(--secondary-text-color, #727272); -webkit-user-select:none; user-select:none; }
    .pebs-vb .pebs-vb-kopf:hover { background:rgba(var(--rgb-primary-color, 3, 169, 244), .06); }
    .pebs-vb .pebs-vb-kopf:focus-visible { outline:2px solid var(--primary-color, #03a9f4); outline-offset:1px; }
    .pebs-vb .pebs-vb-kopf b { color:var(--primary-text-color, #212121); font-weight:600; }
    .pebs-vb .pebs-vb-kopf > span { flex:1; min-width:0; overflow-wrap:anywhere; }
    .pebs-vb ha-icon { --mdc-icon-size:16px; width:16px; height:16px; display:inline-flex; flex:none; margin:1px 0 0; }
    .pebs-vb .pebs-vb-kopf > ha-icon:first-child { color:var(--primary-color, #03a9f4); }
    .pebs-vb .pebs-vb-erledigt { display:flex; align-items:center; gap:6px; margin:4px 2px 0; color:var(--success-color, #43a047); font-size:.82rem; }
    .pebs-vb .pebs-vb-inhalt { margin:4px 0 0 10px; padding-left:10px; border-left:2px solid var(--divider-color, #ddd); display:flex; flex-direction:column; gap:8px; }
    .pebs-vb .pebs-vb-gname { display:flex; align-items:center; gap:5px; font-weight:600; font-size:.8rem; color:var(--secondary-text-color, #727272);
      text-transform:none; margin-bottom:2px; }
    .pebs-vb .pebs-vb-treffer { padding:3px 0; }
    .pebs-vb .pebs-vb-titel { display:flex; flex-wrap:wrap; align-items:baseline; gap:6px; color:var(--primary-text-color, #212121); overflow-wrap:anywhere; }
    .pebs-vb .pebs-vb-titel a { color:var(--primary-color, #03a9f4); text-decoration:none; font-size:.8rem; cursor:pointer; }
    .pebs-vb .pebs-vb-text { font-size:.8rem; color:var(--secondary-text-color, #727272); white-space:pre-line; overflow-wrap:anywhere; }
    .pebs-vb .pebs-vb-stand { font-size:.72rem; padding:0 6px; border-radius:8px; border:1px solid var(--warning-color, #ffa600); color:var(--warning-color, #ffa600); }
    .pebs-vb .pebs-vb-stand.zu { border-color:var(--success-color, #43a047); color:var(--success-color, #43a047); }
    .pebs-vb .pebs-vb-klein { font-size:.8rem; color:var(--secondary-text-color, #727272); }
    @media print { .pebs-vb { display:none !important; } }`;
  // ------------------------------------------------------------------ Ende „Verbund“

  // ------------------------------------------------------------------ Karte
  class KontoauszuegeKarte extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      PebsPosition.anbinden(this.shadowRoot);
      this._mk = new PebsMarkieren(this.shadowRoot, { tips: ".tip" });
      PebsLeeren.anbinden(this.shadowRoot); // ✕ zum Leeren in allen Eingabe- und Suchfeldern
      PebsAktualisieren.anbinden(this.shadowRoot); // animierte Aktualisieren-Knöpfe
      this._tab = "uebersicht";
      // ids, vertraege, gebuehren, auswertung und hinweis kommen nur über „Buchungen“ unter einem Hinweis; von/bis
      // (Zeitraum „eigen“) auch von dort, ab 1.30 auch selbst gewählt – mit Betrag ± Abweichung und Empfänger
      this._f = { suche: "", konto: "", kategorie: "", richtung: "", zeitraum: "12m", seite: 1, sortierung: "datum_ab", vertrag: "", steuer: "", beleg: "", bestellung: "", einkauf: "", zweck: "", ids: null, vertraege: null, gebuehren: false, auswertung: false, von: "", bis: "", betrag: "", abweichung: "", empfaenger: "", hinweis: "", umb: false }; // umb: Umbuchungen aufgeklappt (Standard zu)
      this._proSeiteJetzt = null; // in dieser Ansicht gewählt; sonst gilt der gespeicherte Standard
      this._zeitraum = "12m";
      this._offen = new Set();
      this._gezeigt = new Map(); // Buchungen, die gerade in einer Liste stehen (Kennung → Buchung)
      this._vertragGruppe = "ausgaben";
      this.shadowRoot.addEventListener("click", (e) => this._klick(e));
      this.shadowRoot.addEventListener("change", (e) => this._aenderung(e));
      this.shadowRoot.addEventListener("input", (e) => this._eingabe(e));
      this.shadowRoot.addEventListener("pointermove", (e) => this._tipZeigen(e));
      this.shadowRoot.addEventListener("pointerleave", () => this._tipWeg(), true);
    }

    // Rückmeldung beim Speichern (Knopf blinkt, dann ✓ oder ✗)
    get _sp() {
      if (!this.__sp) this.__sp = new PebsSpeichern(this.shadowRoot);
      return this.__sp;
    }

    setConfig(c) {
      this._c = { titel: "Kontoauszüge", ...(c || {}) };
      if (this._c.tab && TABS.some((t) => t[0] === this._c.tab)) this._tab = this._c.tab;
      this._darstellen();
    }

    static getStubConfig() {
      return { titel: "Kontoauszüge" };
    }

    getCardSize() {
      return 12;
    }

    getGridOptions() {
      return { columns: "full", rows: "auto", min_columns: 6 };
    }

    set hass(h) {
      const erst = !this._hass;
      this._hass = h;
      const s = (id) => h.states[id];
      const schluessel = [
        s("sensor.pebs_kontoauszuege_kontostand")?.last_updated,
        s("sensor.pebs_kontoauszuege_hinweise")?.last_updated,
        s("sensor.pebs_kontoauszuege_vertraege")?.last_updated,
        s("sensor.pebs_kontoauszuege_letzter_import")?.state,
      ].join("|");
      if (erst || schluessel !== this._schluessel) {
        this._schluessel = schluessel;
        clearTimeout(this._ladeTimer);
        this._ladeTimer = setTimeout(() => this._laden(!erst), erst ? 0 : 1500);
      }
    }

    connectedCallback() {
      // Sprung aus einer anderen peBs-Karte (z. B. peBs Assistent: „In den Kontoauszügen ansehen“): ?pebs_suche=…
      if (!this._ortHoerer) this._ortHoerer = () => setTimeout(() => this._sprungLesen(), 0);
      window.addEventListener("location-changed", this._ortHoerer);
      window.addEventListener("popstate", this._ortHoerer);
      this._sprungLesen();
      if (!this._ro && typeof ResizeObserver !== "undefined") {
        this._ro = new ResizeObserver(() => {
          const b = this.clientWidth;
          if (Math.abs(b - (this._breite || 0)) > 20) {
            this._breite = b;
            clearTimeout(this._roTimer);
            this._roTimer = setTimeout(() => this._darstellen(), 150);
          }
        });
        this._ro.observe(this);
      }
    }

    disconnectedCallback() {
      clearTimeout(this._googleTimer);
      if (this._ro) {
        this._ro.disconnect();
        this._ro = null;
      }
      if (this._ortHoerer) {
        window.removeEventListener("location-changed", this._ortHoerer);
        window.removeEventListener("popstate", this._ortHoerer);
      }
    }

    /* ?pebs_suche=…: Buchungen mit diesem Suchtext zeigen (alle Zeiträume). Jede Adresse nur einmal anwenden – sonst
       würde jedes Neuladen der Daten die eigene Suche wieder überschreiben. */
    _sprungLesen(zeichnen = true) {
      const q = new URLSearchParams(location.search);
      // ab 1.32.0 (peBs-Verbund): ?pebs_hinweis=… öffnet den Hinweis im Tab „Prüfungen“ mit Details, ?pebs_vertrag=…
      // zeigt die Buchungen eines Vertrags
      const hid = (q.get("pebs_hinweis") || "").trim().slice(0, 80);
      const vid = (q.get("pebs_vertrag") || "").trim().slice(0, 40);
      if ((hid || vid) && location.pathname + location.search !== this._sprungZuletzt) {
        this._sprungZuletzt = location.pathname + location.search;
        if (hid) {
          this._tab = "pruefungen";
          this._offen.add(`hd:${hid}`);
          const h = (this._d?.hinweise || []).find((x) => x.id === hid);
          if (h) this._hdLaden(h);
          else this._hdWartet = hid;
          if (zeichnen && this._d) this._neuZeichnen();
          requestAnimationFrame(() => PebsPosition.zeigen(this.shadowRoot.querySelector(`[data-hinweis="${CSS.escape(hid)}"]`), { oben: true }));
        } else {
          this._filterSetzen({ vertrag: vid, zeitraum: "alle" });
          this._tab = "buchungen";
          if (zeichnen && this._d) this._neuZeichnen();
        }
        return;
      }
      const suche = (q.get("pebs_suche") || "").trim().slice(0, 120);
      const schluessel = suche ? location.pathname + location.search : "";
      if (!suche || schluessel === this._sprungZuletzt) return;
      this._sprungZuletzt = schluessel;
      this._filterSetzen({ suche, zeitraum: "alle" });
      this._tab = "buchungen";
      if (zeichnen && this._d) this._neuZeichnen();
    }

    async _dienst(dienst, daten = {}) {
      const r = await this._hass.callWS({ type: "call_service", domain: DOMAIN, service: dienst, service_data: daten, return_response: true });
      return r && r.response;
    }

    // hintergrund: neue Daten von Home Assistant, nicht vom Antippen – dann Markierung und Eingaben nicht zerstören
    async _laden(hintergrund = false) {
      if (!this._hass) return;
      if (!this._hass.services?.[DOMAIN]?.daten) {
        this._fehler = "Die Integration „peBs Kontoauszüge“ ist nicht eingerichtet.";
        this._darstellen();
        return;
      }
      try {
        this._d = await this._dienst("daten");
        this._fehler = null;
        clearTimeout(this._googleTimer);
        if (this._d?.google?.abruf?.laeuft || this._d?.paypal?.abruf?.laeuft) this._googleTimer = setTimeout(() => this._laden(true), 15000);
      } catch (e) {
        this._fehler = `Daten nicht lesbar: ${e.message || e}`;
      }
      if (!hintergrund) this._sprungLesen(false);
      if (this._hdWartet && this._d) {
        const h = (this._d.hinweise || []).find((x) => x.id === this._hdWartet);
        this._hdWartet = null;
        if (h) {
          this._hdLaden(h);
          requestAnimationFrame(() => PebsPosition.zeigen(this.shadowRoot.querySelector(`[data-hinweis="${CSS.escape(h.id)}"]`), { oben: true }));
        }
      }
      if (hintergrund && this._d && this._beschaeftigt()) {
        this._nachholen(true);
        return;
      }
      this._neuZeichnen();
    }

    _neuZeichnen() {
      this._wartet = false;
      clearTimeout(this._nachholTimer);
      this._darstellen();
      if (this._tab === "buchungen") this._suchen();
      if (this._tab === "auszug") this._auszugLaden();
    }

    // Neu zeichnen, sobald nichts mehr markiert ist und kein Feld bearbeitet wird
    _nachholen(start = false) {
      if (start) this._wartet = true;
      clearTimeout(this._nachholTimer);
      if (!this._wartet) return;
      if (this._beschaeftigt()) {
        this._nachholTimer = setTimeout(() => this._nachholen(), 2000);
        return;
      }
      this._wartet = false;
      this._neuZeichnen();
    }

    // Markierter Text in dieser Karte (oder null)
    _auswahl() {
      const s = this.shadowRoot.getSelection ? this.shadowRoot.getSelection() : document.getSelection();
      if (!s || s.type !== "Range" || !String(s).trim()) return null;
      const n = s.anchorNode;
      return !n || this.shadowRoot.contains(n) || n === this || n.contains?.(this) ? s : null;
    }

    _beschaeftigt() {
      if (this._auswahl() || this._mk.belegt()) return true;
      const el = this.shadowRoot.activeElement;
      return !!el && el.matches("textarea, input:not([type=checkbox]):not([type=radio])");
    }

    // ---------- Ereignisse

    _klick(e) {
      const link = e.target.closest('a[href="#"]');
      if (link) e.preventDefault();
      const tab = e.target.closest("[data-tab]");
      if (tab) {
        this._tab = tab.dataset.tab;
        this._darstellen();
        if (this._tab === "buchungen") this._suchen();
        if (this._tab === "auszug") this._auszugLaden();
        return;
      }
      const a = e.target.closest("[data-aktion]");
      if (!a) {
        this._tipWeg();
        return;
      }
      // Wer Text markiert (ziehen, doppelt oder dreifach klicken), will kopieren – Zeilen dann nicht auf- und zuklappen
      if (!a.matches("button, a, input, select, label") && (e.detail > 1 || this._auswahl())) return;
      const [art, wert, extra] = a.dataset.aktion.split("|");
      if (art === "zugruppe") return PebsPosition.zeigen(this.shadowRoot.querySelector(`[data-gruppe="${wert}"]`));
      if (art !== "nichts") e.stopPropagation();
      this[`_a_${art}`]?.(wert, extra, a);
    }

    _aenderung(e) {
      const el = e.target;
      if (el.dataset.proseite) {
        const alt = this._proSeite();
        const neu = Number(el.value) || PRO_SEITE_STANDARD;
        this._f.seite = Math.floor(((this._f.seite || 1) - 1) * alt / neu) + 1;
        this._proSeiteJetzt = neu === this._proSeiteStandard() ? null : neu;
        this._suchen();
        return;
      }
      if (el.dataset.filter === "zeitraum") {
        this._zeitraumWaehlen(el.value);
      } else if (el.dataset.filter) {
        this._f[el.dataset.filter] = el.value;
        this._f.seite = 1;
        if (EIGEN_FELDER.includes(el.dataset.filter)) this._eigenZeigen();
        this._suchen();
      } else if (el.dataset.auszug) {
        this[el.dataset.auszug === "konto" ? "_auszugKonto" : "_auszugMonat"] = el.value;
        if (el.dataset.auszug === "konto") this._auszugMonat = null;
        this._auszugLaden(true);
      }
    }

    _eingabe(e) {
      const el = e.target;
      const feld = el.dataset.filter;
      if (feld === "suche" || EIGEN_TIPPEN.includes(feld)) {
        this._f[feld] = el.value;
        this._f.seite = 1;
        if (feld !== "suche") this._eigenZeigen();
        clearTimeout(this._sucheTimer);
        this._sucheTimer = setTimeout(() => this._suchen(), 350);
      }
    }

    _tipZeigen(e) {
      const el = e.target.closest?.("[data-tip]");
      const tip = this.shadowRoot.querySelector(".tip");
      if (!tip) return;
      if (!el || !el.dataset.tip) {
        tip.style.display = "none";
        return;
      }
      const karte = this.shadowRoot.querySelector("ha-card").getBoundingClientRect();
      tip.innerHTML = el.dataset.tip;
      tip.style.display = "block";
      const w = tip.offsetWidth;
      let x = e.clientX - karte.left + 12;
      if (x + w > karte.width - 6) x = e.clientX - karte.left - w - 12;
      tip.style.left = `${Math.max(4, x)}px`;
      tip.style.top = `${e.clientY - karte.top + 12}px`;
    }

    _tipWeg() {
      const tip = this.shadowRoot.querySelector(".tip");
      if (tip) tip.style.display = "none";
    }

    // Aktionen (data-aktion="name|wert|extra")
    _a_umschalten(id) {
      if (this._offen.has(id)) this._offen.delete(id);
      else this._offen.add(id);
      this._darstellen(false);
    }

    _a_zeitraum(z) {
      this._zeitraum = z;
      this._darstellen(false);
    }

    _a_gruppe(g) {
      this._vertragGruppe = g;
      this._darstellen(false);
    }

    _a_seite(n) {
      this._f.seite = Math.max(1, Number(n));
      this._suchen();
    }

    // Filter der Buchungsliste neu setzen: alles leer bzw. Vorgabe, außer werte (die Sortierung bleibt)
    _filterSetzen(werte) {
      Object.assign(this._f, { suche: "", konto: "", kategorie: "", richtung: "", vertrag: "", steuer: "", beleg: "", bestellung: "", einkauf: "", zweck: "", ids: null, vertraege: null, gebuehren: false, auswertung: false, von: "", bis: "", betrag: "", abweichung: "", empfaenger: "", hinweis: "", umb: false, seite: 1, zeitraum: "12m" }, werte);
    }

    /* Zeitraum gewählt. „Eigener Zeitraum …“ (ab 1.30) zeigt darunter Von/Bis, Betrag ± Abweichung und Empfänger.
       Von/Bis beginnen mit dem bisher gewählten Zeitraum (bis heute) – die Liste bleibt gleich, bis du etwas änderst.
       Schon eingetragene Angaben bleiben, auch wenn zwischendurch ein anderer Zeitraum gewählt war. */
    _zeitraumWaehlen(z) {
      const f = this._f;
      const vorher = f.zeitraum;
      if (z === "eigen" && vorher !== "eigen" && !f.von && !f.bis) {
        const g = this._zeitraumGrenzen(vorher);
        if (g.von) Object.assign(f, { von: g.von, bis: g.bis || heuteIso() });
      }
      f.zeitraum = z;
      f.seite = 1;
      if ((z === "eigen") !== (vorher === "eigen")) this._darstellen(); // Felder ein- bzw. ausblenden
      this._suchen();
    }

    _zuBuchungen(werte) {
      this._filterSetzen(werte);
      this._tab = "buchungen";
      this._darstellen();
      this._suchen();
    }

    _a_filterkat(kat) {
      this._zuBuchungen({ kategorie: kat, zeitraum: this._zeitraum === "vorjahr" ? "vorjahr" : "12m" });
    }

    _a_filtervertrag(vid) {
      this._zuBuchungen({ vertrag: vid, zeitraum: "alle" });
    }

    _a_filtersuche(text) {
      this._zuBuchungen({ suche: text, zeitraum: "alle" });
    }

    _a_filtersteuer(art, jahr) {
      this._zuBuchungen({ richtung: "aus", steuer: art, zeitraum: `j${jahr}` });
    }

    _a_filterbestellung(art, zeitraum) {
      this._zuBuchungen({ richtung: art === "ohne" ? "aus" : "", bestellung: art, zeitraum: zeitraum || "12m" });
    }

    // „Buchungen“ unter einem Hinweis: genau die Buchungen dazu. Welche das sind, sagt filter aus pruefungen.py
    // (Felder wie im Dienst „buchungen“), z. B. „Mehr als sonst“: Kategorie im Monat, gezählt wie in der Auswertung
    _a_hinweisbuchungen(hid) {
      const h = (this._d?.hinweise || []).find((x) => x.id === hid);
      if (!h) return;
      const fi = h.filter || { ids: h.buchungen || [] };
      const tage = fi.von || fi.bis;
      this._zuBuchungen({
        suche: fi.suche || "", konto: fi.konto || "", kategorie: fi.kategorie || "", richtung: fi.richtung || "", vertrag: fi.vertrag || "",
        ids: Array.isArray(fi.ids) ? fi.ids : null, vertraege: Array.isArray(fi.vertraege) ? fi.vertraege : null, gebuehren: !!fi.gebuehren,
        auswertung: !!fi.auswertung, von: fi.von || "", bis: fi.bis || "",
        hinweis: h.titel || "Hinweis", zeitraum: tage ? "eigen" : "alle",
      });
    }

    _a_zubestell() {
      this._tab = "kategorien";
      this._offen.add("kat:bestell");
      this._darstellen();
      requestAnimationFrame(() => PebsPosition.zeigen(this.shadowRoot.querySelector("#bestell-abschnitt")));
    }

    _a_zugoogle() {
      this._tab = "import";
      this._offen.add("imp:google");
      this._darstellen();
      requestAnimationFrame(() => PebsPosition.zeigen(this.shadowRoot.querySelector("#google-abschnitt")));
    }

    // Google-Belege jetzt holen bzw. alle neu lesen: ⟳ dreht sich, bis der Abruf fertig ist (oder im Hintergrund weiterläuft)
    async _a_googleholen(neu, _x, knopf) {
      return PebsAktualisieren.anbinden(this.shadowRoot).aktualisieren(knopf, async () => {
        this._meldung(neu ? "Alle Google-Belege werden neu gelesen – das dauert ein paar Minuten …" : "Neue Google-Belege werden geholt …");
        try {
          const r = await this._dienst("google_holen", { warten: true, neu: !!neu });
          if (r && r.ok === false) throw new Error(r.fehler || "nicht geholt");
          this._meldung(r?.im_hintergrund ? "Der Abruf läuft im Hintergrund weiter – die Karte zeigt das Ergebnis, sobald er fertig ist." : r?.quelle === "google_play" ? `${zahlF(r?.gelesen_jetzt || 0)} Belege von peBs Google Play übernommen, ${zahlF(r?.neu || 0)} neu.` : `${zahlF(r?.gelesen_jetzt || 0)} Mails gelesen, ${zahlF(r?.neu || 0)} neue Belege.`);
          await this._laden();
          return true;
        } catch (e) {
          this._meldung(`Abruf fehlgeschlagen: ${e.message || e}`);
          return String(e.message || e);
        }
      });
    }

    async _wgDienst(knopf, daten, text) {
      await this._sp.speichern(knopf, async () => {
        try {
          await this._dienst("warengruppe", daten);
          this._meldung(text);
          await this._laden();
        } catch (e) {
          this._meldung(`Speichern fehlgeschlagen: ${e.message || e}`);
          throw e;
        }
      });
    }

    async _a_wgspeichern(i, _x, knopf) {
      const w = (this._d?.bestellungen?.warengruppen || [])[Number(i)];
      if (!w) return;
      const kat = (knopf.closest(".wgfeld").querySelector('[name="wgkat"]').value || "").trim();
      if (kat && !kat.includes("/")) {
        this._meldung("Kategorie bitte als „Haupt/Unter“ eingeben, z. B. „Haustiere/Aquarium“.");
        return;
      }
      await this._wgDienst(knopf, { warengruppe: w.warengruppe, kategorie: kat }, `„${w.warengruppe}“ gespeichert – die Buchungen sind neu eingeordnet.`);
    }

    async _a_wgzurueck(i, _x, knopf) {
      const w = (this._d?.bestellungen?.warengruppen || [])[Number(i)];
      if (!w) return;
      await this._wgDienst(knopf, { warengruppe: w.warengruppe, loeschen: true }, `„${w.warengruppe}“ gilt wieder wie vorgegeben.`);
    }

    async _a_wgweg(i, woerter, knopf) {
      const w = (this._d?.bestellungen?.warengruppen || [])[Number(i)];
      if (!w) return;
      await this._wgDienst(knopf, { warengruppe: w.warengruppe, stichwoerter: woerter, loeschen: true }, "Regel gelöscht.");
    }

    async _a_wgregel(_a, _b, knopf) {
      const box = knopf.closest(".det");
      const w = (this._d?.bestellungen?.warengruppen || [])[Number(box.querySelector('[name="wgneu"]').value)];
      const woerter = (box.querySelector('[name="wgwoerter"]').value || "").trim();
      const kat = (box.querySelector('[name="wgneukat"]').value || "").trim();
      if (!w || !woerter) {
        this._meldung("Bitte Warengruppe und mindestens ein Stichwort angeben.");
        return;
      }
      if (kat && !kat.includes("/")) {
        this._meldung("Kategorie bitte als „Haupt/Unter“ eingeben, z. B. „Haustiere/Meerschweinchen“.");
        return;
      }
      await this._wgDienst(knopf, { warengruppe: w.warengruppe, stichwoerter: woerter, kategorie: kat }, "Regel gespeichert – die Buchungen sind neu eingeordnet.");
    }

    _a_filterleeren() {
      this._filterSetzen({ zeitraum: "12m" });
      this._darstellen();
      this._suchen();
    }

    /* Umbuchungen (ab 1.23): in der Liste standardmäßig zugeklappt. Immer zu sehen, wenn die Liste genau bestimmte
       Buchungen zeigt – aus einem Hinweis, einzelne Buchungen (z. B. „Beide zeigen“) oder die Zahlungen eines Vertrags
       (Sparraten sind oft Umbuchungen); dann gibt es auch keinen Schalter. */
    _umbImmer() {
      const f = this._f;
      return !!(f.hinweis || Array.isArray(f.ids) || Array.isArray(f.vertraege) || f.vertrag);
    }

    _a_umbumschalten() {
      this._f.umb = !this._f.umb;
      this._f.seite = 1;
      this._suchen();
    }

    _umbLeiste(r) {
      const n = (r.umbuchungen?.aus?.anzahl || 0) + (r.umbuchungen?.ein?.anzahl || 0);
      if (!n || this._umbImmer()) return "";
      const auf = !!this._f.umb;
      const text = `${n === 1 ? "1 Umbuchung" : `${zahlF(n)} Umbuchungen`} zwischen deinen Konten`;
      return `<button class="umbleiste${auf ? " auf" : ""}" data-aktion="umbumschalten" aria-expanded="${auf}" title="${auf ? "Umbuchungen wieder ausblenden" : "Umbuchungen in der Liste zeigen (grau, sie zählen nicht mit)"}">
        <ha-icon icon="mdi:swap-horizontal"></ha-icon><span class="t">${text} ${auf ? "– grau in der Liste, sie zählen nicht mit" : "zugeklappt"}</span>
        <span class="r">${auf ? "Zuklappen" : "Aufklappen"}<ha-icon icon="mdi:chevron-${auf ? "up" : "down"}"></ha-icon></span></button>`;
    }

    async _a_antwort(hid, antwort) {
      try {
        await this._dienst("antwort", { hinweis_id: hid, antwort });
        PebsVerbund.vergessen(); // die Zentrale erledigt dasselbe in den anderen Integrationen
        await this._laden();
      } catch (e) {
        this._meldung(`Speichern fehlgeschlagen: ${e.message || e}`);
      }
    }

    async _a_pruefen(neu, _x, knopf) {
      // Animierter Knopf: ⟳ dreht sich, bis der Ordner geprüft bzw. alles neu eingelesen ist, danach ✓ bzw. Grund
      return PebsAktualisieren.anbinden(this.shadowRoot).aktualisieren(knopf, async () => {
        this._meldung(neu ? "Alle Exporte werden neu eingelesen …" : "Ordner wird geprüft …");
        try {
          const r = await this._dienst(neu ? "importieren" : "aktualisieren", neu ? { neu_lesen: true } : {});
          this._meldung(r && r.importe && r.importe.length ? `${r.importe.length} Export(e) gelesen, ${r.neu} neue Buchungen.` : (r && r.meldungen && r.meldungen.join(" ")) || "Kein neuer Export im Ordner.");
          await this._laden();
          return true;
        } catch (e) {
          this._meldung(`Prüfung fehlgeschlagen: ${e.message || e}`);
          return String(e.message || e);
        }
      });
    }

    async _a_vertragspeichern(vid, _x, knopf) {
      const box = knopf.closest(".det");
      const wert = (n) => box.querySelector(`[name="${n}"]`);
      const daten = { id: vid, name: wert("name").value || null, kategorie: wert("kategorie").value || null, notiz: wert("notiz").value || null, gekuendigt: wert("gekuendigt").value || null, ignorieren: wert("ignorieren").checked };
      if (wert("beendet")) daten.beendet = wert("beendet").checked;
      await this._sp.speichern(knopf, async () => {
        try {
          await this._dienst("vertrag", daten);
          this._meldung("Vertrag gespeichert.");
          await this._laden();
        } catch (e) {
          this._meldung(`Speichern fehlgeschlagen: ${e.message || e}`);
          throw e;
        }
      });
    }

    // „Beendet“ unter „Nächste Zahlungen“ und an Hinweisen: ab der letzten Zahlung keine mehr erwarten
    async _a_vertragbeendet(vid, _x, knopf) {
      const v = (this._d?.vertraege || []).find((x) => x.id === vid);
      await this._sp.speichern(knopf, async () => {
        try {
          await this._dienst("vertrag", { id: vid, beendet: true });
          this._meldung(`${v ? `„${v.name}“` : "Vertrag"} als beendet markiert – rückgängig im Tab „Verträge“ unter „Beendet“.`);
          await this._laden();
        } catch (e) {
          this._meldung(`Speichern fehlgeschlagen: ${e.message || e}`);
          throw e;
        }
      }, { laeuft: "Wird beendet …", ok: "✓ Beendet" });
    }

    async _a_vertragzurueck(vid) {
      try {
        await this._dienst("vertrag", { id: vid, zuruecksetzen: true });
        await this._laden();
      } catch (e) {
        this._meldung(`Fehlgeschlagen: ${e.message || e}`);
      }
    }

    async _a_buchungspeichern(uid, _x, knopf) {
      const box = knopf.closest(".det");
      const feld = (n) => box.querySelector(`[name="${n}"]`);
      const katFeld = feld("kategorie");
      const kat = katFeld.value.trim();
      const katGeaendert = kat !== (katFeld.dataset.alt || "");
      const notiz = feld("notiz").value.trim();
      const name = (feld("name")?.value || "").trim();
      const alle = feld("namealle");
      const regel = feld("regel");
      const regelText = regel && regel.checked && kat ? feld("regeltext").value.trim() : "";
      await this._sp.speichern(knopf, async () => {
        try {
          if (regelText) await this._dienst("regel", { text: regelText, kategorie: kat });
          // Name, Notiz und Kategorie dieser Buchung; leerer Name = wieder der Name aus dem Export
          const daten = { id: uid, notiz: notiz || null, name: name || null };
          if (katGeaendert && !regelText) daten.kategorie = kat || null;
          // „für alle“ angehakt: Name gilt für die ganze Gegenpartei; Haken entfernt: nur noch für diese Buchung
          if (alle && (alle.checked || alle.dataset.alt === "1")) daten.name_alle = alle.checked;
          await this._dienst("buchung", daten);
          this._meldung("Gespeichert.");
          await this._laden();
        } catch (e) {
          this._meldung(`Speichern fehlgeschlagen: ${e.message || e}`);
          throw e;
        }
      });
    }

    async _a_nameweg(i) {
      const r = (this._d?.anpassungen?.namen || [])[Number(i)];
      if (!r) return;
      try {
        await this._dienst("umbenennen", { gegenpartei: r.gegenpartei, loeschen: true });
        await this._laden();
      } catch (e) {
        this._meldung(`Fehlgeschlagen: ${e.message || e}`);
      }
    }

    async _a_kopieren(art, uid, knopf) {
      const b = this._gezeigt.get(uid);
      if (!b) return;
      const text = art === "zweck" ? b.zweck || "" : art === "gnr" ? b.google?.nr || "" : art === "gcode" ? b.google?.code || "" : art === "pcode" ? b.paypal_beleg?.code || "" : art === "pnr" ? b.paypal_beleg?.nr || "" : this._buchungText(b);
      if (!text || !(await this._inZwischenablage(text))) {
        this._meldung("Kopieren ging hier nicht – den Text lange antippen bzw. mit der Maus markieren und kopieren.");
        return;
      }
      const vorher = knopf.innerHTML;
      knopf.innerHTML = `<ha-icon icon="mdi:check"></ha-icon>${["zweck", "gnr", "gcode"].includes(art) ? "" : " Kopiert"}`;
      knopf.classList.add("kopiert");
      setTimeout(() => {
        if (!knopf.isConnected) return;
        knopf.innerHTML = vorher;
        knopf.classList.remove("kopiert");
      }, 1600);
    }

    // In die Zwischenablage – ohne HTTPS (z. B. http://homeassistant.local:8123) über ein unsichtbares Textfeld
    async _inZwischenablage(text) {
      try {
        if (navigator.clipboard && window.isSecureContext) {
          await navigator.clipboard.writeText(text);
          return true;
        }
      } catch (e) {
        /* weiter mit dem Ersatzweg */
      }
      const feld = document.createElement("textarea");
      feld.value = text;
      feld.setAttribute("readonly", "");
      feld.style.cssText = "position:fixed;top:0;left:0;width:2em;height:2em;padding:0;border:0;opacity:0;";
      this.shadowRoot.appendChild(feld);
      let kopiert = false;
      try {
        feld.focus({ preventScroll: true });
        feld.select();
        feld.setSelectionRange(0, text.length);
        kopiert = document.execCommand("copy");
      } catch (e) {
        kopiert = false;
      }
      feld.remove();
      return kopiert;
    }

    async _a_regelweg(text) {
      try {
        await this._dienst("regel", { text, loeschen: true });
        await this._laden();
      } catch (e) {
        this._meldung(`Fehlgeschlagen: ${e.message || e}`);
      }
    }

    async _a_csv(art) {
      try {
        let zeilen = [];
        if (art === "auszug") {
          zeilen = (this._auszug && this._auszug.buchungen) || [];
        } else {
          for (let seite = 1; seite <= 20; seite++) {
            const r = await this._dienst("buchungen", { ...this._filterDaten(), seite, pro_seite: 1000 });
            zeilen = zeilen.concat(r.buchungen);
            if (seite >= r.seiten) break;
          }
        }
        const kopf = ["Datum", "Konto", "Betrag", "Gegenpartei", "Eigener Name", "Verwendungszweck", "Kategorie", "Unterkategorie", "Vertrag", "Kontostand", "Notiz", "Rechnung", "Google-Beleg", "Mandatsreferenz", "Gläubiger-ID", "End-to-End-Referenz"];
        const zelle = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
        const text = [kopf.join(";"), ...zeilen.map((b) => [b.datum, b.konto, String(b.betrag).replace(".", ","), b.gegenpartei, b.name_eigen || "", b.zweck, b.kategorie, b.unterkategorie, b.vertrag_name || "", b.stand ?? b.kontostand ?? "", b.notiz, (b.belege || []).map(belegText).join(" | "), b.google ? [b.google.produkt, GOOGLE_ART[b.google.art], b.google.nr, b.google.code].filter(Boolean).join(" · ") : "", b.mandatsreferenz || "", b.glaeubiger_id || "", b.eref || ""].map(zelle).join(";"))].join("\r\n");
        const blob = new Blob([`﻿${text}`], { type: "text/csv;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = art === "auszug" ? `Kontoauszug_${(this._auszugKonto || "Alle Konten").replace(/[^\wäöüÄÖÜß-]+/g, "_")}_${this._auszugMonat}.csv` : "Buchungen.csv";
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
      } catch (e) {
        this._meldung(`Export fehlgeschlagen: ${e.message || e}`);
      }
    }

    _meldung(text) {
      this._hinweisText = text;
      const el = this.shadowRoot.querySelector(".meldung");
      if (el) {
        el.textContent = text;
        el.style.display = text ? "block" : "none";
      }
      clearTimeout(this._meldungTimer);
      this._meldungTimer = setTimeout(() => {
        this._hinweisText = "";
        const x = this.shadowRoot.querySelector(".meldung");
        if (x) x.style.display = "none";
      }, 6000);
    }

    // ---------- Buchungen suchen

    _filterDaten() {
      const f = this._f;
      const d = { suche: f.suche || null, konto: f.konto || null, kategorie: f.kategorie || null, richtung: f.richtung || null, vertrag: f.vertrag || null, steuer: f.steuer || null, beleg: f.beleg || null, bestellung: f.bestellung || null, einkauf: f.einkauf || null, zweck: f.zweck || null, sortierung: f.sortierung, ids: Array.isArray(f.ids) ? f.ids : null, vertraege: Array.isArray(f.vertraege) ? f.vertraege : null, gebuehren: f.gebuehren ? true : null, auswertung: f.auswertung ? true : null, umbuchungen: f.umb || this._umbImmer() ? null : false };
      const g = this._zeitraumGrenzen(f.zeitraum);
      d.von = g.von || null;
      d.bis = g.bis || null;
      // Eigener Zeitraum (ab 1.30): dazu wahlweise Betrag ± Abweichung (ohne Vorzeichen) und Empfänger
      if (f.zeitraum === "eigen") Object.assign(d, this._eigenFilter());
      return Object.fromEntries(Object.entries(d).filter(([, v]) => v !== null && v !== ""));
    }

    // Von/Bis eines Zeitraums der Auswahl (JJJJ-MM-TT, leer = offen); „eigen“ aus den Feldern – Von nach Bis wird getauscht
    _zeitraumGrenzen(z) {
      const f = this._f;
      const stand = this._d?.kennzahlen?.stand || heuteIso();
      const jahr = Number(stand.slice(0, 4));
      if (z === "eigen") return f.von && f.bis && f.von > f.bis ? { von: f.bis, bis: f.von } : { von: f.von || "", bis: f.bis || "" };
      if (z === "30") return { von: plusTage(stand, -30), bis: "" };
      if (z === "90") return { von: plusTage(stand, -90), bis: "" };
      if (z === "12m") return { von: plusTage(stand, -365), bis: "" };
      if (z === "jahr") return { von: `${jahr}-01-01`, bis: "" };
      if (z === "vorjahr") return { von: `${jahr - 1}-01-01`, bis: `${jahr - 1}-12-31` };
      if (z && /^j\d{4}$/.test(z)) return { von: `${z.slice(1)}-01-01`, bis: `${z.slice(1)}-12-31` };
      return { von: "", bis: "" };
    }

    /* Betrag ± Abweichung → min/max des Dienstes „buchungen“ (ohne Vorzeichen); Beträge haben ganze Cent – ein halber
       Cent Spiel, damit genau die Ränder mitzählen. Empfänger: Wörter nur im Namen (Dienst „buchungen“, empfaenger). */
    _eigenFilter() {
      const f = this._f;
      const aus = {};
      const b = betragLesen(f.betrag);
      const a = betragLesen(f.abweichung);
      if (ok(b)) {
        const spiel = ok(a) ? a : 0;
        aus.min = Math.max(0, Math.round((b - spiel) * 100) / 100 - 0.004);
        aus.max = Math.round((b + spiel) * 100) / 100 + 0.004;
      }
      const e = String(f.empfaenger || "").trim();
      if (e) aus.empfaenger = e;
      return aus;
    }

    // Text der Auswahl „Eigener Zeitraum“: gewählte Tage, sonst „Eigener Zeitraum …“
    _eigenName() {
      const g = this._zeitraumGrenzen("eigen");
      return g.von || g.bis ? zeitraumText(g.von, g.bis) : "Eigener Zeitraum …";
    }

    // Zeile unter den Feldern: wonach gerade gesucht wird – und was sich nicht lesen ließ
    _eigenInfo() {
      const f = this._f;
      const g = this._zeitraumGrenzen("eigen");
      const teile = [g.von && g.bis ? `vom ${datum(g.von)} bis ${datum(g.bis)}` : g.von ? `ab ${datum(g.von)}` : g.bis ? `bis ${datum(g.bis)}` : "ohne Datum: alle Buchungen"];
      if (f.von && f.bis && f.von > f.bis) teile.push("Von und Bis getauscht");
      const b = betragLesen(f.betrag);
      const a = betragLesen(f.abweichung);
      const richtung = f.richtung === "aus" ? "nur Abbuchungen" : f.richtung === "ein" ? "nur Gutschriften" : "Ab- und Gutschriften";
      if (Number.isNaN(b)) teile.push(`<span class="minus">Betrag nicht lesbar – z. B. 49,90</span>`);
      else if (ok(b)) teile.push(`${ok(a) && a > 0 ? `Betrag ${eur(Math.max(0, b - a), 2)} bis ${eur(b + a, 2)}` : `Betrag genau ${eur(b, 2)}`} (${richtung})`);
      if (Number.isNaN(a)) teile.push(`<span class="minus">Abweichung nicht lesbar – z. B. 5 oder 2,50</span>`);
      else if (ok(a) && b === null) teile.push("die Abweichung gilt erst mit einem Betrag");
      const e = String(f.empfaenger || "").trim();
      if (e) teile.push(`Empfänger: „${esc(e)}“`);
      return teile.join(" · ");
    }

    // Nach einer Eingabe unter „Eigener Zeitraum“: Text der Auswahl, Zeile darunter und rot umrandete Felder anpassen
    // (ohne neu zu zeichnen – das Feld behält den Fokus, die Tastatur bleibt offen)
    _eigenZeigen() {
      const r = this.shadowRoot;
      const opt = r.querySelector('select[data-filter="zeitraum"] option[value="eigen"]');
      if (opt) opt.textContent = this._eigenName();
      const info = r.querySelector(".eigeninfo");
      if (info) info.innerHTML = this._eigenInfo();
      for (const feld of ["betrag", "abweichung"]) {
        const el = r.querySelector(`.eigen input[data-filter="${feld}"]`);
        if (el) el.classList.toggle("falsch", Number.isNaN(betragLesen(this._f[feld])));
      }
    }

    async _suchen() {
      if (!this._d) return;
      const nr = (this._sucheNr = (this._sucheNr || 0) + 1);
      try {
        const r = await this._dienst("buchungen", { ...this._filterDaten(), seite: this._f.seite, pro_seite: this._proSeite() });
        if (nr !== this._sucheNr) return;
        this._treffer = r;
      } catch (e) {
        this._treffer = { fehler: e.message || String(e) };
      }
      const el = this.shadowRoot.querySelector(".ergebnis");
      if (el) el.innerHTML = this._trefferHtml();
    }

    // Einträge pro Seite: Auswahl in dieser Ansicht, sonst der gespeicherte Standard (für alle Geräte gleich)
    _proSeiteStandard() {
      return Number(this._d?.einstellungen?.pro_seite) || PRO_SEITE_STANDARD;
    }

    _proSeite() {
      return this._proSeiteJetzt || this._proSeiteStandard();
    }

    async _a_proseitespeichern(_w, _x, knopf) {
      const n = this._proSeite();
      await this._sp.speichern(knopf, async () => {
        try {
          const r = await this._dienst("einstellungen", { pro_seite: n });
          if (this._d) this._d.einstellungen = (r && r.einstellungen) || { ...(this._d.einstellungen || {}), pro_seite: n };
          this._proSeiteJetzt = null;
          this._proSeiteGespeichert = Date.now();
          clearTimeout(this._proSeiteTimer);
          this._proSeiteTimer = setTimeout(() => {
            const el = this.shadowRoot.querySelector(".ergebnis");
            if (el && this._treffer && !this._treffer.fehler) el.innerHTML = this._trefferHtml();
          }, 6000);
        } catch (e) {
          this._meldung(`Speichern fehlgeschlagen: ${e.message || e}`);
          throw e;
        }
      });
      const el = this.shadowRoot.querySelector(".ergebnis");
      if (el) el.innerHTML = this._trefferHtml();
    }

    // Monate mit Anzahl der Buchungen, neueste zuerst: eines Kontos oder („“) aller Konten zusammen
    _auszugMonate(konto) {
      const liste = this._d?.auszuege || [];
      if (konto !== "") return liste.find((a) => a.konto === konto)?.monate || [];
      const je = new Map();
      for (const a of liste) for (const m of a.monate) je.set(m.monat, (je.get(m.monat) || 0) + m.anzahl);
      return [...je].map(([monat, anzahl]) => ({ monat, anzahl })).sort((x, y) => (x.monat < y.monat ? 1 : -1));
    }

    async _auszugLaden(neu) {
      const d = this._d;
      if (!d || !d.auszuege || !d.auszuege.length) return;
      // „“ = alle Konten (ab 1.37)
      if (this._auszugKonto !== "" && !d.auszuege.some((a) => a.konto === this._auszugKonto)) this._auszugKonto = d.auszuege[0].konto;
      const monate = this._auszugMonate(this._auszugKonto);
      if (!this._auszugMonat || !monate.some((m) => m.monat === this._auszugMonat)) this._auszugMonat = monate[0]?.monat;
      if (!this._auszugMonat) return;
      const konto = this._auszugKonto;
      const monat = this._auszugMonat;
      let auszug;
      try {
        auszug = await this._dienst("auszug", { konto, monat });
      } catch (e) {
        auszug = { fehler: e.message || String(e) };
      }
      if (konto !== this._auszugKonto || monat !== this._auszugMonat) return; // inzwischen etwas anderes gewählt
      this._auszug = auszug;
      if (neu || this._tab === "auszug") this._darstellen(false);
    }

    // ---------- Darstellen

    /* Nur den Inhalt der ha-card ersetzen, nie die ha-card selbst (ab 1.42.0): Eine neue ha-card zeigt ihren Inhalt erst
       einen Moment später. Bis dahin ist die Karte leer, und der Browser rollt die Seite ganz nach oben. */
    _inKarte(html) {
      const root = this.shadowRoot;
      let karte = root.querySelector("ha-card");
      if (!karte) {
        root.innerHTML = `<style>${STIL}</style><ha-card></ha-card>`;
        karte = root.querySelector("ha-card");
      }
      karte.innerHTML = html;
    }

    _darstellen() {
      if (this._mk.halten(() => this._darstellen())) return;
      const root = this.shadowRoot;
      if (!this._c) return;
      const tipAlt = root.querySelector(".inhalt");
      const scroll = tipAlt ? tipAlt.scrollTop : 0;
      if (this._fehler && !this._d) {
        this._inKarte(`<div class="fehler">${esc(this._fehler)}</div>`);
        return;
      }
      if (!this._d) {
        this._inKarte(`<div class="lade">Kontoauszüge werden geladen …</div>`);
        return;
      }
      const d = this._d;
      const kz = d.kennzahlen || {};
      const offen = (d.hinweise || []).filter((h) => h.offen).length;
      const tabs = TABS.map(([id, name, icon]) => `<button data-tab="${id}" class="${this._tab === id ? "an" : ""}"><ha-icon icon="${icon}"></ha-icon>${name}${id === "pruefungen" && offen ? ` <span class="zahl">${offen}</span>` : ""}</button>`).join("");
      let inhalt = "";
      try {
        inhalt = this[`_tab_${this._tab}`]();
      } catch (e) {
        inhalt = `<div class="fehler">Darstellung fehlgeschlagen: ${esc(e.message)}</div>`;
      }
      this._inKarte(`
        <div class="kopf"><ha-icon icon="mdi:bank-outline"></ha-icon><div class="t">${esc(this._c.titel)}</div>
          <div class="stand">Stand ${datum(kz.stand)}<br>${kz.buchungen ? `${zahlF(kz.buchungen)} Buchungen · ${kz.konten} Konten` : ""}</div></div>
        ${this._hilfeAllgemein()}
        <div class="tabs">${tabs}</div>
        <div class="meldung box" style="display:${this._hinweisText ? "block" : "none"}">${esc(this._hinweisText || "")}</div>
        <div class="inhalt">${this._hilfeTab(this._tab)}${inhalt}</div>
        <div class="tip"></div>`);
      const neu = root.querySelector(".inhalt");
      if (neu) neu.scrollTop = scroll;
      requestAnimationFrame(() => this._zeichnen());
    }

    // ------------------------------------------------------------------ Erklärungen

    /* Zugeklappte Erklärung; ob offen oder zu, bleibt beim Neuzeichnen erhalten. Leere Punkte (false, "") fallen weg. */
    _hilfe(key, titel, punkte, nachsatz = "") {
      if (!this._hilfeOffen) {
        this._hilfeOffen = new Set();
        const wurzel = this.shadowRoot || this;
        // Der Klick merkt den neuen Zustand sofort (falls gleich neu gezeichnet wird), „toggle“ gleicht danach ab.
        wurzel.addEventListener("click", (ev) => {
          const el = ev.target.closest?.("summary")?.parentElement;
          if (el?.dataset?.hilfe) { if (el.open) this._hilfeOffen.delete(el.dataset.hilfe); else this._hilfeOffen.add(el.dataset.hilfe); }
        }, true);
        wurzel.addEventListener("toggle", (ev) => {
          const el = ev.target;
          if (el?.dataset?.hilfe) { if (el.open) this._hilfeOffen.add(el.dataset.hilfe); else this._hilfeOffen.delete(el.dataset.hilfe); }
        }, true);
      }
      return `<details class="pebs-hilfe" data-hilfe="${key}"${this._hilfeOffen.has(key) ? " open" : ""}><summary><ha-icon icon="mdi:help-circle-outline"></ha-icon><span>${titel}</span><ha-icon class="pebs-hilfe-pfeil" icon="mdi:chevron-down"></ha-icon></summary><div class="pebs-hilfe-text"><ul>${punkte.filter(Boolean).map((p) => `<li>${p}</li>`).join("")}</ul>${nachsatz ? `<p>${nachsatz}</p>` : ""}</div></details>`;
    }

    _hilfeAllgemein() {
      return this._hilfe("allgemein", "Wichtig zu wissen", [
        "<b>Nach einem Neustart (neu in 1.43.3):</b> Neu eingelesen wird erst, wenn Home Assistant fertig gestartet ist – ein paar Minuten danach ist alles aktuell. So hält das Einlesen den Start nicht auf.",
        this._d?.ablage?.eingang
          ? `Die Buchungen kommen aus <b>Finanzguru-Exporten</b>: In der App unter Benutzer-Symbol → „Buchungen exportieren“ (Finanzguru PLUS) und die Excel-Datei unverändert in den Eingang „${esc(this._d.ablage.eingang.text.split(" › ").pop())}“ in Synology Drive legen – oder in der Karte des peBs Assistenten hochladen. Der Assistent gibt sie hierher weiter (Tab „Import &amp; Hilfe“).`
          : "Die Buchungen kommen aus <b>Finanzguru-Exporten</b>: In der App unter Benutzer-Symbol → „Buchungen exportieren“ (Finanzguru PLUS) und die Excel-Datei unverändert in den Drive-Ordner legen – oder in der Karte des peBs Assistenten hochladen.",
        "Der Ordner wird regelmäßig geprüft. Übernommen werden nur neue Buchungen, ohne Doppelte und über beliebig viele Exporte hinweg; ältere bleiben gespeichert, auch wenn ein späterer Export kürzer ist.",
        "Verträge erkennt die Integration selbst an wiederkehrenden Buchungen (SEPA-Mandat oder Empfänger, regelmäßiger Abstand, ähnlicher Betrag) und ergänzt die, die Finanzguru kennt.",
        "Die Buchungen bleiben nur in Home Assistant. IBANs werden nicht übernommen – nur eine Prüfsumme, um Konten wiederzuerkennen. Gelesen wird nur, Zugangsdaten speichert die Integration nicht.",
        "Keine Steuer-, Rechts- oder Finanzberatung: Die Erkennung arbeitet mit Mustern und kann sich irren – maßgeblich sind Belege und Bescheide.",
        "<b>Speichern:</b> Der gedrückte Knopf blinkt „Wird gespeichert …“ und zeigt danach „✓ Gespeichert“ – klappt es nicht, steht dort rot „✗ Nicht gespeichert“ mit dem Grund darunter.",
        "<b>Markieren und kopieren:</b> Texte und Zahlen lange antippen (Handy, Tablet) oder mit der Maus ziehen bzw. doppelt klicken – dann wie gewohnt kopieren. Solange etwas markiert ist, aktualisiert sich die Karte nicht, damit die Markierung bleibt; danach holt sie es nach. In Diagrammen zeigt ein Tipp auf einen Balken, Punkt oder ein Stück die Werte in einem Zettel: Er bleibt stehen, bis du daneben tippst, lässt sich markieren und hat „Kopieren“ für alles.",
        "<b>✕ zum Leeren:</b> Steht in einem Such- oder Eingabefeld etwas, zeigt es rechts ein ✕ – in Suchfeldern immer, in den anderen Feldern, während du darin schreibst (am Rechner auch beim Darüberfahren). Ein Tipp darauf leert das Feld; ein Suchfeld leert sich, ohne dass die Tastatur aufgeht. Strg+Z holt den Text gleich danach zurück. Datum und Uhrzeit haben kein ✕.",
        "<b>Jetzt prüfen und Alle Exporte neu einlesen</b> (Tab „Import &amp; Hilfe“): Drückst du einen der beiden Knöpfe, dreht sich sein ⟳ und ein Lichtstreifen läuft darüber („Wird geprüft …“ bzw. „Wird eingelesen …“), bis die Arbeit fertig ist. Danach steht dort kurz „Geprüft“ bzw. „Eingelesen“ mit ✓ (grün) – klappt es nicht, steht es rot mit dem Grund darunter.",
        "<b>Freistellungsaufträge:</b> Zinsen, Dividenden und einbehaltene Kapitalertragsteuer wertet peBs Versicherungen &amp; Verträge in seinem Tab „Freistellungsaufträge“ aus – je Person und Bank, mit Prüfung und Vorschlag. Dafür liest es den Finanzguru-Export selbst; findet es keinen, holt es die Buchungen nur lesend über den Dienst <code>buchungen</code> von hier.",
        "<b>Amazon &amp; Co. – Kategorie aus der Bestellung (neu in 1.14):</b> Finanzguru kennt bei Amazon nur den Händler und gibt allen Käufen dieselbe Kategorie – lernt es aus einer einzigen Änderung „Amazon → Aquarium“, landen sogar alle dort. Ist peBs Bestellliste installiert, ordnet diese Integration jede Amazon-Abbuchung und -Erstattung der passenden Bestellung zu: über die Bestellnummer im Verwendungszweck (Lastschrift), sonst über Betrag und Datum (Kreditkarte, PayPal), und die PayPal-Umbuchungen derselben Zahlung gleich mit. Die Buchung bekommt dann die Kategorie aus der Warengruppe der Artikel (Marke „laut Bestellung“, aufgeklappt mit den Artikeln). Welche Warengruppe welche Kategorie ergibt, stellst du im Tab „Kategorien“ unter „Kategorien aus der Bestellliste“ ein. Eine eigene Kategorie der Buchung geht immer vor.",
        "<b>Ohne passende Bestellung:</b> Passt die Finanzguru-Kategorie eines Händlers bei den zugeordneten Buchungen meist nicht (z. B. fast alles „Aquarium“ bei Amazon), gilt sie bei seinen übrigen Buchungen auch nicht – dort steht die allgemeine Kategorie „Shopping / Online &amp; Handel“ mit der Marke „allgemein“. Das betrifft vor allem Bestellungen aus einem Amazon-Konto, dessen Mails nicht in deinem Postfach landen; kommen sie in die Bestellliste (z. B. als Shop „Amazon (2. Konto)“), ordnen sich die Buchungen von selbst richtig ein. Ändert sich die Bestellliste, rechnet diese Integration nach etwa zwei Minuten neu.",
        "<b>Google Play, YouTube &amp; Co. – was hinter einer Abbuchung steckt (neu in 1.17):</b> Bei Zahlungen an Google steht im Kontoauszug nur „Google Play Store“ oder „Google Payment“ – welches Abo oder welcher Kauf es war, steht nur im Beleg, den Google bzw. PayPal per Mail schickt. Mit dem peBs Assistenten (E-Mail-Postfach) holt diese Integration alle 3 Stunden die Belege von Google Play und die PayPal-Belege zu Zahlungen an Google aus dem Postfach – nur lesend und nur diese Absender – und ordnet sie den Buchungen zu: über Betrag und Datum (bei PayPal auch nur den Teil, der vom Bankkonto kam), bei Abos auch eine einzelne Zahlung, deren Beleg fehlt, und die Abbuchung bei Bank oder Karte zur selben PayPal-Zahlung gleich mit. Unter dem Namen steht dann, was gekauft wurde; aufgeklappt Bestellnummer, PayPal-Transaktionscode, Zahlungsart, Abo und Links, um selbst nachzusehen. Abos über Google werden je Produkt ein eigener Vertrag statt alle zusammen „Google Play Store“. Stand, „Jetzt holen“ und die Liste, wofür Google Geld bekam, stehen im Tab „Import &amp; Hilfe“ unter „Google-Belege aus dem Postfach“. <b>Ab 1.19 mit peBs Google Play:</b> Ist die Integration „peBs Google Play“ eingerichtet, liest nur noch sie das Postfach (alle Mails von Google Play, auch Kündigungen, Probeabos und Erinnerungen) – diese Integration übernimmt die Belege von dort, sobald es neue gibt, und ordnet sie wie gewohnt zu.",
        "<b>PayPal zählt einmal (neu in 1.20):</b> Ein Einkauf über PayPal steht im Export als Zahlung im PayPal-Konto und als Abbuchung bei Karte oder Bank. Hat Finanzguru die Abbuchung nicht als Umbuchung markiert, erkennt die Integration sie selbst (gleicher Betrag, wenige Tage, derselbe Google-Beleg, „PayPal“ im Text oder bei der Karte derselbe Händler; Google ohne Beleg nur bei höchstens einem Tag Abstand) und zählt nur die Zahlung im PayPal-Konto – in Summen, Monaten, Kategorien und Verträgen. Beide Buchungen bleiben in der Liste und zeigen mit ⇄, wozu sie gehören; Einzelheiten im Tab „Buchungen“ unter „So funktioniert's“.",
        "<b>PayPal-Abbuchung ohne Zahlung im PayPal-Konto (neu in 1.29):</b> Finanzguru führt Abbuchungen von PayPal beim Girokonto als Umbuchung – das Geld geht ja erst ins PayPal-Konto. Oft fehlt dort aber die Zahlung an den Händler, und es steht nur die „Automatische Aufladung“ (z. B. bei Kino, Bahn, Freizeitpark oder Apps). Dann ging der Einkauf bisher ganz verloren. Jetzt zählt in diesem Fall die Abbuchung als Ausgabe – mit der Kategorie von Finanzguru, in Summen, Monaten, Kategorien und Verträgen. Raten und „Später bezahlen“ (PayPal selbst als Empfänger), Geld an Personen ohne Händler und Abbuchungen, zu denen im PayPal-Konto eine passende Zahlung steht, bleiben Umbuchung – sonst zählte ein Einkauf doppelt. Aufgeklappt steht bei der Buchung, warum; der Tab „Prüfungen“ zählt beides und zeigt die Buchungen.",
        "<b>Abos über PayPal – ein Vertrag je Abo (neu in 1.28):</b> Bucht PayPal ein Abo vom Girokonto ab, stehen im Export zwei Buchungen: die Zahlung beim Händler im PayPal-Konto und die Abbuchung von PayPal beim Girokonto. Bisher wurde aus der Abbuchung ein zweiter Vertrag mit eigenen „nächsten Zahlungen“ – ein Abo stand dann doppelt oder dreifach da. Jetzt trägt nur die Zahlung beim Händler den Vertrag; darunter steht, von welchem Konto PayPal abbucht („bezahlt über …“), und die Prognose des Girokontos rechnet die Zahlung dort ein. Zwei Abos beim selben Händler bleiben zwei Verträge, und eine Preiserhöhung bei einem Jahresabo (z. B. von 39,99 € auf 47,99 €) setzt den Vertrag fort, statt die schon bezahlte Zahlung weiter zu erwarten. Einzelheiten im Tab „Verträge“ unter „So funktioniert's“.",
        "<b>Kassenzettel (neu in 1.26):</b> Mit peBs Einkäufe hängt an der Kartenzahlung der Kassenzettel mit den Artikeln (Marke „Kassenzettel“, aufgeklappt Laden, Artikel, Aufteilung und Sprung nach peBs Einkäufe), und für die Auswertung zählt die Buchung nach den Kategorien der Artikel aufgeteilt. Die Suche findet auch Artikel vom Bon („milch“). Einzelheiten im Tab „Kategorien“ unter „So funktioniert's“.",
        "<b>Rechnungen:</b> Der peBs Assistent gleicht jede hochgeladene Rechnung mit den Buchungen hier ab – auch Lastschriften und Zahlungen mit abweichendem Betrag (Mahngebühr, Skonto, Teilzahlungen), wenn die Rechnungsnummer im Verwendungszweck steht. Gefundene Zahlungen tragen hinter dem Namen „Rechnung“ und zeigen aufgeklappt das Dokument mit Link (Dienst <code>belege</code>).",
        "<b>Weitergeben und fragen:</b> Unter jeder aufgeklappten Buchung (auch im Auszug), jedem Vertrag, jedem Hinweis und jeder Steuer-Art stehen <b>Kopieren</b>, <b>Teilen</b> (an eine App, z. B. WhatsApp oder E-Mail – in der Android-App von Home Assistant erscheint „Teilen mit …“, dort „Nur einmal“ wählen), <b>Als Aufgabe</b> (Formular „Neue Aufgabe“ von peBs Familienaufgaben, vorausgefüllt über dieser Seite) und <b>Claude fragen</b> (die Frage geht samt Eintrag an den peBs Assistenten; die Antwort steht darunter – mit Token sofort, sonst beim nächsten Lauf).",
        "<b>Details unter jedem Hinweis (neu in 1.32):</b> Unter einem Hinweis steht zugeklappt eine Zeile „Details: …“ – beim Vertrag schon dort, was der Buchungstext bedeutet (z. B. „Amazon-Prime-Mitgliedsbeitrag“), Betrag, Konto und seit wann. Aufgeklappt: der Buchungstext, Konto, Zahlart, ein Kontowechsel, ob Bestellungen über dasselbe Lastschrift-Mandat in deiner Bestellliste stehen (sonst vermutlich ein anderes Konto beim Händler, z. B. von jemandem im Haushalt), alle Zahlungen und darunter jede Buchung mit ganzem Buchungstext, Mandat, Gläubiger-ID, Bestellung und Belegen.",
        "<b>Dazu in anderen Integrationen (neu in 1.32):</b> Darunter steht zugeklappt „Dazu in anderen Integrationen: …“, wenn die Zentrale im peBs Assistenten (ab 1.69) in deinen anderen peBs-Integrationen etwas dazu findet – dieselbe Buchung, Bestellung, dasselbe Dokument, eine Mail, Claude-Fragen oder Aufgaben, ab 1.35 auch dieselbe Vertragsnummer (z. B. der Vertrag und sein Befund in peBs Versicherungen &amp; Verträge; „Teurer: …“ hier und „Beitrag +…“ dort gelten dann als dieselbe Sache). Ab 1.36 zählt auch die Bestellnummer eines Google-Belegs – so zeigen Google-Buchungen das Abo in peBs Google Play, und eine Preiserhöhung dort und hier wird gemeinsam erledigt. Antippen zeigt alles, „Öffnen“ springt hin. Erledigst, ignorierst oder öffnest du einen Hinweis wieder, gilt das über die Zentrale auch dort, wo dieselbe Sache steht (dort mit „erledigt in peBs Kontoauszüge am …“) – und umgekehrt: Was woanders erledigt wurde, steht hier unter „Erledigt und ignoriert“ mit „erledigt in … am …“ und „Wieder zeigen“.",
        "<b>Mitgliedsbeiträge und fremde Bestellungen (neu in 1.32):</b> Amazon zieht Prime-Beitrag und Bestellungen über dasselbe Lastschrift-Mandat ein. Der Beitrag („… AMZNPrime DE …“) bekommt jetzt nie mehr einen Artikel aus der Bestellliste, der zufällig gleich viel kostet, und eine Bestellnummer im Buchungstext gilt allein – steht sie nicht in deiner Bestellliste, wird die Buchung keinem anderen Artikel über den Betrag zugeordnet. Verträge trennt die Erkennung bei Amazon &amp; Co. nach der Art laut Buchungstext; wechselt ein Vertrag das Konto bzw. Mandat (gleicher Betrag, nahtlos), bleibt er ein Vertrag mit Kontowechsel – statt „Neu erkannt“ steht dann der Hinweis „Anderes Konto: …“.",
        "<b>Einkäufe sind keine Verträge (neu in 1.34):</b> Zahlungen für lauter verschiedene Bestellungen gelten nicht mehr als Vertrag, auch wenn Betrag und Abstand zufällig passen – etwa fünf Amazon-Käufe zu je rund 17 € alle zwei Monate (laut Bestellliste jedes Mal andere Artikel) oder Lastschriften mit jedes Mal neuer Bestellnummer und verschiedenen Beträgen. Das Lastschrift-Mandat des Händlers allein macht bei Bestellungen keinen Vertrag mehr. Ein Spar-Abo mit immer demselben Artikel und Mitgliedsbeiträge wie Prime bleiben Verträge.",
        "<b>Claude antworten und abhaken lassen (neu in 1.33):</b> Unter der letzten Antwort von Claude steht <b>Antworten</b> – das Feld öffnet sich genau dort, du musst nirgends hinspringen. Schreibst du bei einem offenen Hinweis, dass die Sache für dich erledigt oder in Ordnung ist („passt so“, „hab ich gesehen“), hakt Claude den Hinweis selbst ab, dazu offene Hinweise derselben Art mit genau demselben Titel (z. B. zwei Abos, die beide gleich teurer wurden). Unter der Antwort steht dann „… als erledigt markiert – von Claude“ mit <b>Rückgängig</b>, der Hinweis steht unter „Erledigt und ignoriert“ mit der Marke „erledigt · von Claude“, und die Rückfrage gilt auch im peBs Assistenten als gelesen. Ist eine Frage offen oder etwas unklar, hakt Claude nichts ab. Braucht peBs Assistent ab 1.68.0; mit der Zentrale (peBs-Verbund) gilt das Abhaken auch dort, wo dieselbe Sache steht.",
        "<b>PayPal-Belege aus dem Postfach (neu in 1.40):</b> PayPal schickt zu fast jeder Zahlung eine Mail. Diese Integration liest sie über den peBs Assistenten (nur lesend) und schreibt an die Buchung, wofür sie war: Händler, Artikel, Rate mit offenem Rest und dem Kauf dahinter, Mitteilung bei Geld an Personen. Stand und „Jetzt holen“ im Tab „Import &amp; Hilfe“.",
        "<b>Zweck unklar? (neu in 1.43):</b> Oft nennt die Bank nur den Laden, eine Nummer oder nichts. Dann sucht die Karte selbst, wofür die Buchung war: deine Notiz, Belege (Google, peBs Bestellliste, Bestellbestätigungen von Amazon, PayPal, GitHub, Kassenzettel, Rechnungen), der Name der Buchung, der erkannte Vertrag und zuletzt die Kategorie. Das steht farbig unter dem Empfänger, dahinter klein die Quelle, darunter grau der Text der Bank. „laut Kategorie“ heißt: Nur die Art ist bekannt, nicht was gekauft wurde. Findet sich nichts, steht „Zweck unklar“ mit dem Grund in Rot da. Weißt du es, trag es unter „Notiz“ ein und speichere – dann steht es dort. Alle unklaren zeigt der Filter „nur Zweck unklar“ und der Tab „Prüfungen“ (Wofür waren die Buchungen?); dazu kommt dort je Monat ein Hinweis.",
        "<b>GitHub: wofür die Zahlung war (neu in 1.41):</b> Kontoauszug und PayPal nennen nur „GitHub“. Was bezahlt wurde (z. B. das Sponsoring eines Projekts oder ein Abo), steht in der Mail „Payment Receipt“ von GitHub. Sie kommt über den peBs Assistenten aus deinem Postfach – ein Login bei GitHub ist nicht nötig. Der Posten steht mit dem Brief-Symbol unter der Buchung und lässt sich suchen. GitHub rechnet in Dollar ab, deshalb wird über Datum und einen passenden Kurs zugeordnet. Fehlt die Mail eines Monats, steht dort der Posten der Monate davor und danach mit dem Zusatz „vermutlich“. Geholt wird mit den PayPal-Belegen (alle 3 Stunden oder „Jetzt holen“ im Tab „Import &amp; Hilfe“).",
        "<b>Anderes PayPal-Konto (neu in 1.38):</b> Bucht noch ein PayPal-Konto von deinem Bankkonto ab (z. B. das deines Partners), schreibt Finanzguru auch dessen Zahlungen deinem PayPal-Konto zu – in deinen PayPal-Aktivitäten findest du sie dann nicht. Die Integration erkennt das jetzt am SEPA-Mandat und schreibt „PayPal (anderes PayPal-Konto)“ dazu. Einen Namen dafür vergibst du im Tab „Prüfungen“.",
        "<b>Datum mit Jahr (neu in 1.36.1):</b> Ein Datum ohne Jahr ist immer aus diesem Jahr. Liegt es in einem anderen Jahr, steht das Jahr dabei – an den Verträgen („beendet · zuletzt 15.11.2025“, „nächste 03.01.2027“, „gekündigt zum …“), bei „Nächste Abbuchung“, „tiefster Stand“ und an PayPal-Zahlungen; unter den Diagrammen kurz („12.03.25“), im Kalender trägt der Januar das Jahr. Bisher fehlte es immer, und ein Tag aus dem Vorjahr sah aus wie einer von diesem Jahr.",
        "<b>Ansicht bleibt stehen (neu in 1.25):</b> Was du antippst, bleibt an seiner Stelle auf dem Bildschirm – auch wenn die Karte neu zeichnet oder kurz lädt. Verschwindet es (etwa weil es erledigt ist), rückt das Nächste an seinen Platz. Aufgeklapptes rollt nur so weit ins Bild, dass sein Anfang zu sehen ist – nie mehr von selbst ganz nach oben. Sobald du selbst rollst, hält die Karte nichts mehr fest.",
      ]);
    }

    _hilfeTab(tab) {
      const titel = "So funktioniert's";
      const texte = {
        uebersicht: [
          "Kacheln für Kontostand, Einnahmen und Ausgaben im Vormonat, Sparquote, Fixkosten, frei verfügbares Geld, nächste Abbuchung, wie lange die Rücklage reicht und offene Hinweise.",
          "„Wichtig“ zeigt die dringendsten Hinweise; alle stehen unter „Prüfungen“.",
          "<b>Farben der Beträge (neu in 1.22):</b> Unter „Nächste Zahlungen“ und in der Kachel „Nächste Abbuchung“ stehen Abbuchungen ab 100 € <span style=\"color:" + ORANGE + "\">orange</span> und ab 1.000 € <span class=\"minus\">rot</span>, Gutschriften <span class=\"plus\">grün</span> – wie bei den Buchungen. Kleinere Abbuchungen stehen in der normalen Schriftfarbe.",
          "<b>Ausgeblieben und beendet (neu in 1.24):</b> Fehlt die Zahlung eines Vertrags, steht sie unter „Nächste Zahlungen“ mit der roten Marke „ausgeblieben“ – mit dem Tag, an dem sie erwartet war, und wie viele fehlen (eine Zeile je Vertrag). Ist der Vertrag zu Ende, tippe auf <b>Beendet</b>: Ab der letzten Zahlung erwartet die Integration keine mehr – er fällt aus den nächsten Zahlungen, der Prognose, den Fixkosten und dem Kalender und steht im Tab „Verträge“ unter „Beendet“ (Marke „von dir“). Denselben Knopf haben die Hinweise „ausgeblieben“ und „keine Abbuchung mehr“. Kommt später doch wieder eine Zahlung, läuft der Vertrag von selbst weiter, und ein Hinweis sagt es dir. Rückgängig: im Tab „Verträge“ unter „Beendet“ den Vertrag antippen, den Haken bei „beendet“ entfernen und speichern.",
          "<b>Noch nicht gebucht (neu in 1.28):</b> Ist der Tag einer erwarteten Zahlung schon vorbei, steht sie aber noch nicht im Export, zeigt „Nächste Zahlungen“ sie mit „fällig …“ und der orangen Marke „noch nicht gebucht“ – sie ist dann keine kommende Zahlung mehr. Als „ausgeblieben“ (rot) gilt sie erst, wenn sie deutlich überfällig ist: bei monatlichen Verträgen nach gut einer Woche, bei jährlichen nach gut einem Monat. Kommt sie mit dem nächsten Export, verschwindet die Zeile.",
          "Diagramme: Einnahmen und Ausgaben je Monat, Kontostände im Verlauf, Ausgaben diesen Monat und die Prognose des Girokontos für 90 Tage aus den erwarteten Buchungen. Ein Tipp auf einen Balken, Punkt oder Ring zeigt die Werte in einem Zettel zum Markieren und Kopieren.",
        ],
        buchungen: [
          "<b>Zweck unklar? (neu in 1.43):</b> Oft nennt die Bank nur den Laden, eine Nummer oder nichts. Dann sucht die Karte selbst, wofür die Buchung war: deine Notiz, Belege (Google, peBs Bestellliste, Bestellbestätigungen von Amazon, PayPal, GitHub, Kassenzettel, Rechnungen), der Name der Buchung, der erkannte Vertrag und zuletzt die Kategorie. Das steht farbig unter dem Empfänger, dahinter klein die Quelle, darunter grau der Text der Bank. „laut Kategorie“ heißt: Nur die Art ist bekannt, nicht was gekauft wurde. Findet sich nichts, steht „Zweck unklar“ mit dem Grund in Rot da. Weißt du es, trag es unter „Notiz“ ein und speichere – dann steht es dort. Alle unklaren zeigt der Filter „nur Zweck unklar“ und der Tab „Prüfungen“ (Wofür waren die Buchungen?); dazu kommt dort je Monat ein Hinweis.",
          "<b>Empfänger und Verwendungszweck immer sichtbar (neu in 1.42):</b> Bei jeder Buchung steht der Empfänger (bei Geldeingang der Absender) fett in einer eigenen Zeile, darunter farbig der Verwendungszweck. Nummern ohne Aussage, z. B. vom Kartenterminal, stehen klein und grau dahinter. Hat die Bank keinen Verwendungszweck geliefert, steht das in Rot da. Bei Kartenzahlungen liefert die Bank nur Laden, Ort und Uhrzeit. Aufgeklappt steht alles ganz da, mit Kopier-Symbol.",
          "Die Suche findet Händler, eigene Namen, Verwendungszweck, Beträge und den Titel zugeordneter Rechnungen; mit -wort schließt du etwas aus. „In den Kontoauszügen ansehen“ im peBs Assistenten springt hierher und sucht die Zahlung gleich (alle Zeiträume). Filter nach Konto, Kategorie, Einnahmen oder Ausgaben und Zeitraum, dazu die Sortierung; „Filter zurücksetzen“ hebt sie auf.",
          "<b>Eigener Zeitraum mit Betrag und Empfänger (neu in 1.30):</b> In der Zeitraum-Auswahl ganz unten „Eigener Zeitraum …“ wählen. Darunter stehen dann <b>Von</b> und <b>Bis</b> – zuerst mit dem bisher gewählten Zeitraum bis heute, die Liste bleibt also gleich, bis du ein Datum änderst – und, wenn du willst, <b>Betrag</b>, <b>± Abweichung</b> und <b>Empfänger</b>. Leere Felder grenzen nichts ein; ohne Von und Bis sucht die Karte in allen Buchungen. Liegt Von nach Bis, werden beide getauscht.<ul><li><b>Betrag</b> ohne Vorzeichen, für Abbuchungen und Gutschriften (mit „nur Abbuchungen“ eingrenzen): 49,90 mit ± 5 findet alles von 44,90 € bis 54,90 €, ohne Abweichung genau 49,90 €. Komma oder Punkt gehen beide, „1.500“ sind 1.500 €.</li><li><b>Empfänger</b> sucht nur im Namen – Gegenpartei, eigener Name und bei PayPal der Händler –, nicht im Verwendungszweck (dafür ist die Suche oben da). Bei Gutschriften ist es der Absender. Beim Tippen schlägt die Karte Namen aus deinen Buchungen vor (die häufigsten zuerst); Wörter gelten wie in der Suche – kurze nur am Wortanfang, mit -wort ausschließen. Zahlungen über PayPal findest du auf beiden Seiten: die Zahlung im PayPal-Konto und die Abbuchung bei Bank oder Karte dafür (unter „Umbuchungen“, zugeklappt).</li><li>Die Zeile darunter zeigt, wonach gerade gesucht wird – ein unlesbarer Betrag steht dort rot, das Feld ist rot umrandet.</li><li>Betrag und Empfänger gelten nur, solange „Eigener Zeitraum“ gewählt ist. Wählst du zwischendurch einen anderen Zeitraum, bleiben die Angaben gemerkt und kommen mit „Eigener Zeitraum“ zurück; „Filter zurücksetzen“ löscht sie.</li></ul>",
          "<b>Farben der Beträge (neu in 1.21):</b> Gutschriften (+) stehen <span class=\"plus\">grün</span>, Abbuchungen ab 100 € <span style=\"color:" + ORANGE + "\">orange</span> und ab 1.000 € <span class=\"minus\">rot</span> – kleinere Abbuchungen in der normalen Schriftfarbe. Das gilt in der Liste, im Tab „Auszug“ und bei den Buchungen zu einem Hinweis – nur Umbuchungen stehen grau in Klammern (ab 1.23, siehe „Umbuchungen zugeklappt“).",
          "<b>Kurze Suchwörter (ab 1.19.1):</b> Wörter bis 4 Buchstaben findet die Suche nur am Wortanfang – „ing“ findet die ING, aber nicht „Leasing“ oder einen Ort wie „…ingen“ im Verwendungszweck einer Kartenzahlung. Längere Wörter finden auch Teile zusammengesetzter Wörter („versicherung“ findet „Hausratversicherung“), Zahlen und Beträge alles. Mit <b>*</b> davor sucht auch ein kurzes Wort mitten im Wort („*zins“ findet „Sollzinsen“), mit „-*wort“ schließt du es überall aus.",
          "<b>Summen in den Kacheln (ab 1.19.1):</b> Abbuchungen, Gutschriften, Saldo und die Balken je Kategorie zählen jede Zahlung einmal. Umbuchungen zwischen deinen eigenen Konten stehen mit der Marke „Umbuchung“ in der Liste, zählen aber nicht mit – etwa die Abbuchung von Bank oder Karte, mit der PayPal eine Zahlung bezahlt (die Zahlung selbst steht im PayPal-Konto), oder ein Übertrag aufs Tagesgeld. Wie viele es waren und wie viel, steht klein unter der Kachel („ohne 1 Umbuchung …“). Bei aufgeteilten Buchungen zählen die Teile statt des Originals. Unter 1.000 € stehen die Summen auf den Cent.",
          "<b>Umbuchungen zugeklappt (neu in 1.23):</b> Umbuchungen zwischen deinen eigenen Konten (z. B. die Abbuchung, mit der PayPal eine Zahlung bezahlt, oder ein Übertrag aufs Tagesgeld) sind in der Liste zugeklappt – über der Liste steht, wie viele es sind. „Aufklappen“ zeigt sie, „Zuklappen“ blendet sie wieder aus; „Filter zurücksetzen“ und jedes neue Öffnen der Karte klappen sie wieder zu. Aufgeklappt stehen sie blass auf grauem Grund, der Betrag in Klammern und ohne Farbe – sie zählen in keiner Summe. Die Kacheln bleiben beim Auf- und Zuklappen gleich; „Als CSV herunterladen“ nimmt nur, was in der Liste steht. Zeigt die Liste genau bestimmte Buchungen – aus einem Hinweis, „Beide zeigen“ oder die Zahlungen eines Vertrags –, stehen die Umbuchungen immer darin (grau), dann ohne Schalter.",
          "<b>Empfänger bei PayPal (neu in 1.27):</b> Bucht PayPal bei der Bank oder Karte ab („PayPal“ im Text, z. B. „Ihr Einkauf bei …“), steht unter dem Namen „⇄ Empfänger: PayPal (dein PayPal-Konto) · für …“ – das Geld ging an dein PayPal-Konto, der Händler bekommt es von dort. Gehört die Abbuchung zu einer Zahlung im PayPal-Konto, ist sie eine Umbuchung; fehlt die Zahlung dort, zählt die Abbuchung selbst – aufgeklappt steht, warum. Andere peBs-Integrationen (z. B. der Assistent beim Abgleich der Rechnungen) zeigen denselben Empfänger.",
          "<b>PayPal-Belege aus dem Postfach (neu in 1.40):</b> Mit dem Brief-Symbol steht unter der Buchung, wofür die Zahlung laut PayPal-Mail war – auch bei Raten und „Bezahlung nach 30 Tagen“, bei denen die Bank keinen Händler nennt. Aufgeklappt stehen Datum, Transaktionscode, Bestellnummer, offener Rest und der Kauf dazu. Händler, Artikel und Mitteilung findet auch die Suche. „Kein PayPal-Beleg im Postfach“ heißt: PayPal nennt bei der Bank keinen Händler, und eine Mail dazu gibt es in deinem Postfach nicht – meist, weil die Zahlung über ein anderes PayPal-Konto lief.",
          "<b>GitHub: wofür die Zahlung war (neu in 1.41):</b> Kontoauszug und PayPal nennen nur „GitHub“. Was bezahlt wurde (z. B. das Sponsoring eines Projekts oder ein Abo), steht in der Mail „Payment Receipt“ von GitHub. Sie kommt über den peBs Assistenten aus deinem Postfach – ein Login bei GitHub ist nicht nötig. Der Posten steht mit dem Brief-Symbol unter der Buchung und lässt sich suchen. GitHub rechnet in Dollar ab, deshalb wird über Datum und einen passenden Kurs zugeordnet. Fehlt die Mail eines Monats, steht dort der Posten der Monate davor und danach mit dem Zusatz „vermutlich“. Geholt wird mit den PayPal-Belegen (alle 3 Stunden oder „Jetzt holen“ im Tab „Import &amp; Hilfe“).",
          "<b>Anderes PayPal-Konto (neu in 1.38):</b> Steht unter dem Namen „Empfänger: PayPal (anderes PayPal-Konto)“, lief die Zahlung nicht über das PayPal-Konto aus deinem Export, sondern über ein zweites, das auch hier abbucht. Such sie in den Aktivitäten dieses anderen Kontos. Erkannt wird es am SEPA-Mandat: Jedes PayPal-Konto hat sein eigenes, und zu diesem passt (fast) keine Zahlung in deinem PayPal-Konto. Die Abbuchung zählt als Ausgabe – seit 1.39 auch ohne Händler (Geld an Personen, Raten), denn die Zahlungen des anderen Kontos stehen in keinem Export. Soll eine nicht zählen: aufklappen und „Doch als Umbuchung“.",
          "<b>Zahlung im PayPal-Konto fehlt (neu in 1.29):</b> Steht im PayPal-Konto zu einer Abbuchung nur die „Automatische Aufladung“, aber keine Zahlung an den Händler, zählt die Abbuchung als Ausgabe, auch wenn Finanzguru sie als Umbuchung führt – sonst ginge der Einkauf verloren. Unter dem Namen steht dann „· Zahlung im PayPal-Konto fehlt“, aufgeklappt das Datum der Aufladung und der Knopf „Doch als Umbuchung“. Umbuchung bleiben: Raten und „Später bezahlen“ (die Abbuchung nennt PayPal selbst statt eines Händlers), Geld an Personen (kein Händler) und Abbuchungen, zu denen im PayPal-Konto eine Zahlung ohne eigene Abbuchung passt – mit gleichem Betrag oder beim selben Händler mit höchstens 5 % Unterschied (Umrechnung aus einer anderen Währung), bis 45 Tage vor der Abbuchung. Dort steht „Doch mitzählen“. Die Lastschriften von PayPal erkennt die Integration auch ohne „PayPal“ im Text, am Mandat von PayPal und am Zweck „Ihr Einkauf bei …“.",
          "<b>PayPal – dieselbe Zahlung zweimal im Export (neu in 1.20):</b> Bezahlt PayPal mit der Kreditkarte oder per Lastschrift vom Girokonto, steht ein Einkauf zweimal da: als Zahlung im PayPal-Konto (z. B. „Google Play Store“) und als Abbuchung bei Karte oder Bank (z. B. mit dem Namen der App). Finanzguru markiert die Abbuchung meist als Umbuchung, aber nicht immer. Die Integration verbindet beide, wenn der Betrag gleich ist, sie höchstens ein paar Tage auseinanderliegen und es dafür einen Beleg gibt: derselbe Google-Beleg an beiden, „PayPal“ im Text der Abbuchung oder – bei der Kreditkarte – derselbe Händler. „Google“ allein genügt nur, wenn es zu keiner der beiden einen Beleg gibt und die Karte höchstens einen Tag neben der Zahlung im PayPal-Konto bucht – Käufe mit Karte und mit PayPal sehen sonst gleich aus; trägt eine der beiden einen Beleg, entscheidet der. Die Abbuchung bekommt dann die Marke „Umbuchung“ und zählt in Summen und Auswertungen nicht mit; gezählt wird die Zahlung im PayPal-Konto. Unter dem Namen steht ⇄ mit der jeweils anderen Buchung („Abbuchung für PayPal: …“ bzw. „bezahlt über …“), aufgeklappt woran es erkannt wurde, „Beide zeigen“ und „Abbuchung doch mitzählen“ – falls es doch zwei Einkäufe waren. „Wieder automatisch“ hebt das auf. Hat eine Zahlung im PayPal-Konto schon ihre Abbuchung, bekommt sie keine zweite.",
          "<b>✕ im Suchfeld:</b> Ein Tipp aufs ✕ rechts im Suchfeld leert die Suche und zeigt wieder alle Buchungen – ohne dass die Tastatur aufgeht. Name, Kategorie, Notiz und der Regeltext einer aufgeklappten Buchung haben ein ✕, solange du darin schreibst.",
          "<b>Aus einem Hinweis:</b> „Buchungen“ unter einem Hinweis (Prüfungen, Übersicht) stellt die Filter passend ein – z. B. Kategorie und Monat, der dann als „November 2026“ in der Zeitraum-Auswahl steht; darunter stehen Von und Bis zum Anpassen. Was zusätzlich eingrenzt (nur diese Buchungen, nur diese Verträge, nur Gebühren und Zinsen, ohne Umbuchungen), steht oben bei „Hinweis: …“; ein Tipp darauf oder „Filter zurücksetzen“ hebt alles auf.",
          "Eine Buchung antippen: Name (Überschrift), Kategorie oder Notiz ändern. Mit „als Regel“ gilt die Kategorie künftig für alle Buchungen mit diesem Text.",
          "<b>Bestellung an der Buchung (Amazon &amp; Co.):</b> Unter dem Namen steht mit 🛒 der erste Artikel der zugeordneten Bestellung, aufgeklappt alle Artikel, Bestellnummer und Datum, wie die Zuordnung zustande kam und aus welcher Warengruppe die Kategorie kommt („laut Bestellung“). „Warengruppen einordnen“ springt in den Tab „Kategorien“. Die Suche findet auch die Artikel (z. B. „zahnpasta“). Die Auswahl „mit/ohne Bestellung“ in der Filterleiste zeigt die zugeordneten bzw. die Amazon-Käufe, zu denen die Bestellliste nichts hat (Marke „allgemein“: die Finanzguru-Kategorie passte beim Händler meist nicht).",
          "<b>Google-Beleg an der Buchung (neu in 1.17):</b> Bei Zahlungen an Google steht unter dem Namen mit dem Symbol von Google Play, YouTube bzw. Google, was gekauft wurde – mit „Abo monatlich“, „Kauf“, „Erstattung“ oder „gekauft von …“ (Familienzahlungsmethode). Aufgeklappt: was im Beleg steht (Artikel, App, Entwickler), Betrag und Zahlungsart (auch der Teil aus Play- oder PayPal-Guthaben), Abo mit nächster Verlängerung, Hinweise wie „erste Zahlung nach dem Probeabo“, Bestellnummer und PayPal-Transaktionscode mit Kopier-Symbol, wie die Zuordnung zustande kam – und Links zum selbst Nachsehen: Google Play-Bestellverlauf und Abos (bei YouTube: Käufe und Mitgliedschaften), Google-Zahlungscenter, PayPal-Aktivitäten und die Mail in Gmail (sucht die Bestellnummer). „kein Beleg im Postfach“ heißt: Die Zahlung ging an Google, eine passende Mail gibt es nicht – dann helfen dieselben Links. In der Filterleiste zeigen „Google mit Beleg“ bzw. „Google ohne Beleg“ nur die Zahlungen an Google (ohne die Umbuchungen derselben Zahlung); die Suche findet auch Produkt, App, Bestellnummer und Transaktionscode, „Kopieren“ nimmt sie mit.",
          "<b>Rechnung an der Buchung:</b> Der peBs Assistent gleicht jede hochgeladene Rechnung mit den Buchungen ab. Findet er die Zahlung, steht hinter dem Namen grün „Rechnung“; aufgeklappt Titel, Datum und Betrag der Rechnung – bei abweichendem Betrag auch, um wie viel (z. B. 5,00 € mehr durch eine Mahngebühr). Ein Tipp auf den Titel öffnet das Dokument im Assistenten (mit „Zurück zu den Kontoauszügen“). „Zuordnung lösen“ nimmt eine falsche Zuordnung weg – der Assistent ordnet diese Buchung der Rechnung dann nicht noch einmal zu. Die Auswahl „nur mit/ohne Rechnung“ in der Filterleiste (erscheint, sobald es Zuordnungen gibt) und die Suche nach dem Titel der Rechnung finden sie; „Kopieren“ und die CSV-Datei nehmen die Rechnung mit.",
          "Unter einer aufgeklappten Buchung: <b>Kopieren</b>, <b>Teilen</b>, <b>Als Aufgabe</b> und <b>Claude fragen</b>. Kopieren nimmt die ganze Buchung (Datum, Name, Betrag, Verwendungszweck, Konto, Kategorie, Notiz) wie bisher; Teilen und Als Aufgabe dazu den Kontostand danach. „Claude fragen“: Frage eintippen (z. B. „Was ist das für eine Abbuchung?“ oder „Ist das doppelt?“), Zeitpunkt wählen, senden – Claude bekommt die Buchung dazu, kann in den Kontoauszügen und in Paperless nachsehen und antwortet direkt unter der Buchung (über den peBs Assistenten). Das Symbol neben dem Verwendungszweck kopiert nur diesen.",
          "<b>Umbenennen:</b> Im Feld „Name (Überschrift)“ einen eigenen Namen eintragen und „Speichern“ – leer heißt wieder der Name aus dem Export. Mit „Name für alle Buchungen von …“ gilt er für alle Buchungen dieser Gegenpartei, auch für künftige. Der Stift hinter der Überschrift zeigt einen eigenen Namen, „Im Export“ in der geöffneten Buchung den ursprünglichen. Namen für alle stehen unter „Prüfungen“ und lassen sich dort löschen; Verträge benennst du im Tab „Verträge“ um.",
          "<b>Markieren und kopieren:</b> Text lange antippen (Handy, Tablet) oder mit der Maus ziehen bzw. doppelt klicken – dann wie gewohnt kopieren, die Buchung klappt dabei nicht zu. In der geöffneten Buchung kopiert das Symbol neben dem Verwendungszweck genau diesen, „Kopieren“ die ganze Buchung (Datum, Name, Betrag, Verwendungszweck, Konto, Kategorie, Notiz).",
          "Einträge pro Seite (10 bis 500) unten unter der Liste; „Als Standard speichern“ legt das für alle Geräte fest. „Als CSV herunterladen“ exportiert die gefilterte Liste, mit Spalte „Eigener Name“.",
        ],
        auszug: [
          "Der Monatsauszug eines Kontos mit laufendem Kontostand – wie ein Kontoauszug der Bank.",
          "<b>Zweck unklar? (neu in 1.43):</b> Oft nennt die Bank nur den Laden, eine Nummer oder nichts. Dann sucht die Karte selbst, wofür die Buchung war: deine Notiz, Belege (Google, peBs Bestellliste, Bestellbestätigungen von Amazon, PayPal, GitHub, Kassenzettel, Rechnungen), der Name der Buchung, der erkannte Vertrag und zuletzt die Kategorie. Das steht farbig unter dem Empfänger, dahinter klein die Quelle, darunter grau der Text der Bank. „laut Kategorie“ heißt: Nur die Art ist bekannt, nicht was gekauft wurde. Findet sich nichts, steht „Zweck unklar“ mit dem Grund in Rot da. Weißt du es, trag es unter „Notiz“ ein und speichere – dann steht es dort. Alle unklaren zeigt der Filter „nur Zweck unklar“ und der Tab „Prüfungen“ (Wofür waren die Buchungen?); dazu kommt dort je Monat ein Hinweis.",
          "<b>Empfänger und Verwendungszweck immer sichtbar (neu in 1.42):</b> Bei jeder Buchung steht der Empfänger (bei Geldeingang der Absender) fett in einer eigenen Zeile, darunter farbig der Verwendungszweck. Nummern ohne Aussage, z. B. vom Kartenterminal, stehen klein und grau dahinter. Hat die Bank keinen Verwendungszweck geliefert, steht das in Rot da. Bei Kartenzahlungen liefert die Bank nur Laden, Ort und Uhrzeit. Aufgeklappt steht alles ganz da, mit Kopier-Symbol.",
          "<b>Unterschied zu „Buchungen“:</b> Der <b>Auszug</b> ist das Blatt der Bank – ein Monat vom ersten bis zum letzten Tag, mit laufendem Kontostand und allen Umbuchungen, gut zum Vergleichen und Ablegen. <b>Buchungen</b> ist zum Suchen und Auswerten – alle Konten über beliebige Zeiträume, mit Filtern und Summen, neueste zuerst. Es sind dieselben Buchungen.",
          "<b>Alle Konten in einer Liste (neu in 1.37):</b> In der Kontoauswahl ganz oben „Alle Konten“ wählen. Dann stehen alle Buchungen des Monats untereinander, nach Tag sortiert; an jeder steht das <b>Konto als farbige Marke</b>, und „Stand“ ist der Stand dieses Kontos nach der Buchung. Umbuchungen stehen grau darin, zählen bei Gutschriften, Abbuchungen und Saldo aber nicht mit – sonst zählte Geld zwischen deinen eigenen Konten doppelt. Anfangs- und Endstand gibt es nur beim einzelnen Konto.",
          "Konto und Monat wählst du oben; „Als CSV herunterladen“ speichert den Auszug.",
          "<b>Farben der Beträge (neu in 1.21):</b> wie unter „Buchungen“ – Gutschriften <span class=\"plus\">grün</span>, Abbuchungen ab 100 € <span style=\"color:" + ORANGE + "\">orange</span>, ab 1.000 € <span class=\"minus\">rot</span>.",
          "<b>Umbuchungen (neu in 1.23):</b> Im Auszug stehen sie immer – wie bei der Bank, damit der laufende Kontostand nachvollziehbar bleibt –, aber blass auf grauem Grund, der Betrag in Klammern und ohne Farbe.",
          "Eine Buchung antippen wie unter „Buchungen“: umbenennen, Kategorie oder Notiz ändern, Text markieren und kopieren – und darunter <b>Kopieren</b>, <b>Teilen</b>, <b>Als Aufgabe</b> und <b>Claude fragen</b>.",
          "Hat der peBs Assistent einer Buchung eine Rechnung zugeordnet, steht sie aufgeklappt darunter – ein Tipp auf den Titel öffnet sie im Assistenten, „Zuordnung lösen“ nimmt sie weg.",
        ],
        vertraege: [
          "Fixkosten je Monat und Jahr, feste Einnahmen, Sparraten und Abos; „Ausgeblieben“ zählt Verträge, deren Zahlung fehlt.",
          "Jeder Vertrag hat Zyklus, Betrag, Jahressumme, nächste Buchung, Status (läuft, ausgeblieben, beendet) und Preisänderungen; schwankende Beträge zählen als „variabel“.",
          "<b>So werden Verträge erkannt (ab 1.16.0):</b> zuerst an der Nummer im Verwendungszweck – Vertrags-, Versicherungs-, Kunden- oder Ratenplannummer, die in mehreren Buchungen steht. Das klappt über alle Formate der Exporte hinweg (alte Buchungstexte mit SEPA-Angaben, Monate ohne Mandat) und auch, wenn die Nummer am Wort hängt. Steht „neu (bisher: alt)“ im Text, läuft der Vertrag unter der neuen Nummer weiter. Läuft unter einer Kundennummer ein Ratenplan mit eigener Nummer neben den Rechnungen (z. B. fürs Handy), ist er ein eigener Vertrag – Rechnungen mit ähnlichem Betrag kommen nicht hinein. Viele Versicherer ziehen alle Verträge eines Kunden mit derselben Gläubiger-ID und demselben Mandat ein: Verschiedene Nummern bleiben deshalb verschiedene Verträge (z. B. Kfz- und Zusatz-Krankenversicherung), und ein neuer Betrag zählt nur als Preisänderung, wenn die Nummer gleich ist – ohne Nummer, wenn Gläubiger und Art (Unterkategorie) passen. Jährliche Beiträge mit wechselnder Höhe (z. B. Kfz) stehen samt Vorgeschichte in einem Vertrag; ein Gehalt mit Urlaubs- und Weihnachtsgeld ist ein Vertrag mit schwankendem Betrag. Heißen mehrere Verträge gleich (z. B. nur nach dem Versicherer), hängen Art und Nummer aus dem Verwendungszweck daran, etwa „… Kfz-Versicherung 12345678“. Ohne Nummer zählen wie bisher Mandat bzw. Gegenpartei. Telefonnummern, Mandats-, End-to-End- und Bestellnummern zählen nie als Vertragsnummer.",
          "Antippen zum Umbenennen, Einordnen, Ignorieren oder als beendet bzw. gekündigt markieren. Darunter die Zahlungen der nächsten Wochen.",
          "<b>Beendet und gekündigt (neu in 1.24):</b> „Beendet“ heißt: ab der letzten Zahlung keine mehr erwarten – per Knopf an einer ausgebliebenen Zahlung (hier unter „Zahlungen der nächsten Wochen“, auf der Übersicht unter „Nächste Zahlungen“ und an den Hinweisen) oder mit dem Haken „beendet“ im aufgeklappten Vertrag und „Speichern“. Der Vertrag steht dann unter „Beendet“ mit „(von dir)“ und zählt nicht mehr bei Fixkosten, Prognose, nächsten Zahlungen und im Kalender. Kommt danach doch wieder eine Zahlung, läuft er weiter (Marke „wieder gebucht“, Hinweis mit „Trotzdem beendet“, falls es nur eine letzte Abrechnung war). <b>„Gekündigt zum“ wirkt jetzt auch:</b> Nach diesem Tag erwartet die Integration keine Zahlung mehr; ist er erreicht, steht der Vertrag unter „Beendet“. Bis dahin läuft er ohne weitere Zahlung. Eine Zahlung bis etwa einen halben Zyklus nach dem Tag (monatlich gut drei Wochen) zählt noch als letzte, etwa eine Abrechnung im Nachhinein; bucht es später weiter ab, gilt die Kündigung nicht – Marke „trotz Kündigung gebucht“ und ein wichtiger Hinweis.",
          "<b>„beendet · zuletzt …“ (neu in 1.36.1):</b> Die Marke an einem beendeten Vertrag nennt den Tag seiner letzten Zahlung – mit Jahr, wenn er nicht aus diesem Jahr ist (vorher stand dort nur „beendet 15.11.“, auch bei einem Vertrag, der schon im Vorjahr endete).",
          "<b>Farben der Beträge (neu in 1.22):</b> Unter „Zahlungen der nächsten Wochen“ stehen Gutschriften <span class=\"plus\">grün</span>, Abbuchungen ab 100 € <span style=\"color:" + ORANGE + "\">orange</span> und ab 1.000 € <span class=\"minus\">rot</span> – wie bei den Buchungen. In der Liste der Verträge bleibt es wie bisher: Einnahmen grün, Ausgaben in der normalen Schriftfarbe.",
          "<b>Abos über PayPal (neu in 1.28):</b> Der Vertrag hängt an der Zahlung beim Händler im PayPal-Konto. Die Abbuchung von PayPal beim Girokonto ist nur die Gegenbuchung derselben Zahlung (⇄ in den Buchungen) und wird kein eigener Vertrag mehr – bisher stand ein Abo über PayPal deshalb oft zwei- oder dreimal unter „Zahlungen der nächsten Wochen“. Aufgeklappt steht beim Konto „bezahlt über …“: das Konto, von dem PayPal zuletzt abgebucht hat; dort rechnet auch die Prognose des Girokontos mit. Fehlt im Export einmal die Zahlung im PayPal-Konto, zählt die Abbuchung vom Girokonto als Zahlung des Vertrags. Das SEPA-Mandat von PayPal gilt für alle Einkäufe mit PayPal; es macht deshalb aus Abbuchungen keinen Vertrag – es zählt der Händler.",
          "<b>Zwei Abos beim selben Händler (neu in 1.28):</b> Laufen zwei gleiche Abos nebeneinander (z. B. jedes Jahr am 3. und am 10. März), bekommt jedes seine Zahlungen nach seinem Takt – auch wenn in einem Jahr eine Zahlung fehlt. Beide heißen wie der Händler; mit einem eigenen Namen (aufklappen, Name eintragen, Speichern) kannst du sie auseinanderhalten.",
          "<b>Preiserhöhung bei Jahres- und Halbjahresabos (neu in 1.28):</b> Steigt der Preis um mehr als 12 % (z. B. von 39,99 € auf 47,99 €), läuft der Vertrag mit dem neuen Betrag weiter, wenn die Zahlung im Takt liegt – mit Marke „+20,0 %“ und Hinweis „Teurer“. Bisher blieb die neue Zahlung ohne Vertrag, und der alte erwartete die schon bezahlte Zahlung weiter. Ohne Nummer im Verwendungszweck nur, wenn beim Händler sonst nichts bezahlt wurde: Bei Amazon &amp; Co. wäre ein Einkauf zufällig zum Termin kein neuer Preis.",
          "<b>Abos über Google (neu in 1.17):</b> Sobald die Belege aus dem Postfach den Buchungen zugeordnet sind, ist jedes Produkt ein eigener Vertrag – „Name (Google Play)“ für Käufe über Google Play, „Name (Google)“ für andere Zahlungen an Google wie YouTube. Vorher liefen alle Zahlungen an Google als ein Vertrag „Google Play Store“ mit wechselndem Betrag. Hattest du dem bisherigen Vertrag einen eigenen Namen, eine Kategorie oder eine Notiz gegeben, bleibt sie bei dem Produkt, zu dem seine letzten Zahlungen gehören – dort bei Bedarf anpassen.",
          "Unter einem aufgeklappten Vertrag: <b>Kopieren</b>, <b>Teilen</b>, <b>Als Aufgabe</b> und <b>Claude fragen</b> – mit Betrag, Zyklus, Jahressumme, Konto, seit wann, Zahlungen, Preisänderungen, Kündigung und Notiz (z. B. „Kann ich das günstiger bekommen?“).",
        ],
        kategorien: [
          "Ausgaben nach Kategorie mit Unterkategorien, Verlauf und Vergleich zum Schnitt.",
          "Eine Kategorie antippen öffnet die passenden Buchungen.",
          "<b>Kassenzettel (neu in 1.26, mit peBs Einkäufe):</b> Liest Claude einen Kassenzettel (über den peBs Assistenten), ordnet diese Integration ihn der Kartenzahlung mit genau diesem Betrag zu (0–7 Tage nach dem Einkauf, am liebsten mit dem Laden im Text). Für die Auswertung zählt die Buchung dann aufgeteilt nach den Kategorien der Artikel – so wird aus „Lebensmittel / Supermarkt“ z. B. „Lebensmittel / Obst &amp; Gemüse“, „Lebensmittel / Getränke“ und „Drogerie / Koerperpflege“. Die Summen bleiben gleich; was auf dem Bon nicht lesbar war, bleibt in der Kategorie der Buchung. In der Liste steht die Buchung mit dem ganzen Betrag und der Marke „Kassenzettel“; beim Filter nach einer Kategorie (oder beim Antippen einer Kategorie hier) stehen stattdessen die Teile mit „laut Kassenzettel“. Eine eigene Kategorie an der Buchung geht vor – dann wird nicht aufgeteilt. Welche Kategorie ein Artikel bekommt, stellst du in peBs Einkäufe ein.",
          "<b>Kassenzettel</b> (unten, zum Aufklappen): wie viele Bons einer Buchung zugeordnet und aufgeteilt sind, Kartenzahlungen laut Bon ohne Buchung (z. B. ein anderes Konto) und was du in 12 Monaten bar bezahlt hast – deine Bargeld-Abhebungen nach den Kategorien der Artikel aufgeschlüsselt.",
          "<b>Kategorien aus der Bestellliste</b> (unten, zum Aufklappen): wie viele Buchungen von Amazon &amp; Co. einer Bestellung zugeordnet sind und je Warengruppe der Bestellliste die Kategorie, die sie ergibt. Eine Kategorie eintragen (Haupt/Unter) und „Speichern“ – „Vorgabe“ nimmt die eigene wieder weg, leer heißt: keine Kategorie aus der Bestellung. Mit einer <b>Regel mit Stichwörtern</b> gilt eine Kategorie nur für Artikel, die eines der Wörter enthalten (z. B. „Nager, Meerschwein“ → Haustiere/Meerschweinchen in „Aquaristik &amp; Tierbedarf“). Danach ordnet die Integration alle betroffenen Buchungen sofort neu ein.",
        ],
        analysen: [
          "Einnahmen, Ausgaben und Sparen je Jahr, Sparquote, Fixkosten gegen variable Ausgaben, Wochentage, Ausgaben je Tag im Kalender, Betragsstufen sowie Bargeld und Gebühren.",
          "Antippen oder darüberfahren zeigt die Werte.",
        ],
        pruefungen: [
          "<b>Bereiche und Zahlen (neu in 1.44):</b> Die offenen Hinweise stehen in farbigen Bereichen – rot „Wichtig“, orange „Prüfen“, blau „Hinweise“ –, jeder mit seiner Anzahl in Orange. Zusammen ergeben sie die Zahl am Reiter „Prüfungen“, am Tab „Kontoauszüge“ und ihren Anteil links bei „Finanzen“. Oben steht die Aufteilung, antippen springt zum Bereich.",
          "Unter jedem Hinweis (auch auf der Übersicht): <b>Kopieren</b>, <b>Teilen</b>, <b>Als Aufgabe</b> und <b>Claude fragen</b> – mit Text, Quelle und deiner Antwort; als Aufgabe mit Titel = Hinweis und Tag #Finanzen. Danach steht dort „Als Aufgabe angelegt: …“ mit Link – auf jedem Gerät (die Aufgabe merkt sich in peBs Familienaufgaben ab 1.13.0, aus welchem Eintrag sie kommt; erledigt mit „erledigt“ dahinter, gelöscht ohne Hinweis; vorher angelegte nur auf dem Gerät, mit dem sie angelegt wurden).",
          "Hinweise und Vorschläge: Lücken im Export (Kontostand passt nicht), doppelte Abbuchungen, Rücklastschriften, ausgebliebene Gehälter oder Beiträge, Preiserhöhungen, neue oder kleine Abos, doppelte Verträge, Gebühren und Dispo, knapper Kontostand, große Ausgaben.",
          "<b>Details (neu in 1.32):</b> Unter jedem Hinweis mit Vertrag oder Buchungen steht zugeklappt „Details: …“ mit den wichtigsten Angaben schon in der Zeile; aufgeklappt alles zum Vertrag und jede Buchung mit ganzem Buchungstext, Mandat und Bestellung.",
          "<b>Dazu in anderen Integrationen (neu in 1.32):</b> Was deine anderen peBs-Integrationen zum Hinweis wissen (über die Zentrale im peBs Assistenten). Erledigt an einer Stelle heißt erledigt überall – mit „erledigt in … am …“ und „Wieder zeigen“.",
          "<b>Anderes Konto (neu in 1.32):</b> Läuft ein Vertrag mit gleichem Betrag nahtlos über ein anderes Konto bzw. ein neues Lastschrift-Mandat weiter, bleibt er ein Vertrag; der Hinweis nennt altes und neues Konto.",
          "Je Hinweis: „Erledigt“, „Später“ oder „Ignorieren“; „Wieder zeigen“ holt ihn zurück. Seit 1.33 wirkt das sofort – ohne neue Auswertung, die vorher bis zu einer Minute dauerte. Bei ausgebliebenen Zahlungen und „keine Abbuchung mehr“ steht davor <b>Beendet</b> (neu in 1.24): Der Vertrag gilt dann als beendet, und der Hinweis verschwindet.",
          "<b>Antworten und abhaken lassen (neu in 1.33):</b> Hast du Claude zu einem Hinweis gefragt, steht unter der letzten Antwort <b>Antworten</b>. Das Feld öffnet sich direkt darunter; deine Antwort geht als weitere Frage zum selben Hinweis, und Claude sieht dazu seine Antwort. Schreibst du, dass es für dich erledigt oder in Ordnung ist (z. B. „Hab ich gesehen, passt so“), hakt Claude den Hinweis ab – du drückst nichts mehr. Offene Hinweise derselben Art mit genau demselben Titel gehören zur selben Sache und werden mit abgehakt (etwa „Teurer: …“ bei zwei gleichen Abos). Unter der Antwort steht, was abgehakt wurde, mit <b>Rückgängig</b> (öffnet die Hinweise wieder, solange du sie nicht selbst geändert hast); der Hinweis trägt die Marke „erledigt · von Claude“, und im peBs Assistenten bleibt dazu nichts unter „Zu tun“. Bei einer Frage oder Zweifeln hakt Claude nichts ab, und schon erledigte Hinweise kann Claude nicht wieder öffnen – dafür „Wieder zeigen“.",
          "<b>Buchungen zum Hinweis:</b> „Buchungen“ unter einem Hinweis öffnet den Tab „Buchungen“ mit genau den Buchungen dazu; oben steht dann „Hinweis: …“ – ein Tipp darauf zeigt wieder alle Buchungen.<ul><li>Verträge: alle Zahlungen des Vertrags.</li><li>„Mehr als sonst“: die Kategorie im genannten Monat, gezählt wie im Hinweis (ohne Umbuchungen, z. B. PayPal-Aufladungen) – Abbuchungen minus Gutschriften ergeben genau seinen Betrag.</li><li>„Doppelt abgebucht?“ und „Große Ausgabe“: genau diese Buchungen.</li><li>Rücklastschrift: alle Zahlungen der Gegenpartei.</li><li>„Lücke im Export“ (neu in 1.18): die vorhandenen Buchungen des Kontos vom letzten passenden Tag bis zur Lücke.</li><li>„Im Minus“ (neu in 1.18): die Buchungen des Kontos in den 30 Tagen bis zum tiefsten Stand – was es so weit ins Minus zog. „12 Monate“ in der Zeitraum-Auswahl zeigt das ganze Jahr des Kontos.</li><li>„Bankgebühren“ (neu in 1.18): alle Buchungen mit Entgelt oder Zinsen der 12 Monate. Bei einer Abhebung am Automaten mit Entgelt steht die ganze Abhebung da; die Kachel „Entgelte und Zinsen“ zählt davon nur das Entgelt und ergibt genau den Betrag des Hinweises.</li><li>„kleine Abos“ und „Mehrfach“ (neu in 1.18): die Zahlungen dieser Verträge der letzten 12 Monate. Der Hinweis rechnet mit dem heutigen Preis aufs Jahr – hat sich ein Preis geändert, weicht die Summe etwas ab.</li></ul>Keinen Knopf haben nur Hinweise ohne eigene Buchungen (Prognose, Rücklage, viel Geld auf dem Girokonto, Export).",
          "<b>PayPal: Zahlung und Abbuchung (neu in 1.20):</b> Wie viele Abbuchungen bei Karte oder Bank zu einer Zahlung im PayPal-Konto gehören – von Finanzguru als Umbuchung markiert oder von der Integration selbst erkannt (diese zählten vorher doppelt; „Diese zeigen“ listet sie). Woran sie erkannt wurden, steht an der aufgeklappten Buchung; dort lässt sich eine auch wieder mitzählen.",
          "<b>Anderes PayPal-Konto (neu in 1.38):</b> Unter „PayPal: Zahlung und Abbuchung“ steht jedes weitere PayPal-Konto, das von deinen Bankkonten abbucht – mit Anzahl, Summe, Zeitraum und häufigsten Händlern. Trag dort einen Namen ein (z. B. den deines Partners), dann steht er an allen Buchungen; leer speichern entfernt ihn. Hat jemand Mandate bei zwei Bankkonten, stehen sie einzeln da und können gleich heißen.",
          "<b>PayPal: Abbuchungen ohne Zahlung im PayPal-Konto (neu in 1.29):</b> Darunter steht, wie viele Abbuchungen von PayPal jetzt als Ausgabe zählen, weil im PayPal-Konto nur die automatische Aufladung steht, und wie viele Umbuchung bleiben (PayPal selbst bzw. ohne Händler, oder mit passender Zahlung im PayPal-Konto) – je mit Summe und „Diese zeigen“.",
          "Dazu der Abgleich mit den Verträgen von Finanzguru, Erstattungen mit dem passenden Kauf und woher die Kategorien kommen (Finanzguru, Bestellliste, Stichwörter, eigene, Regeln) – samt deinen eigenen Regeln und Namen (zum Löschen).",
        ],
        steuer: [
          "Je Jahr: Handwerkerleistungen, haushaltsnahe Dienstleistungen, Kinderbetreuung, Spenden (bis 300 € genügt der Kontoauszug), Krankheitskosten, Versicherungen und Bankentgelte – mit Quelle und Stand der Regeln.",
          "Erkannt an Mustern in den Buchungen – für die Steuererklärung sind die Belege maßgeblich.",
          "Eine Art aufklappen: darunter <b>Kopieren</b>, <b>Teilen</b>, <b>Als Aufgabe</b> und <b>Claude fragen</b> – Teilen z. B. an den Steuerberater; mit Summe, möglicher Ermäßigung, Erklärung, Quelle und allen gezeigten Zahlungen (Tags #Finanzen, #Steuern).",
          "Kapitalerträge (Zinsen, Dividenden, einbehaltene Kapitalertragsteuer) und die Freistellungsaufträge stehen in peBs Versicherungen &amp; Verträge im Tab „Freistellungsaufträge“ – dort auch, wie sich zu viel gezahlte Steuer zurückholen lässt.",
        ],
        import: [
          this._d?.ablage?.eingang && `<b>Über den Eingang:</b> Was du in „${esc(this._d.ablage.eingang.text.split(" › ").pop())}“ legst, sieht sich peBs Assistent an. Einen Finanzguru-Export (Name „…-Export-Alle_Buchungen.xlsx“ oder eine Excel-Datei mit dessen Spalten) erkennt er nach etwa ${this._d.ablage.eingang.ruhe_min || 5} Minuten, verschiebt ihn in den Finanzguru-Ordner und lässt ihn hier sofort einlesen – ohne Paperless und ohne Claude. Am Dokument im Assistenten steht danach, wie viele Buchungen neu waren.`,
          this._d?.ablage?.eingang && `Der <b>Finanzguru-Ordner</b> bleibt die Ablage aller Exporte, weil „Alle Exporte neu einlesen“ sie braucht. Hineinlegen kannst du dort weiterhin – dann prüft diese Integration selbst, alle ${this._d.ablage.intervall || 30} Minuten oder sofort mit „Jetzt prüfen“.`,
          "<b>Finanzguru-Ordner aus peBs Ordnerstruktur (neu in 1.13):</b> Ist nichts eingetragen, fragt diese Integration peBs Ordnerstruktur nach dem Ordner für Konten (gemeinsame Bereiche zuerst) – in einem Bereich, der dort noch keine Struktur hat (etwa ein gemeinsamer Ordner vor dem Aufräumen), nach dem vorhandenen Ordner, der zu Konten bzw. Finanzen passt. Liegt dort ein Unterordner mit „finanzguru“ im Namen oder schon ein Export, wird er die Ablage – so findet sie den Ordner auch, nachdem peBs Ordnerstruktur ihn beim Aufräumen verschoben hat. Sonst bleibt es beim bisher gefundenen Ordner; gibt es noch keinen, wird der Konten-Ordner aus peBs Ordnerstruktur die Ablage. Ein eingetragener Ordner geht immer vor.",
          "Hier stehen Ordner, Dateien und der Stand der Prüfung – immer der aktuelle Stand, auch wenn nichts Neues kam. „Jetzt prüfen“ sieht sofort nach, „Alle Exporte neu einlesen“ liest alles noch einmal – solange dreht sich das ⟳ am Knopf, danach steht dort kurz „Geprüft“ bzw. „Eingelesen“ mit ✓ (oder rot der Grund).",
          "Nach jedem Import rechnen peBs Strom &amp; Wasser und peBs Versicherungen &amp; Verträge neu.",
          "<b>PayPal-Belege aus dem Postfach (neu in 1.40):</b> Zum Aufklappen: wie viele Zahlungen einen Beleg haben, wann zuletzt geholt wurde (alle 3 Stunden) und welche Abbuchungen ohne Händler und ohne Beleg bleiben. Für ein anderes PayPal-Konto (z. B. das deines Partners) kommen Belege nur an, wenn dort die Mails von PayPal automatisch an dein Postfach weitergeleitet werden – mit unverändertem Absender. Dann ordnet die Integration sie am Namen in der Anrede dem anderen Konto zu.",
          "<b>Google-Belege aus dem Postfach (neu in 1.17, zum Aufklappen):</b> wie viele Zahlungen an Google einen Beleg haben, wann zuletzt geholt wurde (alle 3 Stunden; Fehler rot) und wie viele Mails und Belege gelesen sind. „Jetzt holen“ liest nur neue Mails, „Alle neu lesen“ alles noch einmal (dauert ein paar Minuten, läuft notfalls im Hintergrund weiter – die Karte zeigt den Stand, sobald er fertig ist); solange dreht sich das ⟳ am Knopf. „Wofür Google Geld bekam“ listet die Produkte mit Anzahl, Summe und letzter Zahlung – antippen zeigt die Buchungen. „Belege ohne Buchung“ sind Zahlungen, die in keinem Konto aus Finanzguru stehen. Darunter die Links, um selbst bei Google, YouTube und PayPal nachzusehen. Ohne peBs Assistent mit Postfach kommen keine neuen Belege; die geholten bleiben. Mit peBs Google Play (ab 1.19) heißt der Abschnitt „Google-Belege von peBs Google Play“: „Jetzt holen“ lässt peBs Google Play neue Mails holen und übernimmt die Belege; neu gelesen wird dort.",
        ],
      };
      return texte[tab] ? this._hilfe(`tab:${tab}`, titel, texte[tab]) : "";
    }

    _breiteVon(sel) {
      const el = this.shadowRoot.querySelector(sel);
      return el ? Math.max(260, el.clientWidth || this.clientWidth - 40) : 300;
    }

    _setze(name, html) {
      const el = this.shadowRoot.querySelector(`.chart[data-chart="${name}"]`);
      if (el) el.innerHTML = html;
    }

    // Diagramme nach dem Aufbau zeichnen (Breite ist dann bekannt)
    _zeichnen() {
      const d = this._d;
      if (!d) return;
      const b = (n) => this._breiteVon(`.chart[data-chart="${n}"]`);
      const monate = (d.monate || []).slice(-24);
      const hat = (n) => this.shadowRoot.querySelector(`.chart[data-chart="${n}"]`);
      if (hat("monate")) {
        this._setze("monate", saeulen({
          breite: b("monate"), hoehe: 210, labels: monate.map((m) => monatK(m.monat)), tipLabel: (i) => monatL(monate[i].monat) + (monate[i].laufend ? " (läuft)" : ""),
          gruppen: [
            { name: "Einnahmen", farbe: "#43a047", werte: monate.map((m) => m.einnahmen) },
            { name: "Ausgaben", farbe: "#e53935", werte: monate.map((m) => -m.ausgaben) },
            { name: "Sparen", farbe: "#fb8c00", werte: monate.map((m) => -m.sparen) },
          ],
          linie: { name: "Übrig", farbe: BLAU, werte: monate.map((m) => m.netto) },
          blass: (i) => monate[i].laufend,
        }));
      }
      if (hat("saldo")) {
        const gs = d.gesamtsaldo || {};
        const reihen = [{ name: "Alle Konten", farbe: BLAU, punkte: gs.verlauf || [], dicke: 2.4, flaeche: true }];
        (d.konten || []).filter((k) => k.verlauf && k.verlauf.length > 1).forEach((k, i) => reihen.push({ name: k.name, farbe: FARBEN[(i + 2) % FARBEN.length], punkte: k.verlauf, dicke: 1.3 }));
        this._setze("saldo", linien({ breite: b("saldo"), hoehe: 220, reihen }));
      }
      if (hat("verlauf") && d.monatsverlauf && d.monatsverlauf.monat) {
        const mv = d.monatsverlauf;
        const tage = (mv.schnitt || []).map((_, i) => `${mv.monat}-${String(i + 1).padStart(2, "0")}`).filter((iso) => !Number.isNaN(new Date(`${iso}T12:00:00`).getTime()) && new Date(`${iso}T12:00:00`).getMonth() + 1 === Number(mv.monat.slice(5, 7)));
        this._setze("verlauf", linien({
          breite: b("verlauf"), hoehe: 180, abNull: true,
          reihen: [
            { name: "Schnitt 6 Monate", farbe: "#9e9e9e", punkte: tage.map((t, i) => [t, mv.schnitt[i]]), strich: "5 4" },
            { name: monatL(mv.monat), farbe: ROT, punkte: (mv.aktuell || []).map((v, i) => [tage[i], v]).filter((p) => p[0]), dicke: 2.4 },
          ],
        }));
      }
      if (hat("prognose") && d.prognose) {
        const p = d.prognose;
        this._setze("prognose", linien({
          breite: b("prognose"), hoehe: 190,
          reihen: [{ name: "Girokonten", farbe: BLAU, punkte: p.verlauf, flaeche: true }],
          hlinien: [{ v: 0, farbe: ROT, text: "0 €" }],
          marker: [{ d: p.tiefpunkt.datum, v: p.tiefpunkt.saldo, farbe: ROT, tip: `<b>Tiefster Stand</b><br>${datum(p.tiefpunkt.datum)}: ${eur(p.tiefpunkt.saldo)}` }],
        }));
      }
      if (hat("vertragring")) {
        const z = d.vertraege_zusammenfassung || {};
        const teile = Object.entries(z.je_kategorie || {}).map(([k, v]) => ({ label: k, wert: v, farbe: farbeFuer(k) }));
        this._setze("vertragring", ring(teile, 170, eurK(z.fixkosten_jahr), "Fixkosten im Jahr"));
      }
      if (hat("katring")) {
        const z = (d.kategorien || {})[this._zeitraum] || {};
        const teile = (z.kategorien || []).filter((k) => !k.sparen && k.summe > 0).map((k) => ({ label: k.name, wert: k.summe, farbe: farbeFuer(k.name) }));
        this._setze("katring", ring(teile, 180, eurK(z.summe), ZEITRAUM_NAMEN[this._zeitraum]));
      }
      if (hat("katverlauf")) {
        const v = (d.kategorien || {}).verlauf || { monate: [], reihen: [] };
        this._setze("katverlauf", saeulen({
          breite: b("katverlauf"), hoehe: 220, gestapelt: true, labels: v.monate.map(monatK), tipLabel: (i) => monatL(v.monate[i]),
          gruppen: v.reihen.map((r) => ({ name: r.name, farbe: farbeFuer(r.name), werte: r.werte })),
          blass: (i) => i === v.monate.length - 1,
        }));
      }
      if (hat("fixvar")) {
        this._setze("fixvar", saeulen({
          breite: b("fixvar"), hoehe: 190, gestapelt: true, labels: monate.map((m) => monatK(m.monat)), tipLabel: (i) => monatL(monate[i].monat),
          gruppen: [
            { name: "Fix (Verträge)", farbe: "#5e35b1", werte: monate.map((m) => m.fix) },
            { name: "Variabel", farbe: "#00acc1", werte: monate.map((m) => m.variabel) },
          ],
          blass: (i) => monate[i].laufend,
        }));
      }
      if (hat("sparquote")) {
        const voll = monate.filter((m) => !m.laufend && ok(m.sparquote));
        this._setze("sparquote", saeulen({
          breite: b("sparquote"), hoehe: 170, labels: voll.map((m) => monatK(m.monat)), tipLabel: (i) => monatL(voll[i].monat), yFmt: (v) => `${zahlF(v * 100)} %`, tipFmt: (v) => pct(v),
          gruppen: [{ name: "Sparquote", farbe: "#43a047", werte: voll.map((m) => m.sparquote) }],
        }));
      }
      if (hat("bargeld")) {
        this._setze("bargeld", saeulen({
          breite: b("bargeld"), hoehe: 160, labels: monate.map((m) => monatK(m.monat)), tipLabel: (i) => monatL(monate[i].monat),
          gruppen: [
            { name: "Bargeld", farbe: "#6d4c41", werte: monate.map((m) => m.bargeld) },
            { name: "Gebühren", farbe: "#e53935", werte: monate.map((m) => m.gebuehren) },
          ],
        }));
      }
      if (hat("wochentage")) {
        const w = (d.muster || {}).wochentage || [];
        this._setze("wochentage", saeulen({ breite: b("wochentage"), hoehe: 160, labels: w.map((x) => x.tag), gruppen: [{ name: "Ø je Woche", farbe: "#3949ab", werte: w.map((x) => x.je_woche) }] }));
      }
      if (hat("stufen")) {
        const st = (d.muster || {}).stufen || [];
        this._setze("stufen", saeulen({
          breite: b("stufen"), hoehe: 160, labels: st.map((x) => (x.bis ? `<${zahlF(x.bis)}` : `>${zahlF(x.von)}`)), yFmt: (v) => zahlF(v), tipFmt: (v) => zahlF(v),
          tipLabel: (i) => (st[i].bis ? `${zahlF(st[i].von)}–${zahlF(st[i].bis)} €` : `ab ${zahlF(st[i].von)} €`) + ` · zusammen ${eur(st[i].summe)}`,
          gruppen: [{ name: "Anzahl", farbe: "#00897b", werte: st.map((x) => x.anzahl) }],
        }));
      }
      if (hat("kalender")) {
        const m = d.muster || {};
        this._setze("kalender", kalender(m.tage || [], m.von, d.kennzahlen.stand, b("kalender")));
      }
      if (hat("jahre")) {
        const j = d.jahre || [];
        this._setze("jahre", saeulen({
          breite: b("jahre"), hoehe: 190, labels: j.map((x) => x.jahr),
          gruppen: [
            { name: "Einnahmen", farbe: "#43a047", werte: j.map((x) => x.einnahmen) },
            { name: "Ausgaben", farbe: "#e53935", werte: j.map((x) => x.ausgaben) },
            { name: "Sparen", farbe: "#fb8c00", werte: j.map((x) => x.sparen) },
          ],
        }));
      }
      if (hat("vertragdetail")) {
        for (const el of this.shadowRoot.querySelectorAll('.chart[data-chart="vertragdetail"]')) {
          const v = (d.vertraege || []).find((x) => x.id === el.dataset.id);
          if (!v) continue;
          el.innerHTML = saeulen({ breite: Math.max(260, el.clientWidth || 300), hoehe: 140, labels: tageAchse(v.verlauf.map((p) => p[0])), tipLabel: (i) => datum(v.verlauf[i][0]), gruppen: [{ name: "Betrag", farbe: v.richtung === "einnahme" ? "#43a047" : "#5e35b1", werte: v.verlauf.map((p) => p[1]) }] });
        }
      }
    }

    // ---------- Tabs

    _kpi(icon, label, wert, unter = "", klasse = "") {
      return `<div class="kpi"><div class="l"><ha-icon icon="${icon}"></ha-icon>${esc(label)}</div><div class="w ${klasse}">${wert}</div><div class="s">${unter || "&nbsp;"}</div></div>`;
    }

    _ablageBox(kurz = false) {
      const a = this._d.ablage || {};
      const kz = this._d.kennzahlen || {};
      const e = a.eingang; // mit peBs Assistent: dessen Eingang – der gibt den Export hierher weiter
      const titel = e ? "Neuen Finanzguru-Export einfach in den Eingang legen:" : "Neuen Finanzguru-Export hier ablegen:";
      const unten = kurz
        ? `<div class="klein">Letzter Export vom ${datum(kz.stand)}${ok(kz.export_alter_tage) ? ` (${kz.export_alter_tage} Tage alt)` : ""} · wird automatisch übernommen</div>`
        : `<div class="klein">${esc(a.hilfe || "")}</div>${e ? `<div class="klein">Dort landet er danach (direkt hineinlegen geht auch): 📁 ${esc(a.text || "Finanzguru-Ordner")}${a.quelle === "ordnerstruktur" ? " – Ordner aus peBs Ordnerstruktur" : ""}</div>` : ""}`;
      return `<div class="ablage"><div class="klein">${titel}</div><div class="pfad">📁 ${esc(e ? e.text : (a.text || "Synology Drive"))}</div>${unten}</div>`;
    }

    // Weitergeben (Kopieren, Teilen, Als Aufgabe): Hinweis mit Quelle und deiner Antwort
    _hinweisWg(h, q) {
      const art = h.antwort?.art || (h.offen ? "" : "erledigt");
      const text = [h.text, q ? `Quelle: ${q.titel}${q.url ? ` – ${q.url}` : ""}${q.stand ? ` (Stand ${q.stand})` : ""}` : "", art ? `Deine Antwort: ${art}` : ""].filter(Boolean).join("\n\n");
      // Offene Hinweise darf Claude abhaken, wenn du in der Rückfrage sagst, dass es für dich erledigt ist (ab 1.33.0)
      const erledigen = h.offen ? { domain: "pebs_kontoauszuege", ziel: `hinweis:${h.id}`, was: `Hinweis „${h.titel}“` } : null;
      return PebsWeitergeben.knoepfe(this, { id: `hinweis:${h.id}`, titel: `${{ hoch: "Wichtig", mittel: "Prüfen" }[h.schwere] || "Hinweis"}: ${h.titel}`, aufgabe: h.titel, text, quelle: HERKUNFT, tags: ["Finanzen"], erledigen });
    }

    _hinweisHtml(h) {
      const q = h.q && this._d.quellen && this._d.quellen[h.q];
      // ab 1.32.0: in einer anderen peBs-Integration erledigt (über die Zentrale im peBs Assistenten); ab 1.33.0 von
      // Claude abgehakt (Rückfrage „passt so“) – die Notiz mit deiner Antwort steht im Tooltip
      const vb = h.antwort?.verbund;
      const marke = h.offen ? "" : vb ? `${vb.status === "ignoriert" ? "ignoriert" : "erledigt"} in ${vb.von_name || vb.von}${vb.zeit ? ` am ${datum(String(vb.zeit).slice(0, 10))}` : ""}` : `${h.antwort?.art || "erledigt"}${h.antwort?.von === "claude" ? " · von Claude" : ""}`;
      return `<div class="hinweis ${h.schwere} ${h.offen ? "" : "zu"}" data-hinweis="${esc(h.id)}"><div class="ht">${esc(h.titel)}${marke ? ` <span class="marke grau"${h.antwort?.notiz ? ` title="${esc(h.antwort.notiz)}"` : ""}>${esc(marke)}</span>` : ""}</div>
        <div class="hx">${esc(h.text)}</div>
        ${q ? `<div class="klein">Quelle: ${q.url ? `<a href="${esc(q.url)}" target="_blank" rel="noreferrer">${esc(q.titel)}</a>` : esc(q.titel)} (${esc(q.stand)})</div>` : ""}
        ${this._hinweisDetailsHtml(h)}
        ${PebsVerbund.html(this, { herkunft: DOMAIN, id: h.id, schluessel: h.schluessel, bezuege: h.bezuege })}
        ${this._hinweisWg(h, q)}
        <div class="knoepfe">${h.offen && h.vertrag && BEENDEN_HINWEISE[h.art] ? `<button data-aktion="vertragbeendet|${esc(h.vertrag)}" title="Keine Zahlung mehr erwarten – fällt aus „Nächste Zahlungen“, Prognose und Fixkosten">${BEENDEN_HINWEISE[h.art]}</button>` : ""}${h.offen ? `<button data-aktion="antwort|${esc(h.id)}|erledigt">Erledigt</button><button data-aktion="antwort|${esc(h.id)}|spaeter">Später</button><button data-aktion="antwort|${esc(h.id)}|ignorieren">Ignorieren</button>` : `<button data-aktion="antwort|${esc(h.id)}|zuruecksetzen">Wieder zeigen</button>`}
        ${h.vertrag ? `<button data-aktion="filtervertrag|${esc(h.vertrag)}">Buchungen</button>` : h.filter || h.buchungen?.length ? `<button data-aktion="hinweisbuchungen|${esc(h.id)}">Buchungen</button>` : ""}</div></div>`;
    }

    /* Details unter einem Hinweis (ab 1.32.0): eingeklappt mit einer Kurzzeile – beim Vertrag was der Buchungstext
       bedeutet (Deutung), Betrag, Konto und seit wann; aufgeklappt alle Angaben zum Vertrag (auch Kontowechsel und ob
       die Bestellungen über dasselbe Mandat in der Bestellliste stehen) und jede Buchung dazu mit ganzem Buchungstext,
       Mandat und Bestellung. Die Buchungen holt die Karte erst beim Aufklappen (Dienst „buchungen“). */
    _hinweisDetailsHtml(h) {
      const v = h.vertrag ? (this._d.vertraege || []).find((x) => x.id === h.vertrag) : null;
      const fi = this._hinweisFilter(h);
      if (!v && !fi) return "";
      const key = `hd:${h.id}`;
      const auf = this._offen.has(key);
      const kurz = v
        ? [v.deutung, `${eur(v.betrag)} ${v.zyklus}`, v.konto, `${v.anzahl} Zahlung${v.anzahl === 1 ? "" : "en"} seit ${datum(v.erste)}`, v.bestellkonto && v.bestellkonto.eigen === false ? "vermutlich anderes Konto beim Händler" : ""]
        : ["die Buchungen dazu mit ganzem Buchungstext"];
      let inhalt = "";
      if (auf) {
        const zeilen = [];
        const z = (name, wert) => { if (wert) zeilen.push(`<div>${esc(name)}</div><div>${wert}</div>`); };
        if (v) {
          z("Laut Buchungstext", v.deutung ? esc(v.deutung) : "");
          z("Buchungstext (zuletzt)", v.zweck_letzter ? esc(v.zweck_letzter) : "");
          z("Konto", esc(v.konto || ""));
          z("Zahlart", esc(v.zahlart || ""));
          (v.kontowechsel || []).forEach((w) => z("Kontowechsel", w.von === w.nach ? `${datum(w.datum)}: neues Lastschrift-Mandat (${esc(w.nach)})` : `${datum(w.datum)}: ${esc(w.von)} → ${esc(w.nach)} (letzte Zahlung vorher ${datum(w.bis)})`));
          z("Wessen Konto?", v.bestellkonto ? esc(v.bestellkonto.text) : "");
          z("Zahlungen", `${v.anzahl} seit ${datum(v.erste)}, zuletzt ${datum(v.letzte)}${v.naechste ? `, nächste um den ${datum(v.naechste)}` : ""} – zusammen ${eur(v.summe)}`);
          z("Kategorie", esc(`${v.kategorie}${v.unterkategorie && v.unterkategorie !== v.kategorie ? ` / ${v.unterkategorie}` : ""}`));
          z("Erkannt von", esc({ beide: "Finanzguru und peBs", finanzguru: "Finanzguru", peBs: "peBs" }[v.quelle] || v.quelle || ""));
          if ((v.zusatz || []).length) z("Dazu gezählt", esc(v.zusatz.map((x) => `${datum(x[0])} ${eur(x[1])}`).join(", ")));
        }
        const st = this._hDet?.get(h.id);
        let buch = "";
        if (!st || st.laedt) buch = `<div class="klein">Buchungen werden geladen …</div>`;
        else if (st.fehler) buch = `<div class="klein">${esc(st.fehler)}</div>`;
        else {
          buch = (st.liste || []).map((b) => {
            const zt = zweckTeile(b);
            const sepa = this._sepaTeile(b).map(([n, w]) => `${n}: ${esc(w)}`).join(" · ");
            const best = b.bestellung && (b.bestellung.artikel || []).length ? `<div class="klein">Bestellung: ${esc(b.bestellung.artikel.join(", "))}${b.bestellung.nr ? ` (${esc(b.bestellung.nr)})` : ""}</div>` : "";
            const nr = b.bestellnr && b.bestellnr_fremd ? `<div class="klein warn">Bestellnummer ${esc(b.bestellnr)} steht nicht in deiner Bestellliste</div>` : "";
            const belege = (b.belege || []).map((x) => `<div class="klein">Beleg: ${esc(x.titel || x.art || "Dokument")}</div>`).join("");
            return `<div class="h-buchung"><div><b>${datum(b.datum)}</b> · ${esc(b.konto)} · <b class="${b.betrag < 0 ? "minus" : "plus"}">${eur(b.betrag)}</b>${b.deutung ? ` · ${esc(b.deutung)}` : ""}</div><div>${b.betrag > 0 ? "Absender" : "Empfänger"}: <b>${esc(b.empfaenger || b.gegenpartei || "nicht angegeben")}</b></div>${b.zweck_fund?.text ? `<div class="h-text">${esc(b.zweck_fund.text)} <span class="technik">${esc(b.zweck_fund.quelle)}</span></div>` : ""}<div class="${b.zweck_fund?.text ? "klein" : `h-text${zt.text ? "" : " fehlt"}`}">${esc(zt.text || "Kein Verwendungszweck angegeben")}${zt.technik ? ` <span class="technik">${esc(zt.technik)}</span>` : ""}</div>${sepa ? `<div class="klein">${sepa}</div>` : ""}${nr}${best}${belege}</div>`;
          }).join("") || `<div class="klein">Keine Buchungen gefunden.</div>`;
          if (st.anzahl > (st.liste || []).length) buch += `<div class="klein">… und ${st.anzahl - st.liste.length} weitere – „Buchungen“ zeigt alle.</div>`;
        }
        inhalt = `<div class="h-dinhalt">${zeilen.length ? `<div class="h-fakten">${zeilen.join("")}</div>` : ""}${buch}</div>`;
      }
      return `<div class="h-details${auf ? " auf" : ""}"><div class="h-dkopf" data-aktion="hdetails|${esc(h.id)}" title="${auf ? "Zuklappen" : "Alles dazu zeigen"}"><ha-icon icon="mdi:chevron-${auf ? "up" : "down"}"></ha-icon><span><b>Details:</b> ${esc(kurz.filter(Boolean).join(" · "))}</span></div>${inhalt}</div>`;
    }

    // Filter für den Dienst „buchungen“: genau die Buchungen eines Hinweises (wie „Buchungen“ darunter)
    _hinweisFilter(h) {
      if (h.vertrag) return { vertraege: [h.vertrag] };
      const fi = h.filter || (h.buchungen?.length ? { ids: h.buchungen } : null);
      if (!fi) return null;
      const aus = {};
      ["suche", "konto", "kategorie", "richtung", "von", "bis"].forEach((f) => { if (fi[f]) aus[f] = fi[f]; });
      if (Array.isArray(fi.ids)) aus.ids = fi.ids;
      if (Array.isArray(fi.vertraege)) aus.vertraege = fi.vertraege;
      if (fi.vertrag) aus.vertraege = [fi.vertrag];
      if (fi.gebuehren) aus.gebuehren = true;
      if (fi.auswertung) aus.auswertung = true;
      return aus;
    }

    _a_hdetails(hid) {
      const key = `hd:${hid}`;
      if (this._offen.has(key)) this._offen.delete(key);
      else {
        this._offen.add(key);
        const h = (this._d?.hinweise || []).find((x) => x.id === hid);
        if (h) this._hdLaden(h);
      }
      this._darstellen(false);
    }

    async _hdLaden(h) {
      if (!this._hDet) this._hDet = new Map();
      const fi = this._hinweisFilter(h);
      if (!fi) return;
      this._hDet.set(h.id, { laedt: true });
      try {
        const r = await this._dienst("buchungen", { ...fi, umbuchungen: true, sortierung: "datum_ab", pro_seite: 60 });
        this._hDet.set(h.id, { liste: (r && r.buchungen) || [], anzahl: (r && r.anzahl) || 0 });
      } catch (e) {
        this._hDet.set(h.id, { fehler: `Buchungen nicht geladen: ${e.message || e}` });
      }
      if (this._offen.has(`hd:${h.id}`)) this._darstellen(false);
    }

    _tab_uebersicht() {
      const d = this._d;
      const kz = d.kennzahlen || {};
      const nab = kz.naechste_abbuchung;
      const kpis = [
        this._kpi("mdi:bank", "Kontostand", eur(kz.kontostand_gesamt, 0), ok(kz.liquide) ? `verfügbar ${eur(kz.liquide, 0)}` : ""),
        this._kpi("mdi:cash-plus", "Einnahmen Vormonat", eur(kz.einnahmen_vormonat, 0), `Ø ${eur(kz.schnitt_einnahmen, 0)}`, "plus"),
        this._kpi("mdi:cash-minus", "Ausgaben Vormonat", eur(kz.ausgaben_vormonat, 0), `Ø ${eur(kz.schnitt_ausgaben, 0)}`, "minus"),
        this._kpi("mdi:piggy-bank-outline", "Sparquote 12 M", pct(kz.sparquote_12m), `Vormonat ${pct(kz.sparquote_vormonat)}`, vz(kz.sparquote_12m)),
        this._kpi("mdi:file-sign", "Fixkosten / Monat", eur(kz.fixkosten_monat, 0), `${kz.vertraege_aktiv || 0} Verträge · ${eur(kz.fixkosten_jahr, 0)}/Jahr`),
        this._kpi("mdi:wallet-outline", "Frei verfügbar", eur(kz.frei_verfuegbar, 0), "fixe Einnahmen − Fixkosten − Sparen", vz(kz.frei_verfuegbar)),
        this._kpi("mdi:calendar-arrow-right", "Nächste Abbuchung", nab ? eur(nab.betrag) : "–", nab ? `${datumK(nab.datum)} ${esc(nab.name)}` : "", terminFarbe(nab)),
        this._kpi("mdi:lifebuoy", "Rücklage reicht", ok(kz.liquiditaet_monate) ? `${zahlF(kz.liquiditaet_monate, 1)} Mon.` : "–", "bei Ø-Ausgaben"),
        this._kpi("mdi:cash-fast", "Laufender Monat", eur(kz.ausgaben_monat, 0), `Einnahmen ${eur(kz.einnahmen_monat, 0)}`, "minus"),
        this._kpi("mdi:alert-circle-outline", "Offene Hinweise", String(kz.hinweise_offen ?? 0), kz.hinweise_hoch ? `${kz.hinweise_hoch} wichtig` : "", kz.hinweise_hoch ? "minus" : ""),
      ].join("");
      const hinweise = (d.hinweise || []).filter((h) => h.offen).slice(0, 4);
      const termine = this._terminListe(d.termine).slice(0, 8);
      const p = d.prognose;
      return `
        <div class="kpis">${kpis}</div>
        ${hinweise.length ? `<h3><ha-icon icon="mdi:lightbulb-on-outline"></ha-icon>Wichtig<span class="r"><a href="#" data-tab="pruefungen">alle ${(d.hinweise || []).filter((h) => h.offen).length}</a></span></h3>${hinweise.map((h) => this._hinweisHtml(h)).join("")}` : ""}
        <h3><ha-icon icon="mdi:chart-bar"></ha-icon>Einnahmen und Ausgaben je Monat</h3>
        <div class="leg"><span><i style="background:#43a047"></i>Einnahmen</span><span><i style="background:#e53935"></i>Ausgaben</span><span><i style="background:#fb8c00"></i>Sparen</span><span><i style="background:${BLAU}"></i>Übrig</span></div>
        <div class="chart" data-chart="monate"></div>
        <div class="grid2">
          <div><h3><ha-icon icon="mdi:chart-line"></ha-icon>Kontostände</h3><div class="chart" data-chart="saldo"></div></div>
          <div><h3><ha-icon icon="mdi:calendar-month-outline"></ha-icon>Ausgaben diesen Monat<span class="r">gegen Ø</span></h3><div class="chart" data-chart="verlauf"></div></div>
        </div>
        ${p ? `<h3><ha-icon icon="mdi:crystal-ball"></ha-icon>Prognose Girokonto 90 Tage<span class="r">tiefster Stand ${eur(p.tiefpunkt.saldo, 0)} am ${datumK(p.tiefpunkt.datum)}</span></h3><div class="chart" data-chart="prognose"></div><div class="klein">Regelmäßige Buchungen der Verträge plus übliche sonstige Ausgaben (${eur(p.je_tag_sonstiges)} am Tag).</div>` : ""}
        <h3><ha-icon icon="mdi:calendar-clock"></ha-icon>Nächste Zahlungen</h3>
        ${termine.length ? termine.map((t) => this._terminZeile(t, true)).join("") : `<div class="leer">Keine Termine erkannt</div>`}
        ${this._ablageBox(true)}`;
    }

    // Nächste Zahlungen: Ausgebliebene Zahlungen eines Vertrags werden eine Zeile (die erste fehlende, mit Anzahl)
    _terminListe(termine) {
      const fehlend = new Map();
      const aus = [];
      for (const t of termine || []) {
        if (!t.ausgeblieben) {
          aus.push(t);
          continue;
        }
        const erste = fehlend.get(t.vertrag);
        if (erste) {
          erste.fehlend += 1;
          continue;
        }
        const z = { ...t, fehlend: 1 };
        fehlend.set(t.vertrag, z);
        aus.push(z);
      }
      return aus;
    }

    // Eine Zeile unter „Nächste Zahlungen“ (Übersicht: antippbar, mit Zyklus) bzw. „Zahlungen der nächsten Wochen“
    // (Verträge: mit Konto). Ausgeblieben: rote Marke, wann sie erwartet war, und „Beendet“. Ab 1.28.0: Tag vorbei,
    // Zahlung noch nicht im Export (noch in der Toleranz) → orange „noch nicht gebucht“; PayPal: „bezahlt über …“.
    _terminZeile(t, uebersicht) {
      const fehlt = !!t.ausgeblieben;
      const offen = !fehlt && !!t.nicht_gebucht;
      const wann = fehlt ? `erwartet ${datum(t.datum)}${t.fehlend > 1 ? ` · ${t.fehlend} Zahlungen fehlen` : ""}` : offen ? `fällig ${datum(t.datum)}` : datum(t.datum);
      const dazu = uebersicht ? esc(t.zyklus) : `${esc(t.konto || "")}${t.ueber ? ` · bezahlt über ${esc(t.ueber)}` : ""}`;
      const marke = fehlt ? `<span class="marke rot">ausgeblieben</span>` : offen ? `<span class="marke orange" title="Der Tag ist vorbei, die Zahlung steht aber noch nicht im Export. Als ausgeblieben gilt sie erst, wenn sie deutlich überfällig ist (bei jährlichen Verträgen nach gut einem Monat).">noch nicht gebucht</span>` : "";
      return `<div class="zeile${uebersicht ? " klickbar" : ""}"${uebersicht ? ` data-aktion="filtervertrag|${esc(t.vertrag)}"` : ""}>
        <div><div class="n">${esc(t.name)}${marke}</div><div class="u">${wann}${dazu ? ` · ${dazu}` : ""}</div>
        ${fehlt ? `<div class="knoepfe"><button data-aktion="vertragbeendet|${esc(t.vertrag)}" title="Keine Zahlung mehr erwarten – fällt aus „Nächste Zahlungen“, Prognose und Fixkosten">Beendet</button></div>` : ""}</div>
        <div class="b ${terminFarbe(t)}">${t.richtung === "einnahme" ? "+" : "−"}${t.variabel ? "ca. " : ""}${eur(t.betrag)}</div></div>`;
    }

    _tab_buchungen() {
      const d = this._d;
      const f = this._f;
      const konten = (d.konten || []).map((k) => `<option value="${esc(k.name)}" ${f.konto === k.name ? "selected" : ""}>${esc(k.name)}</option>`).join("");
      const haupt = [...new Set((d.kategorien_namen || []).map((k) => k.split("/")[0]))];
      const kats = haupt.map((h) => `<option value="${esc(h)}" ${f.kategorie === h ? "selected" : ""}>${esc(h)}</option>`).join("") + (f.kategorie && f.kategorie.includes("/") ? `<option value="${esc(f.kategorie)}" selected>${esc(f.kategorie)}</option>` : "");
      const zeitraeume = [["30", "30 Tage"], ["90", "90 Tage"], ["12m", "12 Monate"], ["jahr", "Dieses Jahr"], ["vorjahr", "Vorjahr"], ["alle", "Alles"]];
      if (f.zeitraum && f.zeitraum.startsWith("j") && f.zeitraum !== "jahr") zeitraeume.push([f.zeitraum, `Jahr ${f.zeitraum.slice(1)}`]);
      zeitraeume.push(["eigen", this._eigenName()]); // ab 1.30 immer wählbar, mit Von/Bis, Betrag und Empfänger darunter
      const vertrag = f.vertrag && (d.vertraege || []).find((v) => v.id === f.vertrag);
      // aus „Buchungen“ unter einem Hinweis: woher die Auswahl kommt und was sie zusätzlich eingrenzt
      const ausHinweis = f.hinweis
        ? `<button class="an" data-aktion="filterleeren" title="Filter zurücksetzen">Hinweis: ${esc(f.hinweis)}${Array.isArray(f.ids) ? ` · ${f.ids.length === 1 ? "diese Buchung" : `diese ${f.ids.length} Buchungen`}` : ""}${Array.isArray(f.vertraege) ? ` · ${f.vertraege.length === 1 ? "1 Vertrag" : `${f.vertraege.length} Verträge`}` : ""}${f.gebuehren ? " · nur Gebühren und Zinsen" : ""}${f.auswertung ? " · ohne Umbuchungen" : ""} ✕</button>`
        : "";
      return `
        <div class="filter">
          <input class="suche" data-filter="suche" type="search" placeholder="Suchen: Händler, Zweck, Betrag … (mit -wort ausschließen)" value="${esc(f.suche)}">
          <select data-filter="konto"><option value="">Alle Konten</option>${konten}</select>
          <select data-filter="kategorie"><option value="">Alle Kategorien</option>${kats}</select>
          <select data-filter="richtung"><option value="">Ein- und Ausgänge</option><option value="aus" ${f.richtung === "aus" ? "selected" : ""}>nur Abbuchungen</option><option value="ein" ${f.richtung === "ein" ? "selected" : ""}>nur Gutschriften</option></select>
          ${this._bestellFilter()}
          ${d.pruefungen?.zweck || f.zweck ? `<select data-filter="zweck"><option value="">Mit und ohne Zweck</option><option value="unklar" ${f.zweck === "unklar" ? "selected" : ""}>nur Zweck unklar</option></select>` : ""}
          ${d.einkaeufe?.zugeordnet || f.einkauf ? `<select data-filter="einkauf"><option value="">Mit und ohne Kassenzettel</option><option value="mit" ${f.einkauf === "mit" ? "selected" : ""}>nur mit Kassenzettel</option></select>` : ""}
          ${d.anpassungen?.belege || f.beleg ? `<select data-filter="beleg"><option value="">Mit und ohne Rechnung</option><option value="mit" ${f.beleg === "mit" ? "selected" : ""}>nur mit Rechnung</option><option value="ohne" ${f.beleg === "ohne" ? "selected" : ""}>nur ohne Rechnung</option></select>` : ""}
          <select data-filter="zeitraum">${zeitraeume.map(([k, n]) => `<option value="${k}" ${f.zeitraum === k ? "selected" : ""}>${n}</option>`).join("")}</select>
          <select data-filter="sortierung"><option value="datum_ab">Neueste zuerst</option><option value="datum_auf" ${f.sortierung === "datum_auf" ? "selected" : ""}>Älteste zuerst</option><option value="betrag_ab" ${f.sortierung === "betrag_ab" ? "selected" : ""}>Größte Beträge</option><option value="betrag_auf" ${f.sortierung === "betrag_auf" ? "selected" : ""}>Kleinste Beträge</option></select>
        </div>
        ${f.zeitraum === "eigen" ? this._eigenHtml() : ""}
        ${vertrag || f.steuer || ausHinweis ? `<div class="chips">${ausHinweis}${vertrag ? `<button class="an" data-aktion="filterleeren">Vertrag: ${esc(vertrag.name)} ✕</button>` : ""}${f.steuer ? `<button class="an" data-aktion="filterleeren">${esc(STEUER_NAMEN[f.steuer] || f.steuer)} ✕</button>` : ""}</div>` : ""}
        <div class="knoepfe"><button data-aktion="filterleeren">Filter zurücksetzen</button><button data-aktion="csv|buchungen">Als CSV herunterladen</button></div>
        <div class="ergebnis">${this._trefferHtml()}</div>`;
    }

    /* Eigener Zeitraum (ab 1.30): Von und Bis, dazu wahlweise Betrag mit erlaubter Abweichung und Empfänger. Leere
       Felder grenzen nichts ein. Vorschläge für den Empfänger: die häufigsten Namen aus den Buchungen. */
    _eigenHtml() {
      const f = this._f;
      const namen = (this._d?.empfaenger_namen || []).map((n) => `<option value="${esc(n)}"></option>`).join("");
      const falsch = (v) => (Number.isNaN(betragLesen(v)) ? " falsch" : "");
      return `<div class="eigen box">
          <div class="eigenfelder">
            <div><label for="eigen-von">Von</label><input id="eigen-von" type="date" data-filter="von" value="${esc(f.von)}"></div>
            <div><label for="eigen-bis">Bis</label><input id="eigen-bis" type="date" data-filter="bis" value="${esc(f.bis)}"></div>
            <div><label for="eigen-betrag">Betrag in €</label><input id="eigen-betrag" class="filterfeld${falsch(f.betrag)}" data-filter="betrag" type="text" inputmode="decimal" autocomplete="off" placeholder="beliebig, z. B. 49,90" value="${esc(f.betrag)}"></div>
            <div><label for="eigen-abweichung">± Abweichung in €</label><input id="eigen-abweichung" class="filterfeld${falsch(f.abweichung)}" data-filter="abweichung" type="text" inputmode="decimal" autocomplete="off" placeholder="0 = genau" value="${esc(f.abweichung)}"></div>
            <div class="breit"><label for="eigen-empfaenger">Empfänger</label><input id="eigen-empfaenger" class="filterfeld" data-filter="empfaenger" type="text" list="empfaengerliste" autocomplete="off" placeholder="beliebig, Name oder Händler" value="${esc(f.empfaenger)}"></div>
          </div>
          <datalist id="empfaengerliste">${namen}</datalist>
          <div class="klein eigeninfo">${this._eigenInfo()}</div>
        </div>`;
    }

    // Auswahl „mit/ohne Bestellung bzw. Beleg“: Amazon & Co. (peBs Bestellliste) und Google (Belege aus dem Postfach)
    _bestellFilter() {
      const d = this._d;
      const f = this._f;
      const amazon = !!d.bestellungen?.buchungen;
      const google = !!d.google?.buchungen;
      if (!amazon && !google && !f.bestellung) return "";
      const wort = amazon && google ? "Bestellung/Beleg" : google ? "Google-Beleg" : "Bestellung";
      const opt = [["", `Mit und ohne ${wort}`]];
      if (amazon || !google) opt.push(["mit", `nur mit ${wort}`], ["ohne", `${[...(d.bestellungen?.haendler || ["Amazon"]), ...(google ? ["Google"] : [])].join(", ")} ohne ${wort}`]);
      if (google) opt.push(["google", "Google mit Beleg"], ["google_ohne", "Google ohne Beleg"]);
      if (f.bestellung && !opt.some(([k]) => k === f.bestellung)) opt.push([f.bestellung, f.bestellung === "google_ohne" ? "Google ohne Beleg" : f.bestellung === "google" ? "Google mit Beleg" : f.bestellung]);
      return `<select data-filter="bestellung">${opt.map(([k, n]) => `<option value="${k}" ${f.bestellung === k ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
    }

    _trefferHtml() {
      const r = this._treffer;
      if (!r) return `<div class="lade">Suche …</div>`;
      if (r.fehler) return `<div class="fehler">${esc(r.fehler)}</div>`;
      const kat = (r.kategorien || []).slice(0, 8).map(([k, v]) => ({ label: k, wert: v, farbe: farbeFuer(k), klick: `filterkat|${k}` }));
      const zeilen = r.buchungen.map((b) => this._buchungZeile(b)).join("");
      // aus einem Hinweis: auf den Cent, zum Vergleich mit dessen Betrag; sonst wie überall (unter 1.000 € mit Cent)
      const nk = this._f.hinweis ? 2 : undefined;
      // Umbuchungen zwischen eigenen Konten stehen in der Liste, zählen in den Summen aber nicht (ab 1.19.1) – sonst
      // stünde z. B. eine Zahlung über PayPal doppelt da (PayPal-Konto und Aufladung von Bank oder Karte)
      const ohneUmb = (x) => (x?.anzahl ? `ohne ${x.anzahl === 1 ? "1 Umbuchung" : `${zahlF(x.anzahl)} Umbuchungen`} (${eur(x.summe, nk)})` : "");
      return `
        <div class="kpis">
          ${this._kpi("mdi:counter", "Treffer", zahlF(r.anzahl), r.von ? `${datum(r.von)} – ${datum(r.bis)}` : "")}
          ${this._kpi("mdi:arrow-down-bold", "Abbuchungen", eur(r.summe_aus, nk), ohneUmb(r.umbuchungen?.aus), "minus")}
          ${ok(r.summe_gebuehren) ? this._kpi("mdi:bank-minus", "Entgelte und Zinsen", eur(r.summe_gebuehren, 2), "bei Abhebungen nur das Entgelt", "minus") : this._kpi("mdi:arrow-up-bold", "Gutschriften", eur(r.summe_ein, nk), ohneUmb(r.umbuchungen?.ein), "plus")}
          ${this._kpi("mdi:scale-balance", "Saldo", eurVz(r.saldo, nk), "", vz(r.saldo))}
        </div>
        ${kat.length > 1 ? `<div class="box">${hbalken(kat)}</div>` : ""}
        ${this._umbLeiste(r)}
        ${zeilen || `<div class="leer">${r.umbuchungen_ausgeblendet ? "Nur Umbuchungen gefunden – „Aufklappen“ zeigt sie" : "Keine Buchungen gefunden"}</div>`}
        ${r.anzahl ? this._seitenHtml(r) : ""}`;
    }

    _seitenHtml(r) {
      const n = this._proSeite();
      const standard = this._proSeiteStandard();
      const auswahl = [...new Set([...PRO_SEITE_AUSWAHL, n, standard])].sort((a, b) => a - b);
      const blaettern = r.seiten > 1
        ? `<div class="seiten">
            <button class="k" data-aktion="seite|1" ${r.seite <= 1 ? "disabled" : ""} title="Erste Seite">«</button>
            <button class="k" data-aktion="seite|${r.seite - 1}" ${r.seite <= 1 ? "disabled" : ""} title="Vorige Seite">‹</button>
            <span>Seite ${r.seite} von ${r.seiten}</span>
            <button class="k" data-aktion="seite|${r.seite + 1}" ${r.seite >= r.seiten ? "disabled" : ""} title="Nächste Seite">›</button>
            <button class="k" data-aktion="seite|${r.seiten}" ${r.seite >= r.seiten ? "disabled" : ""} title="Letzte Seite">»</button>
          </div>`
        : "";
      const speichern = n !== standard
        ? `<button class="k" data-aktion="proseitespeichern" title="Gilt dann beim Öffnen auf allen Geräten"><ha-icon icon="mdi:content-save-outline"></ha-icon> Als Standard speichern</button>`
        : Date.now() - (this._proSeiteGespeichert || 0) < 6000
          ? `<span class="klein gespeichert">✓ Als Standard gespeichert – gilt auf allen Geräten</span>`
          : `<span class="klein">Standard</span>`;
      return `${blaettern}
        <div class="seiten">
          <label class="proseite">Einträge pro Seite
            <select data-proseite="1">${auswahl.map((z) => `<option value="${z}" ${z === n ? "selected" : ""}>${z}</option>`).join("")}</select>
          </label>
          ${speichern}
        </div>`;
    }

    // Name aus dem Export (ohne eigenen Namen)
    _originalName(b) {
      return b.gegenpartei || (b.zweck || "").slice(0, 50) || "Buchung";
    }

    // Empfänger fett in eigener Zeile (ab 1.42), bei Geldeingang der Absender. Bucht PayPal bei Bank oder Karte ab, geht
    // das Geld an das PayPal-Konto – der Händler steht dahinter.
    _empfaengerZeile(b) {
      const wer = b.empfaenger ? `${b.empfaenger}${b.paypal_fuer ? ` · für ${b.paypal_fuer}` : ""}` : String(b.gegenpartei || "").trim();
      return `<div class="u emp">${b.betrag > 0 ? "Absender" : "Empfänger"}: <b>${esc(wer || "nicht angegeben")}</b></div>`;
    }

    // Verwendungszweck farbig in eigener Zeile (ab 1.42), technische Nummern grau dahinter; fehlt er, steht das in Rot da.
    // Zugeklappt höchstens drei Zeilen, aufgeklappt ganz und mit Kopier-Symbol.
    // Ab 1.43 steht zuerst, wofür die Buchung wirklich war (zweck_fund, zweck.py) mit Quelle, der Text der Bank darunter;
    // findet sich nichts, steht „Zweck unklar“ mit Grund in Rot da.
    _zweckZeile(b, auf) {
      const { text, technik } = zweckTeile(b);
      const fund = b.zweck_fund;
      if (fund && (fund.text || fund.art === "unklar")) {
        const bank = [text, technik].filter(Boolean).join(" ");
        const oben = fund.art === "unklar"
          ? `<div class="u zt fehlt${auf ? " ganz" : ""}">Zweck unklar${fund.grund ? ` <span class="technik">${esc(fund.grund)}</span>` : ""}</div>`
          : `<div class="u zt${auf ? " ganz" : ""}" title="${esc(`${fund.text} (${fund.quelle})`)}">${esc(fund.text)} <span class="technik">${esc(fund.quelle)}</span></div>`;
        const kop = auf && b.zweck ? ` <button class="kopie" data-aktion="kopieren|zweck|${esc(b.id)}" title="Text der Bank kopieren"><ha-icon icon="mdi:content-copy"></ha-icon></button>` : "";
        return `${oben}${bank ? `<div class="u bankt${auf ? " ganz" : ""}" title="${esc(bank)}">Bank: ${esc(bank)}${kop}</div>` : ""}`;
      }
      const grau = technik ? ` <span class="technik">${esc(technik)}</span>` : "";
      const kopie = auf && b.zweck ? ` <button class="kopie" data-aktion="kopieren|zweck|${esc(b.id)}" title="Verwendungszweck kopieren"><ha-icon icon="mdi:content-copy"></ha-icon></button>` : "";
      return `<div class="u zt${text ? "" : " fehlt"}${auf ? " ganz" : ""}" title="${esc(b.zweck || "")}">${text ? esc(text) : "Kein Verwendungszweck angegeben"}${grau}${kopie}</div>`;
    }

    // SEPA-Angaben der Bank (ab 1.31) – gehören zum Buchungstext, Finanzguru führt sie in eigenen Spalten
    _sepaTeile(b) {
      return [["Mandatsreferenz", b?.mandatsreferenz], ["Gläubiger-ID", b?.glaeubiger_id], ["End-to-End-Referenz", b?.eref]].filter(([, w]) => w);
    }

    _buchungZeile(b, mitStand, mitKonto) {
      const id = `b:${b.id}`;
      const auf = this._offen.has(id);
      this._gezeigt.set(b.id, b); // für „Kopieren“
      const marken = [
        mitKonto ? `<span class="marke konto" title="Konto">${esc(b.konto)}</span>` : "", // Auszug „Alle Konten“ (ab 1.37)
        b.vertrag_name ? `<span class="marke">Vertrag</span>` : "",
        b.umbuchung ? `<span class="marke grau">Umbuchung</span>` : "",
        b.steuer ? `<span class="marke orange">Steuer</span>` : "",
        b.kategorie_quelle === "eigen" || b.kategorie_quelle === "regel" ? `<span class="marke gruen">eigene Kategorie</span>` : "",
        b.kategorie_quelle === "bestellung" ? `<span class="marke" title="Kategorie aus der Warengruppe der Bestellung (peBs Bestellliste)">laut Bestellung</span>` : "",
        b.kategorie_hinweis ? `<span class="marke grau" title="${esc(b.kategorie_hinweis)}">allgemein</span>` : "",
        this._belegeOhneBon(b).length ? `<span class="marke gruen" title="${esc(this._belegeOhneBon(b).map(belegText).join("\n"))}">${esc(belegArt(this._belegeOhneBon(b)[0]))}${this._belegeOhneBon(b).length > 1 ? ` +${this._belegeOhneBon(b).length - 1}` : ""}</span>` : "",
        b.einkauf ? `<span class="marke gruen" title="Kassenzettel aus peBs Einkäufe${b.einkauf.teile?.length ? " – für die Auswertung nach den Kategorien der Artikel aufgeteilt" : ""}">Kassenzettel</span>` : "",
        b.bon_teil ? `<span class="marke" title="Teil einer nach dem Kassenzettel aufgeteilten Buchung (peBs Einkäufe)">laut Kassenzettel</span>` : "",
      ].join("");
      const original = this._originalName(b);
      const name = b.name_eigen || original;
      const fuerAlle = b.name_quelle === "alle";
      const katText = `${b.kategorie}${b.unterkategorie && b.unterkategorie !== b.kategorie ? `/${b.unterkategorie}` : ""}`;
      // Umbuchung (ab 1.23): Zeile grau und blass, Betrag in Klammern ohne Farbe – zählt in keiner Summe
      const umb = !!b.umbuchung;
      const imZweck = b.zweck_fund?.art === "beleg"; // Artikel aus dem Beleg stehen schon in der Zweck-Zeile (ab 1.43)
      return `<div class="zeile klickbar${umb ? " umb" : ""}" data-aktion="umschalten|${esc(id)}">
        <div><div class="n">${esc(name)}${b.name_eigen ? `<ha-icon class="eigen" icon="mdi:pencil-outline" title="${esc(`Eigener Name – im Export: ${original}`)}"></ha-icon>` : ""}${marken}</div><div class="u">${datum(b.datum)} · ${esc(b.kategorie)}${b.unterkategorie && b.unterkategorie !== b.kategorie ? ` / ${esc(b.unterkategorie)}` : ""}${mitKonto ? "" : ` · ${esc(b.konto)}`}</div>${this._empfaengerZeile(b)}${this._zweckZeile(b, auf)}${!imZweck && b.bestellung && (b.bestellung.artikel || []).length ? `<div class="u best"><ha-icon icon="mdi:cart-outline"></ha-icon>${esc(b.bestellung.artikel[0])}${b.bestellung.artikel.length + (b.bestellung.mehr || 0) > 1 ? ` <span class="klein">+${b.bestellung.artikel.length + (b.bestellung.mehr || 0) - 1}</span>` : ""}</div>` : ""}${b.google && imZweck && !googleKurz(b.google) ? "" : b.google ? `<div class="u best"><ha-icon icon="${googleSymbol(b.google)}"></ha-icon>${esc(b.google.produkt || "Google")}${googleKurz(b.google) ? ` <span class="klein">· ${esc(googleKurz(b.google))}</span>` : ""}</div>` : b.google_ohne_beleg && !b.umbuchung ? `<div class="u best grau"><ha-icon icon="mdi:google"></ha-icon>kein Beleg im Postfach</div>` : ""}${imZweck && b.paypal_beleg?.art !== "rate" ? "" : this._ppBelegZeile(b)}${this._paarZeile(b)}${!imZweck && b.einkauf && (b.einkauf.artikel || []).length ? `<div class="u best"><ha-icon icon="mdi:receipt-text-outline"></ha-icon>${esc(b.einkauf.artikel[0])}${(b.einkauf.anzahl || 0) > 1 ? ` <span class="klein">+${b.einkauf.anzahl - 1}</span>` : ""}</div>` : ""}${b.bon_teil ? `<div class="u best grau"><ha-icon icon="mdi:call-split"></ha-icon>Teil ${esc(b.bon_teil.nr)} von ${esc(b.bon_teil.anzahl)} · Kassenzettel ${esc(b.bon_teil.haendler || "")}</div>` : ""}</div>
        <div><div class="b ${umb ? "umbb" : betragFarbe(b.betrag)}" ${umb ? `title="Umbuchung zwischen deinen Konten – zählt nicht mit"` : ""}>${umb ? `(${eurVz(b.betrag)})` : eurVz(b.betrag)}</div><div class="bu">${mitStand && ok(b.stand) ? `Stand ${eur(b.stand)}` : esc(b.umsatzart || "")}</div></div>
        ${auf ? `<div class="det" data-aktion="nichts">
          ${b.name_eigen ? `<div class="klein">Im Export: ${esc(original)}${fuerAlle ? " · eigener Name gilt für alle Buchungen davon" : ""}</div>` : ""}
          ${this._sepaTeile(b).length ? `<div class="klein sepa">${this._sepaTeile(b).map(([n, w]) => `${n}: ${esc(w)}`).join(" · ")}</div>` : ""}
          ${b.vertrag_name ? `<div class="klein">Vertrag: <a href="#" data-aktion="filtervertrag|${esc(b.vertrag)}">${esc(b.vertrag_name)}</a></div>` : ""}
          ${this._belegeHtml(b)}
          ${this._einkaufHtml(b)}
          ${this._bestellungHtml(b)}
          ${this._googleHtml(b)}
          ${this._hbHtml(b)}
          ${this._ppBelegHtml(b)}
          ${this._paarHtml(b)}
          ${b.kategorie_hinweis ? `<div class="klein hinweis-kat"><ha-icon icon="mdi:information-outline"></ha-icon> ${esc(b.kategorie_hinweis)}</div>` : ""}
          ${ok(b.kontostand) ? `<div class="klein">Kontostand danach: ${eur(b.kontostand)}</div>` : ""}
          <div class="feld"><div><label>Name (Überschrift)</label><input name="name" value="${esc(b.name_eigen || "")}" placeholder="${esc(original)}"></div>
          <div><label>Kategorie (Haupt/Unter)</label><input name="kategorie" list="katliste" value="${esc(katText)}" data-alt="${esc(katText)}"></div>
          <div><label>Notiz</label><input name="notiz" value="${esc(b.notiz || "")}"></div></div>
          ${b.gegenpartei ? `<label class="klein haken"><input type="checkbox" name="namealle" data-alt="${fuerAlle ? "1" : ""}" ${fuerAlle ? "checked" : ""}> Name für alle Buchungen von „${esc(b.gegenpartei)}“ – auch künftige</label>` : ""}
          <label class="klein"><input type="checkbox" name="regel"> als Regel für alle Buchungen mit dem Text</label> <input name="regeltext" value="${esc((b.gegenpartei || "").toLowerCase().split(" ").slice(0, 2).join(" "))}" style="font:inherit;font-size:.8rem;padding:3px 6px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color);color:var(--primary-text-color)">
          <datalist id="katliste">${(this._d.kategorien_namen || []).map((k) => `<option value="${esc(k)}">`).join("")}</datalist>
          <div class="knoepfe"><button class="k haupt" data-aktion="buchungspeichern|${esc(b.id)}">Speichern</button><button data-aktion="filtersuche|${esc(original.split(" ").slice(0, 2).join(" "))}">Ähnliche Buchungen</button></div>
          ${this._buchungWg(b, name)}
        </div>` : ""}
      </div>`;
    }

    // Weitergeben (Kopieren, Teilen, Als Aufgabe, Claude fragen) – Kopieren nimmt die ganze Buchung wie bisher
    _buchungWg(b, name) {
      const text = [this._buchungText(b), ok(b.kontostand) ? `Kontostand danach: ${eur(b.kontostand)}` : "", b.umsatzart ? `Umsatzart: ${b.umsatzart}` : ""].filter(Boolean).join("\n");
      return PebsWeitergeben.knoepfe(this, { id: `buchung:${b.id}`, titel: `Buchung: ${name} ${eurVz(b.betrag)} (${datum(b.datum)})`, text, kopieren: this._buchungText(b), quelle: HERKUNFT, tags: ["Finanzen"] });
    }

    // Ganze Buchung als Text für die Zwischenablage
    _buchungText(b) {
      const original = this._originalName(b);
      const kat = `${b.kategorie}${b.unterkategorie && b.unterkategorie !== b.kategorie ? ` / ${b.unterkategorie}` : ""}`;
      const betrag = ok(b.betrag) ? `${b.betrag < 0 ? "-" : "+"}${zahlF(Math.abs(b.betrag), 2)} €` : "";
      return [
        [datum(b.datum), b.name_eigen || original, betrag].filter(Boolean).join(" · "),
        b.zweck_fund?.text ? `Zweck: ${b.zweck_fund.text} (${b.zweck_fund.quelle})` : "",
        b.zweck || "",
        this._sepaTeile(b).map(([n, w]) => `${n}: ${w}`).join(" · "),
        b.name_eigen && b.name_eigen !== original ? `Im Export: ${original}` : "",
        [b.konto, kat, b.vertrag_name ? `Vertrag: ${b.vertrag_name}` : ""].filter(Boolean).join(" · "),
        b.notiz ? `Notiz: ${b.notiz}` : "",
        ...(b.belege || []).map((x) => `Zugeordnet: ${belegText(x)}`),
        b.einkauf ? `Kassenzettel ${b.einkauf.haendler || ""} vom ${datum(b.einkauf.datum)}: ${(b.einkauf.artikel || []).join("; ")}${b.einkauf.mehr ? ` (+${b.einkauf.mehr})` : ""}` : "",
        ...(b.einkauf?.teile || []).map((t) => `Teil: ${t.kategorie.replace("/", " / ")} ${eurVz(t.betrag)}`),
        b.bestellung ? `Bestellung ${b.bestellung.shop || ""}${b.bestellung.nr ? ` ${b.bestellung.nr}` : ""} vom ${datum(b.bestellung.datum)}: ${(b.bestellung.artikel || []).join("; ")}${b.bestellung.mehr ? ` (+${b.bestellung.mehr})` : ""}` : "",
        b.google ? `Google: ${b.google.produkt || ""}${GOOGLE_ART[b.google.art] ? ` (${GOOGLE_ART[b.google.art]})` : ""}${b.google.nr ? ` · Bestellnr. ${b.google.nr}` : ""}${b.google.code ? ` · PayPal-Transaktionscode ${b.google.code}` : ""}` : "",
        b.haendler_beleg ? `Beleg ${this._hbText(b.haendler_beleg)}` : "",
        b.paypal_beleg && !b.google ? `PayPal-Beleg: ${this._ppBelegText(b.paypal_beleg)}${b.paypal_beleg.nr ? ` · Nr. ${b.paypal_beleg.nr}` : ""}${b.paypal_beleg.code ? ` · Transaktionscode ${b.paypal_beleg.code}` : ""}` : "",
      ].filter(Boolean).join("\n");
    }

    // Zugeordnete Bestellung aus peBs Bestellliste (Amazon & Co.): Artikel, Warengruppe und woher die Kategorie kommt
    _bestellungHtml(b) {
      const x = b.bestellung;
      if (!x) return "";
      const art = { nummer: "über die Bestellnummer im Verwendungszweck", betrag: "über Betrag und Datum", paar: "über dieselbe Zahlung (Umbuchung, z. B. PayPal)" }[x.art] || "";
      const artikel = (x.artikel || []).map((a) => `<li>${esc(a)}</li>`).join("") + (x.mehr ? `<li class="klein">und ${x.mehr} weitere</li>` : "");
      const kat = x.kategorie ? x.kategorie.replace("/", " / ") : "";
      const herkunft = x.kategorie
        ? `Kategorie aus der Warengruppe „${esc(x.warengruppe || "–")}“: ${esc(kat)}${x.kategorien > 1 && ok(x.anteil) ? ` (${pct(x.anteil)} des Betrags; die Bestellung hat Artikel aus ${x.kategorien} Kategorien)` : ""}${b.kategorie_quelle === "eigen" ? " – deine eigene Kategorie dieser Buchung geht vor" : ""}.`
        : `Die Warengruppe „${esc(x.warengruppe || "–")}“ gibt keine Kategorie vor – es bleibt die bisherige.`;
      return `<div class="bestellung"><div class="klein"><ha-icon icon="mdi:cart-outline"></ha-icon> <b>Bestellung</b> ${esc(x.shop || "")}${x.nr ? ` · Nr. ${esc(x.nr)}` : ""} vom ${datum(x.datum)}${art ? ` – zugeordnet ${art}` : ""}</div><ul>${artikel}</ul><div class="klein">${herkunft} <a href="#" data-aktion="zubestell">Warengruppen einordnen</a></div></div>`;
    }

    // PayPal-Beleg aus dem Postfach (ab 1.40, paypal_belege.py): wofür die Zahlung war – kurz in einer Zeile
    _ppBelegText(x) {
      const wer = x.haendler || (x.art === "person" ? "per Link gesendet" : "PayPal");
      const was = x.artikel || (x.mitteilung ? `„${x.mitteilung}“` : "") || (x.kauf?.artikel || [])[0] || "";
      const mehr = !x.artikel && !x.mitteilung && (x.kauf?.artikel || []).length > 1 ? ` +${x.kauf.artikel.length - 1}` : "";
      const vor = { rate: "Rate: ", spaeter: "Bezahlung nach 30 Tagen: ", person: x.haendler ? "Geld an " : "Geld ", eingang: "Geld von ", erstattung: "Erstattung: " }[x.art] || "";
      return `${vor}${wer}${was ? ` – ${was}${mehr}` : ""}${x.art === "rate" && ok(x.offen) ? ` · offen vorher ${eur(x.offen, 2)}` : ""}`;
    }

    // Beleg des Händlers aus dem Postfach (ab 1.41, haendler_belege.py): was GitHub abgerechnet hat
    _hbText(h) {
      return `${h.haendler}: ${h.artikel}${h.zuordnung === "serie" ? " (vermutlich)" : ""}`;
    }

    // Bestellbestätigung von Amazon (ab 1.43) – Bestellungen, die peBs Bestellliste nicht kennt
    _hbAmazonHtml(h) {
      const wie = { nummer: "über die Bestellnummer im Verwendungszweck", betrag: "über den Endbetrag", paar: "über die Zahlung im PayPal-Konto" }[h.zuordnung] || "";
      return `<div class="bestellung"><div class="klein"><ha-icon icon="mdi:email-check-outline"></ha-icon> <b>Bestellung bei Amazon</b> · Nr. ${esc(h.nr || "")}</div><div class="klein">${esc(h.artikel)}</div><ul class="klein"><li>Bestellbestätigung vom ${datum(h.datum)}${ok(h.summe) ? `, zusammen ${eur(h.summe, 2)}` : ""} – zugeordnet ${wie}</li>${h.teil ? "<li>Diese Buchung ist ein Teil der Bestellung – welche Artikel genau, sagt Amazon nicht.</li>" : ""}</ul></div>`;
    }

    _hbHtml(b) {
      const h = b.haendler_beleg;
      if (!h) return "";
      const woher = h.zuordnung === "serie"
        ? "Für diesen Monat liegt keine Mail von GitHub im Postfach. Der Posten stammt aus den Belegen davor und danach – beide sind gleich."
        : `Mail von ${esc(h.haendler)} vom ${datum(h.datum)}, abgerechnet ${zahlF(h.dollar, 2)} $ – ${h.zuordnung === "paar" ? "gehört zur Zahlung im PayPal-Konto, diese Buchung ist deren Abbuchung" : "zugeordnet über das Datum"}`;
      if (h.haendler === "Amazon") return this._hbAmazonHtml(h);
      return `<div class="bestellung"><div class="klein"><ha-icon icon="mdi:email-check-outline"></ha-icon> <b>${esc(h.artikel)}</b></div><ul class="klein"><li>${woher}</li>${h.nr ? `<li>Transaktion ${esc(h.nr)}</li>` : ""}</ul><div class="klein">Selbst nachsehen oder kündigen: <a href="https://github.com/settings/billing" target="_blank" rel="noreferrer">GitHub-Abrechnung</a></div></div>`;
    }

    _ppBelegZeile(b) {
      if (b.haendler_beleg) return `<div class="u best"><ha-icon icon="mdi:email-check-outline"></ha-icon>${esc(this._hbText(b.haendler_beleg))}</div>`;
      const x = b.paypal_beleg;
      if (b.google || (x && b.bestellung && x.art !== "rate" && x.art !== "spaeter")) return ""; // steht schon da, genauer
      if (x) return `<div class="u best"><ha-icon icon="mdi:email-check-outline"></ha-icon>${esc(this._ppBelegText(x))}</div>`;
      return b.paypal_ohne_beleg ? `<div class="u best grau"><ha-icon icon="mdi:email-off-outline"></ha-icon>kein PayPal-Beleg im Postfach</div>` : "";
    }

    _ppBelegHtml(b) {
      const x = b.paypal_beleg;
      const aktiv = `<a href="https://www.paypal.com/myaccount/activities/" target="_blank" rel="noreferrer">PayPal-Aktivitäten</a>`;
      if (!x) {
        if (!b.paypal_ohne_beleg) return "";
        const wo = b.paypal_fremd
          ? `Die Zahlung lief über ${b.paypal_fremd.name ? `das PayPal-Konto „${esc(b.paypal_fremd.name)}“` : "ein anderes PayPal-Konto"}, dessen Mails nicht in dein Postfach kommen. Nachsehen geht nur dort in den Aktivitäten. Automatisch geht es, wenn die Mails von PayPal von dort an dein Postfach weitergeleitet werden (Tab „Import &amp; Hilfe“).`
          : `Vielleicht ist die Mail gelöscht oder noch nicht geholt. Selbst nachsehen: ${aktiv}`;
        return `<div class="bestellung"><div class="klein"><ha-icon icon="mdi:email-off-outline"></ha-icon> <b>Kein PayPal-Beleg im Postfach</b></div><div class="klein">PayPal nennt bei der Bank keinen Händler, und im Postfach liegt keine passende Mail. ${wo}</div></div>`;
      }
      const art = { karte: "bezahlt mit der PayPal Card", bestellt: "autorisiert", person: "Geld an eine Person", eingang: "Geld erhalten", erstattung: "Erstattung", rate: "Ratenzahlung", spaeter: "Bezahlung nach 30 Tagen" }[x.art] || "Zahlung";
      const kopie = (w, art2, t) => `${esc(w)}<button class="kopie" data-aktion="kopieren|${art2}|${esc(b.id)}" title="${t} kopieren"><ha-icon icon="mdi:content-copy"></ha-icon></button>`;
      const k = x.kauf;
      const zeilen = [
        x.artikel ? `Gekauft: ${esc(x.artikel)}` : "",
        x.mitteilung ? `Mitteilung: ${esc(x.mitteilung)}` : "",
        x.art === "rate" && ok(x.offen) ? `Vor dieser Rate waren noch ${eur(x.offen, 2)} offen${x.raten ? ` (${x.raten === 1 ? "letzte Rate" : `${zahlF(x.raten)} Raten mit dieser`})` : ""}` : "",
        k ? `Der Kauf dazu: ${datum(k.datum)}, ${eur(k.betrag, 2)}${k.nr ? `, Bestellnr. ${esc(k.nr)}` : ""}${(k.artikel || []).length ? ` – ${esc(k.artikel.join("; "))}` : ""}${k.id ? ` <a href="#" data-aktion="paarzeigen|${esc(b.id)}|${esc(k.id)}">Beide zeigen</a>` : ""}` : "",
        `PayPal-Mail ${x.art === "rate" || x.art === "spaeter" ? "zur Abbuchung am" : "vom"} ${datum(x.datum)} – ${x.zuordnung === "paar" ? "gehört zur Zahlung im PayPal-Konto, diese Buchung ist deren Abbuchung" : "zugeordnet über Betrag und Datum"}`,
        [x.nr ? `Bestellnr. ${kopie(x.nr, "pnr", "Bestellnummer")}` : "", x.code ? `Transaktionscode ${kopie(x.code, "pcode", "Transaktionscode")}` : ""].filter(Boolean).join(" · "),
      ].filter(Boolean).map((z) => `<li>${z}</li>`).join("");
      return `<div class="bestellung"><div class="klein"><ha-icon icon="mdi:email-check-outline"></ha-icon> <b>${esc(x.haendler || "PayPal")}</b> – ${art}</div><ul class="klein">${zeilen}</ul><div class="klein">Selbst nachsehen: ${aktiv}</div></div>`;
    }

    // PayPal (ab 1.20): Zahlung im PayPal-Konto und Abbuchung bei Karte oder Bank sind dieselbe Zahlung (paare.py) –
    // unter dem Namen kurz, mit wem die Buchung zusammengehört
    _paarZeile(b) {
      const p = b.paar;
      // ab 1.27: PayPal hat bei Bank oder Karte abgebucht – das Geld ging an das PayPal-Konto, nicht an den Händler;
      // ab 1.29: fehlt die Zahlung im PayPal-Konto, zählt die Abbuchung (paypal_ausgabe, paare.ausgaben_ohne_zahlung)
      if (!p) {
        if (!b.empfaenger) return "";
        const bl = b.paypal_bleibt;
        const zusatz = b.paypal_fremd ? (b.paypal_fuer ? "" : "ohne Händler") : b.paypal_ausgabe ? "Zahlung im PayPal-Konto fehlt" : bl?.grund === "paypal" ? "PayPal selbst (Raten o. Ä.)" : bl?.grund === "zahlung" ? `zur Zahlung im PayPal-Konto vom ${datumK(bl.datum)}` : "";
        return zusatz ? `<div class="u best grau paar"><ha-icon icon="mdi:swap-horizontal"></ha-icon>${esc(zusatz)}</div>` : ""; // der Empfänger steht darüber (_empfaengerZeile)
      }
      const text = p.rolle === "abbuchung"
        ? `Abbuchung für PayPal: ${p.name || "Zahlung"} (${datumK(p.datum)})${p.beide_zaehlen ? " · zählt trotzdem" : ""}`
        : `bezahlt über ${p.konto} (${datumK(p.datum)})${p.beide_zaehlen ? " · Abbuchung zählt auch" : ""}`;
      return `<div class="u best grau paar"><ha-icon icon="mdi:swap-horizontal"></ha-icon>${esc(text)}</div>`;
    }

    // Aufgeklappt: was zusammengehört, woran es erkannt wurde, ob es zählt – mit „Beide zeigen“ und „Doch mitzählen“
    _paarHtml(b) {
      const p = b.paar;
      if (!p && b.empfaenger) return this._ohnePaarHtml(b);
      if (!p) return "";
      const grund = { google: "derselbe Google-Beleg", google_ohne_beleg: "beide an Google (zu keiner gibt es einen Beleg im Postfach)", paypal: "„PayPal“ im Text der Abbuchung", haendler: "derselbe Händler" }[p.grund] || "";
      const t = Number(p.tage) || 0;
      const abstand = t === 0 ? "am selben Tag wie die Zahlung im PayPal-Konto" : `${Math.abs(t) === 1 ? "einen Tag" : `${Math.abs(t)} Tage`} ${t < 0 ? "vor" : "nach"} der Zahlung im PayPal-Konto`;
      const pp = `PayPal-Zahlung „${esc(p.name || "–")}“ vom ${datum(p.datum)} (${esc(p.konto)})`;
      const zahlungAkk = p.rolle === "abbuchung" ? `die ${pp}` : "diese Zahlung";
      const zahlungDat = p.rolle === "abbuchung" ? `der ${pp}` : "dieser Zahlung";
      const abbuchung = p.rolle === "abbuchung" ? "Diese Abbuchung" : `Die Abbuchung bei ${esc(p.konto)} vom ${datum(p.datum)}${p.name ? ` („${esc(p.name)}“)` : ""}`;
      let text;
      if (p.herkunft === "eigen" && p.beide_zaehlen) {
        text = `${abbuchung} gehört zu ${zahlungDat}. Du hast festgelegt, dass sie trotzdem mitzählt – der Einkauf zählt dann doppelt.`;
      } else if (p.herkunft === "eigen") {
        text = `${abbuchung} gehört zu ${zahlungDat}. Du hast sie als Umbuchung festgelegt – gezählt wird nur die Zahlung im PayPal-Konto.`;
      } else if (p.herkunft === "erkannt") {
        text = `${abbuchung} bezahlt ${zahlungAkk}: gleicher Betrag, ${grund}, gebucht ${abstand}. Finanzguru hat sie nicht als Umbuchung markiert – damit der Einkauf nicht doppelt zählt, gilt sie hier als Umbuchung. Gezählt wird die Zahlung im PayPal-Konto.`;
      } else {
        text = `${abbuchung} bezahlt ${zahlungAkk} (gebucht ${abstand}). Finanzguru führt sie als Umbuchung – gezählt wird die Zahlung im PayPal-Konto.`;
      }
      // „Doch mitzählen“ bzw. „Wieder automatisch“ gilt für die Abbuchung – an der Zahlung im PayPal-Konto ist es die andere Buchung
      const abId = p.rolle === "abbuchung" ? b.id : p.id;
      const knopf = p.herkunft === "eigen"
        ? `<button data-aktion="paarzaehlen|${esc(abId)}|auto" title="Die Abbuchung wieder automatisch einordnen">Wieder automatisch</button>`
        : `<button data-aktion="paarzaehlen|${esc(abId)}|ja" title="Die Abbuchung zählt dann zusätzlich zur Zahlung im PayPal-Konto">Abbuchung doch mitzählen</button>`;
      return `<div class="bestellung paarbox"><div class="klein"><ha-icon icon="mdi:swap-horizontal"></ha-icon> <b>Dieselbe Zahlung im PayPal-Konto und bei ${esc(p.rolle === "abbuchung" ? b.konto : p.konto)}</b></div><div class="klein">${text}</div><div class="knoepfe"><button data-aktion="paarzeigen|${esc(b.id)}|${esc(p.id)}">Beide zeigen</button>${knopf}</div></div>`;
    }

    // Aufgeklappt bei einer Abbuchung von PayPal ohne Paar (ab 1.27, Gründe ab 1.29): warum sie zählt oder nicht –
    // paypal_ausgabe: die Zahlung im PayPal-Konto fehlt (dort nur die Aufladung); paypal_bleibt: PayPal selbst oder
    // eine passende Zahlung im PayPal-Konto (paare.ausgaben_ohne_zahlung)
    _ohnePaarHtml(b) {
      const a = b.paypal_ausgabe;
      const bl = b.paypal_bleibt;
      const anfang = `PayPal hat das Geld ${b.paypal_fuer ? `für „${esc(b.paypal_fuer)}“ ` : ""}hier abgebucht – es ging an dein PayPal-Konto, der Händler bekommt es von dort.`;
      let text;
      let knopf = "";
      const fr = b.paypal_fremd; // ab 1.38: über das Mandat eines anderen PayPal-Kontos abgebucht (paare.fremde_mandate)
      if (fr) {
        text = `PayPal hat das Geld ${b.paypal_fuer ? `für „${esc(b.paypal_fuer)}“ ` : ""}hier abgebucht – aber nicht für das PayPal-Konto aus deinem Export, sondern für ${fr.name ? `das PayPal-Konto „${esc(fr.name)}“` : "ein anderes, das auch von diesem Bankkonto abbucht (z. B. das deines Partners)"}. In deinen PayPal-Aktivitäten steht die Zahlung deshalb nicht, sondern in denen des anderen Kontos. Erkannt am SEPA-Mandat ${esc(fr.mandat)}. ${b.umbuchung ? (b.umbuchung_eigen ? "Du hast sie als Umbuchung festgelegt – sie zählt nicht als Ausgabe." : "Sie gilt als Umbuchung und zählt nicht als Ausgabe.") : `${b.paypal_fuer ? "" : "PayPal nennt keinen Händler (z. B. Geld an Personen oder Raten). "}Sie zählt als Ausgabe, denn die Zahlungen des anderen Kontos stehen in keinem Export.`}${fr.name ? "" : " Einen Namen für das Konto vergibst du im Tab „Prüfungen“."}`;
        knopf = b.umbuchung ? `<button data-aktion="paarzaehlen|${esc(b.id)}|ja" title="Die Abbuchung zählt dann als Ausgabe">Doch mitzählen</button>` : `<button data-aktion="paarzaehlen|${esc(b.id)}|nein" title="Die Abbuchung zählt dann nicht als Ausgabe">Doch als Umbuchung</button>`;
      } else if (a) {
        text = `${anfang} Finanzguru führt die Abbuchung deshalb als Umbuchung. Im PayPal-Konto steht dazu aber ${a.aufladung ? `nur die automatische Aufladung vom ${datum(a.aufladung)}` : "nichts"} – die Zahlung an den Händler fehlt im Export. Damit der Einkauf nicht verloren geht, zählt diese Abbuchung als Ausgabe. Kommt die Zahlung im PayPal-Konto mit einem späteren Export dazu, wird sie wieder Umbuchung.`;
        knopf = `<button data-aktion="paarzaehlen|${esc(b.id)}|nein" title="Die Abbuchung zählt dann nicht als Ausgabe">Doch als Umbuchung</button>`;
      } else if (bl?.grund === "zahlung") {
        text = `${anfang} Finanzguru führt sie als Umbuchung. Im PayPal-Konto steht die Zahlung „${esc(bl.name || "–")}“ vom ${datum(bl.datum)} über ${eur(Math.abs(bl.betrag), 2)} ohne eigene Abbuchung – vermutlich derselbe Einkauf (gleicher Betrag, oder derselbe Händler mit kaum anderem Betrag, z. B. nach Umrechnung aus einer anderen Währung). Deshalb bleibt diese Abbuchung Umbuchung; gezählt wird die Zahlung im PayPal-Konto.`;
        knopf = `<button data-aktion="paarzeigen|${esc(b.id)}|${esc(bl.id)}">Beide zeigen</button><button data-aktion="paarzaehlen|${esc(b.id)}|ja" title="Die Abbuchung zählt dann zusätzlich zur Zahlung im PayPal-Konto">Abbuchung doch mitzählen</button>`;
      } else if (bl?.grund === "paypal") {
        text = "PayPal hat das Geld hier abgebucht, ohne einen Händler zu nennen (PayPal selbst) – so sehen Raten, „Später bezahlen“ und Geld an Personen aus. Finanzguru führt es als Umbuchung ins PayPal-Konto, und so bleibt es: Den Einkauf trägt die Zahlung im PayPal-Konto – zählten die Raten mit, wäre er doppelt.";
        knopf = `<button data-aktion="paarzaehlen|${esc(b.id)}|ja" title="Die Abbuchung zählt dann als Ausgabe">Doch mitzählen</button>`;
      } else if (b.umbuchung) {
        text = `${anfang} ${b.umbuchung_eigen ? "Du hast sie als Umbuchung festgelegt" : "Sie gilt als Umbuchung"} – sie zählt nicht als Ausgabe.`;
      } else if (b.umbuchung_eigen) {
        text = `${anfang} Du hast festgelegt, dass sie als Ausgabe zählt.`;
      } else {
        text = `${anfang} Die Zahlung im PayPal-Konto dazu steht nicht in den Exporten (fehlt sie dort, oder ist das PayPal-Konto nicht dabei?) – deshalb zählt diese Abbuchung selbst als Ausgabe. Kommt die Zahlung im PayPal-Konto dazu, wird die Abbuchung zur Umbuchung.`;
      }
      if (b.umbuchung_eigen) knopf = `<button data-aktion="paarzaehlen|${esc(b.id)}|auto" title="Die Abbuchung wieder automatisch einordnen">Wieder automatisch</button>`;
      return `<div class="bestellung paarbox"><div class="klein"><ha-icon icon="mdi:swap-horizontal"></ha-icon> <b>Empfänger: ${esc(b.empfaenger)}</b></div><div class="klein">${text}</div>${knopf ? `<div class="knoepfe">${knopf}</div>` : ""}</div>`;
    }

    _a_paarzeigen(a, b) {
      this._zuBuchungen({ ids: [a, b], hinweis: "Dieselbe Zahlung", zeitraum: "alle" });
    }

    async _a_paarzaehlen(uid, wert, knopf) {
      await this._sp.speichern(knopf, async () => {
        try {
          // umbuchung false: zählt mit; true: Umbuchung (ab 1.29); null: wieder automatisch
          await this._dienst("buchung", { id: uid, umbuchung: wert === "ja" ? false : wert === "nein" ? true : null });
          this._meldung(wert === "ja" ? "Die Abbuchung zählt jetzt mit." : wert === "nein" ? "Die Abbuchung gilt jetzt als Umbuchung." : "Die Abbuchung wird wieder automatisch eingeordnet.");
          await this._laden();
        } catch (e) {
          this._meldung(`Speichern fehlgeschlagen: ${e.message || e}`);
          throw e;
        }
      });
    }

    // Google-Beleg aus dem Postfach (Google Play bzw. PayPal): was gekauft wurde, wie zugeordnet und wo du selbst nachsiehst
    _googleHtml(b) {
      const g = b.google;
      if (!g && !b.google_ohne_beleg) return "";
      const links = linkListe(googleLinks(g, b));
      if (!g) {
        return `<div class="bestellung googlebox"><div class="klein"><ha-icon icon="mdi:google"></ha-icon> <b>Kein Google-Beleg im Postfach</b></div><div class="klein">Die Zahlung ging an Google, im Postfach liegt aber kein passender Beleg – etwa bei einem Kauf mit einem anderen Google-Konto oder wenn die Mail gelöscht ist.${b.umbuchung ? " Bei einer Umbuchung (z. B. Abbuchung für PayPal) steht der Beleg an der Zahlung im PayPal-Konto." : ""} Selbst nachsehen: ${links}</div></div>`;
      }
      const art = GOOGLE_ART[g.art] || "";
      const beleg = g.quelle === "play" ? "Google Play-Beleg" : `PayPal-Beleg${g.haendler ? ` (Zahlung an ${g.haendler})` : ""}`;
      const imBeleg = [g.artikel && g.artikel !== g.produkt ? `„${g.artikel}“` : "", g.app ? `App „${g.app}“` : "", g.entwickler ? `von ${g.entwickler}` : ""].filter(Boolean).join(" · ");
      const zahlung = [ok(g.betrag) ? eur(g.betrag, 2) : "", ok(g.guthaben) && g.guthaben > 0 ? `dazu ${eur(g.guthaben, 2)} Play-Guthaben` : "", g.zahlung ? `bezahlt mit ${g.zahlung}` : ""].filter(Boolean).join(", ");
      // Woher der Beleg kommt und wie er zu dieser Buchung kam
      const herkunft = g.zuordnung === "serie"
        ? `Kein eigener Beleg im Postfach – zugeordnet über das Abo: gleicher Betrag im Abstand des Abos zur Zahlung mit dem ${beleg} vom ${datum(g.datum)}`
        : `${beleg} vom ${datum(g.datum)} – ${g.zuordnung === "paar" ? "diese Buchung ist die Abbuchung derselben Zahlung (Gegenbuchung, z. B. für PayPal)" : "zugeordnet über Betrag und Datum"}`;
      const nummern = [
        g.nr ? `Bestellnr. ${esc(g.nr)}<button class="kopie" data-aktion="kopieren|gnr|${esc(b.id)}" title="Bestellnummer kopieren"><ha-icon icon="mdi:content-copy"></ha-icon></button>` : "",
        g.code ? `PayPal-Transaktionscode ${esc(g.code)}<button class="kopie" data-aktion="kopieren|gcode|${esc(b.id)}" title="Transaktionscode kopieren"><ha-icon icon="mdi:content-copy"></ha-icon></button>` : "",
      ].filter(Boolean).join(" · ");
      const zeilen = [
        imBeleg ? `Im Beleg: ${esc(imBeleg)}` : "",
        zahlung ? `Laut Beleg: ${esc(zahlung)}` : "",
        g.abo ? `Abo: ${esc(RHYTHMUS[g.abo] || g.abo)}${g.naechste ? ` – nächste Verlängerung laut Beleg am ${datum(g.naechste)}` : ""}` : "",
        g.kaeufer ? `Gekauft von ${esc(g.kaeufer)} mit der Familienzahlungsmethode` : "",
        g.hinweis ? `Hinweis: ${esc(g.hinweis)}` : "",
        g.artikel_quelle === "serie" ? "Das Produkt stammt aus den anderen Belegen desselben Abos – dieser PayPal-Beleg nennt keins." : "",
        esc(herkunft),
        nummern,
      ].filter(Boolean).map((z) => `<li>${z}</li>`).join("");
      return `<div class="bestellung googlebox"><div class="klein"><ha-icon icon="${googleSymbol(g)}"></ha-icon> <b>${esc(g.produkt || "Google")}</b>${art ? ` – ${esc(art)}` : ""}</div><ul class="klein">${zeilen}</ul><div class="klein">Selbst nachsehen: ${links} · <a href="#" data-aktion="zugoogle">Alle Google-Belege</a></div></div>`;
    }

    // Belege ohne den, der als Kassenzettel (peBs Einkäufe) ohnehin an der Buchung steht
    _belegeOhneBon(b) {
      const dok = b.einkauf?.dok;
      return (b.belege || []).filter((x) => !(dok && x.quelle === "pebs_assistent" && x.id === dok));
    }

    // Kassenzettel aus peBs Einkäufe (ab 1.26.0): Laden, Artikel, Aufteilung nach Kategorien, Sprünge
    _einkaufHtml(b) {
      const e = b.einkauf;
      if (!e) {
        if (!b.bon_teil) return "";
        return `<div class="bestellung"><div class="klein"><ha-icon icon="mdi:call-split"></ha-icon> <b>Teil ${esc(b.bon_teil.nr)} von ${esc(b.bon_teil.anzahl)}</b> einer Kartenzahlung bei ${esc(b.bon_teil.haendler || "–")} – aufgeteilt nach den Kategorien der Artikel auf dem Kassenzettel. Die Buchung selbst steht in der Liste mit dem ganzen Betrag.</div><div class="knoepfe"><button data-aktion="einkaufoeffnen|${esc(b.bon_teil.bon)}"><ha-icon icon="mdi:cart-outline"></ha-icon> In peBs Einkäufe</button><button data-aktion="bonbuchung|${esc(b.bon_teil.von)}">Ganze Buchung zeigen</button></div></div>`;
      }
      const artikel = (e.artikel || []).slice(0, 12).map((a) => `<li>${esc(a)}</li>`).join("") + ((e.artikel || []).length > 12 || e.mehr ? `<li class="klein">und ${(e.artikel || []).length - 12 + (e.mehr || 0)} weitere</li>` : "");
      const teile = (e.teile || []).map((t) => `<tr><td>${esc(t.kategorie.replace("/", " / "))}</td><td class="r">${eurVz(t.betrag)}</td></tr>`).join("");
      const wie = e.grund === "laden" ? "über Betrag, Tag und Laden" : "über Betrag und Tag (einzige passende Zahlung)";
      const bezahlt = [ok(e.karte) && e.karte !== e.summe ? `davon per Karte ${eur(e.karte)}` : "", ok(e.gutschein) && e.gutschein ? `Gutschein ${eur(e.gutschein)}` : "", ok(e.bar) && e.bar ? `bar ${eur(e.bar)}` : ""].filter(Boolean).join(", ");
      const aufteilung = e.eigen
        ? `<div class="klein">Deine eigene Kategorie dieser Buchung geht vor – deshalb nicht nach dem Kassenzettel aufgeteilt. Entferne sie (Feld „Kategorie“ leeren), damit aufgeteilt wird.</div>`
        : teile ? `<div class="klein">Für die Auswertung (Kategorien, Monate) zählt die Buchung so aufgeteilt:</div><table class="teile">${teile}</table>` : `<div class="klein">Alle Artikel gehören zur Kategorie dieser Buchung – nichts aufzuteilen.</div>`;
      return `<div class="bestellung"><div class="klein"><ha-icon icon="mdi:receipt-text-outline"></ha-icon> <b>Kassenzettel</b> ${esc(e.haendler || "")} vom ${datum(e.datum)}${e.uhrzeit ? ` ${esc(e.uhrzeit)}` : ""} · ${eur(e.summe)}${bezahlt ? ` (${esc(bezahlt)})` : ""} – zugeordnet ${wie}${e.stimmt === false ? " · <span class=\"rot\">Summe der Artikel stimmt nicht</span>" : ""}</div><ul>${artikel}</ul>${aufteilung}<div class="knoepfe"><button data-aktion="einkaufoeffnen|${esc(e.id)}"><ha-icon icon="mdi:cart-outline"></ha-icon> In peBs Einkäufe</button>${e.dok ? `<button data-aktion="bondok|${esc(e.dok)}"><ha-icon icon="mdi:file-eye-outline"></ha-icon> Kassenzettel ansehen</button>` : ""}</div></div>`;
    }

    async _a_einkaufoeffnen(bon) {
      const ok = await window.pebsEinkaeufe?.oeffnen?.(this._hass, bon ? { bon } : {});
      if (!ok) this._meldung("Die Karte von peBs Einkäufe steht auf keinem Dashboard.");
    }

    async _a_bondok(dok) {
      const geoeffnet = await window.pebsAssistent?.oeffnen?.(this._hass, {
        ansicht: "dokument", dokument: dok, titel: "Kassenzettel", zurueck: location.pathname + location.search,
        zurueckText: "Zurück zu den Kontoauszügen", herkunft: "Kontoauszüge",
      });
      if (!geoeffnet) this._meldung("Der peBs Assistent ist nicht erreichbar.");
    }

    _a_bonbuchung(uid) {
      this._zuBuchungen({ ids: [uid], zeitraum: "alle" });
    }

    // Zugeordnete Rechnungen (peBs Assistent): Titel öffnet das Dokument im Assistenten, „Zuordnung lösen“ nimmt sie weg
    _belegeHtml(b) {
      const liste = this._belegeOhneBon(b);
      if (!liste.length) return "";
      return liste.map((x) => {
        const i = (b.belege || []).indexOf(x);
        const assistent = x.quelle === "pebs_assistent";
        const titel = `${esc(x.art || "Rechnung")} „${esc(x.titel || "ohne Titel")}“`;
        const mehr = [x.datum ? `vom ${datum(x.datum)}` : "", ok(x.betrag) ? `über ${eur(x.betrag, 2)}` : ""].filter(Boolean).join(" ");
        return `<div class="beleg"><ha-icon icon="mdi:file-check-outline"></ha-icon><div><div>${assistent ? `<a href="#" data-aktion="beleg|${esc(b.id)}|${i}" title="Im peBs Assistenten öffnen">${titel}</a>` : titel}${mehr ? ` ${esc(mehr)}` : ""}</div>${x.hinweis ? `<div class="klein">${esc(x.hinweis)}</div>` : ""}<div class="klein">${assistent ? "Zugeordnet vom peBs Assistenten" : `Zugeordnet von ${esc(x.quelle)}`} · <button class="link" data-aktion="belegloesen|${esc(b.id)}|${i}">Zuordnung lösen</button></div></div></div>`;
      }).join("");
    }

    _belegVon(uid, i) {
      const b = this._gezeigt.get(uid) || (this._auszug?.buchungen || []).find((x) => x.id === uid);
      return b && (b.belege || [])[Number(i)] ? { b, x: b.belege[Number(i)] } : null;
    }

    async _a_beleg(uid, i) {
      const t = this._belegVon(uid, i);
      if (!t) return;
      const geoeffnet = await window.pebsAssistent?.oeffnen?.(this._hass, {
        ansicht: "dokument", dokument: t.x.id, titel: t.x.titel || "", zurueck: location.pathname + location.search,
        zurueckText: "Zurück zu den Kontoauszügen", herkunft: "Kontoauszüge",
      });
      if (!geoeffnet) this._meldung("Der peBs Assistent ist nicht erreichbar – die Rechnung steht dort unter „Dokumente“ › „Rechnungen“.");
    }

    async _a_belegloesen(uid, i, knopf) {
      const t = this._belegVon(uid, i);
      if (!t) return;
      if (!confirm(`Zuordnung zu „${t.x.titel || "Rechnung"}“ lösen? Die Buchung wird dieser Rechnung dann nicht noch einmal automatisch zugeordnet.`)) return;
      await this._sp.speichern(knopf, async () => {
        try {
          if (t.x.quelle === "pebs_assistent" && this._hass.services?.pebs_assistent?.zahlung) {
            const r = await this._hass.callWS({ type: "call_service", domain: "pebs_assistent", service: "zahlung", service_data: { aktion: "loesen", id: t.x.id, buchung: uid }, return_response: true });
            if (r?.response && r.response.ok === false) throw new Error(r.response.fehler || "nicht gelöst");
          } else {
            await this._dienst("belege", { eintraege: [{ buchung: uid, quelle: t.x.quelle, id: t.x.id, entfernen: true }] });
          }
          this._meldung("Zuordnung gelöst.");
          await this._suchen();
          if (this._tab === "auszug") await this._auszugLaden(true);
        } catch (e) {
          this._meldung(`Lösen fehlgeschlagen: ${e.message || e}`);
          throw e;
        }
      }, { laeuft: "Wird gelöst …", ok: "✓ Gelöst", fehler: "✗ Nicht gelöst" });
    }

    _tab_auszug() {
      const d = this._d;
      const liste = d.auszuege || [];
      if (!liste.length) return `<div class="leer">Noch keine Buchungen</div>${this._ablageBox()}`;
      const alle = this._auszugKonto === "";
      const konto = alle ? "" : (liste.find((a) => a.konto === this._auszugKonto) || liste[0]).konto;
      const a = this._auszug;
      const ohneUmb = (x) => (x?.anzahl ? `ohne ${x.anzahl === 1 ? "1 Umbuchung" : `${zahlF(x.anzahl)} Umbuchungen`} (${eur(x.summe)})` : "");
      const monate = this._auszugMonate(konto).map((m) => `<option value="${m.monat}" ${m.monat === this._auszugMonat ? "selected" : ""}>${monatL(m.monat)} (${m.anzahl})</option>`).join("");
      let tabelle = `<div class="lade">Auszug wird geladen …</div>`;
      if (a && a.fehler) tabelle = `<div class="fehler">${esc(a.fehler)}</div>`;
      else if (a && a.konto === konto) {
        tabelle = `
          <div class="kpis">
            ${alle ? this._kpi("mdi:counter", "Buchungen", zahlF(a.anzahl), `${a.konten === 1 ? "1 Konto" : `${a.konten} Konten`} · ${monatL(a.monat)}`) : this._kpi("mdi:ray-start", "Anfangsstand", eur(a.anfang), `1. ${monatL(a.monat)}`)}
            ${this._kpi("mdi:arrow-up-bold", "Gutschriften", eur(a.ein), ohneUmb(a.umbuchungen?.ein), "plus")}
            ${this._kpi("mdi:arrow-down-bold", "Abbuchungen", eur(a.aus), ohneUmb(a.umbuchungen?.aus), "minus")}
            ${alle ? this._kpi("mdi:scale-balance", "Saldo", eurVz(a.saldo), "", vz(a.saldo)) : this._kpi("mdi:ray-end", "Endstand", eur(a.ende), `${a.anzahl} Buchungen`)}
          </div>
          <div class="knoepfe"><button data-aktion="csv|auszug">Als CSV herunterladen</button></div>
          ${a.buchungen.map((b) => this._buchungZeile(b, true, alle)).join("") || `<div class="leer">Keine Buchungen in diesem Monat</div>`}`;
      }
      return `<div class="filter">
          <select data-auszug="konto"><option value="" ${alle ? "selected" : ""}>Alle Konten</option>${liste.map((x) => `<option value="${esc(x.konto)}" ${x.konto === konto ? "selected" : ""}>${esc(x.konto)}</option>`).join("")}</select>
          <select data-auszug="monat">${monate}</select>
        </div>${tabelle}`;
    }

    // Weitergeben: Vertrag (wiederkehrende Buchung) mit Betrag, Zyklus, Konto, Verlauf und Preisänderungen
    _vertragWg(v) {
      const text = [
        `${v.variabel ? "ca. " : ""}${eur(v.betrag)} · ${v.zyklus} · ${eur(v.jahresbetrag, 0)} / Jahr${v.richtung === "einnahme" ? " (Einnahme)" : ""}`,
        `${v.kategorie}${v.unterkategorie && v.unterkategorie !== v.kategorie ? ` / ${v.unterkategorie}` : ""} · ${v.zahlart || ""} · Konto ${v.konto || "–"}${v.abbuchung_konto ? ` (bezahlt über ${v.abbuchung_konto})` : ""}`,
        `Seit ${datum(v.erste)} · ${v.anzahl} Zahlungen, zusammen ${eur(v.summe, 0)}${v.naechste ? ` · nächste ${datum(v.naechste)}` : ""}`,
        v.status && v.status !== "aktiv" ? `Stand: ${v.status === "überfällig" ? "ausgeblieben" : v.status}${v.beendet_eigen ? ", von dir markiert" : ""}${v.letzte ? ` (zuletzt ${datum(v.letzte)})` : ""}` : "",
        v.spanne ? `Spanne ${eur(v.spanne[0])} – ${eur(v.spanne[1])}, monatlich ${eur(v.monatsbetrag)}` : "",
        (v.preisaenderungen || []).length ? `Preisänderungen: ${v.preisaenderungen.map((p) => `${datum(p.datum)}: ${eur(p.alt)} → ${eur(p.neu)} (${p.prozent > 0 ? "+" : ""}${zahlF(p.prozent, 1)} %)`).join(" · ")}` : "",
        (v.zusatz || []).length ? `Zusätzlich abgebucht: ${v.zusatz.map((z) => `${datum(z[0])} ${eur(z[1])}`).join(" · ")}` : "",
        v.gekuendigt ? `Gekündigt zum ${datum(v.gekuendigt)}` : "",
        v.notiz ? `Notiz: ${v.notiz}` : "",
      ].filter(Boolean).join("\n");
      return PebsWeitergeben.knoepfe(this, { id: `vertrag:${v.id}`, titel: `Vertrag: ${v.name}`, text, quelle: HERKUNFT, tags: ["Finanzen"] });
    }

    _vertragZeile(v) {
      const id = `v:${v.id}`;
      const auf = this._offen.has(id);
      const pa = (v.preisaenderungen || []).slice(-1)[0];
      const status = v.status === "aktiv" ? "" : v.status === "überfällig" ? `<span class="marke rot">ausgeblieben</span>` : `<span class="marke grau">beendet${v.beendet_eigen ? " (von dir)" : ""}${v.letzte ? ` · zuletzt ${datumK(v.letzte)}` : ""}</span>`;
      const marken = [
        status,
        v.gekuendigt ? `<span class="marke grau">gekündigt zum ${datumK(v.gekuendigt)}</span>` : "",
        v.weiter_nach_kuendigung ? `<span class="marke rot">trotz Kündigung gebucht</span>` : "",
        v.beendet_aufgehoben ? `<span class="marke orange">wieder gebucht</span>` : "",
        v.variabel ? `<span class="marke orange">variabel</span>` : "",
        pa && pa.neu > pa.alt && v.status !== "beendet" ? `<span class="marke rot">+${zahlF(pa.prozent, 1)} % seit ${datumK(pa.datum)}</span>` : "",
        v.quelle === "finanzguru" ? `<span class="marke grau">Finanzguru</span>` : "",
        v.sicherheit === "niedrig" ? `<span class="marke grau">unsicher</span>` : "",
        v.umbuchung ? `<span class="marke grau">Umbuchung</span>` : "",
      ].join("");
      return `<div class="zeile klickbar" data-aktion="umschalten|${esc(id)}">
        <div><div class="n">${esc(v.name)}${marken}</div><div class="u">${esc(v.zyklus)} · ${esc(v.kategorie)}${v.unterkategorie && v.unterkategorie !== v.kategorie ? ` / ${esc(v.unterkategorie)}` : ""} · ${esc(v.zahlart)}${v.naechste ? ` · nächste ${datumK(v.naechste)}` : ""}</div></div>
        <div><div class="b ${v.richtung === "einnahme" ? "plus" : ""}">${v.variabel ? "ca. " : ""}${eur(v.betrag)}</div><div class="bu">${eur(v.jahresbetrag, 0)} / Jahr</div></div>
        ${auf ? `<div class="det" data-aktion="nichts">
          <div class="chart" data-chart="vertragdetail" data-id="${esc(v.id)}"></div>
          <table><tr><td>Seit</td><td class="z">${datum(v.erste)}</td><td>Zahlungen</td><td class="z">${v.anzahl} · ${eur(v.summe, 0)}</td></tr>
          <tr><td>Konto</td><td class="z">${esc(v.konto)}${v.abbuchung_konto ? `<div class="klein">bezahlt über ${esc(v.abbuchung_konto)}</div>` : ""}</td><td>Erkannt</td><td class="z">${esc(v.quelle)} · ${esc(v.sicherheit)}</td></tr>
          ${v.spanne ? `<tr><td>Spanne</td><td class="z">${eur(v.spanne[0])} – ${eur(v.spanne[1])}</td><td>Monatlich</td><td class="z">${eur(v.monatsbetrag)}</td></tr>` : ""}</table>
          ${(v.preisaenderungen || []).length ? `<div class="klein" style="margin-top:6px">Preisänderungen: ${v.preisaenderungen.map((p) => `${datum(p.datum)}: ${eur(p.alt)} → ${eur(p.neu)} (${p.prozent > 0 ? "+" : ""}${zahlF(p.prozent, 1)} %)`).join(" · ")}</div>` : ""}
          ${(v.zusatz || []).length ? `<div class="klein" style="margin-top:6px;color:var(--warning-color,#ffa600)">Zusätzlich abgebucht (nicht im Zyklus): ${v.zusatz.map((z) => `${datum(z[0])} ${eur(z[1])}`).join(" · ")} – siehe Prüfungen.</div>` : ""}
          <div class="feld">
            <div><label>Name</label><input name="name" value="${esc((v.anpassung || {}).name || "")}" placeholder="${esc(v.name_erkannt || v.name)}"></div>
            <div><label>Kategorie (Haupt/Unter)</label><input name="kategorie" list="katliste2" value="${esc((v.anpassung || {}).kategorie || "")}" placeholder="${esc(v.kategorie)}/${esc(v.unterkategorie)}"></div>
            <div><label>Gekündigt zum</label><input name="gekuendigt" type="date" value="${esc(v.gekuendigt || "")}"></div>
            <div><label>Notiz</label><input name="notiz" value="${esc(v.notiz || "")}"></div>
          </div>
          <datalist id="katliste2">${(this._d.kategorien_namen || []).map((k) => `<option value="${esc(k)}">`).join("")}</datalist>
          <div style="display:flex;flex-wrap:wrap;gap:2px 18px"><label class="klein"><input type="checkbox" name="beendet" ${v.beendet_eigen ? "checked" : ""}> beendet – keine Zahlung mehr erwarten</label><label class="klein"><input type="checkbox" name="ignorieren" ${v.ignoriert ? "checked" : ""}> kein Vertrag – ignorieren</label></div>
          <div class="knoepfe"><button class="k haupt" data-aktion="vertragspeichern|${esc(v.id)}">Speichern</button><button data-aktion="filtervertrag|${esc(v.id)}">Alle Buchungen</button>${v.angepasst ? `<button data-aktion="vertragzurueck|${esc(v.id)}">Eigene Angaben löschen</button>` : ""}</div>
          ${this._vertragWg(v)}
        </div>` : ""}
      </div>`;
    }

    _tab_vertraege() {
      const d = this._d;
      const z = d.vertraege_zusammenfassung || {};
      const kz = d.kennzahlen || {};
      const alle = d.vertraege || [];
      const gruppen = {
        ausgaben: alle.filter((v) => v.status !== "beendet" && v.richtung === "ausgabe" && !v.sparen && !v.umbuchung && !v.ignoriert),
        einnahmen: alle.filter((v) => v.status !== "beendet" && v.richtung === "einnahme" && !v.umbuchung && !v.ignoriert),
        sparen: alle.filter((v) => v.status !== "beendet" && (v.sparen || v.umbuchung) && !v.ignoriert),
        beendet: alle.filter((v) => v.status === "beendet" && !v.ignoriert),
        ignoriert: alle.filter((v) => v.ignoriert),
      };
      const namen = { ausgaben: "Ausgaben", einnahmen: "Einnahmen", sparen: "Sparen & Umbuchungen", beendet: "Beendet", ignoriert: "Ignoriert" };
      const g = this._vertragGruppe;
      const top = gruppen.ausgaben.slice().sort((a, b) => b.jahresbetrag - a.jahresbetrag).slice(0, 12).map((v) => ({ label: v.name, wert: v.jahresbetrag, farbe: farbeFuer(v.kategorie), text: `${eur(v.jahresbetrag, 0)}`, klick: `umschalten|v:${v.id}` }));
      const zyklen = Object.entries(z.je_zyklus || {}).map(([k, v]) => ({ label: k, wert: v, farbe: "#5e35b1" }));
      const termine = this._terminListe(d.termine);
      return `
        <div class="kpis">
          ${this._kpi("mdi:file-sign", "Fixkosten / Monat", eur(z.fixkosten_monat, 0), `${z.anzahl_fix || 0} Verträge`)}
          ${this._kpi("mdi:calendar-range", "Fixkosten / Jahr", eur(z.fixkosten_jahr, 0), "")}
          ${this._kpi("mdi:cash-plus", "Feste Einnahmen", eur(z.fixe_einnahmen_monat, 0), `${z.anzahl_einnahmen || 0} je Monat`, "plus")}
          ${this._kpi("mdi:piggy-bank-outline", "Sparraten", eur(z.sparraten_monat, 0), "je Monat")}
          ${this._kpi("mdi:play-box-multiple-outline", "Abos", eur(kz.abos_jahr, 0), `${kz.abos_anzahl || 0} Abos im Jahr`)}
          ${this._kpi("mdi:alert-outline", "Ausgeblieben", String(z.ueberfaellig || 0), "Zahlung fehlt", z.ueberfaellig ? "minus" : "")}
        </div>
        <div class="grid2">
          <div><h3><ha-icon icon="mdi:chart-donut"></ha-icon>Fixkosten nach Kategorie</h3><div class="ringbox"><div class="chart" data-chart="vertragring" style="width:auto"></div><div class="liste">${hbalken(Object.entries(z.je_kategorie || {}).map(([k, v]) => ({ label: k, wert: v, farbe: farbeFuer(k), text: `${eur(v, 0)}/J` })))}</div></div></div>
          <div><h3><ha-icon icon="mdi:sort-descending"></ha-icon>Teuerste Verträge im Jahr</h3>${hbalken(top)}</div>
        </div>
        ${zyklen.length ? `<h3><ha-icon icon="mdi:sync"></ha-icon>Nach Zyklus (Jahressumme)</h3>${hbalken(zyklen)}` : ""}
        <h3><ha-icon icon="mdi:format-list-bulleted"></ha-icon>Alle erkannten Verträge</h3>
        <div class="chips">${Object.keys(gruppen).map((k) => `<button class="${g === k ? "an" : ""}" data-aktion="gruppe|${k}">${namen[k]} (${gruppen[k].length})</button>`).join("")}</div>
        ${gruppen[g].map((v) => this._vertragZeile(v)).join("") || `<div class="leer">Keine</div>`}
        <div class="klein" style="margin-top:6px">Automatisch erkannt aus wiederkehrenden Buchungen (gleicher Empfänger bzw. SEPA-Mandat, regelmäßiger Abstand, ähnlicher Betrag) und aus den Verträgen, die Finanzguru kennt. Antippen zum Umbenennen, Einordnen, Ignorieren oder als beendet bzw. gekündigt Markieren.</div>
        <h3><ha-icon icon="mdi:calendar-clock"></ha-icon>Zahlungen der nächsten Wochen</h3>
        ${termine.map((t) => this._terminZeile(t, false)).join("") || `<div class="leer">Keine</div>`}`;
    }

    _tab_kategorien() {
      const d = this._d;
      const k = d.kategorien || {};
      const z = k[this._zeitraum] || {};
      const chips = Object.keys(ZEITRAUM_NAMEN).map((x) => `<button class="${this._zeitraum === x ? "an" : ""}" data-aktion="zeitraum|${x}">${ZEITRAUM_NAMEN[x]}</button>`).join("");
      const liste = (z.kategorien || []).map((x) => {
        const id = `k:${x.name}`;
        const auf = this._offen.has(id);
        return `<div class="zeile klickbar" data-aktion="umschalten|${esc(id)}"><div><div class="n"><i style="display:inline-block;width:10px;height:10px;border-radius:3px;background:${farbeFuer(x.name)};margin-right:6px"></i>${esc(x.name)}${x.sparen ? ` <span class="marke">Sparen</span>` : ""}</div><div class="u">${x.anzahl} Buchungen${ok(x.anteil) ? ` · ${pct(x.anteil)}` : ""}</div></div><div class="b">${eur(x.summe, 0)}</div>
          ${auf ? `<div class="det" data-aktion="nichts">${hbalken(x.unter.map(([n, v]) => ({ label: n, wert: v, farbe: farbeFuer(x.name), klick: `filterkat|${x.name}/${n}` })))}<div class="knoepfe"><button data-aktion="filterkat|${esc(x.name)}">Buchungen anzeigen</button></div></div>` : ""}</div>`;
      }).join("");
      const trend = (k.trend || []).map((t) => `<tr><td>${esc(t.name)}</td><td class="z">${eur(t.schnitt, 0)}</td><td class="z">${eur(t.letzter_monat, 0)}</td><td class="z ${ok(t.abweichung) ? (t.abweichung > 0.15 ? "minus" : t.abweichung < -0.15 ? "plus" : "") : ""}">${ok(t.abweichung) ? `${t.abweichung > 0 ? "+" : ""}${pct(t.abweichung)}` : "–"}</td><td class="z">${eur(t.laufend, 0)}</td></tr>`).join("");
      const ein = (z.einnahmen || []).map(([n, v]) => ({ label: n, wert: v, farbe: "#43a047" }));
      return `
        <div class="chips">${chips}</div>
        <div class="ringbox"><div class="chart" data-chart="katring" style="width:auto"></div><div class="liste">${liste || `<div class="leer">Keine Ausgaben</div>`}</div></div>
        <h3><ha-icon icon="mdi:chart-bar-stacked"></ha-icon>Wichtigste Kategorien je Monat</h3>
        <div class="leg">${((k.verlauf || {}).reihen || []).map((r) => `<span><i style="background:${farbeFuer(r.name)}"></i>${esc(r.name)}</span>`).join("")}</div>
        <div class="chart" data-chart="katverlauf"></div>
        <h3><ha-icon icon="mdi:trending-up"></ha-icon>Vergleich mit dem Schnitt</h3>
        <table><tr><th>Kategorie</th><th class="z">Ø Monat</th><th class="z">Letzter Monat</th><th class="z">Abweichung</th><th class="z">Laufend</th></tr>${trend}</table>
        ${ein.length ? `<h3><ha-icon icon="mdi:cash-plus"></ha-icon>Einnahmen ${esc(ZEITRAUM_NAMEN[this._zeitraum])}</h3>${hbalken(ein)}` : ""}
        ${this._einkaufAbschnitt()}
        ${this._bestellAbschnitt()}`;
    }

    // Kassenzettel aus peBs Einkäufe (ab 1.26.0): Zuordnung, Kartenzahlungen ohne Buchung, Bargeld aufgeschlüsselt
    _einkaufAbschnitt() {
      const e = this._d?.einkaeufe;
      if (!e || !e.bons) return "";
      const auf = this._offen.has("kat:einkauf");
      const kopf = `<div class="zeile klickbar" data-aktion="umschalten|kat:einkauf"><div><div class="n"><ha-icon icon="mdi:receipt-text-outline"></ha-icon> Kassenzettel</div><div class="u">${zahlF(e.zugeordnet || 0)} von ${zahlF(e.bons || 0)} Bons einer Buchung zugeordnet · ${zahlF(e.aufgeteilt || 0)} Buchungen aufgeteilt${e.bar_bons ? ` · ${zahlF(e.bar_bons)} bar bezahlt` : ""}</div></div><div><ha-icon icon="mdi:chevron-${auf ? "up" : "down"}"></ha-icon></div>`;
      if (!auf) return `<div class="box bestellbox">${kopf}</div></div>`;
      const bar = (e.bar || []).map(([n, v]) => ({ label: n.replace("/", " / "), wert: v, farbe: farbeFuer(n.split("/")[0]) }));
      const ohne = (e.ohne_buchung || []).map((x) => `<div class="zeile"><div><div class="n">${esc(x.haendler || "–")}</div><div class="u">${datum(x.datum)} · laut Bon per Karte bezahlt</div></div><div class="b">${eur(x.karte)}</div></div>`).join("");
      return `<div class="box bestellbox">${kopf}
        <div class="det" data-aktion="nichts">
          <div class="klein">${e.frisch ? "Die Bons kommen von peBs Einkäufe" : `<b>peBs Einkäufe ist gerade nicht erreichbar</b> – es gilt die letzte Zuordnung${e.zeit ? ` vom ${datum(String(e.zeit).slice(0, 10))}` : ""}`}. Zugeordnet wird die Kartenzahlung mit genau dem Betrag auf dem Bon, 0–7 Tage danach.</div>
          <div class="knoepfe"><button data-aktion="filtereinkauf">Buchungen mit Kassenzettel zeigen</button><button data-aktion="einkaufoeffnen|">peBs Einkäufe öffnen</button></div>
          ${bar.length ? `<h4>Bar bezahlt in 12 Monaten (${eur(e.bar_summe)})</h4><div class="klein">So verteilen sich die Bons, die du bar bezahlt hast – das, wofür deine Bargeld-Abhebungen ausgegeben wurden.</div>${hbalken(bar)}` : ""}
          ${ohne ? `<h4>Kartenzahlung laut Bon, aber keine Buchung (${zahlF(e.ohne_anzahl || 0)})</h4><div class="klein">Älter als 7 Tage – vielleicht mit einer Karte, deren Konto nicht in Finanzguru ist, oder der Betrag weicht ab.</div>${ohne}` : ""}
        </div></div></div>`;
    }

    _a_filtereinkauf() {
      this._zuBuchungen({ einkauf: "mit", zeitraum: "alle" });
    }

    // Amazon & Co.: Abgleich mit peBs Bestellliste und Zuordnung Warengruppe → Kategorie
    _bestellAbschnitt() {
      const b = this._d?.bestellungen;
      if (!b) return "";
      const auf = this._offen.has("kat:bestell");
      const haendler = (b.haendler || []).length ? b.haendler.join(", ") : "Amazon & Co.";
      const kopf = `<div class="zeile klickbar" id="bestell-abschnitt" data-aktion="umschalten|kat:bestell"><div><div class="n"><ha-icon icon="mdi:cart-outline"></ha-icon> Kategorien aus der Bestellliste</div><div class="u">${zahlF(b.zugeordnet || 0)} von ${zahlF(b.buchungen || 0)} Buchungen von ${esc(haendler)} einer Bestellung zugeordnet${b.ohne ? ` · ${zahlF(b.ohne)} ohne Bestellung` : ""}</div></div><div><ha-icon icon="mdi:chevron-${auf ? "up" : "down"}"></ha-icon></div>`;
      if (!auf) return `<div class="box bestellbox">${kopf}</div></div>`;
      const wg = b.warengruppen || [];
      const zeilen = wg.map((w, i) => {
        const regeln = (w.regeln || []).map((r) => `<div class="klein wgregel">Artikel mit „${esc(r.stichwoerter)}“ → ${esc(r.kategorie || "keine Kategorie")} <button class="k" data-aktion="wgweg|${i}|${esc(r.stichwoerter)}">Löschen</button></div>`).join("");
        return `<div class="zeile wgzeile"><div><div class="n">${esc(w.warengruppe)}${w.eigen ? ` <span class="marke gruen">eigene</span>` : ""}</div><div class="u">${w.anzahl ? `${zahlF(w.anzahl)} Buchungen · ${eur(w.summe, 0)}` : "noch keine Buchung"}${w.eigen ? ` · Vorgabe: ${esc(w.standard || "keine Kategorie")}` : ""}</div>${regeln}</div>
          <div class="wgfeld"><input name="wgkat" list="katliste3" value="${esc(w.kategorie || "")}" placeholder="keine Kategorie"><button class="k" data-aktion="wgspeichern|${i}">Speichern</button>${w.eigen ? `<button class="k" data-aktion="wgzurueck|${i}" title="Wieder die Vorgabe">Vorgabe</button>` : ""}</div></div>`;
      }).join("");
      const unzuv = (b.unzuverlaessig || []).map((u) => `<div class="klein">Finanzguru ordnet ${esc(u.haendler)} als „${esc(u.kategorie.replace("/", " / "))}“ ein – bei ${zahlF(u.geprueft)} zugeordneten Buchungen passte das ${zahlF(u.passend)}-mal. Bei Buchungen ohne passende Bestellung gilt deshalb die allgemeine Kategorie (${zahlF(b.allgemein || 0)} Buchungen, Marke „allgemein“).</div>`).join("");
      return `<div class="box bestellbox">${kopf}
        <div class="det" data-aktion="nichts">
          <div class="klein">${zahlF(b.mit_kategorie || 0)} Buchungen haben ihre Kategorie aus der Bestellung (Marke „laut Bestellung“)${b.umbuchungen ? `, darunter ${zahlF(b.umbuchungen)} Umbuchungen derselben Zahlungen (PayPal)` : ""}. ${b.frisch ? `Die Bestellliste hat ${zahlF(b.zeilen || 0)} Zeilen.` : `<b>Die Bestellliste ist gerade nicht erreichbar</b> – es gilt die letzte Zuordnung${b.zeit ? ` vom ${datum(b.zeit.slice(0, 10))}` : ""}.`}</div>
          ${unzuv}
          <div class="knoepfe">${b.ohne ? `<button data-aktion="filterbestellung|ohne">${zahlF(b.ohne)} ohne Bestellung zeigen</button>` : ""}<button data-aktion="filterbestellung|mit">Zugeordnete zeigen</button></div>
          <h4>Warengruppe → Kategorie</h4>
          <div class="klein">Leer lassen heißt: keine Kategorie aus der Bestellung (dann bleibt die bisherige). Mit Stichwörtern gilt eine Kategorie nur für Artikel, die eines davon enthalten – z. B. „Nager, Meerschwein“ in „Aquaristik &amp; Tierbedarf“.</div>
          ${zeilen}
          <h4>Regel mit Stichwörtern</h4>
          <div class="feld"><div><label>Warengruppe</label><select name="wgneu">${wg.map((w, i) => `<option value="${i}">${esc(w.warengruppe)}</option>`).join("")}</select></div>
            <div><label>Stichwörter (durch Komma getrennt)</label><input name="wgwoerter" placeholder="z. B. nager, meerschwein"></div>
            <div><label>Kategorie (Haupt/Unter)</label><input name="wgneukat" list="katliste3" placeholder="z. B. Haustiere/Meerschweinchen"></div></div>
          <div class="knoepfe"><button class="k haupt" data-aktion="wgregel">Regel speichern</button></div>
          <datalist id="katliste3">${(this._d.kategorien_namen || []).map((k) => `<option value="${esc(k)}">`).join("")}</datalist>
        </div></div></div>`;
    }

    _tab_analysen() {
      const d = this._d;
      const h = (d.haendler || []).slice(0, 15).map((x) => ({ label: x.name, wert: x.summe, farbe: x.fix ? "#5e35b1" : farbeFuer(x.kategorie), text: `${eur(x.summe, 0)} · ${x.anzahl}×`, tip: `<b>${esc(x.name)}</b><br>${eur(x.summe)} in ${x.anzahl} Buchungen<br>Ø ${eur(x.schnitt)} · zuletzt ${datum(x.letzte)}<br>${esc(x.kategorie)}`, klick: `filtersuche|${x.name.split(" ").slice(0, 2).join(" ")}` }));
      const jahre = (d.jahre || []).slice().reverse().map((j) => `<tr><td>${j.jahr}</td><td class="z plus">${eur(j.einnahmen, 0)}</td><td class="z minus">${eur(j.ausgaben, 0)}</td><td class="z">${eur(j.sparen, 0)}</td><td class="z ${vz(j.netto)}">${eurVz(j.netto, 0)}</td><td class="z">${pct(j.sparquote)}</td></tr>`).join("");
      const konten = (d.konten || []).map((k) => `<div class="zeile"><div><div class="n">${esc(k.name)} <span class="marke grau">${esc(k.typ)}</span></div><div class="u">${zahlF(k.anzahl)} Buchungen · ${datum(k.von)} – ${datum(k.bis)}${k.negativ_tage ? ` · <span class="minus">${k.negativ_tage} Tage im Minus</span>` : ""}${k.luecken ? ` · ${k.luecken} Lücken` : ""}</div></div>
          <div><div class="b">${ok(k.kontostand) ? eur(k.kontostand) : "–"}</div><div class="bu">${ok(k.veraenderung_30) ? `30 T: ${eurVz(k.veraenderung_30, 0)}` : ok(k.kontostand) ? "" : "ohne Kontostand"}</div></div>${k.verlauf ? `<div style="grid-column:1/-1">${spark(k.verlauf.slice(-26), BLAU, 220, 30)}</div>` : ""}</div>`).join("");
      return `
        <h3><ha-icon icon="mdi:calendar-blank-multiple"></ha-icon>Ausgaben je Tag (12 Monate, ohne Verträge)</h3>
        <div class="chart" data-chart="kalender" style="overflow-x:auto"></div>
        <div class="grid2">
          <div><h3><ha-icon icon="mdi:calendar-week"></ha-icon>Wochentage (Ø je Woche)</h3><div class="chart" data-chart="wochentage"></div></div>
          <div><h3><ha-icon icon="mdi:chart-histogram"></ha-icon>Größe der Ausgaben</h3><div class="chart" data-chart="stufen"></div></div>
        </div>
        <h3><ha-icon icon="mdi:store-outline"></ha-icon>Wo das Geld hingeht (12 Monate)</h3>${hbalken(h)}
        <div class="grid2">
          <div><h3><ha-icon icon="mdi:chart-bar-stacked"></ha-icon>Fix und variabel</h3><div class="leg"><span><i style="background:#5e35b1"></i>Fix (Verträge)</span><span><i style="background:#00acc1"></i>Variabel</span></div><div class="chart" data-chart="fixvar"></div></div>
          <div><h3><ha-icon icon="mdi:piggy-bank-outline"></ha-icon>Sparquote je Monat</h3><div class="chart" data-chart="sparquote"></div></div>
        </div>
        <div class="grid2">
          <div><h3><ha-icon icon="mdi:cash"></ha-icon>Bargeld und Gebühren</h3><div class="leg"><span><i style="background:#6d4c41"></i>Bargeld</span><span><i style="background:#e53935"></i>Gebühren</span></div><div class="chart" data-chart="bargeld"></div></div>
          <div><h3><ha-icon icon="mdi:calendar-range"></ha-icon>Jahre</h3><div class="chart" data-chart="jahre"></div></div>
        </div>
        <table><tr><th>Jahr</th><th class="z">Einnahmen</th><th class="z">Ausgaben</th><th class="z">Sparen</th><th class="z">Übrig</th><th class="z">Sparquote</th></tr>${jahre}</table>
        <h3><ha-icon icon="mdi:bank-outline"></ha-icon>Konten</h3>${konten}`;
    }

    _tab_pruefungen() {
      const d = this._d;
      const p = d.pruefungen || {};
      const hinweise = d.hinweise || [];
      const offen = hinweise.filter((h) => h.offen);
      const zu = hinweise.filter((h) => !h.offen);
      // ab 1.44.0: Bereiche je Wichtigkeit mit Zahl – zusammen die Zahl am Reiter
      const stufen = [["hoch", "Wichtig", "mdi:alert-circle", ROT], ["mittel", "Prüfen", "mdi:alert", "#fb8c00"], ["rest", "Hinweise", "mdi:lightbulb-on-outline", BLAU]]
        .map(([key, name, icon, farbe]) => ({ key, name, icon, farbe, liste: offen.filter((h) => (["hoch", "mittel"].includes(h.schwere) ? h.schwere : "rest") === key) })).filter((s) => s.liste.length);
      const ab = p.abgleich || {};
      const erst = (d.erstattungen || []).slice(0, 15).map((e) => `<div class="zeile"><div><div class="n">${esc(e.name)}</div><div class="u">${datum(e.datum)} · ${e.kauf ? `zu Kauf vom ${datum(e.kauf.datum)} (${e.kauf.tage} Tage)` : "ohne passenden Kauf"}</div></div><div class="b plus">+${eur(e.betrag)}</div></div>`).join("");
      const quellen = Object.entries(p.kategorie_quellen || {}).map(([k, v]) => `${{ finanzguru: "Finanzguru", peBs: "Stichwörter", eigen: "eigene", regel: "Regeln", bestellung: "Bestellliste" }[k] || k}: ${zahlF(v)}`).join(" · ");
      const regeln = (d.anpassungen?.regeln || []).map((r) => `<div class="zeile"><div><div class="n">„${esc(r.text)}“ → ${esc(r.kategorie)}</div></div><div><button class="k" data-aktion="regelweg|${esc(r.text)}">Löschen</button></div></div>`).join("");
      const namen = (d.anpassungen?.namen || []).map((r, i) => `<div class="zeile"><div><div class="n">${esc(r.name)}</div><div class="u">für alle Buchungen von „${esc(r.gegenpartei)}“</div></div><div><button class="k" data-aktion="nameweg|${i}">Löschen</button></div></div>`).join("");
      return `
        ${stufen.length ? `<div class="g-summe"><span class="g-gesamt"><span class="g-zahl">${offen.length}</span> offen =</span>${stufen.map((s, i) => `${i ? '<span class="g-plus">+</span>' : ""}<button class="g-chip" style="--f:${s.farbe}" data-aktion="zugruppe|${s.key}" title="Zu „${s.name}“"><ha-icon icon="${s.icon}"></ha-icon><span>${s.name}</span><span class="g-zahl">${s.liste.length}</span></button>`).join("")}</div>` : ""}
        ${stufen.map((s) => `<section class="g-bereich" style="--f:${s.farbe}" data-gruppe="${s.key}"><h3><ha-icon icon="${s.icon}"></ha-icon>${s.name}<span class="g-zahl" title="${s.liste.length} offen">${s.liste.length}</span></h3>${s.liste.map((h) => this._hinweisHtml(h)).join("")}</section>`).join("") || `<h3><ha-icon icon="mdi:alert-circle-outline"></ha-icon>Hinweise und Vorschläge</h3><div class="leer">Alles in Ordnung 👍</div>`}
        ${zu.length ? `<h3><ha-icon icon="mdi:check-all"></ha-icon>Erledigt und ignoriert</h3>${zu.map((h) => this._hinweisHtml(h)).join("")}` : ""}
        <h3><ha-icon icon="mdi:link-variant"></ha-icon>Lücken im Export</h3>
        ${(p.luecken || []).length ? `<table><tr><th>Konto</th><th>Zwischen</th><th class="z">fehlt</th></tr>${p.luecken.map((l) => `<tr><td>${esc(l.konto)}</td><td>${datum(l.nach)} – ${datum(l.bis)}</td><td class="z">${eurVz(l.differenz)}</td></tr>`).join("")}</table>` : `<div class="leer">Die Kontostände passen lückenlos zu den Buchungen.</div>`}
        ${(p.ohne_kontostand || []).length ? `<div class="klein">Ohne Kontostand im Export (nicht prüfbar): ${p.ohne_kontostand.map(esc).join(", ")}</div>` : ""}
        <h3><ha-icon icon="mdi:compare-horizontal"></ha-icon>Abgleich mit Finanzguru</h3>
        <div class="box klein">${ab.beide || 0} Verträge erkennen beide. ${(ab.nur_pebs || []).length} nur peBs, ${(ab.nur_finanzguru || []).length} nur Finanzguru.</div>
        ${(ab.nur_pebs || []).length ? `<div class="klein"><b>Nur von peBs erkannt:</b> ${ab.nur_pebs.map((v) => `${esc(v.name)} (${eur(v.betrag)} ${esc(v.zyklus)})`).join(", ")}</div>` : ""}
        ${(ab.nur_finanzguru || []).length ? `<div class="klein"><b>Nur Finanzguru:</b> ${ab.nur_finanzguru.map((v) => `${esc(v.name)} (${eur(v.betrag)} ${esc(v.zyklus)})`).join(", ")}</div>` : ""}
        ${this._zweckAbschnitt(p.zweck)}
        ${this._paypalPaare(p.paypal_paare)}
        <h3><ha-icon icon="mdi:cash-refund"></ha-icon>Erstattungen und Gutschriften (12 Monate)</h3>${erst || `<div class="leer">Keine</div>`}
        <h3><ha-icon icon="mdi:tag-multiple-outline"></ha-icon>Kategorien</h3>
        <div class="klein">Herkunft der Kategorien: ${quellen || "–"}${p.entfernt ? ` · ${p.entfernt} Buchungen von Finanzguru ersetzt` : ""}</div>
        ${regeln ? `<div style="margin-top:6px"><b class="klein">Eigene Regeln</b>${regeln}</div>` : `<div class="klein">Eigene Regeln entstehen beim Ändern einer Kategorie in der Buchungsliste („als Regel“).</div>`}
        <h3><ha-icon icon="mdi:rename-box"></ha-icon>Eigene Namen<span class="r">${(d.anpassungen?.namen || []).length || ""}</span></h3>
        ${namen || `<div class="klein">Namen für alle Buchungen einer Gegenpartei entstehen in der Buchungsliste: Buchung antippen, „Name (Überschrift)“ ändern und „Name für alle Buchungen von …“ anhaken. Namen einzelner Buchungen stehen nur dort.</div>`}`;
    }

    // Tab „Prüfungen“ (ab 1.43): Haben alle Buchungen einen wirklichen Zweck? Die unklaren je Empfänger (zweck.uebersicht)
    _zweckAbschnitt(x) {
      if (!x?.gesamt) return "";
      const a = x.arten || {};
      const klar = (a.beleg || 0) + (a.bank || 0) + (a.name || 0) + (a.vertrag || 0) + (a.notiz || 0);
      const auf = this._offen.has("pr:zweck");
      const zeilen = (x.gruppen || []).map((g, i) => `<div class="zeile klickbar" data-aktion="zweckzeigen|${i}"><div><div class="n">${esc(g.name)}</div><div class="u">${g.anzahl === 1 ? `eine Buchung am ${datum(g.von)}` : `${zahlF(g.anzahl)} Buchungen · ${datum(g.von)} – ${datum(g.bis)}`}</div></div><div class="b">${eur(g.summe, 2)}</div></div>`).join("");
      return `<h3><ha-icon icon="mdi:help-circle-outline"></ha-icon>Wofür waren die Buchungen?<span class="r">${zahlF(x.unklar)} unklar</span></h3>
        <div class="box klein">Von ${zahlF(x.gesamt)} Buchungen steht bei ${zahlF(klar)} der Zweck da (Bank, Beleg, Vertrag, Name oder deine Notiz). Bei ${zahlF(a.kategorie || 0)} nennt die Bank nur den Laden – dort steht die Kategorie, z. B. „Lebensmittel“.${a.umbuchung ? ` ${zahlF(a.umbuchung)} sind Umbuchungen.` : ""} <b>${zahlF(x.unklar)} bleiben unklar</b>, ${zahlF(x.unklar_12m)} davon seit ${datum(x.ab_12m)}. Weißt du es, trag es bei der Buchung unter „Notiz“ ein.
          <div class="knoepfe"><button data-aktion="zweckzeigen|12m">Unklare der letzten 12 Monate</button><button data-aktion="zweckzeigen|alle">Alle unklaren</button>${zeilen ? `<button data-aktion="umschalten|pr:zweck">${auf ? "Empfänger zuklappen" : "Nach Empfänger"}</button>` : ""}</div></div>
        ${auf ? `${zeilen}${x.gruppen_mehr ? `<div class="klein">… und ${zahlF(x.gruppen_mehr)} weitere Empfänger</div>` : ""}` : ""}`;
    }

    _a_zweckzeigen(was) {
      const x = this._d?.pruefungen?.zweck || {};
      const g = (x.gruppen || [])[Number(was)];
      if (g) this._zuBuchungen({ zweck: "unklar", zeitraum: "eigen", von: g.von, bis: g.bis, empfaenger: g.name });
      else this._zuBuchungen({ zweck: "unklar", zeitraum: was === "alle" ? "alle" : "12m" });
    }

    // Tab „Prüfungen“ (ab 1.20): Abbuchungen bei Karte oder Bank, die zu einer Zahlung im PayPal-Konto gehören
    _paypalPaare(x) {
      if (!x || !(x.finanzguru || x.erkannt || x.eigen || x.ausgabe || x.bleibt || (x.fremd || []).length)) return "";
      const erkannt = x.erkannt
        ? `${zahlF(x.erkannt)} weitere hat die Integration selbst erkannt (zusammen ${eur(x.summe_erkannt, 2)}) – sie zählten vorher doppelt und gelten jetzt als Umbuchung. <a href="#" data-aktion="paarezeigen">Diese zeigen</a>`
        : "Weitere, die doppelt zählen würden, gibt es nicht.";
      // ab 1.29: Abbuchungen ohne Zahlung im PayPal-Konto (paare.ausgaben_ohne_zahlung)
      const g = x.bleibt_gruende || {};
      const gruende = [g.paypal ? `${zahlF(g.paypal)}× ohne Händler bzw. PayPal selbst (Raten, „Später bezahlen“, Geld an Personen)` : "", g.zahlung ? `${zahlF(g.zahlung)}× mit passender Zahlung im PayPal-Konto` : ""].filter(Boolean).join(", ");
      const eine = x.ausgabe === 1;
      const ohne = x.ausgabe || x.bleibt
        ? `<br><br>${x.ausgabe ? `${eine ? "Eine Abbuchung führt" : `${zahlF(x.ausgabe)} Abbuchungen führt`} Finanzguru als Umbuchung, im PayPal-Konto fehlt aber die Zahlung an den Händler (dort steht nur die automatische Aufladung). ${eine ? "Sie zählt" : "Sie zählen"} deshalb als Ausgabe (${eine ? "" : "zusammen "}${eur(x.summe_ausgabe, 2)}). <a href="#" data-aktion="paypalzeigen|ausgabe">${eine ? "Zeigen" : "Diese zeigen"}</a>` : ""}${x.ausgabe && x.bleibt ? "<br>" : ""}${x.bleibt ? `${x.bleibt === 1 ? "Eine Abbuchung" : `${zahlF(x.bleibt)} Abbuchungen`} ohne Zahlung an einen Händler ${x.bleibt === 1 ? "bleibt" : "bleiben"} Umbuchung (${x.bleibt === 1 ? "" : "zusammen "}${eur(x.summe_bleibt, 2)}${gruende ? `: ${gruende}` : ""}). <a href="#" data-aktion="paypalzeigen|bleibt">${x.bleibt === 1 ? "Zeigen" : "Diese zeigen"}</a>` : ""}`
        : "";
      return `<h3><ha-icon icon="mdi:swap-horizontal"></ha-icon>PayPal: Zahlung und Abbuchung</h3>
        <div class="box klein">${zahlF(x.finanzguru || 0)} Abbuchungen bei Karte oder Bank gehören zu einer Zahlung im PayPal-Konto und sind schon von Finanzguru als Umbuchung markiert. ${erkannt}${x.eigen ? `<br>${zahlF(x.eigen)} hast du selbst eingeordnet.` : ""}${ohne}</div>${this._paypalFremd(x.fremd || [])}`;
    }

    // ab 1.38: andere PayPal-Konten, die von den eigenen Bankkonten abbuchen – je Mandat mit Namen (Dienst paypal_konto)
    _paypalFremd(liste) {
      if (!liste.length) return "";
      const zeilen = liste.map((f, i) => `<div class="zeile wgzeile"><div><div class="n">${esc(f.name || "Anderes PayPal-Konto")}</div><div class="u">${f.anzahl === 1 ? "eine Abbuchung" : `${zahlF(f.anzahl)} Abbuchungen`} bei ${esc(f.konto)} · ${eur(f.summe, 2)} · ${datum(f.von)} – ${datum(f.bis)}</div>${(f.haendler || []).length ? `<div class="u">z. B. ${esc(f.haendler.join(", "))}</div>` : ""}${f.umbuchung ? `<div class="u">${zahlF(f.umbuchung)} davon hast du als Umbuchung festgelegt, sie zählen nicht als Ausgabe: ${eur(f.summe_umbuchung, 2)}</div>` : ""}<div class="u">Mandat ${esc(f.mandat)} · <a href="#" data-aktion="fremdzeigen|${i}">Diese zeigen</a></div></div>
          <div class="wgfeld"><input name="ppname" maxlength="40" value="${esc(f.name || "")}" placeholder="Name, z. B. des Partners" aria-label="Name des PayPal-Kontos"><button class="k" data-aktion="fremdname|${i}">Speichern</button></div></div>`).join("");
      return `<div class="box"><div class="klein"><b>Andere PayPal-Konten</b> – sie buchen auch von deinen Bankkonten ab, sind aber nicht das PayPal-Konto aus deinem Export (erkannt am SEPA-Mandat). Finanzguru schreibt sie trotzdem deinem zu.</div>${zeilen}</div>`;
    }

    _a_fremdzeigen(i) {
      const f = (this._d?.pruefungen?.paypal_paare?.fremd || [])[Number(i)];
      if (f) this._zuBuchungen({ ids: f.ids || [], hinweis: `PayPal: ${f.name || "anderes PayPal-Konto"}`, zeitraum: "alle" });
    }

    async _a_fremdname(i, _x, knopf) {
      const f = (this._d?.pruefungen?.paypal_paare?.fremd || [])[Number(i)];
      if (!f) return;
      const name = (knopf.closest(".wgfeld").querySelector('[name="ppname"]').value || "").trim();
      await this._sp.speichern(knopf, async () => {
        try {
          await this._dienst("paypal_konto", { mandat: f.mandat, name });
          this._meldung(name ? `Das PayPal-Konto heißt jetzt „${name}“.` : "Name entfernt.");
          await this._laden();
        } catch (e) {
          this._meldung(`Speichern fehlgeschlagen: ${e.message || e}`);
          throw e;
        }
      });
    }

    _a_paarezeigen() {
      const ids = this._d?.pruefungen?.paypal_paare?.erkannt_ids || [];
      this._zuBuchungen({ ids, hinweis: "PayPal: als Umbuchung erkannt", zeitraum: "alle" });
    }

    _a_paypalzeigen(art) {
      const x = this._d?.pruefungen?.paypal_paare || {};
      const ausgabe = art === "ausgabe";
      this._zuBuchungen({ ids: (ausgabe ? x.ausgabe_ids : x.bleibt_ids) || [], hinweis: ausgabe ? "PayPal: Zahlung im PayPal-Konto fehlt" : "PayPal: bleibt Umbuchung", zeitraum: "alle" });
    }

    // Weitergeben: steuerlich interessante Zahlungen einer Art und eines Jahres (z. B. für die Steuererklärung)
    _steuerWg(j, a, quelle) {
      const name = STEUER_NAMEN[a.art] || a.art;
      const zahlen = [`${a.anzahl} Zahlungen, zusammen ${eur(a.summe)}`, ok(a.max_ermaessigung) ? `bis ${eur(a.max_ermaessigung)} Steuerermäßigung möglich` : "",
        ok(a.sonderausgaben) ? `${eur(a.sonderausgaben)} als Sonderausgaben` : "", ok(a.bis_300) ? `${a.bis_300}× bis 300 €, ${a.ueber_300}× darüber` : ""].filter(Boolean).join(" · ");
      const posten = (a.posten || []).map((p) => `• ${datum(p.datum)} ${p.name}${p.zweck ? ` (${p.zweck})` : ""}: ${eur(p.betrag)}`);
      if (a.anzahl > (a.posten || []).length) posten.push(`… und ${a.anzahl - (a.posten || []).length} weitere`);
      const text = [zahlen, a.text, quelle ? `Quelle: ${quelle.titel}${quelle.url ? ` – ${quelle.url}` : ""}${quelle.stand ? ` (Stand ${quelle.stand})` : ""}` : "", posten.length ? `Zahlungen:\n${posten.join("\n")}` : ""]
        .filter(Boolean).join("\n\n");
      return PebsWeitergeben.knoepfe(this, { id: `steuer:${j.jahr}:${a.art}`, titel: `Steuererklärung ${j.jahr}: ${name}`, text, quelle: HERKUNFT, tags: ["Finanzen", "Steuern"] });
    }

    _tab_steuer() {
      const d = this._d;
      const jahre = d.steuer || [];
      if (!jahre.length) return `<div class="leer">Keine steuerlich interessanten Zahlungen gefunden.</div>`;
      const q = d.quellen || {};
      return `<div class="box klein">Zahlungen, die in der Steuererklärung eine Rolle spielen können – erkannt an Empfänger und Verwendungszweck. Das Finanzamt entscheidet im Einzelfall; Rechnungen aufheben. Keine Steuerberatung.</div>
        ${jahre.map((j) => `<h3><ha-icon icon="mdi:calendar"></ha-icon>${j.jahr}${j.laufend ? " (läuft)" : ""}</h3>
          ${j.arten.map((a) => {
            const id = `s:${j.jahr}:${a.art}`;
            const auf = this._offen.has(id);
            const quelle = a.q && q[a.q];
            return `<div class="zeile klickbar" data-aktion="umschalten|${esc(id)}"><div><div class="n">${esc(STEUER_NAMEN[a.art] || a.art)}</div><div class="u">${a.anzahl} Zahlungen${ok(a.max_ermaessigung) ? ` · bis ${eur(a.max_ermaessigung)} Steuerermäßigung möglich` : ""}${ok(a.sonderausgaben) ? ` · ${eur(a.sonderausgaben)} als Sonderausgaben` : ""}${ok(a.bis_300) ? ` · ${a.bis_300}× bis 300 €, ${a.ueber_300}× darüber` : ""}</div></div><div class="b">${eur(a.summe)}</div>
              ${auf ? `<div class="det" data-aktion="nichts"><div>${esc(a.text || "")}</div>${quelle ? `<div class="klein">Quelle: ${quelle.url ? `<a href="${esc(quelle.url)}" target="_blank" rel="noreferrer">${esc(quelle.titel)}</a>` : esc(quelle.titel)} (${esc(quelle.stand)})</div>` : ""}${this._steuerWg(j, a, quelle)}
                <table>${a.posten.map((p) => `<tr><td>${datum(p.datum)}</td><td>${esc(p.name)}<div class="klein">${esc(p.zweck)}</div></td><td class="z">${eur(p.betrag)}</td></tr>`).join("")}</table>
                ${a.anzahl > a.posten.length ? `<div class="klein">… und ${a.anzahl - a.posten.length} weitere</div>` : ""}
                ${!["versicherung", "kontofuehrung"].includes(a.art) ? `<div class="knoepfe"><button data-aktion="filtersteuer|${esc(a.art)}|${j.jahr}">Alle Buchungen</button></div>` : ""}</div>` : ""}</div>`;
          }).join("")}`).join("")}`;
    }

    // PayPal-Belege aus dem Postfach (ab 1.40): Stand des Abrufs, Knöpfe, was ohne Beleg bleibt
    _paypalBox() {
      const g = this._d?.paypal;
      if (!g) return "";
      const a = g.abruf || {};
      const auf = this._offen.has("imp:paypal");
      const stand = a.laeuft ? "Abruf läuft …" : a.zeit ? `geholt ${zeit(a.zeit)}` : a.verfuegbar ? "noch nicht geholt" : "";
      const kopf = `<div class="zeile klickbar" data-aktion="umschalten|imp:paypal"><div><div class="n"><ha-icon icon="mdi:email-check-outline"></ha-icon> PayPal-Belege aus dem Postfach${a.fehler ? ` <span class="marke rot">Fehler</span>` : ""}</div><div class="u">${zahlF(g.zahlungen_mit || 0)} von ${zahlF(g.zahlungen || 0)} Zahlungen im PayPal-Konto mit Beleg${g.ohne ? ` · ${zahlF(g.ohne)} Abbuchungen ungeklärt` : ""}${stand ? ` · ${esc(stand)}` : ""}</div></div><div><ha-icon icon="mdi:chevron-${auf ? "up" : "down"}"></ha-icon></div>`;
      if (!auf) return `<div class="box bestellbox">${kopf}</div></div>`;
      const aus = a.verfuegbar ? "" : "disabled";
      const andere = g.fremde
        ? `<div class="klein"><b>Anderes PayPal-Konto:</b> ${zahlF(g.fremde)} Abbuchungen laufen über ein anderes PayPal-Konto, ${zahlF(g.fremde_mit || 0)} davon haben einen Beleg${(g.andere_inhaber || []).length ? ` (Belege von ${esc(g.andere_inhaber.join(", "))})` : ""}. Die Mails dazu gehen an das Postfach des anderen Kontos. Leitet es Mails von service@paypal.de automatisch an dein Postfach weiter (Filter im Mailkonto, der Absender muss gleich bleiben), kommen die Belege auch hier an.</div>`
        : "";
      return `<div class="box bestellbox">${kopf}
        <div class="det" data-aktion="nichts">
          ${a.verfuegbar ? "" : `<div class="klein minus">Der peBs Assistent mit E-Mail-Postfach ist nicht eingerichtet – nur über ihn kommen neue Belege. Es gelten die bisher geholten.</div>`}
          ${a.fehler ? `<div class="klein minus">Letzter Abruf fehlgeschlagen: ${esc(a.fehler)}</div>` : ""}
          <div class="klein">PayPal-Aktivitäten lassen sich bei Privatkonten nicht automatisch abfragen. Zu fast jeder Zahlung schickt PayPal aber eine Mail – die liest diese Integration über den peBs Assistenten (nur lesend) und ordnet sie den Buchungen zu. ${zahlF(a.gelesen || 0)} Mails gelesen, daraus ${zahlF(a.belege || 0)} Belege${g.ab ? ` ab ${datum(g.ab)}` : ""}. Neue holt sie etwa alle ${a.intervall_h || 3} Stunden${a.zeit ? `, zuletzt ${zeit(a.zeit)}${a.neu_zuletzt ? ` (${zahlF(a.neu_zuletzt)} neu)` : ""}` : ""}. Was du bei Google gekauft hast, kommt weiter aus den Google-Belegen.</div>
          <div class="knoepfe"><button class="k haupt" data-aktion="paypalholen" data-pebs-ak data-pebs-ak-text="Wird geholt …|Geholt|Nicht geholt" ${aus}><ha-icon icon="mdi:refresh"></ha-icon> Jetzt holen</button><button data-aktion="paypalholen|neu" data-pebs-ak data-pebs-ak-text="Wird gelesen …|Gelesen|Nicht gelesen" ${aus}><ha-icon icon="mdi:refresh"></ha-icon> Alle neu lesen</button>${(g.mit_ids || []).length ? `<button data-aktion="ppbelege|mit">Mit Beleg zeigen</button>` : ""}${g.ohne ? `<button data-aktion="ppbelege|ohne">${zahlF(g.ohne)} ungeklärte zeigen</button>` : ""}</div>
          ${andere}
        </div></div></div>`;
    }

    _a_ppbelege(art) {
      const g = this._d?.paypal || {};
      this._zuBuchungen({ ids: (art === "mit" ? g.mit_ids : g.ohne_ids) || [], hinweis: art === "mit" ? "Mit PayPal-Beleg" : "PayPal: ohne Händler und ohne Beleg", zeitraum: "alle" });
    }

    async _a_paypalholen(neu, _x, knopf) {
      return PebsAktualisieren.anbinden(this.shadowRoot).aktualisieren(knopf, async () => {
        this._meldung(neu ? "Alle PayPal-Belege werden neu gelesen – das dauert ein paar Minuten …" : "Neue PayPal-Belege werden geholt …");
        try {
          const r = await this._dienst("paypal_holen", { warten: true, neu: !!neu });
          if (r && r.ok === false) throw new Error(r.fehler || "nicht geholt");
          this._meldung(r?.im_hintergrund ? "Der Abruf läuft im Hintergrund weiter – die Karte zeigt das Ergebnis, sobald er fertig ist." : `${zahlF(r?.gelesen_jetzt || 0)} Mails gelesen, ${zahlF(r?.neu || 0)} neue Belege.`);
          await this._laden();
          return true;
        } catch (e) {
          this._meldung(`Abruf fehlgeschlagen: ${e.message || e}`);
          return String(e.message || e);
        }
      });
    }

    // Google-Belege aus dem Postfach: Stand des Abrufs, Knöpfe, wofür Google Geld bekam, Belege ohne Buchung
    _googleBox() {
      const g = this._d?.google;
      if (!g) return "";
      const a = g.abruf || {};
      const auf = this._offen.has("imp:google");
      const play = a.quelle === "google_play"; // Belege von peBs Google Play (ab 1.19) statt selbst aus dem Postfach
      const stand = a.laeuft ? "Abruf läuft …" : a.zeit ? `${play ? "übernommen" : "geholt"} ${zeit(a.zeit)}` : a.verfuegbar ? "noch nicht geholt" : "";
      const kopf = `<div class="zeile klickbar" id="google-abschnitt" data-aktion="umschalten|imp:google"><div><div class="n"><ha-icon icon="mdi:google-play"></ha-icon> ${play ? "Google-Belege von peBs Google Play" : "Google-Belege aus dem Postfach"}${a.fehler ? ` <span class="marke rot">Fehler</span>` : ""}</div><div class="u">${zahlF(g.zugeordnet || 0)} von ${zahlF(g.buchungen || 0)} Zahlungen an Google mit Beleg${g.ohne ? ` · ${zahlF(g.ohne)} ohne` : ""}${stand ? ` · ${esc(stand)}` : ""}</div></div><div><ha-icon icon="mdi:chevron-${auf ? "up" : "down"}"></ha-icon></div>`;
      if (!auf) return `<div class="box bestellbox">${kopf}</div></div>`;
      const produkte = (g.produkte || []).map((p) => `<tr class="klickbar" data-aktion="filtersuche|${esc(p.produkt)}"><td><ha-icon icon="${googleSymbol(p)}"></ha-icon> ${esc(p.produkt)}${p.abo ? ` <span class="klein">${esc(RHYTHMUS[p.abo] || p.abo)}</span>` : ""}${p.artikel > 1 ? ` <span class="klein">· ${zahlF(p.artikel)} verschiedene Artikel</span>` : ""}</td><td class="z">${zahlF(p.anzahl)}</td><td class="z">${eur(p.summe, 2)}</td><td class="z">${datum(p.letzte)}</td></tr>`).join("");
      const frei = (g.ohne_buchung_liste || []).map((x) => `<tr><td>${datum(x.datum)}</td><td>${esc(x.produkt)}<div class="klein">${esc([x.zahlung, x.nr || x.code].filter(Boolean).join(" · "))}</div></td><td class="z">${eur(x.betrag, 2)}</td></tr>`).join("");
      const aus = a.verfuegbar ? "" : "disabled";
      return `<div class="box bestellbox">${kopf}
        <div class="det" data-aktion="nichts">
          ${a.verfuegbar ? "" : `<div class="klein minus">Weder peBs Google Play noch der peBs Assistent mit E-Mail-Postfach ist eingerichtet – nur über sie kommen neue Belege. Es gelten die bisher geholten.</div>`}
          ${a.fehler ? `<div class="klein minus">Letzter Abruf fehlgeschlagen: ${esc(a.fehler)}</div>` : ""}
          ${play
            ? `<div class="klein">Bei Zahlungen an Google steht im Kontoauszug kein Produkt. Die Belege kommen von <b>peBs Google Play</b>: Sie liest alle Mails von Google Play und die PayPal-Belege zu Zahlungen an Google aus deinem Postfach; hier werden sie den Buchungen zugeordnet. ${zahlF(g.belege || 0)} Belege (${zahlF(g.play || 0)} von Google Play, ${zahlF(g.paypal || 0)} nur von PayPal)${g.umbuchungen ? `; dazu tragen ${zahlF(g.umbuchungen)} Umbuchungen derselben Zahlungen (Bank, Karte) den Beleg` : ""}. Neue kommen, sobald peBs Google Play sie geholt hat${a.play_stand ? ` (dort zuletzt ${zeit(a.play_stand)})` : ""}${a.zeit ? `; hier übernommen ${zeit(a.zeit)}${a.neu_zuletzt ? ` (${zahlF(a.neu_zuletzt)} neu)` : ""}` : ""}. Alle Käufe und Abos mit Status, Probeabos und Kündigungen zeigt die Karte von peBs Google Play.</div>`
            : `<div class="klein">Bei Zahlungen an Google steht im Kontoauszug kein Produkt. Deshalb liest diese Integration über den peBs Assistenten die Belege von Google Play und die PayPal-Belege zu Zahlungen an Google aus deinem Postfach – nur lesend und nur diese Absender – und ordnet sie den Buchungen zu. ${zahlF(a.gelesen || 0)} Mails gelesen, daraus ${zahlF(g.belege || 0)} Belege (${zahlF(g.play || 0)} von Google Play, ${zahlF(g.paypal || 0)} nur von PayPal)${g.umbuchungen ? `; dazu tragen ${zahlF(g.umbuchungen)} Umbuchungen derselben Zahlungen (Bank, Karte) den Beleg` : ""}. Neue holt sie alle ${a.intervall_h || 3} Stunden${a.zeit ? `, zuletzt ${zeit(a.zeit)}${a.neu_zuletzt ? ` (${zahlF(a.neu_zuletzt)} neu)` : ""}` : ""}. Mit <b>peBs Google Play</b> kommen die Belege von dort – dazu alle Abos mit Status, Probeabos und Kündigungen.</div>`}
          <div class="knoepfe"><button class="k haupt" data-aktion="googleholen" data-pebs-ak data-pebs-ak-text="Wird geholt …|Geholt|Nicht geholt" ${aus}><ha-icon icon="mdi:refresh"></ha-icon> Jetzt holen</button>${play ? "" : `<button data-aktion="googleholen|neu" data-pebs-ak data-pebs-ak-text="Wird gelesen …|Gelesen|Nicht gelesen" ${aus}><ha-icon icon="mdi:refresh"></ha-icon> Alle neu lesen</button>`}<button data-aktion="filterbestellung|google|alle">Zahlungen mit Beleg zeigen</button>${g.ohne ? `<button data-aktion="filterbestellung|google_ohne|alle">${zahlF(g.ohne)} ohne Beleg zeigen</button>` : ""}</div>
          ${produkte ? `<h4>Wofür Google Geld bekam</h4><table class="googletab"><tr><th>Produkt</th><th class="z">Zahlungen</th><th class="z">Summe</th><th class="z">zuletzt</th></tr>${produkte}</table><div class="klein">Antippen zeigt die Buchungen dazu. Abos sind in den Verträgen je Produkt getrennt („… (Google Play)“ bzw. „… (Google)“).</div>` : ""}
          ${frei ? `<h4>Belege ohne Buchung${g.ohne_buchung > 12 ? ` (die neuesten 12 von ${zahlF(g.ohne_buchung)})` : ""}</h4><div class="klein">Zahlungen, die in keinem Konto aus Finanzguru stehen – etwa mit einer Karte, deren Konto nicht in Finanzguru ist, oder ganz mit Play-Guthaben bezahlt.</div><table class="googletab">${frei}</table>` : ""}
          <h4>Selbst nachsehen</h4>
          <div class="klein googlelinks">${linkListe([...googleLinks(null, { konto: "PayPal" }), ["YouTube: Käufe und Mitgliedschaften", "https://www.youtube.com/paid_memberships"]])}</div>
        </div></div></div>`;
    }

    _tab_import() {
      const d = this._d;
      const st = d.status || {};
      const eingang = d.ablage?.eingang;
      const importe = d.importe || [];
      return `
        ${this._ablageBox()}
        <div class="box">
          <b>So kommt ein neuer Export hinein</b>
          <ol class="klein" style="margin:6px 0 0 18px;padding:0">
            <li>Finanzguru-App öffnen → Startseite → Benutzer-Symbol oben rechts → <b>„Buchungen exportieren“</b> (braucht Finanzguru PLUS).</li>
            ${eingang
              ? `<li>Die Excel-Datei in den Eingang <b>„${esc(eingang.text.split(" › ").pop())}“</b> speichern (z. B. über die Synology-Drive-App: Teilen → Drive). Den Namen nicht ändern.</li>
            <li>peBs Assistent erkennt den Export nach etwa ${eingang.ruhe_min || 5} Minuten, legt ihn in den Finanzguru-Ordner und lässt ihn hier sofort einlesen – übernommen werden nur neue Buchungen (ohne Doppelte), dauerhaft, auch wenn ein späterer Export kürzer ist. Im Assistenten steht am Dokument, wie viele neu waren.</li>`
              : `<li>Die Excel-Datei in den Ordner oben speichern (z. B. über die Synology-Drive-App: Teilen → Drive). Den Namen nicht ändern – ältere Exporte dürfen liegen bleiben.</li>
            <li>Home Assistant prüft den Ordner alle ${d.ablage?.intervall || 30} Minuten, übernimmt nur neue Buchungen (ohne Doppelte) und speichert sie dauerhaft – auch wenn ein späterer Export kürzer ist.</li>`}
          </ol>
        </div>
        <div class="knoepfe"><button class="k haupt" data-aktion="pruefen" data-pebs-ak data-pebs-ak-text="Wird geprüft …|Geprüft|Nicht geprüft"><ha-icon icon="mdi:refresh"></ha-icon> Jetzt prüfen</button><button data-aktion="pruefen|neu" data-pebs-ak data-pebs-ak-text="Wird eingelesen …|Eingelesen|Nicht eingelesen"><ha-icon icon="mdi:refresh"></ha-icon> Alle Exporte neu einlesen</button></div>
        ${this._paypalBox()}
        ${this._googleBox()}
        <h3><ha-icon icon="mdi:information-outline"></ha-icon>Status</h3>
        <table>
          <tr><td>Zustand</td><td>${esc(st.zustand || "–")}</td></tr>
          <tr><td>Letzte Prüfung</td><td>${zeit(st.letzte_pruefung)}</td></tr>
          <tr><td>Letzter Import</td><td>${zeit(st.letzter_import)}</td></tr>
          <tr><td>Ordner</td><td>${(st.ordner || []).map(esc).join("<br>") || "–"}</td></tr>
          <tr><td>Dateien im Ordner</td><td>${(st.dateien || []).map((x) => `${esc(x.name)} <span class="klein">(${zahlF(x.groesse / 1024)} KB)</span>`).join("<br>") || "–"}</td></tr>
          ${(st.meldungen || []).length ? `<tr><td>Meldungen</td><td class="minus">${st.meldungen.map(esc).join("<br>")}</td></tr>` : ""}
        </table>
        <h3><ha-icon icon="mdi:history"></ha-icon>Importe</h3>
        ${importe.length ? `<table><tr><th>Zeit</th><th>Datei</th><th class="z">neu</th><th class="z">geändert</th><th class="z">gesamt</th></tr>${importe.map((i) => `<tr><td>${zeit(i.zeit)}</td><td>${esc(i.datei)}<div class="klein">${datum(i.von)} – ${datum(i.bis)} · ${(i.konten || []).length} Konten</div></td><td class="z">${zahlF(i.neu)}</td><td class="z">${zahlF(i.geaendert)}</td><td class="z">${zahlF(i.gesamt)}</td></tr>`).join("")}</table>` : `<div class="leer">Noch kein Import</div>`}
        <div class="klein" style="margin-top:10px">peBs Kontoauszüge ${VERSION} · Die Buchungen bleiben in Home Assistant gespeichert (nur lokal). IBANs werden nicht übernommen.</div>`;
    }
  }

  customElements.define(TAG, KontoauszuegeKarte);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === TAG)) {
    window.customCards.push({ type: TAG, name: "peBs Kontoauszüge", description: "Buchungen, Verträge, Kategorien, Prüfungen und Prognose aus Finanzguru-Exporten", preview: false, documentationURL: "https://github.com/bryce2071/peBs-kontoauszuege" });
  }
  console.info(`%c PEBS-KONTOAUSZUEGE %c ${VERSION} `, "background:#1565c0;color:#fff;font-weight:700", "background:#ddd;color:#000");
})();
