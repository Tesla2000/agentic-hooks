from pathlib import Path

from agentic_hooks.hooks.path_rewrite._host_root import HostRoot
from tests.fakes import PathRewriteSetup


class TestHostRoot:
    def test_override_wins(self, tmp_path: Path) -> None:
        override = tmp_path / "host"
        assert HostRoot(override=override).resolve(PathRewriteSetup.container) == (
            override
        )

    def test_mount_point_gives_the_host_root(self, tmp_path: Path) -> None:
        mountinfo = tmp_path / "mountinfo"
        mountinfo.write_text(
            "6329 6319 259:2 /home/me/proj /workspace rw,relatime - ext4 /dev/sda rw\n"
        )
        assert (
            HostRoot(mountinfo=mountinfo).resolve(PathRewriteSetup.container)
            == PathRewriteSetup.host
        )

    def test_octal_escapes_are_decoded(self, tmp_path: Path) -> None:
        mountinfo = tmp_path / "mountinfo"
        mountinfo.write_text(
            "6329 6319 259:2 /home/me/my\\040proj /workspace rw - ext4 /dev/sda rw\n"
        )
        assert HostRoot(mountinfo=mountinfo).resolve(PathRewriteSetup.container) == (
            Path("/home/me/my proj")
        )

    def test_last_matching_mount_wins(self, tmp_path: Path) -> None:
        mountinfo = tmp_path / "mountinfo"
        mountinfo.write_text(
            "1 1 0:1 /old /workspace rw - ext4 /dev/sda rw\n"
            "2 1 0:1 /new /workspace rw - ext4 /dev/sda rw\n"
        )
        assert HostRoot(mountinfo=mountinfo).resolve(PathRewriteSetup.container) == (
            Path("/new")
        )

    def test_other_mounts_are_ignored(self, tmp_path: Path) -> None:
        mountinfo = tmp_path / "mountinfo"
        mountinfo.write_text("1 1 0:1 / /tmp rw - tmpfs tmpfs rw\nshort line\n")
        assert HostRoot(mountinfo=mountinfo).resolve(PathRewriteSetup.container) is None

    def test_missing_mountinfo_gives_none(self, tmp_path: Path) -> None:
        assert (
            HostRoot(mountinfo=tmp_path / "missing").resolve(PathRewriteSetup.container)
            is None
        )

    def test_undecodable_mountinfo_gives_none(self, tmp_path: Path) -> None:
        mountinfo = tmp_path / "mountinfo"
        mountinfo.write_bytes(b"\xff\xfe\n")
        assert HostRoot(mountinfo=mountinfo).resolve(PathRewriteSetup.container) is None
