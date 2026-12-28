from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pip._vendor.packaging.pylock import (
    PackageArchive,
    PackageDirectory,
    PackageSdist,
    PackageVcs,
    PackageWheel,
)

from pip._internal.exceptions import InstallationError
from pip._internal.models.direct_url import ArchiveInfo, DirectUrl, VcsInfo
from pip._internal.utils.pylock import (
    _package_dist_url,
    _pylock_package_from_install_requirement,
    package_archive_requirement_url,
    package_directory_requirement_url,
    package_sdist_requirement_url,
    package_vcs_requirement_url,
    package_wheel_requirement_url,
)
from pip._internal.utils.urls import path_to_url


def _adapt_full_path_url(url: str) -> str:
    """A little hack to adapt absolute file:/// url to windows drive letter."""
    if sys.platform == "win32" and url.startswith("file:///"):
        return url.replace("file:///", path_to_url("/a")[:-1])
    return url


@pytest.mark.parametrize(
    "pylock_filename_or_url,path,url,expected",
    [
        (
            # URL, no path
            "pylock.toml",
            None,
            "https://example.com/foo.tar.gz",
            "https://example.com/foo.tar.gz",
        ),
        (
            # path over URL, joined with pylock.toml dir
            "/base/pylock.toml",
            "foo.tar.gz",
            "https://example.com/foo.tar.gz",
            "file:///base/foo.tar.gz",
        ),
        (
            # absolute path over URL, not joined with pylock.toml dir
            "/base/pylock.toml",
            "/there/foo.tar.gz",
            "https://example.com/foo.tar.gz",
            "file:///there/foo.tar.gz",
        ),
        (
            # relative path joined with pylock.toml http url
            "https://example.com/pylock.toml",
            "./there/foo.tar.gz",
            None,
            "https://example.com/there/foo.tar.gz",
        ),
    ],
)
def test_package_dist_url(
    pylock_filename_or_url: str,
    path: str | None,
    url: str | None,
    expected: str,
) -> None:
    assert _package_dist_url(pylock_filename_or_url, path, url) == _adapt_full_path_url(
        expected
    )


def test_package_dist_url_abs_path_remote_lock_file() -> None:
    """A remote lock file cannot have package with absolute paths."""
    with pytest.raises(InstallationError, match="Absolute paths are not supported"):
        _package_dist_url(
            "https://example.com/pylock.toml",
            path=str(Path("/here/pkg.tgz").absolute()),
            url=None,
        )


@pytest.mark.parametrize(
    "path",
    [
        "file:///etc/passwd",
        "file://attacker/share/pkg.tgz",
        "https://attacker.example/pkg.tgz",
    ],
)
def test_package_dist_url_scheme_path_remote_lock_file(path: str) -> None:
    """A path in a remote lock file cannot escape the lock file's location."""
    with pytest.raises(InstallationError, match="resolves outside its location"):
        _package_dist_url(
            "https://example.com/pylock.toml",
            path=path,
            url=None,
        )


@pytest.mark.parametrize(
    "pylock_path_or_url,package_vcs,expected",
    [
        (
            "pylock.toml",
            PackageVcs(
                type="git",
                url="https://g.c/o/p.git",
                commit_id="ccc",
            ),
            "git+https://g.c/o/p.git@ccc",
        ),
        (
            "pylock.toml",
            PackageVcs(
                type="git",
                url="https://g.c/o/p.git",
                commit_id="ccc",
                subdirectory="setup",
            ),
            "git+https://g.c/o/p.git@ccc#subdirectory=setup",
        ),
    ],
)
def test_package_vcs_requirement_url(
    pylock_path_or_url: str, package_vcs: PackageVcs, expected: str
) -> None:
    assert package_vcs_requirement_url(
        pylock_path_or_url, package_vcs
    ) == _adapt_full_path_url(expected)


@pytest.mark.parametrize(
    "pylock_path_or_url,package_archive,expected",
    [
        (
            "pylock.toml",
            PackageArchive(
                url="https://example.com/archive.tgz",
                hashes={"sha256": "aaa"},
            ),
            "https://example.com/archive.tgz",
        ),
        (
            "pylock.toml",
            PackageArchive(
                url="https://example.com/archive.tgz",
                subdirectory="subdir",
                hashes={"sha256": "aaa"},
            ),
            "https://example.com/archive.tgz#subdirectory=subdir",
        ),
        (
            "https://example.com/pylock.toml",
            PackageArchive(
                path="archive.tgz",
                hashes={"sha256": "aaa"},
            ),
            "https://example.com/archive.tgz",
        ),
        (
            "/path/to/pylock.toml",
            PackageArchive(
                path="archive.tgz",
                hashes={"sha256": "aaa"},
            ),
            "file:///path/to/archive.tgz",
        ),
    ],
)
def test_package_archive_requirement_url(
    pylock_path_or_url: str, package_archive: PackageArchive, expected: str
) -> None:
    assert package_archive_requirement_url(
        pylock_path_or_url, package_archive
    ) == _adapt_full_path_url(expected)


@pytest.mark.parametrize(
    "pylock_path_or_url,package_directory,expected",
    [
        (
            "/path/to/pylock.toml",
            PackageDirectory(path="dir"),
            "file:///path/to/dir/",
        ),
        (
            "/path/to/pylock.toml",
            PackageDirectory(path="dir", subdirectory="subdir"),
            "file:///path/to/dir/subdir/",
        ),
    ],
)
def test_package_directory_requirement_url(
    pylock_path_or_url: str, package_directory: PackageDirectory, expected: str
) -> None:
    assert package_directory_requirement_url(
        pylock_path_or_url, package_directory
    ) == _adapt_full_path_url(expected)


def test_package_directory_requirement_remote_url() -> None:
    with pytest.raises(
        InstallationError,
        match="Directory entries are not supported in remote pylock.toml ",
    ):
        package_directory_requirement_url(
            "https://example.com/pylock.toml", PackageDirectory(path="dir")
        )


@pytest.mark.parametrize(
    "pylock_path_or_url,package_sdist,expected",
    [
        (
            "https://example.com/pylock.toml",
            PackageSdist(
                path="pkga-1.0.tar.gz",
                hashes={"sha256": "aaa"},
            ),
            "https://example.com/pkga-1.0.tar.gz",
        ),
    ],
)
def test_package_sdist_requirement_url(
    pylock_path_or_url: str, package_sdist: PackageSdist, expected: str
) -> None:
    assert package_sdist_requirement_url(
        pylock_path_or_url, package_sdist
    ) == _adapt_full_path_url(expected)


@pytest.mark.parametrize(
    "pylock_path_or_url,package_wheel,expected",
    [
        (
            "pylock.toml",
            PackageWheel(
                url="https://there.org/wheel_1.0_py3-none-any.whl",
                hashes={"sha256": "aaa"},
            ),
            "https://there.org/wheel_1.0_py3-none-any.whl",
        ),
    ],
)
def test_package_wheel_requirement_url(
    pylock_path_or_url: str, package_wheel: PackageWheel, expected: str
) -> None:
    assert package_wheel_requirement_url(
        pylock_path_or_url, package_wheel
    ) == _adapt_full_path_url(expected)


@pytest.mark.parametrize(
    "url,expected",
    [
        (
            "https://user:secret@example.com/demo-1.0.tar.gz",
            "https://example.com/demo-1.0.tar.gz",
        ),
        (
            "https://example.com/demo-1.0.tar.gz",
            "https://example.com/demo-1.0.tar.gz",
        ),
    ],
)
def test_pylock_package_strips_auth_direct_archive(
    tmp_path: Path, url: str, expected: str
) -> None:
    ireq: Any = SimpleNamespace(
        is_direct=True,
        download_info=DirectUrl(
            url=url,
            archive_info=ArchiveInfo(hashes={"sha256": "abc"}),
        ),
        get_dist=lambda: SimpleNamespace(canonical_name="demo", version="1.0"),
    )
    pkg = _pylock_package_from_install_requirement(ireq, tmp_path)
    assert pkg.archive is not None
    assert pkg.archive.url == expected


@pytest.mark.parametrize(
    "url,expected",
    [
        (
            "https://user:secret@example.com/org/demo.git",
            "https://example.com/org/demo.git",
        ),
        (
            "https://example.com/org/demo.git",
            "https://example.com/org/demo.git",
        ),
    ],
)
def test_pylock_package_strips_auth_direct_vcs(
    tmp_path: Path, url: str, expected: str
) -> None:
    ireq: Any = SimpleNamespace(
        is_direct=True,
        download_info=DirectUrl(
            url=url,
            vcs_info=VcsInfo(vcs="git", commit_id="a" * 40),
        ),
        get_dist=lambda: SimpleNamespace(canonical_name="demo", version="1.0"),
    )
    pkg = _pylock_package_from_install_requirement(ireq, tmp_path)
    assert pkg.vcs is not None
    assert pkg.vcs.url == expected


@pytest.mark.parametrize(
    "url,expected,is_wheel",
    [
        (
            "https://user:secret@example.com/demo-1.0-py3-none-any.whl",
            "https://example.com/demo-1.0-py3-none-any.whl",
            True,
        ),
        (
            "https://example.com/demo-1.0-py3-none-any.whl",
            "https://example.com/demo-1.0-py3-none-any.whl",
            True,
        ),
        (
            "https://user:secret@example.com/demo-1.0.tar.gz",
            "https://example.com/demo-1.0.tar.gz",
            False,
        ),
        (
            "https://example.com/demo-1.0.tar.gz",
            "https://example.com/demo-1.0.tar.gz",
            False,
        ),
    ],
)
def test_pylock_package_strips_auth_wheel_and_sdist(
    tmp_path: Path, url: str, expected: str, is_wheel: bool
) -> None:
    ireq: Any = SimpleNamespace(
        is_direct=False,
        download_info=DirectUrl(
            url=url,
            archive_info=ArchiveInfo(hashes={"sha256": "abc"}),
        ),
        get_dist=lambda: SimpleNamespace(canonical_name="demo", version="1.0"),
    )
    pkg = _pylock_package_from_install_requirement(ireq, tmp_path)
    if is_wheel:
        assert pkg.wheels is not None
        assert pkg.wheels[0].url == expected
    else:
        assert pkg.sdist is not None
        assert pkg.sdist.url == expected
