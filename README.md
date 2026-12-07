# BowelX GeoSite for Shadowrocket

A snapshot of all 1,571 categories from the GeoSite database bundled with BowelX. Each category has one `.list` under `geosite/`. See [manifest.json](manifest.json) for the category catalog and source checksum.

## Use in Shadowrocket

Add the rule sets that match your routing policy to the `[Rule]` section of your own configuration. Keep specific policies and exceptions before broader matches and the final fallback after them.

```ini
RULE-SET,https://raw.githubusercontent.com/Limiandy/bowelx-geosite-rules/main/geosite/private.list,DIRECT
RULE-SET,https://raw.githubusercontent.com/Limiandy/bowelx-geosite-rules/main/geosite/cn.list,DIRECT
```

The URL pattern is `https://raw.githubusercontent.com/Limiandy/bowelx-geosite-rules/main/geosite/<category>.list`. Choose a policy for each referenced category. Different categories can overlap.

## Source and conversion

Source data comes from [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat). The exact source snapshot is kept at `source/GeoSite.dat`. The upstream license text is included in [LICENSE](LICENSE). This repository transforms the upstream binary data into Shadowrocket text rule sets and records original match attributes in `attributes.jsonl`.

```sh
python3 convert.py source/GeoSite.dat
```

The 223,461 exact, suffix and keyword rules are emitted as active entries. The 365 source hostname regex rules are preserved in comments because an equivalent Shadowrocket hostname matcher has not been verified. The rule sets represent whole categories. Attribute-filtered variants require selecting the corresponding source entries.
