"""Oberfläche des Bewertungsmodells (Streamlit).

Start: streamlit run app.py
"""
from __future__ import annotations

import io
import json
from dataclasses import asdict, fields, replace

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import importlib
import os

import rechenkern

# Streamlit Cloud lädt nach einem Update app.py neu, behält aber ein bereits importiertes rechenkern im Speicher.
# Daher neu laden, sobald sich die Datei geändert hat.
_stand = os.path.getmtime(rechenkern.__file__)
if getattr(rechenkern, "_geladen_stand", None) != _stand:
    rechenkern = importlib.reload(rechenkern)
    rechenkern._geladen_stand = _stand

from rechenkern import (RENOVIERUNG_RICHTWERTE, NIVEAU, Eingaben, ampel, berechne, etf_vergleich,
                        kritische_etf_rendite, co2_kosten_auto, ENERGIEKLASSEN, BROWN_KLASSEN,
                        bewirtschaftungskosten, irr, kapitalwert, kritischer_wert,
                        marktpreis_check, renovierungskosten, sensitivitaet,
                        verkaufsjahre, zahlungsreihe_eigenkapital)

st.set_page_config(page_title="Immobilienbewertung – Christian Moser", page_icon="🏠", layout="wide")

# ---------------------------------------------------------------------------
# Formatierung
# ---------------------------------------------------------------------------

def eur(x: float) -> str:
    return f"{x:,.0f} €".replace(",", ".")


def pct(x, d: int = 1) -> str:
    if x is None:
        return "n. a."
    return f"{x * 100:.{d}f} %".replace(".", ",")


def sgn(x: float) -> str:
    return ("+" if x >= 0 else "−") + eur(abs(x))


AMPEL_FARBE = {"grün": "#23733F", "gelb": "#9A6200", "rot": "#B42318"}
AMPEL_HG = {"grün": "#E7F2EA", "gelb": "#FBF3E2", "rot": "#FBEAE8"}

st.markdown("""<style>
.block-container{padding-top:4.5rem}
div[data-testid="stMetricValue"]{font-size:1.6rem}
.ampel{border-radius:14px;padding:18px 22px;margin-bottom:8px}
.ampel h3{margin:0 0 4px 0}
.zusammenfassung{background:#E6F1EE;border-radius:10px;padding:10px 14px;font-size:0.9rem;margin:4px 0 8px 0}
.zusammenfassung div{display:flex;justify-content:space-between;gap:12px}
.hero{border-radius:18px;padding:28px 34px 30px 34px;margin-bottom:14px;min-height:300px;
 background-size:cover;background-position:right 40%;border:1px solid #CFE3DE;
 box-shadow:0 2px 10px rgba(11,94,90,0.10)}
.hero-name{display:flex;align-items:center;gap:18px}
.hero-titel{font-size:2.4rem;line-height:1.15;color:#123B37;margin:22px 0 6px 0;max-width:560px;padding:0}
.hero-text{color:#3E5C58;margin:0;max-width:520px}
@media (max-width:700px){.hero{background-position:70% 40%;padding:20px}.hero-titel{font-size:1.7rem}
 .hero-foto{width:84px!important;height:84px!important}}
[data-testid="stSidebar"]{background:#EEF5F3}
[data-testid="stSidebar"] [data-testid="stExpander"] details{background:#FFFFFF;border-color:#D5E6E1}
[data-testid="stSidebar"] [data-testid="stExpander"] summary p{font-weight:600;color:#0B5E5A}
[data-testid="stMetric"]{background:#F3F8F7;border:1px solid #DCEBE7;border-radius:12px;padding:12px 16px}
[data-testid="stMetricLabel"] p{color:#3E5C58}
.stTabs [data-baseweb="tab"] p{font-weight:600}
.stButton button,.stDownloadButton button,[data-testid="stPopover"] button{border-color:#9CC7BF;color:#0B5E5A}
.stButton button:hover,.stDownloadButton button:hover{background:#E6F1EE;border-color:#0B5E5A}
h1{color:#123B37}
</style>""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Zustand
# ---------------------------------------------------------------------------

def standardwerte() -> dict:
    v = asdict(Eingaben())
    v["renovierung"] = list(v["renovierung"])
    return v


S = st.session_state
if "v" not in S:
    S.v = standardwerte()
    S.objekte = []
    S.angebote = pd.DataFrame(
        {"Preis": pd.Series(dtype=float), "Wohnfläche": pd.Series(dtype=float),
         "Baujahr": pd.Series(dtype=float), "Zimmer": pd.Series(dtype=float),
         "Zustand": pd.Series(dtype=float), "Energie": pd.Series(dtype=float)})

# Nach einem Update des Tools fehlen in einer offenen Sitzung neue Eingabefelder: mit Standardwerten ergänzen,
# unbekannte alte Felder entfernen.
_std = standardwerte()
for _k, _wert in _std.items():
    S.v.setdefault(_k, _wert)
for _k in [k for k in S.v if k not in _std]:
    del S.v[_k]


def widgets_zuruecksetzen():
    for k in list(S.keys()):
        if str(k).startswith("w_"):
            del S[k]


def lade_werte(werte: dict):
    v = standardwerte()
    for k, val in werte.items():
        if k in v:
            v[k] = val
    S.v = v
    widgets_zuruecksetzen()


def eingaben() -> Eingaben:
    v = dict(S.v)
    v["renovierung"] = tuple(v["renovierung"])
    return Eingaben(**v)


# ---------------------------------------------------------------------------
# Eingabe-Bausteine
# ---------------------------------------------------------------------------

def zahl(label, name, *, step=1.0, prozent=False, hilfe="", experte=False, fmt="%.2f", minimum=None):
    if experte and not S.get("experte", False):
        return
    wert = S.v[name]
    if wert is None:
        wert = S.v["sollzins"]
    anzeige = wert * 100 if prozent else wert
    neu = st.number_input(label, value=float(anzeige), step=float(step), format=fmt, help=hilfe,
                          key="w_" + name, min_value=minimum)
    S.v[name] = neu / 100 if prozent else neu


def ganzzahl(label, name, *, hilfe="", experte=False, minimum=0, maximum=None):
    if experte and not S.get("experte", False):
        return
    S.v[name] = int(st.number_input(label, value=int(S.v[name]), step=1, help=hilfe, key="w_" + name,
                                    min_value=minimum, max_value=maximum))


def auswahl(label, name, optionen: dict, *, hilfe="", experte=False):
    if experte and not S.get("experte", False):
        return
    keys = list(optionen)
    S.v[name] = st.selectbox(label, keys, index=keys.index(S.v[name]), format_func=optionen.get,
                             help=hilfe, key="w_" + name)


def zusammenfassung(titel, zeilen):
    html = f"<div class='zusammenfassung'><b>{titel}</b>"
    html += "".join(f"<div><span>{a}</span><b>{b}</b></div>" for a, b in zeilen)
    st.markdown(html + "</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Kopf
# ---------------------------------------------------------------------------

if S.get("meldung"):
    st.toast(S.pop("meldung"), icon="✅")

def foto_html() -> str:
    import base64
    from pathlib import Path
    pfad = Path(__file__).parent / "assets" / "christian_moser.jpg"
    if not pfad.exists():
        return ""
    b64 = base64.b64encode(pfad.read_bytes()).decode()
    return (f"<img class='hero-foto' src='data:image/jpeg;base64,{b64}' alt='Christian Moser' "
            "style='width:124px;height:124px;border-radius:50%;object-fit:cover;border:3px solid #FFFFFF;box-shadow:0 1px 4px rgba(11,94,90,0.25)'>")


@st.cache_data
def hintergrund_b64() -> str:
    import base64
    from pathlib import Path
    pfad = Path(__file__).parent / "assets" / "hintergrund.jpg"
    return base64.b64encode(pfad.read_bytes()).decode() if pfad.exists() else ""


bg = hintergrund_b64()
if bg:
    st.markdown(f"""<style>
.hero{{background-image:linear-gradient(90deg, rgba(248,251,250,0.97) 0%, rgba(248,251,250,0.92) 34%,
 rgba(248,251,250,0.55) 58%, rgba(248,251,250,0.0) 82%), url('data:image/jpeg;base64,{bg}')}}
@media (max-width:700px){{.hero{{background-image:linear-gradient(180deg, rgba(248,251,250,0.90) 0%,
 rgba(248,251,250,0.86) 70%, rgba(248,251,250,0.55) 100%), url('data:image/jpeg;base64,{bg}')}}}}
</style>""", unsafe_allow_html=True)
st.markdown(
    "<div class='hero'>"
    "<div class='hero-name'>" + foto_html() +
    "<div><div style='font-size:0.85rem;letter-spacing:0.08em;color:#4A5A57'>IHRE IMMOBILIENBEWERTUNG</div>"
    "<div style='font-size:1.6rem;font-weight:700;color:#0B5E5A'>Christian Moser</div></div></div>"
    "<h1 class='hero-titel'>Lohnt sich diese Wohnung als Kapitalanlage?</h1>"
    "<p class='hero-text'>" + (
        "Die fünf Eingabeschritte in der Seitenleiste ausfüllen – das Ergebnis erscheint sofort darunter."
        if S.get("gestartet") else
        "Bewerten Sie eine Eigentumswohnung in wenigen Minuten – mit vollständigem Finanzplan, Steuern und "
        "einem klaren Urteil.") + "</p>"
    "</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Startseite (bis „Jetzt bewerten“ geklickt wird)
# ---------------------------------------------------------------------------

if not S.get("gestartet"):
    st.markdown("""<style>
[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="stExpandSidebarButton"]{display:none}
.stButton button[kind="primary"]{color:#FFFFFF!important;background:#0B5E5A;border-color:#0B5E5A;font-size:1.05rem;font-weight:600;min-height:52px}
.stButton button[kind="primary"]:hover{background:#084A47!important;color:#FFFFFF!important}
.start-raster{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;align-items:stretch}
@media (max-width:700px){.start-raster{grid-template-columns:1fr}}
.start-karte{background:#F3F8F7;border:1px solid #DCEBE7;border-radius:14px;padding:18px 20px}
.start-karte .nr{display:inline-flex;width:30px;height:30px;border-radius:50%;background:#0B5E5A;color:#fff;
 align-items:center;justify-content:center;font-weight:700;margin-bottom:8px}
.start-karte h4{margin:0 0 6px 0;color:#123B37;padding:0}
.start-karte p{margin:0;color:#3E5C58;font-size:0.95rem}
</style>""", unsafe_allow_html=True)
    _, mitte, _ = st.columns([1, 2, 1])
    if mitte.button("Jetzt deine Immobilie bewerten", type="primary", width="stretch"):
        S.gestartet = True
        S.meldung = ("Tragen Sie in der Seitenleiste die Werte Ihrer Wohnung ein (auf dem Handy über » oben links). "
                     "Vorbelegt ist eine Beispielwohnung.")
        st.rerun()
    mitte.caption("Die Bewertung ersetzt keine Anlage- oder Steuerberatung. Ihre Eingaben werden nicht gespeichert.")
    st.write("")
    karten = [
        ("1", "Inserat eintragen", "Kaufpreis, Wohnfläche, Miete und Hausgeld aus dem Inserat übernehmen. "
                                   "Alles Weitere ist mit begründeten Standardwerten vorbelegt."),
        ("2", "Ergebnis ablesen", "Ampel, Endvermögen im Vergleich zu einer sicheren Geldanlage, Rendite und "
                                  "monatliche Belastung – auf einen Blick."),
        ("3", "Risiken prüfen", "Welche Annahme entscheidet? Ab wann lohnt sich der Kauf? Ist der Preis "
                                "marktgerecht? Alles in eigenen Reitern."),
    ]
    st.markdown("<div class='start-raster'>" + "".join(
        f"<div class='start-karte'><span class='nr'>{nr}</span><h4>{titel}</h4><p>{text}</p></div>"
        for nr, titel, text in karten) + "</div>", unsafe_allow_html=True)
    st.stop()

kopf_l, kopf_r = st.columns([1, 3])
with kopf_l:
    st.toggle("Expertenmodus", key="experte",
              help="Zeigt zusätzliche Annahmen. Im Basismodus gelten begründete Standardwerte.")
with kopf_r:
    c2, c3, c4 = st.columns(3)
    if c2.button("Beispielobjekt laden", width="stretch",
                 help="Setzt alle Eingaben auf das Beispielobjekt aus Kapitel 3 zurück "
                      "(300.000 €, 75 m², 12.000 € Miete, 450 € Hausgeld)."):
        lade_werte(standardwerte())
        S.meldung = "Beispielobjekt geladen: alle Eingaben auf die Werte aus Kapitel 3 zurückgesetzt."
        st.rerun()
    c3.download_button("Eingaben speichern", json.dumps(S.v, ensure_ascii=False, indent=2),
                       file_name="objekt.json", mime="application/json", width="stretch")
    with c4.popover("Eingaben laden", width="stretch"):
        datei = st.file_uploader("Gespeicherte Datei (.json)", type="json")
        if datei is not None and st.button("Übernehmen"):
            lade_werte(json.load(datei))
            S.meldung = "Gespeicherte Eingaben geladen."
            st.rerun()

# ---------------------------------------------------------------------------
# Seitenleiste: Eingabe in fünf Schritten
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("Eingaben")
    st.caption("Fünf Schritte. Das ⓘ an jedem Feld erklärt die Größe und nennt die Quelle.")

    with st.expander("1 · Objekt", expanded=True):
        zahl("Kaufpreis (€)", "kaufpreis", step=1000, fmt="%.0f", minimum=0.0,
             hilfe="Vereinbarter Kaufpreis laut Exposé bzw. Angebot.")
        zahl("Wohnfläche (m²)", "wohnflaeche", step=1, fmt="%.0f", minimum=1.0,
             hilfe="Wohnfläche nach WoFlV. Wird für Instandhaltung, Renovierung und Marktpreis-Check gebraucht.")
        zahl("Kaltmiete pro Jahr (€)", "jahreskaltmiete", step=100, fmt="%.0f", minimum=0.0,
             hilfe="Nettokaltmiete pro Jahr (Monatsmiete × 12), ohne Nebenkosten.")
        ganzzahl("Baujahr", "baujahr", minimum=1800, maximum=2030,
                 hilfe="Bestimmt den AfA-Satz: vor 1925 2,5 %, 1925–2022 2 %, ab 2023 3 % (§ 7 Abs. 4 EStG).")
        zahl("Grunderwerbsteuer (%)", "grunderwerbsteuer", step=0.5, prozent=True, fmt="%.2f",
             hilfe="Je nach Bundesland 3,5–6,5 % (Baden-Württemberg 5,0 %).")
        zahl("Maklerprovision (%)", "makler", step=0.01, prozent=True,
             hilfe="Käuferanteil 0–3,57 % inkl. USt.")
        zahl("Notar und Grundbuch (%)", "notar", step=0.1, prozent=True, experte=True,
             hilfe="Üblich 1,5–2,5 % des Kaufpreises.")
        st.markdown("**Hausgeld**")
        zahl("Hausgeld pro Monat laut Inserat (€)", "hausgeld_monat", step=10, fmt="%.0f", minimum=0.0,
             hilfe="Mehr brauchen Sie nicht einzugeben. Das Modell setzt den höheren Wert aus dem nicht "
                   "umlagefähigen Teil des Hausgelds und den Modellwerten der ImmoWertV an, damit nichts "
                   "doppelt zählt.")
        zahl("davon nicht umlagefähig (%)", "anteil_nicht_umlagefaehig", step=5, prozent=True, fmt="%.0f",
             experte=True, hilfe="Vor allem WEG-Verwaltung und Erhaltungsrücklage (BetrKV § 1 Abs. 2). "
                                 "Standardannahme 40 %; genau steht es in der Hausgeldabrechnung.")
        zahl("Modellwert Verwaltung (€ p. a.)", "verwaltung_immowertv", step=1, fmt="%.0f", experte=True,
             hilfe="ImmoWertV, Anlage 3 (2025: 429 € je Eigentumswohnung).")
        zahl("Modellwert Instandhaltung (€/m² p. a.)", "instandhaltung_immowertv_qm", step=0.5, experte=True,
             hilfe="ImmoWertV, Anlage 3 (2025: 14,0 €/m²). Deckt Gemeinschafts- und Sondereigentum.")
        st.markdown("**Energie**")
        klassen = ["keine Angabe"] + list(ENERGIEKLASSEN)
        wahl_k = st.selectbox("Energieeffizienzklasse (Energieausweis)", klassen,
                              index=klassen.index(S.v["energieklasse"] or "keine Angabe"), key="w_energieklasse",
                              help="Steht im Inserat bzw. Energieausweis. Ab Klasse F rechnet das Modell mit einem "
                                   "Wertabschlag (Brown Discount); daraus werden außerdem die CO₂-Kosten des "
                                   "Vermieters geschätzt (Abschnitt 4.6).")
        S.v["energieklasse"] = None if wahl_k == "keine Angabe" else wahl_k
        if S.v["energieklasse"]:
            auswahl("Heizung", "heizung", {"gas": "Gas", "oel": "Öl", "fernwaerme": "Fernwärme",
                                           "waermepumpe": "Wärmepumpe / Strom"},
                    hilfe="Bestimmt den CO₂-Ausstoß. Fernwärme wird nicht automatisch berechnet – "
                          "CO₂-Kosten ggf. im Expertenmodus von Hand eintragen.")
            kw = st.number_input("Energiekennwert (kWh/m²a), 0 = aus der Klasse", min_value=0.0, step=5.0,
                                 format="%.0f", value=float(S.v["energiekennwert"] or 0), key="w_energiekennwert",
                                 help="Endenergiebedarf bzw. -verbrauch laut Energieausweis. Ohne Angabe nimmt "
                                      "das Modell den Mittelwert der Klasse.")
            S.v["energiekennwert"] = kw or None
            zahl("CO₂-Preis (€/t)", "co2_preis", step=5, fmt="%.0f", experte=True,
                 hilfe="Annahme. 2026 gilt ein Preiskorridor von 55–65 €/t; ab 2027 soll der europäische "
                       "Emissionshandel greifen.")
            if S.get("experte"):
                S.v["neue_fossile_heizung"] = st.checkbox(
                    "Neue Gas-/Ölheizung nach dem 29.07.2026 eingebaut", value=S.v["neue_fossile_heizung"],
                    key="w_neue_fossile", help="Dann teilen sich Vermieter und Mieter die CO₂-Kosten hälftig "
                                               "(CO2KostAufG § 5a). Vereinfachung: ab dem ersten Jahr.")
            zahl("Wertabschlag ab Klasse F (Pp p. a.)", "brown_discount", step=0.25, prozent=True, experte=True,
                 hilfe="Brown Discount: Die Wertentwicklung sinkt bei Klasse F, G und H um diesen Wert (4.6).")
        zahl("Zusätzliche CO₂-Kosten Vermieter (€ p. a.)", "co2_kosten_jahr", step=10, fmt="%.0f", experte=True,
             hilfe="Von Hand, z. B. aus der Heizkostenabrechnung oder bei Fernwärme. Wird zum geschätzten Wert addiert.")
        e_tmp = eingaben()
        r_tmp = berechne(e_tmp)
        bk = bewirtschaftungskosten(e_tmp, 1, e_tmp.jahreskaltmiete + 12 * e_tmp.mehrmiete_monat)
        nk = e_tmp.grunderwerbsteuer + e_tmp.notar + e_tmp.makler
        zusammenfassung("Umgerechnet", [
            ("Kaufnebenkosten", f"{eur(e_tmp.kaufpreis * nk)} ({pct(nk)})"),
            ("(1) Hausgeld nicht umlagefähig", eur(bk["hausgeld_nu"]) + "/Jahr"),
            ("(2) Untergrenze ImmoWertV", eur(bk["untergrenze"]) + "/Jahr"),
            ("Angesetzt (höherer Wert)", eur(bk["eigentuemer"]) + "/Jahr"),
            *([("CO₂-Kosten Vermieter", f"{eur(co2_kosten_auto(e_tmp)['kosten'])}/Jahr "
                                         f"({pct(co2_kosten_auto(e_tmp)['anteil'], 0)} Anteil)")]
              if e_tmp.energieklasse else []),
            ("Laufende Kosten Jahr 1", eur(bk["gesamt"]) + (
                f" = {pct(bk['gesamt'] / e_tmp.jahreskaltmiete)} der Miete" if e_tmp.jahreskaltmiete else "")),
        ])

    with st.expander("2 · Zustand und Renovierung"):
        auswahl("Ausstattungsniveau", "renovierung_niveau",
                {"einfach": "Einfach (unterer Richtwert)", "mittel": "Mittel", "gehoben": "Gehoben (oberer Richtwert)"},
                hilfe="Richtwerte zur Orientierung, solange keine Angebote vorliegen. Im pessimistischen "
                      "Szenario rechnet das Modell immer mit dem oberen Richtwert.")
        st.caption("Was muss laut Exposé und Fotos gemacht werden?")
        idx = NIVEAU[S.v["renovierung_niveau"]]
        gewaehlt = []
        for key, r in RENOVIERUNG_RICHTWERTE.items():
            m = S.v["wohnflaeche"] if r["qm"] else 1
            lo, mid, hi = (c * m for c in r["kosten"])
            text = f"{r['label']} – ca. {eur(r['kosten'][idx] * m)}"
            if st.checkbox(text, value=key in S.v["renovierung"], key="w_reno_" + key,
                           help=f"Spanne {eur(lo)} bis {eur(hi)}"
                                + (f" ({r['kosten'][0]}–{r['kosten'][2]} €/m²)" if r["qm"] else "")
                                + (". Küche: eigene AfA über 10 Jahre (BFH, IX R 14/15)." if r.get("kueche") else ".")):
                gewaehlt.append(key)
        S.v["renovierung"] = gewaehlt
        zahl("Sonstiges oder Angebotssumme (€)", "renovierung_sonstiges", step=500, fmt="%.0f", minimum=0.0,
             hilfe="Für alles, was nicht in der Liste steht, oder die Summe eines Handwerkerangebots.")
        zahl("Erwartete Sonderumlage (€)", "sonderumlage", step=500, fmt="%.0f", minimum=0.0,
             hilfe="Maßnahmen am Gemeinschaftseigentum (Fenster, Dach, Heizung), wenn die Rücklage nicht reicht. "
                   "Hinweise in den Protokollen der Eigentümerversammlung.")
        zahl("Mehrmiete nach Renovierung (€/Monat)", "mehrmiete_monat", step=10, fmt="%.0f", minimum=0.0,
             hilfe="Höhere Kaltmiete nach der Renovierung. Mietpreisbremse beachten (§ 556d BGB).")
        auswahl("Bezahlung der Renovierung", "renovierung_finanzierung",
                {"eigenkapital": "Aus zusätzlichem Eigenkapital", "darlehen": "Über das Darlehen",
                 "reserve": "Aus der Liquiditätsreserve (Schritt 3)"},
                hilfe="Bei „Liquiditätsreserve“ wird die Renovierung aus dem Puffer bezahlt, den Sie in Schritt 3 "
                      "angeben. Reicht er nicht, läuft der Rest wie andere Fehlbeträge über das Ausgleichskonto.")
        e_tmp = eingaben()
        rk, rlo, rhi = renovierungskosten(e_tmp), renovierungskosten(e_tmp, "einfach"), renovierungskosten(e_tmp, "gehoben")
        r_tmp = berechne(e_tmp)
        zusammenfassung("Renovierung gesamt", [
            ("Geschätzte Kosten", eur(rk["gesamt"])),
            ("Spanne", f"{eur(rlo['gesamt'])} – {eur(rhi['gesamt'])}"),
            ("Steuerlich", "–" if rk["gebaeude"] == 0 else (
                "über AfA (15-%-Grenze überschritten)" if r_tmp.anschaffungsnah else "sofort absetzbar")),
        ])

    with st.expander("3 · Finanzierung"):
        zahl("Eigenkapital für den Kauf (€)", "eigenkapital", step=1000, fmt="%.0f", minimum=0.0,
             hilfe="Das Darlehen ergibt sich automatisch: Kaufpreis + Nebenkosten (+ ggf. Renovierung) − Eigenkapital.")
        zahl("Liquiditätsreserve (€)", "liquiditaetsreserve", step=1000, fmt="%.0f", minimum=0.0,
             hilfe="Puffer, den Sie zusätzlich bereithalten. Er liegt verzinst auf dem Ausgleichskonto und deckt "
                   "Fehlbeträge und ggf. die Renovierung. Ist er aufgebraucht, greift die gewählte Deckung "
                   "(Dispo oder Nachfinanzierung). Zählt zum eingesetzten Eigenkapital.")
        zahl("Sollzins (% p. a.)", "sollzins", step=0.05, prozent=True,
             hilfe="Jährlicher Sollzins; übliche Spanne 3–5 %.")
        zahl("Anfängliche Tilgung (% p. a.)", "tilgung", step=0.5, prozent=True,
             hilfe="Jahressatz bezogen auf die Darlehenssumme, nicht pro Monat. Beispiel: 2 % p. a. von "
                   "240.000 € = 4.800 € im ersten Jahr, also 400 € im Monat.")
        auswahl("Deckung von Fehlbeträgen", "ausgleich",
                {"kontokorrent": "Dispo / Kontokorrent", "darlehen": "Nachfinanzierung zum Darlehenszins",
                 "ersparnis": "Aus eigenen Ersparnissen"},
                hilfe="Reicht die Miete nicht für Zins, Tilgung und Steuern, entsteht ein Fehlbetrag (Ausgleichskonto, A14).")
        ganzzahl("Zinsbindung (Jahre)", "zinsbindung", experte=True, minimum=1, maximum=40)
        if S.get("experte"):
            ak = st.number_input("Anschlusszins (% p. a.)", step=0.1, format="%.2f", key="w_anschlusszins",
                                 value=float((S.v["anschlusszins"] if S.v["anschlusszins"] is not None
                                              else S.v["sollzins"]) * 100),
                                 help="Zins nach Ablauf der Zinsbindung (Basis: Sollzins).")
            S.v["anschlusszins"] = ak / 100
        zahl("Kontokorrentzins (% p. a.)", "kontokorrentzins", step=0.5, prozent=True, experte=True)
        zahl("Guthabenzins Konto (% p. a.)", "habenzins", step=0.25, prozent=True, experte=True,
             hilfe="Zins auf Überschüsse im Ausgleichskonto (Tages- oder Festgeld).")
        if S.get("experte"):
            az = st.number_input("Zins sichere Alternativanlage (% p. a.)", step=0.25, format="%.2f", key="w_altzins",
                                 value=float((S.v["alternative_zins"] if S.v["alternative_zins"] is not None
                                              else S.v["habenzins"]) * 100),
                                 help="Rendite einer risikoarmen Anlage (Tages-/Festgeld, Anleihen). Grundlage für "
                                      "Ampel und VoFi-Vergleich. Zinsen werden jährlich versteuert.")
            S.v["alternative_zins"] = az / 100
        e_tmp = eingaben()
        r_tmp = berechne(e_tmp)
        zusammenfassung("Ihre Finanzierung", [
            ("Darlehen", eur(r_tmp.darlehen)),
            ("Monatsrate (Zins + Tilgung)", eur(r_tmp.darlehen * (e_tmp.sollzins + e_tmp.tilgung) / 12)),
            ("davon Tilgung im 1. Jahr", eur(r_tmp.darlehen * e_tmp.tilgung / 12) + "/Monat"),
            ("Eigenkapital gesamt", eur(r_tmp.eigenkapital_eingesetzt)),
            ("Reserve reicht", "–" if e_tmp.liquiditaetsreserve <= 0 and e_tmp.renovierung_finanzierung != "reserve"
             else ("über die ganze Haltedauer" if r_tmp.reserve_reicht_bis is None
                   else ("nicht für Jahr 1" if r_tmp.reserve_reicht_bis == 0
                         else f"bis Jahr {r_tmp.reserve_reicht_bis}"))),
        ])

    with st.expander("4 · Steuer und Haltedauer"):
        S.v["steuern"] = st.checkbox("Ergebnisse nach persönlichen Steuern", value=S.v["steuern"], key="w_steuern")
        zahl("Grenzsteuersatz (%)", "grenzsteuersatz", step=1, prozent=True, fmt="%.0f",
             hilfe="Inkl. Solidaritätszuschlag, 0–45 %.")
        ganzzahl("Haltedauer (Jahre)", "haltedauer", minimum=1, maximum=40,
                 hilfe="Ab 10 Jahren ist der Verkaufsgewinn steuerfrei (§ 23 EStG).")
        zahl("Gebäudeanteil (%)", "gebaeudeanteil", step=5, prozent=True, fmt="%.0f", experte=True,
             hilfe="Nur das Gebäude wird abgeschrieben; üblich 60–90 %.")
        zahl("Abgeltungsteuer Alternative (%)", "abgeltungsteuer", step=0.125, prozent=True, fmt="%.3f",
             experte=True)

    with st.expander("5 · Annahmen"):
        zahl("Mietsteigerung (% p. a.)", "mietsteigerung", step=0.25, prozent=True,
             hilfe="Basis 1,5 % (0–3 %). Kappungsgrenze und Mietpreisbremse beachten.")
        zahl("Wertentwicklung (% p. a.)", "wertentwicklung", step=0.25, prozent=True,
             hilfe="Basis 1,5 % (0–3 %). Größter Einflussfaktor neben dem Verkaufszeitpunkt.")
        zahl("Mietausfallwagnis (% der Miete)", "mietausfall", step=0.5, prozent=True,
             hilfe="Modellwert 2 % (ImmoWertV).")
        zahl("Kostensteigerung (% p. a.)", "kostensteigerung", step=0.25, prozent=True, experte=True)
        zahl("Zusätzlicher Leerstand (%)", "leerstand", step=0.5, prozent=True, experte=True,
             hilfe="Während Leerstand zahlen Sie auch das umlagefähige Hausgeld selbst.")
        zahl("Verkaufskosten (%)", "verkaufskosten", step=0.5, prozent=True, experte=True)
        if S.get("experte"):
            methode = st.radio("Verkaufswert", ["Über Wertentwicklung", "Über Exit-Faktor"], key="w_methode",
                               index=0 if S.v["exit_faktor_delta"] is None else 1, horizontal=True)
            if methode == "Über Exit-Faktor":
                S.v["exit_faktor_delta"] = st.number_input(
                    "Exit-Faktor gegenüber Kauf (±)", value=float(S.v["exit_faktor_delta"] or 0.0), step=0.5,
                    key="w_exit", help="Kaufpreisfaktor beim Verkauf minus Kaufpreisfaktor beim Kauf (Abschnitt 4.5).")
            else:
                S.v["exit_faktor_delta"] = None

    with st.expander("6 · Vergleich mit ETF"):
        st.caption("Was würde dasselbe Eigenkapital in einem breit gestreuten Aktien-ETF bringen? "
                   "Steuern berechnet das Tool selbst.")
        zahl("ETF-Rendite vor Kosten und Steuern (% p. a.)", "etf_rendite", step=0.5, prozent=True,
             hilfe="Kursentwicklung plus wieder angelegte Dividenden, langfristiger Durchschnitt. Eine Annahme – "
                   "die tatsächliche Entwicklung schwankt stark.")
        zahl("Laufende Kosten / TER (% p. a.)", "etf_ter", step=0.05, prozent=True,
             hilfe="Total Expense Ratio laut Factsheet des ETF, meist 0,05–0,5 %.")
        zahl("Kaufkosten (%)", "etf_kaufkosten", step=0.1, prozent=True, experte=True)
        zahl("Verkaufskosten (%)", "etf_verkaufskosten", step=0.1, prozent=True, experte=True)
        zahl("Teilfreistellung (%)", "etf_teilfreistellung", step=5, prozent=True, fmt="%.0f", experte=True,
             hilfe="Aktienfonds: 30 % der Erträge steuerfrei (§ 20 Abs. 1 InvStG).")

    if not S.get("experte"):
        st.caption("Weitere Annahmen mit Standardwerten – im Expertenmodus anpassbar.")

# ---------------------------------------------------------------------------
# Berechnung
# ---------------------------------------------------------------------------

e = eingaben()
res = berechne(e)
farbe = ampel(e)
diff = res.vorteil

hinweise = []
nk_eur = e.kaufpreis * (e.grunderwerbsteuer + e.notar + e.makler)
if e.eigenkapital < nk_eur:
    hinweise.append(("warning", f"Das Eigenkapital deckt die Kaufnebenkosten ({eur(nk_eur)}) nicht – Finanzierung über 100 %."))
if not 0.03 <= e.sollzins <= 0.05:
    hinweise.append(("warning", "Der Sollzins liegt außerhalb der üblichen Spanne von 3–5 % p. a."))
if e.hausgeld_monat <= 0:
    hinweise.append(("warning", "Kein Hausgeld eingetragen. Es steht im Inserat oder im Wirtschaftsplan."))
if res.renovierung["gebaeude"] > 0:
    if res.anschaffungsnah:
        hinweise.append(("error", "Renovierung über 15 % der Gebäudekosten: anschaffungsnaher Herstellungsaufwand, "
                                  "nur über die AfA absetzbar (§ 6 Abs. 1 Nr. 1a EStG)."))
    else:
        hinweise.append(("info", "Renovierung unter der 15-%-Grenze: im ersten Jahr sofort absetzbar."))
if e.steuern and e.haltedauer < 10:
    hinweise.append(("warning", f"Verkauf vor Ablauf von 10 Jahren: Veräußerungsgewinn wird versteuert "
                                f"({eur(res.veraeusserungsteuer)}, § 23 EStG)."))
if e.energieklasse in BROWN_KLASSEN:
    hinweise.append(("warning", f"Energieklasse {e.energieklasse}: Das Modell senkt die Wertentwicklung um "
                                f"{pct(e.brown_discount, 1).replace(' %', '')} Prozentpunkte pro Jahr (Brown Discount). "
                                "Mit steigenden Anforderungen drohen Sanierungskosten oder ein schwerer Verkauf."))
if e.energieklasse and e.heizung in ("gas", "oel") and not e.neue_fossile_heizung:
    c2 = co2_kosten_auto(e)
    if c2["anteil"] >= 0.5:
        hinweise.append(("info", f"CO₂-Kosten: Als Vermieter tragen Sie rund {pct(c2['anteil'], 0)} "
                                 f"(ca. {eur(c2['kosten'])} im ersten Jahr). Ein steigender CO₂-Preis erhöht diesen Betrag."))
if e.liquiditaetsreserve > 0:
    if res.reserve_reicht_bis is None:
        hinweise.append(("info", f"Die Liquiditätsreserve von {eur(e.liquiditaetsreserve)} reicht über die ganze "
                                 "Haltedauer – kein Dispo oder Nachkredit nötig."))
    else:
        hinweise.append(("warning", f"Die Liquiditätsreserve reicht bis Jahr {res.reserve_reicht_bis}. Danach werden "
                                    "Fehlbeträge über die gewählte Deckung finanziert."))
if res.jahre_mit_zuzahlung:
    hinweise.append(("info", f"In {res.jahre_mit_zuzahlung} von {e.haltedauer} Jahren reicht die Miete nicht für "
                             "Kosten, Zins und Tilgung. Das ist bei Tilgung üblich und heißt nicht „unrentabel“."))

# ---------------------------------------------------------------------------
# Ergebnisse
# ---------------------------------------------------------------------------

tabs = st.tabs(["Überblick", "Finanzplan", "Liquidität", "Sensitivität", "Objektvergleich",
                "Marktpreis-Check", "Export"])

with tabs[0]:
    titel = {"grün": "Grün: lohnt sich – auch im ungünstigen Fall",
             "gelb": "Gelb: lohnt sich nur, wenn die Annahmen eintreten",
             "rot": "Rot: lohnt sich nicht"}[farbe]
    text = {"grün": f"Nach {e.haltedauer} Jahren haben Sie mit der Wohnung {eur(diff)} mehr als mit der "
                    "Alternativanlage – auch im pessimistischen Szenario.",
            "gelb": f"Im Basisszenario liegt die Wohnung {eur(diff)} vor der Alternativanlage, im pessimistischen "
                    "Szenario dahinter. Prüfen Sie den Reiter Sensitivität.",
            "rot": f"Schon im Basisszenario endet die Alternativanlage {eur(-diff)} besser."}[farbe]
    st.markdown(f"<div class='ampel' style='background:{AMPEL_HG[farbe]};color:{AMPEL_FARBE[farbe]}'>"
                f"<h3>● {titel}</h3><div style='color:#1C2024'>{text}</div></div>", unsafe_allow_html=True)

    lbl = "nach Steuern" if e.steuern else "vor Steuern"
    m1 = res.jahre[0]["cf_nach_steuer"] / 12
    k = st.columns(3)
    k[0].metric("Endvermögen mit Wohnung", eur(res.endvermoegen), help=f"nach {e.haltedauer} Jahren, {lbl}")
    k[1].metric("Endvermögen sichere Anlage", eur(res.endvermoegen_alternative),
                help=f"Gleiches Eigenkapital zu {pct(res.zins_alternative, 2)} p. a.")
    k[2].metric("Vorteil der Wohnung", sgn(diff))
    k = st.columns(3)
    k[0].metric("VoFi-Eigenkapitalrendite", pct(res.vofi_rendite),
                delta=f"{(res.vofi_rendite - res.zins_alternative) * 100:+.1f} Pp ggü. Alternative".replace(".", ",")
                if res.vofi_rendite is not None else None)
    k[1].metric("Gesamtinvestition", eur(res.investition + res.renovierung["gesamt"]),
                help=f"Darlehen {eur(res.darlehen)}")
    k[2].metric("Monatlich im 1. Jahr", sgn(m1),
                help="Nach Kosten, Zins, Tilgung und Steuern. Negativ = Zuzahlung.")

    horizont = max(30, int(e.haltedauer))
    reihe_vj = verkaufsjahre(e, horizont)
    be = None
    for zeile in reversed(reihe_vj):
        if zeile["vorteil"] > 0:
            be = zeile["jahr"]
        else:
            break
    if be is None:
        st.error(f"Break-even: Bei keinem Verkaufsjahr bis Jahr {horizont} ist die Wohnung dauerhaft besser "
                 "als die Alternativanlage.")
    else:
        st.success(f"Break-even: Die Wohnung lohnt sich ab einem Verkauf im Jahr {be}. "
                   "Verlauf je Verkaufsjahr im Reiter Sensitivität.")
    etf = etf_vergleich(e)
    d_etf = res.endvermoegen - etf["endvermoegen"]
    st.info(f"**Vergleich mit ETF** ({pct(e.etf_rendite)} p. a. vor Kosten und Steuern): Endvermögen ETF "
            f"{eur(etf['endvermoegen'])}, Wohnung {sgn(d_etf)} gegenüber ETF. Nettorendite Wohnung "
            f"{pct(res.vofi_rendite)} gegenüber ETF {pct(etf['nettorendite'])}. "
            "Achtung: unterschiedliches Risiko – Details im Reiter Sensitivität.")
    for art, txt in hinweise:
        getattr(st, art)(txt)
    with st.expander("So ist das Ergebnis zu lesen"):
        st.write("Verglichen wird, was am Ende der Haltedauer übrig ist: bei der Wohnung der Verkaufserlös "
                 "abzüglich Restschuld plus Ausgleichskonto, bei der Alternative das gleiche Eigenkapital, sicher "
                 "angelegt. Die VoFi-Rendite fasst das in einer Jahresrendite zusammen.")
        st.write("Grün: vorteilhaft im Basis- und im pessimistischen Szenario (Wert −1 Pp, Miete −1 Pp, "
                 "laufende Kosten +25 %, Renovierung zum oberen Richtwert). Gelb: nur im Basisszenario. "
                 "Rot: schon im Basisszenario nicht vorteilhaft.")
        z_ek = zahlungsreihe_eigenkapital(e)
        st.write(f"Vergleichskennzahlen: IRR des Eigenkapitals {pct(irr(z_ek))}, Kapitalwert zum Zins der "
                 f"Alternative {eur(kapitalwert(z_ek, res.zins_alternative))}.")

finanzplan = pd.DataFrame(res.jahre).rename(columns={
    "jahr": "Jahr", "miete": "Miete", "eigentuemerkosten": "Eigentümerkosten", "mietausfall": "Mietausfall",
    "co2": "CO₂", "zins": "Zinsen", "tilgung": "Tilgung", "cf_vor_tilgung": "CF vor Tilgung",
    "cf_nach_tilgung": "CF nach Tilgung", "steuer": "Steuer", "cf_nach_steuer": "CF nach Steuern",
    "zins_ausgleich": "Zins Ausgleichskonto", "ausgleichskonto": "Ausgleichskonto",
    "restschuld": "Restschuld", "nettovermoegen": "Nettovermögen"}).set_index("Jahr")

with tabs[1]:
    st.subheader("Vollständiger Finanzplan")
    st.caption(f"Jahr 0: Kaufpreis + Nebenkosten {eur(res.investition)}"
               + (f", Renovierung {eur(res.renovierung['gesamt'])}" if res.renovierung["gesamt"] else "")
               + f" · Eigenkapital {eur(res.eigenkapital_eingesetzt)} · Darlehen {eur(res.darlehen)}")
    anzeige = finanzplan.copy()
    for c in ["Eigentümerkosten", "Mietausfall", "CO₂", "Zinsen", "Tilgung", "Steuer"]:
        anzeige[c] = -anzeige[c]
    st.dataframe(anzeige.style.format(lambda x: f"{x:,.0f}".replace(",", ".")), width="stretch")
    st.markdown(f"**Endvermögen nach Verkauf:** {eur(res.endvermoegen)} "
                f"(Verkaufswert {eur(res.verkaufswert)} − Restschuld − Verkaufskosten/-steuer + Ausgleichskonto)")

with tabs[2]:
    st.subheader("Liquidität: Was bleibt jedes Jahr übrig?")
    st.caption("Cashflow nach Zins, Tilgung und Steuern. Ein negativer Wert heißt nicht „unrentabel“: "
               "Tilgung ist Vermögensaufbau.")
    d = finanzplan.reset_index()
    d["Art"] = np.where(d["CF nach Steuern"] >= 0, "Überschuss", "Zuzahlung")
    balken = alt.Chart(d).mark_bar().encode(
        x=alt.X("Jahr:O", axis=alt.Axis(labelAngle=0)), y=alt.Y("CF nach Steuern:Q", title="€ pro Jahr", axis=alt.Axis(labelExpr="replace(format(datum.value, ',.0f'), ',', '.')")),
        color=alt.Color("Art:N", scale=alt.Scale(domain=["Überschuss", "Zuzahlung"], range=["#0B5E5A", "#C2410C"]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["Jahr", alt.Tooltip("CF nach Steuern:Q", format=",.0f")])
    st.altair_chart(balken, width="stretch")
    st.caption("Nettovermögen (Immobilienwert − Restschuld + Ausgleichskonto)")
    linie = alt.Chart(d).mark_line(point=alt.OverlayMarkDef(color="#0B5E5A"), color="#0B5E5A").encode(
        x=alt.X("Jahr:O", axis=alt.Axis(labelAngle=0)), y=alt.Y("Nettovermögen:Q", title="€", axis=alt.Axis(labelExpr="replace(format(datum.value, ',.0f'), ',', '.')")), tooltip=[alt.Tooltip("Nettovermögen:Q", format=",.0f")])
    st.altair_chart(linie, width="stretch")

with tabs[3]:
    st.subheader("Welche Annahme bewegt das Ergebnis am stärksten?")
    st.caption("Veränderung der VoFi-Eigenkapitalrendite in Prozentpunkten, wenn jeweils nur eine Annahme "
               "ungünstiger ausfällt.")
    sens = sensitivitaet(e)
    if sens:
        sd = pd.DataFrame([(n, v * 100) for n, v in sens], columns=["Annahme", "Pp"])
        chart = alt.Chart(sd).mark_bar(color="#C2410C").encode(
            x=alt.X("Pp:Q", title="Veränderung in Prozentpunkten", axis=alt.Axis(labelExpr="replace(format(datum.value, '.1f'), '.', ',')")),
            y=alt.Y("Annahme:N", sort=None, title=None, axis=alt.Axis(labelLimit=320)), tooltip=[alt.Tooltip("Pp:Q", format=".2f")])
        st.altair_chart(chart, width="stretch")
    st.subheader("Ab wann lohnt sich die Wohnung?")
    st.caption("Vorteil gegenüber der Alternativanlage, wenn die Wohnung im jeweiligen Jahr verkauft wird – mit allen "
               "eingestellten Annahmen, auch dem Anschlusszins nach der Zinsbindung."
               + (" Der Sprung im Jahr 10 entsteht durch die Steuerfreiheit des Verkaufsgewinns (§ 23 EStG)."
                  if e.steuern else ""))
    vj = pd.DataFrame(reihe_vj)
    vj["Ergebnis"] = np.where(vj["vorteil"] > 0, "Wohnung besser", "Alternative besser")
    be_chart = alt.Chart(vj).mark_bar().encode(
        x=alt.X("jahr:O", title="Verkauf im Jahr", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("vorteil:Q", title="Vorteil ggü. Alternative (€)",
                axis=alt.Axis(labelExpr="replace(format(datum.value, ',.0f'), ',', '.')")),
        color=alt.Color("Ergebnis:N", scale=alt.Scale(domain=["Wohnung besser", "Alternative besser"],
                                                      range=["#0B5E5A", "#C2410C"]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=[alt.Tooltip("jahr:O", title="Jahr"), alt.Tooltip("vorteil:Q", title="Vorteil", format=",.0f"),
                 alt.Tooltip("vofi_rendite:Q", title="VoFi-Rendite", format=".1%")])
    st.altair_chart(be_chart, width="stretch")
    c = st.columns(3)
    kw = kritischer_wert(e, "wertentwicklung", -0.1, 0.1)
    kz = kritischer_wert(e, "sollzins", 0.0, 0.15)
    c[0].metric("Kritische Wertentwicklung", "außerhalb ±10 %" if kw is None else pct(kw, 2) + " p. a.",
                help="Darunter ist die Alternativanlage besser.")
    c[1].metric("Kritischer Sollzins", "außerhalb 0–15 %" if kz is None else pct(kz, 2) + " p. a.",
                help="Darüber ist die Alternativanlage besser.")
    kr = kritischer_wert(e, "renovierung_sonstiges", e.renovierung_sonstiges, e.renovierung_sonstiges + 500_000)
    if kr is not None:
        c[2].metric("Renovierungspuffer", eur(kr - e.renovierung_sonstiges),
                    help="So viel dürfte die Renovierung zusätzlich kosten, bevor die Alternative besser ist.")
    st.subheader("Wohnung oder ETF?")
    ke = kritische_etf_rendite(e)
    c = st.columns(3)
    c[0].metric("Nettorendite Wohnung", pct(res.vofi_rendite), help="VoFi-Eigenkapitalrendite " + lbl)
    c[1].metric("Nettorendite ETF", pct(etf["nettorendite"]),
                help=f"nach TER, Kosten und Steuern; ETF-Steuer {eur(etf['steuer'])} beim Verkauf")
    c[2].metric("Kritische ETF-Rendite", "außerhalb −5 bis 30 %" if ke is None else pct(ke) + " p. a.",
                help="Bringt der ETF vor Kosten und Steuern mehr als diesen Wert, ist er besser als die Wohnung.")
    st.caption("Beide Werte sind Nettorenditen auf dasselbe Eigenkapital nach Kosten und Steuern und damit direkt "
               "vergleichbar. Nicht enthalten ist das Risiko: Ein ETF schwankt stärker im Kurs und ist jederzeit "
               "verkäuflich, die Wohnung bringt Hebel, Mietausfall- und Instandhaltungsrisiken und ist schwer "
               "verkäuflich. Vereinfachung: Vorabpauschale und Sparerpauschbetrag bleiben unberücksichtigt.")

with tabs[4]:
    st.subheader("Objektvergleich")
    st.caption("Objekt eingeben, hier merken, dann das nächste eingeben. Bis zu sechs Objekte.")
    c1, c2 = st.columns([3, 1])
    name = c1.text_input("Bezeichnung", value=f"Objekt {len(S.objekte) + 1}")
    if c2.button("Aktuelles Objekt merken", width="stretch", disabled=len(S.objekte) >= 6):
        S.objekte.append({"Objekt": name, "Kaufpreis": e.kaufpreis, "Renovierung": res.renovierung["gesamt"],
                          "Eigenkapital": res.eigenkapital_eingesetzt, "Endvermögen": res.endvermoegen,
                          "VoFi-Rendite": res.vofi_rendite, "Vorteil": diff, "Ampel": farbe,
                          "eingaben": dict(S.v)})
        st.rerun()
    if S.objekte:
        vg = pd.DataFrame(S.objekte).drop(columns="eingaben")
        st.dataframe(vg.style.format({
            "Kaufpreis": eur, "Renovierung": eur, "Eigenkapital": eur, "Endvermögen": eur, "Vorteil": sgn,
            "VoFi-Rendite": pct}), width="stretch", hide_index=True)
        beste = max(S.objekte, key=lambda o: o["Vorteil"])
        st.success(f"Höchster Vorteil gegenüber der Alternative: {beste['Objekt']} ({sgn(beste['Vorteil'])}).")
        c1, c2 = st.columns(2)
        wahl = c1.selectbox("Objekt", [o["Objekt"] for o in S.objekte])
        if c2.button("Wieder laden"):
            lade_werte(next(o for o in S.objekte if o["Objekt"] == wahl)["eingaben"])
            st.rerun()
        if c2.button("Entfernen"):
            S.objekte = [o for o in S.objekte if o["Objekt"] != wahl]
            st.rerun()
    else:
        st.info("Noch keine Objekte gemerkt.")

with tabs[5]:
    st.subheader("Marktpreis-Check")
    st.caption("Vergleichsfaktoren gelten für einen durchschnittlichen Zustand – deshalb werden Kaufpreis und "
               "Renovierung zusammen verglichen. Schwellen: bis +5 % marktgerecht, +5 bis +15 % prüfen, "
               "darüber überhöht.")
    stufe = st.radio("Vergleichsgrundlage", ["Stufe 1: Vergleichsfaktor (Gutachterausschuss)",
                                            "Stufe 2: Eigene Vergleichsangebote"], horizontal=True)
    vf = None
    if stufe.startswith("Stufe 1"):
        from referenzwerte import REFERENZWERTE
        optionen = ["Eigener Wert"] + [f"{land} – {stadt}" + (f": {wert:,} €/m² ({jahr})".replace(",", ".")
                                                            if wert else ": kein Wert hinterlegt")
                                       for land, stadt, wert, jahr, _ in REFERENZWERTE]
        wahl = st.selectbox("Referenzwert (Durchschnittspreis Bestandswohnungen)", optionen, key="w_referenz",
                            help="Durchschnittliche Kaufpreise im Wiederverkauf je größter Stadt eines Bundeslandes. "
                                 "Ohne hinterlegten Wert bitte „Eigener Wert“ wählen und den Wert aus dem "
                                 "Grundstücksmarktbericht eintragen.")
        ref = REFERENZWERTE[optionen.index(wahl) - 1] if wahl != "Eigener Wert" else None
        if ref and ref[2]:
            vf = float(ref[2])
            st.caption(f"Quelle: {ref[4]}. Durchschnittswert für die ganze Stadt bzw. den Bereich – kein "
                       "Vergleichsfaktor nach § 20 ImmoWertV; Baujahr, Mikrolage und Ausstattung sind nicht "
                       "berücksichtigt.")
        else:
            if ref:
                st.info(f"Für {ref[1]} ist noch kein geprüfter Wert hinterlegt. Quelle: {ref[4]}.")
            vf = st.number_input("Vergleichsfaktor (€/m²)", value=3900.0, step=50.0, key="w_vf",
                                 help="Aus dem Grundstücksmarktbericht des Gutachterausschusses (§ 20 ImmoWertV) "
                                      "oder ein Durchschnittspreis für vergleichbare Bestandswohnungen.")
    else:
        st.write("Vergleichsangebote eintragen oder als CSV hochladen (Spalten: Preis, Wohnfläche, Baujahr, "
                 "Zimmer, Zustand 1–3, Energie in kWh/m²a).")
        csv = st.file_uploader("CSV-Datei", type="csv")
        if csv is not None:
            S.angebote = pd.read_csv(csv, sep=None, engine="python", decimal=",")
        S.angebote = st.data_editor(S.angebote, num_rows="dynamic", width="stretch", key="w_angebote")
        a = S.angebote.dropna(subset=["Preis", "Wohnfläche"])
        a = a[a["Wohnfläche"] > 0]
        if len(a) >= 30 and a[["Baujahr", "Zimmer", "Zustand", "Energie"]].notna().all().all():
            st.markdown("**Hedonische Regression** (ab 30 Angeboten)")
            c1, c2, c3 = st.columns(3)
            zimmer = c1.number_input("Zimmer des Objekts", value=3.0, step=0.5)
            zustand = c2.selectbox("Zustand des Objekts", [1, 2, 3], index=1,
                                   format_func={1: "renovierungsbedürftig", 2: "gepflegt", 3: "neuwertig"}.get)
            energie = c3.number_input("Energiebedarf (kWh/m²a)", value=120.0, step=10.0)
            X = np.column_stack([np.ones(len(a)), a["Baujahr"], a["Wohnfläche"], a["Zimmer"], a["Zustand"], a["Energie"]])
            y = np.log(a["Preis"] / a["Wohnfläche"])
            beta, *_ = np.linalg.lstsq(X, y, rcond=None)
            x0 = np.array([1, e.baujahr, e.wohnflaeche, zimmer, zustand, energie])
            vf = float(np.exp(x0 @ beta))
            r2 = 1 - np.sum((y - X @ beta) ** 2) / np.sum((y - y.mean()) ** 2)
            st.caption(f"Geschätzter Preis je m²: {eur(vf)} · Bestimmtheitsmaß R² = " + f"{r2:.2f}".replace(".", ","))
        elif len(a) > 0:
            vf = float((a["Preis"] / a["Wohnfläche"]).median())
            st.caption(f"Median aus {len(a)} Angeboten: {eur(vf)} je m² (Regression ab 30 vollständigen Angeboten).")
        else:
            st.info("Noch keine Vergleichsangebote.")
    if vf:
        mc = marktpreis_check(e.kaufpreis, res.renovierung["gesamt"], vf, e.wohnflaeche)
        c = st.columns(3)
        c[0].metric("Vergleichswert", eur(mc["vergleichswert"]))
        c[1].metric("Kaufpreis + Renovierung", eur(e.kaufpreis + res.renovierung["gesamt"]))
        c[2].metric("Abweichung", ("+" if mc["abweichung"] > 0 else "") + pct(mc["abweichung"]))
        {"marktgerecht": st.success, "prüfen": st.warning, "überhöht": st.error}[mc["einordnung"]](
            {"marktgerecht": "Marktgerecht.", "prüfen": "Prüfen und nachverhandeln: 5–15 % über dem Vergleichswert.",
             "überhöht": "Deutlich über dem Marktniveau (mehr als 15 %)."}[mc["einordnung"]])

with tabs[6]:
    st.subheader("Export")
    st.caption("Ergebnisse zum Weitergeben oder Archivieren.")
    puffer = io.BytesIO()
    with pd.ExcelWriter(puffer, engine="openpyxl") as xw:
        pd.DataFrame([(f.name, getattr(e, f.name)) for f in fields(e)],
                     columns=["Eingangsgröße", "Wert"]).astype(str).to_excel(xw, sheet_name="Eingaben", index=False)
        pd.DataFrame([
            ("Ampel", farbe), ("Endvermögen", round(res.endvermoegen)),
            ("Endvermögen Alternative", round(res.endvermoegen_alternative)), ("Vorteil", round(diff)),
            ("VoFi-Rendite", res.vofi_rendite), ("Endvermögen ETF", round(etf_vergleich(e)["endvermoegen"])),
            ("Nettorendite ETF", etf_vergleich(e)["nettorendite"]), ("Darlehen", round(res.darlehen)),
            ("Gesamtinvestition", round(res.investition + res.renovierung["gesamt"])),
        ], columns=["Kennzahl", "Wert"]).to_excel(xw, sheet_name="Ergebnis", index=False)
        finanzplan.round(0).to_excel(xw, sheet_name="Finanzplan")
    st.download_button("Excel-Datei herunterladen", puffer.getvalue(), file_name="bewertung.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    def pdf_bericht() -> bytes:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        b = io.BytesIO()
        doc = SimpleDocTemplate(b, pagesize=landscape(A4), leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
        ss = getSampleStyleSheet()
        teile = [Paragraph("Bewertung Wohnimmobilie", ss["Title"]),
                 Paragraph(f"Ampel: <b>{farbe}</b> – Endvermögen {eur(res.endvermoegen)} gegenüber "
                           f"{eur(res.endvermoegen_alternative)} (Alternative), VoFi-Rendite {pct(res.vofi_rendite)}.",
                           ss["Normal"]), Spacer(1, 12)]
        spalten = ["Miete", "Eigentümerkosten", "Zinsen", "Tilgung", "CF nach Tilgung", "Steuer",
                   "Ausgleichskonto", "Restschuld", "Nettovermögen"]
        daten = [["Jahr"] + spalten] + [[str(j)] + [f"{finanzplan.loc[j, s]:,.0f}".replace(",", ".") for s in spalten]
                                        for j in finanzplan.index]
        t = Table(daten, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF1F5")),
                               ("FONTSIZE", (0, 0), (-1, -1), 8), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                               ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
                               ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.grey)]))
        teile += [t, Spacer(1, 12)]
        for _, txt in hinweise:
            teile.append(Paragraph("• " + txt, ss["Normal"]))
        doc.build(teile)
        return b.getvalue()

    st.download_button("PDF-Bericht herunterladen", pdf_bericht(), file_name="bewertung.pdf", mime="application/pdf")

st.caption("Bewertungsmodell nach Kapitel 6 der Bachelorarbeit · Rechenkern geprüft mit 52 automatischen Tests "
           "(Kontrollwert Beispielobjekt: 136.740 € nach Steuern).")
