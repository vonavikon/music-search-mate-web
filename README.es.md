[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![Tests](https://github.com/vonavikon/music-search-mate-web/actions/workflows/tests.yml/badge.svg)](https://github.com/vonavikon/music-search-mate-web/actions/workflows/tests.yml) [![Bot de Telegram](https://img.shields.io/badge/bot-music--search--mate-0071e3)](https://github.com/vonavikon/music-search-mate-bot) [![VirusTotal](https://img.shields.io/badge/VirusTotal-62%2F62_clean-brightgreen)](https://www.virustotal.com/gui/file/8b5d98197090c2bd10277af38b28f63caf6669d7f11e0e7a76193f11cc770040)

# Music Search Mate Web

[Русский](README.ru.md) · [English](README.md) · **Español** · [Français](README.fr.md) · [简体中文](README.zh.md)

Una aplicación web que encuentra una canción a partir de una descripción en lenguaje natural: una frase de la letra, un estado de ánimo, la escena de una película en la que la escuchaste. **En vivo:** [musicsearchmate.pro](https://musicsearchmate.pro) · **Bot de Telegram:** [@music_search_mate_bot](https://t.me/music_search_mate_bot)

![Grabación de pantalla: una petición en lenguaje natural se convierte en consultas, se elige el mejor candidato, la ficha se abre con la letra y el tema suena en el reproductor fijo](docs/how-it-works.gif)

*Unos 45 segundos, sin sonido, interfaz en inglés. Una petición pasa por cuatro pasos (leer, buscar, elegir, completar la ficha). Después «Nope» toma el siguiente candidato del mismo conjunto, «Yes» mete el tema en la cola y «Find similar» inicia una nueva búsqueda a partir de la ficha. [MP4, frecuencia de fotogramas completa](docs/how-it-works.mp4).*

> an upbeat song from the morning run scene
> песня из рекламы, где парень бежит за автобусом
> something like Moby - Porcelain

La respuesta es una ficha de la canción: título, artista, portada, una breve biografía del artista, un dato sobre el tema y la letra, si existe. El tema completo suena en un reproductor fijo en la parte inferior de la página, y el archivo completo con etiquetas se puede descargar.

## Qué es

Music Search Mate es un buscador de grabaciones. No mantiene un catálogo propio: cuando describes una canción, busca en plataformas públicas (primero YouTube y, si YouTube da pocos resultados, SoundCloud) y construye la respuesta con lo que encuentra allí. El bot de Telegram [music-search-mate](https://github.com/vonavikon/music-search-mate-bot) hace lo mismo en un chat. Este repositorio es la versión web; ambos comparten el motor de búsqueda en `services/`.

No hay cuenta personal ni perfil de gustos. Una consulta escrita en el campo de búsqueda empieza siempre una búsqueda nueva; solo la cadena de «Nope» recuerda lo que descartaste.

## Qué hace

- **Búsqueda por descripción.** Un modelo de lenguaje convierte tus palabras en consultas de búsqueda; yt-dlp busca primero en YouTube y en SoundCloud si YouTube da pocos resultados; una segunda llamada al modelo elige el mejor candidato.
- **Búsqueda por enlace.** Un enlace a un tema de YouTube, SoundCloud, Bandcamp o VK pegado en el campo de búsqueda abre la ficha directamente (los enlaces a vídeos de VK también funcionan; los enlaces `vk.com/audio` se rechazan).
- **Una búsqueda que pregunta.** Cuando una petición se puede interpretar de más de una manera, el sitio hace una pregunta de clarificación en lugar de adivinar.
- **Explorar.** "Nope" pasa al siguiente candidato y recuerda lo que descartaste. "Find similar" busca a partir del tema de la ficha. "Fun fact" muestra un dato sobre el tema.
- **Sorpréndeme.** El dado reparte una de 38 peticiones preparadas (un género, un instrumento, una escena, una región, una fuente o un "suena como") junto con un tema que se comprobó que existe y suena.
- **Reproductor y cola.** Cada tema que marcas con "Yes" entra en la cola y suena en el reproductor fijo, uno tras otro. Donde la letra tiene tiempos, la línea actual sigue la reproducción.
- **Compartir.** Una ficha se abre por enlace, `/t/<videoId>`, con una imagen de vista previa en las apps de mensajería.
- **Descargas.** Audio como archivo `.m4a` con etiquetas de artista, título y álbum y con la portada. 30 descargas al día por visitante por defecto.
- **Dos idiomas.** Ruso e inglés, se cambia en el encabezado de la página.

## Cómo funciona la búsqueda

Una petición pasa por cuatro pasos.

1. **Leer la petición.** Un modelo de lenguaje convierte tus palabras en un plan de búsqueda: el tipo de petición (un tema concreto, un estado de ánimo, una canción de una película, un juego o un anuncio, o "parecida a esta"), el artista y el tema a los que se refiere y varias consultas redactadas como la gente titula sus vídeos. Una frase de la letra entra entre comillas. Un enlace se salta este paso.
2. **Buscar.** yt-dlp ejecuta las consultas en YouTube y devuelve los mejores resultados de cada una. Tres consultas van a la vez; el motor se detiene cuando el conjunto tiene suficientes temas distintos (unos 48). Si YouTube da pocos, también se consulta SoundCloud.
3. **Elegir.** Una segunda llamada al modelo compara los candidatos con la petición (títulos, canales, duraciones, reproducciones), elige uno y explica la elección en una línea. Cuando los candidatos son igual de plausibles o la confianza es baja, el sitio pregunta. Cuando hay varias versiones legítimas (original, en directo, remaster), ofrece una lista.
4. **Completar la ficha.** El tema recibe su portada, álbum y duración. La biografía del artista y los artistas similares vienen de Last.fm. La letra viene de LRCLIB cuando la tiene. "Fun fact" se busca petición a petición con un modelo con búsqueda web. El audio se descarga del origen con yt-dlp (ffmpeg lo convierte a `.m4a` sin recodificar cuando hace falta), y para la descarga se construye un `.m4a` con etiquetas.

Lo que pasa después de la primera respuesta:

- "Nope" toma el siguiente candidato del mismo conjunto, y los temas que descartaste no vuelven.
- "Find similar" inicia una nueva búsqueda a partir del tema de la ficha.
- "Yes" mete el tema en la cola.
- Una consulta escrita en el campo de búsqueda empieza una búsqueda nueva: el contexto de la petición anterior no se arrastra.

Sin clave de LLM se saltan el primer y el tercer paso: el sitio ejecuta la búsqueda simple y muestra la lista sin procesar de candidatos, marcada como ruta de reserva.

Las peticiones repetidas son baratas: resultados de búsqueda, metadatos y letras se guardan en caché, y la caché se puede compartir con una instancia del bot.

## Cómo está montado

```
navegador
  │  GET /api/search/stream (SSE)
  ▼
FastAPI  web/app.py        rutas, límites, sesiones, antiabuso
  │      web/pipeline.py   la ficha: metadatos, el conjunto de refinamiento
  ▼
motor    services/         compartido con el bot de Telegram
         el LLM convierte la descripción en consultas, yt-dlp busca,
         Last.fm añade biografías y artistas similares,
         una segunda llamada al LLM clasifica
  │
  │  ficha, candidatos y progreso como eventos SSE
  │  audio: GET /api/stream/<id> (yt-dlp, ffmpeg)   descarga: GET /api/download/<id>
  ▼
front    web/static/       JavaScript sin framework ni paso de compilación
```

El resto de `web/` son módulos de apoyo: cachés de resultados de búsqueda, enlaces resueltos y metadatos, la prueba de trabajo y el honeypot, el almacén de eventos, las imágenes de las fichas para compartir. El front son unos pocos scripts sin paso de compilación: `app.js` contiene la pantalla de búsqueda, y los más pequeños se ocupan del tema, los sonidos, el fondo y las páginas informativas.

## Operación

- **Protección contra abusos.** Límites por hora por dirección y por sesión, una prueba de trabajo para los visitantes marcados y techos por hora para todo el proceso; cada límite es una variable de entorno.
- **Observabilidad.** Analítica local en SQLite con identificadores con sal (los eventos de búsqueda se conservan 90 días, las reacciones "Yes" y "Nope" 180 días), Google Analytics 4 y trazas en Langfuse opcionales, métricas Prometheus para el operador (localhost por defecto).

## Ejecutar desde el código fuente

Necesitas Python 3.12+, ffmpeg y [deno](https://deno.com) en el PATH. deno es el runtime de JavaScript que yt-dlp usa para resolver el n-challenge de YouTube.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r web/requirements.txt
cp web.env.example .env      # la aplicación lee .env desde la raíz del proyecto
python -m uvicorn web.app:create_app --factory --port 8780
```

Abre <http://127.0.0.1:8780>.

### Con Docker

```bash
cp web.env.example web.env
mkdir -p data temp && chown -R 10001:10001 data temp   # el contenedor corre como uid 10001
docker compose up -d --build
```

`chown` necesita `sudo` en la mayoría de los sistemas.

Para un dominio público pon delante tu propio proxy HTTPS (ver las notas en `docker-compose.yml`).

### Claves

Todas son opcionales y el sitio arranca sin ninguna: sin clave de LLM recurre a una búsqueda simple.

- `BOTHUB_API_KEY`: clave de una pasarela LLM compatible con OpenAI. La pasarela es `BOTHUB_BASE` (por defecto `https://openai.bothub.chat/v1`), los modelos son `LLM_MODEL` para la búsqueda y `LLM_MODEL_SONAR` para los datos.
- `LASTFM_API_KEY`: biografías de artistas, artistas similares y la búsqueda "Find similar". Sin ella la ficha muestra solo lo que encontró la búsqueda.
- `LANGFUSE_HOST`, `WEB_LANGFUSE_PUBLIC_KEY`, `WEB_LANGFUSE_SECRET_KEY`: trazas opcionales.
- `WEB_GA4_MEASUREMENT_ID`, `WEB_GA4_API_SECRET`: Google Analytics 4 opcional.
- `MSM_CACHE_TOKEN`: caché de metadatos compartida con una instancia del bot (`services/cache_api.py`), opcional. Su dirección es `MSM_CACHE_URL`, `http://127.0.0.1:8090` por defecto.

Cada límite también es una variable de entorno: búsquedas por hora (`WEB_RATE_LIMIT_PER_HOUR`, 3 por defecto), descargas al día (`WEB_DOWNLOAD_DAILY_LIMIT`, 30), el límite diario de datos, los límites de audio y de letras, el tamaño del conjunto de audio (`WEB_AUDIO_POOL_MB`, 500). Los techos del proceso completo también se configuran con variables: búsquedas, aperturas de fichas por enlace, letras, preparaciones de audio y consultas de contexto de datos por hora móvil (`WEB_SEARCH_GLOBAL_PER_HOUR`, `WEB_RESOLVE_GLOBAL_PER_HOUR`, `WEB_LYRICS_GLOBAL_PER_HOUR`, `WEB_STREAM_PREP_GLOBAL_PER_HOUR`, `WEB_FACT_CONTEXT_GLOBAL_PER_HOUR`), llamadas a sonar por día (`WEB_FACT_GLOBAL_DAILY_LIMIT`) y búsquedas con LLM por día para todos los visitantes (`GLOBAL_DAILY_SEARCH_BUDGET`, 1000 por defecto); 0 desactiva un techo. `/metrics` (métricas Prometheus para el operador) responde solo a las direcciones de `WEB_METRICS_ALLOW` (localhost por defecto); en Docker, añade ahí la puerta de enlace de la red del contenedor.

## Pruebas

Los tests del sitio están en `tests/` y corren sin red: los servicios externos van con mocks y la suite rechaza cualquier conexión real, así que no hacen falta claves.

```bash
pip install -r requirements.txt -r web/requirements.txt -r requirements-dev.txt
python -m pytest tests/ -q
```

## Limitaciones

La calidad de la búsqueda depende de lo bien que el LLM te entienda. yt-dlp vive de los internos de YouTube, así que cuando YouTube cambia algo, la reproducción y las descargas pueden romperse hasta que una compilación nueva lo arregle.

El servicio es una herramienta de búsqueda, no una biblioteca musical, y no publica nada propio: el audio viene de las plataformas de origen y los derechos se quedan con los autores. Para reproducir y entregar archivos, el servidor guarda copias temporales. Después de una búsqueda descarga por adelantado el tema encontrado y conserva el archivo 30 minutos por defecto, por si el visitante lo reproduce o lo descarga. Los temas más reproducidos viven más tiempo en un conjunto acotado (500 MB por defecto) para que una repetición empiece de inmediato. Lo demás en el disco son cachés: resultados de búsqueda, metadatos, letras e imágenes para compartir. Las portadas que se muestran durante una búsqueda están en una caché preconstruida (`web/static/artcache/`) que no está en el repositorio; sin ella se omite la animación. A una instancia propia se le pueden dar las cookies de una cuenta de YouTube para evitar las comprobaciones de bots: `YTDLP_COOKIEFILE` es la ruta al archivo de cookies y, en Docker, el archivo debe estar bajo los volúmenes montados `data/` o `temp/`. YouTube puede bloquear esa cuenta por ello.

No hay una API pública con soporte: los endpoints HTTP sirven al propio front del sitio.

## Espejo y reportes de errores

Este repositorio es un espejo de solo lectura: se regenera a partir del código fuente privado en cada versión, así que una pull request no se puede fusionar tal cual (el mantenedor lee todas y traslada lo que encaja). Los reportes de errores son bienvenidos en [Issues](https://github.com/vonavikon/music-search-mate-web/issues). Si el track no es el que buscabas, añade tu consulta, el track que recibiste y el que tenías en mente. Problemas de seguridad: escríbelos en privado a través de la [página de contacto](https://musicsearchmate.pro/contact), no en un issue público.

## Licencia

Los iconos de trazo vienen de [Feather](https://feathericons.com) (MIT), las marcas de los servicios de [Simple Icons](https://simpleicons.org) (CC0); más detalles en `THIRD_PARTY_LICENSES.md`.

MIT. El proyecto no está afiliado a YouTube, SoundCloud, Bandcamp, VK, Last.fm, LRCLIB, MusicBrainz, Telegram, GitHub ni LinkedIn.
