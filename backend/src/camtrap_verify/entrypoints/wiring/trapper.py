"""What the Trapper module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.trapper.application.use_cases import TrapperUseCases
from camtrap_verify.modules.trapper.domain.ports import TrapperGateway, TrapperService
from camtrap_verify.modules.trapper.infrastructure.client import SdkTrapper
from camtrap_verify.shared.infrastructure.settings import settings


class TrapperProvider(Provider):
    scope = Scope.APP

    gateway = provide(SdkTrapper, provides=TrapperGateway)

    @provide
    def service(self, gateway: TrapperGateway) -> TrapperService:
        return TrapperUseCases(gateway, lambda: settings.default_output_dir / "trapper_imports")
