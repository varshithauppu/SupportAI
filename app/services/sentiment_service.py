POSITIVE = {
    "thanks", "thank", "great", "excellent", "happy", "resolved", "love",
    "satisfied", "helpful", "perfect",
}
NEGATIVE = {
    "angry", "bad", "broken", "cancel", "complaint", "frustrated", "hate",
    "issue", "refund", "slow", "terrible", "unhappy", "worst", "urgent",
}


def analyze_sentiment(text: str) -> str:
    words = set(text.lower().replace("!", " ").replace("?", " ").replace(".", " ").split())
    positive = len(words & POSITIVE)
    negative = len(words & NEGATIVE)
    if negative > positive:
        return "Negative"
    if positive > negative:
        return "Positive"
    return "Neutral"
