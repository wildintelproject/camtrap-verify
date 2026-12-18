"""What the review module is made of."""
from dishka import Provider, Scope, provide

from camtrap_verify.modules.review.application.use_cases import ReviewUseCases
from camtrap_verify.modules.review.domain.ports import ReviewService


class ReviewProvider(Provider):
    scope = Scope.APP

    service = provide(ReviewUseCases, provides=ReviewService)
