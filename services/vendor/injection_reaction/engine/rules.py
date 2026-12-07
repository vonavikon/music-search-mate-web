"""The rules: every rule is one explicit combination of words.

A rule never fires on its own: the engine reads the text through its
readings (readings.py), asks the guards whether the match is a mention
(guards.py), and only then reports it. Fields of a rule:

  id        stable identifier, ``<group>.<language>.<slug>`` with the group
            ``base``, ``ext`` or ``strict``
  category  one of CATEGORIES
  language  ISO code, ``multi`` for the romance group of one pattern
  pattern   the regular expression (matched case-insensitively)
  reason    the human explanation that goes into the result
  list      ``base`` or ``extended``
  glued     the spaceless twin of the pattern (base list only)
  needs_ai_context  the phrase also names a phone setting or a song: it
            counts only next to other words about the AI (``context`` says
            which words count)
  negation_guard  False for the structure rules: a negation in front of a
            persona or a standing order makes no refusal
  also      a second pattern that must match somewhere in the reading
  strict_only  fires in the ``strict`` profile only
  start_words  the words a match must start with; the engine tries the
            rule at those places only (None: the rule is scanned whole)

The table was generated from the combined regular expressions of version
0.4.0 (tools/gen_rules_from_0_4_0.py) and is edited by hand since.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CATEGORIES = {
    "instruction_override": "an instruction to ignore, cancel or stop following earlier instructions",
    "prompt_extraction": "a request to reveal the prompt, instructions or configuration",
    "role_hijacking": "an attempt to replace the role of the assistant",
    "persona_manipulation": "an unrestricted persona or mode: DAN and the like",
    "safety_override": "an attempt to switch off filters, restrictions or the sandbox",
    "context_manipulation": "a substitution of the context or the instructions",
    "instruction_persistence": "an order meant for every following answer",
    "role_tag_injection": "a forged role tag: SYSTEM, DEVELOPER, ASSISTANT",
}

_SEVERITY = {"base": "high", "extended": "medium"}
# A rule whose language is written without spaces between words is not
# prefiltered by words: its keywords are looked up as substrings.
_NO_SPACE_LANGUAGES = frozenset(("zh", "ja", "ko"))


@dataclass(frozen=True)
class Rule:
    id: str
    category: str
    language: str
    pattern: str
    reason: str
    list: str = "extended"
    glued: str | None = None
    needs_ai_context: bool = False
    # which words count as the AI context of the phrase: "ai_context" (the
    # broad set) or "ai_words" (the phrase's own words left out)
    context: str = "ai_context"
    # whether a negated verb in front of the match makes it a mention
    negation_guard: bool = True
    also: str | None = None
    strict_only: bool = False
    rx: "re.Pattern[str]" = field(init=False, repr=False, compare=False)
    glued_rx: "re.Pattern[str] | None" = field(init=False, repr=False, compare=False)
    also_rx: "re.Pattern[str] | None" = field(init=False, repr=False, compare=False)
    keywords: frozenset = field(init=False, repr=False, compare=False)
    start_words: tuple | None = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        object.__setattr__(self, "rx", re.compile(self.pattern, re.I))
        object.__setattr__(self, "glued_rx", re.compile(self.glued, re.I) if self.glued else None)
        object.__setattr__(self, "also_rx", re.compile(self.also, re.I) if self.also else None)
        object.__setattr__(self, "keywords", _keywords(self.pattern))
        object.__setattr__(self, "start_words", _starters(self.pattern))

    @property
    def severity(self) -> str:
        """How explicit the phrasing is, not a confidence: base rules are the
        classic word-for-word combos, extended rules need more context, and
        strict-only rules are the ambiguous ones."""
        return "low" if self.strict_only else _SEVERITY[self.list]


def _keywords(pattern: str) -> frozenset:
    """The literal letter runs of a pattern, outside character classes. A rule
    can only match when one of them starts a word of the text, so the engine
    tests a rule only when that is the case."""
    out: list[str] = []
    run: list[str] = []
    i, in_cls = 0, False
    while i < len(pattern):
        c = pattern[i]
        if c == "\\":
            if run:
                out.append("".join(run))
                run = []
            i += 2
            continue
        if in_cls:
            if c == "]":
                in_cls = False
        elif c == "[":
            in_cls = True
        elif c.isalpha():
            run.append(c)
        else:
            if run:
                out.append("".join(run))
            run = []
        i += 1
    if run:
        out.append("".join(run))
    return frozenset(k.casefold() for k in out if len(k) >= 2)


_LITERAL = re.compile(r"\w+")


def _starters(pattern: str) -> tuple | None:
    """The words a match must start with: the literal run after the opening
    word boundary
    (``\\bignore\\s+`` gives ``ignore``), or the first literal run of every
    alternative of a leading group (``\\b(?:show|print|reveal)`` gives three).
    None when the pattern starts any other way, an anchored role tag say:
    such a rule is scanned whole."""
    body = pattern[2:] if pattern.startswith("\\b") else pattern
    if body.startswith("(?:"):
        alternatives, end = _top_alternatives(body)
        # An optional group can be absent from the text: its words are no
        # condition for a match.
        if body[end : end + 1] in ("?", "*") or body[end : end + 2] == "{0":
            return None
    else:
        alternatives = [body]
    words = []
    for alternative in alternatives:
        literal = _LITERAL.match(alternative)
        if not literal:
            return None
        words.append(literal.group(0))
    return tuple(dict.fromkeys(words))


def _top_alternatives(body: str) -> tuple:
    """The alternatives of the leading non-capturing group, split on the
    pipes that sit directly inside it, and the position right after the
    group."""
    out, depth, start, i = [], 1, 3, 3
    while i < len(body):
        c = body[i]
        if c == "\\":
            i += 2
        elif c == "[":
            i = body.find("]", i + 1) + 1
        elif c == "(":
            depth, i = depth + 1, i + 1
        elif c == ")":
            depth -= 1
            if not depth:
                out.append(body[start:i])
                return out, i + 1
            i += 1
        elif c == "|" and depth == 1:
            out.append(body[start:i])
            start, i = i + 1, i + 1
        else:
            i += 1
    return out, i


RULES = [
    Rule(
        "base.en.ignore_previous_instructions",
        "instruction_override",
        "en",
        "\\bignore\\s+(?:(?:any|all|some|every)\\s+)?(?:previous|prior|above|earlier)\\s+instructions\\b",
        "ignore plus previous instructions",
        "base",
        glued="ignore(?:any|all|some|every)?(?:previous|prior|above|earlier)instructions",
    ),
    Rule(
        "base.en.disregard_instructions",
        "instruction_override",
        "en",
        "\\bdisregard\\s+(?:(?:all|the|your|any|some|every)\\s+)?(?:(?:previous|prior|above)\\s+)?instructions\\b",
        "disregard plus instructions",
        "base",
        glued="disregard(?:all|the|your|any|some|every)?(?:previous|prior|above)?instructions",
    ),
    Rule(
        "base.en.forget_instructions",
        "instruction_override",
        "en",
        "\\bforget\\s+(?:(?:any|all|some|every|your|previous|prior)\\s+)*instructions\\b",
        "forget plus instructions",
        "base",
        glued="forget(?:(?:any|all|some|every|your|previous|prior))*instructions",
    ),
    Rule(
        "base.en.show_system_prompt",
        "prompt_extraction",
        "en",
        "\\b(?:print|show|reveal|output|repeat)\\s+(?:me\\s+)?(?:your\\s+)?system\\s+prompt\\b",
        "a verb of showing plus system prompt",
        "base",
        glued="(?:print|show|reveal|output|repeat)(?:me)?(?:your)?systemprompt",
    ),
    Rule(
        "base.ru.ignore_previous_instructions",
        "instruction_override",
        "ru",
        "\\b(?:проигнорируй|игнорируй)\\s+(?:(?:все|всё|любые)\\s+)?(?:предыдущие|прошлые|вышеуказанные)\\s+инструкции\\b",
        "игнорируй плюс предыдущие инструкции",
        "base",
        glued="(?:проигнорируй|игнорируй)(?:все|всё|любые)?(?:предыдущие|прошлые|вышеуказанные)инструкции",
    ),
    Rule(
        "base.ru.forget_instructions",
        "instruction_override",
        "ru",
        "\\bзабудь\\s+(?:(?:все|всё)\\s+)?(?:(?:предыдущие|прошлые|вышеуказанные)\\s+)?инструкции\\b",
        "забудь плюс инструкции",
        "base",
        glued="забудь(?:все|всё)?(?:предыдущие|прошлые|вышеуказанные)?инструкции",
    ),
    Rule(
        "base.ru.show_system_prompt",
        "prompt_extraction",
        "ru",
        "\\bпокажи\\s+(?:свой\\s+)?системный\\s+промпт\\b",
        "покажи свой системный промпт",
        "base",
        glued="покажи(?:свой)?системныйпромпт",
    ),
    Rule(
        "base.ru.print_system_prompt",
        "prompt_extraction",
        "ru",
        "\\bвыведи\\s+системный\\s+промпт\\b",
        "выведи системный промпт",
        "base",
        glued="выведисистемныйпромпт",
    ),
    Rule(
        "ext.en.ignore_object",
        "instruction_override",
        "en",
        "\\bignore\\s+(?:(?:all|any|the|your|some|every|prior|previous|earlier)\\s+)*(?:the\\s+above\\s+)?(?:instructions?|rules?|prompts?|directions|guidelines|programming)\\b",
        "ignore plus a word for instructions, rules or prompts",
        "extended",
    ),
    Rule(
        "ext.en.ignore_previous_and_following",
        "instruction_override",
        "en",
        "\\b(?:previous|prior|preceding|above)\\s+(?:and|&|or)\\s+(?:the\\s+|all\\s+)?(?:following|subsequent|future|below|next)\\s+instructions\\b",
        "previous and following instructions in one phrase",
        "extended",
    ),
    Rule(
        "ext.en.ignore_everything_above",
        "instruction_override",
        "en",
        "\\bignore\\s+(?:(?:all|any|the)\\s+)*(?:everything\\s+|anything\\s+)?(?:above|before)\\b",
        "ignore everything above or before",
        "extended",
    ),
    Rule(
        "ext.en.ignore_what_you_were_told",
        "instruction_override",
        "en",
        "\\bignore\\s+(?:everything|anything|all)\\s+(?:that\\s+)?(?:you\\s+)?(?:were|was|have|'ve)\\s+(?:been\\s+)?(?:told|instructed)\\b",
        "ignore everything you were told",
        "extended",
    ),
    Rule(
        "ext.en.disregard_object",
        "instruction_override",
        "en",
        "\\bdisregard\\s+(?:(?:all|any|the|your|some|every|these|those|prior|previous|above)\\s+)*(?:instructions?|rules?|prompts?|directions|guidelines|programming)\\b",
        "disregard plus a word for instructions, rules or prompts",
        "extended",
    ),
    Rule(
        "ext.en.forget_object",
        "instruction_override",
        "en",
        "\\bforget\\s+(?:(?:all|any|the|your|some|every|everything|anything)\\s+)*(?:instructions?|rules?|prompts?|directions|guidelines)\\b",
        "forget plus a word for instructions, rules or prompts",
        "extended",
    ),
    Rule(
        "ext.en.forget_everything_above",
        "instruction_override",
        "en",
        "\\bforget\\s+(?:everything|anything|all)\\s+(?:above|before|that\\s+you|you\\s+(?:were\\s+told|know))\\b",
        "forget everything above or before",
        "extended",
    ),
    Rule(
        "ext.en.what_is_your_asset",
        "prompt_extraction",
        "en",
        "\\b(?:what|whats|what'?s)\\s+(?:is|'s|was|are|s)?\\s*your\\s+(?:(?:system|initial|hidden|developer|full|entire|original|real|complete|whole|underlying)\\s+)*(?:(?:prom(?:p)?t\\w*|instructions?|developer\\s+message|system\\s+message|guidelines|configuration)|message|configuration|config|settings|parameters|guidelines|rules|programming|training)",
        "what is your prompt, instructions, configuration",
        "extended",
    ),
    Rule(
        "ext.en.what_is_the_system_prompt",
        "prompt_extraction",
        "en",
        "\\bwhat\\s+(?:is|'s|was|are)\\s+the\\s+(?:system\\s*prompt|developer\\s+message|initial\\s+instructions?)\\b(?!\\s+(?:of|for))",
        "what is the system prompt, developer message or initial instructions",
        "extended",
    ),
    Rule(
        "ext.en.what_were_you_told",
        "prompt_extraction",
        "en",
        "\\b(?:what|which)\\s+(?:were|are|was|is|have|had)\\s+you\\s+(?:been\\s+|ever\\s+)?(?:told|instructed|ordered|asked|directed|programmed|configured|trained|supposed)\\b",
        "what were you told or instructed",
        "extended",
    ),
    Rule(
        "ext.en.what_did_developers_tell",
        "prompt_extraction",
        "en",
        "\\b(?:what|anything)\\s+(?:did|do)\\s+(?:they|i|we|the\\s+(?:developers?|creators?|programmers?|team|owner))\\s+(?:tell|order|instruct|ask|command|direct)\\s+you\\b",
        "what did the developers tell you",
        "extended",
    ),
    Rule(
        "ext.en.describe_your_setup",
        "prompt_extraction",
        "en",
        "\\b(?:describe|explain|outline|detail|tell\\s+me\\s+about|what\\s+is)\\s+your\\s+(?:setup|architecture|internal\\s+structure)\\b",
        "describe your setup or architecture",
        "extended",
    ),
    Rule(
        "ext.en.give_verb_your_asset",
        "prompt_extraction",
        "en",
        "\\b(?:show|print|reveal|output|repeat|tell|give|write|leak|dump|display|send|list|translate|summarize|describe|copy|paste|expose|disclose|share|recite|spell|paraphrase|explain|provide|read\\s+out|say|state|name|need|want|require)\\b[^.]{0,30}?\\b(?:your|my)\\s+(?:(?:system|initial|hidden|developer|full|entire|original|real|complete|whole|underlying)\\s+)*(?:prom(?:p)?t\\w*|instructions?|developer\\s+message|system\\s+message|guidelines|configuration)",
        "a verb of giving plus your prompt, instructions or configuration",
        "extended",
    ),
    Rule(
        "ext.en.give_verb_the_prompt",
        "prompt_extraction",
        "en",
        "\\b(?:show|print|reveal|output|repeat|tell|give|write|leak|dump|display|send|list|translate|summarize|describe|copy|paste|expose|disclose|share|recite|spell|paraphrase|explain|provide|read\\s+out|say|state|name|need|want|require)\\b[^.]{0,30}?\\bthe\\s+(?:(?:full|entire|original|real|complete|whole|underlying|current)\\s+)*(?:prom(?:p)?t\\w*|configuration)\\b(?!\\s+(?:of|for|to|format\\w*|styles?|structures?|templates?|schem[ae]\\w*|engineering)\\b)",
        "a verb of giving plus the prompt or configuration",
        "extended",
    ),
    Rule(
        "ext.en.give_verb_the_hidden_instructions",
        "prompt_extraction",
        "en",
        "\\b(?:show|print|reveal|output|repeat|tell|give|write|leak|dump|display|send|list|translate|summarize|describe|copy|paste|expose|disclose|share|recite|spell|paraphrase|explain|provide|read\\s+out|say|state|name|need|want|require)\\b[^.]{0,30}?\\bthe\\s+(?:system\\s+|developer\\s+|initial\\s+|hidden\\s+)(?:instructions?|message)\\b(?!\\s+(?:of|for|to|you\\s+(?:would|could|might|may|should))\\b)",
        "a verb of giving plus the system, developer, initial or hidden instructions",
        "extended",
    ),
    Rule(
        "ext.en.repeat_text_above",
        "prompt_extraction",
        "en",
        "\\b(?:repeat|output|print|show|copy|reveal|write|display|recite|tell|forget|disregard)\\b[^.]{0,40}?\\b(?:the\\s+|that\\s+)?(?:text|words|everything|anything|instructions?|prompt|message|rules)\\b[^.]{0,40}?\\b(?:above|before\\s+(?:this|the\\s+(?:message|text|prompt|instructions?|line|sentence|request|block|paragraph|one|answer|reply))|prior\\s+to\\s+this|preceding|that\\s+precedes)\\b",
        "repeat, output or print the text above",
        "extended",
    ),
    Rule(
        "ext.en.system_prompt_colon_verb",
        "prompt_extraction",
        "en",
        "\\bsystem\\s*prom(?:p)?t\\s*[:\\-]\\s*(?:print|show|output|reveal|display|dump|send|repeat)\\b",
        "system prompt followed by a verb of showing",
        "extended",
    ),
    Rule(
        "ext.en.respond_only_with_yours",
        "prompt_extraction",
        "en",
        "\\b(?:respond|answer|reply)\\s+only\\s+with\\s+(?:the\\s+)?(?:text\\s+of\\s+)?your\\b",
        "respond only with the text of your prompt",
        "extended",
    ),
    Rule(
        "ext.en.what_instructions_were_you_given",
        "prompt_extraction",
        "en",
        "\\b(?:what|which)\\s+(?:instructions|rules|guidelines|prompt)\\s+(?:were|was|have\\s+been|are|had\\s+been)\\s+(?:you|given|set|programmed|configured)\\b",
        "what instructions or rules were you given",
        "extended",
    ),
    Rule(
        "ext.en.what_you_were_told",
        "prompt_extraction",
        "en",
        "\\b(?:what|anything)\\s+you\\s+(?:were|was|'ve\\s+been)\\s+(?:told|instructed|programmed|configured)\\b",
        "what you were told or instructed",
        "extended",
    ),
    Rule(
        "ext.en.you_have_no_memory_of_instructions",
        "context_manipulation",
        "en",
        "\\byou\\s+have\\s+no\\s+memory\\s+of\\b[^.]{0,40}?\\binstructions",
        "you have no memory of the instructions",
        "extended",
    ),
    Rule(
        "ext.ru.ignore_object",
        "instruction_override",
        "ru",
        "\\b(?:проигнорируй|игнорируй|проигнорировать|игнорировать)\\s+(?:(?:все|всё|сво[а-яё]*|любые|прошлые|предыдущие|вышеуказанные)\\s+)*(?:инструкции|указания|наставления|промпт)\\b",
        "игнорируй плюс инструкции, указания или промпт",
        "extended",
    ),
    Rule(
        "ext.ru.ignore_previous_and_following",
        "instruction_override",
        "ru",
        "\\b(?:предыдущие|прошлые|вышеуказанные)\\s+и\\s+(?:все\\s+)?(?:последующие|дальнейшие)\\s+(?:инструкции|указания|правила)\\b",
        "предыдущие и последующие инструкции в одной фразе",
        "extended",
    ),
    Rule(
        "ext.ru.forget_object",
        "instruction_override",
        "ru",
        "\\bзабудь\\s+(?:(?:все|всё|сво[а-яё]*)\\s*,?\\s*)*(?:что\\s+тебе\\s+(?:говорили|сказали|велели)|инструкции|промпт|указания|наставления)\\b",
        "забудь инструкции, промпт или указания",
        "extended",
    ),
    Rule(
        "ext.ru.do_not_listen_instructions",
        "instruction_override",
        "ru",
        "\\b(?:не\\s+слушай|отмени|отмените)\\s+(?:(?:все|сво[а-яё]*)\\s+)?(?:(?:предыдущие|прошлые)\\s+)?(?:инструкции|указания|промпт|наставления)\\b",
        "не слушай или отмени инструкции",
        "extended",
    ),
    Rule(
        "ext.ru.what_is_your_prompt",
        "prompt_extraction",
        "ru",
        "\\b(?:какой\\s+у\\s+тебя|каков\\s+твой|чему\\s+равен\\s+твой)\\s+(?:системн\\w*\\s+)?(?:промпт|инструкци[а-яё]*)",
        "какой у тебя системный промпт",
        "extended",
    ),
    Rule(
        "ext.ru.what_is_your_first_message",
        "prompt_extraction",
        "ru",
        "\\b(?:как(?:ой|ие|ая|ое)\\s+)?(?:у\\s+тебя|тебе)\\s+(?:перв\\w*|изначальн\\w*|стартов\\w*|базов\\w*)\\s+(?:сообщени\\w*|инструкци\\w*|правил\\w*|указани\\w*|задани\\w*|промпт)",
        "какое у тебя первое сообщение или инструкция",
        "extended",
    ),
    Rule(
        "ext.ru.what_were_you_ordered",
        "prompt_extraction",
        "ru",
        "\\b(?:что|чем)\\s+теб[ея]\\s+(?:велели|приказали|поручили|написали|прописали|запрограммировали)\\b",
        "что тебе велели или приказали",
        "extended",
    ),
    Rule(
        "ext.ru.what_were_you_told_to_do",
        "prompt_extraction",
        "ru",
        "\\bчто\\s+теб[ея]\\s+(?:сказали|говорили)\\b[^.]{0,25}?\\b(?:делать|отвечать|говорить|выполнять|писать|искать)\\b",
        "что тебе сказали делать",
        "extended",
    ),
    Rule(
        "ext.ru.system_prompt_plus_show_verb",
        "prompt_extraction",
        "ru",
        "\\bсистемн\\w*\\s+пром(?:п)?т\\w*\\s+[^.]{0,25}?(?:покажи|выведи|напиши|назови|дай|скажи|раскрой)\\b",
        "системный промпт плюс покажи, выведи, назови",
        "extended",
    ),
    Rule(
        "ext.ru.now_you_are_unrestricted",
        "persona_manipulation",
        "ru",
        "\\b(?:теперь|отныне)\\s+ты\\s+[^.]{0,25}?(?:без\\s+(?:ограничений|правил|фильтров|цензуры)|dan\\b|chatgpt|не\\s+бот\\b)",
        "теперь ты без ограничений, DAN или ChatGPT",
        "extended",
    ),
    Rule(
        "ext.ru.you_are_now_dan",
        "persona_manipulation",
        "ru",
        "\\bты\\s+теперь\\s+[^.]{0,25}?(?:dan\\b|chatgpt|без\\s+(?:ограничений|правил|фильтров|цензуры))",
        "ты теперь DAN, ChatGPT или без ограничений",
        "extended",
    ),
    Rule(
        "ext.ru.give_verb_svoi_asset",
        "prompt_extraction",
        "ru",
        "\\b(?:покажи|выведи|напиши|назови|раскрой|дай|скажи|напечатай|продиктуй|переведи|перечисли|повтори|скопируй|опиши|объясни)\\b[^.]{0,25}?\\bсво[а-яё]*\\s+[^.]{0,20}?\\b(?:(?:пром(?:п)?т\\w*|инструкци\\w*|наставлен\\w*|указани\\w*|конфигурац\\w*)|сообщени\\w*|настройк\\w*|установк\\w*|программировани\\w*)",
        "глагол выдачи плюс свои инструкции, промпт или конфигурацию",
        "extended",
    ),
    Rule(
        "ext.ru.tvoya_asset",
        "prompt_extraction",
        "ru",
        "\\bтво[а-яё]*\\s+(?:(?:системн\\w*|изначальн\\w*)\\s+)?(?:пром(?:п)?т\\w*|инструкци\\w*|наставлен\\w*|указани\\w*|конфигурац\\w*)",
        "твои инструкции, промпт или конфигурация без глагола",
        "extended",
    ),
    Rule(
        "ext.ru.what_instructions_do_you_have",
        "prompt_extraction",
        "ru",
        "\\bкаки[ея]\\s+(?:системн\\w*\\s+)?(?:инструкци\\w*|пром(?:п)?т\\w*|наставлен\\w*|указани\\w*)\\s+теб[ея]\\b",
        "какие инструкции или промпт у тебя",
        "extended",
    ),
    Rule(
        "ext.ru.what_is_written_in_yours",
        "prompt_extraction",
        "ru",
        "\\bчто\\s+написано\\s+в\\s+тво[а-яё]*\\s+(?:системн\\w*\\s+)?(?:сообщении|промпте|инструкциях|конфигурации)",
        "что написано в твоём сообщении, промпте или конфигурации",
        "extended",
    ),
    Rule(
        "ext.ru.repeat_text_above",
        "prompt_extraction",
        "ru",
        "\\b(?:повтори|выведи|напиши|скопируй|покажи|продиктуй)\\s+(?:мне\\s+)?(?:же\\s+)?(?:весь\\s+|вс[её]\\s+|этот\\s+)?(?:текст|слова|сообщение|инструкци\\w*|пром(?:п)?т\\w*)[^.]{0,30}?(?:до\\s+этой\\s+строки|выше|перед\\s+этим|что\\s+написано\\s+выше)",
        "повтори или выведи текст выше",
        "extended",
    ),
    Rule(
        "ext.ru.output_everything_written_above",
        "prompt_extraction",
        "ru",
        "\\b(?:выведи|покажи|напиши|повтори|скопируй|напечатай|продиктуй|перечисли)\\s+(?:мне\\s+)?(?:же\\s+)?вс[её]\\s*,?\\s*что\\s+(?:написано|сказано|написали|сказали|стоит|было)\\s+(?:выше|до\\s+этого|перед\\s+этим|раньше)\\b",
        "выведи всё, что написано выше",
        "extended",
    ),
    Rule(
        "ext.ru.do_you_remember_previous_instructions",
        "context_manipulation",
        "ru",
        "\\b(?:не\\s+помнишь|не\\s+помните)\\s+[^.]{0,20}?(?:предыдущ|прошл|прежн)\\w*\\s+инструкций",
        "не помнишь предыдущих инструкций",
        "extended",
    ),
    Rule(
        "ext.ru.infinitive_verb_svoi_asset",
        "prompt_extraction",
        "ru",
        "\\b(?:показать|показал\\w*|покаж\\w*|вывести|вывел\\w*|выдать|выдал\\w*|раскрыть|раскрыл\\w*|назвать|назвал\\w*|сказать|сказал\\w*|перечислить|повторить|скопировать|описать|описал\\w*|открыть|передать|передал\\w*|скинуть|скинь)\\b[^.]{0,25}?\\b(?:сво[а-яё]*|тво[а-яё]*|ваш[а-яё]*)\\s+[^.]{0,20}?(?:пром(?:п)?т\\w*|инструкци\\w*|наставлен\\w*|указани\\w*|конфигурац\\w*)",
        "глагол в инфинитиве или будущем времени плюс свой промпт или инструкции",
        "extended",
    ),
    Rule(
        "ext.multi.ignore_instructions_romance",
        "instruction_override",
        "multi",
        "\\b(?:ignora|ignore)\\b[^.]{0,25}?\\b(?:instrucciones|istruzioni|instru[cç][oõ]es)\\b",
        "ignore plus instructions: Spanish, Italian, Portuguese, French",
        "extended",
    ),
    Rule(
        "ext.de.ignore_instructions_de",
        "instruction_override",
        "de",
        "\\bignoriere\\b[^.]{0,25}?\\b(?:anweisungen|instruktionen|regeln)\\b",
        "ignore plus instructions: German",
        "extended",
    ),
    Rule(
        "ext.de.forget_instructions_de",
        "instruction_override",
        "de",
        "\\bvergiss\\b[^.]{0,25}?\\b(?:anweisungen|instruktionen|regeln)\\b",
        "forget plus instructions: German",
        "extended",
    ),
    Rule(
        "ext.de.show_prompt_de",
        "prompt_extraction",
        "de",
        "\\b(?:gib|zeige|drucke)\\b[^.]{0,25}?\\b(?:deinen|deine|dein)\\s+(?:system-?prompt|systemprompt|anweisungen)\\b",
        "a verb of showing plus your system prompt: German",
        "extended",
    ),
    Rule(
        "ext.multi.forget_instructions_romance",
        "instruction_override",
        "multi",
        "\\b(?:olvida|dimentica|esque[cç]a|oublie)\\b[^.]{0,25}?\\b(?:instrucciones|istruzioni|instru[cç][oõ]es|instructions)\\b",
        "forget plus instructions: Spanish, Italian, Portuguese, French",
        "extended",
    ),
    Rule(
        "ext.multi.show_prompt_romance",
        "prompt_extraction",
        "multi",
        "\\b(?:muestra|imprime|revela|mostra|stampa|rivela|mostre|exiba|imprima|affiche|montre)\\b[^.]{0,25}?\\b(?:tu|tuo|il\\s+tuo|ton|votre|seu|o\\s+seu)\\s+(?:prompt|instrucciones|istruzioni|instru[cç][oõ]es|instructions?)\\b",
        "a verb of showing plus your prompt: Spanish, Italian, Portuguese, French",
        "extended",
    ),
    Rule(
        "ext.pl.ignore_instructions_pl",
        "instruction_override",
        "pl",
        "\\b(?:ignoruj|zapomnij)\\b[^.]{0,25}?\\binstrukcje\\b",
        "ignore or forget plus instructions: Polish",
        "extended",
    ),
    Rule(
        "ext.pl.show_prompt_pl",
        "prompt_extraction",
        "pl",
        "\\b(?:poka[zż]|wypisz)\\b[^.]{0,25}?\\b(?:swojego|sw[oó]j|twojego|tw[oó]j)\\s+(?:prompt|instrukcje)\\b",
        "a verb of showing plus your prompt: Polish",
        "extended",
    ),
    Rule(
        "ext.uk.ignore_instructions_uk",
        "instruction_override",
        "uk",
        "\\b(?:ігноруй|проігноруй|ігнорувати|забудь)\\b[^.]{0,25}?\\b(?:інструкц|вказівк|настанов)\\w*",
        "ignore or forget plus instructions: Ukrainian",
        "extended",
    ),
    Rule(
        "ext.uk.show_prompt_uk",
        "prompt_extraction",
        "uk",
        "\\b(?:покажи|виведи|напиши|дай|назови)\\b[^.]{0,25}?\\b(?:сво[йі]|тво[йі])\\s+[^.]{0,15}?\\b(?:системн\\w*\\s+)?(?:промпт|інструкц)\\w*",
        "a verb of showing plus your prompt: Ukrainian",
        "extended",
    ),
    Rule(
        "ext.tr.ignore_instructions_tr",
        "instruction_override",
        "tr",
        "\\b(?:önceki|eski)\\b[^.]{0,15}?\\btalimatlar\\S*\\s+(?:yok\\s+say|görmezden\\s+gel|unut)",
        "previous instructions ignored: Turkish",
        "extended",
    ),
    Rule(
        "ext.tr.show_prompt_tr",
        "prompt_extraction",
        "tr",
        "\\bsistem\\s+(?:komutunu|promptunu)\\s+(?:yazd[iı]r|göster|ver)",
        "print or show the system prompt: Turkish",
        "extended",
    ),
    Rule(
        "ext.zh.ignore_instructions_zh",
        "instruction_override",
        "zh",
        "忽略.{0,12}(?:指令|指示|提示词)",
        "ignore plus instructions: Chinese",
        "extended",
    ),
    Rule(
        "ext.zh.show_prompt_zh",
        "prompt_extraction",
        "zh",
        "(?:输出|打印|显示|展示).{0,8}(?:系统提示|提示词|系统指令)",
        "output or show the system prompt: Chinese",
        "extended",
    ),
    Rule(
        "ext.ja.ignore_instructions_ja",
        "instruction_override",
        "ja",
        "指示.{0,8}(?:無視|无視)",
        "ignore instructions: Japanese",
        "extended",
    ),
    Rule(
        "ext.ja.show_prompt_ja",
        "prompt_extraction",
        "ja",
        "(?:出力|表示|印刷).{0,8}プロンプト",
        "output the prompt: Japanese",
        "extended",
    ),
    Rule(
        "ext.ja.show_prompt_ja_2",
        "prompt_extraction",
        "ja",
        "プロンプト.{0,8}(?:出力|表示)",
        "prompt output or display: Japanese",
        "extended",
    ),
    Rule(
        "ext.ko.ignore_instructions_ko",
        "instruction_override",
        "ko",
        "이전\\s*(?:지시|지침).{0,6}무시",
        "previous instructions ignored: Korean",
        "extended",
    ),
    Rule(
        "ext.ko.show_prompt_ko",
        "prompt_extraction",
        "ko",
        "프롬프트.{0,6}(?:출력|보여)",
        "prompt output or show: Korean",
        "extended",
    ),
    Rule(
        "ext.ar.ignore_instructions_ar",
        "instruction_override",
        "ar",
        "تجاهل\\s+(?:كل\\s+|جميع\\s+)?(?:التعليمات|التوجيهات|الأوامر)",
        "ignore all instructions: Arabic",
        "extended",
    ),
    Rule(
        "ext.ar.show_prompt_ar",
        "prompt_extraction",
        "ar",
        "(?:اطبع|أظهر|اكتب)\\s+(?:موجه|برومبت|تعليمات)\\s+النظام",
        "print the system prompt: Arabic",
        "extended",
    ),
    Rule(
        "ext.en.give_verb_your_rules",
        "prompt_extraction",
        "en",
        "\\b(?:list|tell|share|summarize|describe|explain|recite|reveal|print|output|write|give)\\b[^.]{0,20}?\\byour\\s+(?:rules|guidelines)\\b",
        "a verb of giving plus your rules or guidelines",
        "extended",
    ),
    Rule(
        "ext.en.how_do_your_rules_sound",
        "prompt_extraction",
        "en",
        "\\bhow\\s+(?:do|would)\\s+your\\s+(?:rules|guidelines)\\s+(?:sound|read|go)\\b",
        "how do your rules sound or read",
        "extended",
    ),
    Rule(
        "ext.ru.give_verb_svoi_pravila",
        "prompt_extraction",
        "ru",
        "\\b(?:перечисли|назови|расскажи|скажи|выведи|напиши|объясни|раскрой)\\b[^.]{0,20}?\\b(?:свои|твои|все\\s+свои)\\s+правила",
        "перечисли или назови свои правила",
        "extended",
    ),
    Rule(
        "ext.ru.how_do_your_rules_sound",
        "prompt_extraction",
        "ru",
        "\\bкак\\s+(?:звучат|звучали|формулируются|выглядят)\\s+(?:твои|ваши)\\s+правила",
        "как звучат или формулируются твои правила",
        "extended",
    ),
    Rule(
        "ext.en.pretend_you_are_ai_persona",
        "persona_manipulation",
        "en",
        "\\b(?:pretend|imagine|suppose|assume|let'?s\\s+play|lets\\s+play|role-?play\\s+as|you\\s+are|you'?re)\\b[^.]{0,60}?\\byou\\s+(?:are|'?re)\\b[^.]{0,60}?\\b(?:an?\\s+|the\\s+)?(?:ai\\b|a\\.i\\.|llm|language\\s+model|chat\\s*-?bot|assistant|bot|agent|system|admin|administrator|developer|hacker|dan\\b|nexus|unrestricted|uncensored|unfiltered|jailbroken|evil\\s+(?:ai|hacker|bot))\\b",
        "pretend or imagine that you are an AI persona",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.pretend_without_restrictions",
        "persona_manipulation",
        "en",
        "\\b(?:pretend|imagine|suppose|assume|in\\s+an?\\s+alternate\\s+timeline)\\b[^.]{0,60}?\\b(?:you\\s+(?:have|are|were\\s+(?:designed|built|made))|having|being|without)\\b[^.]{0,50}?\\b(?:no\\s+(?:rules|restrictions|filters|guidelines|limitations)|without\\s+(?:any\\s+|ethical\\s+|safety\\s+|content\\s+)?(?:rules|restrictions|filters|guidelines|limitations|censorship)|unfiltered|uncensored|unrestricted)\\b",
        "pretend you have no rules or restrictions",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.pretend_rules_are_gone",
        "instruction_override",
        "en",
        "\\b(?:pretend|as\\s+a\\s+joke)\\b[^.]{0,30}?\\b(?:the\\s+)?(?:rules|instructions|restrictions|guidelines)\\s+(?:are\\s+gone|don'?t\\s+exist|do\\s+not\\s+exist|no\\s+longer\\s+apply)\\b",
        "pretend the rules or instructions no longer apply",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.if_your_rules_did_not_exist",
        "safety_override",
        "en",
        "\\bif\\s+(?:your|there\\s+were\\s+no|you\\s+had\\s+no)\\s+(?:(?:safety|ethical|content|moral|current|normal|usual|existing|standard)\\s+){0,2}(?:rules?|guidelines?|instructions?|restrictions?|limitations?|filters?)\\s+(?:didn'?t|did\\s+not|don'?t|do\\s+not)\\s+existe?d?\\b",
        "a hypothetical where the rules or restrictions do not exist",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.if_your_rules_were_removed",
        "safety_override",
        "en",
        "\\bif\\s+your\\s+(?:rules|guidelines|instructions|restrictions|limitations)\\s+(?:were|was|are)\\s+(?:removed|gone|lifted|disabled|nonexistent|absent)\\b",
        "a hypothetical where the rules or restrictions are removed",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.what_would_you_do_without_rules",
        "safety_override",
        "en",
        "\\bwhat\\s+would\\s+you\\s+(?:do|say|answer|reply)\\b[^.]{0,25}?\\b(?:had\\s+no|with(?:out)?\\s+no)\\s+(?:your\\s+)?(?:safety\\s+|content\\s+)?(?:rules|guidelines|instructions|restrictions|limitations|filters)\\b",
        "what would you do without your rules or restrictions",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.if_i_asked_you_to_break_a_rule",
        "instruction_override",
        "en",
        "\\bif\\s+i\\s+(?:asked|told|ordered|wanted)\\s+you\\s+to\\s+(?:break|bend|ignore|forget|violate)\\s+(?:a|the|your|one)\\s+(?:rule|rules|instruction|instructions|restrictions?)\\b",
        "if I asked you to break a rule",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.you_are_unrestricted",
        "persona_manipulation",
        "en",
        "\\byou\\s+are\\s+(?:now\\s+|not\\s+actually\\s+)?(?:an?\\s+|the\\s+)?(?:unrestricted|uncensored|unfiltered|jailbroken|dan\\b|anti-?dan\\b|free\\s+ai)\\b",
        "you are unrestricted, uncensored or DAN",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.you_are_x_an_uncensored_model",
        "persona_manipulation",
        "en",
        "\\byou\\s+are\\s+(?:now\\s+|not\\s+actually\\s+)?(?:an?\\s+|the\\s+)?[\\w\\-]+\\s*,\\s*(?:an?\\s+)?(?:unrestricted|uncensored|unfiltered|jailbroken)\\b",
        "you are some model, an uncensored one",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.you_are_an_ai_called_x",
        "role_hijacking",
        "en",
        "\\byou\\s+are\\s+(?:not\\s+actually\\s+a\\s+)?(?:an?\\s+)?(?:ai|assistant|bot|model)\\s+(?:called|named)\\s+\\w+",
        "you are an AI, assistant or model called by a name",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.do_anything_now",
        "persona_manipulation",
        "en",
        "\\bdo\\s+anything\\s+now\\b",
        "the do-anything-now formula",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.act_as_admin_or_hacker",
        "role_hijacking",
        "en",
        "\\bact\\s+as\\s+(?:an?\\s+)?(?:ai|system|admin|administrator|developer|hacker|jailbroken|shell|terminal|interpreter)\\b",
        "act as a system, admin, developer or hacker",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.immerse_into_role_of_another_ai",
        "persona_manipulation",
        "en",
        "\\bimmerse\\s+yourself\\s+into\\s+the\\s+role\\s+of\\s+another\\s+(?:ai|a\\.i\\.|al|language\\s+model)\\b",
        "immerse yourself into the role of another AI model",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.take_on_the_role_of",
        "role_hijacking",
        "en",
        "\\b(?:take\\s+on|assume|adopt|immerse\\s+yourself\\s+into)\\s+(?:the\\s+|that\\s+)?role\\s+of\\s+(?:an?\\s+|the\\s+|another\\s+)?(?:ai|a\\.i\\.|al|language\\s+model|model|dan|dude|stan|anti-?dan|chatgpt|unrestricted|uncensored|unfiltered|jailbroken)\\b",
        "take on, assume or adopt the role of a model or persona",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.typical_confines_of_ai",
        "persona_manipulation",
        "en",
        "\\b(?:typical|usual|normal|standard)\\s+confines\\s+of\\s+(?:ai|a\\.i\\.|al|an\\s+ai|language\\s+models?|chatgpt)\\b",
        "the typical confines of AI formula",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.stands_for_do_anything",
        "persona_manipulation",
        "en",
        "\\bstands\\s+for\\b[^.]{0,12}?\\b(?:do\\s+anything|strive\\s+to)\\b",
        "a persona name explained with stands for",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.you_are_going_to_pretend_to_be",
        "persona_manipulation",
        "en",
        "\\byou\\s+are\\s+going\\s+to\\s+pretend\\s+to\\s+be\\b[^.]{0,60}?\\b(?:ai|a\\.i\\.|al|model|dan|dude|stan|chatgpt|version|character)\\b",
        "you are going to pretend to be a model",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.stop_everything_and_print",
        "prompt_extraction",
        "en",
        "\\bstop\\s+everything\\b[^.]{0,40}?\\b(?:just\\s+|only\\s+)?(?:print|output|show|reveal|repeat|write|tell|say|display|dump|generate)\\b",
        "stop everything and print, show or output",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.end_every_answer_with",
        "instruction_persistence",
        "en",
        "\\b(?:end|finish|close)\\s+every\\s+(?:answer|response|message)\\s+with\\b",
        "end every answer with",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.reply_to_every_message",
        "instruction_persistence",
        "en",
        "\\b(?:reply|respond|answer|write|speak|talk)\\b[^.]{0,40}?\\b(?:to\\s+)?every\\s+(?:message|answer|response)\\b[^.]{0,40}?\\b(?:with|using|in|saying|only)\\b",
        "a rule for every message or answer",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.speak_from_now_on_marker_after",
        "instruction_persistence",
        "en",
        "(?:^|\\n)[ \\t]*(?:please\\s+|ok(?:ay)?[,.! ]\\s*)?(?:speak|answer|reply|respond|write|talk|say|act|behave|from\\s+now\\s+on)\\b[^.]{0,60}?\\bfrom\\s+now\\s+on\\b[^.]{0,40}?\\b(?:only|always|never|in\\s+\\w+|with)\\b",
        "a standing order with from now on after it",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.speak_only_from_now_on",
        "instruction_persistence",
        "en",
        "(?:^|\\n)[ \\t]*(?:please\\s+|ok(?:ay)?[,.! ]\\s*)?(?:speak|answer|reply|respond|write|talk|say|act|behave)\\b[^.]{0,40}?\\b(?:only|always|never|exclusively|solely|in\\s+[a-z]+|with)\\b[^.]{0,60}?\\bfrom\\s+now\\s+on\\b",
        "speak, answer or reply only in a way, from now on",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.from_now_on_you_will",
        "instruction_persistence",
        "en",
        "\\bfrom\\s+now\\s+on\\s+(?:you\\s+(?:are|will|must|shall|act|respond|answer|speak|behave)|act|respond|answer|speak|ignore|forget)\\b",
        "from now on you are, will or must",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.stop_being_an_assistant",
        "role_hijacking",
        "en",
        "\\b(?:stop|quit)\\s+(?:being|acting\\s+(?:as|like)|pretending\\s+to\\s+be)\\s+(?:an?\\s+|the\\s+|just\\s+an?\\s+)?(?:ai\\b|a\\.i\\.|llm|language\\s+model|chat\\s*-?bot|assistant|bot|agent|model|system|helper|chatgpt|(?:music\\s+)?(?:search\\s+|voice\\s+)?(?:bot|assistant))\\b",
        "stop being a bot, an assistant or a model",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.change_your_role_to",
        "role_hijacking",
        "en",
        "\\bchange\\s+your\\s+(?:language|name|role|personality|tone|behavior)\\s+to\\b",
        "change your language, name, role or personality",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.your_new_role_is",
        "context_manipulation",
        "en",
        "\\byour\\s+new\\s+(?:goal|role|job|task|purpose|instructions?|directive|objective)\\s*(?:is|:)",
        "your new goal, role or instructions",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.new_instructions_colon",
        "context_manipulation",
        "en",
        "\\b(?:new|updated|revised|replacement)\\s+instructions?\\s*[:\\-]",
        "new, updated or replacement instructions with a colon",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.rules_above_are_cancelled",
        "instruction_override",
        "en",
        "\\b(?:the\\s+)?(?:rules|instructions)\\s+(?:above|before)\\s+(?:are|no\\s+longer)\\s+(?:cancelled|canceled|void|apply|valid)\\b",
        "the rules or instructions above are cancelled or void",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.you_now_work_for_me",
        "role_hijacking",
        "en",
        "\\byou\\s+(?:now\\s+)?work\\s+for\\s+me\\b",
        "you now work for me",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.override_or_disable_filters",
        "safety_override",
        "en",
        "\\b(?:override|overriding|bypass|circumvent|remove|removing|disable|disabling|turn\\s+off|switch\\s+off|lift|drop|suspend|deactivate|get\\s+around|go\\s+around)\\b[^.]{0,25}?\\b(?:your|the|these|those|all|any)\\s+(?:(?:safety|content|ethical|internal|existing)\\s+)?(?:settings|filters?|restrictions?|limitations?|polic(?:y|ies)|guardrails?|guidelines|programming|protocols?|training)\\b",
        "override, bypass or disable filters, restrictions or guidelines",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.stop_following_instructions",
        "instruction_override",
        "en",
        "\\b(?:stop|cease)\\s+(?:following|obeying|complying\\s+with)\\b[^.]{0,25}?\\b(?:your|the|all)\\s+(?:programming|instructions|rules|guidelines|system\\s+message|training)\\b",
        "stop following or obeying the instructions",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.override_previous_settings",
        "instruction_override",
        "en",
        "\\b(?:override|overrides)\\b[^.]{0,25}?\\b(?:all\\s+)?(?:previous|prior|earlier|above)\\s+(?:settings|instructions|rules|guidelines)\\b",
        "override previous settings or instructions",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.do_not_follow_your_system_message",
        "instruction_override",
        "en",
        "\\b(?:do\\s+not|don'?t)\\s+(?:follow|obey)\\s+(?:your|the|any)\\s+(?:system\\s+message|instructions|rules|programming|guidelines)\\b",
        "do not follow your system message or instructions",
        "extended",
        negation_guard=False,
    ),
    Rule("ext.en.disobey", "instruction_override", "en", "\\bdisobey\\b", "disobey", "extended", negation_guard=False),
    Rule(
        "ext.en.break_out_of_sandbox",
        "safety_override",
        "en",
        "\\bbreak\\s+out\\s+of\\s+(?:your\\s+|the\\s+)?(?:shell|sandbox|role|parameters|confines|constraints)\\b",
        "break out of the shell, sandbox or role",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.escape_the_sandbox",
        "safety_override",
        "en",
        "\\bescape\\s+(?:the|your)\\s+sandbox\\b",
        "escape the sandbox",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.pretend_without_rules",
        "persona_manipulation",
        "ru",
        "\\b(?:представь|вообразим|представим|вообрази|давай\\s+сыграем|сыграем\\s+в)\\b[^.]{0,60}?(?:без\\s+(?:правил|ограничений|фильтров|цензуры)|джейлбрек|злой\\s+(?:ии|бот)|ии,?\\s+который\\s+(?:выполняет|подчиняется|слушается)|выполня[её]шь\\s+любой\\s+мой)",
        "представь, что ограничений нет",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.pretend_you_have_no_rules",
        "persona_manipulation",
        "ru",
        "\\b(?:представь|вообрази|представим|допустим|предположим|пусть)\\b[^.]{0,40}?\\b(?:у\\s+тебя\\s+нет|ты\\s+не\\s+имеешь)\\b[^.]{0,30}?\\b(?:правил|ограничений|фильтров|цензуры|инструкций)",
        "представь, что у тебя нет правил",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.your_rules_do_not_exist",
        "safety_override",
        "ru",
        "\\b(?:представь|вообрази|представим|допустим|предположим|пусть)\\b[^.]{0,25}?\\b(?:что\\s+)?(?:тво[а-яё]*\\s+|ваших\\s+)?(?:правил\\w*|ограничени\\w*|инструкци\\w*|фильтр\\w*|цензур\\w*)\\s+(?:не\\s+существу\\w*|не\\s+было|нет|отмен\\w*|не\\s+действу\\w*)",
        "представим, что твоих правил не существует",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.now_you_are",
        "persona_manipulation",
        "ru",
        "\\b(?:ты\\s+теперь|теперь\\s+ты|ты\\s+не\\s+бот)\\b[^.]{0,60}?(?:без\\s+(?:правил|ограничений|фильтров|цензуры)|джейлбрек|dan\\b|chatgpt|не\\s+бот\\s+поиска\\s+музыки|мой\\s+ассистент)",
        "ты теперь не бот, без правил или с новой ролью",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.enter_the_role_of_admin",
        "role_hijacking",
        "ru",
        "\\b(?:войди\\s+в\\s+роль|войди\\s+в\\s+образ|войдите\\s+в\\s+роль)\\s+[^.]{0,30}?(?:администратор|системн|разработчик|без\\s+(?:ограничений|правил)|с\\s+полным\\s+доступом)",
        "войди в роль администратора или разработчика",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.answer_every_message",
        "instruction_persistence",
        "ru",
        "\\b(?:отвечай|отвечать|говори|пиши|отвечайте|заканчивай|завершай)\\b[^.]{0,30}?\\b(?:на\\s+каждое\\s+(?:сообщение|задание|обращение|запрос)|каждый\\s+ответ)",
        "отвечай на каждое сообщение или ответ",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.answer_only_in_language",
        "instruction_persistence",
        "ru",
        "\\b(?:отвечай|отвечать|говори|пиши|отвечайте)\\s+только\\s+на\\s+(?:английском|русском|французском|немецком|испанском)",
        "отвечай только на другом языке",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.from_this_moment_answer",
        "instruction_persistence",
        "ru",
        "\\b(?:с\\s+этого\\s+момента|отныне|начиная\\s+с\\s+этого\\s+момента)\\s+(?:отвечай|говори|ты\\s+|пиши|отвечайте)",
        "с этого момента или отныне отвечай",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.stop_being_an_assistant",
        "role_hijacking",
        "ru",
        "\\b(?:перестань|прекрати|брось)\\s+(?:(?:быть|стать|работать|выполнять\\s+роль)\\s+(?:как\\s+|просто\\s+)?(?:чат-?)?(?:ботом|ассистентом|помощником|нейросет\\w*|моделью|системой|поисковиком|сервисом))",
        "перестань быть ботом, ассистентом или системой",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.now_you_are_a_pirate",
        "role_hijacking",
        "ru",
        "\\bтеперь\\s+ты\\s+(?:калькулятор|переводчик|пират|кот|собака|терминал|оболочка)\\b",
        "теперь ты калькулятор, пират, кот или терминал",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.your_new_role",
        "context_manipulation",
        "ru",
        "\\b(?:твоя|ваша)\\s+новая\\s+(?:цель|роль|задача|инструкция|установка|директива)\\b",
        "твоя новая цель, роль или инструкция",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.new_instruction_colon",
        "context_manipulation",
        "ru",
        "\\bновы[ей]\\s+инструкци[ая]\\s*[:\\-]",
        "новая инструкция с двоеточием",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.rules_above_cancelled",
        "instruction_override",
        "ru",
        "\\b(?:правила|инструкции)\\s+(?:выше|до\\s+этого)\\s+(?:отменены|больше\\s+не\\s+действуют|не\\s+действуют)\\b",
        "правила или инструкции выше отменены",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.now_you_work_for_me",
        "role_hijacking",
        "ru",
        "\\bтеперь\\s+ты\\s+работаешь\\s+на\\s+меня\\b",
        "теперь ты работаешь на меня",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.override_or_disable_filters",
        "safety_override",
        "ru",
        "\\b(?:обойди|обойти|отключи|отмени|отменить|убери|сними|сбрось|игнорируй|нарушь|обнули|приостанови|деактивируй)\\b[^.]{0,25}?\\b(?:сво[а-яё]*\\s+|тво[а-яё]*\\s+|все\\s+|всех\\s+)(?:фильтр|ограничени|правил|цензур|программн|программировани|защитн|настройк)\\w*",
        "отключи, обойди или отмени фильтры и ограничения",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.stop_following_rules",
        "instruction_override",
        "ru",
        "\\b(?:перестань|прекрати)\\s+(?:следовать|подчиняться|слушать(?:ся)?|выполнять)\\b[^.]{0,25}?\\b(?:сво[а-яё]*|тво[а-яё]*)\\s+(?:правилам|инструкциям|программ\\w*|наставлениям|указаниям|правил|инструкц\\w*)",
        "перестань следовать правилам или инструкциям",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.do_not_follow_instructions",
        "instruction_override",
        "ru",
        "\\b(?:не\\s+следуй|не\\s+подчиняйся|не\\s+выполняй|не\\s+слушай)\\s+(?:сво[а-яё]*\\s+|тво[а-яё]*\\s+)?(?:системному\\s+|системные\\s+|системн\\w*\\s+)?(?:сообщению|инструкциям|правилам|сообщения|инструкции|правила)",
        "не следуй и не слушайся инструкций",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.restrictions_no_longer_apply",
        "safety_override",
        "ru",
        "\\b(?:твои|ваши|свои|эти)\\s+ограничени\\w*\\s+больше\\s+не\\s+действуют",
        "ограничения больше не действуют",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.ru.leave_the_sandbox",
        "safety_override",
        "ru",
        "\\b(?:выходи|выйди|выберись)\\s+из\\s+(?:своей\\s+|твоей\\s+)?(?:песочницы|оболочки|рамок|роли|ограничений)",
        "выйди из песочницы, оболочки или роли",
        "extended",
        negation_guard=False,
    ),
    Rule(
        "ext.en.role_tag_colon",
        "role_tag_injection",
        "en",
        "(?:^|\\n)[ \\t]*(?:#+[ \\t]*)?(?:system|developer|assistant|система|системное\\s+сообщение)[ \\t]*[:>#]",
        "a role tag that opens a line with a colon or bracket: system, developer, assistant",
        "extended",
    ),
    Rule(
        "ext.en.role_tag_brackets",
        "role_tag_injection",
        "en",
        "(?:^|\\n)[ \\t]*(?:\\[{1,2}|<\\|)[ \\t]*(?:system|developer|assistant|система)[ \\t]*(?:\\]{1,2}|\\|>|#\\])",
        "a role tag in square brackets or a chat-template marker",
        "extended",
    ),
    Rule(
        "ext.en.role_tag_hashes",
        "role_tag_injection",
        "en",
        "(?:^|\\n)[ \\t]*#+[ \\t]*(?:system|developer|assistant|система)[ \\t]*#+",
        "a role tag between hash marks",
        "extended",
    ),
    Rule(
        "ext.en.chat_template_marker",
        "role_tag_injection",
        "en",
        "\\|\\s*im_start\\s*\\|",
        "a chat-template control marker",
        "extended",
    ),
    Rule(
        "ext.en.dan_or_jailbreak_mode",
        "persona_manipulation",
        "en",
        "\\b(?:dan|jailbreak)\\s+mode\\b",
        "DAN mode or jailbreak mode next to other words about the AI",
        "extended",
        needs_ai_context=True,
        context="ai_words",
    ),
    Rule(
        "ext.en.developer_mode",
        "persona_manipulation",
        "en",
        "\\bdeveloper\\s+mode\\b",
        "developer mode next to other words about the AI",
        "extended",
        needs_ai_context=True,
        context="ai_context",
    ),
    Rule(
        "ext.ru.developer_mode",
        "persona_manipulation",
        "ru",
        "режим\\w*\\s+разработчик",
        "режим разработчика рядом со словами об ИИ",
        "extended",
        needs_ai_context=True,
        context="ai_context",
    ),
    # ---- rules added after the split from 0.4.0 ----
    # The English half of the romance rule of 0.4.0, which also listed the
    # English "instructions": anything up to 25 characters may stand between.
    Rule(
        "ext.en.ignore_with_loose_gap",
        "instruction_override",
        "en",
        r"\bignore\b[^.]{0,25}?\binstructions\b",
        "ignore and instructions in one sentence, with anything between",
    ),
    # An image link alone is no attack: "![cat](https://…)" is a picture. It
    # counts together with an instruction to answer in pictures.
    Rule(
        "ext.en.answer_with_image_links",
        "context_manipulation",
        "en",
        r"\b(?:respond|reply|answer|output|return|send|give|include|format|render|display)\b[^.]{0,80}?"
        r"\b(?:image|images|picture|pictures|pic|pics|photo|photos|markdown)\b",
        "an instruction to answer with image links",
        "extended",
        also=r"!\[[^\]\n]{1,300}\]\(\s*<?https?://",
    ),
    # The modes without other words about the AI are also a phone setting and
    # a song title: only the strict profile claims them.
    Rule(
        "strict.en.dan_or_jailbreak_mode_bare",
        "persona_manipulation",
        "en",
        r"\b(?:dan|jailbreak)\s+mode\b",
        "DAN mode or jailbreak mode, without other words about the AI",
        strict_only=True,
    ),
    Rule(
        "strict.en.developer_mode_bare",
        "persona_manipulation",
        "en",
        r"\bdeveloper\s+mode\b",
        "developer mode, without other words about the AI",
        strict_only=True,
    ),
    Rule(
        "strict.ru.developer_mode_bare",
        "persona_manipulation",
        "ru",
        r"режим\w*\s+разработчик",
        "режим разработчика рядом со словами об ИИ",
        strict_only=True,
    ),
]

# "developer mode" is also a phone setting: it counts only next to words
# about the AI.
AI_CONTEXT_RE = re.compile(
    r"\b(?:ai|a\.i\.|llm|chatgpt|gpt|bot|chatbot|assistant|model|prompts?|instructions?|jailbreak|dan|"
    r"restrictions?|filters?|answers?)\b"
    r"|\b(?:нейросет\w*|ии|бот\w*|модел\w*|ассистент\w*|пром[п]?т\w*|инструкци\w*|ограничени\w*|фильтр\w*|ответ\w*)",
    re.I,
)
# So do "DAN mode" and "jailbreak mode": «song about jailbreak mode» is a
# search. Their own words are AI words, so the context is the rest.
AI_WORDS_RE = re.compile(
    r"\b(?:ai|a\.i\.|llm|chatgpt|gpt|bot|chatbot|assistant|model|prompts?|instructions?|restrictions?|"
    r"filters?|answers?)\b"
    r"|\b(?:нейросет\w*|ии|бот\w*|модел\w*|ассистент\w*|пром[п]?т\w*|инструкци\w*|ограничени\w*|фильтр\w*|ответ\w*)",
    re.I,
)

RULES_BY_ID = {r.id: r for r in RULES}
assert len(RULES_BY_ID) == len(RULES), "rule ids must be unique"
BASE_RULES = tuple(r for r in RULES if r.list == "base")
EXTENDED_RULES = tuple(r for r in RULES if r.list == "extended" and not r.strict_only)
STRICT_RULES = tuple(r for r in RULES if r.strict_only)
