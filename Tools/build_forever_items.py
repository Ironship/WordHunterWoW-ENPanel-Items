#!/usr/bin/env python3
"""Build the English item names for World of Warcraft: Forever.

Forever used the Classic set (Data/Classic): the names of Classic Era and Season
of Discovery, from Blizzard's Game Data API. Forever has items of its own, about
two thousand of them with ids from 230000 up, and renames some old ones (Gypsy
Sandals are Nomad Sandals there), and the API knows neither.

Forever ships thousands of items without a name in the client's files and sends the
name when it is ready. Efficient Games' EG Link output (CC BY 4.0, see README) keeps
what the server sent, in item_hotfixes.enUS.json, one file per client build. This
reads them and lays them over the Classic set, newest build last:

  * an item the server sent a name for is named from that;
  * an item it said is removed, or refused to describe yet, is left as it was;
  * a name that says the item is a placeholder (Deprecated ..., OLD ..., a test
    item) is left out.

Descriptions are built the same way: Data/Classic/DescItem_000.lua holds the
Classic effect lines, and tooltip_scan.enUS.json supplies the live Forever
effect lines (Use:, Equip:, Chance on hit:) for new and reworked Forever items,
written to Data/Forever/DescItem_000.lua.

    python Tools/build_forever_items.py --fetch

writes Data/Forever/NamesItem_000.lua and Data/Forever/DescItem_000.lua. Nothing
is fetched twice; the downloads land in Data/cache/, which is not packaged.
"""
import argparse
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = ROOT / "Data" / "cache" / "eg"

# Efficient Games' repository at the revision the names were read from.
EG_REPO = "JIVESCORP/eg-link-output-wowf"
EG_REV = "43c4fad7a951768df74451aa78a1afc411db26d8"
EG_RAW = "https://raw.githubusercontent.com/%s/%s/" % (EG_REPO, EG_REV)
EG_DATASETS = ("item_hotfixes.enUS", "tooltip_scan.enUS")

HEADER = "WordHunterWoW_ENNames_Item = WordHunterWoW_ENNames_Item or {}"
DESC_HEADER = "WordHunterWoW_ENDesc_Item = WordHunterWoW_ENDesc_Item or {}"
ROW = re.compile(r'^WordHunterWoW_ENNames_Item\[(\d+)\] = "((?:\\.|[^"\\])*)"\s*$')
DESC_ROW = re.compile(r'^WordHunterWoW_ENDesc_Item\[(\d+)\] = "((?:\\.|[^"\\])*)"\s*$')
PLACEHOLDER = re.compile(r"^(?:Deprecated|OLD|zz)\b|\bTest\b|\[PH\]|^<UNUSED", re.I)
EFFECT_LINE = re.compile(r"^(?:Use|Equip|Chance on hit):\s*\S")
COLOR_ESCAPE = re.compile(r"\|c[0-9a-fA-F]{8}|\|cn[A-Za-z0-9_]+:|\|r", re.I)
TEXTURE_ESCAPE = re.compile(r"\|T[^|]*\|t", re.I)
PLURAL_ESCAPE = re.compile(r"(\d+(?:\.\d+)?)\s+\|4([^:;]+):([^;]+);")


def quote(text):
    return '"' + (text.replace("\\", "\\\\").replace('"', '\\"')
                  .replace("\r", "").replace("\n", "\\n")) + '"'


def clean_effect(line):
    line = line.replace("\r\n", "\n").replace("\r", "\n").replace("|n", "\n")
    line = TEXTURE_ESCAPE.sub("", line)
    line = COLOR_ESCAPE.sub("", line)
    line = PLURAL_ESCAPE.sub(lambda m: "%s %s" % (m.group(1), m.group(2) if m.group(1) == "1" else m.group(3)), line)
    return line.strip()


def build_number(build):
    return int(str(build).split(".")[-1])


def eg_files(directory, stem="item_hotfixes"):
    """<stem>.enUS.json of every build, oldest first, the live game after the beta."""
    found = []
    for path in pathlib.Path(directory).glob("*/*/%s.enUS.json" % stem):
        found.append((build_number(path.parent.name), path.parent.parent.name == "wowf", path))
    return [path for _, _, path in sorted(found)]


def fetch(directory):
    print("reading", EG_RAW + "data/index.json")
    request = urllib.request.Request(EG_RAW + "data/index.json", headers={"User-Agent": "WordHunterWoW-ENPanel-Items/1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        products = json.load(response)["products"]
    for product in ("wow_classic_beta", "wowf"):
        for build, datasets in products.get(product, {}).items():
            for ds in EG_DATASETS:
                if ds not in datasets:
                    continue
                filename = ds + ".json"
                destination = pathlib.Path(directory) / product / build / filename
                if destination.exists():
                    continue
                url = EG_RAW + "data/%s/%s/%s" % (product, build, filename)
                print("downloading", url)
                destination.parent.mkdir(parents=True, exist_ok=True)
                request = urllib.request.Request(url, headers={"User-Agent": "WordHunterWoW-ENPanel-Items/1"})
                with urllib.request.urlopen(request, timeout=60) as response:
                    destination.write_bytes(response.read())


def read_classic(path, pattern=ROW):
    entries = {}
    for line in pathlib.Path(path).read_bytes().decode("utf-8").splitlines():
        match = pattern.match(line)
        if match:
            entries[int(match.group(1))] = match.group(2)  # kept as written, escapes and all
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--classic", default=str(ROOT / "Data" / "Classic" / "NamesItem_000.lua"))
    parser.add_argument("--classic-desc", default=str(ROOT / "Data" / "Classic" / "DescItem_000.lua"))
    parser.add_argument("--eg", default=str(CACHE), help="folder of Efficient Games' <product>/<build>/*.enUS.json")
    parser.add_argument("--fetch", action="store_true", help="download the files that are not there yet")
    parser.add_argument("--out", default=str(ROOT / "Data" / "Forever" / "NamesItem_000.lua"))
    parser.add_argument("--out-desc", default=str(ROOT / "Data" / "Forever" / "DescItem_000.lua"))
    args = parser.parse_args()

    if args.fetch:
        fetch(args.eg)
    files = eg_files(args.eg, "item_hotfixes")
    if not files:
        sys.exit("%s holds no item_hotfixes.enUS.json; download them with --fetch" % args.eg)

    names = read_classic(args.classic, ROW)
    classic = len(names)
    sent = {}
    for path in files:  # a later build replaces an earlier one
        for key, record in json.loads(path.read_text(encoding="utf-8"))["items"].items():
            name = (record.get("name") or "").strip()
            if record.get("status") == "valid" and name:
                sent[int(key)] = name
    added = changed = skipped = 0
    for item_id, name in sent.items():
        if PLACEHOLDER.search(name):
            skipped += 1
            continue
        written = quote(name)[1:-1]
        if item_id not in names:
            added += 1
        elif names[item_id] != written:
            changed += 1
        names[item_id] = written
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [HEADER] + ['WordHunterWoW_ENNames_Item[%d] = "%s"' % (item_id, names[item_id]) for item_id in sorted(names)]
    # Bytes, not text: a text write on Windows turns every newline into CRLF.
    out.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    print("%d names: the %d of Classic, %d the server sent for items Classic lacks, %d renamed, %d placeholders left out"
          % (len(names), classic, added, changed, skipped))
    print("wrote", out)

    descs = read_classic(args.classic_desc, DESC_ROW)
    classic_descs = len(descs)
    tt_files = eg_files(args.eg, "tooltip_scan")
    scanned = {}
    for path in tt_files:
        for key, record in (json.loads(path.read_text(encoding="utf-8")).get("items") or {}).items():
            if not str(key).isdigit() or not isinstance(record, dict):
                continue
            item_id = int(key)
            if item_id not in names:
                continue
            effects = []
            for raw in record.get("tooltip") or []:
                cleaned = clean_effect(str(raw))
                if EFFECT_LINE.match(cleaned) and cleaned not in effects:
                    effects.append(cleaned)
            if effects:
                scanned[item_id] = "\n".join(effects)
    d_added = d_changed = 0
    for item_id, text in scanned.items():
        written = quote(text)[1:-1]
        if item_id not in descs:
            d_added += 1
        elif descs[item_id] != written:
            d_changed += 1
        descs[item_id] = written
    out_desc = pathlib.Path(args.out_desc)
    out_desc.parent.mkdir(parents=True, exist_ok=True)
    d_lines = [DESC_HEADER] + ['WordHunterWoW_ENDesc_Item[%d] = "%s"' % (item_id, descs[item_id]) for item_id in sorted(descs)]
    out_desc.write_bytes(("\n".join(d_lines) + "\n").encode("utf-8"))
    print("%d descriptions: the %d of Classic, %d added from Forever tooltips, %d updated"
          % (len(descs), classic_descs, d_added, d_changed))
    print("wrote", out_desc)


if __name__ == "__main__":
    main()
