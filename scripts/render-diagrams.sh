#!/usr/bin/env bash
# Render each README diagram with fixed light and dark palettes and an adaptive SVG.
# Modeled on investigation-skills/scripts/render-workflow-diagram.sh, by way of skill-sync.
set -euo pipefail

repository_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
diagrams="$repository_root/diagrams"

command -v dot >/dev/null || { printf 'Graphviz dot is required.\n' >&2; exit 1; }
command -v python3 >/dev/null || { printf 'Python 3.10+ is required.\n' >&2; exit 1; }

refuse_symlink() {
  [[ ! -L "$1" ]] || { printf 'Refusing symlink: %s\n' "${1#"$repository_root/"}" >&2; exit 1; }
}

# Sources are written in the light palette. Each light color maps to one dark color, so the
# dark render substitutes them and the adaptive SVG can swap them with one CSS rule each.
dark_colors='{"#ffffff": "#0f172a", "#0f172a": "#f1f5f9", "#f8fafc": "#1e293b",
  "#94a3b8": "#64748b", "#fffbeb": "#1c1408", "#fef3c7": "#3a2a08", "#fde68a": "#5a3e06",
  "#d97706": "#f59e0b", "#b45309": "#fbbf24", "#92400e": "#fcd34d", "#eff6ff": "#0b1730",
  "#dbeafe": "#132f5c", "#bfdbfe": "#1e3a8a", "#2563eb": "#60a5fa", "#1e40af": "#93c5fd"}'
dark_source="$(mktemp)"
trap 'rm -f "$dark_source"' EXIT

for name in skill-ownership-before-after skill-ownership-life-of-a-fix; do
  source_path="$diagrams/DIAGRAM-$name.dot"
  refuse_symlink "$source_path"
  test -f "$source_path" || { printf 'Missing diagram source: %s\n' "$source_path" >&2; exit 1; }

  for theme in light dark; do
    if [[ "$theme" == light ]]; then
      palette=(-Gbgcolor='#ffffff' -Gfontcolor='#0f172a' -Nfontcolor='#0f172a')
      theme_source="$source_path"
    else
      palette=(-Gbgcolor='#0f172a' -Gfontcolor='#f1f5f9' -Nfontcolor='#f1f5f9')
      python3 - "$source_path" "$dark_source" "$dark_colors" <<'PY'
import json
import re
import sys

colors = json.loads(sys.argv[3])
text = open(sys.argv[1], encoding="utf-8").read()
unmapped = sorted(set(re.findall(r'#[0-9a-fA-F]{6}', text)) - set(colors))
if unmapped:
    raise SystemExit(f"No dark color for {', '.join(unmapped)}")
open(sys.argv[2], "w", encoding="utf-8").write(
    re.sub(r'#[0-9a-fA-F]{6}', lambda match: colors[match.group(0).lower()], text))
PY
      theme_source="$dark_source"
    fi
    for format in svg png; do
      output_path="$diagrams/DIAGRAM-$name-$theme.$format"
      refuse_symlink "$output_path"
      dot -Gdpi=144 "${palette[@]}" -T"$format" -o "$output_path" "$theme_source"
      printf 'Rendered %s\n' "${output_path#"$repository_root/"}"
    done
  done

  adaptive_path="$diagrams/DIAGRAM-$name.svg"
  refuse_symlink "$adaptive_path"
  python3 - "$diagrams/DIAGRAM-$name-light.svg" "$diagrams/DIAGRAM-$name-dark.svg" \
    "$adaptive_path" <<'PY'
import sys
import xml.etree.ElementTree as ET

namespace = "http://www.w3.org/2000/svg"
ET.register_namespace("", namespace)
light = ET.parse(sys.argv[1])
dark = ET.parse(sys.argv[2])
light_elements, dark_elements = list(light.getroot().iter()), list(dark.getroot().iter())
if len(light_elements) != len(dark_elements):
    raise SystemExit("Light and dark SVG structures differ")
colors = {}
for left, right in zip(light_elements, dark_elements):
    if left.tag != right.tag or left.text != right.text or left.attrib.keys() != right.attrib.keys():
        raise SystemExit("Light and dark SVG content differs")
    for attribute, value in left.attrib.items():
        replacement = right.attrib[attribute]
        if value == replacement:
            continue
        if attribute not in ("fill", "stroke") or not value.startswith("#") or not replacement.startswith("#"):
            raise SystemExit("Light and dark SVG geometry differs")
        key = (attribute, value)
        if key in colors and colors[key] != replacement:
            raise SystemExit("Conflicting dark palette mapping")
        colors[key] = replacement

style = ET.Element(f"{{{namespace}}}style")
rules = [f'  [{attribute}="{value}"] {{ {attribute}: {replacement}; }}'
         for (attribute, value), replacement in sorted(colors.items())]
style.text = "\n@media (prefers-color-scheme: dark) {\n" + "\n".join(rules) + "\n}\n"
light.getroot().insert(0, style)
light.write(sys.argv[3], encoding="utf-8", xml_declaration=True)
PY
  printf 'Rendered %s\n' "${adaptive_path#"$repository_root/"}"
done
