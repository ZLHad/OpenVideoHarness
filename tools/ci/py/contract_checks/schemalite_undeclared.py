import sys
sys.path.insert(0, "tools")
import schemalite as L
s = {"type": "object", "properties": {"a": {"type": "object", "properties": {"b": {"type": "integer"}}}, "m": {"type": "object"}, "r": {"$ref": "#/$defs/x"}, "l": {"type": "array", "items": {"$ref": "#/$defs/x"}},
                                      "o": {"anyOf": [{"type": "null"}, {"type": "object", "properties": {"y": {}}}]}},
     "$defs": {"x": {"type": "object", "properties": {"z": {}}}}}
v = {"new": 1, "a": {"b": 1, "c": 2}, "m": {"any": 1}, "r": {"z": 1, "w": 2}, "l": [{"z": 1}, {"q": 1}], "o": {"y": 1, "u": 2}}
got, want = sorted(L.undeclared(s, v)), sorted(["$.new", "$.a.c", "$.r.w", "$.l[1].q", "$.o.u"])
print("ok" if got == want and L.undeclared(s, {"a": {"b": 1}, "o": None}) == [] else got)
