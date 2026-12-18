"""What the updates module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.updates.application.use_cases import UpdatesUseCases
from camtrap_verify.modules.updates.domain.ports import Releases, UpdatesService
from camtrap_verify.modules.updates.infrastructure.github import GitHubReleases


class UpdatesProvider(Provider):
    scope = Scope.APP

    releases = provide(GitHubReleases, provides=Releases)
    service = provide(UpdatesUseCases, provides=UpdatesService)
