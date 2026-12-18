"""What the results module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.results.application.use_cases import ResultsUseCases
from camtrap_verify.modules.results.domain.ports import FileManager, ResultsService, SessionArchiver, VerifiedPackage
from camtrap_verify.modules.results.infrastructure.archive import ZipArchiver
from camtrap_verify.modules.results.infrastructure.export import DiskVerifiedPackage
from camtrap_verify.modules.results.infrastructure.file_manager import SystemFileManager


class ResultsProvider(Provider):
    scope = Scope.APP

    package = provide(DiskVerifiedPackage, provides=VerifiedPackage)
    archiver = provide(ZipArchiver, provides=SessionArchiver)
    file_manager = provide(SystemFileManager, provides=FileManager)
    service = provide(ResultsUseCases, provides=ResultsService)
