"""What the answers of the web API are made of: each module says in its ``api_schemas`` the keys a route answers with
and the kind of each, which the OpenAPI of the app shows and the frontend's types are generated from.

Routes answer with ``response_model_exclude_unset``, so a key an answer leaves out stays out, and one it holds that its
schema does not say is passed on as it is (``extra="allow"``). The schemas of the modules whose answers the app builds itself are
*exact* (#189): an ``ExactAnswer`` refuses a key it does not say, so a test fails when a route and its schema drift apart.
"""
from pydantic import BaseModel, ConfigDict

Number = int | float                     # a number keeps the kind it has: 4 is not turned into 4.0
Scalar = str | int | float | None        # read from a CSV: a site "7" comes back as the number 7
Document = dict[str, object]


class Answer(BaseModel):
    model_config = ConfigDict(extra="allow")


class ExactAnswer(Answer):
    """An answer whose schema says exactly what the route answers: a key it always has is required, one it sometimes has says so with
    ``= None``, and a key the schema does not say is refused (``extra="forbid"``) — a route that answers one more is a 500 and a test fails.
    Only for what the app builds itself: what is read from a file written by another version can hold more, and stays an ``Answer``.
    """
    model_config = ConfigDict(extra="forbid")
