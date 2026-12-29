import pytest

from frontend.conversation_sentiment import (
    conversation_message_sentiment_label,
)


@pytest.mark.parametrize(
    ("sentiment", "expected"),
    [
        ("Positive", "Positive"),
        ("Negative", "Negative"),
        ("Neutral", "Neutral"),
        ("Unknown", "Unknown"),
        (None, "Unknown"),
    ],
)
def test_customer_message_sentiment_labels(sentiment, expected):
    assert conversation_message_sentiment_label("User", sentiment) == expected


def test_assistant_message_does_not_display_sentiment_label():
    assert conversation_message_sentiment_label("Assistant", "Negative") is None
