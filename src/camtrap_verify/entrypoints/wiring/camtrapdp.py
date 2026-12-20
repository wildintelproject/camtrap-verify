"""What the camtrapdp module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.camtrapdp.application.use_cases import CamtrapUseCases
from camtrap_verify.modules.camtrapdp.domain.ports import CamtrapFolders, CamtrapService
from camtrap_verify.modules.camtrapdp.infrastructure.files import DiskCamtrapFolders


class CamtrapProvider(Provider):
    scope = Scope.APP

    adapter = provide(DiskCamtrapFolders, provides=CamtrapFolders)
    service = provide(CamtrapUseCases, provides=CamtrapService)
