# Address-list evaluation

Counts are orders/notices from the Buildings Department's open data, per building:
- S24 closed: since 2024-05-01 (file downloaded 2026-12-15 UTC, 6,491 buildings)
- S24 issued: since 2023-05-01 (file downloaded 2026-12-15 UTC, 6,171 buildings)
- S26 closed: since 2024-05-01 (file downloaded 2026-12-15 UTC, 769 buildings)
- S26 issued: since 2023-05-01 (file downloaded 2026-12-15 UTC, 1,397 buildings)
- S26A closed: since start date not stated by the source (file downloaded 2026-12-15 UTC, 68 buildings)
- S26A issued: since 2023-05-01 (file downloaded 2026-12-15 UTC, 84 buildings)
- S28 closed: since 2024-05-01 (file downloaded 2026-12-15 UTC, 2,180 buildings)
- S28 issued: since 2023-05-01 (file downloaded 2026-12-15 UTC, 1,489 buildings)
- S30B closed: since 2024-05-01 (file downloaded 2026-12-15 UTC, 2,678 buildings)
- S30B issued: since 2023-05-01 (file downloaded 2026-12-15 UTC, 2,444 buildings)
- S30C closed: since 2024-05-01 (file downloaded 2026-12-15 UTC, 4,915 buildings)
- S30C issued: since 2023-05-01 (file downloaded 2026-12-15 UTC, 3,352 buildings)

Issued and closed counts start on different dates, so issued minus closed is not the number of outstanding orders.

| Ref | Input | Result | Building (EN / TC) | Blocks | OP date | Age | Orders | Note |
|---|---|---|---|---|---|---|---|---|
| A01 | Flat B, 12/F, Rondall Building, 15-16 Yiu Tung Street, Kowloon | matched (0.93) | 16 YIU TUNG ST RONDALL BUILDING / 耀東街16號 南都大廈 | Tower 233051 | 1966-02-08 | 60 | Tower: S24 2 issued / 3 closed; S30C 2 issued / 1 closed |  |
| A02 | Golden Building, 148 Fuk Wa Street, Sham Shui Po | matched (0.95) | 148 FUK WA ST GOLDEN BUILDING / 福華街148號 黃金大廈 | Tower 8455 | 1980-10-14 | 46 | Tower: S24 0 issued / 2 closed |  |
| A03 | Golden Building, Fuk Wa Street | needs review (0.85 vs 0.85) | best guess: 152 FUK WA ST GOLDEN BUILDING / 福華街152號 黃金大廈 | 8647 | unknown | unknown | unknown until confirmed | 4 building addresses score within 0.1 of each other; confirm which one. |
| A04 | Pearl Oriental Tower, 225 Nathan Road, Kowloon | matched (1.0) | 225 NATHAN RD PEARL ORIENTAL TOWER / 彌敦道225號 明珠廣場 | Tower 195597<br>Podium 195585 | 1993-04-07<br>1993-04-07 | 33<br>33 | Tower: S26A 1 issued / 0 closed; S30C 16 issued / 1 closed<br>Podium: S30C 11 issued / 1 closed |  |
| A05 | 九龍彌敦道225號明珠廣場 | matched (1.0) | 225 NATHAN RD PEARL ORIENTAL TOWER / 彌敦道225號 明珠廣場 | Tower 195597<br>Podium 195585 | 1993-04-07<br>1993-04-07 | 33<br>33 | Tower: S26A 1 issued / 0 closed; S30C 16 issued / 1 closed<br>Podium: S30C 11 issued / 1 closed |  |
| A06 | 香港太古城道8號太古城觀海臺東海閣15樓B室 | matched (1.0) | 8 TAIKOO SHING RD TAIKOO SHING KWUN HOI TERRACE TUNG HOI MANSION / 太古城道8號 太古城觀海臺 東海閣 | Tower 606844<br>Podium 606466 | 1985-04-04<br>1985-04-04 | 41<br>41 | Tower: S24 1 issued / 1 closed; S30C 0 issued / 1 closed<br>Podium: none in either window |  |
| A07 | Mei Foo Sun Chuen, Kowloon | needs review (0.67 vs 0.51) | best guess: MEI FOO SUN CHUEN - STAGE VII MEI FOO SUN CHUEN / 美孚新邨 | 5486399 | unknown | unknown | unknown until confirmed | Best guess shown; confirm before use. |
| A08 | Room 1203, Mai Hing Industrial Bldg, 16-18 Hing Yip St | matched (1.0) | 16/18 HING YIP ST MAI HING INDUSTRIAL BUILDING / 興業街16/18號 美興工業大廈 | Tower 2154701<br>Tower 2154847 | 1980-10-14<br>1980-10-14 | 46<br>46 | Tower: S24 1 issued / 0 closed; S28 0 issued / 1 closed; S30B 1 issued / 0 closed; S30C 125 issued / 119 closed<br>Tower: S30B 1 issued / 0 closed; S30C 114 issued / 112 closed |  |
| A09 | New Lucky House, 306 Nathan Road, Jordan | matched (0.95) | 306 NATHAN RD NEW LUCKY HOUSE / 彌敦道306號 華豐大廈 | Tower 1181246 | 1964-04-06 | 62 | Tower: S24 185 issued / 147 closed; S26 3 issued / 4 closed; S28 1 issued / 1 closed; S30B 4 issued / 9 closed; S30C 9 issued / 7 closed |  |
| A10 | Tak Lee Building, 993 King's Road, North Point, Hong Kong | matched (0.95) | 993 KING'S RD TAK LEE BUILDING / 英皇道993號 得利大廈 | Tower 836718<br>Podium 836537 | 1971-10-26<br>1971-10-26 | 55<br>55 | Tower: S24 121 issued / 6 closed; S28 2 issued / 1 closed; S30B 432 issued / 125 closed; S30C 612 issued / 118 closed<br>Podium: S24 50 issued / 1 closed; S30B 1 issued / 0 closed; S30C 33 issued / 6 closed |  |
| A11 | 11 York Road, Kowloon Tong | matched (0.95) | 11 YORK RD / 約道11號 | Tower 1008842 | unknown | unknown | Tower: none in either window |  |
| A12 | Rondal Bulding, 16 Yiu Tung St | needs review (0.63 vs 0.38) | best guess: 16 YIU TUNG ST RONDALL BUILDING / 耀東街16號 南都大廈 | 233051 | unknown | unknown | unknown until confirmed | Best guess shown; confirm before use. |
| A13 | 1 Nowhere Road, Hong Kong | not found | – | – | unknown | unknown | unknown | No building address fits. Records unknown. |
