from __future__ import annotations

from typing_extensions import TYPE_CHECKING

if TYPE_CHECKING:
    from .context import Context
    from .users import User


def get(ctx: Context) -> User:
    """
    Gets the current user.

    Parameters
    ----------
    ctx : Context
        The context of the client making the request.

    Returns
    -------
    User
        The current user.
    """
    from .users import _User

    result = ctx.client.get("v1/user").json()
    # `v1/user` has no lock or update endpoint; the user is addressed by guid like any other.
    return _User(ctx, f"v1/users/{result['guid']}", **result)
