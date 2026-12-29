# rate_limit.py — tiny in-process sliding-window limiter (per key).
# Defense-in-depth in front of the AI export route: caps how fast one
# IP can spend the daily budget and blunts bursty abuse / DoS.
#
# In-process only: with multiple workers the effective limit is
# per-worker. The cross-process spend ceiling is ai_budget; this is a
# UX/DoS smoother, not the balance guarantee.
import ipaddress
import time
from collections import defaultdict, deque

_hits = defaultdict(deque)
_MAX_KEYS = 10000          # bound memory against IP-spraying
IPV6_PREFIX = 64           # the network one subscriber is handed


def client_key(ip: str) -> str:
    # What a visitor's hits are counted under: an IPv4 address, or the
    # /64 network of an IPv6 one, since a single subscriber can pick
    # any address inside it. Anything else is kept as given.
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if address.version == 4:
        return str(address)
    if address.ipv4_mapped is not None:
        return str(address.ipv4_mapped)
    return str(ipaddress.ip_network((address, IPV6_PREFIX), strict=False))


def allow(key: str, limit: int, window_s: float) -> bool:
    # True if `key` has made < limit hits in the last window_s seconds.
    now = time.time()
    dq = _hits[key]
    cutoff = now - window_s
    while dq and dq[0] <= cutoff:
        dq.popleft()
    if not dq and len(_hits) > _MAX_KEYS:
        _hits.pop(key, None)        # drop the just-created empty entry
        _gc(cutoff)
        if len(_hits) >= _MAX_KEYS:
            return False            # no room to count: refuse
        dq = _hits[key]             # stored again, so the hit counts
    if len(dq) >= limit:
        return False
    dq.append(now)
    return True


def _gc(cutoff: float) -> None:
    # Evict keys whose most recent hit is older than the window.
    stale = [k for k, d in _hits.items() if not d or d[-1] <= cutoff]
    for k in stale:
        _hits.pop(k, None)
