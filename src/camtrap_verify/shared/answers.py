"""What the answers of the web API are made of: each module says in its ``api_schemas`` the keys a route answers with
and the kind of each, which the OpenAPI of the app shows and the frontend's types are generated from.

Routes answer with ``response_model_exclude_unset``, so a key an answer leaves out stays out, and one it holds that its
schema does not say is passed on as it is (``extra="allow"``).
"""
from pydantic import BaseModel, ConfigDict

Number = int | float                     # a number keeps the kind it has: 4 is not turned into 4.0
Scalar = str | int | float | None        # read from a CSV: a site "7" comes back as the number 7
Document = dict[str, object]


class Answer(BaseModel):
    model_config = ConfigDict(extra="allow")
