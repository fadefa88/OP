#!/usr/bin/env python3
"""Build a CUS source checkout for the independent manga host.

Only the two game deployments are staged; the manga application is untouched.
The source checkout is disposable and is never committed to this repository.
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys

SITE = "https://manga.lucahome.uk"
CUS_SITE = "https://calcioa5.custrento.it"
IMAGE_REF = re.compile(r"/img/[\w./-]+\.(?:webp|png|svg|jpe?g)", re.I)
TEXT_EXTS = {".ts", ".tsx", ".js", ".jsx", ".json", ".css", ".html"}


def run(*args, cwd):
    subprocess.run(args, cwd=cwd, check=True)


def prepare_career(source):
    career = source / "career"
    files = [career / "index.html"]
    files += [
        p for p in (career / "src").rglob("*")
        if p.is_file() and p.suffix.lower() in TEXT_EXTS
    ]
    refs = set()
    for path in files:
        text = path.read_text(encoding="utf-8")
        refs.update(IMAGE_REF.findall(text))
        # The back link still goes to the official CUS website.
        text = text.replace('href="/"', f'href="{CUS_SITE}/"')
        if path.name == "index.html":
            text = text.replace(CUS_SITE + "/career/", SITE + "/career/")
            text = text.replace("</head>", '<meta name="robots" content="noindex,nofollow"/>\n</head>', 1)
            # Vite will prefix the public favicon with its configured base.
        else:
            text = IMAGE_REF.sub(lambda m: "/career" + m.group(0), text)
        path.write_text(text, encoding="utf-8")
    for ref in sorted(refs):
        rel = Path(ref.lstrip("/"))
        if ".." in rel.parts:
            raise ValueError(f"Invalid asset path: {ref}")
        original = source / rel
        if not original.is_file():
            raise FileNotFoundError(f"Missing Career asset: {original}")
        dest = career / "public" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, dest)
    print(f"Copied {len(refs)} referenced CUS pictures into the Career directory.")


def prepare_game(source):
    page = source / "gioco-src" / "index.html"
    text = page.read_text(encoding="utf-8")
    text = text.replace("</head>", '<meta name="robots" content="noindex,nofollow"/>\n</head>', 1)
    page.write_text(text, encoding="utf-8")


def validate(dist, name):
    html = (dist / "index.html").read_text(encoding="utf-8")
    if 'name="robots"' not in html:
        raise RuntimeError(f"No noindex metadata in {name}")
    modules = re.findall(r'<script[^>]+src="([^"]+)"', html)
    if not modules:
        raise RuntimeError(f"No bundled script in {name}")
    for url in modules:
        if url.startswith(f"/{name}/"):
            file = dist / url[len(name) + 2:]
        elif url.startswith("./"):
            file = dist / url[2:]
        else:
            raise RuntimeError(f"Unexpected script URL in {name}: {url}")
        if not file.is_file():
            raise RuntimeError(f"Missing script in {name}: {file}")
    if name == "career" and not (dist / "img" / "logo.webp").is_file():
        raise RuntimeError("Career logo not staged")


def main():
    source = Path(sys.argv[1]).resolve()
    public = Path(__file__).resolve().parents[1] / "public"
    prepare_career(source)
    prepare_game(source)
    run("npm", "ci", "--no-audit", "--no-fund", cwd=source)
    run("npm", "run", "--silent", "career:build", cwd=source)
    run("npm", "ci", "--no-audit", "--no-fund", cwd=source / "gioco-src")
    run("npm", "run", "build", cwd=source / "gioco-src")
    builds = {"career": source / "career" / "dist", "game": source / "gioco-src" / "dist"}
    for name, dist in builds.items():
        validate(dist, name)
    # No modification of the manga site until both builds have passed.
    for name, dist in builds.items():
        dest = public / name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(dist, dest)
        print(f"Ready: {SITE}/{name}/")


if __name__ == "__main__":
    main()
