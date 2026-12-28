# Grand Prix Circuit candidate22: Testliste für echte Hardware

Dateien: `dist/GrandPrixCircuit-Krill-Dali-Universal-candidate22.d64` (1541) und `.d81` (1581 und SD2IEC).
Eine Diskette für PAL und NTSC. Start: `LOAD"*",8,1` und `RUN`.

## Vor dem Test bitte notieren

- C64-Modell und Board (z. B. Brotkasten 250407, C64C 250469), PAL oder NTSC
- SID: 6581 oder 8580
- Laufwerk: 1541, 1541-II, 1571, 1581, SD2IEC, Pi1541, Ultimate/1541U, Kung Fu Flash o. ä., mit Firmware
- Steckmodule oder Speeder (JiffyDOS, Action Replay, Final Cartridge): besser ohne testen, sonst angeben
- Joystick in Port 2

Jede Zeile: **OK**, **Fehler** (was genau, ab welchem Bildschirm) oder **nicht getestet**.
Bei Fehlern hilft ein Handyfoto vom Bildschirm und die Angabe, ob ein Neustart mit
ausgeschaltetem Laufwerk hilft. Zum Speichern eine **beschreibbare Kopie** der Diskette nehmen,
nie das einzige Exemplar.

## 1. Laden und Menü

- [ ] Kaltstart lädt bis zum Trainermenü, auf PAL und auf NTSC das passende Spiel
- [ ] Menütasten T, 1 bis 6, M (nur PAL), D reagieren je einmal pro Druck
- [ ] D: alle sechs Anleitungsseiten, Blättern mit Leertaste, Cursor, Joystick; zurück mit RETURN oder Feuer
- [ ] F1 startet, Intro und Musik laufen (auf PAL mit M auch im NTSC-Tempo)

## 2. Rennen

- [ ] Practice, Single Race und Championship lassen sich wählen, Strecke lädt
- [ ] Ein ganzes Rennen fahren, danach ins Menü und ein zweites Rennen auf einer anderen Strecke
- [ ] Musik, Motorgeräusch und Sprachsamples normal (alle drei SID-Stimmen)
- [ ] Mit Trainer an im Rennen: F1, F3, F5, F7, SPACE (Turbo), RETURN (Autopilot)
      schalten mit grünem/rotem Rahmen; P pausiert, T schaltet die Musik
- [ ] Mit Trainer aus: F7 pausiert und F3 schaltet die Musik wie im Original

## 3. Speichern (beschreibbare Kopie)

- [ ] Ohne Trainer eine Bestzeit fahren und eintragen; nach Aus/An und Neuladen ist sie noch da
- [ ] Mit Trainer oder nach CTRL+C= (Entwicklertasten) wird keine Bestzeit geschrieben (so gewollt)
- [ ] Championship speichern und wieder laden
- [ ] Menütaste C löscht die Bestzeiten nach Y

## 4. Sonderfälle

- [ ] D81 auf einer echten 1581: Punkte 1 bis 3
- [ ] Schreibgeschützte Diskette (1541 und 1581): Meisterschaft speichern, danach mit "continue" weiter: das nächste Rennen lädt (bis candidate21 hing hier die 1581)
- [ ] Pi1541 oder Ultimate: Laden und Speichern
- [ ] SD2IEC mit der D81: Punkte 1 bis 3 (lädt langsamer, über die normalen KERNAL-Routinen; mit JiffyDOS bitte angeben)
- [ ] SD2IEC mit der D64: Statt des Spiels erscheint ein Hinweis, die D81 zu nehmen (so gewollt, die D64 ist voll)
- [ ] 6581 und 8580: Digis und Musik klingen richtig
