import csv
import re
from functools import cache
from importlib.resources import files
from types import MappingProxyType

WORD_FORM = re.compile(r"[^\W\d_]+(?:[ -][^\W\d_]+)*")


@cache
def standard_words() -> MappingProxyType[str, str]:
    with (
        files("ejaan").joinpath("data", "kata-baku.tsv").open(encoding="utf-8", newline="") as file
    ):
        return MappingProxyType(
            {row["salah"]: row["baku"] for row in csv.DictReader(file, delimiter="\t")}
        )
