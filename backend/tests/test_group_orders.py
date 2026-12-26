from src.group_orders import _invitation_hash


def test_invitation_token_is_hashed_before_storage_and_hash_is_deterministic():
    token = "unguessable-invitation-token-value"
    digest = _invitation_hash(token)

    assert digest != token
    assert len(digest) == 64
    assert _invitation_hash(token) == digest
    assert _invitation_hash("different-token") != digest
