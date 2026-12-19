import json, sys

d = json.load(open(sys.argv[1]))
used = False
nomatch = False
other = 0
first = None
for m in d["messages"]:
    c = m.get("content")
    if not isinstance(c, list):
        continue
    for b in c:
        t = b.get("type")
        if t == "tool_use":
            if first is None:
                first = b.get("name")
            if b.get("name") == "elefante__elefante-Recall":
                used = True
            elif b.get("name") != "submit_and_exit":
                other += 1
        elif t == "tool_result" and "no_match" in str(b.get("content")):
            nomatch = True
print("used_recall=%s no_match=%s other_tools=%d first_tool=%s" % (used, nomatch, other, first))
