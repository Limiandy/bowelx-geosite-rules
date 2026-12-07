#!/usr/bin/env python3
"""Convert a local GeoSite protobuf to Shadowrocket rule sets."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def varint(data, offset):
    value = 0
    for shift in range(0, 70, 7):
        if offset >= len(data):
            raise ValueError("truncated protobuf varint")
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
    raise ValueError("invalid protobuf varint")


def fields(data):
    offset = 0
    while offset < len(data):
        tag, offset = varint(data, offset)
        number, wire = tag >> 3, tag & 7
        if wire == 0:
            value, offset = varint(data, offset)
        elif wire == 2:
            length, offset = varint(data, offset)
            end = offset + length
            if end > len(data):
                raise ValueError("truncated protobuf field")
            value, offset = data[offset:end], end
        else:
            raise ValueError(f"unexpected protobuf wire type {wire}")
        yield number, value


def read_groups(data):
    groups = {}
    for field, entry in fields(data):
        if field != 1:
            continue
        parts = list(fields(entry))
        name = next(value.decode().lower() for number, value in parts if number == 1)
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.!-]*", name) or name in groups:
            raise ValueError(f"invalid or duplicate category {name}")
        domains = []
        for number, value in parts:
            if number != 2:
                continue
            domain = list(fields(value))
            kind = next((v for k, v in domain if k == 1), 0)
            match = next(v.decode() for k, v in domain if k == 2)
            attributes = [v for k, v in domain if k == 3]
            domains.append((kind, match, attributes))
        groups[name] = domains
    return groups


RULE_TYPES = {0: "DOMAIN-KEYWORD", 2: "DOMAIN-SUFFIX", 3: "DOMAIN"}
DEFAULT_BASE = "https://YOUR-RULES-HOST.example/geosite"


def render_group(domains):
    rows = []
    regex_count = 0
    for kind, match, _ in domains:
        if kind == 1:
            rows.append("# DOMAIN-REGEX," + json.dumps(match, ensure_ascii=False))
            regex_count += 1
        else:
            if any(char in match for char in ",\r\n"):
                raise ValueError(f"invalid match value {match!r}")
            rows.append(f"{RULE_TYPES[kind]},{match}")
    return rows, regex_count


def read_routing_rules(path):
    rules = []
    in_rules = False
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not in_rules:
            in_rules = line.strip() == "rules:"
            continue
        rule = line.strip()
        if not rule or rule.startswith("#"):
            continue
        if not rule.startswith("- "):
            break
        rule = rule[2:].strip()
        if rule.startswith(("MATCH,", "FINAL,")):
            rule = "FINAL," + rule.split(",", 1)[1]
        rules.append(rule)
    if not rules or not rules[-1].startswith("FINAL,") or any(
        rule.startswith("FINAL,") for rule in rules[:-1]
    ):
        raise ValueError("expected one final rule at the end of the source")
    return rules


def write_rule_blocks(output, rules, lists, base):
    for inline, filename in (
        (False, "Rule-remote.template.conf"),
        (True, "Rule-inline.conf"),
    ):
        with (output / filename).open("w", encoding="utf-8", newline="\n") as file:
            file.write("[Rule]\n")
            for rule in rules[:-1]:
                file.write(rule + "\n")
            for category in ("private", "cn"):
                if inline:
                    for row in lists[category]:
                        if not row.startswith("#"):
                            file.write(row + ",DIRECT\n")
                else:
                    file.write(f"RULE-SET,{base}/{category}.list,DIRECT\n")
            file.write(rules[-1] + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--routing", type=Path, help="optional Clash YAML for local rule blocks")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--base-url", default=DEFAULT_BASE)
    args = parser.parse_args()
    data = args.source.read_bytes()
    groups = read_groups(data)
    args.output.mkdir(parents=True, exist_ok=True)
    destination = args.output / "geosite"
    destination.mkdir(exist_ok=True)
    lists = {}
    categories = {}
    with (args.output / "attributes.jsonl").open("w", encoding="utf-8") as attributes_file:
        for name, domains in sorted(groups.items()):
            rows, regex_count = render_group(domains)
            lists[name] = rows
            (destination / f"{name}.list").write_text(
                "".join(row + "\n" for row in rows), encoding="utf-8"
            )
            attributes_count = 0
            for kind, match, attributes in domains:
                if attributes:
                    attributes_count += 1
                    attributes_file.write(json.dumps({
                        "category": name, "type": kind, "value": match,
                        "attributes_protobuf_hex": [value.hex() for value in attributes],
                    }, ensure_ascii=False) + "\n")
            categories[name] = {
                "source": len(domains), "active": len(domains) - regex_count,
                "regex_commented": regex_count, "attributed": attributes_count,
            }
    if args.routing:
        write_rule_blocks(args.output, read_routing_rules(args.routing), lists, args.base_url.rstrip("/"))
    manifest = {
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "totals": {key: sum(entry[key] for entry in categories.values())
                   for key in next(iter(categories.values()))},
        "categories": categories,
    }
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(len(categories), manifest["totals"])


if __name__ == "__main__":
    main()
