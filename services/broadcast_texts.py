"""Texts of the release announcement (broadcast + EN/RU toggle).

Single source of truth: a standalone script sends these, the `bc:` callback
in bot/handler.py swaps them in place. Kept in a dependency-free module so
a stdlib-only script can import it inside the container.

The Russian text is the owner's (15.12.2026): written by the owner on the
draft of the agent, two touches of grammar listed in the commit. The English
text follows it. Sent as plain text: no markup in either.
"""
BROADCAST_TEXTS = {
    "ru": "\n\n".join([
        "Привет! Мы обновили нашего бота, теперь длинные ролики скачиваются аудио, "
        "и появились два инструмента, чтобы резать ролик на части.",
        "Что нового:\n"
        "• Аудио длинного ролика. Часовой микс, альбом или концерт раньше не скачивались "
        "аудио, теперь скачиваются. Формат на выбор: MP3 320, 192, 128, 64, 32 или M4A. "
        "Возле каждого формата написан размер будущего файла.\n"
        "• Кусок по времени. Нужно не всё, а отрезок: нажмите «Кусок по времени» и напишите, "
        "например, «12:30-18:00». До пяти отрезков за раз, каждый придёт отдельным файлом.\n"
        "• Разбивка на треки. Бот находит границы треков и показывает список с названиями. "
        "Нажмите на номера нужных треков и выберите формат: придут только они. "
        "В имени файла название трека, в тегах исполнитель.",
        "Как это найти: пришлите ссылку на ролик и нажмите «Аудио». Дальше выбор формата, "
        "а у роликов от пяти минут ещё два инструмента: «Кусок по времени» и «Разбить на треки».",
        "Разбивка работает, если у ролика есть главы, список треков в описании или тишина "
        "между треками. Сведённый микс без глав и списка бот на треки не разрежет, "
        "тогда выручит «Кусок по времени».",
        "По времени: M4A на час звука готовится за 15-25 секунд, MP3 около двух минут.",
        "Наш проект сделан на чистом энтузиазме, и мы против какой-либо рекламы, убивающей "
        "эстетику продукта. Если этот проект как-то сделал вашу жизнь лучше, поддержите нас: /donate",
    ]),
    "en": "\n\n".join([
        "Hi! We've updated our bot: long videos now download as audio, "
        "and there are two new tools for cutting a video into parts.",
        "What's new:\n"
        "• Audio from a long video. An hour-long mix, an album or a concert used to fail "
        'as audio. Now they download. Pick the format: MP3 320, 192, 128, 64, 32 or M4A. '
        "The size of the future file is shown next to each format.\n"
        '• Cut by time. When you need one part and not the whole video: tap "Cut by time" '
        'and type something like "12:30-18:00". Up to five parts at once, '
        "each one arrives as its own file.\n"
        "• Split into tracks. The bot finds the track boundaries and shows a list with "
        "titles. Tap the numbers of the tracks you want and pick a format: only those "
        "arrive. Each file is named after its track, with the artist in the tags.",
        'Where to find it: send a link to a video and tap "Audio". Then pick a format. '
        'Videos of five minutes or longer also get the two tools: "Cut by time" and '
        '"Split into tracks". The whole flow, from the link to the file, is in English now.',
        'Splitting works when the video has chapters, a track list in its description, '
        'or silence between tracks. A seamless mix without chapters or a list won\'t split. '
        '"Cut by time" is the way then.',
        "Timing: M4A for an hour of audio takes 15 to 25 seconds, MP3 about two minutes.",
        "Our project runs on pure enthusiasm, and we're against any advertising that kills "
        "the product's aesthetics. If this project has made your life better in any way, "
        "support us: /donate",
    ]),
}

# events-table marker: one row per user that already received the message;
# a rerun skips them, so an interrupted broadcast resumes without duplicates.
# Every broadcast gets its own mark: the November one (bc_2026_11) must not
# skip the readers of this one.
BROADCAST_MARK = "bc_2026_12_audio"
