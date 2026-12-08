"""Rechenkern des Bewertungsmodells für Wohnimmobilieninvestitionen.

Vollständiger Finanzplan (VoFi) nach Kapitel 6.3 der Arbeit:
Objekt-Cashflow, Finanzierung, Steuer, Ausgleichskonto, Verkauf und Endvermögen,
Vergleich mit der Alternativanlage, Ampel, Sensitivitäten, kritische Werte und
Marktpreis-Check.

Alle Prozentangaben werden als Dezimalzahl übergeben (3,8 % -> 0.038).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable, Optional

# ---------------------------------------------------------------------------
# Eingaben
# ---------------------------------------------------------------------------

# Richtwerte Renovierung je Niveau (einfach, mittel, gehoben).
# "qm": Betrag je m² Wohnfläche, sonst pauschal. "kueche": eigenes Wirtschaftsgut.
RENOVIERUNG_RICHTWERTE = {
    "kueche":   {"label": "Küche erneuern",             "qm": False, "kosten": (6000, 10000, 15000), "kueche": True},
    "bad":      {"label": "Bad sanieren",               "qm": False, "kosten": (12000, 18000, 25000)},
    "boden":    {"label": "Bodenbeläge erneuern",       "qm": True,  "kosten": (40, 60, 90)},
    "maler":    {"label": "Wände und Decken streichen", "qm": True,  "kosten": (15, 25, 35)},
    "elektrik": {"label": "Elektrik erneuern",          "qm": True,  "kosten": (70, 100, 140)},
    "tueren":   {"label": "Innentüren erneuern",        "qm": False, "kosten": (2500, 4000, 6000)},
}
NIVEAU = {"einfach": 0, "mittel": 1, "gehoben": 2}


@dataclass
class Eingaben:
    """Eingangsgrößen (Kapitel 6.2). Voreinstellung = Beispielobjekt aus Kapitel 3."""
    # Objekt und Erwerb
    kaufpreis: float = 300_000
    wohnflaeche: float = 75
    jahreskaltmiete: float = 12_000
    baujahr: int = 1990
    grunderwerbsteuer: float = 0.05
    notar: float = 0.02
    makler: float = 0.03
    # Bewirtschaftung (Hausgeld-Ansatz, Kapitel 6.3)
    hausgeld_monat: float = 450
    anteil_nicht_umlagefaehig: float = 0.40
    verwaltung_immowertv: float = 429
    instandhaltung_immowertv_qm: float = 14.0
    mietausfall: float = 0.02
    kostensteigerung: float = 0.015
    co2_kosten_jahr: float = 0.0          # zusätzlich von Hand (z. B. aus der Heizkostenabrechnung)
    # Energie (Abschnitt 4.6)
    energieklasse: Optional[str] = None   # "A+" … "H"; None = keine Angabe
    energiekennwert: Optional[float] = None  # kWh/m²a; None = Mittelwert der Klasse
    heizung: str = "gas"                  # "gas", "oel", "fernwaerme", "waermepumpe"
    co2_preis: float = 60.0               # €/t CO₂ (Annahme)
    neue_fossile_heizung: bool = False    # Einbau nach dem 29.07.2026 → CO₂-Kosten 50/50
    brown_discount: float = 0.005         # Abschlag auf die Wertentwicklung ab Klasse F
    # Zustand und Renovierung
    renovierung: tuple = ()               # z. B. ("kueche", "bad")
    renovierung_niveau: str = "mittel"
    renovierung_sonstiges: float = 0.0
    sonderumlage: float = 0.0
    mehrmiete_monat: float = 0.0
    renovierung_finanzierung: str = "eigenkapital"   # "eigenkapital", "darlehen" oder "reserve"
    liquiditaetsreserve: float = 0.0                  # Puffer auf dem Ausgleichskonto zu Beginn
    # Finanzierung
    eigenkapital: float = 90_000
    sollzins: float = 0.038
    tilgung: float = 0.02
    zinsbindung: int = 10
    anschlusszins: Optional[float] = None  # None = Sollzins
    ausgleich: str = "kontokorrent"         # "kontokorrent", "darlehen", "ersparnis"
    kontokorrentzins: float = 0.06
    habenzins: float = 0.025              # Guthabenzins des Ausgleichskontos
    alternative_zins: Optional[float] = None  # sichere Alternative; None = Guthabenzins
    # Steuer und Haltedauer
    steuern: bool = True
    grenzsteuersatz: float = 0.42
    gebaeudeanteil: float = 0.75
    haltedauer: int = 10
    abgeltungsteuer: float = 0.26375
    # Miete und Wert
    mietsteigerung: float = 0.015
    leerstand: float = 0.0
    wertentwicklung: float = 0.015
    exit_faktor_delta: Optional[float] = None  # None = Verkaufswert über Wertentwicklung
    verkaufskosten: float = 0.0
    # nur für Sensitivitäten
    # ETF-Vergleich (zusätzliche, risikobehaftete Alternative)
    etf_rendite: float = 0.06            # Gesamtrendite vor Kosten und Steuern (Kurs + Dividenden)
    etf_ter: float = 0.002               # laufende Kosten p. a.
    etf_kaufkosten: float = 0.0
    etf_verkaufskosten: float = 0.0
    etf_teilfreistellung: float = 0.30   # Aktienfonds, § 20 Abs. 1 InvStG
    kostenfaktor: float = 1.0
    renovierungsfaktor: float = 1.0


# ---------------------------------------------------------------------------
# Hilfsrechnungen
# ---------------------------------------------------------------------------

def afa_satz(baujahr: int) -> float:
    """Linearer AfA-Satz nach § 7 Abs. 4 EStG."""
    if baujahr < 1925:
        return 0.025
    if baujahr >= 2023:
        return 0.03
    return 0.02


def renovierungskosten(e: Eingaben, niveau: Optional[str] = None) -> dict:
    """Renovierungskosten am Gebäude und Küche (getrennt wegen eigener AfA)."""
    idx = NIVEAU[niveau or e.renovierung_niveau]
    bau = kueche = 0.0
    for key in e.renovierung:
        r = RENOVIERUNG_RICHTWERTE[key]
        betrag = r["kosten"][idx] * (e.wohnflaeche if r["qm"] else 1)
        if r.get("kueche"):
            kueche += betrag
        else:
            bau += betrag
    bau += e.renovierung_sonstiges + e.sonderumlage
    bau *= e.renovierungsfaktor
    kueche *= e.renovierungsfaktor
    return {"gebaeude": bau, "kueche": kueche, "gesamt": bau + kueche}


# Energie: Klassenmitten (Endenergie kWh/m²a, Klassengrenzen des Energieausweises nach GEG),
# Emissionsfaktoren (kg CO₂/kWh) und Stufenmodell des CO2KostAufG (Anlage).
ENERGIEKLASSEN = {"A+": 25, "A": 40, "B": 62, "C": 87, "D": 115, "E": 145, "F": 180, "G": 225, "H": 275}
EMISSIONSFAKTOR = {"gas": 0.201, "oel": 0.266, "fernwaerme": 0.0, "waermepumpe": 0.0}
CO2_STUFEN = [(12, 0.0), (17, 0.10), (22, 0.20), (27, 0.30), (32, 0.40), (37, 0.50), (42, 0.60),
              (47, 0.70), (52, 0.80)]  # bis unter x kg CO₂/m²a → Vermieteranteil; ab 52: 95 %
BROWN_KLASSEN = ("F", "G", "H")


def vermieteranteil_co2(kg_je_qm: float) -> float:
    for grenze, anteil in CO2_STUFEN:
        if kg_je_qm < grenze:
            return anteil
    return 0.95


def co2_kosten_auto(e: "Eingaben") -> dict:
    """Vermieteranteil an den CO₂-Kosten im ersten Jahr aus Energiekennwert, Fläche und Heizung."""
    if e.energieklasse is None and e.energiekennwert is None:
        return {"kennwert": None, "kg_je_qm": 0.0, "anteil": 0.0, "kosten": 0.0}
    kennwert = e.energiekennwert if e.energiekennwert else ENERGIEKLASSEN.get(e.energieklasse, 0)
    kg = kennwert * EMISSIONSFAKTOR.get(e.heizung, 0.0)
    anteil = 0.5 if (e.neue_fossile_heizung and e.heizung in ("gas", "oel")) else vermieteranteil_co2(kg)
    kosten = kennwert * e.wohnflaeche * EMISSIONSFAKTOR.get(e.heizung, 0.0) / 1000 * e.co2_preis * anteil
    return {"kennwert": kennwert, "kg_je_qm": kg, "anteil": anteil, "kosten": kosten}


def wertentwicklung_effektiv(e: "Eingaben") -> float:
    return e.wertentwicklung - (e.brown_discount if e.energieklasse in BROWN_KLASSEN else 0.0)


def bewirtschaftungskosten(e: Eingaben, t: int, miete_brutto: float) -> dict:
    """BK_t = max(s_nu * HG_t ; U_t) + s_MA * M_t + l_t * (1 - s_nu) * HG_t + CO2_t."""
    kf = (1 + e.kostensteigerung) ** (t - 1) * e.kostenfaktor
    hg_t = 12 * e.hausgeld_monat * (1 + e.kostensteigerung) ** (t - 1)
    hg_nu = e.anteil_nicht_umlagefaehig * hg_t * e.kostenfaktor
    untergrenze = (e.verwaltung_immowertv + e.instandhaltung_immowertv_qm * e.wohnflaeche) * kf
    eigentuemer = max(hg_nu, untergrenze)
    mietausfall = e.mietausfall * miete_brutto
    leerstand_hg = e.leerstand * (1 - e.anteil_nicht_umlagefaehig) * hg_t * e.kostenfaktor
    co2 = (e.co2_kosten_jahr + co2_kosten_auto(e)["kosten"]) * kf
    return {
        "hausgeld_nu": hg_nu, "untergrenze": untergrenze, "eigentuemer": eigentuemer,
        "mietausfall": mietausfall, "leerstand_hausgeld": leerstand_hg, "co2": co2,
        "gesamt": eigentuemer + mietausfall + leerstand_hg + co2,
    }


# ---------------------------------------------------------------------------
# Vollständiger Finanzplan
# ---------------------------------------------------------------------------

@dataclass
class Ergebnis:
    jahre: list
    investition: float
    darlehen: float
    eigenkapital_eingesetzt: float
    renovierung: dict
    anschaffungsnah: bool
    afa_jahr: float
    verkaufswert: float
    veraeusserungsteuer: float
    endvermoegen: float
    endvermoegen_alternative: float
    zins_alternative: float
    vofi_rendite: Optional[float]
    jahre_mit_zuzahlung: int
    reserve_reicht_bis: Optional[int] = None   # letztes Jahr mit Guthaben; None = über die ganze Haltedauer

    @property
    def vorteil(self) -> float:
        return self.endvermoegen - self.endvermoegen_alternative


def berechne(e: Eingaben) -> Ergebnis:
    T = max(1, int(round(e.haltedauer)))
    nk = e.grunderwerbsteuer + e.notar + e.makler
    i0 = e.kaufpreis * (1 + nk)

    reno = renovierungskosten(e)
    ueber_darlehen = e.renovierung_finanzierung == "darlehen"
    aus_reserve = e.renovierung_finanzierung == "reserve"
    ek_eingesetzt = (e.eigenkapital + e.liquiditaetsreserve
                     + (0 if (ueber_darlehen or aus_reserve) else reno["gesamt"]))
    darlehen = max(0.0, i0 + (reno["gesamt"] if ueber_darlehen else 0) - e.eigenkapital)

    # Steuer: 15-%-Grenze (§ 6 Abs. 1 Nr. 1a EStG), netto ohne USt
    geb_ak = e.gebaeudeanteil * i0
    anschaffungsnah = reno["gebaeude"] / 1.19 > 0.15 * geb_ak
    afa = (geb_ak + (reno["gebaeude"] if anschaffungsnah else 0)) * afa_satz(e.baujahr)
    erhaltung_sofort = 0.0 if anschaffungsnah else reno["gebaeude"]
    afa_kueche = reno["kueche"] / 10

    satz_fehlbetrag = {"kontokorrent": e.kontokorrentzins, "darlehen": e.sollzins,
                       "ersparnis": e.habenzins}[e.ausgleich]
    fehlbetrag_abziehbar = e.ausgleich != "ersparnis"
    anschluss = e.sollzins if e.anschlusszins is None else e.anschlusszins

    rest = darlehen
    annuitaet = darlehen * (e.sollzins + e.tilgung)
    konto = e.liquiditaetsreserve - (reno["gesamt"] if aus_reserve else 0.0)
    reserve_reicht_bis = None if konto >= 0 else 0
    jahre, zuzahlung = [], 0
    for t in range(1, T + 1):
        zins = e.sollzins if t <= e.zinsbindung else anschluss
        if t == e.zinsbindung + 1:
            annuitaet = rest * (anschluss + e.tilgung)
        miete_brutto = (e.jahreskaltmiete + 12 * e.mehrmiete_monat) * (1 + e.mietsteigerung) ** (t - 1)
        miete = miete_brutto * (1 - e.leerstand)
        bk = bewirtschaftungskosten(e, t, miete_brutto)
        cf_objekt = miete - bk["gesamt"]

        z = rest * zins
        tilg = min(rest, max(0.0, annuitaet - z))
        rest -= tilg

        z_konto = konto * (satz_fehlbetrag if konto < 0 else e.habenzins)
        einkuenfte = (cf_objekt - z - afa - (afa_kueche if t <= 10 else 0)
                      - (erhaltung_sofort if t == 1 else 0)
                      + (z_konto if konto < 0 and fehlbetrag_abziehbar else 0))
        steuer = einkuenfte * e.grenzsteuersatz if e.steuern else 0.0
        cf_vor_tilgung = cf_objekt - z
        cf_nach_tilgung = cf_vor_tilgung - tilg
        cf_nach_steuer = cf_nach_tilgung - steuer
        if cf_nach_tilgung < 0:
            zuzahlung += 1
        konto = konto + z_konto + cf_nach_steuer
        if reserve_reicht_bis is None and konto < 0:
            reserve_reicht_bis = t - 1
        wert_t = e.kaufpreis * (1 + wertentwicklung_effektiv(e)) ** t
        jahre.append({
            "jahr": t, "miete": miete, "eigentuemerkosten": bk["eigentuemer"],
            "mietausfall": bk["mietausfall"] + bk["leerstand_hausgeld"], "co2": bk["co2"],
            "zins": z, "tilgung": tilg, "cf_vor_tilgung": cf_vor_tilgung,
            "cf_nach_tilgung": cf_nach_tilgung, "steuer": steuer,
            "cf_nach_steuer": cf_nach_steuer, "zins_ausgleich": z_konto,
            "ausgleichskonto": konto, "restschuld": rest,
            "nettovermoegen": wert_t - rest + konto,
        })

    if e.exit_faktor_delta is None:
        vt = e.kaufpreis * (1 + wertentwicklung_effektiv(e)) ** T
    else:
        faktor_kauf = e.kaufpreis / e.jahreskaltmiete
        miete_verkauf = (e.jahreskaltmiete + 12 * e.mehrmiete_monat) * (1 + e.mietsteigerung) ** T
        vt = (faktor_kauf + e.exit_faktor_delta) * miete_verkauf
    vk = vt * e.verkaufskosten
    buchwert = i0 + (reno["gebaeude"] if anschaffungsnah else 0) - afa * T
    st_veraeuss = max(0.0, vt - vk - buchwert) * e.grenzsteuersatz if (e.steuern and T < 10) else 0.0
    ev = vt - vk - rest + konto - st_veraeuss

    zins_alt = e.habenzins if e.alternative_zins is None else e.alternative_zins
    z_alt = zins_alt * (1 - e.abgeltungsteuer) if e.steuern else zins_alt
    ev_alt = ek_eingesetzt * (1 + z_alt) ** T
    r = (ev / ek_eingesetzt) ** (1 / T) - 1 if ek_eingesetzt > 0 and ev > 0 else None

    return Ergebnis(jahre, i0, darlehen, ek_eingesetzt, reno, anschaffungsnah, afa, vt,
                    st_veraeuss, ev, ev_alt, z_alt, r, zuzahlung, reserve_reicht_bis)


# ---------------------------------------------------------------------------
# Dynamische Vergleichskennzahlen (Kapitel 6.4)
# ---------------------------------------------------------------------------

def irr(zahlungen: list, lo: float = -0.99, hi: float = 1.0) -> Optional[float]:
    """Interner Zinsfuß per Bisektion."""
    def npv(r):
        return sum(z / (1 + r) ** t for t, z in enumerate(zahlungen))
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        m = (lo + hi) / 2
        if npv(m) * f_lo > 0:
            lo, f_lo = m, npv(m)
        else:
            hi = m
    return (lo + hi) / 2


def kapitalwert(zahlungen: list, zins: float) -> float:
    return sum(z / (1 + zins) ** t for t, z in enumerate(zahlungen))


def zahlungsreihe_eigenkapital(e: Eingaben) -> list:
    """Eigenkapital-Zahlungsreihe ohne Ausgleichskonto (klassische IRR-Sicht)."""
    e0 = replace(e, ausgleich="ersparnis", habenzins=0.0, liquiditaetsreserve=0.0,
                 renovierung_finanzierung=("eigenkapital" if e.renovierung_finanzierung == "reserve"
                                           else e.renovierung_finanzierung))
    res = berechne(e0)
    z = [-res.eigenkapital_eingesetzt] + [j["cf_nach_steuer"] for j in res.jahre]
    z[-1] += res.verkaufswert * (1 - e.verkaufskosten) - res.jahre[-1]["restschuld"] - res.veraeusserungsteuer
    return z


# ---------------------------------------------------------------------------
# ETF-Vergleich
# ---------------------------------------------------------------------------

def etf_vergleich(e: Eingaben) -> dict:
    """Endvermögen und Nettorendite, wenn dasselbe Eigenkapital in einen thesaurierenden ETF fließt.

    Vereinfachungen: konstante Rendite, Steuer vollständig beim Verkauf (Vorabpauschale
    nicht berücksichtigt), Sparerpauschbetrag nicht berücksichtigt.
    """
    T = max(1, int(round(e.haltedauer)))
    ek = berechne(e).eigenkapital_eingesetzt
    wert = ek * (1 - e.etf_kaufkosten) * (1 + e.etf_rendite - e.etf_ter) ** T
    verkaufskosten = wert * e.etf_verkaufskosten
    gewinn = wert - verkaufskosten - ek
    steuer = max(0.0, gewinn) * (1 - e.etf_teilfreistellung) * e.abgeltungsteuer if e.steuern else 0.0
    ev = wert - verkaufskosten - steuer
    r = (ev / ek) ** (1 / T) - 1 if ek > 0 and ev > 0 else None
    return {"endvermoegen": ev, "steuer": steuer, "nettorendite": r, "eigenkapital": ek}


def kritische_etf_rendite(e: Eingaben, lo: float = -0.05, hi: float = 0.30) -> Optional[float]:
    """ETF-Rendite (vor Kosten und Steuern), bei der ETF und Wohnung gleich viel Endvermögen bringen."""
    ev_immo = berechne(e).endvermoegen

    def f(x):
        return etf_vergleich(replace(e, etf_rendite=x))["endvermoegen"] - ev_immo
    f_lo = f(lo)
    if f_lo * f(hi) > 0:
        return None
    for _ in range(80):
        m = (lo + hi) / 2
        if f(m) * f_lo > 0:
            lo, f_lo = m, f(m)
        else:
            hi = m
    return (lo + hi) / 2


# ---------------------------------------------------------------------------
# Ampel, Sensitivität, kritische Werte (Kapitel 6.4)
# ---------------------------------------------------------------------------

def pessimistisch(e: Eingaben) -> Eingaben:
    return replace(e, wertentwicklung=e.wertentwicklung - 0.01,
                   mietsteigerung=e.mietsteigerung - 0.01,
                   kostenfaktor=1.25, renovierung_niveau="gehoben")


def ampel(e: Eingaben) -> str:
    basis = berechne(e).vorteil > 0
    pess = berechne(pessimistisch(e)).vorteil > 0
    return "grün" if basis and pess else ("gelb" if basis else "rot")


def sensitivitaet(e: Eingaben) -> list:
    """Veränderung der VoFi-Rendite in Prozentpunkten je ungünstiger Annahme."""
    basis = berechne(e).vofi_rendite
    tests = [
        ("Wertentwicklung −0,5 Pp p. a.", replace(e, wertentwicklung=e.wertentwicklung - 0.005)),
        ("Sollzins +0,7 Pp", replace(e, sollzins=e.sollzins + 0.007)),
        ("Mietsteigerung −0,5 Pp p. a.", replace(e, mietsteigerung=e.mietsteigerung - 0.005)),
        ("Eigentümerkosten +25 %", replace(e, kostenfaktor=1.25)),
        ("Leerstand +3 %", replace(e, leerstand=e.leerstand + 0.03)),
    ]
    if e.haltedauer > 1:
        tests.append(("Verkauf ein Jahr früher", replace(e, haltedauer=e.haltedauer - 1)))
    if renovierungskosten(e)["gesamt"] > 0:
        tests.append(("Renovierung +50 %", replace(e, renovierungsfaktor=1.5)))
    klassen = list(ENERGIEKLASSEN)
    if e.energieklasse in klassen and e.energieklasse != "H":
        schlechter = klassen[klassen.index(e.energieklasse) + 1]
        tests.append((f"Energieklasse {schlechter} statt {e.energieklasse}",
                      replace(e, energieklasse=schlechter, energiekennwert=None)))
    if e.steuern:
        tests.append(("Grenzsteuersatz 0 %", replace(e, grenzsteuersatz=0.0)))
    out = []
    for name, ex in tests:
        r = berechne(ex).vofi_rendite
        if basis is not None and r is not None:
            out.append((name, r - basis))
    return sorted(out, key=lambda x: abs(x[1]), reverse=True)


def verkaufsjahre(e: Eingaben, bis: int = 30) -> list:
    """Vorteil gegenüber der Alternative und VoFi-Rendite für jedes mögliche Verkaufsjahr."""
    out = []
    for t in range(1, bis + 1):
        r = berechne(replace(e, haltedauer=t))
        out.append({"jahr": t, "vorteil": r.vorteil, "vofi_rendite": r.vofi_rendite})
    return out


def break_even_jahr(e: Eingaben, bis: int = 30) -> Optional[int]:
    """Erstes Verkaufsjahr, ab dem die Wohnung bis zum Ende des Horizonts dauerhaft vorteilhaft ist."""
    reihe = verkaufsjahre(e, bis)
    jahr = None
    for zeile in reversed(reihe):
        if zeile["vorteil"] > 0:
            jahr = zeile["jahr"]
        else:
            break
    return jahr


def kritischer_wert(e: Eingaben, feld: str, lo: float, hi: float) -> Optional[float]:
    """Wert eines Parameters, bei dem Endvermögen = Endvermögen der Alternative."""
    def f(x):
        return berechne(replace(e, **{feld: x})).vorteil
    f_lo = f(lo)
    if f_lo * f(hi) > 0:
        return None
    for _ in range(80):
        m = (lo + hi) / 2
        if f(m) * f_lo > 0:
            lo, f_lo = m, f(m)
        else:
            hi = m
    return (lo + hi) / 2


# ---------------------------------------------------------------------------
# Marktpreis-Check (Kapitel 6.5, Stufe 1)
# ---------------------------------------------------------------------------

def marktpreis_check(kaufpreis: float, renovierung: float, vergleichsfaktor: float,
                     wohnflaeche: float) -> dict:
    vergleichswert = vergleichsfaktor * wohnflaeche
    abw = (kaufpreis + renovierung - vergleichswert) / vergleichswert
    stufe = "marktgerecht" if abw <= 0.05 else ("prüfen" if abw <= 0.15 else "überhöht")
    return {"vergleichswert": vergleichswert, "abweichung": abw, "einordnung": stufe}
