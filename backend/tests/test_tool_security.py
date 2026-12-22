import pytest


def test_only_the_owner_can_modify_conversation_history(client, application):
    memory = application.conversation_memory
    memory.save_message("thread", "owner", "user", "Update my subscription")
    original = [{"role": "user", "content": "Update my subscription"}]

    assert memory.get_history("thread", "owner") == original
    assert memory.get_history("thread", "other") == []
    with pytest.raises(PermissionError):
        memory.save_message("thread", "other", "user", "Unrelated message")

    memory.clear_conversation("thread", "other")
    assert memory.get_history("thread", "owner") == original
    memory.clear_conversation("thread", "owner")
    assert memory.get_history("thread", "owner") == []
