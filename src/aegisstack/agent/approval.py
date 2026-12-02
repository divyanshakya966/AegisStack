"""
Approval Authority - unforgeable approval tokens for sensitive actions.

The model can propose an action, but it must never be able to approve one.
Every privileged action therefore carries a token that is minted by the
approval authority only after a human has explicitly agreed.

A token is bound to the exact action and target it was issued for, so a
token issued for `cat /etc/passwd` cannot be replayed for
`cat /etc/shadow`, and a token issued for a file read cannot be replayed for
a command.

The token is a keyed digest of the action and target. The verifier
recomputes the expected digest from the action it is about to perform, so
the token itself carries no payload that an attacker could tamper with.
"""

import hashlib
import hmac
import secrets

#: Action names issued by the approval authority.
ACTION_COMMAND = "command"
ACTION_FILE = "file"

#: Length of the random secret in bytes.
SECRET_BYTES = 32


class ApprovalAuthority:
    """Issue and verify approval tokens for sensitive actions."""

    def __init__(self, secret: bytes | None = None):
        self._secret = secret if secret else secrets.token_bytes(SECRET_BYTES)

    def token(self, action: str, target: str) -> str:
        """Return the approval token for an action and target."""
        return self._digest(action, target)

    def verify(self, token: str | None, action: str, target: str) -> bool:
        """Return True when the token authorises exactly this action.

        The comparison is constant time so a caller cannot learn the token
        by measuring how long the comparison takes.
        """
        if not token or not isinstance(token, str):
            return False
        expected = self._digest(action, target)
        return hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8"))

    def _digest(self, action: str, target: str) -> str:
        """Build the keyed digest for an action and target.

        Uses length-prefixed encoding to prevent separator collision attacks.
        """
        action_bytes = action.encode("utf-8")
        target_bytes = target.encode("utf-8")
        # Length-prefixed: 4 bytes action length + action + 4 bytes target length + target
        payload = (
            len(action_bytes).to_bytes(4, "big")
            + action_bytes
            + len(target_bytes).to_bytes(4, "big")
            + target_bytes
        )
        return hmac.new(self._secret, payload, hashlib.sha256).hexdigest()

    def requirement(self, action: str, target: str, needs_approval: bool) -> tuple[bool, str | None]:
        """Return whether an approval token is required for an action."""
        return (bool(needs_approval), action if needs_approval else None)
