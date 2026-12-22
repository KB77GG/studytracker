from pathlib import Path
import sys
import json
import http.client

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isolated import candidate  # noqa: E402

mode = sys.argv[1]
report = dict(mode=mode, cleanup={}, serviceLimit=100, outages=[], unlocks=0, trackSeconds=4)
with candidate(report) as (case, server, env):
    assert case.seed_manifest["pwa1"]["tasks"]["b"]["reading"]["id"] > 0
    assert case.seed_manifest["pwa1"]["users"]["b"]["username"].startswith("pwa1_")
    client = http.client.HTTPConnection("127.0.0.1", server.port, timeout=6)
    try:
        client.request(
            "GET", "/practice/desktop/", headers={"X-StudyTracker-Client": "desktop/0.1.0"}
        )
        res = client.getresponse()
        assert res.status == 200, res.status
        print("ENTRY", res.status)
        res.read()
    finally:
        client.close()
print("LAB_OK", json.dumps(report))
