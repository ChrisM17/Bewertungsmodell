"""Automatische Tests des Rechenkerns gegen die Kontrollrechnungen der Arbeit.

Ausführen: python -m pytest -v
"""
from dataclasses import replace

import pytest

from rechenkern import (co2_kosten_auto, vermieteranteil_co2, Eingaben, afa_satz, ampel, berechne, break_even_jahr, etf_vergleich, irr,
                        kritische_etf_rendite, kritischer_wert,
                        verkaufsjahre,
                        marktpreis_check, zahlungsreihe_eigenkapital)

BASIS = Eingaben()                       # Beispielobjekt aus Kapitel 3
VOR_STEUERN = replace(BASIS, steuern=False)
EURO = 1.0                               # Toleranz: 1 €


# --- 1. Kontrollrechnung VoFi (Abschnitt 3.3) -------------------------------

def test_endvermoegen_nach_steuern():
    assert berechne(BASIS).endvermoegen == pytest.approx(136_740, abs=EURO)


def test_endvermoegen_vor_steuern():
    assert berechne(VOR_STEUERN).endvermoegen == pytest.approx(116_249, abs=EURO)


def test_vofi_rendite():
    assert round(berechne(BASIS).vofi_rendite * 100, 1) == 4.3
    assert round(berechne(VOR_STEUERN).vofi_rendite * 100, 1) == 2.6


def test_alternativanlage():
    assert berechne(VOR_STEUERN).endvermoegen_alternative == pytest.approx(115_208, abs=EURO)
    assert berechne(BASIS).endvermoegen_alternative == pytest.approx(108_007, abs=EURO)


@pytest.mark.parametrize("variante, soll", [
    ("ersparnis", 124_071), ("darlehen", 121_339), ("kontokorrent", 116_249)])
def test_ausgleichsvarianten(variante, soll):
    e = replace(VOR_STEUERN, ausgleich=variante)
    assert berechne(e).endvermoegen == pytest.approx(soll, abs=EURO)


# --- 2. Dynamische Vergleichskennzahlen (Abschnitt 3.4) ---------------------

def test_irr_eigenkapital():
    assert round(irr(zahlungsreihe_eigenkapital(BASIS)) * 100, 1) == 4.2
    assert round(irr(zahlungsreihe_eigenkapital(VOR_STEUERN)) * 100, 1) == 3.2


def test_irr_objekt():
    r = berechne(VOR_STEUERN)
    z = [-r.investition] + [j["miete"] - j["eigentuemerkosten"] - j["mietausfall"] for j in r.jahre]
    z[-1] += r.verkaufswert
    assert round(irr(z) * 100, 1) == 3.6


# --- 3. Finanzierung ---------------------------------------------------------

def test_darlehen_aus_eigenkapital():
    assert berechne(BASIS).darlehen == pytest.approx(240_000)


def test_tilgungsplan_konsistent():
    r = berechne(BASIS)
    assert r.darlehen - sum(j["tilgung"] for j in r.jahre) == pytest.approx(r.jahre[-1]["restschuld"])


def test_ausgleichskonto_konsistent():
    r = berechne(BASIS)
    summe = sum(j["cf_nach_steuer"] + j["zins_ausgleich"] for j in r.jahre)
    assert summe == pytest.approx(r.jahre[-1]["ausgleichskonto"])


def test_anschlusszins_hoeher_senkt_endvermoegen():
    e = replace(BASIS, zinsbindung=5, anschlusszins=BASIS.sollzins + 0.015)
    assert berechne(e).endvermoegen < berechne(BASIS).endvermoegen


def test_renovierung_ueber_darlehen():
    e = replace(BASIS, renovierung=("bad",), renovierung_finanzierung="darlehen")
    r = berechne(e)
    assert r.darlehen == pytest.approx(240_000 + 18_000)
    assert r.eigenkapital_eingesetzt == pytest.approx(90_000)


# --- 4. Bewirtschaftung: Hausgeld-Regel (Abschnitt 6.3) ---------------------

def test_laufende_kosten_basis_20_prozent():
    j1 = berechne(BASIS).jahre[0]
    assert j1["eigentuemerkosten"] + j1["mietausfall"] == pytest.approx(2_400)


def test_hausgeld_hoeher_als_untergrenze():
    assert berechne(BASIS).jahre[0]["eigentuemerkosten"] == pytest.approx(2_160)


def test_hausgeld_niedrig_untergrenze_greift():
    e = replace(BASIS, hausgeld_monat=300)
    assert berechne(e).jahre[0]["eigentuemerkosten"] == pytest.approx(429 + 14 * 75)


def test_keine_doppelerfassung():
    """Eigentümerkosten nie größer als der höhere der beiden Ansätze."""
    for hg in (0, 150, 300, 450, 800):
        e = replace(BASIS, hausgeld_monat=hg)
        k = berechne(e).jahre[0]["eigentuemerkosten"]
        assert k == pytest.approx(max(0.4 * 12 * hg, 429 + 14 * 75))


# --- 5. Steuer ---------------------------------------------------------------

@pytest.mark.parametrize("baujahr, satz", [(1900, 0.025), (1990, 0.02), (2024, 0.03)])
def test_afa_satz(baujahr, satz):
    assert afa_satz(baujahr) == satz


def test_fuenfzehn_prozent_grenze():
    grenze_brutto = 0.15 * 0.75 * 330_000 * 1.19
    unter = berechne(replace(BASIS, renovierung_sonstiges=grenze_brutto - 100))
    ueber = berechne(replace(BASIS, renovierung_sonstiges=grenze_brutto + 100))
    assert not unter.anschaffungsnah and ueber.anschaffungsnah
    assert ueber.afa_jahr > berechne(BASIS).afa_jahr


def test_erhaltungsaufwand_sofort_abziehbar():
    r = berechne(replace(BASIS, renovierung_sonstiges=10_000))
    differenz = berechne(BASIS).jahre[0]["steuer"] - r.jahre[0]["steuer"]
    assert differenz == pytest.approx(10_000 * 0.42)


def test_kueche_eigene_afa_zehn_jahre():
    r = berechne(replace(BASIS, renovierung=("kueche",)))
    differenz = berechne(BASIS).jahre[0]["steuer"] - r.jahre[0]["steuer"]
    assert differenz == pytest.approx(10_000 / 10 * 0.42)
    assert not r.anschaffungsnah


def test_veraeusserung_innerhalb_zehnjahresfrist():
    assert berechne(replace(BASIS, haltedauer=9)).veraeusserungsteuer > 0
    assert berechne(BASIS).veraeusserungsteuer == 0


# --- 6. Wert, Analyse und Marktpreis-Check ----------------------------------

def test_exit_faktor_entspricht_wertentwicklung():
    e = replace(BASIS, exit_faktor_delta=0.0)
    assert berechne(e).verkaufswert == pytest.approx(berechne(BASIS).verkaufswert)


def test_ampel_beispielobjekt():
    assert ampel(BASIS) == "gelb"


def test_kritische_wertentwicklung():
    w = kritischer_wert(BASIS, "wertentwicklung", -0.1, 0.1)
    assert berechne(replace(BASIS, wertentwicklung=w)).vorteil == pytest.approx(0, abs=EURO)


@pytest.mark.parametrize("kp, stufe", [(300_000, "marktgerecht"), (320_000, "prüfen"),
                                       (350_000, "überhöht")])
def test_marktpreis_check(kp, stufe):
    assert marktpreis_check(kp, 0, 3_900, 75)["einordnung"] == stufe


# --- 7. Break-even nach Verkaufsjahr (Abschnitt 6.4) ------------------------

def test_verkaufsjahre_entspricht_einzelrechnung():
    reihe = verkaufsjahre(BASIS, 20)
    assert reihe[9]["vorteil"] == pytest.approx(berechne(BASIS).vorteil)
    assert reihe[19]["vorteil"] == pytest.approx(berechne(replace(BASIS, haltedauer=20)).vorteil)


def test_break_even_beispielobjekt_jahr_10():
    assert break_even_jahr(BASIS) == 10


def test_break_even_ohne_vorteil():
    assert break_even_jahr(replace(BASIS, wertentwicklung=-0.03)) is None


# --- 8. ETF-Vergleich ---------------------------------------------------------

def test_etf_endvermoegen_nach_steuern():
    wert = 90_000 * 1.058 ** 10
    soll = wert - (wert - 90_000) * 0.7 * 0.26375
    assert etf_vergleich(BASIS)["endvermoegen"] == pytest.approx(soll)


def test_etf_vor_steuern_ohne_steuer():
    r = etf_vergleich(VOR_STEUERN)
    assert r["steuer"] == 0 and r["endvermoegen"] == pytest.approx(90_000 * 1.058 ** 10)


def test_kritische_etf_rendite_gleichstand():
    x = kritische_etf_rendite(BASIS)
    ev = etf_vergleich(replace(BASIS, etf_rendite=x))["endvermoegen"]
    assert ev == pytest.approx(berechne(BASIS).endvermoegen, abs=EURO)


def test_sichere_alternative_getrennt_vom_kontozins():
    e = replace(BASIS, alternative_zins=0.03)
    assert berechne(e).endvermoegen == pytest.approx(berechne(BASIS).endvermoegen)
    assert berechne(e).endvermoegen_alternative > berechne(BASIS).endvermoegen_alternative


# --- 9. Liquiditätsreserve ----------------------------------------------------

def test_reserve_null_aendert_nichts():
    assert berechne(replace(BASIS, liquiditaetsreserve=0)).endvermoegen == pytest.approx(136_740, abs=EURO)


def test_reserve_startet_auf_ausgleichskonto():
    e = replace(BASIS, liquiditaetsreserve=20_000)
    r, b = berechne(e), berechne(BASIS)
    assert r.eigenkapital_eingesetzt == pytest.approx(110_000)
    assert r.jahre[0]["zins_ausgleich"] == pytest.approx(20_000 * 0.025)
    assert r.endvermoegen_alternative > b.endvermoegen_alternative


def test_reserve_reicht_bis():
    r = berechne(replace(BASIS, liquiditaetsreserve=10_000))
    t = r.reserve_reicht_bis
    assert t is not None and r.jahre[t - 1]["ausgleichskonto"] >= 0 and r.jahre[t]["ausgleichskonto"] < 0


def test_renovierung_aus_reserve():
    e = replace(BASIS, liquiditaetsreserve=30_000, renovierung=("bad",), renovierung_finanzierung="reserve")
    r = berechne(e)
    assert r.eigenkapital_eingesetzt == pytest.approx(120_000)
    assert r.darlehen == pytest.approx(240_000)
    assert r.jahre[0]["zins_ausgleich"] == pytest.approx((30_000 - 18_000) * 0.025)


# --- 10. Energie (Abschnitt 4.6) ------------------------------------------------

def test_ohne_energieangabe_unveraendert():
    assert co2_kosten_auto(BASIS)["kosten"] == 0
    assert berechne(BASIS).endvermoegen == pytest.approx(136_740, abs=EURO)


@pytest.mark.parametrize("kg, anteil", [(11.9, 0.0), (12.0, 0.10), (23.1, 0.30), (51.9, 0.80), (52.0, 0.95)])
def test_stufenmodell_co2kostaufg(kg, anteil):
    assert vermieteranteil_co2(kg) == anteil


def test_co2_kosten_klasse_d_gas():
    c = co2_kosten_auto(replace(BASIS, energieklasse="D"))
    assert c["anteil"] == 0.30
    assert c["kosten"] == pytest.approx(115 * 75 * 0.201 / 1000 * 60 * 0.30)


def test_waermepumpe_keine_co2_kosten():
    assert co2_kosten_auto(replace(BASIS, energieklasse="G", heizung="waermepumpe"))["kosten"] == 0


def test_neue_fossile_heizung_haelftig():
    assert co2_kosten_auto(replace(BASIS, energieklasse="H", neue_fossile_heizung=True))["anteil"] == 0.5


def test_brown_discount_ab_klasse_f():
    assert berechne(replace(BASIS, energieklasse="E")).verkaufswert == pytest.approx(300_000 * 1.015 ** 10)
    assert berechne(replace(BASIS, energieklasse="F")).verkaufswert == pytest.approx(300_000 * 1.010 ** 10)
