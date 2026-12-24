#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Write Tally's winget manifests for a release (#33).

winget installs from the per-user NSIS installer, the same one Tally's own
updater uses. The installer's SHA-256 comes from the release's SHA256SUMS,
so nothing large is downloaded. The three files this writes go in a pull
request to microsoft/winget-pkgs, under manifests/t/ThePixelScientists/Tally/
<version>/; packaging/README.md says how, and who sends it.

Usage:
    python3 scripts/winget_manifests.py --tag v1.0.0 [--sums SHA256SUMS] \\
        [--repo The-Pixel-Scientists/Tally] [--out DIR]

Without --sums it fetches SHA256SUMS from the release.
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.request
from pathlib import Path

IDENTIFIER = "ThePixelScientists.Tally"
MANIFEST_VERSION = "1.12.0"
SCHEMA = "https://aka.ms/winget-manifest.{kind}.1.12.0.schema.json"

LOCALE = {
    "Publisher": "The Pixel Scientists",
    "PublisherUrl": "https://github.com/The-Pixel-Scientists",
    "PublisherSupportUrl": "https://github.com/The-Pixel-Scientists/Tally/issues",
    "PackageName": "Fairfold Tally",
    "PackageUrl": "https://github.com/The-Pixel-Scientists/Tally",
    "License": "AGPL-3.0-or-later",
    "LicenseUrl": "https://github.com/The-Pixel-Scientists/Tally/blob/main/LICENSE",
    "ShortDescription": "Open source desktop statistics, with tables, charts and plain words",
    "Description": (
        "Fairfold Tally is open source desktop statistics for people who use SPSS, "
        "jamovi or JASP today. Open a data file, say what you want to find "
        "out, pick the variables, and get tables, charts and a plain sentence. "
        "It works offline and your data never leaves your computer."
    ),
    "Tags": ["statistics", "survey", "data-analysis", "regression", "anova", "spss"],
}


def installer_name(version: str) -> str:
    return f"Fairfold-Tally_{version}_x64-setup.exe"


def sha256_of(sums: str, name: str) -> str:
    """The hash SHA256SUMS gives for `name`, in capitals as winget writes it."""
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            if not re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
                break
            return parts[0].upper()
    raise SystemExit(f"SHA256SUMS has no hash for {name}")


def quote(value: str) -> str:
    """A YAML scalar, quoted only when it has to be."""
    if value == "" or re.search(r"[:#'\"\[\]{},&*!|>%@`]|^\s|\s$|^-", value):
        return "'" + value.replace("'", "''") + "'"
    return value


def yaml(kind: str, fields: dict) -> str:
    lines = [
        f"# yaml-language-server: $schema={SCHEMA.format(kind=kind)}",
        "",
    ]
    for key, value in fields.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            lines.append(f"{key}:")
            for item in value:
                first = True
                for k, v in item.items():
                    lead = "- " if first else "  "
                    if isinstance(v, dict):
                        lines.append(f"{lead}{k}:")
                        lines += [f"    {kk}: {quote(str(vv))}" for kk, vv in v.items()]
                    else:
                        lines.append(f"{lead}{k}: {quote(str(v))}")
                    first = False
        elif isinstance(value, list):
            lines.append(f"{key}:")
            lines += [f"- {quote(str(v))}" for v in value]
        else:
            lines.append(f"{key}: {quote(str(value))}")
    return "\n".join(lines) + "\n"


def manifests(version: str, repo: str, sums: str) -> dict[str, str]:
    name = installer_name(version)
    common = {"PackageIdentifier": IDENTIFIER, "PackageVersion": version}
    tag = f"v{version}"
    return {
        f"{IDENTIFIER}.yaml": yaml("version", {
            **common,
            "DefaultLocale": "en-GB",
            "ManifestType": "version",
            "ManifestVersion": MANIFEST_VERSION,
        }),
        f"{IDENTIFIER}.installer.yaml": yaml("installer", {
            **common,
            "InstallerType": "nullsoft",
            "Scope": "user",
            "UpgradeBehavior": "install",
            "FileExtensions": ["tally", "csv", "tsv", "xlsx", "xls", "ods", "sav", "zsav",
                               "por", "omv", "dta", "sas7bdat", "xpt", "parquet"],
            "Installers": [{
                "Architecture": "x64",
                "InstallerUrl": f"https://github.com/{repo}/releases/download/{tag}/{name}",
                "InstallerSha256": sha256_of(sums, name),
            }],
            "ManifestType": "installer",
            "ManifestVersion": MANIFEST_VERSION,
        }),
        f"{IDENTIFIER}.locale.en-GB.yaml": yaml("defaultLocale", {
            **common,
            "PackageLocale": "en-GB",
            **LOCALE,
            "ReleaseNotesUrl": f"https://github.com/{repo}/releases/tag/{tag}",
            "ManifestType": "defaultLocale",
            "ManifestVersion": MANIFEST_VERSION,
        }),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tag", required=True, help="the release's tag, such as v1.0.0")
    parser.add_argument("--repo", default="The-Pixel-Scientists/Tally")
    parser.add_argument("--sums", type=Path, help="SHA256SUMS; fetched from the release if left out")
    parser.add_argument("--out", type=Path, default=Path("winget"))
    args = parser.parse_args(argv)
    if not re.fullmatch(r"v\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?", args.tag):
        parser.error(f"{args.tag} is not a version tag such as v1.0.0")
    version = args.tag[1:]
    if args.sums:
        sums = args.sums.read_text(encoding="utf-8")
    else:
        url = f"https://github.com/{args.repo}/releases/download/{args.tag}/SHA256SUMS"
        # The address begins with https://github.com, and the tag was checked above.
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(url, timeout=60) as reply:
            sums = reply.read().decode("utf-8")
    folder = args.out / "manifests" / "t" / "ThePixelScientists" / "Tally" / version
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in manifests(version, args.repo, sums).items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
        print(folder / name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
