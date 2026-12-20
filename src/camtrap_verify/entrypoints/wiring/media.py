"""What the media module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.media.application.use_cases import MediaUseCases
from camtrap_verify.modules.media.domain.ports import MediaFiles, MediaService, RemoteImages
from camtrap_verify.modules.media.infrastructure.files import DiskMediaFiles
from camtrap_verify.modules.media.infrastructure.remote import HttpImages


class MediaProvider(Provider):
    scope = Scope.APP

    files = provide(DiskMediaFiles, provides=MediaFiles)
    remote = provide(HttpImages, provides=RemoteImages)
    service = provide(MediaUseCases, provides=MediaService)
