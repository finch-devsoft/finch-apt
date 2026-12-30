# Finch APT Repository

Debian/Ubuntu APT repository for the Finch IDE family — with real `sudo apt upgrade` support.

## One-line setup

```bash
curl -fsSL https://finch-devsoft.github.io/finch-apt/setup.sh | bash
```

This adds `/etc/apt/sources.list.d/finch-code.list` pointing at this GitHub Pages-hosted repo and runs `apt-get update`.

## Install

```bash
sudo apt install finch-code
```

## Available packages

| Product | APT package | Description |
|---|---|---|
| Finch Code IDE | `finch-code` | Every language. One IDE. Like IntelliJ IDEA, but better. |
| Finch Script | `finch-script` | JavaScript & TypeScript, fast and focused. |
| Finch Pyde | `finch-pyde` | Python, without the bloat. |
| Finch Rustygo | `finch-rustygo` | Systems speed for Rust and Go. |
| Finch CMonster | `finch-cmonster` | Tame C, C++, and C#. |
| Finch Cup of Java | `finch-cup-of-java` | Fresh-brewed Java IDE. |
| Finch Database | `finch-database` | PostgreSQL, SQL, JSON, and data files. |
| Finch Webby | `finch-webby` | Beautiful markup & styles. |
| Finch Shell | `finch-shell` | Scripts that ship. |
| Finch Docker Support IDE | `finch-docker-ide` | Containers, Compose, and remote dev. |
| Finch PHP IDE | `finch-php` | Dynamic web backend powerhouse. |
| Finch Etcetera | `finch-etcetera` | Ruby, Kotlin, Swift, and dozens more. |

## Upgrades

After installation, Finch IDEs update through the normal system package flow:

```bash
sudo apt update && sudo apt upgrade
```

## Supported architectures

- `amd64` (x64)
- `arm64`

## How it works

- `.deb` packages are stored in `pool/main/`.
- `rebuild-apt.py` scans `pool/main/*.deb`, reads metadata via `dpkg-deb -f`, generates `Packages`/`Packages.gz` for each architecture, and regenerates `dists/stable/Release` checksums.
- The repo is published via GitHub Pages from the `main` branch.
- CI/workflows should download release `.deb` assets, place them in `pool/main/`, run `python3 rebuild-apt.py --keep-latest`, then commit and push.

## Manual rebuild

```bash
python3 rebuild-apt.py --repo-root .
```

Options:
- `--keep-latest` (default): keep only the latest `.deb` per `(Package, Architecture)` in `pool/main/`, deleting superseded versions to keep the repo small.
- `--no-keep-latest`: keep all `.deb` files found.

## Repo layout

```
.
├── setup.sh
├── rebuild-apt.py
├── index.html
├── pool/main/*.deb
└── dists/stable/
    ├── Release
    └── main/
        ├── binary-amd64/Packages(.gz)
        └── binary-arm64/Packages(.gz)
```
