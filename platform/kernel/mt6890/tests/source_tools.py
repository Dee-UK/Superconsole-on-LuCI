"""Small source helpers shared by offline E5 driver proofs."""
import hashlib
import re


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def function(source, name):
    """Return one complete C definition, ignoring braces in comments/literals."""
    pattern = r'(?m)^(?:static\s+)?(?:int32_t|ssize_t|int|void\s*\*?|u32\s*\*?|irqreturn_t)\s*' + re.escape(name) + r'\s*\([^;{}]*\)\s*\{'
    matches = list(re.finditer(pattern, source))
    assert len(matches) == 1, (name, len(matches))
    match = matches[0]
    start, pos, depth = match.start(), match.end(), 1
    while depth:
        assert pos < len(source), name
        if source.startswith('/*', pos):
            pos = source.index('*/', pos + 2) + 2
            continue
        if source.startswith('//', pos):
            pos = source.index('\n', pos + 2) + 1
            continue
        char = source[pos]
        if char in "\"'":
            quote = char
            pos += 1
            while source[pos] != quote:
                pos += 2 if source[pos] == '\\' else 1
        elif char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
        pos += 1
    return source[start:pos]
