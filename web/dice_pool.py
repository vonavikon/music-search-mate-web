"""Ready list of tracks for the "Surprise me" die.

The die on the front end picks a phrase from DICE_POOL (web/static/app.js)
and sends its number as the dice=N parameter. For every phrase and
language this module holds tracks checked in advance: official audio on
YouTube, the video title matches the track title, the video is available
and has sound. The check: a search by two queries, cleaning the title of
"Official Audio" markers and years, filtering out concerts, remixes and
covers, a full metadata sample.

The choice is fair: uniformly among the tracks not shown yet (exclude is
the die's show history, it lives in the browser and arrives in the same
parameter as the "Nope" exclusions); once everything has been shown,
uniformly from the whole list.

There is no personal history on the site: the server remembers nothing
about the visitor's taste.

The list is data, not logic: a track is replaced here by editing one line.
"""
from __future__ import annotations

import secrets

# ---- BEGIN DATA (generated, do not edit by hand) ----
# Key: (phrase number, language). A track holds video_id, artist and track (as on the release),
# title (as on YouTube, "Artist - Title"), channel, duration in seconds.
# 419 entries checked; 76 sets.
DICE_TRACKS: dict[tuple[int, str], tuple[dict, ...]] = {
    (1, "en"): (
        {"video_id": "z5rRZdiu1UE", "artist": "Beastie Boys", "track": "Sabotage", "title": "Beastie Boys - Sabotage", "channel": "BeastieBoys", "duration": 183},
        {"video_id": "AqEW53Ui2no", "artist": "Deep Purple", "track": "Highway Star", "title": "Deep Purple - Highway Star", "channel": "Deep Purple Official", "duration": 442},
        {"video_id": "6dM2uzunIXs", "artist": "Janis Joplin", "track": "Mercedes Benz", "title": "Janis Joplin - Mercedes Benz", "channel": "Janis Joplin", "duration": 107},
        {"video_id": "LbNiVGUVGDU", "artist": "Tomoyasu Hotei", "track": "Battle Without Honor or Humanity", "title": "Tomoyasu Hotei - Battle Without Honor or Humanity", "channel": "HOTEI", "duration": 150},
        {"video_id": "Y4QbJRAWvRU", "artist": "Yello", "track": "The Race", "title": "Yello - The Race", "channel": "Yello", "duration": 222},
        {"video_id": "djV11Xbc914", "artist": "a-ha", "track": "Take on Me", "title": "a-ha - Take on Me", "channel": "a-ha", "duration": 244},
    ),
    (1, "ru"): (
        {"video_id": "QBFoxV8GVIk", "artist": "Giorgio Moroder", "track": "The Chase", "title": "Giorgio Moroder - The Chase", "channel": "Giorgio Moroder", "duration": 247},
        {"video_id": "RVNMZA6lbT8", "artist": "Tomoyasu Hotei", "track": "Battle Without Honor or Humanity", "title": "Tomoyasu Hotei - Battle Without Honor or Humanity", "channel": "HOTEI", "duration": 150},
        {"video_id": "Y4QbJRAWvRU", "artist": "Yello", "track": "The Race", "title": "Yello - The Race", "channel": "Yello", "duration": 222},
        {"video_id": "djV11Xbc914", "artist": "a-ha", "track": "Take on Me", "title": "a-ha - Take on Me", "channel": "a-ha", "duration": 244},
        {"video_id": "1KRmp-HOxCU", "artist": "Весёлые ребята", "track": "Автомобили", "title": "Весёлые ребята - Автомобили", "channel": "Vesyolye Rebyata - Topic", "duration": 182},
        {"video_id": "6cw-vz7vS-8", "artist": "Машина времени", "track": "Поворот", "title": "Машина времени - Поворот", "channel": "Машина Времени", "duration": 227},
    ),
    (2, "en"): (
        {"video_id": "YUX8fUrKRNU", "artist": "Air", "track": "La Femme d'Argent", "title": "Air - La Femme d'Argent", "channel": "AIRfrenchbandofficial", "duration": 427},
        {"video_id": "SjcLBCGxKBg", "artist": "Boards of Canada", "track": "Roygbiv", "title": "Boards of Canada - Roygbiv", "channel": "Docks Of Foxes", "duration": 152},
        {"video_id": "pDJKgi2e-Aw", "artist": "Hot Chip", "track": "Over and Over", "title": "Hot Chip - Over and Over", "channel": "Hot Chip", "duration": 234},
        {"video_id": "QpxFcMYRV08", "artist": "Moderat", "track": "A New Error", "title": "Moderat - A New Error", "channel": "Moderat", "duration": 367},
        {"video_id": "6QImCMjW-PM", "artist": "St Germain", "track": "Rose Rouge", "title": "St Germain - Rose Rouge", "channel": "St Germain Official", "duration": 417},
        {"video_id": "ibuSxgL83dE", "artist": "Todd Terje", "track": "Johnny and Mary", "title": "Todd Terje - Johnny and Mary", "channel": "Todd Terje", "duration": 415},
    ),
    (2, "ru"): (
        {"video_id": "S0Q4gqBUs7c", "artist": "Bonobo", "track": "Kerala", "title": "Bonobo - Kerala", "channel": "Bonobo", "duration": 243},
        {"video_id": "13EifDb4GYs", "artist": "Moby", "track": "Porcelain", "title": "Moby - Porcelain", "channel": "Moby", "duration": 190},
        {"video_id": "W8VdVY8diqs", "artist": "Tycho", "track": "Awake", "title": "Tycho - Awake", "channel": "Tycho", "duration": 284},
        {"video_id": "U_OKigBRqBI", "artist": "Zero 7", "track": "Destiny", "title": "Zero 7 - Destiny", "channel": "Zero 7", "duration": 227},
    ),
    (3, "en"): (
        {"video_id": "q3lpoGABH6A", "artist": "Dance With the Dead", "track": "Andromeda", "title": "Dance With the Dead - Andromeda", "channel": "dancewiththedead", "duration": 300},
        {"video_id": "iGBEUDTZjTA", "artist": "Home", "track": "Native", "title": "Home - Native", "channel": "Home - Topic", "duration": 242},
        {"video_id": "ouy1Y9XnP38", "artist": "Perturbator", "track": "Humans Are Such Easy Prey", "title": "Perturbator - Humans Are Such Easy Prey", "channel": "KręciołaTV", "duration": 280},
        {"video_id": "UiSB2Fbw9gs", "artist": "The Midnight", "track": "Days of Thunder", "title": "The Midnight - Days of Thunder", "channel": "The Midnight", "duration": 313},
        {"video_id": "_Ci0Kgdpgsw", "artist": "Timecop1983", "track": "On the Run", "title": "Timecop1983 - On the Run", "channel": "Timecop1983", "duration": 301},
    ),
    (3, "ru"): (
        {"video_id": "wy9r2qeouiQ", "artist": "Carpenter Brut", "track": "Turbo Killer", "title": "Carpenter Brut - Turbo Killer", "channel": "Carpenter Brut", "duration": 209},
        {"video_id": "-nC5TBv3sfU", "artist": "Gunship", "track": "Tech Noir", "title": "Gunship - Tech Noir", "channel": "GUNSHIPMUSIC", "duration": 319},
        {"video_id": "XdTfA18TvkY", "artist": "Home", "track": "Resonance", "title": "Home - Resonance", "channel": "Home", "duration": 213},
        {"video_id": "rGfGwhkby2c", "artist": "The Midnight", "track": "Los Angeles", "title": "The Midnight - Los Angeles", "channel": "The Midnight", "duration": 389},
    ),
    (4, "en"): (
        {"video_id": "pRHbplrNkOA", "artist": "Frank Yankovic", "track": "Just Because", "title": "Frank Yankovic - Just Because", "channel": "Frankie Yankovic - Topic", "duration": 189},
        {"video_id": "U4axseV8k4s", "artist": "Jaromír Vejvoda", "track": "Rosamunde", "title": "Jaromír Vejvoda - Rosamunde", "channel": "Arturo Himmer - Topic", "duration": 185},
        {"video_id": "_SdUjaN4psw", "artist": "Johann Strauss II", "track": "Tritsch-Tratsch-Polka", "title": "Johann Strauss II - Tritsch-Tratsch-Polka", "channel": "Vienna Strauss Philharmonic Orchestra - Topic", "duration": 164},
        {"video_id": "j363KGUNuQA", "artist": "The Andrews Sisters", "track": "Beer Barrel Polka", "title": "The Andrews Sisters - Beer Barrel Polka", "channel": "The Andrews Sisters Brasil", "duration": 171},
        {"video_id": "MRJILK3NxSM", "artist": "Weird Al Yankovic", "track": "Polka Face!", "title": "Weird Al Yankovic - Polka Face!", "channel": "alyankovic", "duration": 287},
    ),
    (4, "ru"): (
        {"video_id": "pRHbplrNkOA", "artist": "Frank Yankovic", "track": "Just Because", "title": "Frank Yankovic - Just Because", "channel": "Frankie Yankovic - Topic", "duration": 189},
        {"video_id": "U4axseV8k4s", "artist": "Jaromír Vejvoda", "track": "Rosamunde", "title": "Jaromír Vejvoda - Rosamunde", "channel": "Arturo Himmer - Topic", "duration": 185},
        {"video_id": "moeECFsraik", "artist": "Johann Strauss II", "track": "Tritsch-Tratsch-Polka", "title": "Johann Strauss II - Tritsch-Tratsch-Polka", "channel": "France Musique concerts", "duration": 188},
        {"video_id": "j363KGUNuQA", "artist": "The Andrews Sisters", "track": "Beer Barrel Polka", "title": "The Andrews Sisters - Beer Barrel Polka", "channel": "The Andrews Sisters Brasil", "duration": 171},
        {"video_id": "MRJILK3NxSM", "artist": "Weird Al Yankovic", "track": "Polka Face!", "title": "Weird Al Yankovic - Polka Face!", "channel": "alyankovic", "duration": 287},
    ),
    (5, "en"): (
        {"video_id": "1iHhWh9FtsQ", "artist": "Bob Dylan", "track": "Don't Think Twice, It's All Right", "title": "Bob Dylan - Don't Think Twice, It's All Right", "channel": "Bob Dylan", "duration": 219},
        {"video_id": "ohk3DP5fMCg", "artist": "Leonard Cohen", "track": "Famous Blue Raincoat", "title": "Leonard Cohen - Famous Blue Raincoat", "channel": "Leonard Cohen", "duration": 312},
        {"video_id": "364qY0Oz-xs", "artist": "Neil Young", "track": "Only Love Can Break Your Heart", "title": "Neil Young - Only Love Can Break Your Heart", "channel": "neilyoungchannel", "duration": 189},
        {"video_id": "K6qj09OHvjw", "artist": "Pink Floyd", "track": "Wish You Were Here", "title": "Pink Floyd - Wish You Were Here", "channel": "Pink Floyd", "duration": 340},
        {"video_id": "XFkzRNyygfk", "artist": "Radiohead", "track": "Creep", "title": "Radiohead - Creep", "channel": "Radiohead", "duration": 237},
        {"video_id": "UmFFTkjs-O0", "artist": "The Cure", "track": "Pictures of You", "title": "The Cure - Pictures of You", "channel": "The Cure", "duration": 504},
    ),
    (5, "ru"): (
        {"video_id": "W-YSYFkRNvg", "artist": "Агата Кристи", "track": "Как на войне", "title": "Агата Кристи - Как на войне", "channel": "Агата Кристи", "duration": 242},
        {"video_id": "mLVVpameowY", "artist": "Би-2", "track": "Полковнику никто не пишет", "title": "Би-2 - Полковнику никто не пишет", "channel": "Би-2", "duration": 294},
        {"video_id": "tDaww927zgk", "artist": "Вячеслав Добрынин", "track": "Не сыпь мне соль на рану", "title": "Вячеслав Добрынин - Не сыпь мне соль на рану", "channel": "Vyacheslav Dobrynin", "duration": 211},
        {"video_id": "uZ3hm4GfVrQ", "artist": "ДДТ", "track": "Это всё", "title": "ДДТ - Это всё", "channel": "officialddt", "duration": 473},
        {"video_id": "Jn1kng-nFuY", "artist": "Земфира", "track": "Искала", "title": "Земфира - Искала", "channel": "Zemfira", "duration": 211},
        {"video_id": "4owHHfZBsyI", "artist": "Наутилус Помпилиус", "track": "Крылья", "title": "Наутилус Помпилиус - Крылья", "channel": "Наутилус Помпилиус - Topic", "duration": 226},
    ),
    (6, "en"): (
        {"video_id": "cGvZyrhObrg", "artist": "Depeche Mode", "track": "In Your Room", "title": "Depeche Mode - In Your Room", "channel": "Depeche Mode", "duration": 290},
        {"video_id": "1V4AscLidWg", "artist": "HIM", "track": "Join Me in Death", "title": "HIM - Join Me in Death", "channel": "HIM", "duration": 215},
        {"video_id": "ELj1yXR12bE", "artist": "Nine Inch Nails", "track": "Something I Can Never Have", "title": "Nine Inch Nails - Something I Can Never Have", "channel": "Nine Inch Nails", "duration": 355},
        {"video_id": "OMaycNcPsHI", "artist": "Placebo", "track": "Every You Every Me", "title": "Placebo - Every You Every Me", "channel": "PLACEBO", "duration": 215},
        {"video_id": "srN1GsnBui8", "artist": "Rammstein", "track": "Seemann", "title": "Rammstein - Seemann", "channel": "Rammstein Official", "duration": 258},
        {"video_id": "xD5No_JRrZw", "artist": "Type O Negative", "track": "Love You to Death", "title": "Type O Negative - Love You to Death", "channel": "Roadrunner Records", "duration": 290},
    ),
    (6, "ru"): (
        {"video_id": "1V4AscLidWg", "artist": "HIM", "track": "Join Me in Death", "title": "HIM - Join Me in Death", "channel": "HIM", "duration": 215},
        {"video_id": "ELj1yXR12bE", "artist": "Nine Inch Nails", "track": "Something I Can Never Have", "title": "Nine Inch Nails - Something I Can Never Have", "channel": "Nine Inch Nails", "duration": 355},
        {"video_id": "X5DY4yxu7_8", "artist": "Rammstein", "track": "Frühling in Paris", "title": "Rammstein - Frühling in Paris", "channel": "Rammstein Official", "duration": 285},
        {"video_id": "LIPc1cfS-oQ", "artist": "Rammstein", "track": "Ohne dich", "title": "Rammstein - Ohne dich", "channel": "Rammstein Official", "duration": 358},
        {"video_id": "xD5No_JRrZw", "artist": "Type O Negative", "track": "Love You to Death", "title": "Type O Negative - Love You to Death", "channel": "Roadrunner Records", "duration": 290},
        {"video_id": "1YOovPkiMrk", "artist": "Unheilig", "track": "Geboren um zu leben", "title": "Unheilig - Geboren um zu leben", "channel": "Unheilig", "duration": 236},
    ),
    (7, "en"): (
        {"video_id": "ub747pprmJ8", "artist": "Fatboy Slim", "track": "Right Here, Right Now", "title": "Fatboy Slim - Right Here, Right Now", "channel": "Fatboy Slim", "duration": 229},
        {"video_id": "m-uztVX6QFQ", "artist": "Groove Armada", "track": "At the River", "title": "Groove Armada - At the River", "channel": "Groove Armada", "duration": 214},
        {"video_id": "xqe6TF2y8i4", "artist": "Nick Drake", "track": "Pink Moon", "title": "Nick Drake - Pink Moon", "channel": "Nick Drake", "duration": 180},
        {"video_id": "VBCDiYFMD8s", "artist": "Propellerheads", "track": "Spybreak!", "title": "Propellerheads - Spybreak!", "channel": "Propellerheads - Topic", "duration": 420},
        {"video_id": "CU3mc0yvRNk", "artist": "The Dandy Warhols", "track": "Bohemian Like You", "title": "The Dandy Warhols - Bohemian Like You", "channel": "The Dandy Warhols", "duration": 212},
        {"video_id": "XiMrrleH_hI", "artist": "Underworld", "track": "Born Slippy (Nuxx)", "title": "Underworld - Born Slippy (Nuxx)", "channel": "Underworld", "duration": 267},
    ),
    (7, "ru"): (
        {"video_id": "ub747pprmJ8", "artist": "Fatboy Slim", "track": "Right Here, Right Now", "title": "Fatboy Slim - Right Here, Right Now", "channel": "Fatboy Slim", "duration": 229},
        {"video_id": "m-uztVX6QFQ", "artist": "Groove Armada", "track": "At the River", "title": "Groove Armada - At the River", "channel": "Groove Armada", "duration": 214},
        {"video_id": "xqe6TF2y8i4", "artist": "Nick Drake", "track": "Pink Moon", "title": "Nick Drake - Pink Moon", "channel": "Nick Drake", "duration": 180},
        {"video_id": "VBCDiYFMD8s", "artist": "Propellerheads", "track": "Spybreak!", "title": "Propellerheads - Spybreak!", "channel": "Propellerheads - Topic", "duration": 420},
        {"video_id": "t6twhXA1Gyw", "artist": "The Crystal Method", "track": "Busy Child", "title": "The Crystal Method - Busy Child", "channel": "The Crystal Method", "duration": 255},
        {"video_id": "XiMrrleH_hI", "artist": "Underworld", "track": "Born Slippy (Nuxx)", "title": "Underworld - Born Slippy (Nuxx)", "channel": "Underworld", "duration": 267},
    ),
    (8, "en"): (
        {"video_id": "5qm8PH4xAss", "artist": "50 Cent", "track": "In da Club", "title": "50 Cent - In da Club", "channel": "50 Cent", "duration": 248},
        {"video_id": "fGx6K90TmCI", "artist": "DMX", "track": "X Gon' Give It to Ya", "title": "DMX - X Gon' Give It to Ya", "channel": "DMX", "duration": 219},
        {"video_id": "Obim8BYGnOE", "artist": "Eminem", "track": "Till I Collapse", "title": "Eminem - Till I Collapse", "channel": "EminemMusic", "duration": 298},
        {"video_id": "L53gjP-TtGE", "artist": "Kanye West", "track": "Power", "title": "Kanye West - Power", "channel": "Kanye West", "duration": 102},
        {"video_id": "NLZRYQMLDW4", "artist": "Kendrick Lamar", "track": "DNA.", "title": "Kendrick Lamar - DNA.", "channel": "Kendrick Lamar", "duration": 286},
        {"video_id": "pZG7IK99OvI", "artist": "Ludacris", "track": "Stand Up", "title": "Ludacris - Stand Up", "channel": "Ludacris", "duration": 214},
    ),
    (8, "ru"): (
        {"video_id": "tSLQTfsmrkY", "artist": "Big Baby Tape", "track": "Gimme the Loot", "title": "Big Baby Tape - Gimme the Loot", "channel": "Big Baby Tape", "duration": 141},
        {"video_id": "fGx6K90TmCI", "artist": "DMX", "track": "X Gon' Give It to Ya", "title": "DMX - X Gon' Give It to Ya", "channel": "DMX", "duration": 219},
        {"video_id": "Obim8BYGnOE", "artist": "Eminem", "track": "Till I Collapse", "title": "Eminem - Till I Collapse", "channel": "EminemMusic", "duration": 298},
        {"video_id": "L53gjP-TtGE", "artist": "Kanye West", "track": "Power", "title": "Kanye West - Power", "channel": "Kanye West", "duration": 102},
        {"video_id": "NLZRYQMLDW4", "artist": "Kendrick Lamar", "track": "DNA.", "title": "Kendrick Lamar - DNA.", "channel": "Kendrick Lamar", "duration": 286},
        {"video_id": "C3qY8yRtu-w", "artist": "Оксимирон", "track": "Где нас нет", "title": "Оксимирон - Где нас нет", "channel": "oxxxymironofficial", "duration": 266},
    ),
    (9, "en"): (
        {"video_id": "q0WSkffWI-I", "artist": "Bill Evans", "track": "Time Remembered", "title": "Bill Evans - Time Remembered", "channel": "Bill Evans", "duration": 362},
        {"video_id": "gkdFmq4Nnmk", "artist": "Duke Ellington", "track": "In a Sentimental Mood", "title": "Duke Ellington - In a Sentimental Mood", "channel": "Duke Ellington - Topic", "duration": 257},
        {"video_id": "Xv-E--ExbXU", "artist": "Ella Fitzgerald", "track": "Cheek to Cheek", "title": "Ella Fitzgerald - Cheek to Cheek", "channel": "Ella Fitzgerald", "duration": 207},
        {"video_id": "nTwp1sgUJrM", "artist": "Miles Davis", "track": "Flamenco Sketches", "title": "Miles Davis - Flamenco Sketches", "channel": "Miles Davis", "duration": 567},
        {"video_id": "tO4dxvguQDk", "artist": "Norah Jones", "track": "Don't Know Why", "title": "Norah Jones - Don't Know Why", "channel": "Norah Jones", "duration": 183},
        {"video_id": "v5nig_ui9vM", "artist": "Thelonious Monk", "track": "'Round Midnight", "title": "Thelonious Monk - 'Round Midnight", "channel": "Thelonious Monk", "duration": 189},
    ),
    (9, "ru"): (
        {"video_id": "ffnnMC-yMR0", "artist": "Bill Evans", "track": "Peace Piece", "title": "Bill Evans - Peace Piece", "channel": "Bill Evans", "duration": 403},
        {"video_id": "Az4SnX521pI", "artist": "Bill Evans", "track": "Waltz for Debby", "title": "Bill Evans - Waltz for Debby", "channel": "Bill Evans", "duration": 420},
        {"video_id": "QuMzUXPEPRM", "artist": "Chet Baker", "track": "My Funny Valentine", "title": "Chet Baker - My Funny Valentine", "channel": "Chet Baker", "duration": 136},
        {"video_id": "UOLEEkYO4MA", "artist": "Erroll Garner", "track": "Misty", "title": "Erroll Garner - Misty", "channel": "Erroll Garner", "duration": 169},
        {"video_id": "bPAC6zt_1ZM", "artist": "John Coltrane", "track": "Naima", "title": "John Coltrane - Naima", "channel": "John Coltrane", "duration": 265},
        {"video_id": "TLDflhhdPCg", "artist": "Miles Davis", "track": "Blue in Green", "title": "Miles Davis - Blue in Green", "channel": "Miles Davis", "duration": 339},
    ),
    (10, "en"): (
        {"video_id": "zDKO6XYXioc", "artist": "Boyz II Men", "track": "End of the Road", "title": "Boyz II Men - End of the Road", "channel": "Boyz II Men", "duration": 255},
        {"video_id": "CnQ8N1KacJc", "artist": "Green Day", "track": "Good Riddance (Time of My Life)", "title": "Green Day - Good Riddance (Time of My Life)", "channel": "Green Day", "duration": 151},
        {"video_id": "1k8craCGpgs", "artist": "Journey", "track": "Don't Stop Believin'", "title": "Journey - Don't Stop Believin'", "channel": "journey", "duration": 250},
        {"video_id": "xGytDsqkQY8", "artist": "Semisonic", "track": "Closing Time", "title": "Semisonic - Closing Time", "channel": "Semisonic", "duration": 233},
        {"video_id": "AIOAlaACuv4", "artist": "Tracy Chapman", "track": "Fast Car", "title": "Tracy Chapman - Fast Car", "channel": "Tracy Chapman", "duration": 266},
    ),
    (10, "ru"): (
        {"video_id": "QXDRPtufEbA", "artist": "Кипелов", "track": "Я свободен", "title": "Кипелов - Я свободен", "channel": "Kipelov", "duration": 439},
        {"video_id": "L303oorNcSw", "artist": "Небо и Земля", "track": "Мы желаем счастья вам", "title": "Небо и Земля - Мы желаем счастья вам", "channel": "Цветы - Topic", "duration": 208},
        {"video_id": "CDjz4JzET00", "artist": "Тима Белорусских", "track": "Мокрые кроссы", "title": "Тима Белорусских - Мокрые кроссы", "channel": "Тима Белорусских", "duration": 197},
    ),
    (11, "en"): (
        {"video_id": "IO7tGJ37ZBw", "artist": "Dimitri Tiomkin", "track": "High Noon", "title": "Dimitri Tiomkin - High Noon", "channel": "Dimitri Tiomkin - Topic", "duration": 158},
        {"video_id": "fD-Ex_yzJlw", "artist": "Elmer Bernstein", "track": "The Magnificent Seven", "title": "Elmer Bernstein - The Magnificent Seven", "channel": "Elmer Bernstein - Topic", "duration": 110},
        {"video_id": "4niv522mbtM", "artist": "Ennio Morricone", "track": "A Fistful of Dollars", "title": "Ennio Morricone - A Fistful of Dollars", "channel": "DR Koncerthuset", "duration": 178},
        {"video_id": "efdswXXjnBA", "artist": "Ennio Morricone", "track": "Once Upon a Time in the West", "title": "Ennio Morricone - Once Upon a Time in the West", "channel": "DR Koncerthuset", "duration": 529},
        {"video_id": "enuOArEfqGo", "artist": "Ennio Morricone", "track": "The Good, the Bad and the Ugly", "title": "Ennio Morricone - The Good, the Bad and the Ugly", "channel": "DR Koncerthuset", "duration": 362},
        {"video_id": "i4IgJnhVAPM", "artist": "Hugo Montenegro", "track": "The Good, the Bad and the Ugly", "title": "Hugo Montenegro - The Good, the Bad and the Ugly", "channel": "Hugo Montenegro & His Orchestra - Topic", "duration": 166},
        {"video_id": "_1eSongX85A", "artist": "Jerome Moross", "track": "The Big Country", "title": "Jerome Moross - The Big Country", "channel": "Jerome Moross - Topic", "duration": 642},
    ),
    (11, "ru"): (
        {"video_id": "IO7tGJ37ZBw", "artist": "Dimitri Tiomkin", "track": "High Noon", "title": "Dimitri Tiomkin - High Noon", "channel": "Dimitri Tiomkin - Topic", "duration": 158},
        {"video_id": "fD-Ex_yzJlw", "artist": "Elmer Bernstein", "track": "The Magnificent Seven", "title": "Elmer Bernstein - The Magnificent Seven", "channel": "Elmer Bernstein - Topic", "duration": 110},
        {"video_id": "4niv522mbtM", "artist": "Ennio Morricone", "track": "A Fistful of Dollars", "title": "Ennio Morricone - A Fistful of Dollars", "channel": "DR Koncerthuset", "duration": 178},
        {"video_id": "efdswXXjnBA", "artist": "Ennio Morricone", "track": "Once Upon a Time in the West", "title": "Ennio Morricone - Once Upon a Time in the West", "channel": "DR Koncerthuset", "duration": 529},
        {"video_id": "enuOArEfqGo", "artist": "Ennio Morricone", "track": "The Good, the Bad and the Ugly", "title": "Ennio Morricone - The Good, the Bad and the Ugly", "channel": "DR Koncerthuset", "duration": 362},
        {"video_id": "_1eSongX85A", "artist": "Jerome Moross", "track": "The Big Country", "title": "Jerome Moross - The Big Country", "channel": "Jerome Moross - Topic", "duration": 642},
    ),
    (12, "en"): (
        {"video_id": "zXzqcDnzDgc", "artist": "Camouflage", "track": "Love Is a Shield", "title": "Camouflage - Love Is a Shield", "channel": "CamouflageMusic", "duration": 237},
        {"video_id": "lWqJTKdznaM", "artist": "Erasure", "track": "Always", "title": "Erasure - Always", "channel": "Erasure (Official)", "duration": 241},
        {"video_id": "U56Ns66Qrb8", "artist": "Everything but the Girl", "track": "Missing", "title": "Everything but the Girl - Missing", "channel": "Everything But The Girl", "duration": 245},
        {"video_id": "dRHetRTOD1Q", "artist": "Pet Shop Boys", "track": "It's a Sin", "title": "Pet Shop Boys - It's a Sin", "channel": "Pet Shop Boys", "duration": 301},
        {"video_id": "8fGLiIvKKys", "artist": "Roxette", "track": "Fading Like a Flower", "title": "Roxette - Fading Like a Flower", "channel": "Roxette", "duration": 234},
        {"video_id": "WQnAxOQxQIU", "artist": "Savage Garden", "track": "Truly Madly Deeply", "title": "Savage Garden - Truly Madly Deeply", "channel": "Savage Garden", "duration": 262},
    ),
    (12, "ru"): (
        {"video_id": "iqu132vTl5Y", "artist": "Ace of Base", "track": "The Sign", "title": "Ace of Base - The Sign", "channel": "Ace of Base", "duration": 197},
        {"video_id": "HcsYb3OoM8c", "artist": "Alphaville", "track": "Big in Japan", "title": "Alphaville - Big in Japan", "channel": "Alphaville (official)", "duration": 229},
        {"video_id": "lWqJTKdznaM", "artist": "Erasure", "track": "Always", "title": "Erasure - Always", "channel": "Erasure (Official)", "duration": 241},
        {"video_id": "dRHetRTOD1Q", "artist": "Pet Shop Boys", "track": "It's a Sin", "title": "Pet Shop Boys - It's a Sin", "channel": "Pet Shop Boys", "duration": 301},
        {"video_id": "GELtmwSvSDk", "artist": "Агата Кристи", "track": "Сказочная тайга", "title": "Агата Кристи - Сказочная тайга", "channel": "Агата Кристи", "duration": 175},
        {"video_id": "5zZ3TI_gQLc", "artist": "Технология", "track": "Странные танцы", "title": "Технология - Странные танцы", "channel": "ТЕХНОЛОГИЯ", "duration": 291},
    ),
    (13, "en"): (
        {"video_id": "xFrGuyw1V8s", "artist": "ABBA", "track": "Dancing Queen", "title": "ABBA - Dancing Queen", "channel": "ABBA", "duration": 233},
        {"video_id": "-ihs-vT9T3Q", "artist": "Bee Gees", "track": "Night Fever", "title": "Bee Gees - Night Fever", "channel": "beegees", "duration": 209},
        {"video_id": "I_izvAbhExY", "artist": "Bee Gees", "track": "Stayin' Alive", "title": "Bee Gees - Stayin' Alive", "channel": "beegees", "duration": 250},
        {"video_id": "aXgSHL7efKg", "artist": "Chic", "track": "Le Freak", "title": "Chic - Le Freak", "channel": "RHINO", "duration": 219},
        {"video_id": "Gs069dndIYk", "artist": "Earth, Wind & Fire", "track": "September", "title": "Earth, Wind & Fire - September", "channel": "Earth Wind & Fire", "duration": 215},
        {"video_id": "ElF23R_YNRU", "artist": "The Trammps", "track": "Disco Inferno", "title": "The Trammps - Disco Inferno", "channel": "The Music Channel", "duration": 650},
    ),
    (13, "ru"): (
        {"video_id": "xFrGuyw1V8s", "artist": "ABBA", "track": "Dancing Queen", "title": "ABBA - Dancing Queen", "channel": "ABBA", "duration": 233},
        {"video_id": "I_izvAbhExY", "artist": "Bee Gees", "track": "Stayin' Alive", "title": "Bee Gees - Stayin' Alive", "channel": "beegees", "duration": 250},
        {"video_id": "16y1AkoZkmQ", "artist": "Boney M.", "track": "Rasputin", "title": "Boney M. - Rasputin", "channel": "Boney M.", "duration": 269},
        {"video_id": "Gs069dndIYk", "artist": "Earth, Wind & Fire", "track": "September", "title": "Earth, Wind & Fire - September", "channel": "Earth Wind & Fire", "duration": 215},
        {"video_id": "6dYWe1c3OyU", "artist": "Gloria Gaynor", "track": "I Will Survive", "title": "Gloria Gaynor - I Will Survive", "channel": "Gloria Gaynor", "duration": 194},
        {"video_id": "GmBprK-iftg", "artist": "Лейся, песня", "track": "Обручальное кольцо", "title": "Лейся, песня - Обручальное кольцо", "channel": "Release - Topic", "duration": 258},
    ),
    (14, "en"): (
        {"video_id": "5C4FnlftQt4", "artist": "Aretha Franklin", "track": "Chain of Fools", "title": "Aretha Franklin - Chain of Fools", "channel": "Aretha Franklin", "duration": 169},
        {"video_id": "pTdihu-mp90", "artist": "James Brown", "track": "I Got You (I Feel Good)", "title": "James Brown - I Got You (I Feel Good)", "channel": "James Brown", "duration": 166},
        {"video_id": "VumYBflJJBk", "artist": "Percy Sledge", "track": "When a Man Loves a Woman", "title": "Percy Sledge - When a Man Loves a Woman", "channel": "Percy Sledge - Topic", "duration": 185},
        {"video_id": "AVJRHaIeuo4", "artist": "Sam & Dave", "track": "Soul Man", "title": "Sam & Dave - Soul Man", "channel": "Sam & Dave - Topic", "duration": 174},
        {"video_id": "pUj9frKY46E", "artist": "Stevie Wonder", "track": "Signed, Sealed, Delivered I'm Yours", "title": "Stevie Wonder - Signed, Sealed, Delivered I'm Yours", "channel": "Stevie Wonder", "duration": 188},
        {"video_id": "y3KJ7d2qBoA", "artist": "The Temptations", "track": "My Girl", "title": "The Temptations - My Girl", "channel": "The Temptations", "duration": 165},
    ),
    (14, "ru"): (
        {"video_id": "A134hShx_gw", "artist": "Aretha Franklin", "track": "Respect", "title": "Aretha Franklin - Respect", "channel": "Aretha Franklin", "duration": 150},
        {"video_id": "UKd6F1EFiEo", "artist": "Etta James", "track": "At Last", "title": "Etta James - At Last", "channel": "Etta James", "duration": 180},
        {"video_id": "ABfQuZqq8wg", "artist": "Marvin Gaye", "track": "Ain't No Mountain High Enough", "title": "Marvin Gaye - Ain't No Mountain High Enough", "channel": "Marvin Gaye", "duration": 152},
        {"video_id": "AN5RyeUzsso", "artist": "Otis Redding", "track": "(Sittin' On) The Dock of the Bay", "title": "Otis Redding - (Sittin' On) The Dock of the Bay", "channel": "Otis Redding", "duration": 176},
        {"video_id": "wEBlaMOmKV4", "artist": "Sam Cooke", "track": "A Change Is Gonna Come", "title": "Sam Cooke - A Change Is Gonna Come", "channel": "Sam Cooke", "duration": 191},
        {"video_id": "GxWFc_-Phbk", "artist": "Wilson Pickett", "track": "In the Midnight Hour", "title": "Wilson Pickett - In the Midnight Hour", "channel": "The Commitments - Topic", "duration": 143},
    ),
    (15, "en"): (
        {"video_id": "NUTGr5t3MoY", "artist": "Green Day", "track": "Basket Case", "title": "Green Day - Basket Case", "channel": "Green Day", "duration": 194},
        {"video_id": "268C3N2dDYk", "artist": "Ramones", "track": "Blitzkrieg Bop", "title": "Ramones - Blitzkrieg Bop", "channel": "Ramones", "duration": 116},
        {"video_id": "CMX2lPum_pg", "artist": "SUM 41", "track": "Fat Lip", "title": "SUM 41 - Fat Lip", "channel": "Sum 41", "duration": 199},
        {"video_id": "q31WY0Aobro", "artist": "Sex Pistols", "track": "Anarchy in the UK", "title": "Sex Pistols - Anarchy in the UK", "channel": "Sex Pistols Official", "duration": 217},
        {"video_id": "BN1WwnEDWAM", "artist": "The Clash", "track": "Should I Stay or Should I Go", "title": "The Clash - Should I Stay or Should I Go", "channel": "The Clash", "duration": 190},
        {"video_id": "EtNZnhxWLHo", "artist": "The Offspring", "track": "Self Esteem", "title": "The Offspring - Self Esteem", "channel": "The Offspring", "duration": 258},
    ),
    (15, "ru"): (
        {"video_id": "NUTGr5t3MoY", "artist": "Green Day", "track": "Basket Case", "title": "Green Day - Basket Case", "channel": "Green Day", "duration": 194},
        {"video_id": "268C3N2dDYk", "artist": "Ramones", "track": "Blitzkrieg Bop", "title": "Ramones - Blitzkrieg Bop", "channel": "Ramones", "duration": 116},
        {"video_id": "BN1WwnEDWAM", "artist": "The Clash", "track": "Should I Stay or Should I Go", "title": "The Clash - Should I Stay or Should I Go", "channel": "The Clash", "duration": 190},
        {"video_id": "EtNZnhxWLHo", "artist": "The Offspring", "track": "Self Esteem", "title": "The Offspring - Self Esteem", "channel": "The Offspring", "duration": 258},
        {"video_id": "yUp01GbQxTw", "artist": "Король и Шут", "track": "Кукла колдуна", "title": "Король и Шут - Кукла колдуна", "channel": "thekorolishut", "duration": 204},
    ),
    (16, "en"): (
        {"video_id": "v2AC41dglnM", "artist": "AC/DC", "track": "Thunderstruck", "title": "AC/DC - Thunderstruck", "channel": "AC/DC", "duration": 293},
        {"video_id": "0qanF-91aJo", "artist": "Black Sabbath", "track": "Paranoid", "title": "Black Sabbath - Paranoid", "channel": "Black Sabbath", "duration": 171},
        {"video_id": "hCtTN4J_OeM", "artist": "Iron Maiden", "track": "Hallowed Be Thy Name", "title": "Iron Maiden - Hallowed Be Thy Name", "channel": "Iron Maiden", "duration": 432},
        {"video_id": "nM__lPTWThU", "artist": "Judas Priest", "track": "Painkiller", "title": "Judas Priest - Painkiller", "channel": "Judas Priest", "duration": 368},
        {"video_id": "j1_FjJu-1fY", "artist": "Metallica", "track": "Seek & Destroy", "title": "Metallica - Seek & Destroy", "channel": "Metallica", "duration": 581},
        {"video_id": "Gy3BOmvLf2w", "artist": "Slayer", "track": "Raining Blood", "title": "Slayer - Raining Blood", "channel": "Slayer", "duration": 255},
    ),
    (16, "ru"): (
        {"video_id": "v2AC41dglnM", "artist": "AC/DC", "track": "Thunderstruck", "title": "AC/DC - Thunderstruck", "channel": "AC/DC", "duration": 293},
        {"video_id": "0qanF-91aJo", "artist": "Black Sabbath", "track": "Paranoid", "title": "Black Sabbath - Paranoid", "channel": "Black Sabbath", "duration": 171},
        {"video_id": "X4bgXH3sJ2Q", "artist": "Iron Maiden", "track": "The Trooper", "title": "Iron Maiden - The Trooper", "channel": "Iron Maiden", "duration": 263},
        {"video_id": "CD-E-LDc384", "artist": "Metallica", "track": "Enter Sandman", "title": "Metallica - Enter Sandman", "channel": "Metallica", "duration": 331},
        {"video_id": "3mbvWn1EY6g", "artist": "Motörhead", "track": "Ace of Spades", "title": "Motörhead - Ace of Spades", "channel": "Motörhead Official", "duration": 165},
        {"video_id": "rwpbVF5SuuU", "artist": "Ария", "track": "Улица роз", "title": "Ария - Улица роз", "channel": "AriaRussia", "duration": 357},
    ),
    (17, "en"): (
        {"video_id": "69RdQFDuYPI", "artist": "Bob Marley & The Wailers", "track": "Is This Love", "title": "Bob Marley & The Wailers - Is This Love", "channel": "Bob Marley", "duration": 234},
        {"video_id": "PvheubKIJz8", "artist": "Gregory Isaacs", "track": "Night Nurse", "title": "Gregory Isaacs - Night Nurse", "channel": "Gregory Isaacs - Topic", "duration": 246},
        {"video_id": "yqGgPVWFia0", "artist": "Inner Circle", "track": "Sweat (A La La La La Long)", "title": "Inner Circle - Sweat (A La La La La Long)", "channel": "Inner Circle", "duration": 229},
        {"video_id": "pmc5H6zAi6M", "artist": "Jimmy Cliff", "track": "The Harder They Come", "title": "Jimmy Cliff - The Harder They Come", "channel": "Jimmy Cliff", "duration": 220},
        {"video_id": "TYPp8qSAw5A", "artist": "Third World", "track": "Now That We Found Love", "title": "Third World - Now That We Found Love", "channel": "Third World - Topic", "duration": 330},
        {"video_id": "YSTkdM0uyHk", "artist": "Toots and the Maytals", "track": "Pressure Drop", "title": "Toots and the Maytals - Pressure Drop", "channel": "Toots and the Maytals", "duration": 177},
    ),
    (17, "ru"): (
        {"video_id": "oqVy6eRXc7Q", "artist": "Bob Marley & The Wailers", "track": "Jamming", "title": "Bob Marley & The Wailers - Jamming", "channel": "Bob Marley", "duration": 213},
        {"video_id": "3Vtp0ODKy-4", "artist": "Bob Marley & The Wailers", "track": "Sun Is Shining", "title": "Bob Marley & The Wailers - Sun Is Shining", "channel": "Bob Marley", "duration": 276},
        {"video_id": "HNBCVM4KbUM", "artist": "Bob Marley & The Wailers", "track": "Three Little Birds", "title": "Bob Marley & The Wailers - Three Little Birds", "channel": "Bob Marley", "duration": 192},
        {"video_id": "6qHg8x2S5eY", "artist": "Desmond Dekker", "track": "Israelites", "title": "Desmond Dekker - Israelites", "channel": "Desmond Dekker - Topic", "duration": 188},
        {"video_id": "MrHxhQPOO2c", "artist": "Jimmy Cliff", "track": "I Can See Clearly Now", "title": "Jimmy Cliff - I Can See Clearly Now", "channel": "Jimmy Cliff", "duration": 200},
        {"video_id": "zXt56MB-3vc", "artist": "UB40", "track": "Red Red Wine", "title": "UB40 - Red Red Wine", "channel": "UB40", "duration": 203},
    ),
    (18, "en"): (
        {"video_id": "9vRELD9ehtc", "artist": "Antônio Carlos Jobim", "track": "Corcovado", "title": "Antônio Carlos Jobim - Corcovado", "channel": "Tom Jobim Oficial", "duration": 146},
        {"video_id": "bsnAarN0sDc", "artist": "Bebel Gilberto", "track": "So Nice (Summer Samba)", "title": "Bebel Gilberto - So Nice (Summer Samba)", "channel": "Bebel Gilberto", "duration": 212},
        {"video_id": "rkP8Z9v2f9Y", "artist": "Elis Regina & Antônio Carlos Jobim", "track": "Águas de Março", "title": "Elis Regina & Antônio Carlos Jobim - Águas de Março", "channel": "Elis Regina", "duration": 189},
        {"video_id": "Y0a0QuLEC8A", "artist": "João Gilberto", "track": "Chega de Saudade", "title": "João Gilberto - Chega de Saudade", "channel": "João Gilberto - Topic", "duration": 123},
        {"video_id": "2GZwbKnjRyE", "artist": "Sergio Mendes & Brasil '66", "track": "Mas Que Nada", "title": "Sergio Mendes & Brasil '66 - Mas Que Nada", "channel": "The Sergio Mendes Band", "duration": 263},
        {"video_id": "kLO8XoNf5EM", "artist": "Stan Getz & João Gilberto", "track": "The Girl from Ipanema", "title": "Stan Getz & João Gilberto - The Girl from Ipanema", "channel": "Stan Getz", "duration": 327},
    ),
    (18, "ru"): (
        {"video_id": "JGqzKmp_5Bg", "artist": "Antônio Carlos Jobim", "track": "Wave", "title": "Antônio Carlos Jobim - Wave", "channel": "Tom Jobim Oficial", "duration": 177},
        {"video_id": "bsnAarN0sDc", "artist": "Bebel Gilberto", "track": "So Nice (Summer Samba)", "title": "Bebel Gilberto - So Nice (Summer Samba)", "channel": "Bebel Gilberto", "duration": 212},
        {"video_id": "Y0a0QuLEC8A", "artist": "João Gilberto", "track": "Chega de Saudade", "title": "João Gilberto - Chega de Saudade", "channel": "João Gilberto - Topic", "duration": 123},
        {"video_id": "ATI8HOOC3BI", "artist": "Luiz Bonfá", "track": "Manhã de Carnaval", "title": "Luiz Bonfá - Manhã de Carnaval", "channel": "Luiz Bonfá - Topic", "duration": 202},
        {"video_id": "IWoOWpZujCc", "artist": "Stan Getz", "track": "Desafinado", "title": "Stan Getz - Desafinado", "channel": "Stan Getz", "duration": 350},
        {"video_id": "kLO8XoNf5EM", "artist": "Stan Getz & João Gilberto", "track": "The Girl from Ipanema", "title": "Stan Getz & João Gilberto - The Girl from Ipanema", "channel": "Stan Getz", "duration": 327},
    ),
    (19, "en"): (
        {"video_id": "_kBnFgLP8po", "artist": "Chris Stapleton", "track": "Traveller", "title": "Chris Stapleton - Traveller", "channel": "Chris Stapleton", "duration": 223},
        {"video_id": "mfMnNqn-hKg", "artist": "Glen Campbell", "track": "Gentle on My Mind", "title": "Glen Campbell - Gentle on My Mind", "channel": "Glen Campbell", "duration": 179},
        {"video_id": "q2UVMO12WQY", "artist": "Hank Williams", "track": "Lost Highway", "title": "Hank Williams - Lost Highway", "channel": "Hank Williams Swedish Fan", "duration": 159},
        {"video_id": "1vrEljMfXYo", "artist": "John Denver", "track": "Take Me Home, Country Roads", "title": "John Denver - Take Me Home, Country Roads", "channel": "John Denver", "duration": 196},
        {"video_id": "_pkdypaxNSs", "artist": "Merle Haggard", "track": "White Line Fever", "title": "Merle Haggard - White Line Fever", "channel": "Merle Haggard", "duration": 170},
        {"video_id": "dBN86y30Ufc", "artist": "Willie Nelson", "track": "On the Road Again", "title": "Willie Nelson - On the Road Again", "channel": "Willie Nelson", "duration": 154},
    ),
    (19, "ru"): (
        {"video_id": "STQbxj5M4pk", "artist": "Don Williams", "track": "Lord, I Hope This Day Is Good", "title": "Don Williams - Lord, I Hope This Day Is Good", "channel": "Don Williams", "duration": 250},
        {"video_id": "1vrEljMfXYo", "artist": "John Denver", "track": "Take Me Home, Country Roads", "title": "John Denver - Take Me Home, Country Roads", "channel": "John Denver", "duration": 196},
        {"video_id": "7hx4gdlfamo", "artist": "Kenny Rogers", "track": "The Gambler", "title": "Kenny Rogers - The Gambler", "channel": "Kenny Rogers", "duration": 211},
        {"video_id": "JA644rSZX1A", "artist": "Willie Nelson", "track": "Blue Eyes Crying in the Rain", "title": "Willie Nelson - Blue Eyes Crying in the Rain", "channel": "Willie Nelson", "duration": 212},
        {"video_id": "dBN86y30Ufc", "artist": "Willie Nelson", "track": "On the Road Again", "title": "Willie Nelson - On the Road Again", "channel": "Willie Nelson", "duration": 154},
    ),
    (20, "en"): (
        {"video_id": "421w1j87fEM", "artist": "Burna Boy", "track": "Last Last", "title": "Burna Boy - Last Last", "channel": "Burna Boy", "duration": 174},
        {"video_id": "eNZjvoT16_g", "artist": "Fela Kuti", "track": "Gentleman", "title": "Fela Kuti - Gentleman", "channel": "Fela Kuti", "duration": 881},
        {"video_id": "D62dyHbgwSQ", "artist": "William Onyeabor", "track": "Body and Soul", "title": "William Onyeabor - Body and Soul", "channel": "William Onyeabor - Topic", "duration": 609},
        {"video_id": "jipQpjUA_o8", "artist": "Wizkid", "track": "Essence", "title": "Wizkid - Essence", "channel": "StarBoy TV", "duration": 245},
    ),
    (20, "ru"): (
        {"video_id": "lPe09eE6Xio", "artist": "Burna Boy", "track": "Ye", "title": "Burna Boy - Ye", "channel": "Burna Boy", "duration": 234},
        {"video_id": "kisTH3SFegc", "artist": "Fela Kuti", "track": "Water No Get Enemy", "title": "Fela Kuti - Water No Get Enemy", "channel": "Fela Kuti", "duration": 661},
        {"video_id": "Qj5x6pbJMyU", "artist": "Fela Kuti", "track": "Zombie", "title": "Fela Kuti - Zombie", "channel": "Fela Kuti", "duration": 752},
        {"video_id": "FptofC0lKnk", "artist": "Miriam Makeba", "track": "Pata Pata", "title": "Miriam Makeba - Pata Pata", "channel": "Miriam Makeba Official Channel", "duration": 144},
        {"video_id": "EY3YKelVYbs", "artist": "William Onyeabor", "track": "Fantastic Man", "title": "William Onyeabor - Fantastic Man", "channel": "William Onyeabor - Topic", "duration": 386},
    ),
    (21, "en"): (
        {"video_id": "MZjAantupsA", "artist": "Cameo", "track": "Word Up!", "title": "Cameo - Word Up!", "channel": "CameoVEVO", "duration": 274},
        {"video_id": "Lrle0x_DHBM", "artist": "Earth, Wind & Fire", "track": "Let's Groove", "title": "Earth, Wind & Fire - Let's Groove", "channel": "Earth Wind & Fire", "duration": 235},
        {"video_id": "vCByeJsq65M", "artist": "Lyn Collins", "track": "Think (About It)", "title": "Lyn Collins - Think (About It)", "channel": "Lyn Collins - Topic", "duration": 204},
        {"video_id": "0wBqWb43y6I", "artist": "Parliament", "track": "Flash Light", "title": "Parliament - Flash Light", "channel": "Parliament - Topic", "duration": 348},
        {"video_id": "le0BLAEO93g", "artist": "Vulfpeck", "track": "Dean Town", "title": "Vulfpeck - Dean Town", "channel": "Vulf", "duration": 213},
        {"video_id": "BsrqKE1iqqo", "artist": "War", "track": "Low Rider", "title": "War - Low Rider", "channel": "War", "duration": 220},
    ),
    (21, "ru"): (
        {"video_id": "_MQXNATIDDk", "artist": "James Brown", "track": "Get Up Offa That Thing", "title": "James Brown - Get Up Offa That Thing", "channel": "James Brown", "duration": 335},
        {"video_id": "0wBqWb43y6I", "artist": "Parliament", "track": "Flash Light", "title": "Parliament - Flash Light", "channel": "Parliament - Topic", "duration": 348},
        {"video_id": "QYHxGBH6o4M", "artist": "Rick James", "track": "Super Freak", "title": "Rick James - Super Freak", "channel": "Rick James", "duration": 203},
        {"video_id": "aNAPi_KwDPE", "artist": "Stevie Wonder", "track": "Superstition", "title": "Stevie Wonder - Superstition", "channel": "Stevie Wonder", "duration": 266},
        {"video_id": "Nd3yDoOyvbY", "artist": "The Meters", "track": "Cissy Strut", "title": "The Meters - Cissy Strut", "channel": "The Meters - Topic", "duration": 185},
        {"video_id": "le0BLAEO93g", "artist": "Vulfpeck", "track": "Dean Town", "title": "Vulfpeck - Dean Town", "channel": "Vulf", "duration": 213},
    ),
    (22, "en"): (
        {"video_id": "xiChwl_zHiU", "artist": "Aretha Franklin", "track": "Mary, Don't You Weep", "title": "Aretha Franklin - Mary, Don't You Weep", "channel": "Aretha Franklin", "duration": 447},
        {"video_id": "C9jAoZcvxsA", "artist": "Edwin Hawkins Singers", "track": "Oh Happy Day", "title": "Edwin Hawkins Singers - Oh Happy Day", "channel": "Edwin Hawkins", "duration": 309},
        {"video_id": "OxXdGvRTm_c", "artist": "Hezekiah Walker", "track": "Every Praise", "title": "Hezekiah Walker - Every Praise", "channel": "World of Praise - Topic", "duration": 350},
        {"video_id": "_OZ5slPSk2E", "artist": "Kirk Franklin", "track": "Melodies from Heaven", "title": "Kirk Franklin - Melodies from Heaven", "channel": "Kirk Franklin", "duration": 240},
        {"video_id": "IR8VA9G3cl8", "artist": "Mahalia Jackson", "track": "How I Got Over", "title": "Mahalia Jackson - How I Got Over", "channel": "Mahalia Jackson - Topic", "duration": 194},
    ),
    (22, "ru"): (
        {"video_id": "xiChwl_zHiU", "artist": "Aretha Franklin", "track": "Mary, Don't You Weep", "title": "Aretha Franklin - Mary, Don't You Weep", "channel": "Aretha Franklin", "duration": 447},
        {"video_id": "C9jAoZcvxsA", "artist": "Edwin Hawkins Singers", "track": "Oh Happy Day", "title": "Edwin Hawkins Singers - Oh Happy Day", "channel": "Edwin Hawkins", "duration": 309},
        {"video_id": "OxXdGvRTm_c", "artist": "Hezekiah Walker", "track": "Every Praise", "title": "Hezekiah Walker - Every Praise", "channel": "World of Praise - Topic", "duration": 350},
        {"video_id": "dOVmbDQJ3Hg", "artist": "Mahalia Jackson", "track": "Move On Up a Little Higher", "title": "Mahalia Jackson - Move On Up a Little Higher", "channel": "Mahalia Jackson - Topic", "duration": 370},
    ),
    (23, "en"): (
        {"video_id": "G7fARRnhWSg", "artist": "Benny Goodman", "track": "Sing, Sing, Sing", "title": "Benny Goodman - Sing, Sing, Sing", "channel": "Benny Goodman - Topic", "duration": 302},
        {"video_id": "bfsooIT9g_A", "artist": "Cab Calloway", "track": "Minnie the Moocher", "title": "Cab Calloway - Minnie the Moocher", "channel": "Cab Calloway", "duration": 202},
        {"video_id": "177ORdcstWM", "artist": "Count Basie", "track": "Jumpin' at the Woodside", "title": "Count Basie - Jumpin' at the Woodside", "channel": "Count Basie", "duration": 185},
        {"video_id": "p67YkfRlTtk", "artist": "Duke Ellington", "track": "Satin Doll", "title": "Duke Ellington - Satin Doll", "channel": "Duke Ellington - Topic", "duration": 176},
        {"video_id": "JYuyWrkwpok", "artist": "Frank Sinatra", "track": "Fly Me to the Moon", "title": "Frank Sinatra - Fly Me to the Moon", "channel": "Frank Sinatra", "duration": 147},
        {"video_id": "582ok7OV618", "artist": "Glenn Miller", "track": "Moonlight Serenade", "title": "Glenn Miller - Moonlight Serenade", "channel": "In The Christmas Mood - The Glenn Miller Orchestra", "duration": 202},
    ),
    (23, "ru"): (
        {"video_id": "4DRn6dBu6fU", "artist": "Artie Shaw", "track": "Begin the Beguine", "title": "Artie Shaw - Begin the Beguine", "channel": "ARTIE SHAW - Topic", "duration": 194},
        {"video_id": "G7fARRnhWSg", "artist": "Benny Goodman", "track": "Sing, Sing, Sing", "title": "Benny Goodman - Sing, Sing, Sing", "channel": "Benny Goodman - Topic", "duration": 302},
        {"video_id": "4ip5VahDxpg", "artist": "Count Basie", "track": "April in Paris", "title": "Count Basie - April in Paris", "channel": "Count Basie", "duration": 222},
        {"video_id": "MQ_vOm-mAys", "artist": "Duke Ellington", "track": "Take the 'A' Train", "title": "Duke Ellington - Take the 'A' Train", "channel": "Duke Ellington - Topic", "duration": 332},
        {"video_id": "UZ-0ENfzlHE", "artist": "Frank Sinatra", "track": "Come Fly with Me", "title": "Frank Sinatra - Come Fly with Me", "channel": "Frank Sinatra", "duration": 193},
        {"video_id": "dVh3ZzVDZik", "artist": "Glenn Miller", "track": "In the Mood", "title": "Glenn Miller - In the Mood", "channel": "In The Christmas Mood - The Glenn Miller Orchestra", "duration": 218},
    ),
    (24, "en"): (
        {"video_id": "ZXu6q-6JKjA", "artist": "Alvvays", "track": "Dreams Tonite", "title": "Alvvays - Dreams Tonite", "channel": "Alvvays", "duration": 208},
        {"video_id": "Ijk4j-r7qPA", "artist": "Franz Ferdinand", "track": "Take Me Out", "title": "Franz Ferdinand - Take Me Out", "channel": "Franz Ferdinand", "duration": 240},
        {"video_id": "HL548cHH3OY", "artist": "Phoenix", "track": "1901", "title": "Phoenix - 1901", "channel": "welovephoenix", "duration": 192},
        {"video_id": "gyCi4CMD29w", "artist": "The Wombats", "track": "Let's Dance to Joy Division", "title": "The Wombats - Let's Dance to Joy Division", "channel": "The Wombats", "duration": 201},
        {"video_id": "Wxu02vp_Vm0", "artist": "Two Door Cinema Club", "track": "Something Good Can Work", "title": "Two Door Cinema Club - Something Good Can Work", "channel": "Two Door Cinema Club", "duration": 168},
    ),
    (24, "ru"): (
        {"video_id": "fe4EK4HSPkI", "artist": "MGMT", "track": "Kids", "title": "MGMT - Kids", "channel": "MGMT", "duration": 367},
        {"video_id": "4BJDNw7o6so", "artist": "Phoenix", "track": "Lisztomania", "title": "Phoenix - Lisztomania", "channel": "welovephoenix", "duration": 205},
        {"video_id": "jkaMiaRLgvY", "artist": "The Kooks", "track": "Naive", "title": "The Kooks - Naive", "channel": "thekooksofficial", "duration": 202},
        {"video_id": "Wxu02vp_Vm0", "artist": "Two Door Cinema Club", "track": "Something Good Can Work", "title": "Two Door Cinema Club - Something Good Can Work", "channel": "Two Door Cinema Club", "duration": 168},
        {"video_id": "_XC2mqcMMGQ", "artist": "Vampire Weekend", "track": "A-Punk", "title": "Vampire Weekend - A-Punk", "channel": "XL Recordings", "duration": 141},
        {"video_id": "YnSmAfWrXlA", "artist": "Дайте танк (!)", "track": "Крепость", "title": "Дайте танк (!) - Крепость", "channel": "Дайте танк (!)", "duration": 196},
    ),
    (25, "en"): (
        {"video_id": "ajjdY070VU4", "artist": "Charles Aznavour", "track": "She", "title": "Charles Aznavour - She", "channel": "Charles Aznavour", "duration": 152},
        {"video_id": "8MLzijpQkJI", "artist": "Charles Trenet", "track": "La Mer", "title": "Charles Trenet - La Mer", "channel": "Charles Trenet", "duration": 201},
        {"video_id": "1Ty0FIr8kxw", "artist": "Françoise Hardy", "track": "Comment te dire adieu", "title": "Françoise Hardy - Comment te dire adieu", "channel": "Francoise Hardy", "duration": 149},
        {"video_id": "oR_SZR_tmxM", "artist": "Jacques Brel", "track": "Ne me quitte pas", "title": "Jacques Brel - Ne me quitte pas", "channel": "Jacques Brel", "duration": 251},
        {"video_id": "Nr8lMYFzt18", "artist": "Serge Gainsbourg", "track": "La Javanaise", "title": "Serge Gainsbourg - La Javanaise", "channel": "Serge Gainsbourg", "duration": 148},
        {"video_id": "qPU8mENUBXk", "artist": "Édith Piaf", "track": "La Vie en rose", "title": "Édith Piaf - La Vie en rose", "channel": "Edith Piaf Officiel", "duration": 187},
    ),
    (25, "ru"): (
        {"video_id": "0OrKMaeQUx0", "artist": "Charles Aznavour", "track": "Emmenez-moi", "title": "Charles Aznavour - Emmenez-moi", "channel": "Charles Aznavour", "duration": 214},
        {"video_id": "lgHGU8gqz9U", "artist": "France Gall", "track": "Ella, elle l'a", "title": "France Gall - Ella, elle l'a", "channel": "France Gall et Michel Berger", "duration": 291},
        {"video_id": "oR_SZR_tmxM", "artist": "Jacques Brel", "track": "Ne me quitte pas", "title": "Jacques Brel - Ne me quitte pas", "channel": "Jacques Brel", "duration": 251},
        {"video_id": "fVCAFvIq_F8", "artist": "Joe Dassin", "track": "Et si tu n'existais pas", "title": "Joe Dassin - Et si tu n'existais pas", "channel": "Joe Dassin", "duration": 208},
        {"video_id": "qPU8mENUBXk", "artist": "Édith Piaf", "track": "La Vie en rose", "title": "Édith Piaf - La Vie en rose", "channel": "Edith Piaf Officiel", "duration": 187},
    ),
    (26, "en"): (
        {"video_id": "sUz2DK-ucWc", "artist": "Alphaville", "track": "Sounds Like a Melody", "title": "Alphaville - Sounds Like a Melody", "channel": "Alphaville (official)", "duration": 212},
        {"video_id": "6etM3FWwEZo", "artist": "Deutsch Amerikanische Freundschaft", "track": "Der Mussolini", "title": "Deutsch Amerikanische Freundschaft - Der Mussolini", "channel": "Daf - Topic", "duration": 235},
        {"video_id": "C3nL7c34VK0", "artist": "Kraftwerk", "track": "The Model", "title": "Kraftwerk - The Model", "channel": "Kraftwerk", "duration": 220},
        {"video_id": "oMHLkcc9I9c", "artist": "Nena", "track": "Irgendwie, irgendwo, irgendwann", "title": "Nena - Irgendwie, irgendwo, irgendwann", "channel": "NENA", "duration": 257},
    ),
    (26, "ru"): (
        {"video_id": "YHRvDo8rUoQ", "artist": "Alphaville", "track": "Forever Young", "title": "Alphaville - Forever Young", "channel": "Alphaville (official)", "duration": 221},
        {"video_id": "-s4zRw16tMA", "artist": "Kraftwerk", "track": "The Model", "title": "Kraftwerk - The Model", "channel": "Kraftwerk", "duration": 221},
        {"video_id": "Lp2qcCrdBLA", "artist": "Modern Talking", "track": "Brother Louie", "title": "Modern Talking - Brother Louie", "channel": "Modern Talking Offiziell", "duration": 225},
        {"video_id": "Fpu5a0Bl8eY", "artist": "Nena", "track": "99 Luftballons", "title": "Nena - 99 Luftballons", "channel": "NENA", "duration": 234},
        {"video_id": "E01HN1FkmV4", "artist": "Sandra", "track": "Maria Magdalena", "title": "Sandra - Maria Magdalena", "channel": "Sandra Lauer Cretu Official", "duration": 237},
    ),
    (27, "en"): (
        {"video_id": "fE4Sf7vXgbo", "artist": "Buena Vista Social Club", "track": "Chan Chan", "title": "Buena Vista Social Club - Chan Chan", "channel": "Buena Vista Social Club", "duration": 258},
        {"video_id": "Q4eAan61kUY", "artist": "Celia Cruz", "track": "Quimbara", "title": "Celia Cruz - Quimbara", "channel": "Celia Cruz", "duration": 296},
        {"video_id": "7qbEt_lSib4", "artist": "Gipsy Kings", "track": "Bamboléo", "title": "Gipsy Kings - Bamboléo", "channel": "Gipsy Kings", "duration": 237},
        {"video_id": "5KeryLXFCzg", "artist": "Hector Lavoe", "track": "El Cantante", "title": "Hector Lavoe - El Cantante", "channel": "Héctor Lavoe", "duration": 590},
        {"video_id": "YXnjy5YlDwk", "artist": "Marc Anthony", "track": "Vivir Mi Vida", "title": "Marc Anthony - Vivir Mi Vida", "channel": "Marc Anthony", "duration": 327},
        {"video_id": "RKGbjJarMeA", "artist": "Selena", "track": "Bidi Bidi Bom Bom", "title": "Selena - Bidi Bidi Bom Bom", "channel": "Selena", "duration": 206},
    ),
    (27, "ru"): (
        {"video_id": "7Ho86ggAVrY", "artist": "Celia Cruz", "track": "La Vida Es un Carnaval", "title": "Celia Cruz - La Vida Es un Carnaval", "channel": "Celia Cruz", "duration": 279},
        {"video_id": "7qbEt_lSib4", "artist": "Gipsy Kings", "track": "Bamboléo", "title": "Gipsy Kings - Bamboléo", "channel": "Gipsy Kings", "duration": 237},
        {"video_id": "JhoOOTLHTc0", "artist": "Juan Luis Guerra", "track": "Ojalá Que Llueva Café", "title": "Juan Luis Guerra - Ojalá Que Llueva Café", "channel": "Fogaraté FansClub Juan Luis Guerra Argentina", "duration": 152},
        {"video_id": "Z7EsuR5I8SE", "artist": "Los del Río", "track": "Macarena", "title": "Los del Río - Macarena", "channel": "Los del Rio Oficial", "duration": 250},
        {"video_id": "p47fEXGabaY", "artist": "Ricky Martin", "track": "Livin' la Vida Loca", "title": "Ricky Martin - Livin' la Vida Loca", "channel": "Ricky Martin", "duration": 223},
        {"video_id": "VVq4jo0mKfc", "artist": "Santana", "track": "Oye Como Va", "title": "Santana - Oye Como Va", "channel": "Santana", "duration": 258},
    ),
    (28, "en"): (
        {"video_id": "4zHTcxVjX0I", "artist": "Clannad", "track": "Theme from Harry's Game", "title": "Clannad - Theme from Harry's Game", "channel": "ClannadOfficial", "duration": 150},
        {"video_id": "yB58P_qik1c", "artist": "Dropkick Murphys", "track": "I'm Shipping Up to Boston", "title": "Dropkick Murphys - I'm Shipping Up to Boston", "channel": "Dropkick Murphys", "duration": 139},
        {"video_id": "LTrk4X9ACtw", "artist": "Enya", "track": "Orinoco Flow", "title": "Enya - Orinoco Flow", "channel": "enyatv", "duration": 223},
        {"video_id": "MiS2ZsgXupY", "artist": "The Chieftains & Van Morrison", "track": "Irish Heartbeat", "title": "The Chieftains & Van Morrison - Irish Heartbeat", "channel": "Van Morrison", "duration": 281},
        {"video_id": "zCs_eEwXseY", "artist": "The Dubliners", "track": "The Wild Rover", "title": "The Dubliners - The Wild Rover", "channel": "The Dubliners", "duration": 171},
    ),
    (28, "ru"): (
        {"video_id": "GChhRrU6BJU", "artist": "AC/DC", "track": "It's a Long Way to the Top (If You Wanna Rock 'n' Roll)", "title": "AC/DC - It's a Long Way to the Top (If You Wanna Rock 'n' Roll)", "channel": "AC/DC", "duration": 304},
        {"video_id": "yB58P_qik1c", "artist": "Dropkick Murphys", "track": "I'm Shipping Up to Boston", "title": "Dropkick Murphys - I'm Shipping Up to Boston", "channel": "Dropkick Murphys", "duration": 139},
        {"video_id": "LTrk4X9ACtw", "artist": "Enya", "track": "Orinoco Flow", "title": "Enya - Orinoco Flow", "channel": "enyatv", "duration": 223},
        {"video_id": "Drti58uPpg4", "artist": "Royal Scots Dragoon Guards", "track": "Amazing Grace", "title": "Royal Scots Dragoon Guards - Amazing Grace", "channel": "Royal Scots Dragoon Guards - Topic", "duration": 193},
        {"video_id": "zCs_eEwXseY", "artist": "The Dubliners", "track": "The Wild Rover", "title": "The Dubliners - The Wild Rover", "channel": "The Dubliners", "duration": 171},
    ),
    (29, "en"): (
        {"video_id": "9LWLwH8MKWM", "artist": "Anouar Brahem", "track": "The Astounding Eyes of Rita", "title": "Anouar Brahem - The Astounding Eyes of Rita", "channel": "Anouar Brahem", "duration": 522},
        {"video_id": "gzlHucbD76U", "artist": "Khaled", "track": "Aïcha", "title": "Khaled - Aïcha", "channel": "Khaled", "duration": 259},
        {"video_id": "ZRnzTTYk7_Q", "artist": "Ofra Haza", "track": "Im Nin' Alu", "title": "Ofra Haza - Im Nin' Alu", "channel": "Ofrachai (Ofra Alive) עפרהחי", "duration": 209},
        {"video_id": "cpp69ghR1IM", "artist": "Tarkan", "track": "Şımarık", "title": "Tarkan - Şımarık", "channel": "Tarkan", "duration": 192},
    ),
    (29, "ru"): (
        {"video_id": "gzlHucbD76U", "artist": "Khaled", "track": "Aïcha", "title": "Khaled - Aïcha", "channel": "Khaled", "duration": 259},
        {"video_id": "Zgz8ybG6l-U", "artist": "Nancy Ajram", "track": "Ah W Noss", "title": "Nancy Ajram - Ah W Noss", "channel": "Nancy Ajram", "duration": 295},
        {"video_id": "ZRnzTTYk7_Q", "artist": "Ofra Haza", "track": "Im Nin' Alu", "title": "Ofra Haza - Im Nin' Alu", "channel": "Ofrachai (Ofra Alive) עפרהחי", "duration": 209},
        {"video_id": "vBu2OXGWBFI", "artist": "Rachid Taha", "track": "Ya Rayah", "title": "Rachid Taha - Ya Rayah", "channel": "RachidTahaOfficial", "duration": 235},
        {"video_id": "cpp69ghR1IM", "artist": "Tarkan", "track": "Şımarık", "title": "Tarkan - Şımarık", "channel": "Tarkan", "duration": 192},
    ),
    (30, "en"): (
        {"video_id": "8UNtQpMMSEM", "artist": "Astor Piazzolla", "track": "Libertango", "title": "Astor Piazzolla - Libertango", "channel": "Astor Piazzolla Oficial", "duration": 166},
        {"video_id": "Nmb80HXWsFQ", "artist": "Carlos Vives", "track": "La Gota Fría", "title": "Carlos Vives - La Gota Fría", "channel": "Carlos Vives", "duration": 217},
        {"video_id": "um1dSSPzc1I", "artist": "Gogol Bordello", "track": "Start Wearing Purple", "title": "Gogol Bordello - Start Wearing Purple", "channel": "Gogol Bordello", "duration": 224},
        {"video_id": "s11BuatTuXk", "artist": "The Pogues", "track": "Dirty Old Town", "title": "The Pogues - Dirty Old Town", "channel": "ThePoguesOfficial", "duration": 238},
        {"video_id": "07xTvC5a9YQ", "artist": "Yann Tiersen", "track": "La Valse d'Amélie", "title": "Yann Tiersen - La Valse d'Amélie", "channel": "Yann Tiersen", "duration": 136},
    ),
    (30, "ru"): (
        {"video_id": "RQAUp2XLcoo", "artist": "Золотое кольцо", "track": "Виновата ли я", "title": "Золотое кольцо - Виновата ли я", "channel": "Надежда КАДЫШЕВА", "duration": 145},
        {"video_id": "iXLSsrKcK-s", "artist": "Иван Купала", "track": "Кострома", "title": "Иван Купала - Кострома", "channel": "Ivan Kupala", "duration": 218},
        {"video_id": "eIFO24zRe4I", "artist": "Любэ", "track": "Батька Махно", "title": "Любэ - Батька Махно", "channel": "Любэ - Topic", "duration": 225},
        {"video_id": "4Et4p0SgtME", "artist": "Надежда Кадышева и ансамбль «Золотое кольцо»", "track": "Широка река", "title": "Надежда Кадышева и ансамбль «Золотое кольцо» - Широка река", "channel": "Надежда КАДЫШЕВА", "duration": 238},
        {"video_id": "8ciw2r8Dn1I", "artist": "Пелагея", "track": "Ой, да не вечер", "title": "Пелагея - Ой, да не вечер", "channel": "PELAGEYA", "duration": 317},
    ),
    (31, "en"): (
        {"video_id": "A7ZxRs45tTg", "artist": "Bicep", "track": "Glue", "title": "Bicep - Glue", "channel": "BICEP", "duration": 285},
        {"video_id": "FGBhQbmPwH8", "artist": "Daft Punk", "track": "One More Time", "title": "Daft Punk - One More Time", "channel": "Daft Punk", "duration": 321},
        {"video_id": "mMfxI3r_LyA", "artist": "Modjo", "track": "Lady (Hear Me Tonight)", "title": "Modjo - Lady (Hear Me Tonight)", "channel": "ModjoOfficial", "duration": 221},
        {"video_id": "8B0QJqzeAbc", "artist": "Purple Disco Machine", "track": "Hypnotized", "title": "Purple Disco Machine - Hypnotized", "channel": "Purple Disco Machine", "duration": 196},
        {"video_id": "Ps2Jc28tQrw", "artist": "Robin S", "track": "Show Me Love", "title": "Robin S - Show Me Love", "channel": "Spinnin' Records", "duration": 240},
        {"video_id": "FQlAEiCb8m0", "artist": "Stardust", "track": "Music Sounds Better with You", "title": "Stardust - Music Sounds Better with You", "channel": "Stardust", "duration": 263},
    ),
    (31, "ru"): (
        {"video_id": "quUTJXPH55Y", "artist": "Bob Sinclar", "track": "Love Generation", "title": "Bob Sinclar - Love Generation", "channel": "Bob Sinclar", "duration": 217},
        {"video_id": "FGBhQbmPwH8", "artist": "Daft Punk", "track": "One More Time", "title": "Daft Punk - One More Time", "channel": "Daft Punk", "duration": 321},
        {"video_id": "mMfxI3r_LyA", "artist": "Modjo", "track": "Lady (Hear Me Tonight)", "title": "Modjo - Lady (Hear Me Tonight)", "channel": "ModjoOfficial", "duration": 221},
        {"video_id": "Ps2Jc28tQrw", "artist": "Robin S", "track": "Show Me Love", "title": "Robin S - Show Me Love", "channel": "Spinnin' Records", "duration": 240},
        {"video_id": "FQlAEiCb8m0", "artist": "Stardust", "track": "Music Sounds Better with You", "title": "Stardust - Music Sounds Better with You", "channel": "Stardust", "duration": 263},
        {"video_id": "AwXKXl692KU", "artist": "Руки Вверх", "track": "Крошка моя", "title": "Руки Вверх - Крошка моя", "channel": "РУКИ ВВЕРХ!", "duration": 251},
    ),
    (32, "en"): (
        {"video_id": "A_XIF-ISBaM", "artist": "Boards of Canada", "track": "Dayvan Cowboy", "title": "Boards of Canada - Dayvan Cowboy", "channel": "Boards of Canada", "duration": 300},
        {"video_id": "CUYboWbVe0A", "artist": "Four Tet", "track": "Two Thousand and Seventeen", "title": "Four Tet - Two Thousand and Seventeen", "channel": "Four Tet", "duration": 253},
        {"video_id": "8Qq_zxDZDXM", "artist": "Jon Hopkins", "track": "Light Through the Veins", "title": "Jon Hopkins - Light Through the Veins", "channel": "Jon Hopkins", "duration": 260},
        {"video_id": "KkD7a82mTvY", "artist": "Röyksopp", "track": "Eple", "title": "Röyksopp - Eple", "channel": "Röyksopp", "duration": 218},
        {"video_id": "QX5XKFn7Ngo", "artist": "Tycho", "track": "Montana", "title": "Tycho - Montana", "channel": "Tycho", "duration": 329},
    ),
    (32, "ru"): (
        {"video_id": "Ng2vTXxnD20", "artist": "Boards of Canada", "track": "Dayvan Cowboy", "title": "Boards of Canada - Dayvan Cowboy", "channel": "Boards of Canada", "duration": 360},
        {"video_id": "WF34N4gJAKE", "artist": "Bonobo", "track": "Cirrus", "title": "Bonobo - Cirrus", "channel": "Bonobo", "duration": 202},
        {"video_id": "CUYboWbVe0A", "artist": "Four Tet", "track": "Two Thousand and Seventeen", "title": "Four Tet - Two Thousand and Seventeen", "channel": "Four Tet", "duration": 253},
        {"video_id": "SDNA934EEVk", "artist": "Tycho", "track": "A Walk", "title": "Tycho - A Walk", "channel": "Tycho", "duration": 317},
    ),
    (33, "en"): (
        {"video_id": "1PkD47rNkfY", "artist": "Bach", "track": "Air on the G String", "title": "Bach - Air on the G String", "channel": "HALIDONMUSIC", "duration": 363},
        {"video_id": "WNcsUNKlAKw", "artist": "Debussy", "track": "Clair de Lune", "title": "Debussy - Clair de Lune", "channel": "Rousseau", "duration": 314},
        {"video_id": "7lKo6TYDXCQ", "artist": "Grieg", "track": "Morning Mood", "title": "Grieg - Morning Mood", "channel": "Sony Classical", "duration": 249},
        {"video_id": "2WfaotSK3mI", "artist": "Satie", "track": "Gymnopédie No. 1", "title": "Satie - Gymnopédie No. 1", "channel": "Rousseau", "duration": 245},
        {"video_id": "3d4xXvF2ukY", "artist": "Schubert", "track": "Ave Maria", "title": "Schubert - Ave Maria", "channel": "André Rieu", "duration": 314},
        {"video_id": "jGFqtOdEIWk", "artist": "Vivaldi", "track": "Spring (The Four Seasons)", "title": "Vivaldi - Spring (The Four Seasons)", "channel": "Rousseau", "duration": 241},
    ),
    (33, "ru"): (
        {"video_id": "1PkD47rNkfY", "artist": "Bach", "track": "Air on the G String", "title": "Bach - Air on the G String", "channel": "HALIDONMUSIC", "duration": 363},
        {"video_id": "wfF0zHeU3Zs", "artist": "Beethoven", "track": "Für Elise", "title": "Beethoven - Für Elise", "channel": "Rousseau", "duration": 175},
        {"video_id": "3RSWjNiJq-o", "artist": "Grieg", "track": "Morning Mood", "title": "Grieg - Morning Mood", "channel": "Release - Topic", "duration": 222},
        {"video_id": "oy2zDJPIgwc", "artist": "Mozart", "track": "Eine kleine Nachtmusik", "title": "Mozart - Eine kleine Nachtmusik", "channel": "AllClassicalMusic", "duration": 348},
        {"video_id": "lgh68Swuak0", "artist": "Pachelbel", "track": "Canon in D", "title": "Pachelbel - Canon in D", "channel": "Orchestre de Chambre - Topic", "duration": 377},
        {"video_id": "EaTjt_iIs2s", "artist": "Satie", "track": "Gymnopédie No. 1", "title": "Satie - Gymnopédie No. 1", "channel": "Erik Satie - Topic", "duration": 200},
    ),
    (34, "en"): (
        {"video_id": "Z1VJWVwD2mA", "artist": "Brian Eno", "track": "An Ending (Ascent)", "title": "Brian Eno - An Ending (Ascent)", "channel": "SuperSun Records", "duration": 267},
        {"video_id": "DtVBCG6ThDk", "artist": "Elton John", "track": "Rocket Man", "title": "Elton John - Rocket Man", "channel": "Elton John", "duration": 282},
        {"video_id": "kpK4cDk2bRs", "artist": "Hans Zimmer", "track": "No Time for Caution", "title": "Hans Zimmer - No Time for Caution", "channel": "WaterTower Music", "duration": 246},
        {"video_id": "HrIJT_4Txqw", "artist": "John Williams", "track": "Star Wars", "title": "John Williams - Star Wars", "channel": "John Williams", "duration": 351},
        {"video_id": "Szdziw4tI9o", "artist": "Richard Strauss", "track": "Also sprach Zarathustra", "title": "Richard Strauss - Also sprach Zarathustra", "channel": "Berliner Philharmoniker", "duration": 115},
        {"video_id": "ECYLHiXvrBQ", "artist": "Vangelis", "track": "Blade Runner Blues", "title": "Vangelis - Blade Runner Blues", "channel": "Vangelis - Topic", "duration": 534},
    ),
    (34, "ru"): (
        {"video_id": "iYYRH4apXDo", "artist": "David Bowie", "track": "Space Oddity", "title": "David Bowie - Space Oddity", "channel": "David Bowie", "duration": 305},
        {"video_id": "kpK4cDk2bRs", "artist": "Hans Zimmer", "track": "No Time for Caution", "title": "Hans Zimmer - No Time for Caution", "channel": "WaterTower Music", "duration": 246},
        {"video_id": "HrIJT_4Txqw", "artist": "John Williams", "track": "Star Wars", "title": "John Williams - Star Wars", "channel": "John Williams", "duration": 351},
        {"video_id": "InyT9Gyoz_o", "artist": "Max Richter", "track": "On the Nature of Daylight", "title": "Max Richter - On the Nature of Daylight", "channel": "Max Richter", "duration": 396},
        {"video_id": "Szdziw4tI9o", "artist": "Richard Strauss", "track": "Also sprach Zarathustra", "title": "Richard Strauss - Also sprach Zarathustra", "channel": "Berliner Philharmoniker", "duration": 115},
        {"video_id": "8r7RWTaGezc", "artist": "Vangelis", "track": "Tears in Rain", "title": "Vangelis - Tears in Rain", "channel": "Vangelis - Topic", "duration": 181},
    ),
    (35, "en"): (
        {"video_id": "25QyCxVkXwQ", "artist": "Elton John", "track": "Can You Feel the Love Tonight", "title": "Elton John - Can You Feel the Love Tonight", "channel": "DisneyMusicVEVO", "duration": 175},
        {"video_id": "BS0T8Cd4UhA", "artist": "Idina Menzel", "track": "Let It Go", "title": "Idina Menzel - Let It Go", "channel": "DisneyMusicVEVO", "duration": 235},
        {"video_id": "4UM55ZuZdNo", "artist": "Peabo Bryson & Regina Belle", "track": "A Whole New World", "title": "Peabo Bryson & Regina Belle - A Whole New World", "channel": "Regina Belle - Topic", "duration": 243},
        {"video_id": "7vhA4KWXil0", "artist": "Randy Newman", "track": "You've Got a Friend in Me", "title": "Randy Newman - You've Got a Friend in Me", "channel": "Randy Newman", "duration": 125},
    ),
    (35, "ru"): (
        {"video_id": "x2VGBNjxDgk", "artist": "Бременские музыканты", "track": "Ничего на свете лучше нету", "title": "Бременские музыканты - Ничего на свете лучше нету", "channel": "Мультики студии Союзмультфильм", "duration": 133},
        {"video_id": "Ts9FzvX_QHI", "artist": "Весёлая карусель", "track": "Антошка", "title": "Весёлая карусель - Антошка", "channel": "Release - Topic", "duration": 137},
        {"video_id": "A1p63witULc", "artist": "Катерок", "track": "Чунга-Чанга", "title": "Катерок - Чунга-Чанга", "channel": "Release - Topic", "duration": 137},
        {"video_id": "Kl0iRrS-Ch0", "artist": "Летучий корабль", "track": "Я водяной", "title": "Летучий корабль - Я водяной", "channel": "Советский юмор", "duration": 89},
        {"video_id": "T967sIrSyVE", "artist": "Мама для мамонтёнка", "track": "Песня мамонтёнка", "title": "Мама для мамонтёнка - Песня мамонтёнка", "channel": "Музыка на советском телевидении", "duration": 82},
        {"video_id": "xPThnclc-TQ", "artist": "Приключения кота Леопольда", "track": "Если добрый ты", "title": "Приключения кота Леопольда - Если добрый ты", "channel": "Александр Калягин, Инструментальный ансамбль \"Мелодия\" - Topic", "duration": 210},
        {"video_id": "PApfC1dgAFg", "artist": "Умка", "track": "Колыбельная медведицы", "title": "Умка - Колыбельная медведицы", "channel": "Аида Ведищева - Topic", "duration": 89},
        {"video_id": "LgJ9CNjCReg", "artist": "Шапокляк", "track": "Голубой вагон", "title": "Шапокляк - Голубой вагон", "channel": "Release - Topic", "duration": 98},
    ),
    (36, "en"): (
        {"video_id": "y7FFLYXEOqA", "artist": "Cannonball Adderley", "track": "Mercy, Mercy, Mercy", "title": "Cannonball Adderley - Mercy, Mercy, Mercy", "channel": "Cannonball Adderley", "duration": 309},
        {"video_id": "izGwDsrQ1eQ", "artist": "George Michael", "track": "Careless Whisper", "title": "George Michael - Careless Whisper", "channel": "George Michael", "duration": 301},
        {"video_id": "Fo6aKnRnBxM", "artist": "Gerry Rafferty", "track": "Baker Street", "title": "Gerry Rafferty - Baker Street", "channel": "Gerry Rafferty", "duration": 261},
        {"video_id": "sK8XcwJlA3U", "artist": "Grover Washington Jr.", "track": "Just the Two of Us", "title": "Grover Washington Jr. - Just the Two of Us", "channel": "Grover Washington, Jr. - Topic", "duration": 444},
        {"video_id": "HT_Zs5FKDZE", "artist": "John Coltrane", "track": "Blue Train", "title": "John Coltrane - Blue Train", "channel": "John Coltrane", "duration": 644},
        {"video_id": "DVqurTHC9w4", "artist": "Sonny Rollins", "track": "St. Thomas", "title": "Sonny Rollins - St. Thomas", "channel": "Sonny Rollins", "duration": 236},
    ),
    (36, "ru"): (
        {"video_id": "LM-tJIYmHLk", "artist": "Dave Brubeck", "track": "Take Five", "title": "Dave Brubeck - Take Five", "channel": "Dave Brubeck", "duration": 324},
        {"video_id": "VyZiIuMufTA", "artist": "Henry Mancini", "track": "The Pink Panther", "title": "Henry Mancini - The Pink Panther", "channel": "Henry Mancini", "duration": 184},
        {"video_id": "mKf1x3CALAE", "artist": "Horace Silver", "track": "Song for My Father", "title": "Horace Silver - Song for My Father", "channel": "Horace Silver", "duration": 438},
        {"video_id": "HT_Zs5FKDZE", "artist": "John Coltrane", "track": "Blue Train", "title": "John Coltrane - Blue Train", "channel": "John Coltrane", "duration": 644},
        {"video_id": "sypK9CkzXM4", "artist": "John Coltrane", "track": "My Favorite Things", "title": "John Coltrane - My Favorite Things", "channel": "John Coltrane", "duration": 824},
        {"video_id": "DVqurTHC9w4", "artist": "Sonny Rollins", "track": "St. Thomas", "title": "Sonny Rollins - St. Thomas", "channel": "Sonny Rollins", "duration": 236},
    ),
    (37, "en"): (
        {"video_id": "9E6b3swbnWg", "artist": "Frédéric Chopin", "track": "Nocturne Op. 9 No. 2", "title": "Frédéric Chopin - Nocturne Op. 9 No. 2", "channel": "andrea romano", "duration": 269},
        {"video_id": "94-PAIMDhaQ", "artist": "Ludovico Einaudi", "track": "Una Mattina", "title": "Ludovico Einaudi - Una Mattina", "channel": "Ludovico Einaudi", "duration": 204},
        {"video_id": "NZuc3_kSRk4", "artist": "Max Richter", "track": "Vladimir's Blues", "title": "Max Richter - Vladimir's Blues", "channel": "Max Richter", "duration": 131},
        {"video_id": "-nBE9U7q1Uc", "artist": "Philip Glass", "track": "Opening", "title": "Philip Glass - Opening", "channel": "Philip Glass", "duration": 437},
        {"video_id": "NPBCbTZWnq0", "artist": "Yiruma", "track": "River Flows in You", "title": "Yiruma - River Flows in You", "channel": "Rousseau", "duration": 215},
    ),
    (37, "ru"): (
        {"video_id": "PErbSeBCjdY", "artist": "Erik Satie", "track": "Gnossienne No. 1", "title": "Erik Satie - Gnossienne No. 1", "channel": "Release - Topic", "duration": 250},
        {"video_id": "sR2W2scFS4Y", "artist": "Ludovico Einaudi", "track": "Nuvole Bianche", "title": "Ludovico Einaudi - Nuvole Bianche", "channel": "Ludovico Einaudi", "duration": 362},
        {"video_id": "PaXKf0JEzEA", "artist": "Yann Tiersen", "track": "Comptine d'un autre été", "title": "Yann Tiersen - Comptine d'un autre été", "channel": "Rousseau", "duration": 190},
        {"video_id": "NPBCbTZWnq0", "artist": "Yiruma", "track": "River Flows in You", "title": "Yiruma - River Flows in You", "channel": "Rousseau", "duration": 215},
    ),
    (38, "en"): (
        {"video_id": "9aiVTfkWdX8", "artist": "Booker T. & the M.G.'s", "track": "Green Onions", "title": "Booker T. & the M.G.'s - Green Onions", "channel": "Booker T. & The M.G.'s - Topic", "duration": 175},
        {"video_id": "XugIsZbTFy0", "artist": "Iron Butterfly", "track": "In-A-Gadda-Da-Vida", "title": "Iron Butterfly - In-A-Gadda-Da-Vida", "channel": "Iron Butterfly - Topic", "duration": 174},
        {"video_id": "PNk8NBqCEN8", "artist": "Led Zeppelin", "track": "Your Time Is Gonna Come", "title": "Led Zeppelin - Your Time Is Gonna Come", "channel": "Led Zeppelin", "duration": 281},
        {"video_id": "hxa6GUIkNac", "artist": "Procol Harum", "track": "A Whiter Shade of Pale", "title": "Procol Harum - A Whiter Shade of Pale", "channel": "Procol Harum - Topic", "duration": 249},
        {"video_id": "qoX6AKuYWL8", "artist": "The Doors", "track": "Light My Fire", "title": "The Doors - Light My Fire", "channel": "The Doors", "duration": 430},
        {"video_id": "JqqjErN-6Ns", "artist": "Vanilla Fudge", "track": "You Keep Me Hangin' On", "title": "Vanilla Fudge - You Keep Me Hangin' On", "channel": "Vanilla Fudge - Topic", "duration": 176},
    ),
    (38, "ru"): (
        {"video_id": "u1kZ9zYr7kk", "artist": "Deep Purple", "track": "Hush", "title": "Deep Purple - Hush", "channel": "Deep Purple Official", "duration": 202},
        {"video_id": "hxa6GUIkNac", "artist": "Procol Harum", "track": "A Whiter Shade of Pale", "title": "Procol Harum - A Whiter Shade of Pale", "channel": "Procol Harum - Topic", "duration": 249},
        {"video_id": "PqW4GCmQSt4", "artist": "The Animals", "track": "House of the Rising Sun", "title": "The Animals - House of the Rising Sun", "channel": "The Animals", "duration": 268},
        {"video_id": "_g_tuOS-iZ4", "artist": "The Doors", "track": "Light My Fire", "title": "The Doors - Light My Fire", "channel": "The Doors", "duration": 436},
        {"video_id": "8rZ_BkbbfRg", "artist": "Uriah Heep", "track": "July Morning", "title": "Uriah Heep - July Morning", "channel": "Uriah Heep Official Video", "duration": 635},
    ),}

# ---- END DATA ----

DICE_LANGS = ("ru", "en")


def dice_pick(prompt: int, lang: str, exclude=()) -> dict | None:
    """A random track of phrase `prompt` in language `lang`, outside `exclude`.

    None = there are no tracks for this phrase or language (the caller runs
    a regular search). Returns one and the same dict from DICE_TRACKS: it
    is not modified in place.
    """
    try:
        n = int(prompt)
    except (TypeError, ValueError):
        return None
    key = lang if lang in DICE_LANGS else DICE_LANGS[0]
    tracks = DICE_TRACKS.get((n, key)) or ()
    if not tracks:
        return None
    shown = {str(v).strip() for v in (exclude or ()) if str(v).strip()}
    fresh = [t for t in tracks if t["video_id"] not in shown]
    return secrets.choice(fresh or list(tracks))
