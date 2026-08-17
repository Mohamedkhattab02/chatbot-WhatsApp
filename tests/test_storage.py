from app.storage import ConversationStore


def test_store_history_deduplication_and_clear(tmp_path) -> None:
    store = ConversationStore(f"sqlite:///{tmp_path / 'test.db'}", 4)
    store.initialize()

    assert store.claim_message("wamid.1", "972500000000") is True
    assert store.claim_message("wamid.1", "972500000000") is False

    store.add_exchange("972500000000", "one", "answer one")
    store.add_exchange("972500000000", "two", "answer two")
    store.add_exchange("972500000000", "three", "answer three")

    assert store.get_history("972500000000", 10) == [
        ("human", "two"),
        ("assistant", "answer two"),
        ("human", "three"),
        ("assistant", "answer three"),
    ]

    store.clear_history("972500000000")
    assert store.get_history("972500000000", 10) == []
    store.close()


def test_clear_user_data_allows_message_id_to_be_claimed_again(tmp_path) -> None:
    store = ConversationStore(f"sqlite:///{tmp_path / 'delete.db'}", 10)
    store.initialize()
    sender = "972500000001"
    message_id = "wamid.delete"

    assert store.claim_message(message_id, sender)
    store.add_exchange(sender, "private", "answer")
    store.clear_user_data(sender)

    assert store.get_history(sender, 10) == []
    assert store.claim_message(message_id, sender)
    store.close()
