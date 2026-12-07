from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "VicewireDiscovery/0.1 (research tool; contact via repository)"


def get_json(url: str, params: dict, timeout: int = 20) -> dict:
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))  # polite backoff (shared cloud IPs get rate-limited)
