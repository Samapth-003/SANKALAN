"""What kind of source a piece of evidence comes from, and whether two sources are independent."""
import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from .duplicates import contained

CONFIG = Path(__file__).resolve().parent.parent / "config" / "sources.json"
_AGENCY = re.compile(r"\b(reuters|press trust of india|pti|associated press|afp|ani|bloomberg|dow jones|ians)\b", re.I)
_SAME_TEXT = 0.6  # share of three-word runs that marks a copied passage


@lru_cache(1)
def _known():
    data = json.loads(CONFIG.read_text("utf-8"))
    return {host: kind for kind, hosts in data["hosts"].items() for host in hosts}, tuple(data["official_endings"])


def host_of(url):
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
    return host.removeprefix("www.")


def site_of(url):
    """The registered part of an address: feeds.bbci.co.uk and www.bbci.co.uk are one site."""
    parts = host_of(url).split(".")
    keep = 3 if len(parts) > 2 and (len(parts[-2]) <= 3 or parts[-2] == "bank") and len(parts[-1]) == 2 else 2
    return ".".join(parts[-keep:])


def source_type(url):
    """official, fact_checker, news, social or unknown. Judged only from the address, over https."""
    host = host_of(url)
    hosts, endings = _known()
    while host:
        if host in hosts:
            return hosts[host]
        if host.endswith(endings) or "." + host in endings:
            return "official"
        host = host.partition(".")[2]
    return "unknown"


def origins(documents):
    """Number the documents so that those sharing an origin share a number.

    Same site, copied text, or the same news agency named as the origin all count as one origin.
    """
    parent = list(range(len(documents)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    agencies = [{a.lower() for a in _AGENCY.findall(d.text)} for d in documents]
    sites = [site_of(d.url) or d.source.lower() for d in documents]
    for i in range(len(documents)):
        for j in range(i):
            if (sites[i] and sites[i] == sites[j]) or agencies[i] & agencies[j] or (
                    min(len(documents[i].text), len(documents[j].text)) > 60
                    and contained(documents[i].text, documents[j].text) >= _SAME_TEXT):
                parent[root(i)] = root(j)
    return [root(i) for i in range(len(documents))]
