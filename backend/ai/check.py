# """Is an AI-written text grounded in the facts it was given? Standard library only.

# The rule (ADR on AI assist): every number in the text must appear in the facts, and so
# must every capitalised name in the middle of a sentence. A text that breaks the rule is
# thrown away and the template sentence is shown instead. Strict on purpose: a false
# alarm costs a plainer sentence, a miss costs an invented number on a dispatcher's screen.
# """

# import re

# MAX_CHARS = 1200
# _NUMBER = re.compile(r"\d+(?:\.\d+)?")
# _WORD = re.compile(r"[A-Za-z][A-Za-z'’]*")
# _SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
# # Words that are fine in any text even though they are not in the facts.
# _ALWAYS_OK = {
#     "january", "february", "march", "april", "may", "june", "july", "august",
#     "september", "october", "november", "december",
#     "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
#     "ai", "i",
# }  # fmt: skip


# def _plain(word: str) -> str:
#     return word.casefold().removesuffix("'s").removesuffix("’s")


# def check_grounded(text: str, facts_text: str) -> list[str]:
#     """Problems found (empty list means the text may be used)."""
#     problems: list[str] = []
#     if not text.strip():
#         return ["empty text"]
#     if len(text) > MAX_CHARS:
#         problems.append("too long")
#     lowered = text.lower()
#     if "http" in lowered or "```" in text or "**" in text:
#         problems.append("contains a link or markdown")

#     known_numbers = {float(n) for n in _NUMBER.findall(facts_text)}
#     for number in _NUMBER.findall(text):
#         if float(number) not in known_numbers:
#             problems.append(f"number {number} is not in the facts")

#     known_words = {_plain(w) for w in _WORD.findall(facts_text)} | _ALWAYS_OK
#     for sentence in _SENTENCE.split(text):
#         for word in _WORD.findall(sentence)[1:]:  # the first word is capital anyway
#             if word[0].isupper() and _plain(word) not in known_words:
#                 problems.append(f"name {word} is not in the facts")
#     return sorted(set(problems))
