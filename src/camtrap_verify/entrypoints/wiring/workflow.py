"""What the workflow module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.workflow.application.use_cases import WorkflowUseCases
from camtrap_verify.modules.workflow.domain.ports import WorkflowService


class WorkflowProvider(Provider):
    scope = Scope.APP

    service = provide(WorkflowUseCases, provides=WorkflowService)
