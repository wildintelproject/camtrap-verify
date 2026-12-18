"""How the routes get their services from the container."""
from typing import Annotated, TypeVar

from fastapi import Depends, Request

T = TypeVar("T")


def injected(interface: type[T]):
    """For ``async`` routes: the container is synchronous, so Dishka cannot inject into them."""
    def get(request: Request):
        return request.state.dishka_container.get(interface)

    return Annotated[interface, Depends(get)]
