SENTIMENT_LABELS = {
    "Positive": "Positive",
    "Negative": "Negative",
    "Neutral": "Neutral",
    "Unknown": "Unknown",
}


def conversation_message_sentiment_label(
    role: str,
    sentiment: str | None,
) -> str | None:
    if role != "User":
        return None
    return SENTIMENT_LABELS.get(sentiment or "", SENTIMENT_LABELS["Unknown"])
