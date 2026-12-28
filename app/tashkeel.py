"""تشكيل النص مع الحفاظ على الترقيم والأرقام والأسطر، وهي أشياء يحذفها نموذج CATT."""
import re

MARKS = "\u064b-\u0652\u0670"
LETTERS = "\u0621-\u063a\u0641-\u064a"
WORD = re.compile(f"[{LETTERS}][{LETTERS}{MARKS}\u0640]*")
LETTER = re.compile(f"([{LETTERS}])([{MARKS}]*)")
MAX_CHARS = 160  # زمن النموذج يزداد مع مربع الطول، وحده الأقصى 1024 حرفًا
COMMA_CHARS = 90  # بعد هذا الطول نكتفي بالفاصلة للتقسيم
KASRA, DAMMA, FATHA, SUKUN = "\u0650", "\u064f", "\u064e", "\u0652"


def split_letters(word):
    return LETTER.findall(word.replace("\u0640", ""))


def bare(word):
    return "".join(letter for letter, _ in split_letters(word))


def merge(original, predicted):
    """حركات المستخدم مقدّمة على حركات النموذج."""
    mine, model = split_letters(original), split_letters(predicted)
    if [m[0] for m in mine] != [m[0] for m in model]:
        return original
    return "".join(letter + (own or guess) for (letter, own), (_, guess) in zip(mine, model))


def fix(word, next_word):
    """خطآن متكرران في النموذج: كسرة الهمزة تحت الألف، والتقاء الساكنين قبل «ال»."""
    word = re.sub(f"إ(?![{MARKS}])", "إ" + KASRA, word)
    if next_word and bare(next_word).startswith("ال") and word.endswith(SUKUN):
        letters = bare(word)
        if letters == "من":
            return word[:-1] + (FATHA if word.startswith("م" + KASRA) else KASRA)
        if re.search(f"(ه[{KASRA}{DAMMA}]|[كت]{DAMMA})م{SUKUN}$", word):
            return word[:-1] + DAMMA
        if letters[-1] not in "وي":
            return word[:-1] + KASRA
    return word


def chunks(text):
    """مجموعات كلمات متتالية، تنتهي عند نهاية الجملة أو السطر أو بلوغ الحد."""
    group, size, end = [], 0, 0
    for match in WORD.finditer(text):
        length = len(bare(match[0])) + 1
        stops = r"[.!?؟؛:،\n]" if size > COMMA_CHARS else r"[.!?؟؛\n]"
        if group and (re.search(stops, text[end:match.start()]) or size + length > MAX_CHARS):
            yield group
            group, size = [], 0
        group.append(match)
        size += length
        end = match.end()
    if group:
        yield group


def add_tashkeel(text, model):
    """يعيد (النص المشكّل، عدد الكلمات التي بقيت دون تشكيل)."""
    groups = list(chunks(text))
    if not groups:
        return text, 0
    results = [model(" ".join(bare(m[0]) for m in group)) for group in groups]
    out, end, skipped = [], 0, 0
    for group, result in zip(groups, results):
        predicted = result.split()
        if [bare(w) for w in predicted] != [bare(m[0]) for m in group]:
            predicted = [m[0] for m in group]
            skipped += len(group)
        for i, match in enumerate(group):
            # لا وصل بين كلمتين تفصلهما علامة ترقيم
            following = group[i + 1] if i + 1 < len(group) else None
            joined = following and not text[match.end():following.start()].strip()
            word = fix(predicted[i], following[0] if joined else None)
            out += [text[end:match.start()], merge(match[0], word)]
            end = match.end()
    out.append(text[end:])
    return "".join(out), skipped
