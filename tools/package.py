"""Build the standalone Claude skill ZIP from tracked files and validate its extracted copy."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/google-search-seo"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def package():
    manifest = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    listing = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    entry = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    version = re.search(r'^  version: "(\d+\.\d+\.\d+)"$', entry, re.M)
    require(version and version[1] == manifest["version"], "Plugin and skill versions must match")
    require(manifest["name"] == SKILL.name == listing["plugins"][0]["name"], "Plugin names disagree")
    require(listing["plugins"][0]["source"] == "./", "Expected a repository-root plugin")
    require((SKILL / "LICENSE.txt").read_bytes() == (ROOT / "LICENSE").read_bytes(), "License copies disagree")
    # The standalone ZIP and the two Claude manifests should credit the same author.
    author = manifest["author"]["name"]
    require(author == listing["owner"]["name"], "Plugin and marketplace credits disagree")
    require(f'  author: "{author}"' in entry.split("---", 2)[1].splitlines(), "Skill author differs from plugin")
    # Recipients must receive this line under the license, so it has to ship in the ZIP.
    notice = (ROOT / "LICENSE").read_text(encoding="utf-8").splitlines()[0]
    require(re.fullmatch(rf"Required Notice: Copyright \d{{4}} {re.escape(author)} \({re.escape(manifest['repository'])}\)", notice),
            "Check the copyright holder before releasing")
    files = subprocess.check_output(["git", "ls-files", "-z", "--", "skills/google-search-seo"], cwd=ROOT)
    paths = sorted(ROOT / name for name in files.decode("utf-8").split("\0") if name)
    require(paths, "Run this command from a Git checkout with the skill tracked")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        artifact = folder / "google-search-seo.zip"
        with zipfile.ZipFile(artifact, "w") as archive:
            for path in paths:
                rel = path.relative_to(SKILL.parent)
                require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(SKILL),
                        f"Unexpected path {rel}")
                require(path.suffix in {".md", ".py", ".cjs", ".xml", ".txt", ".json", ".html"}
                        and all(not part.startswith(".") for part in rel.parts), f"Unexpected file {rel}")
                info = zipfile.ZipInfo(rel.as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        with zipfile.ZipFile(artifact) as archive:
            require(archive.testzip() is None, "Corrupt ZIP member")
            archive.extractall(folder)
        subprocess.run([sys.executable, "scripts/validate_skill.py"], cwd=folder / SKILL.name, check=True)
        data = artifact.read_bytes()
    target = ROOT / "dist" / artifact.name
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    target.with_suffix(".zip.sha256").write_text(f"{digest}  {target.name}\n", encoding="ascii")
    print(f"v{manifest['version']}  {len(paths)} files  {target.name}  SHA256 {digest}")


if __name__ == "__main__":
    package()
