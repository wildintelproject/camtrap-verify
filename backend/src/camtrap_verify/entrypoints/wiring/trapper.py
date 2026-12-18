"""What the Trapper module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.trapper.application.use_cases import TrapperUseCases
from camtrap_verify.modules.trapper.domain.ports import TrapperGateway, TrapperService
from camtrap_verify.modules.trapper.infrastructure.client import SdkTrapper


class TrapperProvider(Provider):
    scope = Scope.APP

    gateway = provide(SdkTrapper, provides=TrapperGateway)
    service = provide(TrapperUseCases, provides=TrapperService)
