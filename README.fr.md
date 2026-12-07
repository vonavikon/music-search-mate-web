[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![Tests](https://github.com/vonavikon/music-search-mate-web/actions/workflows/tests.yml/badge.svg)](https://github.com/vonavikon/music-search-mate-web/actions/workflows/tests.yml) [![Bot Telegram](https://img.shields.io/badge/bot-music--search--mate-0071e3)](https://github.com/vonavikon/music-search-mate-bot) [![VirusTotal](https://img.shields.io/badge/VirusTotal-62%2F62_clean-brightgreen)](https://www.virustotal.com/gui/file/62b054cbe40165b0a5c5db003c23d71e658a552c6e67bcc01c2c0d37915035d2)

# Music Search Mate Web

[Русский](README.ru.md) · [English](README.md) · [Español](README.es.md) · **Français** · [简体中文](README.zh.md)

Une application web qui trouve une chanson à partir d'une description en langage naturel : une ligne de paroles, une ambiance, la scène du film où vous l'avez entendue. **En ligne :** [musicsearchmate.pro](https://musicsearchmate.pro) · **Bot Telegram :** [@music_search_mate_bot](https://t.me/music_search_mate_bot)

![Enregistrement d'écran : une demande en langage naturel devient des requêtes, le meilleur candidat est retenu, la fiche s'ouvre avec les paroles et le titre se joue dans le lecteur fixé](docs/how-it-works.gif)

*Environ 45 secondes, sans son, interface en anglais. Une demande passe par quatre étapes (lire, chercher, choisir, remplir la fiche). Ensuite « Nope » prend le candidat suivant du même pool, « Yes » met le titre dans la file et « Find similar » lance une nouvelle recherche à partir de la fiche. [MP4, fréquence d'images complète](docs/how-it-works.mp4).*

> an upbeat song from the morning run scene
> песня из рекламы, где парень бежит за автобусом
> something like Moby - Porcelain

La réponse est une fiche du titre : nom, artiste, pochette, une courte bio de l'artiste, un fait à propos du titre et les paroles quand elles existent. Le titre entier se joue dans un lecteur fixé en bas de la page, et le fichier complet avec ses tags peut être téléchargé.

## Ce que c'est

Music Search Mate est un moteur de recherche d'enregistrements. Il ne tient aucun catalogue : quand vous décrivez une chanson, il cherche sur des plateformes publiques (d'abord YouTube, puis SoundCloud quand YouTube donne trop peu) et construit la réponse avec ce qu'il y trouve. Le bot Telegram [music-search-mate](https://github.com/vonavikon/music-search-mate-bot) fait la même chose dans une conversation. Ce dépôt est la version web ; les deux partagent le moteur de recherche dans `services/`.

Il n'y a ni compte personnel ni profil de goûts. Une demande saisie dans le champ de recherche repart toujours d'une recherche nouvelle ; seule la chaîne de « Nope » retient ce que vous avez écarté.

## Ce qu'elle fait

- **Recherche par description.** Un modèle de langage transforme vos mots en requêtes ; yt-dlp cherche d'abord sur YouTube, puis sur SoundCloud si YouTube donne trop peu ; un second appel au modèle choisit le meilleur candidat.
- **Recherche par lien.** Un lien vers un titre YouTube, SoundCloud, Bandcamp ou VK collé dans le champ de recherche ouvre directement la fiche (les liens vers une vidéo VK fonctionnent aussi ; les liens `vk.com/audio` sont refusés).
- **Une recherche qui redemande.** Quand une demande peut se lire de plusieurs façons, le site pose une question de précision au lieu de deviner.
- **Explorer.** « Nope » passe au candidat suivant et retient ce que vous avez écarté. « Find similar » cherche à partir du titre de la fiche. « Fun fact » affiche un fait sur le titre.
- **Surprends-moi.** Le dé distribue l'une des 38 demandes prêtes à l'emploi (un genre, un instrument, une scène, une région, une source ou un « ça ressemble à ») avec un titre vérifié : il existe et il se joue.
- **Lecteur et file d'attente.** Chaque titre marqué « Yes » rejoint la file et se joue dans le lecteur fixé, l'un après l'autre. Là où les paroles ont des timings, la ligne en cours suit la lecture.
- **Partager.** Une fiche s'ouvre par lien, `/t/<videoId>`, avec une image d'aperçu dans les messageries.
- **Téléchargements.** L'audio en fichier `.m4a` avec les tags artiste, titre et album et la pochette. 30 téléchargements par jour et par visiteur par défaut.
- **Deux langues.** Russe et anglais, on change dans l'en-tête de la page.

## Comment fonctionne la recherche

Une demande passe par quatre étapes.

1. **Lire la demande.** Un modèle de langage transforme vos mots en plan de recherche : le type de demande (un titre précis, une ambiance, une chanson d'un film, d'un jeu ou d'une pub, ou « pareille à celle-ci »), l'artiste et le titre visés, et plusieurs requêtes formulées comme les gens intitulent leurs vidéos. Une ligne de paroles est placée entre guillemets. Un lien saute cette étape.
2. **Chercher.** yt-dlp lance les requêtes sur YouTube et renvoie les meilleurs résultats de chacune. Trois requêtes tournent à la fois ; le moteur s'arrête quand le pool contient assez de titres distincts (environ 48). Si YouTube donne trop peu, SoundCloud est interrogé aussi.
3. **Choisir.** Un second appel au modèle compare les candidats à la demande (titres, chaînes, durées, vues), en retient un et explique le choix en une ligne. Quand les candidats se valent ou que la confiance est faible, le site redemande. Quand plusieurs versions sont légitimes (originale, live, remaster), il propose une liste.
4. **Remplir la fiche.** Le titre reçoit sa pochette, son album et sa durée. La bio de l'artiste et les artistes similaires viennent de Last.fm. Les paroles viennent de LRCLIB quand il les a. « Fun fact » est cherché à la demande par un modèle avec recherche web. L'audio est récupéré depuis la source avec yt-dlp (ffmpeg le convertit en `.m4a` sans réencodage quand il le faut), et un `.m4a` avec tags est construit pour le téléchargement.

Ce qui se passe après la première réponse :

- « Nope » prend le candidat suivant du même pool, et les titres écartés ne reviennent pas.
- « Find similar » lance une nouvelle recherche à partir du titre de la fiche.
- « Yes » met le titre dans la file.
- Une demande saisie dans le champ de recherche repart d'une recherche nouvelle : le contexte de la demande précédente n'est pas repris.

Sans clé de LLM, la première et la troisième étapes sont sautées : le site lance la recherche simple et affiche la liste brute des candidats, marquée comme solution de repli.

Les demandes répétées coûtent peu : résultats de recherche, métadonnées et paroles sont en cache, et le cache peut être partagé avec une instance du bot.

## Comment c'est fait

```
navigateur
  │  GET /api/search/stream (SSE)
  ▼
FastAPI  web/app.py        routes, limites, sessions, anti-abus
  │      web/pipeline.py   la fiche : métadonnées, le pool de raffinement
  ▼
moteur   services/         partagé avec le bot Telegram
         le LLM transforme la description en requêtes, yt-dlp cherche,
         Last.fm ajoute les bios et les artistes similaires,
         un second appel au LLM classe
  │
  │  fiche, candidats et progression en événements SSE
  │  audio : GET /api/stream/<id> (yt-dlp, ffmpeg)   téléchargement : GET /api/download/<id>
  ▼
front    web/static/       JavaScript brut, sans étape de build
```

Le reste de `web/` est fait de modules de soutien : caches de résultats de recherche, de liens résolus et de métadonnées, la preuve de travail et le pot de miel, le magasin d'événements, les images des fiches à partager. Le front est une poignée de scripts sans étape de build : `app.js` porte l'écran de recherche, les plus petits s'occupent du thème, des sons, du fond et des pages d'information.

## Exploitation

- **Protection contre les abus.** Limites horaires par adresse et par session, une preuve de travail pour les visiteurs signalés et des plafonds horaires pour tout le processus ; chaque limite est une variable d'environnement.
- **Observabilité.** Analytique locale en SQLite avec des identifiants salés (les événements de recherche sont gardés 90 jours, les réactions « Yes » et « Nope » 180 jours), Google Analytics 4 et traçage Langfuse en option, métriques Prometheus pour l'opérateur (localhost par défaut).

## Lancer depuis les sources

Il faut Python 3.12+, ffmpeg et [deno](https://deno.com) dans le PATH. deno est le runtime JavaScript que yt-dlp utilise pour résoudre la n-challenge de YouTube.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r web/requirements.txt
cp web.env.example .env      # l'application lit .env à la racine du projet
python -m uvicorn web.app:create_app --factory --port 8780
```

Ouvrir <http://127.0.0.1:8780>.

### Avec Docker

```bash
cp web.env.example web.env
mkdir -p data temp && chown -R 10001:10001 data temp   # le conteneur tourne sous l'uid 10001
docker compose up -d --build
```

`chown` réclame `sudo` sur la plupart des systèmes.

Pour un domaine public, placez devant votre propre proxy HTTPS (voir les notes dans `docker-compose.yml`).

### Clés

Toutes sont optionnelles et le site démarre sans aucune : sans clé de LLM, il bascule sur la recherche simple.

- `BOTHUB_API_KEY` : clé pour une passerelle LLM compatible OpenAI. La passerelle est `BOTHUB_BASE` (`https://openai.bothub.chat/v1` par défaut), les modèles sont `LLM_MODEL` pour la recherche et `LLM_MODEL_SONAR` pour les faits.
- `LASTFM_API_KEY` : bios d'artistes, artistes similaires et la recherche « Find similar ». Sans elle, la fiche montre seulement ce que la recherche a trouvé.
- `LANGFUSE_HOST`, `WEB_LANGFUSE_PUBLIC_KEY`, `WEB_LANGFUSE_SECRET_KEY` : traçage en option.
- `WEB_GA4_MEASUREMENT_ID`, `WEB_GA4_API_SECRET` : Google Analytics 4 en option.
- `MSM_CACHE_TOKEN` : cache de métadonnées partagé avec une instance du bot (`services/cache_api.py`), en option. Son adresse est `MSM_CACHE_URL`, `http://127.0.0.1:8090` par défaut.

Chaque limite est aussi une variable d'environnement : recherches par heure (`WEB_RATE_LIMIT_PER_HOUR`, 3 par défaut), téléchargements par jour (`WEB_DOWNLOAD_DAILY_LIMIT`, 30), limite quotidienne des faits, limites de l'audio et des paroles, taille du pool audio (`WEB_AUDIO_POOL_MB`, 500). Les plafonds du processus entier sont aussi des variables : recherches, ouvertures de fiches par lien, paroles, préparations audio et recherches de contexte de faits par heure glissante (`WEB_SEARCH_GLOBAL_PER_HOUR`, `WEB_RESOLVE_GLOBAL_PER_HOUR`, `WEB_LYRICS_GLOBAL_PER_HOUR`, `WEB_STREAM_PREP_GLOBAL_PER_HOUR`, `WEB_FACT_CONTEXT_GLOBAL_PER_HOUR`), appels à sonar par jour (`WEB_FACT_GLOBAL_DAILY_LIMIT`) et recherches avec LLM par jour pour tous les visiteurs (`GLOBAL_DAILY_SEARCH_BUDGET`, 1000 par défaut) ; 0 désactive un plafond. `/metrics` (métriques Prometheus pour l'opérateur) ne répond qu'aux adresses de `WEB_METRICS_ALLOW` (localhost par défaut) ; sous Docker, ajoutez-y la passerelle du réseau du conteneur.

## Tests

Les tests du site sont dans `tests/` et tournent hors ligne : les services externes sont simulés et la suite refuse toute connexion réelle, donc aucune clé n'est nécessaire.

```bash
pip install -r requirements.txt -r web/requirements.txt -r requirements-dev.txt
python -m pytest tests/ -q
```

## Limites

La qualité de la recherche dépend de la façon dont le LLM vous comprend. yt-dlp vit des rouages de YouTube : quand YouTube change quelque chose, la lecture et les téléchargements peuvent casser jusqu'à ce qu'une nouvelle version corrige.

Le service est un outil de recherche, pas une bibliothèque musicale, et il ne publie rien de lui-même : l'audio vient des plateformes sources et les droits restent aux auteurs. Pour lire et livrer des fichiers, le serveur garde des copies temporaires. Après une recherche, il va chercher d'avance le titre trouvé et conserve le fichier 30 minutes par défaut, au cas où le visiteur le lise ou le télécharge. Les titres les plus joués vivent plus longtemps dans un pool borné (500 Mo par défaut) pour qu'une nouvelle écoute démarre tout de suite. Le reste sur le disque sont des caches : résultats de recherche, métadonnées, paroles et images de partage. Les pochettes affichées pendant une recherche viennent d'un cache préconstruit (`web/static/artcache/`) absent du dépôt ; sans lui, l'animation est ignorée. On peut donner à une instance propre les cookies d'un compte YouTube pour éviter les vérifications anti-bots : `YTDLP_COOKIEFILE` est le chemin du fichier de cookies et, sous Docker, le fichier doit se trouver sous les volumes montés `data/` ou `temp/`. YouTube peut bloquer ce compte pour cela.

Il n'y a pas d'API publique prise en charge : les routes HTTP servent le propre front du site.

## Miroir et signalements de bugs

Ce dépôt est un miroir en lecture seule: il est régénéré à partir des sources privées à chaque version, donc une pull request ne peut pas être fusionnée telle quelle (le mainteneur les lit toutes et reporte ce qui convient). Les rapports de bugs sont les bienvenus dans [Issues](https://github.com/vonavikon/music-search-mate-web/issues). Pour un mauvais titre, ajoutez votre requête, le titre obtenu et celui que vous cherchiez. Problèmes de sécurité: écrivez en privé via la [page de contact](https://musicsearchmate.pro/contact) plutôt qu'un issue public.

## Licence

Les icônes au trait viennent de [Feather](https://feathericons.com) (MIT), les marques des services de [Simple Icons](https://simpleicons.org) (CC0) ; voir `THIRD_PARTY_LICENSES.md`.

MIT. Le projet n'est affilié ni à YouTube, ni à SoundCloud, Bandcamp, VK, Last.fm, LRCLIB, MusicBrainz, Telegram, GitHub ou LinkedIn.
