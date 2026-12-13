"""Turn script text into words Kokoro can say (years and numbers spelled out, place-name spellings)."""
import re
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
def two(n):
    if n < 20: return ONES[n]
    return TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])
def year(y):
    a, b = divmod(y, 100)
    if b == 0: return two(a) + " hundred"
    if 2000 <= y < 2010: return "two thousand " + ONES[b]
    return two(a) + " " + (two(b) if b >= 10 else "oh " + ONES[b])
SPELL = {"Göschenen": "Goeschenen", "Zürich": "Zurich", "Flüelen": "Flueelen", "St. Moritz": "Saint Moritz",
         "Graubünden": "Graubuenden", "Bergün": "Berguen", "Müller": "Mueller",
         "Grüm": "Gruem", "Palü": "Palue"}
def say(text):
    for a, b in SPELL.items(): text = text.replace(a, b)
    text = re.sub(r"\b(1[6-9]\d\d|20\d\d)\b", lambda m: year(int(m.group(1))), text)
    if re.search(r"\d", text): raise ValueError("digits left in narration: " + text[:80])
    return text
LEX = {"gotthard": "ɡ ˈ ɑ t h ɑ ɹ d", "wassen": "v ˈ ɑ s ə n", "airolo": "I ɹ ˈ O l O",
       "gurtnellen": "ɡ ˈ ʊ ɹ t n ɛ l ə n", "goeschenen": "ɡ ˈ ɜ ʃ ə n ə n", "favre": "f ˈ ɑ v ɹ ə",
       "kilometres": "k ˈ ɪ l ə m ˌ i ɾ ə ɹ z", "kilometre": "k ˈ ɪ l ə m ˌ i ɾ ə ɹ", "favre's": "f ˈ ɑ v ɹ ə z",
       "bellinzona": "b ˌ ɛ l ɪ n t s ˈ O n ə", "sedrun": "s ˈ ɛ d ɹ u n", "faido": "f ˈ I d O", "flueelen": "f l ˈ u ə l ə n"}
LEX.update({"moritz": "m ə ɹ ˈ ɪ t s", "graubuenden": "ɡ ɹ W b ˈ ʊ n d ə n", "berguen": "b ɛ ɹ ɡ ˈ u n",
    "acatos": "ə k ˈ ɑ t O s", "albula": "ˈ ɑ l b u l ə", "bernina": "b ɜ ɹ n ˈ i n ə", "brusio": "b ɹ ˈ u z i O",
    "celerina": "t s ˌ ɛ l ə ɹ ˈ i n ə", "engadine": "ˈ ɛ ŋ ɡ ə d ˌ i n", "filisur": "f ˈ ɪ l ɪ s ˌ u ɹ",
    "friedrich": "f ɹ ˈ i d ɹ ɪ k", "hennings": "h ˈ ɛ n ɪ ŋ z", "landwasser": "l ˈ ɑ n t v ˌ ɑ s ə ɹ",
    "ospizio": "ɑ s p ˈ i t s i O", "preda": "p ɹ ˈ ɛ d ə", "rhaetian": "ɹ ˈ i ʃ ə n", "rugnux": "ɹ ˈ u ɡ n u k s",
    "schmitten": "ʃ m ˈ ɪ t ə n", "thusis": "t ˈ u z ɪ s", "tirano": "t ɪ ɹ ˈ ɑ n O", "tighter": "t ˈ I ɾ ə ɹ",
    "tightest": "t ˈ I ɾ ə s t"})
LEX.update({"mueller": "m ˈ u l ə ɹ", "zeerleder": "t s ˈ A ɹ l A d ə ɹ", "oberalp": "ˈ O b ə ɹ ˌ æ l p"})
LEX.update({"gruem": "ɡ ɹ ˈ u m", "palue": "p ˈ ɑ l u"})
