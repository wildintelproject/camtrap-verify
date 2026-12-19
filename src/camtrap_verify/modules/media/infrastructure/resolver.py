"""Finding the photos of a session on this computer."""
import logging
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd

from camtrap_verify.modules.media.domain.paths import (
    DEPLOYMENT_DIR_DEPTH,
    MAX_SUFFIX_PARTS,
    norm_name,
    path_parts,
    is_remote_path,
)

logger = logging.getLogger(__name__)


def _exists_or_denied(path: Path) -> bool:
    """Like ``Path.exists()`` but treats a permission error as "exists".

    ``Path.exists()`` re-raises ``PermissionError`` instead of returning
    ``False`` (unlike a missing file, which it swallows). When the OS denies
    access to a candidate path, we still want callers to pick it: the real
    error should surface later, when the file is actually opened for reading.
    """
    try:
        return path.exists()
    except PermissionError:
        logger.warning("Permission denied checking %s", path)
        return True


@lru_cache(maxsize=8)
def _flat_image_index(image_base_dir: str) -> dict[str, tuple[str, ...]]:
    """Recursively index every file under ``image_base_dir`` by lowercase basename.

    Mirrors the "flat" search in R's ``resolve_media_files()``: when the
    structured ``deploymentID/fileName`` layout doesn't hold, images may sit
    loose in a single folder (a common TRAPPER download), so we fall back to
    a name-only lookup across the whole tree. Cached per ``image_base_dir``
    for the lifetime of the process so it is scanned once, not per image.
    """
    index: dict[str, list[str]] = {}
    for root, _dirs, files in os.walk(image_base_dir):
        for f in files:
            index.setdefault(f.lower(), []).append(os.path.join(root, f))
    return {k: tuple(v) for k, v in index.items()}


@lru_cache(maxsize=8)
def _flat_image_index_norm(image_base_dir: str) -> dict[str, tuple[str, ...]]:
    """The flat index keyed by :func:`norm_name` (``x.JPEG`` finds ``x.jpg``)."""
    index: dict[str, list[str]] = {}
    for name, paths in _flat_image_index(image_base_dir).items():
        index.setdefault(norm_name(name), []).extend(paths)
    return {k: tuple(v) for k, v in index.items()}


def clear_media_caches() -> None:
    """Drop the cached flat-search file index.

    ``_flat_image_index`` never invalidates on its own (no mtime/TTL check),
    so a new session reusing the same ``image_base_dir`` after files were
    added, moved, or removed on disk would otherwise keep seeing the old
    listing for as long as this backend process stays alive. Call this once
    per new setup so each session starts from a fresh scan.
    """
    _flat_image_index.cache_clear()
    _flat_image_index_norm.cache_clear()


def _is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _suffix_match(file_path: str, base: Path, is_file=None) -> Optional[Path]:
    """First existing ``base / <last k parts of file_path>``, longest k first.

    ``file_path`` may come from another OS, so both ``/`` and ``\\`` separate
    parts; only suffixes of at least two parts (``parent/fileName``) are tried,
    so a bare file name is never matched at the root of ``base``.
    """
    if not file_path or is_remote_path(file_path):
        return None
    if is_file is None:
        is_file = _is_file
    parts = path_parts(file_path)
    for k in range(min(len(parts), MAX_SUFFIX_PARTS), 1, -1):
        candidate = base.joinpath(*parts[-k:])
        if is_file(candidate):
            return candidate
    return None


def resolve_media_path(
    file_path: str,
    deployment_id: str,
    file_name: str,
    image_base_dir: str,
    fallback_base: Path,
    flat_search: bool = False,
    exists=None,
    is_file=None,
    suffix_lookup=None,
) -> Path:
    """Resolve a media record to a local file path.

    When ``image_base_dir`` is set, it takes precedence over ``filePath``:
    the image is first looked up at ``image_base_dir/deploymentID/fileName``
    (matching R's structured ``resolve_media_files()``), regardless of
    whether ``filePath`` is absolute, relative, or a remote URL -- a common
    TRAPPER export has a remote ``filePath`` but the files were downloaded
    locally under that layout.

    If that misses, the trailing part of ``filePath`` is looked up under
    ``image_base_dir`` (longest first, down to ``parent/fileName``). This
    finds photos whose ``filePath`` points at another computer -- e.g.
    ``/Volumes/Disk/2023/R0025/dep_0011/x.jpg`` exported on a Mac -- when
    ``image_base_dir`` is the local folder holding ``R0025/``, without having
    to scan the whole image tree.

    If that misses too and ``flat_search`` is enabled, ``fileName`` is looked up
    case-insensitively anywhere under ``image_base_dir`` (R's "flat" mode).
    Ties are broken by keeping only hits whose path contains
    ``deployment_id``; if more than one candidate remains, the match is
    ambiguous and is logged as such (not raised -- a single image failing to
    resolve should not interrupt review of the rest), and resolution falls
    through to the next rule.

    Otherwise falls back to the previous rule (``filePath`` used as-is if
    absolute, otherwise joined to ``fallback_base``) when nothing above
    matched, or when ``image_base_dir`` is not set. In the latter case, if
    that file doesn't exist, the ``filePath``-suffix lookup is tried under
    ``fallback_base`` too (the CamtrapDP folder), so photos stored below the
    data folder are found even when no images folder was configured.

    Args:
        file_path: The record's ``filePath`` value (may be absolute,
            relative, or a remote URL).
        deployment_id: The record's ``deploymentID``.
        file_name: The record's ``fileName`` (or a basename derived from
            ``filePath`` when the source has no dedicated column).
        image_base_dir: User-supplied image root, or ``""`` if not set.
        fallback_base: Base directory used to resolve a relative
            ``file_path`` when ``image_base_dir`` is not set (normally
            ``camtrap_dir`` itself).
        flat_search: If True, search ``image_base_dir`` recursively by
            ``fileName`` when the structured path misses. Defaults to False.
        exists: Optional existence predicate used for the structured lookup.
            Defaults to :func:`_exists_or_denied` (one ``stat`` call);
            :class:`MediaResolver` passes a cached directory-listing check
            instead so resolving many records doesn't stat every file.
        is_file: Optional strict predicate (the file exists and is
            accessible) used for the ``filePath``-suffix lookup.
        suffix_lookup: Optional replacement for :func:`_suffix_match`,
            ``(file_path, base) -> Path | None``; :class:`MediaResolver` passes
            one that caches the matching folders per source folder.

    Returns:
        The resolved path (existence is not checked here).
    """
    if exists is None:
        exists = _exists_or_denied
    if is_file is None:
        is_file = _is_file
    if suffix_lookup is None:
        suffix_lookup = lambda fp, base: _suffix_match(fp, base, is_file)  # noqa: E731
    if image_base_dir:
        structured = Path(image_base_dir) / deployment_id / file_name
        if exists(structured):
            return structured

        suffix_hit = suffix_lookup(file_path, Path(image_base_dir))
        if suffix_hit is not None:
            return suffix_hit

        if flat_search and file_name:
            hits = _flat_image_index(str(image_base_dir)).get(file_name.lower(), ())
            if not hits:
                hits = _flat_image_index_norm(str(image_base_dir)).get(norm_name(file_name), ())
            if len(hits) == 1:
                return Path(hits[0])
            if len(hits) > 1:
                by_dep = [h for h in hits if deployment_id and deployment_id in h]
                if len(by_dep) == 1:
                    return Path(by_dep[0])
                logger.warning(
                    "Ambiguous flat match for %s: %d candidates (%s)",
                    file_name, len(hits), ", ".join(hits),
                )

    p = Path(file_path)
    if not p.is_absolute():
        base = Path(image_base_dir) if image_base_dir else fallback_base
        p = (base / p).resolve()
    if not image_base_dir and file_path and not is_remote_path(file_path) and not is_file(p):
        suffix_hit = suffix_lookup(file_path, Path(fallback_base))
        if suffix_hit is not None:
            return suffix_hit
    return p


# Windows and (by default) macOS file systems are case-insensitive, so a
# directory-listing lookup must be too, or it would report files as missing
# that ``Path.exists()`` finds.
_CASE_INSENSITIVE_FS = sys.platform in ("win32", "darwin")


class MediaResolver:
    """Resolve many media records to local files without ``stat``-ing each one.

    :func:`resolve_media_path` checks the structured
    ``image_base_dir/deploymentID/fileName`` location with one ``stat`` call
    per record. That is fine for a single image but slow for hundreds of
    thousands of records on a Windows or external drive. This class caches
    one directory listing per folder instead (a few hundred ``listdir`` calls
    for a typical camera-trap archive) and answers existence checks from
    memory, with the same permission semantics as :func:`_exists_or_denied`.

    The cache lives as long as the instance: create a new one when the image
    folders may have changed (new session, relinked folders).
    """

    def __init__(
        self,
        image_base_dir: str,
        fallback_base: Path,
        flat_search: bool = False,
        extra_bases: tuple = (),
    ):
        self.image_base_dir = image_base_dir or ""
        self.fallback_base = Path(fallback_base)
        self.flat_search = flat_search
        # Folders also searched by filePath suffix when a photo isn't found
        # with the configured images folder (e.g. the CamtrapDP folder, or the
        # parent of an images folder that was set one level too deep).
        self.extra_bases = tuple(
            Path(b) for b in extra_bases
            if b and (not self.image_base_dir or Path(b) != Path(self.image_base_dir))
        )
        self._dirs: dict[str, Optional[tuple[frozenset, frozenset]]] = {}
        self._norm_names: dict[str, dict[str, str]] = {}
        self._subdirs: dict[str, tuple[str, ...]] = {}
        self._dep_dirs: dict[str, list[str]] = {}
        self._dep_frontier: list[str] = [self.image_base_dir] if self.image_base_dir else []
        self._dep_depth = 0
        self._suffix_dirs: dict[tuple, list[tuple[str, tuple[frozenset, frozenset]]]] = {}
        self._base_strs: dict[Path, str] = {}
        self._base_path = Path(self.image_base_dir) if self.image_base_dir else None

    def _listing(self, directory: str) -> Optional[tuple[frozenset, frozenset]]:
        key = os.path.normcase(directory)
        if key not in self._dirs:
            try:
                names = os.listdir(directory)
            except PermissionError:
                logger.warning("Permission denied listing %s", directory)
                self._dirs[key] = None
            except OSError:
                self._dirs[key] = (frozenset(), frozenset())
            else:
                self._dirs[key] = (frozenset(names), frozenset(n.lower() for n in names))
        return self._dirs[key]

    def exists(self, path: Path) -> bool:
        """Cached equivalent of :func:`_exists_or_denied` for a file path."""
        parent, name = os.path.split(str(path))
        listing = self._listing(parent)
        if listing is None:  # access denied: let the real error surface later
            return True
        exact, lower = listing
        return name in exact or (_CASE_INSENSITIVE_FS and name.lower() in lower)

    def status(self, path: Path | str) -> str:
        """``'ok'``, ``'missing'`` or ``'denied'`` for a file path (cached)."""
        parent, name = os.path.split(str(path))
        listing = self._listing(parent)
        if listing is None:
            return "denied"
        exact, lower = listing
        if name in exact or (_CASE_INSENSITIVE_FS and name.lower() in lower):
            return "ok"
        return "missing"

    def suffix_lookup(self, file_path: str, base: Path) -> Optional[Path]:
        """Cached equivalent of :func:`_suffix_match`.

        All files of one source folder share the candidate folders under
        ``base``, so those are worked out once per source folder (longest
        suffix first, keeping only folders that exist) and each file is then
        a lookup in their cached listings.
        """
        if not file_path or is_remote_path(file_path):
            return None
        parts = path_parts(file_path)
        if len(parts) < 2:
            return None
        name = parts[-1]
        base_str = self._base_strs.get(base)
        if base_str is None:
            base_str = self._base_strs[base] = str(base)
        key = (base_str, *parts[-MAX_SUFFIX_PARTS:-1])
        dirs = self._suffix_dirs.get(key)
        if dirs is None:
            dirs = []
            for k in range(min(len(parts), MAX_SUFFIX_PARTS), 1, -1):
                d = os.path.join(base_str, *parts[-k:-1])
                listing = self._listing(d)
                if listing is not None and listing[0]:
                    dirs.append((d, listing))
            self._suffix_dirs[key] = dirs
        for d, (exact, lower) in dirs:
            if name in exact or (_CASE_INSENSITIVE_FS and name.lower() in lower):
                return Path(d, name)
        return None

    def _match_name(self, directory: str, file_name: str) -> Optional[str]:
        """Name of the file in ``directory`` that is ``file_name``, ignoring case
        and equivalent extensions (``x.JPEG`` is ``x.jpg``), or None."""
        listing = self._listing(directory)
        if not listing or not listing[0]:
            return None
        if file_name in listing[0]:
            return file_name
        key = os.path.normcase(directory)
        names = self._norm_names.get(key)
        if names is None:
            names = {}
            for n in sorted(listing[0]):
                names.setdefault(norm_name(n), n)
            self._norm_names[key] = names
        return names.get(norm_name(file_name))

    def _child_dirs(self, directory: str) -> tuple[str, ...]:
        key = os.path.normcase(directory)
        if key not in self._subdirs:
            try:
                with os.scandir(directory) as it:
                    self._subdirs[key] = tuple(e.path for e in it if e.is_dir())
            except OSError:
                self._subdirs[key] = ()
        return self._subdirs[key]

    def deployment_dirs(self, deployment_id: str) -> list[str]:
        """Folders named like ``deployment_id`` (any case) up to
        ``DEPLOYMENT_DIR_DEPTH`` levels below the images folder.

        The tree is explored one level at a time and only as deep as needed,
        so an archive laid out as ``images/<group>/<deploymentID>/`` costs a
        couple of folder listings, not a walk over every photo.
        """
        want = (deployment_id or "").lower()
        if not want:
            return []
        while want not in self._dep_dirs and self._dep_frontier and self._dep_depth < DEPLOYMENT_DIR_DEPTH:
            level: list[str] = []
            for d in self._dep_frontier:
                for sub in self._child_dirs(d):
                    self._dep_dirs.setdefault(os.path.basename(sub).lower(), []).append(sub)
                    level.append(sub)
            self._dep_frontier = level
            self._dep_depth += 1
        return self._dep_dirs.get(want, [])

    def by_deployment_folder(self, deployment_id: str, file_name: str) -> Optional[Path]:
        """The photo in a folder named like its deployment anywhere below the
        images folder, ignoring case and ``.JPEG``/``.jpg``.

        Covers classifier exports (e.g. from TRAPPER) whose ``filePath`` is a
        web address and whose ``fileName`` extension differs from the file on
        disk, with the photos stored as ``images/<group>/<deploymentID>/``.
        A name found in more than one folder is ambiguous and not used.
        """
        if not self.image_base_dir or not file_name or not deployment_id:
            return None
        folders = [os.path.join(self.image_base_dir, deployment_id), *self.deployment_dirs(deployment_id)]
        hits: dict[str, str] = {}
        for d in folders:
            name = self._match_name(d, file_name)
            if name is not None:
                p = os.path.join(d, name)
                hits.setdefault(os.path.normcase(os.path.normpath(p)), p)
        if len(hits) == 1:
            return Path(next(iter(hits.values())))
        if len(hits) > 1:
            logger.warning("Photo %s of %s found in %d folders; not used", file_name, deployment_id, len(hits))
        return None

    def resolve(self, file_path: str, deployment_id: str, file_name: str) -> Path:
        """Same rules as :func:`resolve_media_path`, using the cached listings,
        plus the lookup by deployment folder (:meth:`by_deployment_folder`)
        before the slower fallbacks."""
        if self.image_base_dir and self._base_path is not None:      # one is set with the other
            # Fast path for the two common hits (structured layout, filePath
            # suffix) with plain strings: building Path objects dominated the
            # cost of checking hundreds of thousands of records.
            d = os.path.join(self.image_base_dir, deployment_id)
            listing = self._listing(d)
            if listing is None or file_name in listing[0] or (
                _CASE_INSENSITIVE_FS and file_name.lower() in listing[1]
            ):
                return Path(d, file_name)
            hit = self.suffix_lookup(file_path, self._base_path)
            if hit is not None:
                return hit
            hit = self.by_deployment_folder(deployment_id, file_name)
            if hit is not None:
                return hit
        if self.extra_bases and not self.flat_search and file_path and not is_remote_path(file_path):
            # A filePath that exists as written still wins over the extra
            # folders; checked with strings first because building and
            # resolving Path objects for every miss is what made bulk checks slow.
            direct = file_path if os.path.isabs(file_path) else os.path.join(
                self.image_base_dir or str(self.fallback_base), file_path,
            )
            if self.status(direct) != "ok":
                for base in self.extra_bases:
                    hit = self.suffix_lookup(file_path, base)
                    if hit is not None:
                        return hit
        path = resolve_media_path(
            file_path, deployment_id, file_name, self.image_base_dir,
            self.fallback_base, flat_search=self.flat_search, exists=self.exists,
            is_file=lambda p: self.status(p) == "ok",
            suffix_lookup=self.suffix_lookup,
        )
        if self.extra_bases and self.flat_search and self.status(path) != "ok":
            for base in self.extra_bases:
                hit = self.suffix_lookup(file_path, base)
                if hit is not None:
                    return hit
        return path


def find_flat_search_ambiguities(med: pd.DataFrame, image_base_dir: str) -> list[dict]:
    """Find media records whose flat-search-by-fileName match would be ambiguous.

    For each record not resolved by the structured
    ``image_base_dir/deploymentID/fileName`` path, looks up ``fileName`` in
    the flat index; if more than one file shares that name and
    ``deploymentID`` does not disambiguate it, the record is reported.
    Mirrors the abort condition in R's ``resolve_media_files()``: an
    ambiguous match risks silently associating the wrong photo with a
    site/occasion, contaminating an occupancy cell -- callers should stop
    and ask the user to fix the folder layout rather than guess.

    Args:
        med: Media DataFrame with at least ``deploymentID`` and ``fileName``
            columns (as ensured by ``load_camtrapdp``).
        image_base_dir: Image root to search under. Returns ``[]`` if empty,
            since there is nothing to search.

    Returns:
        List of dicts with ``mediaID``, ``fileName``, ``deploymentID`` and
        the conflicting candidate paths, one per ambiguous record.
    """
    if not image_base_dir or med.empty:
        return []

    def _col(name: str) -> pd.Series:
        if name in med.columns:
            return med[name].fillna("").astype(str)
        return pd.Series("", index=med.index, dtype=str)

    # Records already found without the flat search (structured layout or the
    # filePath suffix) can't be ambiguous. Checking them from cached directory
    # listings first means the whole image tree is only walked when some
    # record really depends on the flat search.
    base = Path(image_base_dir)
    lister = MediaResolver(str(image_base_dir), base)
    strict = lambda p: lister.status(p) == "ok"  # noqa: E731
    found = [
        strict(base / d / f) or lister.suffix_lookup(fp, base) is not None
        or lister.by_deployment_folder(d, f) is not None
        for fp, d, f in zip(_col("filePath"), _col("deploymentID"), _col("fileName"))
    ]
    med = med[[not hit for hit in found]]
    if med.empty:
        return []

    index = _flat_image_index(str(image_base_dir))
    # Only names that occur more than once anywhere under the root can ever be
    # ambiguous, so filter to those first instead of visiting every record.
    duplicated = {name: hits for name, hits in index.items() if len(hits) > 1}
    if not duplicated:
        return []

    file_names = _col("fileName")
    lower = file_names.str.lower()
    mask = (file_names != "") & lower.isin(duplicated.keys())
    if not mask.any():
        return []

    def _norm(path: str) -> str:
        path = os.path.normcase(os.path.normpath(path))
        return path.lower() if _CASE_INSENSITIVE_FS else path

    # A structured path that exists is necessarily under the indexed root, so
    # existence can be answered from the index instead of one stat per record.
    indexed_paths = {_norm(h) for hits in duplicated.values() for h in hits}
    base_str = str(image_base_dir)
    ambiguous: list[dict] = []
    for media_id, dep_id, file_name, name_lower in zip(
        _col("mediaID")[mask], _col("deploymentID")[mask], file_names[mask], lower[mask],
    ):
        if _norm(os.path.join(base_str, dep_id, file_name)) in indexed_paths:
            continue
        hits = duplicated[name_lower]
        by_dep = [h for h in hits if dep_id and dep_id in h]
        if len(by_dep) == 1:
            continue
        ambiguous.append({
            "mediaID": media_id,
            "fileName": file_name,
            "deploymentID": dep_id,
            "candidates": list(hits),
        })
    return ambiguous


def media_extra_bases(camtrap_dir: str, image_base_dir: str) -> tuple[str, ...]:
    """Fallback folders for photos not found with the configured images folder.

    Picking the CamtrapDP folder (or another folder one level too deep) as the
    images folder is an easy mistake; the data folder and the images folder's
    parent are searched too, by the end of each photo's ``filePath``.
    """
    bases = [camtrap_dir]
    if image_base_dir:
        bases.append(str(Path(image_base_dir).parent))
    return tuple(b for b in bases if b)
