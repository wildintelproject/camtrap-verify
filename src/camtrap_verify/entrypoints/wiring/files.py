"""What the files module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.files.application.use_cases import FilesUseCases
from camtrap_verify.modules.files.domain.ports import Disk, FilesService
from camtrap_verify.modules.files.infrastructure.disk import LocalDisk


class FilesProvider(Provider):
    scope = Scope.APP

    adapter = provide(LocalDisk, provides=Disk)
    service = provide(FilesUseCases, provides=FilesService)
