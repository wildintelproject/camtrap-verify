"""What the multiclassifier module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.multiclassifier.application.use_cases import MulticlassifierUseCases
from camtrap_verify.modules.multiclassifier.domain.ports import Combiner, MulticlassifierService
from camtrap_verify.modules.multiclassifier.infrastructure.combiner import PipelineCombiner
from camtrap_verify.shared.infrastructure.settings import settings


class MulticlassifierProvider(Provider):
    scope = Scope.APP

    @provide
    def combiner(self) -> Combiner:
        return PipelineCombiner(lambda: settings.app_dir)

    service = provide(MulticlassifierUseCases, provides=MulticlassifierService)
