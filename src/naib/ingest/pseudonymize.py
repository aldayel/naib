"""Pseudonymize party, agent and judge names and strip direct identifiers.

The work is done per judgment, in two passes, with rules only (no model):

1. ``collect``: find names of organisations and persons with four detectors:
   a. organisation keywords (شركة، مؤسسة، مصنع ...) followed by a name;
   b. a role followed by a slash or colon (``وكيل المدعي/ ...``, ``المدعي: ...``);
   c. standalone name lines, which the PDFs print in the party blocks;
   d. a given-name gazetteer: a known first name followed by more name tokens.
2. ``apply``: replace every occurrence of every collected name by a placeholder that is
   stable inside the judgment (``شركة [أ]``, ``شخص [ب]``), then remove direct identifiers
   (national ID / iqama, phone, IBAN, email, commercial-registration number).

Matching is spelling-tolerant (alef, yeh and teh-marbuta variants, optional space after عبد)
because judgments spell the same name in several ways.

Limits, stated honestly: detector (d) depends on a gazetteer, so a rare first name that never
appears in a party block or after a role can survive. ``name_residue`` measures what is left
and the ingestion report publishes the number.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from naib.ingest.sections import heading_key
from naib.text.normalize import normalize

# --- direct identifiers ---------------------------------------------------------------
# The guards also exclude Latin letters, so a digit run inside a hex hash is not an identifier.
_NATIONAL_ID_RE = re.compile(r"(?<![0-9A-Za-z])[12]\d{9}(?![0-9A-Za-z])")
_PHONE_RE = re.compile(r"(?<![0-9A-Za-z])(?:\+?966|00966|0)?5\d{8}(?![0-9A-Za-z])")
_IBAN_RE = re.compile(r"\bSA\s?\d{2}(?:\s?[0-9A-Z]{4}){5}\b", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_CR_RE = re.compile(r"((?:ال)?سجل(?:ها|ه)?\s+(?:ال)?تجاري\s*(?:رقم)?\s*[:(]?\s*)\d{10}")

_IDENTIFIERS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("iban", _IBAN_RE, "[آيبان محذوف]"),
    ("email", _EMAIL_RE, "[بريد محذوف]"),
    ("cr", _CR_RE, r"\1[سجل محذوف]"),
    ("national_id", _NATIONAL_ID_RE, "[هوية محذوفة]"),
    ("phone", _PHONE_RE, "[هاتف محذوف]"),
)

# --- vocabulary (all compared after normalize()) --------------------------------------
_LETTERS = "أبجدهوزحطيكلمنسعفصقرشتثخذضظغ"


def _norm_set(words: str) -> frozenset[str]:
    return frozenset(normalize(word) for word in words.split())


_ORG_KEYWORDS = _norm_set(
    "شركة مؤسسة مصنع مجموعة بنك مصرف مطعم صيدلية مستشفى فندق مدارس مخبز ورشة مغسلة مصانع"
)
# Words that follow an organisation keyword when it is used generically, not as a name.
_ORG_GENERIC = _norm_set(
    "ذات مساهمة تضامن توصية مضاربة محاصة شخص تجارية أخرى التأمين قائمة بين ما من في على أو "
    "المدعى المدعي المدعية المدعين عليها عليه محل الأشخاص الأموال مهنية أجنبية وطنية واحدة "
    "عنان وجوه أعمال ابدان عقد بينهما بينهم فيما لم قد هي هو التي الذي ثم حيث كانت كان أن "
    "مملوكة قابضة تابعة سعودية الطرف الطرفين المذكورة المشار"
)
_ROLES = _norm_set(
    "المدعي المدعية المدعين المدعون عليه عليها عليهم عليهما وكيل وكيلة وكيلها وكيله المحامي "
    "المحامية الشاهد الشاهدة ممثل ممثلة ممثلها مالك مالكة مالكها مدير مديرة مديرها السيد "
    "السيدة الأستاذ الأستاذة المهندس الدكتور المصفي الخبير الأمين لـ ل القاضي الشيخ فضيلة "
    "المدعو المدعوة المواطن المقيم الكفيل الشريك الشريكة الوكيل المستأنف المستأنفة ضده ضدها"
)
# A name stops at any of these words.
_STOP = _norm_set(
    "سجل هوية بموجب سعودي سعودية الجنسية بصفته بصفتها مبلغ مبلغا بأن أن ضد حضر حضرت ولم لم "
    "الحاضر المذكور المذكورة رقم وكالة الوكالة بالوكالة وذلك في على من إلى عن التي الذي حيث "
    "وقد قد ثم أو و هو هي ما لا إن إذا كما بما لما هذا هذه ذلك تلك بين عند لدى مع غير كل "
    "بسجل ذات وهي وهو ويمثلها يمثلها ومالكها لصاحبها صاحبها مدعى مدعي مدعية بدفع دفع يدفع "
    "تدفع بسداد سداد أصالة وكالة بالأصالة جنسية الهوية هوية إقامة الإقامة مدني المدني "
    "والمدعى والمدعي والمدعية المدعى المدعي المدعية عليه عليها الدائرة المحكمة للمدعي "
    "للمدعية بإلزام إلزام وحضر وحضرت فقرر فقررت وقرر وبسؤال وبسؤاله ووكيل وكيل بن "
    "دعواها دعواه دعوى بدعوى لائحة بلائحة مذكرة مذكرتها قدمت قدم تقدمت تقدم طلبت طلب "
    "أقامت أقام ذكرت ذكر قررت قرر أفاد أفادت أجاب أجابت بالعقد العقد عقد عقدا"
) - {normalize("بن")}
_PARTICLES = _norm_set("بن بنت ابن آل أبو ابو أبا ابي أبي ال")
_AL_STOP = _norm_set(
    "المدعي المدعى المدعية المذكور المذكورة المحكمة الدائرة الشركة المؤسسة الحاضر الوكيل "
    "التجارية المحدودة الجنسية الدعوى القضية الحكم الطرف المبلغ العقد الأول الثاني الثالث "
    "المحترم الموقر الموضح المشار المرفق المرفقة المطالبة الشرعي الشرعية النظامي النية "
    "الله الرحمن الرحيم الدين الحق العمل المال الجواب الطلب الحضور الجلسة اليوم المادة "
    "المواد النظام اللائحة الفقرة الشريك الشركاء الخصم الخصوم البينة اليمين الوقائع"
)
_GIVEN = _norm_set(
    "محمد أحمد عبدالله عبدالرحمن عبدالعزيز عبدالمجيد عبدالكريم عبداللطيف عبدالملك عبدالإله "
    "عبدالمحسن عبدالوهاب عبدالرزاق عبدالسلام عبدالهادي عبدالحميد عبدالعظيم عبدالقادر "
    "عبدالرحيم عبدالواحد عبدالغني عبدالحكيم عبدالخالق عبدالباسط عبدالحليم خالد فهد سعود "
    "سلطان تركي بندر نايف نواف مشعل متعب مشاري منصور ناصر فيصل سلمان سليمان إبراهيم إسماعيل "
    "يوسف يعقوب إسحاق موسى عيسى داود هارون يحيى زكريا عمر عثمان علي حسن حسين حمزة طلال "
    "ماجد مازن مهند معاذ أنس أسامة زياد زيد طارق عادل عامر عمار عماد وليد هاني هشام هيثم "
    "وائل ياسر ياسين أيمن باسم بسام ثامر جابر جاسم حاتم حازم حامد حمد حمود حمدان راشد رائد "
    "رامي ريان سامي سامر سعد سعيد سالم سلطان شاكر صالح صلاح ضيف طه ظافر عايض عائض عوض غازي "
    "غانم فارس فواز فراس فؤاد قاسم كمال جمال لؤي مبارك محسن محمود مصطفى مرزوق مساعد مسفر "
    "مطلق معتز مقبل ممدوح منيف مهدي نبيل نادر ناجي هادي يزيد يزن رياض بدر فايز فائز نزار "
    "أمجد أشرف أكرم أمين إياد بلال جميل حسام خليل رشيد شريف صابر عاطف عصام فتحي كريم مجدي "
    "نصر نور وسيم هذال ذعار دخيل عبيد عقيل علوي غرم الله عطية مرعي معيض مفرح مفلح هزاع "
    "فاطمة عائشة خديجة مريم نورة نوره سارة ساره هند ريم منى منيرة أمل هدى وفاء إيمان أسماء "
    "لطيفة حصة جواهر الجوهرة العنود موضي هيا هيفاء دلال رنا رهف شهد غادة لمى لينا مها نجلاء "
    "نوف وعد أثير بشاير تهاني حنان خلود دانة رزان سلمى سمر عبير عهود فوزية مشاعل نادية"
) | {normalize("عبد")}
# First names that are also ordinary words: they need stronger evidence.
_AMBIGUOUS = _norm_set(
    "علي صالح حسن سعيد أمين عادل منصور ناصر سلطان نور أمل هدى وفاء إيمان جميل كريم ماجد "
    "سالم محسن راشد رشيد نبيل حامد محمود مبارك سعد صلاح جمال كمال بدر فايز فائز رياض شريف "
    "نصر هادي مهدي عامر عمار عماد وليد ثامر جابر حازم شاكر صابر عاطف فتحي غانم غازي نادر "
    "ناجي مساعد مطلق مقبل مفلح عبيد عقيل عطية حمد حمود طه عوض ضيف دلال حنان سمر عبير مها "
    "ريم هيا وعد شهد رنا خلود الله زيد يزيد عمر فارس قاسم فهد خليل عبد حصة نوف منى"
)

_ALI = normalize("علي")
_PARTY_LABELS = _norm_set("المدعي المدعية المدعون مدعي مدعية") | {
    normalize(label)
    for label in ("المدعى عليه", "المدعى عليها", "المدعى عليهم", "مدعى عليه", "مدعى عليها")
}
# Words that show the text just before them is a person's name.
_ID_MARKERS = tuple(
    normalize(marker)
    for marker in (
        "هوية وطنية",
        "سجل مدني",
        "هوية رقم",
        "رقم الهوية",
        "إقامة رقم",
        "سعودي الجنسية",
        "سعودية الجنسية",
    )
)
_TOKEN_RE = re.compile(r"[^\s/]+")
_EDGE_PUNCT = "،؛:.()[]«»\"'-ـ*"
_BREAK_PUNCT = "،؛:.()[]«»"
_SURNAME_RE = re.compile(r"^ال\w{2,}$")
_NAME_CHARS_RE = re.compile(r"^[ء-ي]+$")
_NISBA_RE = re.compile(r"^ال\w{2,}ي$")


# Name parts left hanging after a person placeholder: "شخص [أ] بن فلان الفلاني".
_DANGLING_RE = re.compile(
    r"(شخص \[[^\]]+\])"
    r"((?:\s+(?:بن|بنت|ابن|آل|ال)\s+[ء-ي]+|\s+ال[ء-ي]{2,}ي(?![ء-ي]))+)"
)


@dataclass(frozen=True)
class _Token:
    raw: str
    norm: str
    start: int
    end: int
    ends_phrase: bool  # punctuation after the word closes any name


def _tokens(text: str) -> list[_Token]:
    tokens: list[_Token] = []
    for match in _TOKEN_RE.finditer(text):
        raw = match.group(0)
        core = raw.strip(_EDGE_PUNCT)
        if not core:
            continue
        start = match.start() + raw.index(core)
        trailing = raw[raw.index(core) + len(core) :]
        tokens.append(
            _Token(
                core,
                normalize(core),
                start,
                start + len(core),
                any(c in _BREAK_PUNCT for c in trailing),
            )
        )
    return tokens


def _strip_prefix(norm: str) -> str:
    """Drop one attached conjunction or preposition: وشركة / لشركة / بشركة -> شركة."""
    return norm[1:] if len(norm) > 3 and norm[0] in "ولب" else norm


def _is_name_word(token: _Token) -> bool:
    if token.norm == _ALI:
        # Normalization makes the preposition على and the name علي the same word; only
        # the spelling with a final yeh can be the name.
        return token.raw.endswith("ي")
    return bool(_NAME_CHARS_RE.match(token.norm)) and token.norm not in _STOP


def _loose_pattern(name: str) -> re.Pattern[str]:
    """Regex matching ``name`` under alef/yeh/teh-marbuta variation and flexible spacing."""
    parts: list[str] = []
    for char in normalize(name):
        if char == "ا":
            parts.append("[اأإآٱ]")
        elif char == "ه":
            parts.append("[هة]")
        elif char == "ي":
            parts.append("[يى]")
        elif char == " ":
            parts.append(r"\s+")
        else:
            parts.append(re.escape(char))
    pattern = "".join(parts).replace("عبد", r"عبد\s?")
    return re.compile(rf"(?<![ء-ي]){pattern}(?![ء-ي])")


@dataclass
class Pseudonymizer:
    """Collects the names of one judgment, then rewrites its text."""

    orgs: dict[str, str] = field(default_factory=dict)  # normalized name -> placeholder
    persons: dict[str, str] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)

    # -- collection ---------------------------------------------------------------------
    def _add(self, kind: str, words: Sequence[_Token]) -> None:
        """Register a name, merging it with an earlier capture of the same name.

        The detectors do not always stop at the same word ("شركة س المحدودة دعواها" and
        "شركة س المحدودة مذكرة"). Two captures that share a long enough beginning are one
        name: the shared beginning is kept and the placeholder is reused.
        """
        name = " ".join(token.norm for token in words).replace("عبد ال", "عبدال")
        table = self.orgs if kind == "org" else self.persons
        if len(name) < 3 or name in table:
            return
        new_words = name.split()
        enough = 2 if kind == "org" else 3
        for known in list(table):
            known_words = known.split()
            shared = 0
            for left, right in zip(known_words, new_words, strict=False):
                if left != right:
                    break
                shared += 1
            if shared >= min(enough, len(known_words), len(new_words)) and shared > 0:
                prefix = " ".join(known_words[:shared])
                if len(new_words) > 1 and shared == 1 and kind == "person":
                    continue  # two different people who only share a first name
                placeholder = table.pop(known)
                table[prefix] = placeholder
                return
        index = len(table)
        letter = _LETTERS[index] if index < len(_LETTERS) else str(index + 1)
        table[name] = f"شركة [{letter}]" if kind == "org" else f"شخص [{letter}]"

    def _take_name(self, tokens: Sequence[_Token], start: int, limit: int) -> list[_Token]:
        words: list[_Token] = []
        for token in tokens[start : start + limit]:
            if not _is_name_word(token) or (_strip_prefix(token.norm) in _ORG_KEYWORDS and words):
                break
            words.append(token)
            if token.ends_phrase:
                break
        return words

    def _collect_orgs(self, tokens: Sequence[_Token]) -> None:
        for index, token in enumerate(tokens):
            if _strip_prefix(token.norm) not in _ORG_KEYWORDS and token.norm not in _ORG_KEYWORDS:
                continue
            if token.ends_phrase or index + 1 >= len(tokens):
                continue
            if tokens[index + 1].norm in _ORG_GENERIC:
                continue
            words = self._take_name(tokens, index + 1, 8)
            if words:
                self._add("org", words)

    def _collect_after_roles(self, text: str, tokens: Sequence[_Token]) -> None:
        """Names introduced by a slash or colon: ``وكيل المدعي/ ...``, ``المشتري/ ...``.

        After a known role the name is taken as it stands. After any other word followed
        by a slash (judgments write ``البائع/``, ``المشتري/``, ``الشريك/`` and many more)
        the words must also look like a name: a known first name, a name particle, or a
        family name of the form ``ال...ي``.
        """
        for index, token in enumerate(tokens[:-1]):
            between = text[token.end : tokens[index + 1].start]
            known_role = token.norm in _ROLES and ("/" in between or ":" in between)
            if not known_role and "/" not in between:
                continue
            following = tokens[index + 1]
            if _strip_prefix(following.norm) in _ORG_KEYWORDS:
                continue  # handled by the organisation detector
            words = self._take_name(tokens, index + 1, 7)
            # A family name closes the name: "فلان الفلاني وسندات لأمر" stops at الفلاني.
            for position, word in enumerate(words[1:], start=1):
                if (
                    word.raw.endswith("ي")
                    and _NISBA_RE.match(word.norm)
                    and word.norm not in _AL_STOP
                ):
                    words = words[: position + 1]
                    break
            looks_like_name = (
                (words and words[0].norm in _GIVEN)
                or any(word.norm in _PARTICLES for word in words)
                or (words and words[-1].raw.endswith("ي") and bool(_NISBA_RE.match(words[-1].norm)))
            )
            if len(words) >= 2 and (known_role or looks_like_name):
                self._add("person", words[:5] if not known_role else words)

    def _collect_gazetteer(self, tokens: Sequence[_Token]) -> None:
        index = 0
        while index < len(tokens):
            first = tokens[index]
            if first.norm not in _GIVEN:
                index += 1
                continue
            words = [first]
            has_particle = False
            surnames = 0
            while not words[-1].ends_phrase and index + len(words) < len(tokens) and len(words) < 7:
                token = tokens[index + len(words)]
                after_particle = words[-1].norm in _PARTICLES
                plain_middle = _is_name_word(token) and not token.norm.startswith("ال")
                if token.norm in _PARTICLES:
                    has_particle = True
                elif token.norm in _GIVEN or token.norm.startswith("عبد"):
                    pass
                elif _SURNAME_RE.match(token.norm) and token.norm not in _AL_STOP and surnames < 2:
                    surnames += 1
                elif after_particle and _is_name_word(token) and token.norm not in _AL_STOP:
                    pass  # "بن <any name>": the particle vouches for the next word
                elif has_particle and plain_middle and len(words) < 5:
                    pass  # a middle name inside a name that already has a particle
                else:
                    break
                words.append(token)
            while words and words[-1].norm in _PARTICLES:
                words.pop()
            # A first name that is also an ordinary word (علي is a common misspelling of
            # على) counts only with a particle or a second given name right after it.
            second_given = len(words) >= 2 and words[1].norm in _GIVEN | _PARTICLES
            strong = second_given or has_particle if first.norm in _AMBIGUOUS else True
            if len(words) >= 2 and strong:
                self._add("person", words)
            index += max(len(words), 1)

    def _collect_name_line(self, paragraph: str) -> None:
        """A short line made only of name-like words is a party or judge name."""
        tokens = _tokens(paragraph)
        if not 2 <= len(tokens) <= 8 or heading_key(paragraph) is not None:
            return
        if any(not _NAME_CHARS_RE.match(t.norm) or t.ends_phrase for t in tokens[:-1]):
            return
        first = _strip_prefix(tokens[0].norm)
        if tokens[0].norm.removeprefix("ال") in _ORG_KEYWORDS:
            return  # "الشركة محل الدعوى": a definite noun phrase, not a name
        if first in _ORG_KEYWORDS or tokens[0].norm in _ORG_KEYWORDS:
            if tokens[1].norm not in _ORG_GENERIC:
                self._add("org", tokens[1:])
            return
        if any(token.norm in _STOP - _PARTICLES for token in tokens):
            return
        named = tokens[0].norm in _GIVEN or any(t.norm in _PARTICLES for t in tokens)
        # The surname test reads the raw word: normalization turns الدعوى into الدعوي.
        nisba = tokens[-1].raw.endswith("ي") and _NISBA_RE.match(tokens[-1].norm)
        if named or nisba:
            self._add("person", tokens)

    def _collect_before_id(self, text: str, tokens: Sequence[_Token]) -> None:
        """A name written just before an identity marker: ``<name> هوية وطنية رقم``."""
        norm_words = [token.norm for token in tokens]
        for index in range(len(tokens) - 1):
            pair = f"{norm_words[index]} {norm_words[index + 1]}"
            if pair not in _ID_MARKERS:
                continue
            words: list[_Token] = []
            for token in reversed(tokens[max(0, index - 6) : index]):
                if not _is_name_word(token) or (token.ends_phrase and words):
                    break
                words.insert(0, token)
            while words and (len(words[0].norm) < 3 or words[0].norm in _ROLES):
                words.pop(0)
            if len(words) >= 2:
                self._add("person", words)

    def _collect_beside_labels(self, paragraphs: Sequence[str]) -> None:
        """A short line right before or after a party label line is that party's name."""
        for index, paragraph in enumerate(paragraphs):
            if normalize(paragraph.strip(" :")) not in _PARTY_LABELS:
                continue
            for neighbour in (index - 1, index + 1):
                if not 0 <= neighbour < len(paragraphs):
                    continue
                tokens = _tokens(paragraphs[neighbour])
                plain = all(_NAME_CHARS_RE.match(token.norm) for token in tokens)
                if not 2 <= len(tokens) <= 8 or not plain or heading_key(paragraphs[neighbour]):
                    continue
                if normalize(paragraphs[neighbour].strip(" :")) in _PARTY_LABELS:
                    continue
                if _strip_prefix(tokens[0].norm) in _ORG_KEYWORDS:
                    self._add("org", tokens[1:])
                else:
                    self._add("person", tokens)

    def collect(self, paragraphs: Iterable[str]) -> None:
        paragraphs = list(paragraphs)
        self._collect_beside_labels(paragraphs)
        for paragraph in paragraphs:
            tokens = _tokens(paragraph)
            self._collect_before_id(paragraph, tokens)
            self._collect_name_line(paragraph)
            self._collect_orgs(tokens)
            self._collect_after_roles(paragraph, tokens)
            self._collect_gazetteer(tokens)

    # -- rewriting ----------------------------------------------------------------------
    def _replacements(self) -> list[tuple[re.Pattern[str], str]]:
        pairs: list[tuple[str, str]] = []
        for name, placeholder in self.orgs.items():
            pairs.append((name, placeholder.replace("شركة ", "")))
        for name, placeholder in self.persons.items():
            pairs.append((name, placeholder))
            words = name.split()
            for size in range(len(words) - 1, 2, -1):  # shorter forms of the same name
                pairs.append((" ".join(words[:size]), placeholder))
            if len(words) >= 3:
                pairs.append((f"{words[0]} {words[-1]}", placeholder))
        pairs.sort(key=lambda pair: -len(pair[0]))
        return [(_loose_pattern(name), placeholder) for name, placeholder in pairs]

    def _apply_names(self, text: str) -> str:
        for pattern, placeholder in self._replacements():
            text, count = pattern.subn(placeholder, text)
            if count:
                kind = "person" if placeholder.startswith("شخص") else "org"
                self.counts[kind] = self.counts.get(kind, 0) + count
        return text

    def apply(self, text: str) -> str:
        text = self._apply_names(text)
        # Second look: a name that only became visible next to a placeholder.
        before = len(self.persons)
        self._collect_gazetteer(_tokens(text))
        if len(self.persons) > before:
            text = self._apply_names(text)
        text = _DANGLING_RE.sub(r"\1", text)
        for label, pattern, replacement in _IDENTIFIERS:
            text, count = pattern.subn(replacement, text)
            if count:
                self.counts[label] = self.counts.get(label, 0) + count
        return text


@dataclass
class PseudonymizeResult:
    text: str
    replacements: dict[str, int] = field(default_factory=dict)


def pseudonymize_paragraphs(paragraphs: Sequence[str]) -> tuple[list[str], dict[str, int]]:
    """Pseudonymize one judgment given as paragraphs; returns the new paragraphs and counts."""
    worker = Pseudonymizer()
    worker.collect(paragraphs)
    return [worker.apply(paragraph) for paragraph in paragraphs], worker.counts


def pseudonymize(text: str) -> PseudonymizeResult:
    """Pseudonymize one text whose paragraphs are separated by newlines."""
    paragraphs, counts = pseudonymize_paragraphs(text.split("\n"))
    return PseudonymizeResult("\n".join(paragraphs), counts)


def strip_identifiers(text: str) -> str:
    """Remove direct identifiers only (IDs, phones, IBANs, emails); names are untouched."""
    for _label, pattern, replacement in _IDENTIFIERS:
        text = pattern.sub(replacement, text)
    return text


def leak_scan(text: str) -> list[str]:
    """Return the direct identifiers still present in ``text`` (must be empty after ingest)."""
    hits: list[str] = []
    for name, pattern in (
        ("national_id", _NATIONAL_ID_RE),
        ("phone", _PHONE_RE),
        ("iban", _IBAN_RE),
        ("email", _EMAIL_RE),
    ):
        hits.extend(f"{name}:{match.group(0)}" for match in pattern.finditer(text))
    return hits


def name_residue(text: str) -> list[str]:
    """Return person-name candidates the gazetteer detector still finds in ``text``."""
    worker = Pseudonymizer()
    worker._collect_gazetteer(_tokens(text))
    return list(worker.persons)
