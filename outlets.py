"""Source authority: which tier each outlet belongs to (feeds.yaml, outlet_tiers)."""

from __future__ import annotations

from urllib.parse import urlparse


def _clean(name: str) -> str:
    """An outlet's name or address, without its section ("FreightWaves – Intermodal")."""
    return name.split(" – ")[0].strip().lower().removeprefix("www.")


class OutletTiers:
    """Tiers run from most to least authoritative. Each outlet is one line: its
    name, then any other names or web addresses it goes by."""

    def __init__(self, config: dict):
        self.names: list[str] = []
        self.counting: set[str] = set()
        self.outlets: dict[str, tuple[str, str]] = {}  # any name -> (tier, main name)
        for tier in config.get("outlet_tiers") or []:
            self.names.append(tier["name"])
            if tier.get("counts"):
                self.counting.add(tier["name"])
            for line in tier.get("outlets") or []:
                aliases = [_clean(a) for a in str(line).split(",") if a.strip()]
                for alias in aliases:
                    self.outlets[alias] = (tier["name"], aliases[0])

    def _find(self, source: str, link: str) -> tuple[str, str] | None:
        """By the publisher's name first, then by the address of the link, so a
        story that MSN carries for another publisher counts as the publisher's."""
        name = _clean(source)
        if name in self.outlets:
            return self.outlets[name]
        for host in (name, _clean(urlparse(link).netloc)):
            parts = host.split(".")
            for i in range(len(parts) - 1):  # prod.stb.gov, then stb.gov
                if (found := self.outlets.get(".".join(parts[i:]))):
                    return found
        return None

    def tier(self, source: str, link: str) -> str | None:
        found = self._find(source, link)
        return found[0] if found else None

    def key(self, source: str, link: str) -> str:
        """The same for one outlet under any of its names."""
        found = self._find(source, link)
        return found[1] if found else _clean(source)

    def coverage(self, outlets: list[tuple[str, str]]) -> int:
        """How many different outlets in the counting tiers ran a story."""
        return len({self.key(*o) for o in outlets if self.tier(*o) in self.counting})

    def best(self, outlets: list[tuple[str, str]]) -> tuple[str | None, str]:
        """The highest tier among a story's outlets, and the outlet that has it."""
        rank = {name: i for i, name in enumerate(self.names)}
        source, link = min(outlets, key=lambda o: rank.get(self.tier(*o), len(rank)))
        return self.tier(source, link), source
