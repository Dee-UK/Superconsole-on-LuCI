"""Minimal JSON Schema (draft 2020-12 subset) validator, standard library only.

Supports exactly the keywords the v3 schemas use: type, enum, const, required,
properties, additionalProperties, items, propertyNames, $ref (same-file "#/$defs/x" and
sibling-file "name.schema.json[#/...]"), allOf, oneOf, if/then, minimum, maximum,
pattern. An unsupported keyword is an error, so the subset cannot silently drift.
"""
import json
import re
from pathlib import Path

SUPPORTED = {"$schema", "$id", "$defs", "title", "description", "type", "enum", "const",
             "required", "properties", "additionalProperties", "items", "propertyNames",
             "$ref", "allOf", "oneOf", "if", "then", "minimum", "maximum", "pattern"}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


class SchemaError(Exception):
    pass


class Validator:
    def __init__(self, schema_dir):
        self.dir = Path(schema_dir)
        self.cache = {}

    def load(self, name):
        if name not in self.cache:
            self.cache[name] = json.loads((self.dir / name).read_text())
        return self.cache[name]

    def resolve(self, ref, doc):
        file, _, frag = ref.partition("#")
        root = self.load(file) if file else doc
        node = root
        for part in [p for p in frag.split("/") if p]:
            node = node[part]
        return node, root

    def errors(self, inst, schema, doc, path="$"):
        out = []
        for k in schema:
            if k not in SUPPORTED:
                raise SchemaError("unsupported keyword %r at %s" % (k, path))
        if "$ref" in schema:
            target, root = self.resolve(schema["$ref"], doc)
            out += self.errors(inst, target, root, path)
        if "type" in schema:
            ts = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
            ok = False
            for t in ts:
                if t == "integer":
                    ok |= isinstance(inst, int) and not isinstance(inst, bool)
                elif t == "number":
                    ok |= isinstance(inst, (int, float)) and not isinstance(inst, bool)
                else:
                    ok |= isinstance(inst, TYPES[t])
            if not ok:
                return out + ["%s: expected %s" % (path, "/".join(ts))]
        if "enum" in schema and inst not in schema["enum"]:
            out.append("%s: %r not in %s" % (path, inst, schema["enum"]))
        if "const" in schema and inst != schema["const"]:
            out.append("%s: %r != %r" % (path, inst, schema["const"]))
        if isinstance(inst, (int, float)) and not isinstance(inst, bool):
            if "minimum" in schema and inst < schema["minimum"]:
                out.append("%s: %r < %r" % (path, inst, schema["minimum"]))
            if "maximum" in schema and inst > schema["maximum"]:
                out.append("%s: %r > %r" % (path, inst, schema["maximum"]))
        if isinstance(inst, str) and "pattern" in schema and not re.search(schema["pattern"], inst):
            out.append("%s: %r does not match %s" % (path, inst, schema["pattern"]))
        if isinstance(inst, dict):
            for r in schema.get("required", []):
                if r not in inst:
                    out.append("%s: missing %r" % (path, r))
            props = schema.get("properties", {})
            for k, v in inst.items():
                if "propertyNames" in schema:
                    out += self.errors(k, schema["propertyNames"], doc, "%s.<%s>" % (path, k))
                if k in props:
                    out += self.errors(v, props[k], doc, "%s.%s" % (path, k))
                elif "additionalProperties" in schema:
                    ap = schema["additionalProperties"]
                    if ap is False:
                        out.append("%s: unexpected property %r" % (path, k))
                    elif isinstance(ap, dict):
                        out += self.errors(v, ap, doc, "%s.%s" % (path, k))
        if isinstance(inst, list) and "items" in schema:
            for i, v in enumerate(inst):
                out += self.errors(v, schema["items"], doc, "%s[%d]" % (path, i))
        for sub in schema.get("allOf", []):
            out += self.errors(inst, sub, doc, path)
        if "oneOf" in schema:
            n = sum(1 for sub in schema["oneOf"] if not self.errors(inst, sub, doc, path))
            if n != 1:
                out.append("%s: matches %d of oneOf" % (path, n))
        if "if" in schema and not self.errors(inst, schema["if"], doc, path) and "then" in schema:
            out += self.errors(inst, schema["then"], doc, path)
        return out

    def validate(self, inst, schema_name):
        doc = self.load(schema_name)
        return self.errors(inst, doc, doc)
