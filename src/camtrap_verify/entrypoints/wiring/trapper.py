"""What the Trapper module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.entrypoints.wiring.preferences import output_dir
from camtrap_verify.modules.preferences.domain.ports import PreferencesStore
from camtrap_verify.modules.trapper.application.use_cases import TrapperUseCases
from camtrap_verify.modules.trapper.domain.ports import TrapperGateway, TrapperService
from camtrap_verify.modules.trapper.infrastructure.client import SdkTrapper


class TrapperProvider(Provider):
    scope = Scope.APP

    gateway = provide(SdkTrapper, provides=TrapperGateway)

    @provide
    def service(self, gateway: TrapperGateway, preferences: PreferencesStore) -> TrapperService:
        return TrapperUseCases(gateway, lambda: output_dir(preferences) / "trapper_imports")
