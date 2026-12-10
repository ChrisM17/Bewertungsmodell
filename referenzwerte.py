"""Referenzwerte für den Marktpreis-Check: durchschnittliche Kaufpreise von Eigentumswohnungen
im Bestand (Wiederverkauf) in €/m² Wohnfläche, je größte Stadt eines Bundeslandes.

Wichtig: Durchschnittswerte, keine Vergleichsfaktoren nach § 20 ImmoWertV. Sie berücksichtigen weder
Baujahr noch Lage innerhalb der Stadt noch Ausstattung. Jährlich prüfen und aktualisieren.
wert = None: noch kein geprüfter amtlicher Wert hinterlegt.
"""

_GA_STGT_HUG = ("Gutachterausschuss Stuttgart, Vortrag „Stuttgarter Grundstücksmarkt“ bei Haus & Grund, "
                "28.03.2026, Folie „Stuttgart im Vergleich der BIG 7“")

REFERENZWERTE = [
    # (Bundesland, Stadt/Bereich, €/m², Jahr, Quelle)
    ("Baden-Württemberg", "Stuttgart (gesamt)", 4250, 2025,
     "Landeshauptstadt Stuttgart, Pressemitteilung des Gutachterausschusses vom 10.02.2026"),
    ("Baden-Württemberg", "Stuttgart, Bereich Mitte (Innenstadtbezirke, Botnang, Kaltental)", 4670, 2024,
     "Landeshauptstadt Stuttgart, Pressemitteilung des Gutachterausschusses vom Februar 2025"),
    ("Bayern", "München", 8150, 2025, _GA_STGT_HUG),
    ("Berlin", "Berlin", 4751, 2025, _GA_STGT_HUG),
    ("Brandenburg", "Potsdam", None, None, "Grundstücksmarktbericht Gutachterausschuss Potsdam"),
    ("Bremen", "Bremen", None, None, "Grundstücksmarktbericht Gutachterausschuss Bremen"),
    ("Hamburg", "Hamburg", 5761, 2025, _GA_STGT_HUG),
    ("Hessen", "Frankfurt am Main", 5550, 2025, _GA_STGT_HUG),
    ("Mecklenburg-Vorpommern", "Rostock", None, None, "Grundstücksmarktbericht Gutachterausschuss Rostock"),
    ("Niedersachsen", "Hannover", None, None, "Grundstücksmarktbericht Gutachterausschuss Hameln-Hannover"),
    ("Nordrhein-Westfalen", "Köln", 4407, 2025, _GA_STGT_HUG),
    ("Rheinland-Pfalz", "Mainz", None, None, "Grundstücksmarktbericht Gutachterausschuss Mainz"),
    ("Saarland", "Saarbrücken", None, None, "Grundstücksmarktbericht Gutachterausschuss Saarbrücken"),
    ("Sachsen", "Leipzig", None, None, "Grundstücksmarktbericht Gutachterausschuss Leipzig"),
    ("Sachsen-Anhalt", "Halle (Saale)", None, None, "Grundstücksmarktbericht Gutachterausschuss Sachsen-Anhalt"),
    ("Schleswig-Holstein", "Kiel", None, None, "Grundstücksmarktbericht Gutachterausschuss Kiel"),
    ("Thüringen", "Erfurt", None, None, "Grundstücksmarktbericht Gutachterausschuss Erfurt"),
]
