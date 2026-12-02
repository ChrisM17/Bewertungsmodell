# Bewertungsmodell für Wohnimmobilieninvestitionen

Entscheidungsmodell aus der Bachelorarbeit „Entwicklung eines finanzwirtschaftlichen
Bewertungsmodells für Wohnimmobilieninvestitionen“ (Hochschule Pforzheim).

## Dateien

| Datei | Inhalt |
|---|---|
| `rechenkern.py` | Rechenlogik nach Kapitel 6.3 (VoFi, Steuer, Ausgleichskonto, Kennzahlen, Ampel, Sensitivität, Marktpreis-Check) |
| `test_rechenkern.py` | 31 automatische Tests gegen die Kontrollrechnungen der Arbeit |
| `app.py` | Oberfläche (Streamlit) |
| `requirements.txt` | benötigte Python-Pakete |

## Starten auf dem eigenen Rechner

Voraussetzung: Python 3.10 oder neuer.

```
pip install -r requirements.txt
streamlit run app.py
```

Der Browser öffnet sich automatisch (Adresse http://localhost:8501).

## Tests ausführen

```
python -m pytest -v
```

## Online stellen (kostenlos)

1. Ordner in ein GitHub-Repository hochladen.
2. Auf https://share.streamlit.io mit GitHub anmelden, „New app“ wählen, Repository und `app.py` angeben.
3. Der erzeugte Link kann an Betreuer und Testpersonen weitergegeben werden.
