import json, sys
hello = json.loads(sys.stdin.readline())
assert hello["type"] == "hello" and hello["context"]["team_id"] == 2
assert hello["context"]["seat"] in ("red_1", "red_2")
assert "walk" in hello["capabilities"]["skills"] and "raw_joint" not in hello["capabilities"]["skills"]
print(json.dumps({"type": "ready", "protocol": 1}), flush=True)
for line in sys.stdin:
    request = json.loads(line)
    assert request["observation"]["seat"] == hello["context"]["seat"]
    print(json.dumps({"type": "decision", "id": request["id"],
                      "command": {"skill": "walk", "params": {"vx": 0.4}}}), flush=True)
