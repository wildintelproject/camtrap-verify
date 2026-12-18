"""The session folder as a ZIP."""
import tempfile
import zipfile
from pathlib import Path

from camtrap_verify.modules.results.domain.ports import SessionArchiver
from camtrap_verify.modules.sessions.domain.records import EXPORT_STALE_MARKER, OUTPUTS_STALE_MARKER


class ZipArchiver(SessionArchiver):
    def archive(self, session_dir: Path) -> Path:
        tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
        tmp_path = Path(tmp.name)
        tmp.close()
        try:
            with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for f in session_dir.rglob("*"):
                    if f.is_file() and f.name not in (EXPORT_STALE_MARKER, OUTPUTS_STALE_MARKER):
                        zf.write(f, f.relative_to(session_dir))
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return tmp_path
