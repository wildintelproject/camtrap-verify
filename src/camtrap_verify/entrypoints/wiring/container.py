"""The container: the only place where adapters are chosen."""
from functools import cache

from dishka import Container, make_container

from camtrap_verify.entrypoints.wiring.backup import BackupProvider
from camtrap_verify.entrypoints.wiring.camtrapdp import CamtrapProvider
from camtrap_verify.entrypoints.wiring.files import FilesProvider
from camtrap_verify.entrypoints.wiring.media import MediaProvider
from camtrap_verify.entrypoints.wiring.multiclassifier import MulticlassifierProvider
from camtrap_verify.entrypoints.wiring.preferences import PreferencesProvider
from camtrap_verify.entrypoints.wiring.results import ResultsProvider
from camtrap_verify.entrypoints.wiring.review import ReviewProvider
from camtrap_verify.entrypoints.wiring.sessions import SessionsProvider
from camtrap_verify.entrypoints.wiring.trapper import TrapperProvider
from camtrap_verify.entrypoints.wiring.updates import UpdatesProvider
from camtrap_verify.entrypoints.wiring.workflow import WorkflowProvider


def make_app_container() -> Container:
    """A container of its own, with no session loaded."""
    return make_container(
        BackupProvider(),
        CamtrapProvider(),
        FilesProvider(),
        MediaProvider(),
        MulticlassifierProvider(),
        PreferencesProvider(),
        ResultsProvider(),
        ReviewProvider(),
        SessionsProvider(),
        TrapperProvider(),
        UpdatesProvider(),
        WorkflowProvider(),
    )


@cache
def app_container() -> Container:
    """The one of the running app."""
    return make_app_container()
