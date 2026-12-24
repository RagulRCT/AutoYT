import json
try: h = json.load(open("history.json"))
except Exception as e: print("history.json unreadable, publishing empty:", e); h = []
for r in h: r.pop("error", None)
json.dump(h[-80:], open("site/history.json", "w"))
