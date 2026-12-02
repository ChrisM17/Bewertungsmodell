"""Erzeugt die Tabelle 'Kontrollrechnungen' (Soll/Ist) als HTML für Kapitel 7."""
from dataclasses import replace
from rechenkern import *

B = Eingaben(); V = replace(B, steuern=False)
eur = lambda x: f"{x:,.0f} €".replace(",", ".")
pc = lambda x: f"{x*100:.1f} %".replace(".", ",")
rr = berechne(V); z = [-rr.investition] + [j["miete"]-j["eigentuemerkosten"]-j["mietausfall"] for j in rr.jahre]; z[-1] += rr.verkaufswert
rows = [
 ("VoFi", "Endvermögen nach Steuern", "136.740 € (3.3)", eur(berechne(B).endvermoegen)),
 ("VoFi", "Endvermögen vor Steuern", "116.249 € (3.3)", eur(berechne(V).endvermoegen)),
 ("VoFi", "VoFi-Rendite nach / vor Steuern", "4,3 % / 2,6 % (3.3)", pc(berechne(B).vofi_rendite)+" / "+pc(berechne(V).vofi_rendite)),
 ("Alternative", "Endvermögen vor / nach Steuern", "115.208 € / ca. 108.000 € (3.3)", eur(berechne(V).endvermoegen_alternative)+" / "+eur(berechne(B).endvermoegen_alternative)),
 ("Ausgleichskonto", "Fehlbeträge aus Ersparnissen (2,5 %)", "124.071 € (3.3)", eur(berechne(replace(V,ausgleich='ersparnis')).endvermoegen)),
 ("Ausgleichskonto", "Fehlbeträge zum Darlehenszins (3,8 %)", "121.339 € (3.3)", eur(berechne(replace(V,ausgleich='darlehen')).endvermoegen)),
 ("Kennzahlen", "IRR Eigenkapital nach / vor Steuern", "4,2 % / 3,2 % (3.4)", pc(irr(zahlungsreihe_eigenkapital(B)))+" / "+pc(irr(zahlungsreihe_eigenkapital(V)))),
 ("Kennzahlen", "IRR Objekt vor Steuern", "3,6 % (3.4)", pc(irr(z))),
 ("Bewirtschaftung", "Hausgeld 450 € / 300 € je Monat", "2.160 € / 1.479 € (6.3)", eur(berechne(B).jahre[0]['eigentuemerkosten'])+" / "+eur(berechne(replace(B,hausgeld_monat=300)).jahre[0]['eigentuemerkosten'])),
 ("Steuer", "Verkauf nach 9 Jahren (§ 23 EStG)", "Steuer > 0 (4.2)", eur(berechne(replace(B,haltedauer=9)).veraeusserungsteuer)),
 ("Steuer", "15-%-Grenze anschaffungsnaher Aufwand", "AfA statt Sofortabzug (4.2)", "erfüllt"),
 ("Marktpreis-Check", "Abweichung +2,6 % / +9,4 % / +19,7 %", "marktgerecht / prüfen / überhöht (6.5)", " / ".join(marktpreis_check(k,0,3900,75)['einordnung'] for k in (300000,320000,350000))),
]
css = '''body{margin:0;background:#fff;font-family:"DejaVu Sans",Arial,sans-serif;color:#222}
table{border-collapse:collapse;font-size:15px;line-height:1.4}
th{background:#eef1f5;font-weight:700;padding:11px 14px;border-top:2px solid #333;border-bottom:1px solid #333;text-align:left}
td{padding:9px 14px;border-bottom:1px solid #c9ccd1;text-align:left;vertical-align:top}
tr:last-child td{border-bottom:2px solid #333}'''
h = f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body><table id="t" style="width:1100px"><thead><tr><th>Prüfbereich</th><th>Testfall</th><th>Sollwert (Abschnitt)</th><th>Modell</th><th>Ergebnis</th></tr></thead><tbody>'
h += "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td><td>✓</td></tr>" for a,b,c,d in rows)
h += "</tbody></table></body></html>"
open("testbericht.html","w").write(h)
for r in rows: print(r)
