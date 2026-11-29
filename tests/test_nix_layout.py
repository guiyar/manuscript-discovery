"""nix/module.nix keeps everything the app stores under dataDir, and each systemd unit mounts only the
database directory, never dataDir itself: that is what stops the web unit seeing the ingestion
unit's root (or anything else there). Read from the Nix source, as nix is not run in these tests."""

import re
from pathlib import Path

MODULE = (Path(__file__).parent.parent / "nix" / "module.nix").read_text("utf-8")


def test_the_roots_and_the_database_live_under_dataDir():
    for name in ("webRoot", "ingestRoot", "dbDir"):
        assert re.search(
            rf'^\s*{name} = "\$\{{cfg\.dataDir\}}/[a-z-]+";', MODULE, re.MULTILINE
        ), name


def test_no_unit_mounts_dataDir_itself():
    blocks = re.findall(
        r"(?:BindPaths|BindReadOnlyPaths|ReadWritePaths) = \[(.*?)\];",
        MODULE,
        re.DOTALL,
    )
    assert len(blocks) == 4, (
        "the web unit's mounts, and the ingestion unit's read-only, bind and writable paths"
    )
    for block in blocks:
        assert not re.search(r"(^|\s)cfg\.dataDir(\s|$)", block), (
            f"dataDir is mounted whole: {block.strip()}"
        )


def test_the_chroot_directories_belong_to_root_and_the_database_directory_to_the_app():
    assert '"d ${webRoot} 0755 root root -"' in MODULE
    assert '"d ${ingestRoot} 0755 root root -"' in MODULE
    assert re.search(
        r'"d \$\{dbDir\} 0750 \$\{if hasSources then ingestUser else user\} \$\{dbGroup\} -"',
        MODULE,
    )
